"""Android push (backend/app/fcm_logic.py): the settings, the sign-in token, the notification, how Google's answers are read and the client,
against a fake Google. No network and no Firebase project needed; that Google accepts the real key is the first real test of
docs/OPERATIONS.md section 16."""
import base64
import json
import logging
import urllib.parse

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from app import fcm_logic, push_logic

DEVICE = "dXJ0eXBlOjE2MDUw-example_registration:token-0123456789abcdefghijklmnopqrstuvwxyz"
PROJECT = "nuqati-test-1a2b3"
EMAIL = "fcm-sender@nuqati-test-1a2b3.iam.gserviceaccount.com"


@pytest.fixture(scope="module")
def key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _pem(key) -> str:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()


def _account(key, **changes) -> dict:
    data = {"type": "service_account", "project_id": PROJECT, "client_email": EMAIL, "private_key": _pem(key),
            "token_uri": "https://oauth2.googleapis.com/token"}
    data.update(changes)
    return data


def _json(key, **changes) -> str:
    return json.dumps(_account(key, **changes))


# --- the settings ----------------------------------------------------------------------------------------------------------------------

def test_the_key_file_may_be_json_base64_or_pasted_with_raw_line_breaks(key):
    text = _json(key)
    for raw in (text, base64.b64encode(text.encode()).decode(), "  " + text + "\n"):
        settings = fcm_logic.read_account(raw)
        assert (settings.project_id, settings.client_email) == (PROJECT, EMAIL)
    broken = text.replace("\\n", "\n")   # the line breaks of the key written out raw inside the JSON string
    assert fcm_logic.read_account(broken).client_email == EMAIL
    doubled = json.dumps(_account(key, private_key=_pem(key).replace("\n", "\\n")))   # \n written as two characters inside the value
    assert fcm_logic.read_account(doubled).client_email == EMAIL


def test_nothing_set_means_not_set_up_and_half_set_up_is_an_error(key):
    assert fcm_logic.load_settings({}) is None
    assert fcm_logic.load_settings({"NUQATI_FCM_SERVICE_ACCOUNT": "  "}) is None
    with pytest.raises(push_logic.PushConfigError, match="half set up"):
        fcm_logic.load_settings({"NUQATI_FCM_PROJECT_ID": PROJECT})
    assert fcm_logic.load_settings({"NUQATI_FCM_SERVICE_ACCOUNT": _json(key)}).project_id == PROJECT


def test_the_project_id_can_be_set_by_hand_and_must_exist(key):
    assert fcm_logic.load_settings({"NUQATI_FCM_SERVICE_ACCOUNT": _json(key), "NUQATI_FCM_PROJECT_ID": "other-project-9"}).project_id == "other-project-9"
    without = json.dumps({k: v for k, v in _account(key).items() if k != "project_id"})
    with pytest.raises(push_logic.PushConfigError, match="project id"):
        fcm_logic.read_account(without)
    assert fcm_logic.read_account(without, "from-the-setting-1").project_id == "from-the-setting-1"
    with pytest.raises(push_logic.PushConfigError, match="project id"):
        fcm_logic.read_account(_json(key), "UPPER CASE!")


@pytest.mark.parametrize("raw", ["not json at all !!", "[]", '{"type": "authorized_user"}',
                                 '{"type": "service_account", "client_email": "nobody"}'])
def test_a_wrong_file_is_refused_with_a_sentence_that_says_what_to_do(raw):
    with pytest.raises(push_logic.PushConfigError) as problem:
        fcm_logic.read_account(raw)
    assert "NUQATI_FCM_SERVICE_ACCOUNT" in str(problem.value)


def test_a_cut_off_key_and_a_key_of_the_wrong_kind_are_refused_without_printing_the_key(key):
    pem = _pem(key)
    for bad in (pem[:120], pem.replace("MII", "XXX", 1)):
        with pytest.raises(push_logic.PushConfigError) as problem:
            fcm_logic.read_account(_json(key, private_key=bad))
        assert pem.splitlines()[1] not in str(problem.value)
    ec_pem = ec.generate_private_key(ec.SECP256R1()).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                                  serialization.NoEncryption()).decode()
    with pytest.raises(push_logic.PushConfigError, match="RSA"):
        fcm_logic.read_account(_json(key, private_key=ec_pem))


# --- the sign-in token -----------------------------------------------------------------------------------------------------------------

def test_the_sign_in_token_is_rs256_with_the_scope_the_audience_and_an_hour(key):
    settings = fcm_logic.read_account(_json(key))
    head, claims, signature = fcm_logic.sign_in_assertion(settings, 1_700_000_000).split(".")
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    assert json.loads(base64.urlsafe_b64decode(pad(head))) == {"alg": "RS256", "typ": "JWT"}
    data = json.loads(base64.urlsafe_b64decode(pad(claims)))
    assert data == {"iss": EMAIL, "scope": "https://www.googleapis.com/auth/firebase.messaging", "aud": "https://oauth2.googleapis.com/token",
                    "iat": 1_700_000_000, "exp": 1_700_003_600}
    key.public_key().verify(base64.urlsafe_b64decode(pad(signature)), (head + "." + claims).encode(), padding.PKCS1v15(), hashes.SHA256())


