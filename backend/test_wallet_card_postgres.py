"""Live checks of the driver's Apple Wallet card on a real PostgreSQL database, with a made-up certificate.
Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_wallet_card_postgres.py

Skipped when the variable is not set."""
import base64
import io
import json
import os
import zipfile

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from cryptography.hazmat.primitives.serialization import pkcs12  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import wallet_card_logic as rules  # noqa: E402
from app.features import wallet_card as feature  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401
from test_wallet_card_logic import _certificate  # noqa: E402

CARD = '/api/v1/mobile/wallet/card'


def made_up_settings():
    authority_key = rsa.generate_private_key(65537, 2048)
    authority = _certificate('Made-up WWDR', authority_key)
    key = rsa.generate_private_key(65537, 2048)
    p12 = pkcs12.serialize_key_and_certificates(b'card', key, _certificate('Pass Type ID: pass.test.nuqati', key, authority, authority_key),
                                                None, serialization.NoEncryption())
    return rules.load_settings({'NUQATI_WALLET_PASS_TYPE_ID': 'pass.sa.alriadah.nuqati.driver', 'NUQATI_WALLET_TEAM_ID': 'ABCDE12345',
                                'NUQATI_WALLET_CERT_P12_BASE64': base64.b64encode(p12).decode(),
                                'NUQATI_WALLET_WWDR_BASE64': base64.b64encode(authority.public_bytes(serialization.Encoding.DER)).decode()})


@pytest.fixture
def world(class_world):
    key = f"phase4_zones:{class_world['company_a']}"
    with SessionLocal() as db:
        before = db.execute(text('SELECT value FROM app_settings WHERE key = :k'), {'k': key}).scalar()
    kept = (feature._loaded, feature._settings)
    yield class_world
    feature._loaded, feature._settings = kept
    with SessionLocal() as db:
        db.execute(text('DELETE FROM app_settings WHERE key = :k'), {'k': key})
        if before is not None:
            db.execute(text('INSERT INTO app_settings (key, value) VALUES (:k, :v)'), {'k': key, 'v': before})
        db.commit()


def test_closed_until_the_certificate_is_set_up(world):
    feature._loaded, feature._settings = True, None
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        assert client.get('/api/v1/mobile/me', headers=lv).json()['wallet_card'] is False
        refused = client.get(CARD, headers=lv)
        assert refused.status_code == 503 and 'not set up' in refused.json()['detail']


def test_the_driver_gets_his_own_signed_card(world, monkeypatch):
    monkeypatch.delenv('NUQATI_PUBLIC_ORIGIN', raising=False)   # no public address: the QR is the plain code (the link: test_wallet_card_scan_postgres.py)
    feature._loaded, feature._settings = True, made_up_settings()
    with SessionLocal() as db:   # the company has one workshop and one depot among its geofence zones
        db.execute(text('DELETE FROM app_settings WHERE key = :k'), {'k': f"phase4_zones:{world['company_a']}"})
        db.execute(text('INSERT INTO app_settings (key, value) VALUES (:k, :v)'),
                   {'k': f"phase4_zones:{world['company_a']}",
                    'v': json.dumps([{'id': 'w1', 'name': 'Main workshop', 'kind': 'workshop', 'latitude': 24.7136, 'longitude': 46.6753, 'radius_m': 200},
                                     {'id': 'd1', 'name': 'Depot', 'kind': 'depot', 'latitude': 24.8, 'longitude': 46.7, 'radius_m': 200}])})
        db.commit()
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        me = client.get('/api/v1/mobile/me', headers=lv).json()
        assert me['wallet_card'] is True
        reply = client.get(CARD + '?language=ar', headers=lv)
        assert reply.status_code == 200, reply.text
        assert reply.headers['content-type'] == 'application/vnd.apple.pkpass' and reply.headers['cache-control'] == 'no-store'
        archive = zipfile.ZipFile(io.BytesIO(reply.content))
        assert {'pass.json', 'manifest.json', 'signature', 'icon.png'} <= set(archive.namelist())
        card = json.loads(archive.read('pass.json'))
        assert card['serialNumber'] == f"nuqati-driver-{world['lv']['id']}"
        assert card['generic']['primaryFields'][0]['value'] == me['full_name']
        assert card['generic']['secondaryFields'][0]['value'] == me['vehicle']['plate_number']
        assert card['generic']['headerFields'][0]['label'] == 'الدرجة، 7 أيام'
        assert card['locations'] == [{'latitude': 24.7136, 'longitude': 46.6753, 'relevantText': 'مرحباً بك في حلول ورش الريادة'}]
        assert card['barcodes'][0]['message'].startswith(f"nuqati:driver:{world['lv']['id']}")

        # another driver gets his own, never this one; a manager has no card; nobody reads without signing in
        other = json.loads(zipfile.ZipFile(io.BytesIO(client.get(CARD, headers=driver_login(client, world, 'hv')).content)).read('pass.json'))
        assert other['serialNumber'] == f"nuqati-driver-{world['hv']['id']}" and other['generic']['headerFields'][0]['label'] == 'Score, 7 days'
        assert client.get(CARD, headers=staff(client, world['manager_a'])).status_code in (403, 404)
        assert client.get(CARD).status_code == 401


