"""Live checks of the account type (company or individual) on a real PostgreSQL database: the default, choosing it when a super
administrator creates an account, changing it, who may do either, bad values, the database rule, what reaches the audit trail, and the
one rule that differs: a driver of an individual needs no site / department, a driver of a company still does.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_account_type_postgres.py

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
from app.models import Company, User  # noqa: E402

PASSWORD = 'AccountTypeTestPassword2026'


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


@pytest.fixture
def world():
    """A super administrator and an existing company (made the way every company was before the type existed) with a company admin.
    Accounts the tests create through the API are remembered in `created` and removed afterwards."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': [], 'created': []}
    with SessionLocal() as db:
        existing = Company(name='Type Existing ' + suffix)
        db.add(existing)
        db.flush()
        out['existing'] = existing.id
        for tag, company_id, role in (('super', None, 'super_admin'), ('admin_existing', existing.id, 'company_admin')):
            user = User(company_id=company_id, role=role, full_name=f'{tag} {suffix}', email=f'{tag}-{suffix}@test.invalid',
                        password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            out['user_ids'].append(user.id)
            out[tag] = {'id': user.id, 'email': user.email}
        db.commit()
    yield out
    with SessionLocal() as db:
        company_ids = [out['existing'], *out['created']]
        for company_id in company_ids:
            # people added through the API (drivers) and the rows that go with them
            db.execute(text('DELETE FROM driver_accounts WHERE driver_id IN (SELECT id FROM drivers WHERE company_id=:c)'), {'c': company_id})
            db.execute(text('DELETE FROM driver_metadata WHERE driver_id IN (SELECT id FROM drivers WHERE company_id=:c)'), {'c': company_id})
            db.execute(text("DELETE FROM app_settings WHERE key ~ :rx"), {'rx': f':{company_id}(:|$)'})
        db.execute(text('DELETE FROM users WHERE company_id = ANY(:c) OR id = ANY(:u)'), {'c': company_ids, 'u': out['user_ids']})
        db.execute(text('DELETE FROM drivers WHERE company_id = ANY(:c)'), {'c': company_ids})
        db.execute(text('DELETE FROM companies WHERE id = ANY(:c)'), {'c': company_ids})
        db.commit()


@pytest.fixture(autouse=True)
def fresh_throttle():
    with SessionLocal() as db:
        db.execute(text('DELETE FROM auth_attempt_buckets'))
        db.commit()


def sign_in(client, who):
    reply = client.post('/api/v1/auth/login', json={'email': who['email'], 'password': PASSWORD})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def create_account(client, headers, world, tag, **extra):
    reply = client.post('/api/v1/companies', json={'name': f'Type {tag} {world["suffix"]}', **extra}, headers=headers)
    if reply.status_code == 201:
        world['created'].append(reply.json()['id'])
    return reply


def audit_detail(company_id, action):
    with SessionLocal() as db:
        raw = db.execute(text('SELECT detail FROM security_audit WHERE action=:a AND target_id=:t ORDER BY id DESC LIMIT 1'),
                         {'a': action, 't': str(company_id)}).scalar_one_or_none()
    return json.loads(raw) if raw else None


def add_admin(world, company_id, role='company_admin'):
    """A staff login inside an account made through the API."""
    with SessionLocal() as db:
        tag = f'staff-{company_id}'
        user = User(company_id=company_id, role=role, full_name=f'{tag} {world["suffix"]}', email=f'{tag}-{world["suffix"]}@test.invalid',
                    password_hash=hash_password(PASSWORD), is_active=True)
        db.add(user)
        db.commit()
        return {'id': user.id, 'email': user.email}


def onboard(client, headers, company_id, **extra):
    body = {'company_id': company_id, 'full_name': 'Test Driver', 'phone': '+9665' + digits(8), 'id_number': '1' + digits(9),
            'initial_password': 'DriverStartPassword2026'}
    body.update(extra)
    return client.post('/api/v1/drivers/onboard', json=body, headers=headers)


def stored_site(driver_id):
    with SessionLocal() as db:
        return db.execute(text('SELECT site_name FROM driver_metadata WHERE driver_id=:d'), {'d': driver_id}).scalar_one()


def test_an_account_is_a_company_unless_the_super_admin_chooses_individual(world):
    with TestClient(app) as client:
        headers = sign_in(client, world['super'])
        plain = create_account(client, headers, world, 'plain')
        assert plain.status_code == 201, plain.text
        assert plain.json()['account_type'] == 'company'
        person = create_account(client, headers, world, 'person', account_type='individual')
        assert person.status_code == 201, person.text
        assert person.json()['account_type'] == 'individual'
        listed = {row['id']: row['account_type'] for row in client.get('/api/v1/companies', headers=headers).json()}
        assert listed[plain.json()['id']] == 'company' and listed[person.json()['id']] == 'individual'
        assert listed[world['existing']] == 'company', 'an account that existed before the type was added is a company'
        assert audit_detail(person.json()['id'], 'company.create') == {'account_type': 'individual'}


@pytest.mark.parametrize('bad', ['person', 'Company', 'INDIVIDUAL', '', 'individual ', 5, None])
def test_other_values_are_refused_on_create(world, bad):
    with TestClient(app) as client:
        reply = create_account(client, sign_in(client, world['super']), world, 'bad', account_type=bad)
        assert reply.status_code == 422, reply.text


def test_only_the_super_admin_creates_or_changes_an_account(world):
    with TestClient(app) as client:
        admin = sign_in(client, world['admin_existing'])
        assert create_account(client, admin, world, 'denied', account_type='individual').status_code == 403
        reply = client.patch(f'/api/v1/companies/{world["existing"]}', json={'name': 'Renamed ' + world['suffix'], 'account_type': 'individual'}, headers=admin)
        assert reply.status_code == 403, reply.text
        with SessionLocal() as db:
            assert db.get(Company, world['existing']).account_type == 'company'


def test_changing_the_type_is_saved_and_audited(world):
    with TestClient(app) as client:
        headers = sign_in(client, world['super'])
        company_id = create_account(client, headers, world, 'chg').json()['id']
        name = f'Type chg {world["suffix"]}'
        reply = client.patch(f'/api/v1/companies/{company_id}', json={'name': name, 'account_type': 'individual'}, headers=headers)
        assert reply.status_code == 200, reply.text
        assert reply.json()['account_type'] == 'individual'
        assert audit_detail(company_id, 'company.update') == {'logo_updated': False, 'account_type': 'individual'}
        # an edit that leaves the type out keeps it, and records no type
        reply = client.patch(f'/api/v1/companies/{company_id}', json={'name': name + ' 2'}, headers=headers)
        assert reply.status_code == 200 and reply.json()['account_type'] == 'individual'
        assert audit_detail(company_id, 'company.update') == {'logo_updated': False}
        # sending the type it already has is not a change
        reply = client.patch(f'/api/v1/companies/{company_id}', json={'name': name + ' 2', 'account_type': 'individual'}, headers=headers)
        assert reply.status_code == 200
        assert audit_detail(company_id, 'company.update') == {'logo_updated': False}
        back = client.patch(f'/api/v1/companies/{company_id}', json={'name': name, 'account_type': 'company'}, headers=headers)
        assert back.status_code == 200 and back.json()['account_type'] == 'company'
        bad = client.patch(f'/api/v1/companies/{company_id}', json={'name': name, 'account_type': 'person'}, headers=headers)
        assert bad.status_code == 422, bad.text


def test_the_database_itself_refuses_other_values(world):
    with SessionLocal() as db:
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE companies SET account_type='person' WHERE id=:c"), {'c': world['existing']})
        db.rollback()
        with pytest.raises(IntegrityError):
            db.execute(text("UPDATE companies SET account_type=NULL WHERE id=:c"), {'c': world['existing']})
        db.rollback()


def test_a_driver_of_an_individual_needs_no_site_but_a_company_driver_does(world):
    with TestClient(app) as client:
        headers = sign_in(client, world['super'])
        person_id = create_account(client, headers, world, 'solo', account_type='individual').json()['id']
        company_id = create_account(client, headers, world, 'firm').json()['id']
        # individual: no site sent at all, and an empty one, are both fine; a given one is kept
        none = onboard(client, headers, person_id)
        assert none.status_code == 201, none.text
        assert stored_site(none.json()['driver_id']) == ''
        blank = onboard(client, headers, person_id, site_name='  ')
        assert blank.status_code == 201, blank.text
        assert stored_site(blank.json()['driver_id']) == ''
        given = onboard(client, headers, person_id, site_name='Garage')
        assert given.status_code == 201, given.text
        assert stored_site(given.json()['driver_id']) == 'Garage'
        # company: still required, and too short is still refused
        for site in (None, '', ' ', 'A'):
            extra = {} if site is None else {'site_name': site}
            reply = onboard(client, headers, company_id, **extra)
            assert reply.status_code == 422, (site, reply.text)
        ok = onboard(client, headers, company_id, site_name='North')
        assert ok.status_code == 201, ok.text
        assert stored_site(ok.json()['driver_id']) == 'North'


def test_the_person_running_an_individual_account_can_add_drivers_too(world):
    with TestClient(app) as client:
        person_id = create_account(client, sign_in(client, world['super']), world, 'own', account_type='individual').json()['id']
        owner = sign_in(client, add_admin(world, person_id))
        reply = onboard(client, owner, person_id)
        assert reply.status_code == 201, reply.text
        assert stored_site(reply.json()['driver_id']) == ''
        # and still only inside their own account
        other = onboard(client, owner, world['existing'], site_name='North')
        assert other.status_code == 403, other.text
