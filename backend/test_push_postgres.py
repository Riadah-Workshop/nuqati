"""Live checks of the iPhone and Android notifications on a real PostgreSQL database, with a fake Apple and a fake Google: a phone registering (and moving to another driver,
and being limited to ten), signing out, the test button in every state, and sending a message reaching exactly the phones of the drivers
addressed, in their language, without the message in it, without ever making the send fail.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_push_postgres.py

Skipped when the variable is not set.
"""
import json
import os
import secrets
import time
from urllib.parse import urlsplit

import pytest

URL = os.getenv('NUQATI_TEST_DATABASE_URL', '')
if not URL:
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)
if not URL.startswith('postgresql+') or 'test' not in urlsplit(URL).path.lower():
    raise RuntimeError('Refusing to run against a URL that is not a PostgreSQL TEST database')

os.environ['DATABASE_URL'] = URL
os.environ.setdefault('NUQATI_AUTH_SECRET', 'security-runtime-test-secret-only-2026-rotate')
for _name in ('NUQATI_MFA_KEY', 'NUQATI_MFA_KEY_PREVIOUS', 'NUQATI_MFA_REQUIRED_ROLES', 'NUQATI_APNS_KEY', 'NUQATI_APNS_KEY_ID', 'NUQATI_APNS_TEAM_ID',
              'NUQATI_FCM_SERVICE_ACCOUNT', 'NUQATI_FCM_PROJECT_ID'):
    os.environ.pop(_name, None)

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, rsa  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from app import migrate  # noqa: E402
assert migrate.main(['upgrade']) == 0, 'migrations failed on the test database'
from app.main import app  # noqa: E402
from app import fcm_logic, push_logic  # noqa: E402
from app.features import push  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, User  # noqa: E402

PASSWORD = 'PushTestPassword2026'
SECRET_WORDS = 'confidential-body-' + secrets.token_hex(6)
TITLE = 'Confidential title ' + secrets.token_hex(4)


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


def device_token():
    return secrets.token_hex(32)


def android_token():
    """What Firebase issues: about 160 letters, digits and : - _, and case matters."""
    return secrets.token_urlsafe(8) + ':APA91b' + secrets.token_urlsafe(100)


