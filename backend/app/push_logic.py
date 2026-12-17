"""Push notifications to the iPhone driver app through Apple's push service (APNs): the rules, without the database or the framework.

What is here, and why it can be tested without Apple:

  * the settings (NUQATI_APNS_*) and the key Apple issues for push (the AuthKey_XXXX.p8 file), read forgivingly: a key pasted into a
    settings file often arrives with its line breaks changed, so the same repairs as ops/ios/store_api_key.py are made, and the
    base64 form of the file is accepted too;
  * the signed token Apple asks for (ES256, kept for 40 minutes: Apple refuses a new one within 20 minutes and an old one after 60);
  * the text of a notification, in the three languages of the app. It never carries the message itself (a notification is shown on a
    locked screen and passes through Apple): it says that there is a new message, and the driver reads it in the app;
  * how Apple's answer is read: which answers mean "this phone is gone, forget it" and which only mean "try later" or "fix the settings";
  * the client that sends, with the network transport injectable, so the tests use a fake Apple.

httpx (HTTP/2, Apple's push service is not reachable over HTTP/1.1) is imported when the first push is sent, so everything above works
without it. Nothing here writes a key, a token or a message text to a log: only the class of an error and Apple's one-word reason.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, Mapping

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

log = logging.getLogger('nuqati.push')

HOSTS = {'production': 'https://api.push.apple.com', 'sandbox': 'https://api.sandbox.push.apple.com'}
DEFAULT_TOPIC = 'sa.alriadah.nuqati.driver'   # the bundle identifier of the driver app (ops/ios/prepare_ios_project.py)
LANGUAGES = ('en', 'ar', 'ur')
TOKEN_LIFETIME_SECONDS = 40 * 60              # Apple: not renewed more often than every 20 minutes, refused after 60
NOTIFICATION_LIFETIME_SECONDS = 12 * 60 * 60  # a phone that is off for longer than this is told nothing: the app shows the inbox
MAX_DEVICES_PER_DRIVER = 10                   # a driver with a new phone every year never accumulates more than this

TOKEN_PATTERN = re.compile(r'^[0-9a-fA-F]{32,200}$')   # what Apple issues: hexadecimal, 64 characters today
REASON_PATTERN = re.compile(r'^[A-Za-z]{1,40}$')       # Apple's reason is one word; anything else is not stored or logged

ENV_NAMES = ('NUQATI_APNS_KEY', 'NUQATI_APNS_KEY_ID', 'NUQATI_APNS_TEAM_ID')

# Written in two pieces so that the repository check that refuses private-key text in tracked files (test_repo_hygiene.py) does not
# take these two labels for a key.
PEM_HEADER = '-----BEGIN ' + 'PRIVATE KEY-----'
PEM_FOOTER = '-----END ' + 'PRIVATE KEY-----'

TEXT = {
    'message': {
        'en': 'You have a new message from your company.',
        'ar': 'لديك رسالة جديدة من شركتك.',
        'ur': 'آپ کی کمپنی کی طرف سے آپ کے لیے نیا پیغام ہے۔',
    },
    'vehicle': {
        'en': 'Your vehicle was changed by your company. Open Nuqati to see it.',
        'ar': 'غيّرت شركتك مركبتك. افتح نقاطي لمعرفة التفاصيل.',
        'ur': 'آپ کی کمپنی نے آپ کی گاڑی تبدیل کر دی ہے۔ تفصیل کے لیے نقاطی کھولیں۔',
    },
    'odometer': {   # 18 December 2026: the company set the vehicle's odometer on the vehicle page
        'en': "Your company updated your vehicle's odometer. Open Nuqati to see it.",
        'ar': 'حدّثت شركتك عداد مركبتك. افتح نقاطي لمعرفة القراءة الجديدة.',
        'ur': 'آپ کی کمپنی نے آپ کی گاڑی کا اوڈومیٹر اپ ڈیٹ کر دیا ہے۔ دیکھنے کے لیے نقاطی کھولیں۔',
    },
    'test': {
        'en': 'Test notification: notifications work on this phone.',
        'ar': 'إشعار تجريبي: الإشعارات تعمل على هذا الهاتف.',
        'ur': 'ٹیسٹ اطلاع: اس فون پر اطلاعات کام کر رہی ہیں۔',
    },
}
TITLE = 'Nuqati'


class PushConfigError(ValueError):
    """The push settings are present but not usable. The message says what to fix and never contains the key."""


@dataclass(frozen=True)
class Settings:
    key: ec.EllipticCurvePrivateKey
    key_id: str
    team_id: str
    topic: str
    environment: str   # 'production' (TestFlight and the App Store) or 'sandbox' (a build run from Xcode)


# ---- the key ------------------------------------------------------------------------------------------------------------

def _clean(text: str) -> str:
    text = text.replace('﻿', '').replace('\r', '')
    text = text.replace('\\r\\n', '\n').replace('\\n', '\n')   # a key written on one line with \n between the lines
    return text.strip().strip('\'"').strip()


def _body(text: str) -> str:
    return re.sub(r'\s+', '', re.sub(r'-----(?:BEGIN|END) [A-Z ]+-----', '', text))


def _der(secret: str, *, second_try: bool = False) -> bytes:
    body = _body(_clean(secret))
    if not re.fullmatch(r'[A-Za-z0-9+/]+={0,2}', body):
        raise PushConfigError('NUQATI_APNS_KEY is not the text of the AuthKey_*.p8 file from Apple (it has characters a key never has). '
                              'Paste the whole contents of the file, or its base64 form (base64 -w0 AuthKey_XXXX.p8).')
    try:
        raw = base64.b64decode(body + '=' * (-len(body) % 4), validate=True)
    except (binascii.Error, ValueError):
        raise PushConfigError('NUQATI_APNS_KEY is damaged (it is not valid base64 text). Copy the file again.') from None
    if raw.startswith(b'-----') and not second_try:
        try:   # the whole file was base64-encoded: read what is inside
            return _der(raw.decode('ascii'), second_try=True)
        except UnicodeDecodeError:
            raise PushConfigError('NUQATI_APNS_KEY is damaged. Copy the file again.') from None
    return raw


def read_key(secret: str) -> ec.EllipticCurvePrivateKey:
    """The private key of the AuthKey_*.p8 file given as text, or PushConfigError."""
    if not secret or not secret.strip():
        raise PushConfigError('NUQATI_APNS_KEY is empty.')
    der = _der(secret)
    try:
        key = serialization.load_der_private_key(der, password=None)
    except (ValueError, TypeError):
        raise PushConfigError('NUQATI_APNS_KEY is not a usable private key: it is incomplete or has lost characters. Copy the file again.') from None
    if not isinstance(key, ec.EllipticCurvePrivateKey) or key.curve.name != 'secp256r1':
        raise PushConfigError('NUQATI_APNS_KEY is a private key, but not the kind Apple issues for push notifications (an elliptic-curve '
                              'P-256 key, the AuthKey_*.p8 file from Certificates, Identifiers & Profiles > Keys). The App Store Connect '
                              'API key is a different key and cannot send push notifications.')
    return key


# ---- the settings -------------------------------------------------------------------------------------------------------

def load_settings(env: Mapping[str, str]) -> Settings | None:
    """None when push is not set up at all (nothing is sent and nothing is wrong); PushConfigError when it is set up wrongly."""
    given = {name: (env.get(name) or '').strip() for name in ENV_NAMES}
    for name in ('NUQATI_APNS_KEY_ID', 'NUQATI_APNS_TEAM_ID'):
        given[name] = given[name].upper()
    if not any(given.values()):
        return None
    missing = [name for name, value in given.items() if not value]
    if missing:
        raise PushConfigError('Push notifications are half set up: ' + ', '.join(missing) + (' is' if len(missing) == 1 else ' are') + ' empty.')
    if not re.fullmatch(r'[A-Z0-9]{10}', given['NUQATI_APNS_KEY_ID']):
        raise PushConfigError('NUQATI_APNS_KEY_ID must be the 10-character Key ID shown next to the key at developer.apple.com (letters and digits).')
    if not re.fullmatch(r'[A-Z0-9]{10}', given['NUQATI_APNS_TEAM_ID']):
        raise PushConfigError('NUQATI_APNS_TEAM_ID must be the 10-character Team ID of the Apple Developer account (letters and digits).')
    topic = (env.get('NUQATI_APNS_TOPIC') or '').strip() or DEFAULT_TOPIC
    if not re.fullmatch(r'[A-Za-z0-9.\-]{3,100}', topic):
        raise PushConfigError('NUQATI_APNS_TOPIC must be the bundle identifier of the driver app (for example ' + DEFAULT_TOPIC + ').')
    environment = (env.get('NUQATI_APNS_ENVIRONMENT') or '').strip().lower() or 'production'
    if environment not in HOSTS:
        raise PushConfigError('NUQATI_APNS_ENVIRONMENT must be production (TestFlight and the App Store) or sandbox (an app run from Xcode).')
    return Settings(read_key(given['NUQATI_APNS_KEY']), given['NUQATI_APNS_KEY_ID'], given['NUQATI_APNS_TEAM_ID'], topic, environment)


# ---- what is sent -------------------------------------------------------------------------------------------------------

def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def provider_token(settings: Settings, now: float) -> str:
    """The signed token Apple asks for in every request (a JSON Web Token, ES256)."""
    head = _b64url(json.dumps({'alg': 'ES256', 'kid': settings.key_id}, separators=(',', ':')).encode())
    claims = _b64url(json.dumps({'iss': settings.team_id, 'iat': int(now)}, separators=(',', ':')).encode())
    signed = f'{head}.{claims}'
    r, s = decode_dss_signature(settings.key.sign(signed.encode('ascii'), ec.ECDSA(hashes.SHA256())))
    return f'{signed}.{_b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}'


def clean_token(token: str) -> str:
    token = (token or '').strip().lower()
    if not TOKEN_PATTERN.match(token):
        raise ValueError('The device token is not the hexadecimal text Apple issues.')
    return token


def clean_language(language: str | None) -> str:
    language = (language or '').strip().lower()[:2]
    return language if language in LANGUAGES else 'en'


def payload(kind: str, language: str) -> bytes:
    """The body of one notification. It names a kind ('message' or 'test') and nothing from the message itself."""
    text = TEXT[kind][clean_language(language)]
    return json.dumps({'aps': {'alert': {'title': TITLE, 'body': text}, 'sound': 'default', 'thread-id': 'nuqati-messages'},
                       'nuqati': {'kind': kind}}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


@dataclass(frozen=True)
class Result:
    ok: bool
    status: int          # Apple's HTTP status, 0 when Apple was not reached
    reason: str          # Apple's one-word reason, or 'NetworkError' / 'Unreadable'; empty when ok
    forget: bool         # True: Apple says this phone no longer has the app, so its token is deleted
    retry: bool = False  # worth trying once more (a server error, a busy moment, a dropped connection)


def read_answer(status: int, body: bytes) -> Result:
    """How Apple's answer to one notification is read."""
    if status == 200:
        return Result(True, 200, '', False)
    reason = ''
    try:
        found = json.loads(body.decode('utf-8')).get('reason', '')
        reason = found if isinstance(found, str) and REASON_PATTERN.match(found) else ''
    except (ValueError, AttributeError, UnicodeDecodeError):
        pass
    reason = reason or 'Unreadable'
    # 410: the app was removed from the phone or the token was replaced. 400 BadDeviceToken is NOT treated like this: it is also what
    # Apple says when this server uses the wrong environment, and one wrong setting must not erase every phone.
    forget = status == 410
    return Result(False, status, reason, forget, retry=status >= 500 or status == 429 or reason == 'ExpiredProviderToken')


