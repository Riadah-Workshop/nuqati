"""The change log on a real PostgreSQL database: what changed and who changed it (docs/CHANGE_LOG.md).

Checks the triggers of migration 0017 through the API and with plain SQL: the signed-in account is recorded, an update lists only what
changed, secrets are hidden, a change made without the API is recorded with the database role, the log cannot be edited, every table
that should be logged is, and each reader sees only their company.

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
from sqlalchemy.exc import DBAPIError  # noqa: E402
from app import migrate  # noqa: E402
assert migrate.main(['upgrade']) == 0, 'migrations failed on the test database'
from app.main import app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.models import Company, User  # noqa: E402

PASSWORD = 'ChangeLogTestPassword2026'
HEADER = 'X-Nuqati-Company'


@pytest.fixture
def world():
    """Companies A and B with a company admin each, and a Super Admin."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': []}
    with SessionLocal() as db:
        for tag in ('a', 'b'):
            company = Company(name=f'Log {tag.upper()} {suffix}')
            db.add(company)
            db.flush()
            admin = User(company_id=company.id, role='company_admin', full_name=f'Admin {tag.upper()} {suffix}', email=f'log-admin-{tag}-{suffix}@test.invalid',
                         password_hash=hash_password(PASSWORD), is_active=True)
            db.add(admin)
            db.flush()
            out['user_ids'].append(admin.id)
            out[tag] = {'company': company.id, 'admin': {'id': admin.id, 'email': admin.email, 'name': admin.full_name}}
        boss = User(company_id=None, role='super_admin', full_name=f'Boss {suffix}', email=f'log-boss-{suffix}@test.invalid',
                    password_hash=hash_password(PASSWORD), is_active=True)
        db.add(boss)
        db.flush()
        out['user_ids'].append(boss.id)
        out['boss'] = {'id': boss.id, 'email': boss.email, 'name': boss.full_name}
        db.commit()
    yield out
    with SessionLocal() as db:
        companies = {'a': out['a']['company'], 'b': out['b']['company']}
        # tidy up without leaving the tidy-up itself in the log
        db.execute(text("SELECT set_config('nuqati.change_log_off', 'on', true), set_config('nuqati.change_log_prune', 'on', true)"))
        db.execute(text('DELETE FROM change_log WHERE company_id IN (:a, :b) OR actor_user_id = ANY(:u) OR row_id = ANY(:rows)'),
                   {**companies, 'u': out['user_ids'], 'rows': [str(i) for i in out['user_ids']] + [f'log_probe:{out["suffix"]}']})
        db.execute(text('DELETE FROM app_settings WHERE key LIKE :k'), {'k': f'%{out["suffix"]}%'})
        db.execute(text('DELETE FROM maintenance_schedules WHERE company_id IN (:a, :b)'), companies)
        db.execute(text('DELETE FROM odometer_readings WHERE company_id IN (:a, :b)'), companies)
        db.execute(text('DELETE FROM vehicles WHERE company_id IN (:a, :b)'), companies)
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


def log_rows(table, row_id):
    with SessionLocal() as db:
        return [dict(r) for r in db.execute(text('SELECT * FROM change_log WHERE table_name=:t AND row_id=:r ORDER BY id'), {'t': table, 'r': str(row_id)}).mappings()]


def add_vehicle(client, headers, world, tag='one'):
    reply = client.post('/api/v1/vehicles', headers=headers, json={'company_id': world['a']['company'], 'plate_number': f'LOG-{tag}-{world["suffix"]}', 'make_model': 'Hilux'})
    assert reply.status_code == 201, reply.text
    return reply.json()