@pytest.fixture
def world():
    """Company A: a manager, drivers north1 and north2 (site North) and south (site South), all with phone logins, and a driver without an app
    account. Company B: a manager and a driver."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': [], 'driver_ids': []}
    with SessionLocal() as db:
        company_a, company_b = Company(name='Push A ' + suffix), Company(name='Push B ' + suffix)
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

        person(company_a, 'fleet_manager', 'manager_a')
        person(company_b, 'fleet_manager', 'manager_b')

        def driver(company, tag, site, *, account=True):
            row = Driver(company_id=company.id, full_name=f'{tag} {suffix}', phone='+9665' + digits(8), status='active')
            db.add(row)
            db.flush()
            out['driver_ids'].append(row.id)
            iqama = '1' + digits(9)
            db.add(DriverMetadata(driver_id=row.id, id_number=iqama, site_name=site))
            out[tag] = {'id': row.id, 'iqama': iqama}
            if account:
                user = User(company_id=company.id, role='driver', full_name=row.full_name, email=f'{tag}-{suffix}@test.invalid',
                            password_hash=hash_password(PASSWORD), is_active=True)
                db.add(user)
                db.flush()
                db.add(DriverAccount(driver_id=row.id, user_id=user.id))
                out['user_ids'].append(user.id)

        driver(company_a, 'north1', 'North')
        driver(company_a, 'north2', 'North')
        driver(company_a, 'south', 'South')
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
            db.delete(db.get(Driver, driver_id))   # the phones of the driver go with it (ON DELETE CASCADE): a leftover would fail this
        db.flush()
        for company_id in (out['company_a'], out['company_b']):
            db.delete(db.get(Company, company_id))
        db.commit()


@pytest.fixture(autouse=True)
def fresh_throttle():
    with SessionLocal() as db:
        db.execute(text('DELETE FROM auth_attempt_buckets'))
        db.commit()


# ---- a fake Apple ----------------------------------------------------------------------------------------------------------

class Reply:
    def __init__(self, status, reason=None):
        self.status_code = status
        self.content = json.dumps({'reason': reason}).encode() if reason else b''


class FakeApple:
    """Answers by phone address (default 200) and keeps what it was sent. An Exception as an answer is raised."""

    def __init__(self):
        self.answers = {}
        self.requests = []

    def post(self, path, content=None, headers=None):
        token = path.rsplit('/', 1)[1]
        self.requests.append({'token': token, 'body': json.loads(content), 'headers': dict(headers)})
        answer = self.answers.get(token, Reply(200))
        if isinstance(answer, Exception):
            raise answer
        return answer

    def tokens(self):
        return sorted(r['token'] for r in self.requests)


@pytest.fixture
def apple(monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    settings = push_logic.load_settings({'NUQATI_APNS_KEY': pem, 'NUQATI_APNS_KEY_ID': 'ABCD123456', 'NUQATI_APNS_TEAM_ID': 'TEAM987654'})
    fake = FakeApple()
    client = push_logic.ApnsClient(settings, http=fake, sleep=lambda _seconds: None)
    monkeypatch.setattr(push, '_state', {'client': client, 'problem': False})
    return fake


def server_state(monkeypatch, *, problem):
    monkeypatch.setattr(push, '_state', {'client': None, 'problem': problem})


def wait_until(check, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.05)
    return check()


def rows(sql, **params):
    with SessionLocal() as db:
        return [tuple(r) for r in db.execute(text(sql), params).all()]


def devices_of(world, tag):
    return rows('SELECT token, language FROM push_devices WHERE driver_id = :d ORDER BY id', d=world[tag]['id'])


# ---- helpers of the API ------------------------------------------------------------------------------------------------------

def staff(client, who):
    reply = client.post('/api/v1/auth/login', json={'email': who['email'], 'password': PASSWORD})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def driver_login(client, world, tag):
    reply = client.post('/api/v1/auth/driver-iqama-login',
                        json={'iqama': world[tag]['iqama'], 'password': PASSWORD, 'device_id': f'push-test-phone-{tag}-{world["suffix"]}-2026'})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def register(client, headers, token, language='en', platform=None):
    body = {'token': token, 'language': language}
    if platform:   # an older iPhone build sends none, and the server reads that as iOS
        body['platform'] = platform
    return client.post('/api/v1/mobile/push/register', json=body, headers=headers)


def announce(client, headers, audience):
    return client.post('/api/v1/announcements', headers=headers,
                       json={'title': TITLE, 'body': SECRET_WORDS, 'category': 'announcement', 'audience': audience})


# ---- registering a phone ----------------------------------------------------------------------------------------------------

def test_a_phone_registers_once_however_often_the_app_asks(world):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        token = device_token()
        first = register(client, headers, token.upper(), 'ar')
        assert first.status_code == 200 and first.json() == {'status': 'ok', 'push': 'not_configured'}, first.text
        assert register(client, headers, token, 'ur').status_code == 200
        assert devices_of(world, 'north1') == [(token, 'ur')]   # one row, lower case, the language of the latest call


def test_the_state_of_the_server_is_told_to_the_app(world, apple):
    with TestClient(app) as client:
        assert register(client, driver_login(client, world, 'north1'), device_token()).json()['push'] == 'ready'


def test_an_unknown_language_is_stored_as_english(world):
    with TestClient(app) as client:
        assert register(client, driver_login(client, world, 'north1'), device_token(), 'fr').status_code == 200
    assert devices_of(world, 'north1')[0][1] == 'en'


def test_only_a_driver_with_a_login_can_register_and_the_address_must_be_hexadecimal(world):
    with TestClient(app) as client:
        assert client.post('/api/v1/mobile/push/register', json={'token': device_token()}).status_code == 401
        assert register(client, staff(client, world['manager_a']), device_token()).status_code == 403
        headers = driver_login(client, world, 'north1')
        for bad in ('', 'not-hex', 'ab' * 10, 'ab' * 120):
            assert register(client, headers, bad).status_code in (422,), bad
        assert client.post('/api/v1/mobile/push/register', json={}, headers=headers).status_code == 422
    assert devices_of(world, 'north1') == []


def test_a_phone_that_is_handed_to_another_driver_moves_and_never_belongs_to_two(world):
    token = device_token()
    with TestClient(app) as client:
        assert register(client, driver_login(client, world, 'north1'), token).status_code == 200
        assert register(client, driver_login(client, world, 'north2'), token).status_code == 200
    assert devices_of(world, 'north1') == []
    assert devices_of(world, 'north2') == [(token, 'en')]


def test_a_driver_keeps_the_ten_newest_phones(world):
    tokens = [device_token() for _ in range(12)]
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        for token in tokens:
            assert register(client, headers, token).status_code == 200
    kept = [t for t, _ in devices_of(world, 'north1')]
    assert sorted(kept) == sorted(tokens[2:])


def test_signing_out_removes_this_phone_only_and_only_for_its_own_driver(world):
    mine, other_phone, theirs = device_token(), device_token(), device_token()
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        other = driver_login(client, world, 'north2')
        register(client, headers, mine)
        register(client, headers, other_phone)
        register(client, other, theirs)
        # a driver cannot remove another driver's phone, even knowing its address
        assert client.post('/api/v1/mobile/push/unregister', json={'token': theirs}, headers=headers).status_code == 200
        assert devices_of(world, 'north2') == [(theirs, 'en')]
        assert client.post('/api/v1/mobile/push/unregister', json={'token': mine}, headers=headers).status_code == 200
        assert client.post('/api/v1/mobile/push/unregister', json={'token': 'zz'}, headers=headers).status_code == 422
        assert client.post('/api/v1/mobile/push/unregister', json={'token': mine}).status_code == 401
    assert [t for t, _ in devices_of(world, 'north1')] == [other_phone]


# ---- the test button ----------------------------------------------------------------------------------------------------------

def test_the_test_button_says_why_when_the_server_cannot_send(world, monkeypatch):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        register(client, headers, device_token())
        server_state(monkeypatch, problem=False)
        reply = client.post('/api/v1/mobile/push/test', headers=headers)
        assert reply.status_code == 200 and reply.json() == {'devices': 1, 'sent': 0, 'reasons': [], 'state': 'not_configured'}
        server_state(monkeypatch, problem=True)
        assert client.post('/api/v1/mobile/push/test', headers=headers).json()['state'] == 'misconfigured'


def test_the_test_button_says_when_no_phone_has_registered(world, apple):
    with TestClient(app) as client:
        reply = client.post('/api/v1/mobile/push/test', headers=driver_login(client, world, 'north1'))
    assert reply.json() == {'devices': 0, 'sent': 0, 'reasons': [], 'state': 'no_device'}
    assert apple.requests == []


def test_the_test_button_sends_a_test_notification_to_the_phones_of_this_driver_only(world, apple):
    mine, mine_too, theirs = device_token(), device_token(), device_token()
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        register(client, headers, mine, 'ar')
        register(client, headers, mine_too, 'en')
        register(client, driver_login(client, world, 'north2'), theirs)
        reply = client.post('/api/v1/mobile/push/test', headers=headers)
    assert reply.status_code == 200 and reply.json() == {'devices': 2, 'sent': 2, 'reasons': [], 'state': 'sent'}
    assert apple.tokens() == sorted([mine, mine_too])
    by_token = {r['token']: r for r in apple.requests}
    assert by_token[mine]['body']['nuqati'] == {'kind': 'test'}
    assert by_token[mine]['body']['aps']['alert']['body'] == push_logic.TEXT['test']['ar']
    assert by_token[mine_too]['body']['aps']['alert']['body'] == push_logic.TEXT['test']['en']
    assert wait_until(lambda: all(r[0] is not None for r in rows('SELECT last_sent_at FROM push_devices WHERE driver_id = :d', d=world['north1']['id'])))
    assert mine not in reply.text and theirs not in reply.text   # no address is ever handed back


def test_the_test_button_reports_apples_words_and_forgets_a_phone_apple_no_longer_knows(world, apple):
    refused, gone = device_token(), device_token()
    apple.answers[refused] = Reply(403, 'InvalidProviderToken')
    apple.answers[gone] = Reply(410, 'Unregistered')
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        register(client, headers, refused)
        register(client, headers, gone)
        reply = client.post('/api/v1/mobile/push/test', headers=headers).json()
    assert reply['state'] == 'failed' and reply['sent'] == 0 and reply['devices'] == 2
    assert reply['reasons'] == ['InvalidProviderToken', 'Unregistered']
    assert wait_until(lambda: [t for t, _ in devices_of(world, 'north1')] == [refused])
    assert rows('SELECT last_error FROM push_devices WHERE token = :t', t=refused) == [('InvalidProviderToken',)]


def test_the_test_button_is_limited_to_a_few_presses(world, apple):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        codes = [client.post('/api/v1/mobile/push/test', headers=headers).status_code for _ in range(7)]
    assert codes[:5] == [200] * 5 and codes[5] == 429


# ---- sending a message ----------------------------------------------------------------------------------------------------

def test_a_message_notifies_the_phones_of_the_drivers_addressed_and_nobody_else(world, apple):
    n1, n1_ar, n2_ur, south, elsewhere = (device_token() for _ in range(5))
    with TestClient(app) as client:
        for tag, token, language in (('north1', n1, 'en'), ('north1', n1_ar, 'ar'), ('north2', n2_ur, 'ur'), ('south', south, 'en')):
            assert register(client, driver_login(client, world, tag), token, language).status_code == 200
        assert register(client, driver_login(client, world, 'other'), elsewhere).status_code == 200
        sent = announce(client, staff(client, world['manager_a']), {'kind': 'sites', 'sites': ['North']})
        assert sent.status_code == 200 and sent.json()['recipients'] == 2, sent.text
        assert wait_until(lambda: len(apple.requests) == 3)
        time.sleep(0.3)   # nothing more may follow
    assert apple.tokens() == sorted([n1, n1_ar, n2_ur])
    texts = {r['token']: r['body']['aps']['alert']['body'] for r in apple.requests}
    assert texts == {n1: push_logic.TEXT['message']['en'], n1_ar: push_logic.TEXT['message']['ar'], n2_ur: push_logic.TEXT['message']['ur']}
    for request in apple.requests:
        assert request['body']['nuqati'] == {'kind': 'message'}
        raw = json.dumps(request['body'], ensure_ascii=False)
        assert SECRET_WORDS not in raw and TITLE not in raw   # the message itself never goes through Apple
        assert request['headers']['apns-topic'] == 'sa.alriadah.nuqati.driver'
    assert wait_until(lambda: all(r[0] is not None for r in rows('SELECT last_sent_at FROM push_devices WHERE token = ANY(:t)', t=[n1, n1_ar, n2_ur])))
    assert rows('SELECT last_sent_at FROM push_devices WHERE token = :t', t=south) == [(None,)]


def test_a_message_to_chosen_drivers_and_to_everybody(world, apple):
    tokens = {tag: device_token() for tag in ('north1', 'north2', 'south')}
    with TestClient(app) as client:
        for tag, token in tokens.items():
            register(client, driver_login(client, world, tag), token)
        manager = staff(client, world['manager_a'])
        assert announce(client, manager, {'kind': 'drivers', 'driver_ids': [world['south']['id']]}).status_code == 200
        assert wait_until(lambda: apple.tokens() == [tokens['south']])
        assert announce(client, manager, {'kind': 'all'}).status_code == 200
        assert wait_until(lambda: len(apple.requests) == 4)


def test_a_phone_apple_has_forgotten_is_removed_when_a_message_finds_it_out(world, apple):
    gone, fine = device_token(), device_token()
    apple.answers[gone] = Reply(410, 'Unregistered')
    with TestClient(app) as client:
        register(client, driver_login(client, world, 'north1'), gone)
        register(client, driver_login(client, world, 'north2'), fine)
        assert announce(client, staff(client, world['manager_a']), {'kind': 'all'}).status_code == 200
    assert wait_until(lambda: devices_of(world, 'north1') == [] and devices_of(world, 'north2') != [])


def test_sending_a_message_never_fails_because_of_push(world, apple, monkeypatch):
    token = device_token()
    apple.answers[token] = ConnectionError('Apple is unreachable')
    with TestClient(app) as client:
        register(client, driver_login(client, world, 'north1'), token)
        manager = staff(client, world['manager_a'])
        assert announce(client, manager, {'kind': 'all'}).status_code == 200   # Apple unreachable
        monkeypatch.setattr(push, '_executor', lambda: (_ for _ in ()).throw(RuntimeError('no threads')))
        assert announce(client, manager, {'kind': 'all'}).status_code == 200   # the sender cannot even start
        server_state(monkeypatch, problem=True)
        assert announce(client, manager, {'kind': 'all'}).status_code == 200   # push is set up wrongly
        driver = driver_login(client, world, 'north1')
        inbox = client.get('/api/v1/mobile/inbox', headers=driver).json()
    assert inbox['unread'] == 3   # every message is in the inbox whatever happened to the notification


def test_nothing_is_sent_while_the_server_has_no_key(world, monkeypatch):
    server_state(monkeypatch, problem=False)
    sent = []
    monkeypatch.setattr(push, '_executor', lambda: sent.append('started'))
    with TestClient(app) as client:
        register(client, driver_login(client, world, 'north1'), device_token())
        assert announce(client, staff(client, world['manager_a']), {'kind': 'all'}).status_code == 200
    assert sent == []


# ---- Android: a fake Google -----------------------------------------------------------------------------------------------------

class GoogleReply:
    def __init__(self, status, code=None, body=None):
        self.status_code = status
        if body is not None:
            self.content = body
        elif code:
            self.content = json.dumps({'error': {'code': status, 'message': 'text', 'details': [{'errorCode': code}]}}).encode()
        else:
            self.content = b'{"name": "projects/x/messages/1"}' if status == 200 else b''


class FakeGoogle:
    """Answers the sign-in and then each notification by registration token (default 200); keeps what it was sent."""

    def __init__(self):
        self.answers = {}
        self.requests = []

    def post(self, url, content=None, headers=None):
        if 'oauth2.googleapis.com' in url:
            return GoogleReply(200, body=b'{"access_token": "ya29.fake-token", "expires_in": 3600}')
        body = json.loads(content)
        token = body['message']['token']
        self.requests.append({'token': token, 'body': body, 'headers': dict(headers), 'url': url})
        answer = self.answers.get(token, GoogleReply(200))
        if isinstance(answer, Exception):
            raise answer
        return answer

    def tokens(self):
        return sorted(r['token'] for r in self.requests)


@pytest.fixture
def google(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    account = json.dumps({'type': 'service_account', 'project_id': 'nuqati-test-1a2b3', 'private_key': pem,
                          'client_email': 'push@nuqati-test-1a2b3.iam.gserviceaccount.com'})
    fake = FakeGoogle()
    client = fcm_logic.FcmClient(fcm_logic.load_settings({'NUQATI_FCM_SERVICE_ACCOUNT': account}), http=fake, sleep=lambda _seconds: None)
    monkeypatch.setattr(push, '_fcm_state', {'client': client, 'problem': False})
    return fake


@pytest.fixture(autouse=True)
def no_google_unless_asked(monkeypatch):
    """Every test starts with Android push not set up; the `google` fixture (requested later, so it wins) switches it on."""
    monkeypatch.setattr(push, '_fcm_state', {'client': None, 'problem': False})


def stored(world, tag):
    return rows('SELECT token, platform, language FROM push_devices WHERE driver_id = :d ORDER BY id', d=world[tag]['id'])


# ---- Android: registering --------------------------------------------------------------------------------------------------------

def test_an_android_phone_registers_with_its_token_exactly_as_firebase_wrote_it(world):
    token = android_token()
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        first = register(client, headers, token, 'ar', platform='android')
        assert first.status_code == 200 and first.json() == {'status': 'ok', 'push': 'not_configured'}, first.text
        assert register(client, headers, token, 'ur', platform='android').status_code == 200
    assert stored(world, 'north1') == [(token, 'android', 'ur')], 'one row, the letter case kept, the language of the latest call'


def test_the_state_of_the_google_side_is_told_to_an_android_app(world, google):
    with TestClient(app) as client:
        assert register(client, driver_login(client, world, 'north1'), android_token(), platform='android').json()['push'] == 'ready'
        assert register(client, driver_login(client, world, 'north1'), device_token()).json()['push'] == 'not_configured', 'the iPhone side is its own'


def test_a_bad_android_token_or_an_unknown_platform_is_refused(world):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        for bad in ('', 'short', 'has a space in it ' * 4, 'x' * 600, 'emoji-\U0001F600-' + 'a' * 30):
            assert register(client, headers, bad, platform='android').status_code == 422, bad
        assert register(client, headers, android_token(), platform='windows').status_code == 422
    assert devices_of(world, 'north1') == []


def test_the_same_phone_never_belongs_to_two_drivers_on_android_either(world):
    token = android_token()
    with TestClient(app) as client:
        assert register(client, driver_login(client, world, 'north1'), token, platform='android').status_code == 200
        assert register(client, driver_login(client, world, 'north2'), token, platform='android').status_code == 200
    assert stored(world, 'north1') == [] and stored(world, 'north2') == [(token, 'android', 'en')]


def test_signing_out_removes_an_android_phone_with_or_without_the_platform_named(world):
    named, unnamed, other = android_token(), android_token(), android_token()
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        for token in (named, unnamed, other):
            register(client, headers, token, platform='android')
        assert client.post('/api/v1/mobile/push/unregister', json={'token': named, 'platform': 'android'}, headers=headers).status_code == 200
        assert client.post('/api/v1/mobile/push/unregister', json={'token': unnamed}, headers=headers).status_code == 200
        assert client.post('/api/v1/mobile/push/unregister', json={'token': other, 'platform': 'plan9'}, headers=headers).status_code == 422
        assert client.post('/api/v1/mobile/push/unregister', json={'token': 'zz'}, headers=headers).status_code == 422
    assert [t for t, _, _ in stored(world, 'north1')] == [other]


# ---- Android: the test button ----------------------------------------------------------------------------------------------------

def test_the_test_button_on_android_sends_through_google_to_android_phones_only(world, apple, google):
    droid, ios = android_token(), device_token()
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        register(client, headers, droid, 'ar', platform='android')
        register(client, headers, ios)
        reply = client.post('/api/v1/mobile/push/test?platform=android', headers=headers)
        assert reply.status_code == 200 and reply.json() == {'devices': 1, 'sent': 1, 'reasons': [], 'state': 'sent'}, reply.text
        assert google.tokens() == [droid] and apple.requests == []
        message = google.requests[0]['body']['message']
        assert message['notification']['body'] == push_logic.TEXT['test']['ar'] and message['android']['notification']['tag'] == 'nuqati-test'
        assert google.requests[0]['url'] == 'https://fcm.googleapis.com/v1/projects/nuqati-test-1a2b3/messages:send'
        assert google.requests[0]['headers']['authorization'] == 'Bearer ya29.fake-token'
        # without a platform (an older iPhone build) the button means the iPhone: Google is not asked
        assert client.post('/api/v1/mobile/push/test', headers=headers).json() == {'devices': 1, 'sent': 1, 'reasons': [], 'state': 'sent'}
        assert apple.tokens() == [ios] and google.tokens() == [droid], 'each phone was told through its own service, once'
    assert droid not in reply.text


def test_the_test_button_on_android_says_why_when_the_server_cannot_send_or_no_phone_registered(world, google, monkeypatch):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        assert client.post('/api/v1/mobile/push/test?platform=android', headers=headers).json() == {'devices': 0, 'sent': 0, 'reasons': [], 'state': 'no_device'}
        register(client, headers, android_token(), platform='android')
        monkeypatch.setattr(push, '_fcm_state', {'client': None, 'problem': False})
        assert client.post('/api/v1/mobile/push/test?platform=android', headers=headers).json()['state'] == 'not_configured'
        monkeypatch.setattr(push, '_fcm_state', {'client': None, 'problem': True})
        assert client.post('/api/v1/mobile/push/test?platform=android', headers=headers).json()['state'] == 'misconfigured'
        assert client.post('/api/v1/mobile/push/test?platform=windows', headers=headers).status_code == 422


def test_the_test_button_reports_googles_words_and_keeps_a_phone_that_google_only_refused(world, google):
    refused, gone = android_token(), android_token()
    google.answers[refused] = GoogleReply(403, 'SENDER_ID_MISMATCH')
    google.answers[gone] = GoogleReply(404, 'UNREGISTERED')
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        register(client, headers, refused, platform='android')
        register(client, headers, gone, platform='android')
        reply = client.post('/api/v1/mobile/push/test?platform=android', headers=headers).json()
    assert reply['state'] == 'failed' and reply['sent'] == 0 and reply['devices'] == 2
    assert reply['reasons'] == ['SENDER_ID_MISMATCH', 'UNREGISTERED']
    assert wait_until(lambda: [t for t, _, _ in stored(world, 'north1')] == [refused])
    assert rows('SELECT last_error FROM push_devices WHERE token = :t', t=refused) == [('SENDER_ID_MISMATCH',)]


# ---- Android: sending a message ---------------------------------------------------------------------------------------------------

def test_a_message_tells_an_iphone_and_android_phones_each_through_its_own_service(world, apple, google):
    ios, droid, droid_ur, south = device_token(), android_token(), android_token(), android_token()
    with TestClient(app) as client:
        register(client, driver_login(client, world, 'north1'), ios, 'en')
        register(client, driver_login(client, world, 'north1'), droid, 'ar', 'android')
        register(client, driver_login(client, world, 'north2'), droid_ur, 'ur', 'android')
        register(client, driver_login(client, world, 'south'), south, 'en', 'android')
        sent = announce(client, staff(client, world['manager_a']), {'kind': 'sites', 'sites': ['North']})
        assert sent.status_code == 200 and sent.json()['recipients'] == 2, sent.text
        assert wait_until(lambda: len(apple.requests) == 1 and len(google.requests) == 2)
        time.sleep(0.3)   # nothing more may follow
    assert apple.tokens() == [ios] and google.tokens() == sorted([droid, droid_ur])
    texts = {r['token']: r['body']['message']['notification']['body'] for r in google.requests}
    assert texts == {droid: push_logic.TEXT['message']['ar'], droid_ur: push_logic.TEXT['message']['ur']}
    for request in google.requests:
        message = request['body']['message']
        assert message['data'] == {'nuqati_kind': 'message'} and message['android']['priority'] == 'HIGH'
        assert message['android']['notification'] == {'channel_id': 'nuqati_messages_v1', 'tag': 'nuqati-message', 'sound': 'default'}
        raw = json.dumps(request['body'], ensure_ascii=False)
        assert SECRET_WORDS not in raw and TITLE not in raw   # the message itself never goes through Google
    assert wait_until(lambda: all(r[0] is not None for r in rows('SELECT last_sent_at FROM push_devices WHERE token = ANY(:t)', t=[ios, droid, droid_ur])))
    assert rows('SELECT last_sent_at FROM push_devices WHERE token = :t', t=south) == [(None,)]


def test_a_phone_google_has_forgotten_is_removed_and_the_iphone_of_the_same_driver_is_not(world, apple, google):
    gone, ios = android_token(), device_token()
    google.answers[gone] = GoogleReply(404, 'UNREGISTERED')
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        register(client, headers, gone, platform='android')
        register(client, headers, ios)
        assert announce(client, staff(client, world['manager_a']), {'kind': 'all'}).status_code == 200
    assert wait_until(lambda: [t for t, _, _ in stored(world, 'north1')] == [ios])


def test_an_unreachable_google_never_fails_the_message_and_never_stops_the_iphone(world, apple, google):
    droid, ios = android_token(), device_token()
    google.answers[droid] = ConnectionError('Google is unreachable')
    with TestClient(app) as client:
        headers = driver_login(client, world, 'north1')
        register(client, headers, droid, platform='android')
        register(client, headers, ios)
        assert announce(client, staff(client, world['manager_a']), {'kind': 'all'}).status_code == 200
        assert wait_until(lambda: apple.tokens() == [ios])
        inbox = client.get('/api/v1/mobile/inbox', headers=driver_login(client, world, 'north1')).json()
    assert inbox['unread'] == 1
    assert wait_until(lambda: rows('SELECT last_error FROM push_devices WHERE token = :t', t=droid) == [('NetworkError',)])


def test_an_android_phone_is_not_notified_while_the_server_has_no_google_key(world, apple):
    droid = android_token()
    with TestClient(app) as client:
        register(client, driver_login(client, world, 'north1'), droid, platform='android')
        assert announce(client, staff(client, world['manager_a']), {'kind': 'all'}).status_code == 200
        time.sleep(0.5)
    assert apple.requests == [], 'an Android address is never given to Apple'
    assert rows('SELECT last_sent_at, last_error FROM push_devices WHERE token = :t', t=droid) == [(None, None)]

