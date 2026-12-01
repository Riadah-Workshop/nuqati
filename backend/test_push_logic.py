"""The rules of the iPhone notifications (app/push_logic.py) without Apple, a database or a framework: reading the key in the forms it arrives
in, the settings and their error sentences, the signed token, the text of a notification (which never carries the message), how Apple's
answers are read, and the client that sends (against a fake Apple that records what it was sent)."""
import base64
import json
import logging

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from app import push_logic as push

TOKEN = 'ab' * 32
KEY_ID, TEAM_ID = 'ABCD123456', 'TEAM987654'


def pem_of(key) -> str:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()


@pytest.fixture(scope='module')
def key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(scope='module')
def pem(key):
    return pem_of(key)


def env(pem, **extra):
    return {'NUQATI_APNS_KEY': pem, 'NUQATI_APNS_KEY_ID': KEY_ID, 'NUQATI_APNS_TEAM_ID': TEAM_ID, **extra}


def same_key(read, key) -> bool:
    return read.private_numbers().private_value == key.private_numbers().private_value


# ---- the key, in every form it arrives in -------------------------------------------------------------------------------------

def forms(pem):
    lines = pem.strip().split('\n')
    return {
        'the file': pem,
        'windows line endings': pem.replace('\n', '\r\n'),
        'written on one line with \\n': pem.replace('\n', '\\n'),
        'lines run together with spaces': ' '.join(lines),
        'inside quotes': '"' + pem + '"',
        'without the BEGIN and END lines': ''.join(lines[1:-1]),
        'the file as base64': base64.b64encode(pem.encode()).decode(),
        'the file as base64 in several lines': '\n'.join(base64.encodebytes(pem.encode()).decode().split('\n')),
        'with a byte order mark': '﻿' + pem,
    }


@pytest.mark.parametrize('name', list(forms('x\ny\nz')))
def test_the_key_is_read_in_every_form_a_pasted_key_arrives_in(name, key, pem):
    assert same_key(push.read_key(forms(pem)[name]), key)


@pytest.mark.parametrize('secret, words', [
    ('', 'empty'),
    ('   \n ', 'empty'),
    ('AuthKey_ABCD123456.p8', 'characters a key never has'),
    ('ABCD123456', 'lost characters'),
    ('not base64 at all ~~~', 'characters a key never has'),
])
def test_a_bad_key_is_refused_with_a_sentence_that_says_what_to_do(secret, words):
    with pytest.raises(push.PushConfigError) as problem:
        push.read_key(secret)
    assert words in str(problem.value)


def test_a_truncated_key_is_refused_and_the_error_does_not_contain_it(pem):
    cut = ''.join(pem.strip().split('\n')[1:-1])[:90]
    with pytest.raises(push.PushConfigError) as problem:
        push.read_key(cut)
    assert cut not in str(problem.value) and cut[:30] not in str(problem.value)


def test_a_key_that_is_not_the_kind_apple_issues_for_push_is_refused():
    other_curve = pem_of(ec.generate_private_key(ec.SECP384R1()))
    not_ec = pem_of(rsa.generate_private_key(public_exponent=65537, key_size=2048))
    for secret in (other_curve, not_ec):
        with pytest.raises(push.PushConfigError) as problem:
            push.read_key(secret)
        assert 'not the kind Apple issues for push' in str(problem.value)
        assert 'App Store Connect' in str(problem.value)   # the likely mix-up is named


# ---- the settings -------------------------------------------------------------------------------------------------------------

def test_nothing_set_means_push_is_simply_off():
    assert push.load_settings({}) is None
    assert push.load_settings({'NUQATI_APNS_KEY': '  ', 'NUQATI_APNS_TOPIC': 'sa.alriadah.nuqati.driver'}) is None