def test_adding_changing_and_removing_through_the_api_is_recorded_with_the_account(world):
    admin = world['a']['admin']
    with TestClient(app) as client:
        headers = sign_in(client, admin)
        vehicle = add_vehicle(client, headers, world)
        changed = client.patch(f'/api/v1/vehicles/{vehicle["id"]}', headers=headers, json={'door_number': 'D-77'})
        assert changed.status_code == 200, changed.text
        again = client.patch(f'/api/v1/vehicles/{vehicle["id"]}', headers=headers, json={'door_number': 'D-77'})
        assert again.status_code == 200, again.text
    rows = log_rows('vehicles', vehicle['id'])
    assert [r['action'] for r in rows] == ['INSERT', 'UPDATE'], 'saving the same value again is not a change'
    added, updated = rows
    assert added['actor_user_id'] == admin['id'] and added['actor_label'] == f'{admin["name"]} · company_admin'
    assert added['company_id'] == world['a']['company'] and added['db_role']
    assert added['changes']['plate_number'] == vehicle['plate_number'] and added['changes']['make_model'] == 'Hilux'
    assert updated['changes']['door_number'] == [None, 'D-77'], 'before and after'
    assert 'plate_number' not in updated['changes'] and 'make_model' not in updated['changes'], 'an update lists only the columns that changed'
    assert updated['actor_user_id'] == admin['id']


def test_secrets_are_never_copied_but_the_change_is_recorded(world):
    admin = world['a']['admin']
    with SessionLocal() as db:
        db.execute(text('UPDATE users SET password_hash=:h, full_name=:n WHERE id=:i'), {'h': hash_password('AnotherPassword2026!'), 'n': admin['name'] + ' II', 'i': admin['id']})
        db.commit()
    rows = log_rows('users', admin['id'])
    created, changed = rows[0], rows[-1]
    assert created['action'] == 'INSERT' and created['changes']['password_hash'] == '[hidden]' and created['changes']['email'] == admin['email']
    assert changed['changes'] == {'password_hash': ['[hidden]', '[hidden]'], 'full_name': [admin['name'], admin['name'] + ' II']}
    with SessionLocal() as db:
        stored = db.execute(text('SELECT password_hash FROM users WHERE id=:i'), {'i': admin['id']}).scalar()
    assert stored and stored not in str(rows), 'the stored hash is nowhere in the log'


def test_a_change_made_without_the_api_is_recorded_with_the_database_role(world):
    key = f'log_probe:{world["suffix"]}'
    with engine.begin() as connection:
        connection.execute(text('INSERT INTO app_settings (key, value) VALUES (:k, :v)'), {'k': key, 'v': 'first'})
        connection.execute(text('UPDATE app_settings SET value=:v WHERE key=:k'), {'k': key, 'v': 'x' * 3000})
        connection.execute(text('INSERT INTO app_settings (key, value) VALUES (:k, :v)'), {'k': f'last_live_fix:{world["suffix"]}', 'v': '{}'})
        role = connection.execute(text('SELECT session_user')).scalar()
    rows = log_rows('app_settings', key)
    assert [r['action'] for r in rows] == ['INSERT', 'UPDATE']
    assert all(r['actor_user_id'] is None and r['actor_label'] is None and r['db_role'] == role for r in rows)
    assert rows[1]['changes'] == {'value': ['first', '[3000 characters]']}, 'a long value is replaced by its length'
    assert log_rows('app_settings', f'last_live_fix:{world["suffix"]}') == [], 'machine counters in app_settings are not logged'


def test_the_account_of_one_request_never_leaks_into_the_next(world):
    with TestClient(app) as client:
        add_vehicle(client, sign_in(client, world['a']['admin']), world, 'leak')
    # the pool hands the same connections to whoever comes next; with no signed-in account there must be no name on the change
    for _ in range(12):
        with engine.begin() as connection:
            assert connection.execute(text("SELECT current_setting('nuqati.actor_id', true)")).scalar() in (None, '')


def test_the_log_cannot_be_edited(world):
    with TestClient(app) as client:
        vehicle = add_vehicle(client, sign_in(client, world['a']['admin']), world, 'fixed')
    row = log_rows('vehicles', vehicle['id'])[0]
    for statement in ("UPDATE change_log SET actor_label='someone else' WHERE id=:i", 'DELETE FROM change_log WHERE id=:i'):
        with pytest.raises(DBAPIError, match='append-only'):
            with engine.begin() as connection:
                connection.execute(text(statement), {'i': row['id']})
    with pytest.raises(DBAPIError, match='append-only'):
        with engine.begin() as connection:
            connection.execute(text('TRUNCATE change_log'))
    assert log_rows('vehicles', vehicle['id'])[0]['actor_label'] == row['actor_label']


