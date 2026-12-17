"""Push notifications to the Android driver app through Google's push service (Firebase Cloud Messaging, FCM): the rules, without the
database or the framework. The twin of push_logic.py (Apple), and written the same way so it can be tested without Google.

What is here:

  * the settings (NUQATI_FCM_*): the key file of a Google "service account" (the JSON file Google Cloud gives out), read forgivingly: as
    JSON, as one line of base64, or pasted with raw line breaks inside the key;
  * the sign-in Google asks for before it accepts a notification: a signed token (RS256) that is exchanged for an access token valid for
    an hour; the access token is kept and renewed shortly before it ends;
  * the text of a notification, in the three languages of the app, the same words as on the iPhone (push_logic.TEXT). It never carries the
    message itself: a notification is shown on a locked screen and passes through Google. It says that there is a new message;
  * how Google's answer is read: which answers mean "this phone is gone, forget it" and which only mean "try later" or "fix the settings";
  * the client that sends, with the network injectable, so the tests use a fake Google.

Nothing here writes a key, a token or a message text to a log: only the class of an error and Google's one-word reason.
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
from urllib.parse import urlencode

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from .push_logic import NOTIFICATION_LIFETIME_SECONDS, TEXT, TITLE, PushConfigError, Result, clean_language

log = logging.getLogger('nuqati.push')

SCOPE = 'https://www.googleapis.com/auth/firebase.messaging'
SEND_URL = 'https://fcm.googleapis.com/v1/projects/{project}/messages:send'
DEFAULT_TOKEN_URI = 'https://oauth2.googleapis.com/token'
# The notification channel of messages in the driver app (main.dart creates it with the same id): the notification Google's library shows
# while the app is closed uses it, so it looks and sounds like the one the app raises itself.
CHANNEL_ID = 'nuqati_messages_v1'
# One notification per kind is kept: a second "new message" replaces the first instead of stacking identical lines, and the app removes it
# when it has announced the messages themselves (main.dart, nuqatiCheckInbox).
TAGS = {'message': 'nuqati-message', 'test': 'nuqati-test', 'vehicle': 'nuqati-vehicle', 'odometer': 'nuqati-odometer'}
ACCESS_TOKEN_MARGIN_SECONDS = 120    # a token is renewed this long before Google would refuse it

ENV_NAMES = ('NUQATI_FCM_SERVICE_ACCOUNT', 'NUQATI_FCM_PROJECT_ID')
TOKEN_PATTERN = re.compile(r'^[A-Za-z0-9_:\-]{20,500}$')   # what Firebase issues; case matters, so it is never lower-cased
REASON_PATTERN = re.compile(r'^[A-Z_]{1,40}$')              # Google's reason is one upper-case word such as UNREGISTERED
PROJECT_PATTERN = re.compile(r'^[a-z0-9][a-z0-9\-:.]{2,98}$')


@dataclass(frozen=True)
class Settings:
    project_id: str
    client_email: str
    key: rsa.RSAPrivateKey
    token_uri: str = DEFAULT_TOKEN_URI


# ---- the key file -------------------------------------------------------------------------------------------------------

def _load_json(raw: str) -> dict:
    text = (raw or '').strip().lstrip('﻿')
    if not text.startswith('{'):
        try:
            text = base64.b64decode(text + '=' * (-len(text) % 4), validate=False).decode('utf-8').strip()
        except (binascii.Error, ValueError, UnicodeDecodeError):
            raise PushConfigError('NUQATI_FCM_SERVICE_ACCOUNT is neither the JSON file of the service account nor its base64 form '
                                  '(base64 -w0 key.json).') from None
    try:
        data = json.loads(text, strict=False)   # strict=False: a key pasted with raw line breaks inside it still reads
    except ValueError:
        raise PushConfigError('NUQATI_FCM_SERVICE_ACCOUNT is not valid JSON. Paste the whole file, or its base64 form (base64 -w0 key.json).') from None
    if not isinstance(data, dict):
        raise PushConfigError('NUQATI_FCM_SERVICE_ACCOUNT is not the JSON file of a service account.')
    return data


def read_account(raw: str, project_override: str = '') -> Settings:
    """The settings of a service-account key file given as text, or PushConfigError (the message never contains the key)."""
    data = _load_json(raw)
    if data.get('type') != 'service_account':
        raise PushConfigError('NUQATI_FCM_SERVICE_ACCOUNT is not a service-account key (its "type" must be "service_account"). Create a key for a '
                              'service account in Firebase console > Project settings > Service accounts > Generate new private key.')
    email, pem = data.get('client_email'), data.get('private_key')
    if not isinstance(email, str) or '@' not in email or not isinstance(pem, str) or not pem.strip():
        raise PushConfigError('NUQATI_FCM_SERVICE_ACCOUNT lacks client_email or private_key. Download the key file again.')
    pem = pem.replace('\\n', '\n')
    try:
        key = serialization.load_pem_private_key(pem.encode('utf-8'), password=None)
    except (ValueError, TypeError):
        raise PushConfigError('The private key inside NUQATI_FCM_SERVICE_ACCOUNT is incomplete or damaged. Copy the key file again.') from None
    if not isinstance(key, rsa.RSAPrivateKey):
        raise PushConfigError('The private key inside NUQATI_FCM_SERVICE_ACCOUNT is not the RSA key Google issues for service accounts.')
    project = (project_override or str(data.get('project_id') or '')).strip()
    if not PROJECT_PATTERN.match(project):
        raise PushConfigError('The Firebase project id is missing or not valid: the key file has no project_id, set NUQATI_FCM_PROJECT_ID to the '
                              'project id shown in Firebase console > Project settings.')
    uri = data.get('token_uri')
    return Settings(project, email, key, uri if isinstance(uri, str) and uri.startswith('https://') else DEFAULT_TOKEN_URI)


def load_settings(env: Mapping[str, str]) -> Settings | None:
    """None when Android push is not set up at all (nothing is sent and nothing is wrong); PushConfigError when it is set up wrongly."""
    raw = (env.get('NUQATI_FCM_SERVICE_ACCOUNT') or '').strip()
    project = (env.get('NUQATI_FCM_PROJECT_ID') or '').strip()
    if not raw:
        if project:
            raise PushConfigError('Android push is half set up: NUQATI_FCM_PROJECT_ID is given but NUQATI_FCM_SERVICE_ACCOUNT is empty.')
        return None
    return read_account(raw, project)


# ---- what is sent -------------------------------------------------------------------------------------------------------

def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def sign_in_assertion(settings: Settings, now: float) -> str:
    """The signed token that is exchanged for an access token (a JSON Web Token, RS256)."""
    head = _b64url(json.dumps({'alg': 'RS256', 'typ': 'JWT'}, separators=(',', ':')).encode())
    claims = _b64url(json.dumps({'iss': settings.client_email, 'scope': SCOPE, 'aud': settings.token_uri,
                                 'iat': int(now), 'exp': int(now) + 3600}, separators=(',', ':')).encode())
    signed = f'{head}.{claims}'
    return f'{signed}.{_b64url(settings.key.sign(signed.encode("ascii"), padding.PKCS1v15(), hashes.SHA256()))}'


def clean_token(token: str) -> str:
    token = (token or '').strip()
    if not TOKEN_PATTERN.match(token):
        raise ValueError('The device token is not the registration token Firebase issues.')
    return token


def message(token: str, language: str, kind: str = 'message') -> dict:
    """The body of one notification. It names a kind ('message' or 'test') and nothing from the message itself."""
    text = TEXT[kind][clean_language(language)]
    return {'message': {
        'token': token,
        'notification': {'title': TITLE, 'body': text},
        'data': {'nuqati_kind': kind},
        'android': {'priority': 'HIGH', 'ttl': f'{NOTIFICATION_LIFETIME_SECONDS}s',
                    'notification': {'channel_id': CHANNEL_ID, 'tag': TAGS[kind], 'sound': 'default'}},
    }}


def read_answer(status: int, body: bytes) -> Result:
    """How Google's answer to one notification is read (the same Result as for Apple)."""
    if status == 200:
        return Result(True, 200, '', False)
    reason = ''
    try:
        error = json.loads(body.decode('utf-8')).get('error') or {}
        for detail in error.get('details') or []:
            code = detail.get('errorCode') if isinstance(detail, dict) else None
            if isinstance(code, str) and REASON_PATTERN.match(code):
                reason = code
                break
        if not reason and isinstance(error.get('status'), str) and REASON_PATTERN.match(error['status']):
            reason = error['status']
    except (ValueError, AttributeError, UnicodeDecodeError):
        pass
    reason = reason or 'Unreadable'
    # Only Google's own "UNREGISTERED" means the app is gone from that phone. A plain 404 NOT_FOUND is also what a wrong project id gives,
    # and INVALID_ARGUMENT / SENDER_ID_MISMATCH point at this server's settings: one wrong setting must not erase every phone.
    forget = reason == 'UNREGISTERED'
    retry = status >= 500 or status == 429 or status == 401 or reason in ('UNAVAILABLE', 'INTERNAL', 'QUOTA_EXCEEDED')
    return Result(False, status, reason, forget, retry=retry)


