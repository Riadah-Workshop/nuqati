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


def test_the_driver_gets_his_own_signed_card(world):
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