class ApnsClient:
    """Sends notifications to Apple. One per process; it keeps one HTTP/2 connection open and reuses it, as Apple asks."""

    def __init__(self, settings: Settings, *, http=None, transport=None, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep):
        """`http` replaces the connection altogether (anything with `post(path, content=, headers=)` that answers with `status_code` and
        `content`); `transport` is an httpx transport (httpx.MockTransport) under the real client. Both are for the tests."""
        self.settings = settings
        self._transport = transport
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._http = http
        self._token = ''
        self._token_made = 0.0

    def _client(self):
        with self._lock:
            if self._http is None:
                import httpx   # here and not at the top: the rules above need no network library
                self._http = httpx.Client(base_url=HOSTS[self.settings.environment], http2=self._transport is None,
                                          timeout=httpx.Timeout(10.0, connect=5.0), transport=self._transport)
            return self._http

    def _provider_token(self, *, renew: bool = False) -> str:
        with self._lock:
            now = self._clock()
            if renew or not self._token or now - self._token_made >= TOKEN_LIFETIME_SECONDS:
                self._token, self._token_made = provider_token(self.settings, now), now
            return self._token

    def send(self, device_token: str, language: str, kind: str = 'message') -> Result:
        """One notification to one phone. Never raises: a failure is a Result."""
        last = Result(False, 0, 'NetworkError', False, retry=True)
        for attempt in range(2):
            if attempt:
                self._sleep(0.5)
            try:
                answer = self._client().post(
                    '/3/device/' + device_token, content=payload(kind, language),
                    headers={'authorization': 'bearer ' + self._provider_token(renew=last.reason in ('ExpiredProviderToken',)),
                             'apns-topic': self.settings.topic, 'apns-push-type': 'alert', 'apns-priority': '10',
                             'apns-expiration': str(int(self._clock()) + NOTIFICATION_LIFETIME_SECONDS),
                             'content-type': 'application/json'})
                last = read_answer(answer.status_code, answer.content)
            except Exception as exc:   # a dropped connection, a timeout, a missing library: reported as a class name only
                log.warning('push: Apple was not reached (%s)', type(exc).__name__)
                last = Result(False, 0, 'NetworkError', False, retry=True)
            if last.ok or not last.retry:
                break
        if not last.ok and last.status in (401, 403):
            log.warning('push: Apple refused the key or the settings (%s). Check NUQATI_APNS_KEY, _KEY_ID, _TEAM_ID and _TOPIC.', last.reason)
        return last

    def close(self) -> None:
        with self._lock:
            if self._http is not None:
                self._http.close()
                self._http = None
