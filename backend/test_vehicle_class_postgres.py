"""Live checks of the vehicle class (LV light, HV heavy) on a real PostgreSQL database: the default, choosing it when a vehicle is
added, changing it, who may change it, bad values, the database rule, what reaches the audit trail and that the live snapshot carries it.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_vehicle_class_postgres.py

Skipped when the variable is not set.
"""
import json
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
from sqlalchemy.exc import IntegrityError  # noqa: E402
from app import migrate  # noqa: E402
assert migrate.main(['upgrade']) == 0, 'migrations failed on the test database'
from app.main import app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Company, User, Vehicle  # noqa: E402

PASSWORD = 'VehicleClassTestPassword2026'


@pytest.fixture
def world():
    """Company A with a company admin and a fleet manager; company B with a company admin. Vehicles are created by the tests."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': []}
    with SessionLocal() as db:
        company_a, company_b = Company(name='Class A ' + suffix), Company(name='Class B ' + suffix)
        db.add_all([company_a, company_b])
        db.flush()
        out['company_a'], out['company_b'] = company_a.id, company_b.id
        for tag, company, role in (('admin_a', company_a, 'company_admin'), ('manager_a', company_a, 'fleet_manager'),
                                   ('admin_b', company_b, 'company_admin')):
            user = User(company_id=company.id, role=role, full_name=f'{tag} {suffix}', email=f'{tag}-{suffix}@test.invalid',
                        password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            out['user_ids'].append(user.id)
            out[tag] = {'id': user.id, 'email': user.email}
        db.commit()
    yield out
    with SessionLocal() as db:
        ids = [row[0] for row in db.execute(text('SELECT id FROM vehicles WHERE company_id IN (:a, :b)'),
                                            {'a': out['company_a'], 'b': out['company_b']})]
        if ids:
            db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id = ANY(:v)'), {'v': ids})
            db.execute(text('DELETE FROM odometer_readings WHERE vehicle_id = ANY(:v)'), {'v': ids})
            db.execute(text('DELETE FROM vehicles WHERE id = ANY(:v)'), {'v': ids})
        for user_id in out['user_ids']:
            db.delete(db.get(User, user_id))
        db.flush()
        for company_id in (out['company_a'], out['company_b']):
            db.delete(db.get(Company, company_id))
        db.commit()


@pytest.fixture(autouse=True)
def fresh_throttle():
    with SessionLocal() as db:
        db.execute(text('DELETE FROM auth_attempt_buckets'))
        db.commit()


def staff(client, who):
    reply = client.post('/api/v1/auth/login', json={'email': who['email'], 'password': PASSWORD})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def add_vehicle(client, headers, world, tag, **extra):
    body = {'company_id': world['company_a'], 'plate_number': f'CLS-{tag}-{world["suffix"]}', 'make_model': 'Test truck'}
    body.update(extra)
    return client.post('/api/v1/vehicles', json=body, headers=headers)


def audit_detail(vehicle_id, action):
    with SessionLocal() as db:
        raw = db.execute(text('SELECT detail FROM security_audit WHERE action=:a AND target_id=:t ORDER BY id DESC LIMIT 1'),
                         {'a': action, 't': str(vehicle_id)}).scalar_one_or_none()
    return json.loads(raw) if raw else None


def test_a_new_vehicle_is_light_unless_the_manager_chooses_heavy(world):
    with TestClient(app) as client:
        headers = staff(client, world['admin_a'])
        plain = add_vehicle(client, headers, world, 'plain')
        assert plain.status_code == 201, plain.text
        assert plain.json()['vehicle_class'] == 'LV'
        heavy = add_vehicle(client, headers, world, 'heavy', vehicle_class='HV')
        assert heavy.status_code == 201, heavy.text
        assert heavy.json()['vehicle_class'] == 'HV'
        listed = {v['plate_number']: v['vehicle_class'] for v in client.get('/api/v1/vehicles', headers=headers).json()}
        assert listed[f'CLS-plain-{world["suffix"]}'] == 'LV' and listed[f'CLS-heavy-{world["suffix"]}'] == 'HV'
        assert audit_detail(heavy.json()['id'], 'vehicle.create') == {'vehicle_class': 'HV'}


@pytest.mark.parametrize('bad', ['XL', 'lv', 'HV ', '', 'heavy', 5])
def test_other_values_are_refused_on_create(world, bad):
    with TestClient(app) as client:
        reply = add_vehicle(client, staff(client, world['admin_a']), world, 'bad', vehicle_class=bad)
        assert reply.status_code == 422, reply.text


def test_changing_the_class_is_saved_and_audited(world):
    with TestClient(app) as client:
        headers = staff(client, world['admin_a'])
        vehicle = add_vehicle(client, headers, world, 'chg').json()
        reply = client.patch(f'/api/v1/vehicles/{vehicle["id"]}', json={'vehicle_class': 'HV'}, headers=headers)
        assert reply.status_code == 200, reply.text
        assert reply.json()['vehicle_class'] == 'HV'
        assert audit_detail(vehicle['id'], 'vehicle.update') == {'vehicle_class': 'HV'}
        # an edit that does not touch the class leaves it alone
        reply = client.patch(f'/api/v1/vehicles/{vehicle["id"]}', json={'make_model': 'Test truck 2'}, headers=headers)
        assert reply.status_code == 200 and reply.json()['vehicle_class'] == 'HV'
        assert audit_detail(vehicle['id'], 'vehicle.update') is None, 'an edit without a class change records no class'
        back = client.patch(f'/api/v1/vehicles/{vehicle["id"]}', json={'vehicle_class': 'LV'}, headers=headers)
        assert back.status_code == 200 and back.json()['vehicle_class'] == 'LV'


@pytest.mark.parametrize('bad', [None, 'XL', 'hv'])
def test_a_bad_class_on_edit_is_refused_and_nothing_changes(world, bad):
    with TestClient(app) as client:
        headers = staff(client, world['admin_a'])
        vehicle = add_vehicle(client, headers, world, 'badedit', vehicle_class='HV').json()
        reply = client.patch(f'/api/v1/vehicles/{vehicle["id"]}', json={'vehicle_class': bad}, headers=headers)
        assert reply.status_code == 422, reply.text
        with SessionLocal() as db:
            assert db.get(Vehicle, vehicle['id']).vehicle_class == 'HV'


def test_only_company_admins_of_the_same_company_may_change_it(world):
    with TestClient(app) as client:
        vehicle = add_vehicle(client, staff(client, world['admin_a']), world, 'who').json()
        manager = client.patch(f'/api/v1/vehicles/{vehicle["id"]}', json={'vehicle_class': 'HV'}, headers=staff(client, world['manager_a']))
        assert manager.status_code == 403, manager.text
        other = client.patch(f'/api/v1/vehicles/{vehicle["id"]}', json={'vehicle_class': 'HV'}, headers=staff(client, world['admin_b']))
        assert other.status_code in (403, 404), other.text
        with SessionLocal() as db:
            assert db.get(Vehicle, vehicle['id']).vehicle_class == 'LV'


def test_the_database_itself_refuses_a_wrong_class(world):
    with TestClient(app) as client:
        vehicle = add_vehicle(client, staff(client, world['admin_a']), world, 'db').json()
    with SessionLocal() as db:
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE vehicles SET vehicle_class='XL' WHERE id=:v"), {'v': vehicle['id']})
        db.rollback()
        with pytest.raises(IntegrityError):
            db.execute(text('UPDATE vehicles SET vehicle_class=NULL WHERE id=:v'), {'v': vehicle['id']})
        db.rollback()


def test_the_live_snapshot_carries_the_class(world):
    with TestClient(app) as client:
        headers = staff(client, world['admin_a'])
        add_vehicle(client, headers, world, 'livehv', vehicle_class='HV')
        add_vehicle(client, headers, world, 'livelv')
        reply = client.get('/api/v1/fleet/live-snapshot', headers=headers)
        assert reply.status_code == 200, reply.text
        classes = {p['plate']: p['vehicle_class'] for p in reply.json()['positions']}
        assert classes[f'CLS-livehv-{world["suffix"]}'] == 'HV' and classes[f'CLS-livelv-{world["suffix"]}'] == 'LV'
