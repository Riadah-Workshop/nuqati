"""Live checks of manager announcements on a real PostgreSQL database: who can send, who receives, what a driver can
see, read tracking, retraction, expiry, company separation and what reaches the audit trail.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_announcements_postgres.py

Skipped when the variable is not set.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone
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
from app.models import Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, User  # noqa: E402

PASSWORD = 'AnnouncementTestPassword2026'
SECRET_WORDS = 'confidential-body-' + secrets.token_hex(6)


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


@pytest.fixture
def world():
    """Company A: manager, admin, representative and drivers north1, north2, south (with phones), a driver without an
    app account, an inactive driver. Company B: a manager and one driver."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': [], 'driver_ids': []}
    with SessionLocal() as db:
        company_a, company_b = Company(name='Announce A ' + suffix), Company(name='Announce B ' + suffix)
        db.add_all([company_a, company_b])
        db.flush()
        out['company_a'], out['company_b'] = company_a.id, company_b.id

        def person(company, role, tag):
            user = User(company_id=company.id, role=role, full_name=f'{tag} {suffix}', email=f'{tag}-{suffix}@test.invalid',
                        password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            out['user_ids'].append(user.id)
            out[tag] = {'id': user.id, 'email': user.email}

        for company, role, tag in ((company_a, 'fleet_manager', 'manager_a'), (company_a, 'company_admin', 'admin_a'),
                                   (company_a, 'representative', 'rep_a'), (company_b, 'fleet_manager', 'manager_b')):
            person(company, role, tag)

        def driver(company, tag, site, *, account=True, status='active'):
            row = Driver(company_id=company.id, full_name=f'{tag} {suffix}', phone='+9665' + digits(8), status=status)
            db.add(row)
            db.flush()
            out['driver_ids'].append(row.id)
            iqama = '1' + digits(9)
            db.add(DriverMetadata(driver_id=row.id, id_number=iqama, site_name=site))
            out[tag] = {'id': row.id, 'iqama': iqama, 'user_id': None}
            if account:
                user = User(company_id=company.id, role='driver', full_name=row.full_name, email=f'{tag}-{suffix}@test.invalid',
                            password_hash=hash_password(PASSWORD), is_active=True)
                db.add(user)
                db.flush()
                db.add(DriverAccount(driver_id=row.id, user_id=user.id))
                out['user_ids'].append(user.id)
                out[tag]['user_id'] = user.id

        driver(company_a, 'north1', 'North')
        driver(company_a, 'north2', 'North')
        driver(company_a, 'south', 'South')
        driver(company_a, 'noapp', 'North', account=False)
        driver(company_a, 'inactive', 'North', status='inactive')
        driver(company_b, 'other', 'North')
        db.commit()
    yield out
    with SessionLocal() as db:
        db.execute(text('DELETE FROM announcements WHERE company_id IN (:a, :b)'), {'a': out['company_a'], 'b': out['company_b']})
        for driver_id in out['driver_ids']:
            db.execute(text('DELETE FROM driver_accounts WHERE driver_id=:d'), {'d': driver_id})
            db.execute(text('DELETE FROM driver_metadata WHERE driver_id=:d'), {'d': driver_id})
        for user_id in out['user_ids']:
            session = db.get(DriverDeviceSession, user_id)
            if session:
                db.delete(session)
        db.flush()
        for user_id in out['user_ids']:
            db.delete(db.get(User, user_id))
        db.flush()
        for driver_id in out['driver_ids']:
            db.delete(db.get(Driver, driver_id))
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


def driver_login(client, world, tag):
    reply = client.post('/api/v1/auth/driver-iqama-login',
                        json={'iqama': world[tag]['iqama'], 'password': PASSWORD, 'device_id': f'announce-test-phone-{tag}-{world["suffix"]}-2026'})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def send(client, headers, audience, **extra):
    payload = {'title': 'Monthly safety meeting', 'body': SECRET_WORDS, 'category': 'meeting', 'audience': audience}
    payload.update(extra)
    return client.post('/api/v1/announcements', json=payload, headers=headers)


def recipients_of(announcement_id):
    with SessionLocal() as db:
        return {row[0] for row in db.execute(text('SELECT driver_id FROM announcement_recipients WHERE announcement_id=:a'),
                                             {'a': announcement_id})}


def inbox(client, headers, **params):
    reply = client.get('/api/v1/mobile/inbox', params=params, headers=headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


# ---- who may send ---------------------------------------------------------------------------------------------------

def test_managers_and_admins_can_send_but_representatives_and_drivers_cannot(world):
    with TestClient(app) as client:
        for who in ('manager_a', 'admin_a'):
            assert send(client, staff(client, world[who]), {'kind': 'all'}).status_code == 200
        assert send(client, staff(client, world['rep_a']), {'kind': 'all'}).status_code == 403
        assert send(client, driver_login(client, world, 'north1'), {'kind': 'all'}).status_code == 403
        assert client.post('/api/v1/announcements', json={}).status_code == 401


def test_a_manager_can_only_send_to_their_own_company_whatever_company_id_says(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        reply = send(client, headers, {'kind': 'all'}, company_id=world['company_b'])
        assert reply.status_code == 200
        assert recipients_of(reply.json()['id']) == {world['north1']['id'], world['north2']['id'], world['south']['id']}


# ---- who receives ---------------------------------------------------------------------------------------------------

def test_all_reaches_active_drivers_with_an_app_account_of_this_company_only(world):
    with TestClient(app) as client:
        reply = send(client, staff(client, world['manager_a']), {'kind': 'all'})
        assert reply.status_code == 200 and reply.json()['recipients'] == 3
        got = recipients_of(reply.json()['id'])
        assert got == {world['north1']['id'], world['north2']['id'], world['south']['id']}
        for excluded in ('noapp', 'inactive', 'other'):
            assert world[excluded]['id'] not in got


def test_a_site_message_reaches_that_site_only_and_matching_ignores_case(world):
    with TestClient(app) as client:
        reply = send(client, staff(client, world['manager_a']), {'kind': 'sites', 'sites': ['north']})
        assert recipients_of(reply.json()['id']) == {world['north1']['id'], world['north2']['id']}


def test_a_message_to_chosen_drivers_and_to_a_single_driver(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        two = send(client, headers, {'kind': 'drivers', 'driver_ids': [world['north1']['id'], world['south']['id']]})
        assert recipients_of(two.json()['id']) == {world['north1']['id'], world['south']['id']}
        one = send(client, headers, {'kind': 'drivers', 'driver_ids': [world['south']['id']]})
        assert one.json()['recipients'] == 1 and recipients_of(one.json()['id']) == {world['south']['id']}


def test_choosing_a_driver_of_another_company_or_one_who_cannot_receive_is_refused_and_nothing_is_stored(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        for bad in ('other', 'noapp', 'inactive'):
            reply = send(client, headers, {'kind': 'drivers', 'driver_ids': [world['north1']['id'], world[bad]['id']]})
            assert reply.status_code == 422, (bad, reply.text)
            assert 'cannot receive' in reply.json()['detail']
        with SessionLocal() as db:
            assert db.execute(text('SELECT count(*) FROM announcements WHERE company_id=:c'), {'c': world['company_a']}).scalar_one() == 0


def test_a_site_nobody_works_at_is_refused_with_a_clear_reason(world):
    with TestClient(app) as client:
        reply = send(client, staff(client, world['manager_a']), {'kind': 'sites', 'sites': ['Jeddah']})
        assert reply.status_code == 422 and 'No driver can receive' in reply.json()['detail']


def test_the_audience_is_fixed_when_the_message_is_sent(world):
    with TestClient(app) as client:
        reply = send(client, staff(client, world['manager_a']), {'kind': 'sites', 'sites': ['North']})
        with SessionLocal() as db:
            db.execute(text("UPDATE driver_metadata SET site_name='North' WHERE driver_id=:d"), {'d': world['south']['id']})
            db.commit()
        south = driver_login(client, world, 'south')
        assert inbox(client, south)['items'] == [], 'a driver who joined the site later must not receive an older message'
        assert world['south']['id'] not in recipients_of(reply.json()['id'])


# ---- validation -----------------------------------------------------------------------------------------------------

def test_bad_messages_are_refused(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        past = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        for extra in ({'title': '  '}, {'body': ''}, {'category': 'spam'}, {'title': 'x' * 5000}, {'expires_at': past},
                      {'meeting_at': '2026-12-01T09:00:00'}, {'expires_at': '2099-01-01T00:00:00'}):
            reply = send(client, headers, {'kind': 'all'}, **extra)
            assert reply.status_code == 422, (extra, reply.text)
        assert send(client, headers, {'kind': 'all'}, meeting_at=future, expires_at=future).status_code == 200


def test_bad_audiences_are_refused(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        for audience in ({'kind': 'everyone'}, {'kind': 'sites', 'sites': []}, {'kind': 'drivers', 'driver_ids': []},
                         {'kind': 'drivers', 'driver_ids': [0]}):
            assert send(client, headers, audience).status_code == 422, audience


def test_text_is_stored_as_plain_text_without_hidden_characters(world):
    with TestClient(app) as client:
        reply = send(client, staff(client, world['manager_a']), {'kind': 'drivers', 'driver_ids': [world['north1']['id']]},
                     title='<b>Offer</b>‮', body='<script>x</script>\x00 https://example.test')
        assert reply.status_code == 200
        item = inbox(client, driver_login(client, world, 'north1'))['items'][0]
        assert item['title'] == '<b>Offer</b>' and item['body'] == '<script>x</script> https://example.test'


# ---- the driver's inbox ---------------------------------------------------------------------------------------------

def test_a_driver_sees_only_messages_addressed_to_them_newest_first(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        everyone = send(client, headers, {'kind': 'all'}, title='for all').json()['id']
        north = send(client, headers, {'kind': 'sites', 'sites': ['North']}, title='for north').json()['id']
        south_only = send(client, headers, {'kind': 'drivers', 'driver_ids': [world['south']['id']]}, title='for south').json()['id']
        north1 = inbox(client, driver_login(client, world, 'north1'))
        assert [item['id'] for item in north1['items']] == [north, everyone] and north1['unread'] == 2
        south = inbox(client, driver_login(client, world, 'south'))
        assert [item['id'] for item in south['items']] == [south_only, everyone]
        other = inbox(client, driver_login(client, world, 'other'))
        assert other == {'unread': 0, 'items': []}


def test_after_id_returns_only_newer_messages_but_unread_counts_everything(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        first = send(client, headers, {'kind': 'all'}, title='first').json()['id']
        second = send(client, headers, {'kind': 'all'}, title='second').json()['id']
        mine = driver_login(client, world, 'north1')
        polled = inbox(client, mine, after_id=first)
        assert [item['id'] for item in polled['items']] == [second] and polled['unread'] == 2


def test_opening_marks_read_and_the_manager_sees_who_has_read_it(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        message = send(client, headers, {'kind': 'all'}).json()['id']
        north1, north2 = driver_login(client, world, 'north1'), driver_login(client, world, 'north2')
        inbox(client, north1)
        assert client.post(f'/api/v1/mobile/inbox/{message}/read', headers=north1).status_code == 200
        assert inbox(client, north1)['unread'] == 0
        assert client.post(f'/api/v1/mobile/inbox/{message}/read', headers=north1).status_code == 200  # again: no error
        detail = client.get(f'/api/v1/announcements/{message}', headers=headers).json()
        by_id = {row['driver_id']: row for row in detail['recipients']}
        assert by_id[world['north1']['id']]['read_at'] and by_id[world['north1']['id']]['delivered_at']
        assert by_id[world['north2']['id']]['read_at'] is None and by_id[world['north2']['id']]['delivered_at'] is None
        assert by_id[world['south']['id']]['read_at'] is None
        listed = {row['id']: row for row in client.get('/api/v1/announcements', headers=headers).json()['items']}[message]
        assert (listed['recipients'], listed['delivered'], listed['read_count']) == (3, 1, 1)
        inbox(client, north2)
        listed = {row['id']: row for row in client.get('/api/v1/announcements', headers=headers).json()['items']}[message]
        assert (listed['delivered'], listed['read_count']) == (2, 1)


def test_a_driver_cannot_mark_someone_elses_message_and_read_all_only_touches_their_own(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        south_only = send(client, headers, {'kind': 'drivers', 'driver_ids': [world['south']['id']]}).json()['id']
        send(client, headers, {'kind': 'all'})
        north1 = driver_login(client, world, 'north1')
        assert client.post(f'/api/v1/mobile/inbox/{south_only}/read', headers=north1).status_code == 404
        assert client.post('/api/v1/mobile/inbox/read-all', headers=north1).status_code == 200
        assert inbox(client, north1)['unread'] == 0
        south = driver_login(client, world, 'south')
        assert inbox(client, south)['unread'] == 2, 'another driver reading everything must not mark mine as read'


def test_staff_cannot_use_the_driver_inbox(world):
    with TestClient(app) as client:
        for who in ('manager_a', 'admin_a'):
            assert client.get('/api/v1/mobile/inbox', headers=staff(client, world[who])).status_code == 403


def test_retracting_hides_the_message_from_drivers_but_keeps_the_record(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        message = send(client, headers, {'kind': 'all'}).json()['id']
        north1 = driver_login(client, world, 'north1')
        assert len(inbox(client, north1)['items']) == 1
        assert client.post(f'/api/v1/announcements/{message}/retract', headers=headers).json()['status'] == 'retracted'
        assert client.post(f'/api/v1/announcements/{message}/retract', headers=headers).status_code == 200  # twice is fine
        assert inbox(client, north1) == {'unread': 0, 'items': []}
        detail = client.get(f'/api/v1/announcements/{message}', headers=headers).json()
        assert detail['retracted_at'] and detail['body'] == SECRET_WORDS and len(detail['recipients']) == 3


def test_expired_messages_disappear_from_the_inbox(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        message = send(client, headers, {'kind': 'all'}, expires_at=future).json()['id']
        north1 = driver_login(client, world, 'north1')
        assert len(inbox(client, north1)['items']) == 1
        with SessionLocal() as db:
            db.execute(text("UPDATE announcements SET expires_at = now() - interval '1 minute' WHERE id=:a"), {'a': message})
            db.commit()
        assert inbox(client, north1) == {'unread': 0, 'items': []}


# ---- the manager's side and company separation --------------------------------------------------------------------------

def test_the_audience_picker_lists_sites_and_drivers_that_can_receive(world):
    with TestClient(app) as client:
        data = client.get('/api/v1/announcements/audience', headers=staff(client, world['manager_a'])).json()
        assert data['reachable'] == 3 and data['without_app_account'] == 1
        assert data['sites'] == [{'name': 'North', 'drivers': 2}, {'name': 'South', 'drivers': 1}]
        assert {d['id'] for d in data['drivers']} == {world['north1']['id'], world['north2']['id'], world['south']['id']}
        assert client.get('/api/v1/announcements/audience', headers=driver_login(client, world, 'north1')).status_code == 403


def test_another_company_cannot_see_list_open_or_retract_a_message(world):
    with TestClient(app) as client:
        message = send(client, staff(client, world['manager_a']), {'kind': 'all'}).json()['id']
        theirs = staff(client, world['manager_b'])
        assert [row['id'] for row in client.get('/api/v1/announcements', headers=theirs).json()['items']] == []
        assert client.get(f'/api/v1/announcements/{message}', headers=theirs).status_code in (403, 404)
        assert client.post(f'/api/v1/announcements/{message}/retract', headers=theirs).status_code in (403, 404)
        assert len(inbox(client, driver_login(client, world, 'north1'))['items']) == 1, 'the foreign retract must not have worked'
        assert client.get('/api/v1/announcements/999999999', headers=theirs).status_code == 404


def test_the_audit_trail_records_who_sent_what_kind_to_how_many_but_never_the_text(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        message = send(client, headers, {'kind': 'sites', 'sites': ['North']}, title='Secret title ' + SECRET_WORDS).json()['id']
        client.post(f'/api/v1/announcements/{message}/retract', headers=headers)
        with SessionLocal() as db:
            rows = db.execute(text("SELECT action, actor_user_id, company_id, target_type, target_id, detail FROM security_audit "
                                   "WHERE action LIKE 'announcement.%' AND target_id=:t ORDER BY id"), {'t': str(message)}).mappings().all()
            everything = db.execute(text('SELECT coalesce(string_agg(coalesce(detail, \'\'), \' \'), \'\') FROM security_audit')).scalar_one()
        assert [r['action'] for r in rows] == ['announcement.send', 'announcement.retract']
        assert rows[0]['actor_user_id'] == world['manager_a']['id'] and rows[0]['company_id'] == world['company_a']
        assert '"recipients":2' in rows[0]['detail'] and '"audience":"sites"' in rows[0]['detail']
        assert SECRET_WORDS not in everything


def test_deleting_a_driver_a_sender_or_a_company_cleans_up_without_errors(world):
    with SessionLocal() as db:
        company = Company(name='Announce temp ' + world['suffix'])
        db.add(company)
        db.flush()
        driver = Driver(company_id=company.id, full_name='Temp driver', phone='+9665' + digits(8), status='active')
        sender = User(company_id=company.id, role='fleet_manager', full_name='Temp sender', email=f'temp-{world["suffix"]}@test.invalid',
                      password_hash=hash_password(PASSWORD), is_active=True)
        db.add_all([driver, sender])
        db.flush()
        message = db.execute(text("INSERT INTO announcements (company_id, created_by, category, title, body, audience_kind) "
                                  "VALUES (:c, :u, 'other', 't', 'b', 'all') RETURNING id"), {'c': company.id, 'u': sender.id}).scalar_one()
        db.execute(text('INSERT INTO announcement_recipients (announcement_id, driver_id) VALUES (:a, :d)'), {'a': message, 'd': driver.id})
        db.commit()

        def count(table, column, value):
            return db.execute(text(f'SELECT count(*) FROM {table} WHERE {column}=:v'), {'v': value}).scalar_one()

        db.delete(sender)
        db.commit()
        assert db.execute(text('SELECT created_by FROM announcements WHERE id=:a'), {'a': message}).scalar_one() is None, 'the message stays when its sender is deleted'
        db.delete(driver)
        db.commit()
        assert count('announcement_recipients', 'announcement_id', message) == 0 and count('announcements', 'id', message) == 1
        db.execute(text('DELETE FROM companies WHERE id=:c'), {'c': company.id})
        db.commit()
        assert count('announcements', 'id', message) == 0