# --- what is sent ----------------------------------------------------------------------------------------------------------------------

def test_the_registration_token_keeps_its_case_and_a_bad_one_is_refused():
    assert fcm_logic.clean_token("  " + DEVICE + "  ") == DEVICE
    for bad in ("", "short", "has space in it " * 3, "a" * 600, "emoji-\U0001F600-" + "a" * 30):
        with pytest.raises(ValueError):
            fcm_logic.clean_token(bad)


def test_the_notification_says_that_there_is_a_message_and_carries_nothing_of_it():
    for language in ("en", "ar", "ur"):
        sent = fcm_logic.message(DEVICE, language)["message"]
        assert sent["token"] == DEVICE
        assert sent["notification"] == {"title": "Nuqati", "body": push_logic.TEXT["message"][language]}
        assert sent["data"] == {"nuqati_kind": "message"}
        assert sent["android"]["priority"] == "HIGH" and sent["android"]["ttl"] == "43200s"
        assert sent["android"]["notification"] == {"channel_id": "nuqati_messages_v1", "tag": "nuqati-message", "sound": "default"}
    assert fcm_logic.message(DEVICE, "fr")["message"]["notification"]["body"] == push_logic.TEXT["message"]["en"], "an unknown language falls back to English"
    test = fcm_logic.message(DEVICE, "en", "test")["message"]
    assert test["notification"]["body"] == push_logic.TEXT["test"]["en"] and test["android"]["notification"]["tag"] == "nuqati-test"


# --- Google's answers ------------------------------------------------------------------------------------------------------------------

def _error(status, code=None, grpc=None):
    error = {"code": status, "message": "text that is never stored"}
    if grpc:
        error["status"] = grpc
    if code:
        error["details"] = [{"@type": "type.googleapis.com/google.firebase.fcm.v1.FcmError", "errorCode": code}]
    return json.dumps({"error": error}).encode()


def test_only_unregistered_makes_the_server_forget_a_phone():
    ok = fcm_logic.read_answer(200, b'{"name": "projects/x/messages/1"}')
    assert ok.ok and not ok.forget
    gone = fcm_logic.read_answer(404, _error(404, "UNREGISTERED", "NOT_FOUND"))
    assert (gone.ok, gone.forget, gone.reason, gone.retry) == (False, True, "UNREGISTERED", False)
    # a wrong project id gives a plain NOT_FOUND, a token of another project SENDER_ID_MISMATCH: one wrong setting must not erase every phone
    for status, code, grpc in ((404, None, "NOT_FOUND"), (403, "SENDER_ID_MISMATCH", "PERMISSION_DENIED"), (400, "INVALID_ARGUMENT", "INVALID_ARGUMENT")):
        answer = fcm_logic.read_answer(status, _error(status, code, grpc))
        assert not answer.ok and not answer.forget and not answer.retry
        assert answer.reason == (code or grpc)


def test_busy_and_expired_answers_are_worth_one_more_try():
    for status, code in ((503, "UNAVAILABLE"), (500, "INTERNAL"), (429, "QUOTA_EXCEEDED"), (401, None)):
        assert fcm_logic.read_answer(status, _error(status, code)).retry, status


def test_an_unreadable_answer_or_an_odd_reason_is_never_stored_as_text():
    for body in (b"", b"<html>bad gateway</html>", b"[1, 2]", json.dumps({"error": {"details": [{"errorCode": "evil text; DROP TABLE"}]}}).encode()):
        assert fcm_logic.read_answer(400, body).reason == "Unreadable"


# --- the client ------------------------------------------------------------------------------------------------------------------------

class Google:
    """A fake Google: the token address and the send address, each with a queue of answers; a queue that runs dry answers 200."""

    def __init__(self, sends=(), tokens=()):
        self.sends, self.tokens, self.calls = list(sends), list(tokens), []

    def post(self, url, content=None, headers=None):
        self.calls.append((url, content, dict(headers or {})))
        queue = self.tokens if url == "https://oauth2.googleapis.com/token" else self.sends
        answer = queue.pop(0) if queue else ((200, json.dumps({"access_token": "ya29.token-%d" % len(self.calls), "expires_in": 3600}).encode())
                                             if url == "https://oauth2.googleapis.com/token" else (200, b'{"name": "projects/x/messages/1"}'))
        if isinstance(answer, Exception):
            raise answer
        return type("Answer", (), {"status_code": answer[0], "content": answer[1]})()


