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
    assert [f['value'] for f in front['auxiliaryFields']] == ['Al-Riadah Workshop', 'Toyota Hilux 2024', '2']
    # the card says whose it is: Nuqati from Al-Riadah Workshop (also the name over the welcome line on the lock screen)
    assert (card['organizationName'], card['logoText']) == ('Al-Riadah Workshop', 'Nuqati')
    assert card['description'] == 'Nuqati from Al-Riadah Workshop: driver card'
    assert front['auxiliaryFields'][0] == {'key': 'from', 'label': 'From', 'value': 'Al-Riadah Workshop'}
    assert front['backFields'][0] == {'key': 'nuqati_from', 'label': 'Nuqati', 'value': 'Nuqati from Al-Riadah Workshop'}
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
    assert arabic['generic']['auxiliaryFields'][0] == {'key': 'from', 'label': 'من', 'value': 'ورشة الريادة'}
    assert arabic['generic']['backFields'][0]['value'] == 'نقاطي من ورشة الريادة'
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
    assert "'wallet_card':_wallet_card_available(db)}" in me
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


# ---- set up from the dashboard (no Mac, no commands) ------------------------------------------------------------------------

def _apple_like(request_pem, pass_type='pass.sa.alriadah.nuqati.driver', team='ABCDE12345'):
    """What Apple does with a signing request: a Pass Type ID certificate naming the identifier (UID) and the team (OU), issued by
    an intermediate. Returns (certificate, intermediate)."""
    request = x509.load_pem_x509_csr(request_pem)
    authority_key = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Made-up WWDR G4')])
    now = datetime.datetime.now(datetime.timezone.utc)
    authority = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(authority_key.public_key())
                 .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
                 .not_valid_after(now + datetime.timedelta(days=30)).add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                 .sign(authority_key, hashes.SHA256()))
    parts = [x509.NameAttribute(NameOID.COMMON_NAME, f'Pass Type ID: {pass_type}')]
    if pass_type:
        parts.insert(0, x509.NameAttribute(NameOID.USER_ID, pass_type))
    if team:
        parts.append(x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, team))
    certificate = (x509.CertificateBuilder().subject_name(x509.Name(parts)).issuer_name(name).public_key(request.public_key())
                   .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
                   .not_valid_after(now + datetime.timedelta(days=365)).sign(authority_key, hashes.SHA256()))
    return certificate, authority


SECRET = 'a-made-up-server-secret-of-forty-characters'


def test_the_server_makes_the_key_and_the_request_and_the_key_is_kept_sealed():
    key_pem, request_pem = w.new_request()
    assert request_pem.startswith(b'-----BEGIN CERTIFICATE REQUEST-----') and x509.load_pem_x509_csr(request_pem).is_signature_valid
    assert key_pem.startswith(b'-----BEGIN ' + b'PRIVATE KEY-----')   # written in two parts: no key text may be in the repository
    other_key, other_request = w.new_request()
    assert other_key != key_pem, 'a new key every time'
    sealed = w.seal(SECRET, key_pem)
    assert 'PRIVATE KEY' not in sealed and w.unseal(SECRET, sealed) == key_pem
    with pytest.raises(w.WalletConfigError, match='server secret changed'):
        w.unseal('another-made-up-server-secret-of-forty-chars', sealed)
    with pytest.raises(w.WalletConfigError, match='too short'):
        w.seal('short', key_pem)
    assert w.REQUEST_FILE.endswith('.certSigningRequest')


