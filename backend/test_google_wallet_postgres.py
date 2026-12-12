"""Live checks of the Google Wallet card on a real PostgreSQL database: the setup on the dashboard, the driver's link, the refresh.
Uses the companies of test_class_thresholds_postgres.py. Google itself is never called: its answers are played by a stand-in.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_google_wallet_postgres.py

Skipped when the variable is not set."""
import base64
import json
import os

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

import httpx  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import google_wallet_logic as rules  # noqa: E402
from app.features import google_wallet as feature  # noqa: E402
from test_app_errors_postgres import super_admin  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

SETUP = '/api/v1/admin/wallet-card/google'
CARD = '/api/v1/mobile/wallet/google-card'
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode('ascii')
EMAIL = 'nuqati-wallet@nuqati-test.iam.gserviceaccount.com'
KEY_FILE = json.dumps({'type': 'service_account', 'project_id': 'nuqati-test', 'client_email': EMAIL, 'private_key': PEM})
ISSUER = '3388000000012345678'


def _clear():
    with SessionLocal() as db:
        db.execute(text("DELETE FROM app_settings WHERE key IN ('google_wallet:key', 'google_wallet:config')"))
        db.commit()
    feature.forget_stored_settings()


@pytest.fixture
def world(class_world, fresh_throttle, monkeypatch):  # noqa: F811
    monkeypatch.setenv('NUQATI_PUBLIC_ORIGIN', 'https://nuqati.example')
    calls = []
    monkeypatch.setattr(feature, 'refresh_saved_card', lambda settings, wallet_class, wallet_object, transport=None: calls.append(wallet_object['id']) or False)
    class_world['refresh_calls'] = calls
    _clear()
    yield class_world
    _clear()


def _claims(url: str) -> dict:
    head, body, signature = url[len(rules.SAVE_URL):].split('.')
    KEY.public_key().verify(base64.urlsafe_b64decode(signature + '=' * (-len(signature) % 4)), f'{head}.{body}'.encode('ascii'), padding.PKCS1v15(), hashes.SHA256())
    return json.loads(base64.urlsafe_b64decode(body + '=' * (-len(body) % 4)))


def test_the_super_admin_sets_it_up_and_the_key_is_never_shown_or_kept_readable(world):
    with TestClient(app) as client:
        root = super_admin(client, world)
        assert client.get(SETUP, headers=root).json() == {'ready': False, 'setup': None, 'problem': '', 'logo': True}
        # until then: no button in the app, and the link is closed
        lv = driver_login(client, world, 'lv')
        assert client.get('/api/v1/mobile/me', headers=lv).json()['google_wallet_card'] is False
        assert client.get(CARD, headers=lv).status_code == 503
        # only the Super Admin; a wrong file or number is refused with what to do
        for other in (staff(client, world['admin_a']), staff(client, world['manager_a']), lv):
            assert client.get(SETUP, headers=other).status_code == 403
            assert client.put(SETUP, headers=other, json={'issuer_id': ISSUER, 'key_file': KEY_FILE}).status_code == 403
            assert client.delete(SETUP, headers=other).status_code == 403
        assert client.get(SETUP).status_code == 401
        wrong_number = client.put(SETUP, headers=root, json={'issuer_id': 'BCR2DN4T', 'key_file': KEY_FILE})
        assert wrong_number.status_code == 422 and 'Issuer ID' in wrong_number.json()['detail']
        wrong_file = client.put(SETUP, headers=root, json={'issuer_id': ISSUER, 'key_file': json.dumps({'type': 'authorized_user', 'x': 'y' * 100})})
        assert wrong_file.status_code == 422 and 'service account' in wrong_file.json()['detail']
        assert client.get(SETUP, headers=root).json()['ready'] is False

        saved = client.put(SETUP, headers=root, json={'issuer_id': f' {ISSUER} ', 'key_file': KEY_FILE})
        assert saved.status_code == 200, saved.text
        assert saved.json() == {'ready': True, 'setup': {'issuer_id': ISSUER, 'client_email': EMAIL}, 'problem': '', 'logo': True}
        assert 'PRIVATE' not in saved.text and PEM[40:90] not in saved.text
        with SessionLocal() as db:
            stored = dict(db.execute(text("SELECT key, value FROM app_settings WHERE key LIKE 'google_wallet:%'")).all())
            audits = db.execute(text("SELECT action, detail FROM security_audit WHERE action LIKE 'wallet_card.google%' ORDER BY id DESC LIMIT 1")).all()
        assert PEM[40:90] not in stored['google_wallet:key'] and 'private_key' not in stored['google_wallet:key']      # sealed
        assert json.loads(stored['google_wallet:config']) == {'issuer_id': ISSUER, 'client_email': EMAIL}
        assert audits[0][0] == 'wallet_card.google_setup_save' and PEM[40:90] not in (audits[0][1] or '')
        assert client.get('/api/v1/mobile/me', headers=lv).json()['google_wallet_card'] is True

        assert client.delete(SETUP, headers=root).json()['ready'] is False
        assert client.get('/api/v1/mobile/me', headers=lv).json()['google_wallet_card'] is False
        assert client.get(CARD, headers=lv).status_code == 503


