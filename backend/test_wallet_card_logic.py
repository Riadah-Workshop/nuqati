"""The driver's Apple Wallet card: the settings, what is written on it, the picture and the signed file. No database needed; the
certificate is made up here (Apple's real one is only on the server)."""
import base64
import datetime
import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs7, pkcs12
from cryptography.x509.oid import NameOID

from app import wallet_card_logic as w

ROOT = Path(__file__).resolve().parents[1]


def _certificate(name, key, issuer=None, issuer_key=None):
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.datetime.now(datetime.timezone.utc)
    return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer.subject if issuer else subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=5))
            .sign(issuer_key or key, hashes.SHA256()))


@pytest.fixture(scope='module')
def env():
    authority_key = rsa.generate_private_key(65537, 2048)
    authority = _certificate('Made-up WWDR', authority_key)
    key = rsa.generate_private_key(65537, 2048)
    certificate = _certificate('Pass Type ID: pass.test.nuqati', key, authority, authority_key)
    p12 = pkcs12.serialize_key_and_certificates(b'card', key, certificate, None, serialization.BestAvailableEncryption(b'a-made-up-word'))
    return {'NUQATI_WALLET_PASS_TYPE_ID': 'pass.sa.alriadah.nuqati.driver', 'NUQATI_WALLET_TEAM_ID': 'abcde12345',
            'NUQATI_WALLET_CERT_P12_BASE64': base64.b64encode(p12).decode(), 'NUQATI_WALLET_CERT_PASSWORD': 'a-made-up-word',
            'NUQATI_WALLET_WWDR_BASE64': base64.b64encode(authority.public_bytes(serialization.Encoding.DER)).decode()}


CARD = {'driver_id': 7, 'name': 'أحمد الحربي', 'company': 'Al-Riadah', 'vehicle': {'plate': 'ABC 1234', 'model': 'Toyota Hilux', 'year': 2024},
        'score': 91.5, 'rag': 'green',
        'reminders': [{'service_type': 'engine_oil', 'remaining_km': 1200, 'status': 'ok'},
                      {'service_type': 'tyres', 'remaining_km': -300, 'status': 'overdue'},
                      {'service_type': 'gear_oil', 'remaining_km': 400, 'status': 'due_soon'}],
        'awards': ['2026-11: rank 2', '2026-10: most improved'],
        'zones': [{'kind': 'workshop', 'latitude': 24.7136, 'longitude': 46.6753}, {'kind': 'depot', 'latitude': 24.8, 'longitude': 46.7}],
        'updated': '2026-12-10 11:30'}


def test_not_set_up_is_not_an_error_and_half_set_up_says_what_is_missing(env):
    assert w.load_settings({}) is None and w.load_settings({'NUQATI_WALLET_WELCOME_EN': 'Hello'}) is None
    with pytest.raises(w.WalletConfigError, match='half set up: NUQATI_WALLET_TEAM_ID, NUQATI_WALLET_CERT_P12_BASE64 are empty'):
        w.load_settings({'NUQATI_WALLET_PASS_TYPE_ID': 'pass.x.y'})
    for name, value, words in (('NUQATI_WALLET_PASS_TYPE_ID', 'sa.alriadah.driver', 'starts with "pass."'),
                               ('NUQATI_WALLET_TEAM_ID', 'short', '10-character Team ID'),
                               ('NUQATI_WALLET_CERT_P12_BASE64', 'not base64 !!', 'is not base64'),
                               ('NUQATI_WALLET_CERT_P12_BASE64', base64.b64encode(b'not a p12').decode(), 'could not be opened'),
                               ('NUQATI_WALLET_CERT_PASSWORD', 'wrong', 'could not be opened'),
                               ('NUQATI_WALLET_WWDR_BASE64', base64.b64encode(b'nothing').decode(), 'is not a certificate'),
                               ('NUQATI_WALLET_WWDR_BASE64', '', 'WWDR intermediate certificate is missing')):
        with pytest.raises(w.WalletConfigError, match=words) as caught:
            w.load_settings({**env, name: value})
        assert env['NUQATI_WALLET_CERT_P12_BASE64'][:40] not in str(caught.value), 'the message never holds the certificate'