def test_apples_certificate_says_the_pass_type_and_the_team_and_must_fit_the_key():
    key_pem, request_pem = w.new_request()
    certificate, authority = _apple_like(request_pem)
    facts = w.certificate_facts(certificate)
    assert (facts['pass_type_id'], facts['team_id']) == ('pass.sa.alriadah.nuqati.driver', 'ABCDE12345') and len(facts['expires_on']) == 10
    assert w.belongs_to(certificate, key_pem) and w.issued_by(certificate, authority)
    stranger_key, stranger_request = w.new_request()
    assert not w.belongs_to(certificate, stranger_key), 'a certificate made from another request is refused'
    assert not w.issued_by(certificate, _apple_like(request_pem)[1]), 'another intermediate did not issue it'
    # read as Apple gives it (.cer, DER) and as text
    der = certificate.public_bytes(serialization.Encoding.DER)
    assert w.read_certificate(der) == certificate and w.read_certificate(certificate.public_bytes(serialization.Encoding.PEM)) == certificate
    with pytest.raises(w.WalletConfigError, match='not a certificate'):
        w.read_certificate(b'something else')
    with pytest.raises(w.WalletConfigError, match='not a Pass Type ID certificate'):
        w.certificate_facts(_apple_like(request_pem, pass_type='')[0])     # for example a push or distribution certificate
    with pytest.raises(w.WalletConfigError, match='does not name the Apple team'):
        w.certificate_facts(_apple_like(request_pem, team='')[0])


def test_a_card_is_signed_with_the_setup_made_from_the_dashboard():
    key_pem, request_pem = w.new_request()
    certificate, authority = _apple_like(request_pem)
    config = w.stored_config(certificate, authority)
    assert set(config) == {'pass_type_id', 'team_id', 'expires_on', 'certificate_pem', 'intermediate_pem'} and 'PRIVATE' not in json.dumps(config)
    settings = w.settings_from_stored(json.loads(json.dumps(config)), key_pem, {'NUQATI_WALLET_WELCOME_EN': 'Welcome back'})
    assert (settings.pass_type_id, settings.team_id, settings.welcome['en']) == ('pass.sa.alriadah.nuqati.driver', 'ABCDE12345', 'Welcome back')
    archive = zipfile.ZipFile(io.BytesIO(w.build(settings, CARD, 'en')))
    assert json.loads(archive.read('pass.json'))['passTypeIdentifier'] == 'pass.sa.alriadah.nuqati.driver'
    assert len(pkcs7.load_der_pkcs7_certificates(archive.read('signature'))) == 2
    with pytest.raises(w.WalletConfigError, match='does not fit the stored key'):
        w.settings_from_stored(config, w.new_request()[0], {})


def test_the_setup_routes_are_for_the_super_admin_and_never_hand_out_the_key():
    routes = (ROOT / "backend" / "app" / "features" / "wallet_card_setup.py").read_text(encoding="utf-8")
    for handler in ("def wallet_card_status(", "def wallet_card_request(", "def wallet_card_certificate(", "def wallet_card_forget("):
        body = routes[routes.index(handler):]
        assert body.index("allow(user, 'super_admin')") < 400, handler
    request = routes[routes.index("def wallet_card_request("):routes.index("def _fetch_intermediate(")]
    assert "rules.seal(os.environ.get('NUQATI_AUTH_SECRET', ''), key_pem)" in request
    assert "'request_pem': request_pem.decode('ascii')" in request and "key_pem.decode" not in routes, "only the request leaves the server"
    put = routes[routes.index("def wallet_card_certificate("):routes.index("@app.delete(")]
    assert put.index("rules.belongs_to(certificate, key_pem)") < put.index("_put(db, card.CONFIG_SETTING")
    assert "rules.issued_by(certificate, intermediate)" in put and "raise HTTPException(424," in put
    for action in ("'wallet_card.request_create'", "'wallet_card.certificate_save'", "'wallet_card.setup_delete'"):
        assert action in routes
    assert all(url.startswith('https://www.apple.com/certificateauthority/AppleWWDRCAG') for url in w.WWDR_URLS)
    card = (ROOT / "backend" / "app" / "features" / "wallet_card.py").read_text(encoding="utf-8")
    use = card[card.index("def wallet_settings("):card.index("def wallet_card_available(")]
    assert use.index("from_env = _env_settings()") < use.index("stored_settings(db)"), "the environment, when set, wins"
    assert "'/api/v1/admin/wallet-card')" in (ROOT / "backend" / "app" / "access_control.py").read_text(encoding="utf-8")
