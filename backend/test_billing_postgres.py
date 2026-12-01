"""Live checks of subscriptions on a real PostgreSQL database: the switch (off by default), the trial, the invoice, marking it paid, the pause
of changes for a company that has not paid (and who is never paused), choosing monthly / quarterly / yearly, cancelling, the settings of one
company, the audit trail, and everything going away with the company.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_billing_postgres.py

Skipped when the variable is not set. Time is moved by changing the stored dates (the trial end, the invoice period), never by changing
the clock, so what is checked is what the application really reads.
"""
import os
import re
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
from app.billing_logic import LOCKED_MESSAGE  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, User, Vehicle  # noqa: E402

PASSWORD = 'BillingTestPassword2026'
PASSWORD_HASH = hash_password(PASSWORD)
RESET = ("UPDATE billing_config SET enabled = false, enabled_since = NULL, currency = 'SAR', trial_days = 14, price_per_vehicle_month = 0, "
         "discount_quarterly_pct = 0, discount_yearly_pct = 0, tax_pct = 0, grace_days = 7, invoice_lead_days = 7, updated_by = NULL WHERE id = 1")
PRICING = {'enabled': True, 'currency': 'SAR', 'trial_days': 14, 'price_per_vehicle_month': '20.00', 'discount_quarterly_pct': '5',
           'discount_yearly_pct': '15', 'tax_pct': '15', 'grace_days': 7, 'invoice_lead_days': 7}


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


def run(sql, **params):
    with SessionLocal() as db:
        db.execute(text(sql), params)
        db.commit()


def value(sql, **params):
    with SessionLocal() as db:
        return db.execute(text(sql), params).scalar_one()