# ---- set up from the dashboard ---------------------------------------------------------------------------------------------

def test_the_super_admin_sets_the_card_up_from_the_dashboard_and_drivers_get_cards(world, monkeypatch):
    from cryptography import x509
    from app.features import wallet_card_setup as setup
    from test_app_errors_postgres import super_admin
    from test_wallet_card_logic import _apple_like

    feature._loaded, feature._settings = True, None          # nothing in the environment
    feature.forget_stored_settings()
    monkeypatch.setattr(setup, '_fetch_intermediate', lambda certificate: None)   # no call to Apple from a test
    base = '/api/v1/admin/wallet-card'

    def b64(certificate):
        return base64.b64encode(certificate.public_bytes(serialization.Encoding.DER)).decode()

    try:
        with TestClient(app) as client:
            root = super_admin(client, world)
            lv = driver_login(client, world, 'lv')
            client.delete(base, headers=root)
            start = client.get(base, headers=root).json()
            assert (start['ready'], start['step'], start['has_request'], start['certificate']) == (False, 'request', False, None)
            # a certificate before any request is refused
            assert client.put(base + '/certificate', json={'certificate_base64': 'A' * 200}, headers=root).status_code == 409

            made = client.post(base + '/request', headers=root)
            assert made.status_code == 200 and made.json()['step'] == 'certificate' and made.json()['filename'].endswith('.certSigningRequest')
            assert 'PRIVATE' not in made.text and x509.load_pem_x509_csr(made.json()['request_pem'].encode()).is_signature_valid
            with SessionLocal() as db:
                sealed = db.execute(text("SELECT value FROM app_settings WHERE key = 'wallet_card:key'")).scalar()
            assert sealed and 'PRIVATE KEY' not in sealed, 'the key is kept sealed'

            certificate, authority = _apple_like(made.json()['request_pem'].encode())
            # refused: not a certificate, one made from another request, the wrong intermediate, and no intermediate to be had
            assert client.put(base + '/certificate', json={'certificate_base64': base64.b64encode(b'x' * 200).decode()}, headers=root).status_code == 422
            stranger, stranger_authority = _apple_like(rules.new_request()[1])
            wrong = client.put(base + '/certificate', json={'certificate_base64': b64(stranger), 'intermediate_base64': b64(stranger_authority)}, headers=root)
            assert wrong.status_code == 422 and 'not made from the last signing request' in wrong.json()['detail']
            assert client.put(base + '/certificate', json={'certificate_base64': b64(certificate), 'intermediate_base64': b64(stranger_authority)}, headers=root).status_code == 422
            assert client.put(base + '/certificate', json={'certificate_base64': b64(certificate)}, headers=root).status_code == 424
            assert client.get('/api/v1/mobile/me', headers=lv).json()['wallet_card'] is False

            saved = client.put(base + '/certificate', json={'certificate_base64': b64(certificate), 'intermediate_base64': b64(authority)}, headers=root)
            assert saved.status_code == 200, saved.text
            assert (saved.json()['ready'], saved.json()['source'], saved.json()['step']) == (True, 'dashboard', 'ready')
            assert saved.json()['certificate']['pass_type_id'] == 'pass.sa.alriadah.nuqati.driver' and saved.json()['certificate']['team_id'] == 'ABCDE12345'

            # drivers now get signed cards
            assert client.get('/api/v1/mobile/me', headers=lv).json()['wallet_card'] is True
            reply = client.get(CARD, headers=lv)
            assert reply.status_code == 200 and reply.headers['content-type'] == 'application/vnd.apple.pkpass'
            assert json.loads(zipfile.ZipFile(io.BytesIO(reply.content)).read('pass.json'))['teamIdentifier'] == 'ABCDE12345'

            # only the Super Admin: a company admin and a driver see nothing of it
            admin = staff(client, world['admin_a'])
            assert client.get(base, headers=admin).status_code == 403 and client.post(base + '/request', headers=admin).status_code == 403
            assert client.delete(base, headers=admin).status_code == 403 and client.get(base, headers=lv).status_code == 403

            # forgetting it switches the card off again
            gone = client.delete(base, headers=root)
            assert gone.status_code == 200 and gone.json()['ready'] is False and gone.json()['step'] == 'request'
            assert client.get(CARD, headers=lv).status_code == 503
        with SessionLocal() as db:
            actions = db.execute(text("SELECT action FROM security_audit WHERE action LIKE 'wallet_card.%' ORDER BY id DESC LIMIT 3")).scalars().all()
        assert actions == ['wallet_card.setup_delete', 'wallet_card.certificate_save', 'wallet_card.request_create']
    finally:
        with SessionLocal() as db:
            db.execute(text("DELETE FROM app_settings WHERE key IN ('wallet_card:key', 'wallet_card:config')"))
            db.commit()
        feature.forget_stored_settings()