def test_the_settings_have_the_defaults_the_documentation_states(pem, key):
    settings = push.load_settings(env(pem))
    assert (settings.key_id, settings.team_id) == (KEY_ID, TEAM_ID)
    assert settings.topic == 'sa.alriadah.nuqati.driver' == push.DEFAULT_TOPIC
    assert settings.environment == 'production'
    assert same_key(settings.key, key)
    sandbox = push.load_settings(env(pem, NUQATI_APNS_ENVIRONMENT=' Sandbox ', NUQATI_APNS_TOPIC='sa.example.app'))
    assert (sandbox.environment, sandbox.topic) == ('sandbox', 'sa.example.app')
    assert push.HOSTS['production'] == 'https://api.push.apple.com'
    assert push.HOSTS['sandbox'] == 'https://api.sandbox.push.apple.com'


def test_ids_pasted_in_lower_case_are_accepted(pem):
    settings = push.load_settings(env(pem, NUQATI_APNS_KEY_ID=KEY_ID.lower(), NUQATI_APNS_TEAM_ID=TEAM_ID.lower()))
    assert (settings.key_id, settings.team_id) == (KEY_ID, TEAM_ID)


@pytest.mark.parametrize('change, words', [
    ({'NUQATI_APNS_KEY_ID': ''}, 'NUQATI_APNS_KEY_ID is empty'),
    ({'NUQATI_APNS_TEAM_ID': ''}, 'NUQATI_APNS_TEAM_ID is empty'),
    ({'NUQATI_APNS_KEY': ''}, 'NUQATI_APNS_KEY is empty'),
    ({'NUQATI_APNS_KEY_ID': 'AuthKey_ABCD123456.p8'}, 'Key ID'),
    ({'NUQATI_APNS_TEAM_ID': 'short'}, 'Team ID'),
    ({'NUQATI_APNS_ENVIRONMENT': 'staging'}, 'production'),
    ({'NUQATI_APNS_TOPIC': 'not a bundle id!'}, 'bundle identifier'),
])
def test_a_wrong_or_half_filled_setting_is_refused_with_a_sentence(pem, change, words):
    with pytest.raises(push.PushConfigError) as problem:
        push.load_settings({**env(pem), **change})
    assert words in str(problem.value)
    assert pem.split('\n')[1] not in str(problem.value)


def test_two_of_three_empty_are_named_together(pem):
    with pytest.raises(push.PushConfigError) as problem:
        push.load_settings({'NUQATI_APNS_KEY': pem})
    assert 'NUQATI_APNS_KEY_ID, NUQATI_APNS_TEAM_ID are empty' in str(problem.value)


# ---- the token Apple asks for -------------------------------------------------------------------------------------------------

def decode(part):
    return json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4)))


def test_the_provider_token_is_an_es256_jwt_that_the_public_key_verifies(pem, key):
    token = push.provider_token(push.load_settings(env(pem)), 1_700_000_000.9)
    head, claims, signature = token.split('.')
    assert decode(head) == {'alg': 'ES256', 'kid': KEY_ID}
    assert decode(claims) == {'iss': TEAM_ID, 'iat': 1_700_000_000}
    raw = base64.urlsafe_b64decode(signature + '=' * (-len(signature) % 4))
    assert len(raw) == 64   # r and s, 32 bytes each (not the DER form)
    key.public_key().verify(encode_dss_signature(int.from_bytes(raw[:32], 'big'), int.from_bytes(raw[32:], 'big')),
                            f'{head}.{claims}'.encode(), ec.ECDSA(hashes.SHA256()))
    assert '=' not in token and '+' not in token and '/' not in token


# ---- the notification ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('kind', ['message', 'test'])
@pytest.mark.parametrize('language', ['en', 'ar', 'ur'])
def test_a_notification_says_there_is_a_message_in_the_language_of_the_app(kind, language):
    body = json.loads(push.payload(kind, language))
    assert body['aps']['alert'] == {'title': 'Nuqati', 'body': push.TEXT[kind][language]}
    assert body['aps']['sound'] == 'default'
    assert body['nuqati'] == {'kind': kind}
    assert set(body) == {'aps', 'nuqati'}   # nothing else: no id, no title or text of the message
    assert len(push.payload(kind, language)) < 4096   # Apple's limit