@pytest.fixture(autouse=True)
def billing_is_reset():
    """Billing is global, so every test starts and ends with it switched off and at its defaults."""
    run("INSERT INTO billing_config (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    run(RESET)
    yield
    run(RESET)


@pytest.fixture(autouse=True)
def fresh_throttle():
    run('DELETE FROM auth_attempt_buckets')


@pytest.fixture
def world():
    """Company A: a company administrator, a fleet manager, a representative, a driver and three vehicles. Company B: an administrator and
    a vehicle. Plus a super administrator."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': [], 'driver_ids': [], 'vehicle_ids': []}
    with SessionLocal() as db:
        company_a, company_b = Company(name='Billing A ' + suffix), Company(name='Billing B ' + suffix)
        db.add_all([company_a, company_b])
        db.flush()
        out['company_a'], out['company_b'] = company_a.id, company_b.id

        def person(company, role, tag):
            user = User(company_id=company.id if company else None, role=role, full_name=f'{tag} {suffix}', email=f'{tag}-{suffix}@test.invalid',
                        password_hash=PASSWORD_HASH, is_active=True)
            db.add(user)
            db.flush()
            out['user_ids'].append(user.id)
            out[tag] = {'id': user.id, 'email': user.email}

        person(company_a, 'company_admin', 'admin_a')
        person(company_a, 'fleet_manager', 'manager_a')
        person(company_a, 'representative', 'rep_a')
        person(company_b, 'company_admin', 'admin_b')
        person(None, 'super_admin', 'super')

        driver = Driver(company_id=company_a.id, full_name='Driver ' + suffix, phone='+9665' + digits(8), status='active')
        db.add(driver)
        db.flush()
        out['driver_ids'].append(driver.id)
        iqama = '1' + digits(9)
        db.add(DriverMetadata(driver_id=driver.id, id_number=iqama, site_name='North'))
        driver_user = User(company_id=company_a.id, role='driver', full_name=driver.full_name, email=f'drv-{suffix}@test.invalid',
                           password_hash=PASSWORD_HASH, is_active=True)
        db.add(driver_user)
        db.flush()
        db.add(DriverAccount(driver_id=driver.id, user_id=driver_user.id))
        out['user_ids'].append(driver_user.id)
        out['driver'] = {'id': driver.id, 'iqama': iqama}

        def vehicle(company, tag):
            row = Vehicle(company_id=company.id, plate_number=f'BIL-{tag}-{suffix}', make_model='Test car')
            db.add(row)
            db.flush()
            out['vehicle_ids'].append(row.id)
            return row.id

        out['v_a'], out['v_a2'], out['v_a3'] = vehicle(company_a, 'a1'), vehicle(company_a, 'a2'), vehicle(company_a, 'a3')
        out['v_b'] = vehicle(company_b, 'b1')
        db.commit()
    yield out
    with SessionLocal() as db:
        db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id = ANY(:v)'), {'v': out['vehicle_ids']})
        db.execute(text('DELETE FROM vehicles WHERE id = ANY(:v)'), {'v': out['vehicle_ids']})
        for driver_id in out['driver_ids']:
            db.execute(text('DELETE FROM driver_accounts WHERE driver_id=:d'), {'d': driver_id})
            db.execute(text('DELETE FROM driver_metadata WHERE driver_id=:d'), {'d': driver_id})
        for user_id in out['user_ids']:
            session = db.get(DriverDeviceSession, user_id)
            if session:
                db.delete(session)
        db.flush()
        for user_id in out['user_ids']:
            user = db.get(User, user_id)
            if user:
                db.delete(user)
        db.flush()
        for driver_id in out['driver_ids']:
            row = db.get(Driver, driver_id)
            if row:
                db.delete(row)
        db.flush()
        for company_id in (out['company_a'], out['company_b']):
            company = db.get(Company, company_id)
            if company:
                db.delete(company)
        db.commit()


def staff(client, who):
    reply = client.post('/api/v1/auth/login', json={'email': who['email'], 'password': PASSWORD})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def driver_login(client, world):
    reply = client.post('/api/v1/auth/driver-iqama-login', json={'iqama': world['driver']['iqama'], 'password': PASSWORD,
                                                                'device_id': f'billing-test-phone-{world["suffix"]}-2026'})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def switch_on(client, super_headers, **changes):
    reply = client.put('/api/v1/billing/config', json={**PRICING, **changes}, headers=super_headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


def status(client, headers, company_id=None):
    reply = client.get('/api/v1/billing/status' + (f'?company_id={company_id}' if company_id else ''), headers=headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


def edit_vehicle(client, vehicle_id, headers, name='Edited'):
    return client.patch(f'/api/v1/vehicles/{vehicle_id}', json={'make_model': name}, headers=headers)


def start_trial_in(company_id, days):
    """Move the end of the trial (the subscription row is made first if it does not exist yet)."""
    run("UPDATE company_subscriptions SET trial_ends_at = CURRENT_TIMESTAMP + make_interval(days => :d) WHERE company_id = :c",
        d=days, c=company_id)


# ---- off by default --------------------------------------------------------------------------------------------------

def test_billing_is_off_by_default_and_nothing_is_paused_or_asked_for(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        config = client.get('/api/v1/billing/config', headers=super_headers).json()
        assert config['enabled'] is False and config['enabled_since'] is None and config['price_per_vehicle_month'] == '0.00'
        assert status(client, admin) == {'enabled': False, 'status': 'disabled', 'locked': False, 'currency': 'SAR'}
        assert client.get('/api/v1/billing/invoices', headers=admin).json() == []
        assert edit_vehicle(client, world['v_a'], admin).status_code == 200
        for path, body in (('/api/v1/billing/plan', {'billing_period': 'yearly'}), ('/api/v1/billing/cancel', {}), ('/api/v1/billing/resume', {})):
            method = client.put if path.endswith('plan') else client.post
            reply = method(path, json=body, headers=admin)
            assert reply.status_code == 409 and reply.json()['detail'] == 'Billing is not switched on.', path
        companies = client.get('/api/v1/billing/companies', headers=super_headers).json()
        assert companies['enabled'] is False and {row['company_id'] for row in companies['companies']} >= {world['company_a'], world['company_b']}
        assert value('SELECT count(*) FROM company_subscriptions WHERE company_id = :c', c=world['company_a']) == 0, 'nothing is made while it is off'


# ---- the settings ----------------------------------------------------------------------------------------------------

def test_only_a_super_administrator_reads_and_changes_the_settings_and_a_bad_value_is_refused_in_words(world):
    with TestClient(app) as client:
        super_headers = staff(client, world['super'])
        for who in ('admin_a', 'manager_a', 'rep_a'):
            headers = staff(client, world[who])
            assert client.get('/api/v1/billing/config', headers=headers).status_code == 403, who
            assert client.put('/api/v1/billing/config', json={'enabled': True}, headers=headers).status_code == 403, who
            assert client.get('/api/v1/billing/companies', headers=headers).status_code == 403, who
        assert client.get('/api/v1/billing/config').status_code == 401
        saved = switch_on(client, super_headers)
        assert saved['enabled'] is True and saved['enabled_since'] is not None and saved['price_per_vehicle_month'] == '20.00'
        assert saved['discount_yearly_pct'] == '15.00' and saved['tax_pct'] == '15.00' and saved['trial_days'] == 14
        assert client.get('/api/v1/billing/config', headers=super_headers).json() == saved
        since = saved['enabled_since']
        client.put('/api/v1/billing/config', json={'enabled': False}, headers=super_headers)
        again = client.put('/api/v1/billing/config', json={'enabled': True, 'trial_days': 30}, headers=super_headers).json()
        assert again['enabled_since'] == since and again['trial_days'] == 30, 'the first day billing was switched on is never moved'
        for body, sentence in (({'trial_days': -1}, 'whole number'), ({'price_per_vehicle_month': 'abc'}, 'amount'), ({'currency': 'SA'}, 'three-letter'),
                               ({'discount_yearly_pct': 95}, 'more than'), ({'tax_pct': 'x'}, 'number from 0'), ({'grace_days': 1.5}, 'whole number')):
            reply = client.put('/api/v1/billing/config', json=body, headers=super_headers)
            assert reply.status_code == 422 and sentence in str(reply.json()['detail']), (body, reply.text)
        assert client.put('/api/v1/billing/config', json={'enabled': 'yes'}, headers=super_headers).status_code == 422
        assert client.put('/api/v1/billing/config', json={'surprise': 1}, headers=super_headers).status_code == 422
        assert client.get('/api/v1/billing/config', headers=super_headers).json() == again, 'a refused change changes nothing'


# ---- trial, invoice, payment -----------------------------------------------------------------------------------------

def test_a_new_company_has_a_trial_then_gets_an_invoice_for_its_vehicles_and_is_active_when_it_is_paid(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        first = status(client, admin)
        assert (first['status'], first['locked'], first['vehicles'], first['billing_period']) == ('trialing', False, 3, 'monthly')
        assert first['days_left'] in (13, 14) and first['open_invoice'] is None
        assert first['quotes']['monthly']['total'] == '69.00'            # 3 x 20 = 60, tax 9
        assert first['quotes']['quarterly']['total'] == '196.65'         # 180 less 5 % = 171, tax 25.65
        assert first['quotes']['yearly']['total'] == '703.80'            # 720 less 15 % = 612, tax 91.80
        # three days before the trial ends the invoice for the first month is issued
        start_trial_in(world['company_a'], 3)
        later = status(client, admin)
        invoice = later['open_invoice']
        assert later['status'] == 'trialing' and invoice['status'] == 'open'
        assert re.fullmatch(r'NQ-\d{4}-\d{6}', invoice['number'])
        assert (invoice['vehicles'], invoice['unit_price'], invoice['months'], invoice['subtotal'], invoice['tax'], invoice['total'], invoice['currency']) \
            == (3, '20.00', 1, '60.00', '9.00', '69.00', 'SAR')
        assert status(client, admin)['open_invoice']['id'] == invoice['id'], 'asking again does not issue it again'
        listed = client.get('/api/v1/billing/invoices', headers=admin).json()
        assert [row['id'] for row in listed] == [invoice['id']]
        # the money arrives
        paid = client.post(f"/api/v1/billing/invoices/{invoice['id']}/mark-paid", json={'method': 'bank_transfer', 'reference': 'TRX 8890'}, headers=super_headers)
        assert paid.status_code == 200, paid.text
        assert paid.json()['open_invoice'] is None
        row = client.get('/api/v1/billing/invoices', headers=admin).json()[0]
        assert (row['status'], row['paid_method'], row['paid_reference']) == ('paid', 'bank_transfer', 'TRX 8890') and row['paid_at']
        # ten days later the trial is over and the paid month covers today
        run("UPDATE company_subscriptions SET trial_ends_at = trial_ends_at - interval '10 days' WHERE company_id = :c", c=world['company_a'])
        run("UPDATE billing_invoices SET period_start = period_start - interval '10 days', period_end = period_end - interval '10 days', "
            "due_at = due_at - interval '10 days' WHERE company_id = :c", c=world['company_a'])
        active = status(client, admin)
        assert (active['status'], active['locked']) == ('active', False) and active['days_left'] >= 19 and active['open_invoice'] is None


def test_an_invoice_of_zero_is_paid_at_once(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers, price_per_vehicle_month='0')
        status(client, admin)
        start_trial_in(world['company_a'], 2)
        shown = status(client, admin)
        assert shown['open_invoice'] is None
        row = client.get('/api/v1/billing/invoices', headers=admin).json()[0]
        assert (row['status'], row['total'], row['paid_method']) == ('paid', '0.00', 'no_charge')


def test_a_company_that_existed_before_billing_gets_its_trial_from_the_day_billing_started(world):
    run("UPDATE companies SET created_at = CURRENT_TIMESTAMP - interval '400 days' WHERE id = :c", c=world['company_a'])
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        shown = status(client, admin)
        assert (shown['status'], shown['locked']) == ('trialing', False) and shown['days_left'] in (13, 14)


# ---- the pause -------------------------------------------------------------------------------------------------------

def test_a_company_that_has_not_paid_can_look_but_not_change_and_is_free_again_when_it_pays(world):
    with TestClient(app) as client:
        admin, manager, super_headers = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['super'])
        other_admin, driver = staff(client, world['admin_b']), driver_login(client, world)
        switch_on(client, super_headers)
        status(client, admin)
        assert edit_vehicle(client, world['v_a'], admin, 'During the trial').status_code == 200
        start_trial_in(world['company_a'], -30)                      # the trial ended 30 days ago and nothing was paid
        shown = status(client, admin)
        assert (shown['status'], shown['locked']) == ('locked', True) and shown['open_invoice'] is not None
        # changes are paused, with the sentence that says what still works
        refused = edit_vehicle(client, world['v_a'], admin, 'Paused')
        assert refused.status_code == 402 and refused.json()['detail'] == LOCKED_MESSAGE
        assert edit_vehicle(client, world['v_a'], manager).status_code == 402, 'every manager of the company, whatever the route would answer'
        assert value('SELECT make_model FROM vehicles WHERE id = :v', v=world['v_a']) == 'During the trial'
        # ... looking, billing and signing in are not
        assert client.get('/api/v1/vehicles', headers=admin).status_code == 200
        assert client.get('/api/v1/billing/invoices', headers=manager).status_code == 200
        assert client.put('/api/v1/billing/plan', json={'billing_period': 'quarterly'}, headers=admin).status_code == 200
        assert client.post('/api/v1/auth/login', json={'email': world['admin_a']['email'], 'password': PASSWORD}).status_code == 200
        # ... and nobody else is paused
        assert edit_vehicle(client, world['v_a'], super_headers, 'By the super administrator').status_code == 200
        assert edit_vehicle(client, world['v_b'], other_admin, 'Another company').status_code == 200
        assert edit_vehicle(client, world['v_a'], driver).status_code == 403, 'a driver is told "no permission" as before, never "payment required"'
        # paying the open invoice lifts the pause
        invoice = status(client, admin)['open_invoice']
        assert client.post(f"/api/v1/billing/invoices/{invoice['id']}/mark-paid", json={'method': 'cash'}, headers=super_headers).status_code == 200
        paid_now = status(client, admin)
        assert (paid_now['status'], paid_now['locked']) == ('active', False)
        assert edit_vehicle(client, world['v_a'], admin, 'Paid again').status_code == 200


def test_a_free_company_is_never_paused_and_the_switch_off_lifts_every_pause(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        status(client, admin)
        start_trial_in(world['company_a'], -60)
        assert edit_vehicle(client, world['v_a'], admin).status_code == 402
        exempt = client.put(f"/api/v1/billing/companies/{world['company_a']}", json={'exempt': True}, headers=super_headers)
        assert exempt.status_code == 200 and exempt.json()['status'] == 'exempt'
        assert edit_vehicle(client, world['v_a'], admin, 'Free').status_code == 200
        client.put(f"/api/v1/billing/companies/{world['company_a']}", json={'exempt': False}, headers=super_headers)
        assert edit_vehicle(client, world['v_a'], admin).status_code == 402
        client.put('/api/v1/billing/config', json={'enabled': False}, headers=super_headers)
        assert edit_vehicle(client, world['v_a'], admin, 'Billing off').status_code == 200


# ---- choosing a period, cancelling ----------------------------------------------------------------------------------

def test_choosing_a_period_replaces_the_invoice_that_has_not_started_and_uses_the_discount(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        status(client, admin)
        start_trial_in(world['company_a'], 3)
        first = status(client, admin)['open_invoice']
        assert first['months'] == 1 and first['total'] == '69.00'
        changed = client.put('/api/v1/billing/plan', json={'billing_period': 'yearly'}, headers=admin)
        assert changed.status_code == 200, changed.text
        second = changed.json()['open_invoice']
        assert changed.json()['billing_period'] == 'yearly'
        assert (second['months'], second['discount_pct'], second['subtotal'], second['tax'], second['total']) == (12, '15.00', '612.00', '91.80', '703.80')
        rows = client.get('/api/v1/billing/invoices', headers=admin).json()
        assert sorted(r['status'] for r in rows) == ['open', 'void'] and next(r for r in rows if r['status'] == 'void')['void_reason'] == 'billing period changed'
        assert client.put('/api/v1/billing/plan', json={'billing_period': 'weekly'}, headers=admin).status_code == 422
        assert client.put('/api/v1/billing/plan', json={'billing_period': 'monthly'}, headers=staff(client, world['manager_a'])).status_code == 403


def test_cancelling_keeps_what_was_paid_for_stops_new_invoices_and_can_be_undone(world):
    with TestClient(app) as client:
        admin, manager, super_headers = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        status(client, admin)
        start_trial_in(world['company_a'], 3)
        invoice = status(client, admin)['open_invoice']
        assert client.post('/api/v1/billing/cancel', json={}, headers=manager).status_code == 403, 'only the company administrator'
        cancelled = client.post('/api/v1/billing/cancel', json={}, headers=admin)
        assert cancelled.status_code == 200 and cancelled.json()['cancel_at_period_end'] is True
        assert cancelled.json()['open_invoice'] is None, 'the invoice that had not started is cancelled with it'
        assert client.get('/api/v1/billing/invoices', headers=admin).json()[0]['status'] == 'void'
        assert status(client, admin)['status'] == 'trialing'
        resumed = client.post('/api/v1/billing/resume', json={}, headers=admin)
        assert resumed.status_code == 200 and resumed.json()['cancel_at_period_end'] is False
        assert resumed.json()['open_invoice'] is not None and resumed.json()['open_invoice']['id'] != invoice['id']
        # once the trial is over a cancelled company is closed without grace days
        client.post('/api/v1/billing/cancel', json={}, headers=admin)
        start_trial_in(world['company_a'], -1)
        closed = status(client, admin)
        assert (closed['status'], closed['locked']) == ('canceled', True)


# ---- who sees what ----------------------------------------------------------------------------------------------------

def test_a_company_sees_only_its_own_billing_and_a_super_administrator_names_the_company(world):
    with TestClient(app) as client:
        admin, rep, super_headers = staff(client, world['admin_a']), staff(client, world['rep_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        assert status(client, admin)['vehicles'] == 3 and status(client, rep)['vehicles'] == 3
        assert client.get(f"/api/v1/billing/status?company_id={world['company_b']}", headers=admin).status_code == 403
        assert client.get(f"/api/v1/billing/invoices?company_id={world['company_b']}", headers=admin).status_code == 403
        assert client.get('/api/v1/billing/invoices', headers=rep).status_code == 403, 'a representative sees the status, not the invoices'
        assert status(client, super_headers, world['company_b'])['vehicles'] == 1
        assert client.get('/api/v1/billing/status', headers=super_headers).status_code == 422
        assert client.get('/api/v1/billing/status?company_id=2000000000', headers=super_headers).status_code == 404
        assert client.get('/api/v1/billing/status', headers=driver_login(client, world)).status_code == 403


def test_the_super_administrator_sees_every_company_with_where_it_stands(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        status(client, admin)
        start_trial_in(world['company_a'], 3)
        listing = client.get('/api/v1/billing/companies', headers=super_headers).json()
        assert listing['enabled'] is True and listing['currency'] == 'SAR'
        mine = {row['company_id']: row for row in listing['companies']}
        a, b = mine[world['company_a']], mine[world['company_b']]
        assert (a['status'], a['vehicles'], a['open_invoice']['total']) == ('trialing', 3, '69.00')
        assert (b['status'], b['vehicles'], b['open_invoice']) == ('trialing', 1, None)


# ---- the settings of one company -------------------------------------------------------------------------------------

def test_a_company_can_have_its_own_price_its_trial_extended_or_billing_started_again(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        url = f"/api/v1/billing/companies/{world['company_a']}"
        assert client.put(url, json={'exempt': True}, headers=admin).status_code == 403
        assert client.put(url, json={'exempt': True}, headers=super_headers).status_code == 409, 'billing must be on first'
        switch_on(client, super_headers)
        own = client.put(url, json={'price_per_vehicle_month': '12.50', 'note': 'agreed by phone'}, headers=super_headers).json()
        assert own['unit_price'] == '12.50' and own['has_own_price'] is True and own['quotes']['monthly']['subtotal'] == '37.50'
        assert client.put(url, json={'clear_price': True}, headers=super_headers).json()['unit_price'] == '20.00'
        before = value('SELECT trial_ends_at FROM company_subscriptions WHERE company_id = :c', c=world['company_a'])
        client.put(url, json={'trial_extend_days': 10}, headers=super_headers)
        after = value('SELECT trial_ends_at FROM company_subscriptions WHERE company_id = :c', c=world['company_a'])
        assert 9.9 < (after - before).total_seconds() / 86400 < 10.1
        assert client.put(url, json={'restart': True, 'trial_extend_days': 5}, headers=super_headers).status_code == 422
        assert client.put(url, json={'trial_extend_days': 0}, headers=super_headers).status_code == 422
        assert client.put(url, json={'price_per_vehicle_month': '-3'}, headers=super_headers).status_code == 422
        assert client.put(url, json={'billing_period': 'weekly'}, headers=super_headers).status_code == 422
        # a company that was locked comes back: its unpaid invoice is cancelled and billing starts from now
        status(client, admin)
        start_trial_in(world['company_a'], -45)
        assert status(client, admin)['locked'] is True and status(client, admin)['open_invoice'] is not None
        back = client.put(url, json={'restart': True}, headers=super_headers)
        assert back.status_code == 200, back.text
        assert back.json()['locked'] is False and back.json()['status'] in ('trialing', 'past_due')
        rows = client.get('/api/v1/billing/invoices', headers=admin).json()
        assert any(r['status'] == 'void' and r['void_reason'] == 'trial or start date changed' for r in rows)
        assert client.put('/api/v1/billing/companies/2000000000', json={'exempt': True}, headers=super_headers).status_code == 404


# ---- payments and cancelling an invoice -------------------------------------------------------------------------------

def test_marking_paid_and_cancelling_an_invoice_follow_their_rules(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        status(client, admin)
        start_trial_in(world['company_a'], 3)
        invoice = status(client, admin)['open_invoice']
        pay, void = f"/api/v1/billing/invoices/{invoice['id']}/mark-paid", f"/api/v1/billing/invoices/{invoice['id']}/void"
        assert client.post(pay, json={'method': 'cash'}, headers=admin).status_code == 403
        assert client.post(void, json={'reason': 'x'}, headers=admin).status_code == 403
        assert client.post(pay, json={'method': 'bitcoin'}, headers=super_headers).status_code == 422
        assert client.post(pay, json={'method': 'cash', 'reference': 'a\nb'}, headers=super_headers).status_code == 422
        assert client.post(void, json={'reason': '   '}, headers=super_headers).status_code == 422
        assert client.post('/api/v1/billing/invoices/2000000000/mark-paid', json={'method': 'cash'}, headers=super_headers).status_code == 404
        assert client.post(pay, json={'method': 'card', 'reference': 'gateway-1'}, headers=super_headers).status_code == 200
        twice = client.post(pay, json={'method': 'cash'}, headers=super_headers)
        assert twice.status_code == 409 and twice.json()['detail'] == 'This invoice is already paid.'
        assert client.post(void, json={'reason': 'mistake'}, headers=super_headers).status_code == 409, 'a paid invoice is never cancelled'
        assert value('SELECT paid_method FROM billing_invoices WHERE id = :i', i=invoice['id']) == 'card'


def test_an_open_invoice_can_be_cancelled_with_a_reason_and_then_cannot_be_paid_and_the_period_is_invoiced_again(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        status(client, admin)
        start_trial_in(world['company_a'], 3)
        invoice = status(client, admin)['open_invoice']
        gone = client.post(f"/api/v1/billing/invoices/{invoice['id']}/void", json={'reason': 'wrong vehicle count'}, headers=super_headers)
        assert gone.status_code == 200 and gone.json()['open_invoice'] is None
        assert value('SELECT void_reason FROM billing_invoices WHERE id = :i', i=invoice['id']) == 'wrong vehicle count'
        cannot = client.post(f"/api/v1/billing/invoices/{invoice['id']}/mark-paid", json={'method': 'cash'}, headers=super_headers)
        assert cannot.status_code == 409 and 'cancelled' in cannot.json()['detail']
        again = status(client, admin)['open_invoice']
        assert again is not None and again['id'] != invoice['id'] and again['period_start'] == invoice['period_start'], 'a cancelled period is invoiced again'


# ---- the audit trail and the database --------------------------------------------------------------------------------

def test_the_audit_trail_names_what_changed_and_never_the_payment_reference(world):
    with TestClient(app) as client:
        admin, super_headers = staff(client, world['admin_a']), staff(client, world['super'])
        switch_on(client, super_headers)
        status(client, admin)
        start_trial_in(world['company_a'], 3)
        invoice = status(client, admin)['open_invoice']
        client.put('/api/v1/billing/plan', json={'billing_period': 'quarterly'}, headers=admin)
        invoice = status(client, admin)['open_invoice']
        client.post(f"/api/v1/billing/invoices/{invoice['id']}/mark-paid", json={'method': 'bank_transfer', 'reference': 'SECRET-REF-48151623'}, headers=super_headers)
        client.post('/api/v1/billing/cancel', json={}, headers=admin)
        with SessionLocal() as db:
            rows = db.execute(text("SELECT action, actor_user_id, company_id, target_type, detail FROM security_audit WHERE action LIKE 'billing.%' "
                                   "AND (company_id = :c OR target_type = 'billing') ORDER BY id DESC LIMIT 10"), {'c': world['company_a']}).mappings().all()
            everything = db.execute(text("SELECT coalesce(string_agg(coalesce(detail, ''), ' '), '') FROM security_audit")).scalar_one()
        actions = [r['action'] for r in rows]
        for expected in ('billing.config_set', 'billing.plan_set', 'billing.invoice_paid', 'billing.cancel'):
            assert expected in actions, actions
        paid = next(r for r in rows if r['action'] == 'billing.invoice_paid')
        assert paid['actor_user_id'] == world['super']['id'] and paid['company_id'] == world['company_a'] and paid['target_type'] == 'invoice'
        assert invoice['number'] in paid['detail'] and '"method":"bank_transfer"' in paid['detail'] and '"total":"' in paid['detail']
        assert 'SECRET-REF-48151623' not in everything
        config = next(r for r in rows if r['action'] == 'billing.config_set')
        assert '"price_per_vehicle_month":"20.00"' in config['detail']


def test_the_invoices_and_the_subscription_go_with_the_company(world):
    with SessionLocal() as db:
        probe = Company(name='Billing probe ' + world['suffix'])
        db.add(probe)
        db.flush()
        probe_id = probe.id
        db.execute(text("INSERT INTO company_subscriptions (company_id, trial_ends_at) VALUES (:c, CURRENT_TIMESTAMP)"), {'c': probe_id})
        db.execute(text("INSERT INTO billing_invoices (company_id, number, period_start, period_end, billing_period, vehicles, unit_price, months, "
                        "discount_pct, subtotal, tax_pct, tax, total, currency, due_at) VALUES (:c, :n, '2030-01-01', '2030-02-01', 'monthly', 1, 1, 1, 0, 1, 0, 0, 1, "
                        "'SAR', '2030-01-01')"), {'c': probe_id, 'n': 'NQ-PROBE-' + world['suffix']})
        db.commit()
    assert value('SELECT count(*) FROM billing_invoices WHERE company_id = :c', c=probe_id) == 1
    with SessionLocal() as db:
        db.delete(db.get(Company, probe_id))
        db.commit()
    assert value('SELECT count(*) FROM billing_invoices WHERE company_id = :c', c=probe_id) == 0
    assert value('SELECT count(*) FROM company_subscriptions WHERE company_id = :c', c=probe_id) == 0
