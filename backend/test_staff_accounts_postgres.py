"""Live checks of the accounts of a staff-only app (December 2026) on a real PostgreSQL database: taking access away ends every
session for good, an administrator sends a reset link or lifts a sign-in block, and a password an administrator chose must be
replaced (dashboard: refused by the server; driver: asked by the app, never refused by the server).
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_staff_accounts_postgres.py

Skipped when the variable is not set.
"""
import os
import re
import secrets
from urllib.parse import unquote, urlsplit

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
from app.auth import KEEP_COOKIE, encode_impersonation, encode_keep, encode_token, hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, User  # noqa: E402

PASSWORD = 'StaffAccountsTestPassword2026'
DRIVER_PASSWORD = 'DriverPassword2026'
IQAMA_URL = '/api/v1/auth/driver-iqama-login'


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


@pytest.fixture
def world():
    """Company A: a company admin, a fleet manager and a driver with an app login. Company B: a fleet manager. A Super Admin."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix}
    with SessionLocal() as db:
        a, b = Company(name='Staff A ' + suffix), Company(name='Staff B ' + suffix)
        db.add_all([a, b])
        db.flush()
        out['company_a'], out['company_b'] = a.id, b.id

        def person(company_id, role, tag):
            row = User(company_id=company_id, role=role, full_name=f'{tag} {suffix}', email=f'{tag}-{suffix}@test.invalid',
                       password_hash=hash_password(PASSWORD), is_active=True)
            db.add(row)
            db.flush()
            return row.id

        out['super'] = person(None, 'super_admin', 'super')
        out['admin_a'] = person(a.id, 'company_admin', 'admin-a')
        out['manager_a'] = person(a.id, 'fleet_manager', 'manager-a')
        out['manager_b'] = person(b.id, 'fleet_manager', 'manager-b')
        out['iqama'], out['phone'] = '2' + digits(9), '+9665' + digits(8)
        driver = Driver(company_id=a.id, full_name='Driver ' + suffix, phone=out['phone'], status='active')
        db.add(driver)
        db.flush()
        login = User(company_id=a.id, role='driver', full_name=driver.full_name, email=f'driver-{suffix}@login.nuqati.invalid',
                     password_hash=hash_password(DRIVER_PASSWORD), is_active=True)
        db.add(login)
        db.flush()
        db.add_all([DriverAccount(driver_id=driver.id, user_id=login.id),
                    DriverMetadata(driver_id=driver.id, id_number=out['iqama'], site_name='Site')])
        db.commit()
        out['driver'], out['driver_user'] = driver.id, login.id
    yield out
    with SessionLocal() as db:
        users = [out['super'], out['admin_a'], out['manager_a'], out['manager_b'], out['driver_user']]
        db.execute(text('DELETE FROM driver_accounts WHERE driver_id = :d'), {'d': out['driver']})
        db.execute(text('DELETE FROM driver_metadata WHERE driver_id = :d'), {'d': out['driver']})
        db.execute(text('DELETE FROM driver_device_sessions WHERE user_id = :u'), {'u': out['driver_user']})
        db.execute(text('DELETE FROM users WHERE id = ANY(:ids)'), {'ids': users})
        db.execute(text('DELETE FROM drivers WHERE id = :d'), {'d': out['driver']})
        db.execute(text('DELETE FROM companies WHERE id = ANY(:ids)'), {'ids': [out['company_a'], out['company_b']]})
        db.commit()


def bearer(user_id):
    """A dashboard token made the way the sign-in makes it (no password round trip, so no throttle is used up)."""
    with SessionLocal() as db:
        return {'Authorization': 'Bearer ' + encode_token(db.get(User, user_id))}


def keep_cookie(user_id):
    with SessionLocal() as db:
        return encode_keep(db.get(User, user_id))[0]


def own_ip(monkeypatch):
    """The throttle also counts per client address, shared by every test client: give each test its own."""
    ip = '198.51.100.' + str(20 + secrets.randbelow(200))
    monkeypatch.setattr('app.auth_limits._client_ip', lambda request: ip)
    return ip


def driver_body(world, device='a', password=DRIVER_PASSWORD, iqama=None):
    return {'iqama': iqama or world['iqama'], 'password': password, 'device_id': 'staff-accounts-installation-' + device * 12}


def flag(user_id):
    with SessionLocal() as db:
        return db.get(User, user_id).must_change_password


def set_flag(user_id, value=True):
    with SessionLocal() as db:
        db.get(User, user_id).must_change_password = value
        db.commit()


def test_a_deactivated_account_stays_signed_out_after_it_is_turned_on_again(world):
    manager = world['manager_a']
    with TestClient(app) as client:
        for deactivate in (lambda: client.patch(f'/api/v1/users/{manager}/deactivate', headers=bearer(world['admin_a'])),
                           lambda: client.patch(f'/api/v1/users/{manager}', json={'is_active': False}, headers=bearer(world['super']))):
            old, cookie = bearer(manager), keep_cookie(manager)
            assert client.get('/api/v1/auth/me', headers=old).status_code == 200
            assert deactivate().status_code == 200
            back = client.patch(f'/api/v1/users/{manager}', json={'is_active': True}, headers=bearer(world['super']))
            assert back.status_code == 200, back.text
            assert client.get('/api/v1/auth/me', headers=old).status_code == 401, 'an old token must not come back to life'
            kept = client.post('/api/v1/auth/web/refresh', headers={'X-Nuqati-Web': '1', 'Cookie': f'{KEEP_COOKIE}={cookie}'})
            assert kept.status_code == 401, 'nor an old "Keep me signed in" cookie'
            assert client.get('/api/v1/auth/me', headers=bearer(manager)).status_code == 200, 'a new sign-in works'
    with SessionLocal() as db:
        details = db.execute(text("SELECT detail FROM security_audit WHERE target_id = :t AND action IN ('user.deactivate', 'user.update')"
                                  " ORDER BY id"), {'t': str(manager)}).scalars().all()
    assert any('"sessions_ended":true' in (d or '') for d in details)


def test_a_driver_made_inactive_or_given_a_new_iqama_is_signed_out_for_good(world, monkeypatch):
    own_ip(monkeypatch)
    sa = bearer(world['super'])
    with TestClient(app) as client:
        first = client.post(IQAMA_URL, json=driver_body(world))
        assert first.status_code == 200, first.text
        access, refresh = first.json()['access_token'], first.json()['refresh_token']
        for status in ('inactive', 'archived'):
            assert client.patch(f"/api/v1/drivers/{world['driver']}", json={'status': status}, headers=sa).status_code == 200
            with SessionLocal() as db:
                assert db.get(DriverDeviceSession, world['driver_user']) is None, 'the phone reservation is removed'
            assert client.patch(f"/api/v1/drivers/{world['driver']}", json={'status': 'active'}, headers=sa).status_code == 200
            assert client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer ' + access}).status_code == 401
            assert client.post('/api/v1/auth/driver-refresh', json={'refresh_token': refresh}).status_code == 401
            # a new phone may sign in now: nothing holds the old one
            again = client.post(IQAMA_URL, json=driver_body(world, 'b' if status == 'inactive' else 'c'))
            assert again.status_code == 200, again.text
            access, refresh = again.json()['access_token'], again.json()['refresh_token']
        # the Iqama the driver signs in with changes: the session ends, the old Iqama no longer signs in, the new one does
        new_iqama = '2' + digits(9)
        assert client.patch(f"/api/v1/drivers/{world['driver']}", json={'id_number': new_iqama}, headers=sa).status_code == 200
        assert client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer ' + access}).status_code == 401
        assert client.post('/api/v1/auth/driver-refresh', json={'refresh_token': refresh}).status_code == 401
        assert client.post(IQAMA_URL, json=driver_body(world, 'd')).status_code == 401
        assert client.post(IQAMA_URL, json=driver_body(world, 'd', iqama=new_iqama)).status_code == 200
        # saving the same Iqama again changes nothing
        signed_in = client.post(IQAMA_URL, json=driver_body(world, 'd', iqama=new_iqama)).json()['access_token']
        assert client.patch(f"/api/v1/drivers/{world['driver']}", json={'id_number': new_iqama}, headers=sa).status_code == 200
        assert client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer ' + signed_in}).status_code == 200


def test_an_administrator_emails_a_reset_link_and_never_sees_it(world, monkeypatch):
    own_ip(monkeypatch)
    sent = []
    monkeypatch.setattr('app.features.auth_accounts._send_account_mail', lambda to, subject, body: sent.append((to, body)))
    monkeypatch.setenv('NUQATI_PUBLIC_ORIGIN', 'https://dashboard.test.invalid')
    manager, admin = world['manager_a'], bearer(world['admin_a'])
    url = f'/api/v1/users/{manager}/send-password-reset'
    with TestClient(app) as client:
        reply = client.post(url, headers=admin)
        assert reply.status_code == 200, reply.text
        assert set(reply.json()) == {'status', 'email'}, 'the link is never returned'
        assert len(sent) == 1 and sent[0][0] == f"manager-a-{world['suffix']}@test.invalid"
        token = unquote(re.search(r'\?reset=([^\s]+)', sent[0][1]).group(1))
        assert token not in reply.text
        assert client.post(url, headers=admin).status_code == 429, 'not twice within 2 minutes'
        # who may: a company admin for the fleet managers and representatives of the company only
        assert client.post(f"/api/v1/users/{world['manager_b']}/send-password-reset", headers=admin).status_code == 403
        assert client.post(f"/api/v1/users/{world['super']}/send-password-reset", headers=admin).status_code == 403
        assert client.post(f"/api/v1/users/{world['driver_user']}/send-password-reset", headers=admin).status_code == 403
        assert client.post(f"/api/v1/users/{world['admin_a']}/send-password-reset", headers=bearer(manager)).status_code == 403
        sa = bearer(world['super'])
        assert client.post(f"/api/v1/users/{world['driver_user']}/send-password-reset", headers=sa).status_code == 422
        assert client.post(f"/api/v1/users/{world['manager_b']}/send-password-reset", headers=sa).status_code == 200
        # the link works as "Forgot password?" does, and the password is now the person's own
        set_flag(manager)
        done = client.post('/api/v1/auth/password-reset/confirm', json={'token': token, 'new_password': 'MyOwnNewPassword2026'})
        assert done.status_code == 200, done.text
        assert flag(manager) is False
    with SessionLocal() as db:
        rows = db.execute(text("SELECT detail FROM security_audit WHERE action = 'auth.password_reset_sent' AND target_id = :t"),
                          {'t': str(manager)}).scalars().all()
    assert rows and not any(token in (r or '') for r in rows)


def test_an_administrator_lifts_a_sign_in_block(world, monkeypatch):
    own_ip(monkeypatch)
    email = f"manager-a-{world['suffix']}@test.invalid"
    admin = bearer(world['admin_a'])
    with TestClient(app) as client:
        statuses = [client.post('/api/v1/auth/login', json={'email': email, 'password': 'wrong'}).status_code for _ in range(11)]
        assert statuses[-1] == 429, statuses
        assert client.post('/api/v1/auth/login', json={'email': email, 'password': PASSWORD}).status_code == 429
        assert client.post(f"/api/v1/users/{world['manager_b']}/unlock-sign-in", headers=admin).status_code == 403
        unlocked = client.post(f"/api/v1/users/{world['manager_a']}/unlock-sign-in", headers=admin)
        assert unlocked.status_code == 200, unlocked.text
        assert unlocked.json()['cleared'] >= 2
        assert client.post('/api/v1/auth/login', json={'email': email, 'password': PASSWORD}).status_code == 200
        # a driver: the company admin unlocks from the driver's page
        statuses = [client.post(IQAMA_URL, json=driver_body(world, password='wrong-password-1')).status_code for _ in range(11)]
        assert statuses[-1] == 429, statuses
        assert client.post(IQAMA_URL, json=driver_body(world)).status_code == 429
        unlocked = client.post(f"/api/v1/drivers/{world['driver']}/unlock-sign-in", headers=admin)
        assert unlocked.status_code == 200, unlocked.text
        assert client.post(IQAMA_URL, json=driver_body(world)).status_code == 200
        assert client.post(f"/api/v1/drivers/{world['driver']}/unlock-sign-in", headers=bearer(world['manager_a'])).status_code == 403
    with SessionLocal() as db:
        assert db.execute(text("SELECT count(*) FROM security_audit WHERE action = 'auth.sign_in_unlocked' AND company_id = :c"),
                          {'c': world['company_a']}).scalar() == 2


def test_a_password_an_administrator_chose_must_be_replaced(world, monkeypatch):
    own_ip(monkeypatch)
    sa, admin = bearer(world['super']), bearer(world['admin_a'])
    email = f"new-{world['suffix']}@test.invalid"
    with TestClient(app) as client:
        made = client.post('/api/v1/users', headers=admin, json={'email': email, 'full_name': 'New Manager', 'password': PASSWORD,
                                                                 'role': 'fleet_manager'})
        assert made.status_code == 201, made.text
        new_id = made.json()['id']
        try:
            assert made.json()['must_change_password'] is True
            login = client.post('/api/v1/auth/login', json={'email': email, 'password': PASSWORD})
            assert login.status_code == 200 and login.json()['user']['must_change_password'] is True
            own = {'Authorization': 'Bearer ' + login.json()['access_token']}
            # only seeing oneself, changing the password and signing out
            assert client.get('/api/v1/auth/me', headers=own).json()['must_change_password'] is True
            refused = client.get('/api/v1/vehicles', headers=own)
            assert refused.status_code == 403 and 'password_change_required' in refused.json()['detail']
            assert refused.headers['x-nuqati-code'] == 'password_change_required'
            changed = client.post('/api/v1/account/password', headers=own,
                                  json={'current_password': PASSWORD, 'new_password': 'MyOwnManagerPassword2026'})
            assert changed.status_code == 200, changed.text
            assert flag(new_id) is False
            again = client.post('/api/v1/auth/login', json={'email': email, 'password': 'MyOwnManagerPassword2026'})
            assert again.json()['user']['must_change_password'] is False
            assert client.get('/api/v1/vehicles', headers={'Authorization': 'Bearer ' + again.json()['access_token']}).status_code == 200
        finally:
            with SessionLocal() as db:
                db.execute(text('DELETE FROM users WHERE id = :i'), {'i': new_id})
                db.commit()
        # a driver: the server marks it and the app asks, but never refuses the driver's requests meanwhile
        reset = client.post(f"/api/v1/drivers/{world['driver']}/reset-password", json={}, headers=admin)
        assert reset.status_code == 200, reset.text
        assert flag(world['driver_user']) is True
        temporary = reset.json()['temporary_password']
        login = client.post(IQAMA_URL, json=driver_body(world, password=temporary))
        assert login.status_code == 200, login.text
        assert login.json()['user']['must_change_password'] is True
        driver = {'Authorization': 'Bearer ' + login.json()['access_token']}
        assert client.get('/api/v1/auth/me', headers=driver).status_code == 200
        assert client.get('/api/v1/mobile/me', headers=driver).status_code == 200, 'a driver is never blocked by the flag'
        changed = client.post('/api/v1/mobile/change-password', headers=driver,
                              json={'current_password': temporary, 'new_password': 'DriverOwnPassword2026'})
        assert changed.status_code == 200, changed.text
        assert flag(world['driver_user']) is False
        # a Super Admin signed in as a flagged account is not stopped: the password is the person's to choose, not his
        set_flag(world['manager_a'])
        try:
            assert client.get('/api/v1/vehicles', headers=bearer(world['manager_a'])).status_code == 403
            with SessionLocal() as db:
                as_user = encode_impersonation(db.get(User, world['super']), db.get(User, world['manager_a']))
            assert client.get('/api/v1/vehicles', headers={'Authorization': 'Bearer ' + as_user}).status_code == 200
        finally:
            set_flag(world['manager_a'], False)


def test_onboarding_a_driver_marks_the_first_password_as_temporary(world):
    admin = bearer(world['admin_a'])
    with TestClient(app) as client:
        reply = client.post('/api/v1/drivers/onboard', headers=admin, json={
            'company_id': world['company_a'], 'full_name': 'Onboarded Driver', 'phone': '+9665' + digits(8), 'id_number': '2' + digits(9),
            'site_name': 'Site', 'initial_password': 'FirstPassword2026'})
        assert reply.status_code == 201, reply.text
        user_id, driver_id = reply.json()['user_id'], reply.json()['driver_id']
    try:
        assert flag(user_id) is True
    finally:
        with SessionLocal() as db:
            db.execute(text('DELETE FROM driver_accounts WHERE driver_id = :d'), {'d': driver_id})
            db.execute(text('DELETE FROM driver_metadata WHERE driver_id = :d'), {'d': driver_id})
            db.execute(text('DELETE FROM users WHERE id = :u'), {'u': user_id})
            db.execute(text('DELETE FROM drivers WHERE id = :d'), {'d': driver_id})
            db.commit()