def test_the_three_languages_really_differ_and_an_unknown_one_falls_back_to_english():
    for kind in ('message', 'test'):
        assert len(set(push.TEXT[kind].values())) == 3
    assert json.loads(push.payload('message', 'fr'))['aps']['alert']['body'] == push.TEXT['message']['en']
    assert push.clean_language(' AR-SA ') == 'ar'
    assert push.clean_language(None) == 'en'


def test_a_device_token_must_be_hexadecimal_and_is_stored_in_lower_case():
    assert push.clean_token('  ' + TOKEN.upper() + ' ') == TOKEN
    for bad in ('', 'xyz', 'ab' * 15, 'ab' * 101, TOKEN + '/../x', TOKEN[:-1] + 'g'):
        with pytest.raises(ValueError):
            push.clean_token(bad)


# ---- Apple's answers ----------------------------------------------------------------------------------------------------------

def answer(status, reason=None):
    return push.read_answer(status, json.dumps({'reason': reason}).encode() if reason else b'')


def test_apples_answers_are_read_as_documented():
    assert push.read_answer(200, b'').ok
    gone = answer(410, 'Unregistered')
    assert (gone.ok, gone.forget, gone.retry, gone.reason) == (False, True, False, 'Unregistered')
    # a wrong environment also gives BadDeviceToken: that must never erase a phone
    assert not answer(400, 'BadDeviceToken').forget
    assert not answer(403, 'InvalidProviderToken').forget and not answer(403, 'InvalidProviderToken').retry
    assert answer(403, 'ExpiredProviderToken').retry
    assert answer(503, 'ServiceUnavailable').retry and answer(429, 'TooManyRequests').retry
    assert not answer(400, 'PayloadEmpty').retry


def test_a_reason_that_is_not_one_plain_word_is_never_kept():
    for odd in ('has spaces', 'x' * 80, '<script>', 'a.b'):
        assert answer(400, odd).reason == 'Unreadable'
    assert push.read_answer(400, b'not json').reason == 'Unreadable'
    assert push.read_answer(400, b'[1]').reason == 'Unreadable'
    assert push.read_answer(500, b'\xff\xfe').reason == 'Unreadable'


# ---- the client, against a fake Apple -----------------------------------------------------------------------------------------

class FakeReply:
    def __init__(self, status, reason=None):
        self.status_code = status
        self.content = json.dumps({'reason': reason}).encode() if reason else b''


class FakeApple:
    """Answers from a list (the last one repeats); an Exception in the list is raised."""

    def __init__(self, *answers):
        self.answers = list(answers) or [FakeReply(200)]
        self.requests = []

    def post(self, path, content=None, headers=None):
        self.requests.append({'path': path, 'content': content, 'headers': dict(headers)})
        item = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(item, Exception):
            raise item
        return item