def test_the_driver_gets_the_link_to_his_own_card(world):
    with TestClient(app) as client:
        root = super_admin(client, world)
        assert client.put(SETUP, headers=root, json={'issuer_id': ISSUER, 'key_file': KEY_FILE}).status_code == 200
        lv = driver_login(client, world, 'lv')
        reply = client.get(CARD, headers=lv)
        assert reply.status_code == 200, reply.text
        assert reply.headers['cache-control'] == 'no-store'
        body = reply.json()
        assert body['refresh'] == 'queued' and world['refresh_calls'] == [f"{ISSUER}.nuqati-driver-{world['lv']['id']}"]   # after the answer
        claims = _claims(body['save_url'])                                     # signed with the uploaded key
        assert claims['iss'] == EMAIL and claims['aud'] == 'google' and claims['typ'] == 'savetowallet'
        card = claims['payload']['genericObjects'][0]
        assert card['id'] == f"{ISSUER}.nuqati-driver-{world['lv']['id']}" and card['classId'] == f'{ISSUER}.nuqati_driver_v1'
        assert card['header']['defaultValue']['value'] == f"lv {world['suffix']}"
        bodies = {m['id']: m['body'] for m in card['textModulesData']}
        assert bodies['slot2'] == f"THR-lv-{world['suffix']}" and bodies['company'] == f"Thr A {world['suffix']}"
        assert card['barcode']['value'].startswith('https://nuqati.example/api/v1/public/wallet/scan/')      # the same scan link as the Apple card
        assert card['logo']['sourceUri']['uri'] == 'https://nuqati.example/api/v1/public/wallet/logo.png'
        arabic = _claims(client.get(CARD + '?language=ar', headers=lv).json()['save_url'])
        assert arabic['payload']['genericObjects'][0]['cardTitle']['defaultValue']['language'] == 'ar'
        # the company's switches are the Apple card's own
        assert client.put(f"/api/v1/companies/{world['company_a']}/wallet-card", headers=staff(client, world['admin_a']), json={'show': {'vehicle': False, 'qr': False}}).status_code == 200
        hidden = _claims(client.get(CARD, headers=lv).json()['save_url'])['payload']['genericObjects'][0]
        assert 'barcode' not in hidden and f"THR-lv-{world['suffix']}" not in json.dumps(hidden)
        with SessionLocal() as db:
            db.execute(text('DELETE FROM app_settings WHERE key = :k'), {'k': f"wallet_card_fields:{world['company_a']}"})
            db.commit()
        # nobody else: a manager has no driver's card, a stranger nothing
        assert client.get(CARD, headers=staff(client, world['manager_a'])).status_code in (403, 404)
        assert client.get(CARD).status_code == 401
        # the logo is a picture anyone may fetch (Google does)
        logo = client.get('/api/v1/public/wallet/logo.png')
        assert logo.status_code == 200 and logo.headers['content-type'] == 'image/png' and logo.content[:8] == b'\x89PNG\r\n\x1a\n'


def test_a_saved_card_is_refreshed_at_google_and_a_failure_never_stops_the_driver(monkeypatch):
    settings = rules.Settings(ISSUER, EMAIL, KEY)
    layout, card = rules.pass_class(settings), {'id': f'{ISSUER}.nuqati-driver-7', 'classId': f'{ISSUER}.nuqati_driver_v1', 'state': 'ACTIVE'}
    seen = []

    def google(answers):
        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((request.method, str(request.url), request.headers.get('authorization')))
            return answers(request)
        return httpx.MockTransport(handler)

    def saved_card(request):
        if str(request.url) == rules.TOKEN_URL:
            assert b'grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Ajwt-bearer' in request.content
            return httpx.Response(200, json={'access_token': 'ya29.token', 'expires_in': 3600})
        return httpx.Response(200, json={})

    from app.features.google_wallet import refresh_saved_card
    assert refresh_saved_card(settings, layout, card, transport=google(saved_card)) is True
    assert [(m, u) for m, u, _ in seen] == [('POST', rules.TOKEN_URL), ('PUT', f"{rules.API}/genericClass/{layout['id']}"), ('PUT', f"{rules.API}/genericObject/{card['id']}")]
    assert seen[1][2] == seen[2][2] == 'Bearer ya29.token'

    seen.clear()

    def never_saved(request):                      # the layout and the card are not at Google yet: the link will create them
        if str(request.url) == rules.TOKEN_URL:
            return httpx.Response(200, json={'access_token': 't'})
        return httpx.Response(404 if request.method == 'PUT' else 200, json={})

    assert refresh_saved_card(settings, layout, card, transport=google(never_saved)) is False
    assert [m for m, _, _ in seen] == ['POST', 'PUT', 'POST', 'PUT']                 # the layout is created; the card waits for the driver

    assert refresh_saved_card(settings, layout, card, transport=google(lambda request: httpx.Response(401, json={'error': 'invalid_grant'}))) is False

    def unreachable(request):
        raise httpx.ConnectError('no route', request=request)

    assert refresh_saved_card(settings, layout, card, transport=google(unreachable)) is False