class _SignInFailed(Exception):
    def __init__(self, status: int):
        super().__init__(status)
        self.status = status


class FcmClient:
    """Sends notifications to Google. One per process; it keeps the access token and reuses it until shortly before it ends."""

    def __init__(self, settings: Settings, *, http=None, transport=None, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep):
        """`http` replaces the connection altogether (anything with `post(url, content=, headers=)` that answers with `status_code` and
        `content`); `transport` is an httpx transport (httpx.MockTransport) under the real client. Both are for the tests."""
        self.settings = settings
        self._transport = transport
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._http = http
        self._access = ''
        self._access_until = 0.0

    def _client(self):
        with self._lock:
            if self._http is None:
                import httpx   # here and not at the top: the rules above need no network library
                self._http = httpx.Client(timeout=httpx.Timeout(10.0, connect=5.0), transport=self._transport)
            return self._http

    def _access_token(self, *, renew: bool = False) -> str:
        with self._lock:
            now = self._clock()
            if not renew and self._access and now < self._access_until:
                return self._access
        form = urlencode({'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': sign_in_assertion(self.settings, now)})
        answer = self._client().post(self.settings.token_uri, content=form.encode('ascii'),
                                     headers={'content-type': 'application/x-www-form-urlencoded'})
        if answer.status_code != 200:
            raise _SignInFailed(answer.status_code)
        try:
            data = json.loads(answer.content.decode('utf-8'))
            access, lifetime = str(data['access_token']), int(data.get('expires_in') or 3600)
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            raise _SignInFailed(0) from None
        with self._lock:
            self._access, self._access_until = access, now + max(60, lifetime - ACCESS_TOKEN_MARGIN_SECONDS)
        return access

    def send(self, device_token: str, language: str, kind: str = 'message') -> Result:
        """One notification to one phone. Never raises: a failure is a Result."""
        last = Result(False, 0, 'NetworkError', False, retry=True)
        body = json.dumps(message(device_token, language, kind), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        for attempt in range(2):
            if attempt:
                self._sleep(0.5)
            try:
                access = self._access_token(renew=last.status == 401)
                answer = self._client().post(SEND_URL.format(project=self.settings.project_id), content=body,
                                             headers={'authorization': 'Bearer ' + access, 'content-type': 'application/json; charset=UTF-8'})
                last = read_answer(answer.status_code, answer.content)
            except _SignInFailed as exc:
                log.warning('push: Google refused the service-account sign-in (HTTP %s). Check NUQATI_FCM_SERVICE_ACCOUNT.', exc.status)
                last = Result(False, exc.status, 'SIGN_IN_FAILED', False, retry=exc.status >= 500 or exc.status == 0)
            except Exception as exc:   # a dropped connection, a timeout, a missing library: reported as a class name only
                log.warning('push: Google was not reached (%s)', type(exc).__name__)
                last = Result(False, 0, 'NetworkError', False, retry=True)
            if last.ok or not last.retry:
                break
        if not last.ok and last.status in (401, 403):
            log.warning('push: Google refused the notification (%s). Check that the Firebase Cloud Messaging API is enabled, that the '
                        'service account may send, and that the app was built with the google-services.json of the same Firebase project.', last.reason)
        return last

    def close(self) -> None:
        with self._lock:
            if self._http is not None:
                self._http.close()
                self._http = None
