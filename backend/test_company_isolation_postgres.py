"""Company isolation for a Super Admin, on a real PostgreSQL database (December 2026).

A company account has always been limited to its own company by the server. A Super Admin belongs to no company, so lists returned
every company's rows and each dashboard page had to filter. The dashboard now names the company it is working in with the
X-Nuqati-Company header on every request, and the server applies it to every list (app/auth.py: acting_company, limited, tenant,
chosen_company). These tests prove the rule end to end: one company's rows, nothing for "none", and no effect for other roles.

Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py). Skipped when the variable is not set.
"""
import os
import secrets
from urllib.parse import urlsplit

import pytest

URL = os.getenv('NUQATI_TEST_DATABASE_URL', '')
if not URL:
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)
if not URL.startswith('postgresql+') or 'test' not in urlsplit(URL).path.lower():
    raise RuntimeError('Refusing to run against a URL that is not a PostgreSQL TEST database')

os.environ['DATABASE_URL'] = URL
os.environ.setdefault('NUQATI_AUTH_SECRET', 'security-runtime-test-secret-only-2026-rotate')
for _name in ('NUQATI_MFA_KEY', 'NUQATI_MFA_KEY_PREVIOUS', 'NUQATI_MFA_REQUIRED_ROLES'):
    os.environ.pop(_name, None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from app import migrate  # noqa: E402
assert migrate.main(['upgrade']) == 0, 'migrations failed on the test database'
from app.main import app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Company, Driver, MaintenanceSchedule, User, Vehicle  # noqa: E402

PASSWORD = 'CompanyIsolationTestPassword2026'
HEADER = 'X-Nuqati-Company'


@pytest.fixture
def world():
    """Companies A and B, each with one vehicle, one driver, one service reminder and a company admin; and one Super Admin."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': []}
    with SessionLocal() as db:
        for tag in ('a', 'b'):
            company = Company(name=f'Isolation {tag.upper()} {suffix}')
            db.add(company)
            db.flush()
            driver = Driver(company_id=company.id, full_name=f'Driver {tag} {suffix}', phone='+966500000000')
            db.add(driver)
            db.flush()
            vehicle = Vehicle(company_id=company.id, plate_number=f'ISO-{tag}-{suffix}', make_model='Test', odometer_km=50000, assigned_driver_id=driver.id)
            db.add(vehicle)
            db.flush()
            db.add(MaintenanceSchedule(company_id=company.id, vehicle_id=vehicle.id, service_type='ENGINE_OIL', interval_km=10000, last_service_km=45000))
            admin = User(company_id=company.id, role='company_admin', full_name=f'admin {tag} {suffix}', email=f'iso-admin-{tag}-{suffix}@test.invalid',
                         password_hash=hash_password(PASSWORD), is_active=True)
            db.add(admin)
            db.flush()
            out['user_ids'].append(admin.id)
            out[tag] = {'company': company.id, 'vehicle': vehicle.id, 'driver': driver.id, 'plate': vehicle.plate_number,
                        'admin': {'id': admin.id, 'email': admin.email}}
        boss = User(company_id=None, role='super_admin', full_name=f'boss {suffix}', email=f'iso-boss-{suffix}@test.invalid',
                    password_hash=hash_password(PASSWORD), is_active=True)
        db.add(boss)
        db.flush()
        out['user_ids'].append(boss.id)
        out['boss'] = {'id': boss.id, 'email': boss.email}
        db.commit()
    yield out
    with SessionLocal() as db:
        companies = {'a': out['a']['company'], 'b': out['b']['company']}
        db.execute(text('DELETE FROM maintenance_schedules WHERE company_id IN (:a, :b)'), companies)
        db.execute(text('DELETE FROM odometer_readings WHERE company_id IN (:a, :b)'), companies)
        db.execute(text('DELETE FROM vehicles WHERE company_id IN (:a, :b)'), companies)
        db.execute(text('DELETE FROM drivers WHERE company_id IN (:a, :b)'), companies)
        db.execute(text('DELETE FROM security_audit WHERE actor_user_id = ANY(:u)'), {'u': out['user_ids']})
        for user_id in out['user_ids']:
            db.delete(db.get(User, user_id))
        db.flush()
        for company_id in companies.values():
            db.delete(db.get(Company, company_id))
        db.commit()


@pytest.fixture(autouse=True)
def fresh_throttle():
    with SessionLocal() as db:
        db.execute(text('DELETE FROM auth_attempt_buckets'))
        db.commit()


def sign_in(client, who, company=None):
    reply = client.post('/api/v1/auth/login', json={'email': who['email'], 'password': PASSWORD})
    assert reply.status_code == 200, reply.text
    headers = {'Authorization': 'Bearer ' + reply.json()['access_token']}
    if company is not None:
        headers[HEADER] = str(company)
    return headers


def rows(client, path, headers):
    reply = client.get(path, headers=headers)
    assert reply.status_code == 200, f'{path}: {reply.status_code} {reply.text[:300]}'
    return reply.json()


def test_a_super_admin_working_in_one_company_gets_only_that_company(world):
    a, b = world['a'], world['b']
    with TestClient(app) as client:
        in_a = sign_in(client, world['boss'], a['company'])
        vehicles = rows(client, '/api/v1/vehicles', in_a)
        assert [v['id'] for v in vehicles] == [a['vehicle']]
        drivers = rows(client, '/api/v1/drivers', in_a)
        assert [d['id'] for d in drivers] == [a['driver']]
        schedules = rows(client, '/api/v1/maintenance-schedules', in_a)
        assert schedules and {s['vehicle_id'] for s in schedules} == {a['vehicle']}
        counts = rows(client, '/api/v1/dashboard', in_a)
        assert counts['vehicles'] == 1 and counts['drivers'] == 1
        details = rows(client, '/api/v1/drivers/details', in_a)
        assert str(b['driver']) not in {str(k) for k in details.get('drivers', {})}
        # the other company, the same account: the mirror image
        in_b = sign_in(client, world['boss'], b['company'])
        assert [v['id'] for v in rows(client, '/api/v1/vehicles', in_b)] == [b['vehicle']]
        assert {s['vehicle_id'] for s in rows(client, '/api/v1/maintenance-schedules', in_b)} == {b['vehicle']}


def test_with_no_company_chosen_a_super_admin_gets_nothing(world):
    with TestClient(app) as client:
        nothing = sign_in(client, world['boss'], 'none')
        for path in ('/api/v1/vehicles', '/api/v1/drivers', '/api/v1/maintenance-schedules', '/api/v1/odometer-readings', '/api/v1/driver-accounts',
                     '/api/v1/maintenance/driver-history', '/api/v1/fleet/privacy-requests', '/api/v1/tracking-heartbeats'):
            assert rows(client, path, nothing) == [], path
        counts = rows(client, '/api/v1/dashboard', nothing)
        assert counts['vehicles'] == 0 and counts['drivers'] == 0
        assert rows(client, '/api/v1/drivers/details', nothing).get('drivers') in ({}, [])
        # the list of companies itself stays: it is what the Super Admin chooses from
        names = {c['id'] for c in rows(client, '/api/v1/companies', nothing)}
        assert {world['a']['company'], world['b']['company']} <= names


def test_the_audit_and_overview_lists_follow_the_company_too(world):
    a = world['a']
    with TestClient(app) as client:
        in_a = sign_in(client, world['boss'], a['company'])
        for path in ('/api/v1/privacy-audit?limit=50', '/api/v1/notification-audit?limit=50', '/api/v1/safety-observations?limit=50',
                     '/api/v1/tracking-heartbeats', '/api/v1/fleet/privacy-requests', '/api/v1/odometer-readings', '/api/v1/maintenance/driver-history',
                     '/api/v1/workshop/assistance/requests', '/api/v1/handover/dashboard'):
            reply = client.get(path, headers=in_a)
            assert reply.status_code == 200, f'{path}: {reply.status_code} {reply.text[:300]}'
            assert world['b']['plate'] not in reply.text, path
        # endpoints that take a company parameter use the working company when none is given
        motion = client.get('/api/v1/fleet/overview/motion', headers=in_a)
        assert motion.status_code == 200, motion.text
        assert world['b']['plate'] not in motion.text
        snapshot = client.get('/api/v1/fleet/live-snapshot', headers=in_a)
        assert snapshot.status_code == 200, snapshot.text
        assert a['plate'] in snapshot.text and world['b']['plate'] not in snapshot.text


def test_users_show_the_company_and_the_platform_accounts_never_another_company(world):
    with TestClient(app) as client:
        in_a = sign_in(client, world['boss'], world['a']['company'])
        ids = {u['id'] for u in rows(client, '/api/v1/users', in_a)}
        assert world['a']['admin']['id'] in ids and world['boss']['id'] in ids
        assert world['b']['admin']['id'] not in ids


def test_the_header_cannot_widen_a_company_account(world):
    a, b = world['a'], world['b']
    with TestClient(app) as client:
        for claim in (b['company'], 'none', 'not-a-number'):
            headers = sign_in(client, a['admin'], claim)
            assert [v['id'] for v in rows(client, '/api/v1/vehicles', headers)] == [a['vehicle']], claim
            assert [d['id'] for d in rows(client, '/api/v1/drivers', headers)] == [a['driver']], claim
            assert {s['vehicle_id'] for s in rows(client, '/api/v1/maintenance-schedules', headers)} == {a['vehicle']}, claim


def test_a_bad_company_choice_is_refused_and_no_header_keeps_the_old_behaviour(world):
    with TestClient(app) as client:
        for bad in ('abc', '0', '-3', '1.5'):
            reply = client.get('/api/v1/vehicles', headers=sign_in(client, world['boss'], bad))
            assert reply.status_code == 422, (bad, reply.status_code)
        plain = sign_in(client, world['boss'])
        reply = client.get('/api/v1/vehicles', headers=plain)
        assert reply.status_code == 200
        # scripts and older clients that state no company still get every company
        assert int(reply.headers['X-Total-Count']) >= 2