def test_every_table_is_either_logged_or_on_the_list_of_exclusions():
    with engine.begin() as connection:
        tables = set(connection.execute(text("SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r'")).scalars())
        logged = set(connection.execute(text("SELECT c.relname FROM pg_trigger g JOIN pg_class c ON c.oid=g.tgrelid WHERE g.tgname='nuqati_change_log'")).scalars())
        excluded = set(connection.execute(text('SELECT unnest(nuqati_change_log_excluded())')).scalars())
        assert connection.execute(text('SELECT nuqati_change_log_attach()')).scalar() == [], 'the migration run attaches every table'
    assert tables - logged - excluded == set(), 'a table is neither logged nor excluded'
    assert logged & excluded == set()
    for name in ('companies', 'users', 'drivers', 'vehicles', 'maintenance_schedules', 'odometer_readings', 'app_settings', 'vehicle_service_records',
                 'handover_assignments', 'company_subscriptions', 'announcements', 'recognition_awards'):
        assert name in logged, name
    for name in ('driver_locations', 'trips', 'driving_events', 'security_audit', 'change_log', 'user_mfa', 'mobile_tracking_heartbeat'):
        assert name in excluded and name not in logged, name


def test_each_reader_sees_only_their_company(world):
    a, b = world['a'], world['b']
    with TestClient(app) as client:
        vehicle = add_vehicle(client, sign_in(client, a['admin']), world, 'scope')
        as_a = client.get('/api/v1/change-log?table=vehicles', headers=sign_in(client, a['admin']))
        assert as_a.status_code == 200, as_a.text
        assert any(r['row_id'] == str(vehicle['id']) for r in as_a.json()) and {r['company_id'] for r in as_a.json()} == {a['company']}
        first = next(r for r in as_a.json() if r['row_id'] == str(vehicle['id']))
        assert first['action'] == 'INSERT' and first['company_name'].startswith('Log A') and first['changes']['plate_number'] == vehicle['plate_number']
        # the other company's admin, also when they name company A in the header
        as_b = client.get('/api/v1/change-log', headers=sign_in(client, b['admin'], a['company']))
        assert as_b.status_code == 200 and all(r['company_id'] == b['company'] for r in as_b.json())
        assert str(vehicle['plate_number']) not in as_b.text
        # a Super Admin working in B does not see A's changes; working in A, sees them; platform rows (no company) come with both
        in_b = client.get('/api/v1/change-log?limit=500', headers=sign_in(client, world['boss'], b['company'])).json()
        assert all(r['company_id'] in (b['company'], None) for r in in_b)
        in_a = client.get(f'/api/v1/change-log?table=vehicles&row_id={vehicle["id"]}', headers=sign_in(client, world['boss'], a['company'])).json()
        assert [r['action'] for r in in_a] == ['INSERT']
        none = client.get('/api/v1/change-log?limit=500', headers=sign_in(client, world['boss'], 'none')).json()
        assert all(r['company_id'] is None for r in none)
        # filters and bad input
        found = client.get(f'/api/v1/change-log?search={vehicle["plate_number"]}&action=INSERT', headers=sign_in(client, a['admin'])).json()
        assert [r['row_id'] for r in found] == [str(vehicle['id'])]
        tables = client.get('/api/v1/change-log/tables', headers=sign_in(client, a['admin'])).json()
        assert 'vehicles' in tables and 'driver_locations' not in tables
        for bad in ('action=DROP', 'table=vehicles;--', 'limit=0', 'limit=501', 'offset=-1', 'search=' + 'x' * 81):
            assert client.get(f'/api/v1/change-log?{bad}', headers=sign_in(client, a['admin'])).status_code == 422, bad


def test_only_admins_may_read_the_log(world):
    with SessionLocal() as db:
        manager = User(company_id=world['a']['company'], role='fleet_manager', full_name='Manager', email=f'log-manager-{world["suffix"]}@test.invalid',
                       password_hash=hash_password(PASSWORD), is_active=True)
        db.add(manager)
        db.commit()
        world['user_ids'].append(manager.id)
        who = {'email': manager.email}
    with TestClient(app) as client:
        assert client.get('/api/v1/change-log', headers=sign_in(client, who)).status_code == 403
        assert client.get('/api/v1/change-log/tables', headers=sign_in(client, who)).status_code == 403
        assert client.get('/api/v1/change-log').status_code == 401