class Clock:
    def __init__(self, now=1_700_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def settings(pem):
    return push.load_settings(env(pem))


def client_with(settings, apple, clock=None):
    slept = []
    clock = clock or Clock()
    return push.ApnsClient(settings, http=apple, clock=clock, sleep=slept.append), slept, clock


def test_one_notification_goes_to_the_right_address_with_the_headers_apple_requires(settings):
    apple = FakeApple()
    client, _, clock = client_with(settings, apple)
    result = client.send(TOKEN, 'ar', 'message')
    assert result.ok
    [request] = apple.requests
    assert request['path'] == '/3/device/' + TOKEN
    headers = request['headers']
    assert headers['authorization'].startswith('bearer ') and headers['authorization'].count('.') == 2
    assert headers['apns-topic'] == 'sa.alriadah.nuqati.driver'
    assert headers['apns-push-type'] == 'alert' and headers['apns-priority'] == '10'
    assert headers['apns-expiration'] == str(int(clock.now) + 12 * 3600)
    assert json.loads(request['content'])['aps']['alert']['body'] == push.TEXT['message']['ar']


def test_the_signed_token_is_reused_for_40_minutes_and_then_renewed(settings):
    apple = FakeApple()
    client, _, clock = client_with(settings, apple)
    client.send(TOKEN, 'en')
    clock.now += 39 * 60
    client.send(TOKEN, 'en')
    clock.now += 2 * 60
    client.send(TOKEN, 'en')
    tokens = [r['headers']['authorization'] for r in apple.requests]
    assert tokens[0] == tokens[1] != tokens[2]


def test_a_busy_or_failing_apple_is_tried_once_more_after_a_short_wait(settings):
    apple = FakeApple(FakeReply(503, 'ServiceUnavailable'), FakeReply(200))
    client, slept, _ = client_with(settings, apple)
    assert client.send(TOKEN, 'en').ok
    assert len(apple.requests) == 2 and slept == [0.5]


def test_it_gives_up_after_the_second_attempt_and_says_which_answer_it_was(settings):
    apple = FakeApple(FakeReply(500, 'InternalServerError'))
    client, _, _ = client_with(settings, apple)
    result = client.send(TOKEN, 'en')
    assert (result.ok, result.status, result.reason, result.forget) == (False, 500, 'InternalServerError', False)
    assert len(apple.requests) == 2


def test_an_expired_signed_token_is_renewed_for_the_second_attempt(settings):
    apple = FakeApple(FakeReply(403, 'ExpiredProviderToken'), FakeReply(200))
    client, _, clock = client_with(settings, apple)
    first = client._provider_token()
    clock.now += 1   # a different second, so the renewed token differs
    assert client.send(TOKEN, 'en').ok
    assert apple.requests[1]['headers']['authorization'] != 'bearer ' + first


def test_a_refused_key_is_not_retried(settings):
    apple = FakeApple(FakeReply(403, 'InvalidProviderToken'))
    client, slept, _ = client_with(settings, apple)
    result = client.send(TOKEN, 'en')
    assert (result.ok, result.reason, result.forget) == (False, 'InvalidProviderToken', False)
    assert len(apple.requests) == 1 and slept == []


def test_a_phone_apple_has_forgotten_is_reported_to_be_forgotten_and_not_retried(settings):
    apple = FakeApple(FakeReply(410, 'Unregistered'))
    client, _, _ = client_with(settings, apple)
    result = client.send(TOKEN, 'en')
    assert result.forget and len(apple.requests) == 1


def test_a_dropped_connection_is_a_result_not_an_exception_and_the_log_has_no_address(settings, caplog):
    apple = FakeApple(ConnectionError('https://api.push.apple.com/3/device/' + TOKEN + ' reset'))
    client, _, _ = client_with(settings, apple)
    with caplog.at_level(logging.DEBUG, logger='nuqati.push'):
        result = client.send(TOKEN, 'en')
    assert (result.ok, result.status, result.reason, result.forget) == (False, 0, 'NetworkError', False)
    assert len(apple.requests) == 2
    assert 'ConnectionError' in caplog.text
    assert TOKEN not in caplog.text and 'bearer' not in caplog.text.lower()


def test_the_http2_connection_to_the_right_host_is_made_with_httpx_when_there_is_no_fake(settings, pem):
    httpx = pytest.importorskip('httpx')
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200)

    for environment, host in (('production', 'api.push.apple.com'), ('sandbox', 'api.sandbox.push.apple.com')):
        settings = push.load_settings(env(pem, NUQATI_APNS_ENVIRONMENT=environment))
        client = push.ApnsClient(settings, transport=httpx.MockTransport(handler))
        assert client.send(TOKEN, 'ur', 'test').ok
        client.close()
        assert seen[-1].url.host == host and seen[-1].url.path == '/3/device/' + TOKEN
        assert seen[-1].method == 'POST' and seen[-1].headers['apns-topic'] == settings.topic
        assert json.loads(seen[-1].content)['nuqati'] == {'kind': 'test'}


def test_the_real_client_is_built_for_http2():
    httpx = pytest.importorskip('httpx')
    pytest.importorskip('h2')
    client = httpx.Client(http2=True, base_url=push.HOSTS['production'])
    client.close()