def test_the_settings_are_read_and_the_welcome_line_can_be_changed(env):
    settings = w.load_settings(env)
    assert (settings.pass_type_id, settings.team_id, len(settings.intermediates)) == ('pass.sa.alriadah.nuqati.driver', 'ABCDE12345', 1)
    assert settings.welcome == {'en': 'Welcome to Al-Riadah workshop solution', 'ar': 'مرحباً بك في حلول ورش الريادة'}
    assert w.load_settings({**env, 'NUQATI_WALLET_WELCOME_EN': ' Welcome back '}).welcome['en'] == 'Welcome back'


def test_what_is_written_on_the_card(env):
    card = w.pass_json(w.load_settings(env), CARD, 'en')
    assert card['passTypeIdentifier'] == 'pass.sa.alriadah.nuqati.driver' and card['teamIdentifier'] == 'ABCDE12345' and card['formatVersion'] == 1
    assert card['serialNumber'] == 'nuqati-driver-7', 'one card per driver: adding it again replaces the old one'
    assert (card['backgroundColor'], card['labelColor'], card['foregroundColor']) == ('rgb(15, 27, 45)', 'rgb(98, 223, 150)', 'rgb(255, 255, 255)')
    assert card['sharingProhibited'] is True
    front = card['generic']
    assert front['headerFields'] == [{'key': 'score', 'label': 'Score, 7 days', 'value': '91.5'}]
    assert front['primaryFields'] == [{'key': 'name', 'label': 'Driver', 'value': 'أحمد الحربي'}]
    assert [f['value'] for f in front['secondaryFields']] == ['ABC 1234', 'Tyres: Overdue by 300 km'], 'the most urgent service is on the front'
    assert [f['value'] for f in front['auxiliaryFields']] == ['Toyota Hilux 2024', '2']
    back = {f['key']: f['value'] for f in front['backFields']}
    assert back['reminders'] == 'Tyres: Overdue by 300 km\nGear oil: 400 km left\nEngine oil: 1,200 km left'
    assert back['my_awards'] == '2026-11: rank 2\n2026-10: most improved' and back['company'] == 'Al-Riadah' and back['updated'] == '2026-12-10 11:30'
    assert card['barcodes'] == [{'format': 'PKBarcodeFormatQR', 'message': 'nuqati:driver:7:plate:ABC 1234', 'messageEncoding': 'utf-8', 'altText': 'Show at the workshop'}]
    # near the workshop (and only the workshop) the card comes to the lock screen with the welcome line
    assert card['locations'] == [{'latitude': 24.7136, 'longitude': 46.6753, 'relevantText': 'Welcome to Al-Riadah workshop solution'}]
    assert card['maxDistance'] == 300


def test_in_arabic_and_for_a_driver_with_nothing_yet(env):
    settings = w.load_settings(env)
    arabic = w.pass_json(settings, CARD, 'ar')
    assert arabic['generic']['headerFields'][0]['label'] == 'الدرجة، 7 أيام' and arabic['locations'][0]['relevantText'] == 'مرحباً بك في حلول ورش الريادة'
    assert arabic['generic']['secondaryFields'][1]['value'] == 'الإطارات: متأخرة 300 كم'
    assert w.pass_json(settings, CARD, 'ur')['generic']['headerFields'][0]['label'] == 'Score, 7 days', 'any other language reads English'
    # a company set to monthly
    assert w.pass_json(settings, {**CARD, 'period': 'monthly'}, 'en')['generic']['headerFields'][0]['label'] == 'Score, this month'
    assert w.pass_json(settings, {**CARD, 'period': 'monthly'}, 'ar')['generic']['headerFields'][0]['label'] == 'الدرجة، هذا الشهر'
    empty = w.pass_json(settings, {'driver_id': 9, 'name': 'New Driver', 'company': 'X', 'vehicle': None, 'score': None, 'reminders': [], 'awards': [], 'zones': []}, 'en')
    assert empty['generic']['headerFields'][0]['value'] == '—'
    assert [f['value'] for f in empty['generic']['secondaryFields']] == ['No vehicle linked', 'None yet']
    assert 'locations' not in empty and 'maxDistance' not in empty
    assert empty['barcodes'][0]['message'] == 'nuqati:driver:9'