def _client(key, google, now=None):
    clock = {"now": 1_700_000_000.0}
    slept = []
    client = fcm_logic.FcmClient(fcm_logic.read_account(_json(key)), http=google, clock=lambda: clock["now"], sleep=slept.append)
    return client, clock, slept


def _sends(google):
    return [c for c in google.calls if c[0] != "https://oauth2.googleapis.com/token"]


def test_a_send_signs_in_once_and_posts_the_notification_to_the_project(key):
    google = Google()
    client, clock, _ = _client(key, google)
    assert client.send(DEVICE, "ar").ok and client.send(DEVICE, "en", "test").ok
    token_calls = [c for c in google.calls if c[0] == "https://oauth2.googleapis.com/token"]
    assert len(token_calls) == 1, "one sign-in serves both notifications"
    form = urllib.parse.parse_qs(token_calls[0][1].decode())
    assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"] and form["assertion"][0].count(".") == 2
    url, body, headers = _sends(google)[0]
    assert url == f"https://fcm.googleapis.com/v1/projects/{PROJECT}/messages:send"
    assert headers["authorization"].startswith("Bearer ya29.token-") and headers["content-type"].startswith("application/json")
    sent = json.loads(body.decode("utf-8"))
    assert sent["message"]["notification"]["body"] == push_logic.TEXT["message"]["ar"]
    assert push_logic.TEXT["message"]["ar"] in body.decode("utf-8"), "Arabic goes out as text, not as escapes"


def test_the_access_token_is_renewed_before_it_ends(key):
    google = Google()
    client, clock, _ = _client(key, google)
    client.send(DEVICE, "en")
    clock["now"] += 3000     # still valid (3600 s minus the margin)
    client.send(DEVICE, "en")
    assert sum(1 for c in google.calls if "oauth2" in c[0]) == 1
    clock["now"] += 600      # now inside the margin
    client.send(DEVICE, "en")
    assert sum(1 for c in google.calls if "oauth2" in c[0]) == 2


def test_an_expired_access_token_is_replaced_and_the_notification_sent_again(key):
    google = Google(sends=[(401, _error(401, None, "UNAUTHENTICATED"))])
    client, _, slept = _client(key, google)
    assert client.send(DEVICE, "en").ok
    assert sum(1 for c in google.calls if "oauth2" in c[0]) == 2 and len(_sends(google)) == 2 and slept == [0.5]


def test_a_busy_google_is_asked_once_more_and_then_the_answer_stands(key):
    google = Google(sends=[(503, _error(503, "UNAVAILABLE")), (200, b"{}")])
    client, _, _ = _client(key, google)
    assert client.send(DEVICE, "en").ok
    failing = Google(sends=[(503, _error(503, "UNAVAILABLE")), (503, _error(503, "UNAVAILABLE"))])
    client, _, _ = _client(key, failing)
    answer = client.send(DEVICE, "en")
    assert not answer.ok and answer.reason == "UNAVAILABLE" and len(_sends(failing)) == 2


def test_a_forgotten_phone_is_reported_and_not_retried(key):
    google = Google(sends=[(404, _error(404, "UNREGISTERED", "NOT_FOUND"))])
    client, _, _ = _client(key, google)
    answer = client.send(DEVICE, "en")
    assert answer.forget and len(_sends(google)) == 1


def test_a_refused_sign_in_is_a_result_and_not_an_exception(key, caplog):
    google = Google(tokens=[(400, json.dumps({"error": "invalid_grant", "error_description": "Invalid JWT Signature."}).encode())])
    client, _, _ = _client(key, google)
    with caplog.at_level(logging.WARNING, logger="nuqati.push"):
        answer = client.send(DEVICE, "en")
    assert (answer.ok, answer.reason, answer.forget) == (False, "SIGN_IN_FAILED", False)
    assert "NUQATI_FCM_SERVICE_ACCOUNT" in caplog.text and _sends(google) == []


def test_a_dropped_connection_is_a_result_and_never_an_exception(key):
    google = Google(sends=[ConnectionError("reset"), ConnectionError("reset")])
    client, _, slept = _client(key, google)
    answer = client.send(DEVICE, "en")
    assert (answer.ok, answer.reason, answer.retry, answer.forget) == (False, "NetworkError", True, False) and slept == [0.5]


def test_no_key_token_or_text_reaches_the_log(key, caplog):
    secret = _pem(key).splitlines()[1]
    google = Google(sends=[(403, _error(403, "SENDER_ID_MISMATCH", "PERMISSION_DENIED")), (403, _error(403, "SENDER_ID_MISMATCH", "PERMISSION_DENIED"))])
    client, _, _ = _client(key, google)
    with caplog.at_level(logging.DEBUG):
        client.send(DEVICE, "ar")
    assert caplog.records, "a refusal is logged so that the operator can fix the setting"
    text = caplog.text
    assert secret not in text and DEVICE not in text and "ya29" not in text and push_logic.TEXT["message"]["ar"] not in text
    assert "google-services.json" in text