def test_at_most_ten_workshops_and_only_real_places():
    zones = [{'kind': 'workshop', 'latitude': 24 + n / 100, 'longitude': 46} for n in range(14)]
    assert len(w.workshop_locations(zones, 'Hi')) == w.MAX_LOCATIONS == 10
    odd = [{'kind': 'workshop'}, {'kind': 'workshop', 'latitude': '24', 'longitude': 46}, {'kind': 'workshop', 'latitude': 124, 'longitude': 46},
           {'kind': 'workshop', 'latitude': True, 'longitude': 46}, 'x', {'kind': 'fuel', 'latitude': 24, 'longitude': 46}]
    assert w.workshop_locations(odd, 'Hi') == [] and w.workshop_locations(None, 'Hi') == []


def test_reminders_in_plain_words():
    assert w.reminder_line({'service_type': 'engine_oil', 'remaining_km': 0, 'status': 'due'}, 'en') == 'Engine oil: 0 km left'
    assert w.reminder_line({'service_type': 'brake_pads', 'remaining_km': None, 'status': 'overdue'}, 'en') == 'Brake pads: Due now'
    assert w.reminder_line({'service_type': 'coolant', 'remaining_km': None, 'status': 'ok'}, 'ar') == 'Coolant: سليمة'
    assert w.number_text(92) == '92' and w.number_text(91.46) == '91.5' and w.number_text(100.0) == '100'


def test_the_file_is_a_signed_card(env):
    settings = w.load_settings(env)
    data = w.build(settings, CARD, 'en')
    archive = zipfile.ZipFile(io.BytesIO(data))
    assert sorted(archive.namelist()) == ['icon.png', 'icon@2x.png', 'icon@3x.png', 'logo.png', 'logo@2x.png', 'manifest.json', 'pass.json', 'signature']
    listing = json.loads(archive.read('manifest.json'))
    assert set(listing) == set(archive.namelist()) - {'manifest.json', 'signature'}
    for name, digest in listing.items():
        assert hashlib.sha1(archive.read(name)).hexdigest() == digest, name
    assert json.loads(archive.read('pass.json'))['generic']['primaryFields'][0]['value'] == 'أحمد الحربي'
    assert archive.read('icon.png')[:8] == bytes([0x89]) + b'PNG' + bytes([13, 10, 26, 10])
    # signed by the Pass Type ID certificate, with the intermediate certificate beside it
    names = sorted(c.subject.rfc4514_string() for c in pkcs7.load_der_pkcs7_certificates(archive.read('signature')))
    assert names == ['CN=Made-up WWDR', 'CN=Pass Type ID: pass.test.nuqati']


def test_the_route_is_the_drivers_own_and_closed_until_set_up():
    route = (ROOT / "backend" / "app" / "features" / "wallet_card.py").read_text(encoding="utf-8")
    body = route[route.index("@app.get('/api/v1/mobile/wallet/card'"):]
    assert "dependencies=[Depends(limit('report'))]" in body and "driver = own_driver(db, user)" in body
    assert body.index("own_driver(db, user)") < body.index("raise HTTPException(503, 'The wallet card is not set up on this server yet')")
    assert "'Cache-Control': 'no-store'" in body and "media_type=rules.MIME" in body and w.MIME == 'application/vnd.apple.pkpass'
    assert "summary = mobile_score_summary(db=db, user=user)" in body, "the same number as the widgets"
    assert "log.error('WALLET_CARD_NOT_AVAILABLE %s', problem)" in route, "a wrong setup is said in the log, and the card is simply not offered"
    me = (ROOT / "backend" / "app" / "features" / "driver_accounts.py").read_text(encoding="utf-8")
    assert "'wallet_card':_wallet_card_available()}" in me
    assert "from .features import wallet_card" in (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def test_the_deployment_hands_every_wallet_setting_to_the_api():
    """compose.yml names each setting it passes to the API: one that is missing there never reaches the server."""
    import re
    compose = (ROOT / "compose.yml").read_text(encoding="utf-8")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    source = (ROOT / "backend" / "app" / "wallet_card_logic.py").read_text(encoding="utf-8")
    names = set(re.findall(r"NUQATI_WALLET_[A-Z0-9_]+", source)) - {"NUQATI_WALLET_WELCOME_"}
    assert {"NUQATI_WALLET_PASS_TYPE_ID", "NUQATI_WALLET_CERT_P12_BASE64", "NUQATI_WALLET_WWDR_BASE64"} <= names
    for name in sorted(names) + ["NUQATI_WALLET_WELCOME_EN", "NUQATI_WALLET_WELCOME_AR"]:
        assert f"      {name}: ${{{name}:-}}" in compose, name
        assert f"# {name}=" in example, name
    assert "The driver's card in Apple Wallet" in (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
