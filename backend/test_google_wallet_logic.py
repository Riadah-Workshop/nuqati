"""The driver's card in Google Wallet (app/google_wallet_logic.py): the card in Google's format, the signed link, the setup rules.
No database and no Google: the key here is made on the spot."""
import base64
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from app import google_wallet_logic as g
from app import wallet_card_logic as w

ROOT = Path(__file__).resolve().parents[1]
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode('ascii')
EMAIL = 'nuqati-wallet@nuqati-test.iam.gserviceaccount.com'
SETTINGS = g.Settings('3388000000012345678', EMAIL, KEY)
CARD = {'driver_id': 7, 'name': 'Ahmed Saleh', 'company': 'Al-Riadah Transport', 'vehicle': {'plate': 'ABC 1234', 'model': 'Toyota Hilux', 'year': 2024},
        'score': 91.5, 'period': 'weekly', 'rag': 'green', 'updated': '2026-12-12 21:40',
        'reminders': [{'service_type': 'engine_oil', 'status': 'ok', 'remaining_km': 4200}, {'service_type': 'tyres', 'status': 'overdue', 'remaining_km': -300}],
        'awards': ['2026-11: rank 2', '2026-10: safe driver'],
        'zones': [{'kind': 'workshop', 'latitude': 24.7136, 'longitude': 46.6753}, {'kind': 'depot', 'latitude': 21.5, 'longitude': 39.2}]}


def key_file(**changes) -> str:
    data = {'type': 'service_account', 'project_id': 'nuqati-test', 'client_email': EMAIL, 'private_key': PEM}
    data.update(changes)
    return json.dumps(data)


def decode(token: str) -> tuple:
    head, body, signature = token.split('.')
    pad = lambda part: base64.urlsafe_b64decode(part + '=' * (-len(part) % 4))  # noqa: E731
    return json.loads(pad(head)), json.loads(pad(body)), pad(signature), f'{head}.{body}'.encode('ascii')


def test_the_setup_takes_googles_own_two_things_and_says_what_is_wrong():
    assert g.clean_issuer_id(' 3388 0000 0001 2345678 ') == '3388000000012345678'
    for wrong in ('', 'abc', '12345', 'BCR2DN4T', None):
        with pytest.raises(g.GoogleWalletConfigError, match='Issuer ID'):
            g.clean_issuer_id(wrong)
    assert g.read_key_file(key_file()) == {'client_email': EMAIL, 'private_key': PEM}
    for bad, says in (('not json', 'not the key file'), ('[]', 'not a service account key'), (key_file(type='authorized_user'), 'not a service account key'),
                      (key_file(client_email='someone@gmail.com'), 'no service account email'), (key_file(private_key='-----nothing-----'), 'cannot be read')):
        with pytest.raises(g.GoogleWalletConfigError, match=says):
            g.read_key_file(bad)
    other = ec.generate_private_key(ec.SECP256R1()).private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    with pytest.raises(g.GoogleWalletConfigError, match='not an RSA key'):
        g.read_key_file(key_file(private_key=other))
    settings = g.settings_from_stored({'issuer_id': '3388000000012345678'}, g.read_key_file(key_file()))
    assert settings.issuer_id == '3388000000012345678' and settings.client_email == EMAIL
    # a message about the setup never repeats the key
    try:
        g.read_key_file(key_file(private_key=PEM[:200]))
    except g.GoogleWalletConfigError as problem:
        assert PEM[30:80] not in str(problem)


def test_one_layout_for_every_card_and_one_card_per_driver():
    layout = g.pass_class(SETTINGS)
    assert layout['id'] == '3388000000012345678.nuqati_driver_v1'
    rows = layout['classTemplateInfo']['cardTemplateOverride']['cardRowTemplateInfos']
    paths = [item['firstValue']['fields'][0]['fieldPath'] for row in rows for item in (row['twoItems']['startItem'], row['twoItems']['endItem'])]
    assert paths == [f"object.textModulesData['{slot}']" for slot in g.SLOTS]
    assert g.object_id(SETTINGS, 7) == '3388000000012345678.nuqati-driver-7'


def test_the_card_says_what_the_apple_card_says():
    card = g.pass_object(SETTINGS, CARD, 'en', 'https://nuqati.example')
    assert card['id'] == '3388000000012345678.nuqati-driver-7' and card['classId'] == g.class_id(SETTINGS) and card['state'] == 'ACTIVE'
    assert card['cardTitle'] == {'defaultValue': {'language': 'en', 'value': 'Nuqati from Al-Riadah Workshop'}}
    assert card['header']['defaultValue']['value'] == 'Ahmed Saleh' and card['subheader']['defaultValue']['value'] == 'Driver'
    assert card['hexBackgroundColor'] == '#0f1b2d'                                        # the app's dark blue
    assert card['logo']['sourceUri']['uri'] == 'https://nuqati.example/api/v1/public/wallet/logo.png'
    modules = {m['id']: (m['header'], m['body']) for m in card['textModulesData']}
    assert modules['slot1'] == ('Score, 7 days', '91.5') and modules['slot2'] == ('Vehicle', 'ABC 1234')
    assert modules['slot3'] == ('Next service', 'Tyres: Overdue by 300 km') and modules['slot4'] == ('Awards', '2')
    assert modules['company'][1] == 'Al-Riadah Transport' and modules['model'][1] == 'Toyota Hilux 2024'
    assert modules['reminders'][1].split('\n')[0].startswith('Tyres') and modules['my_awards'][1] == '2026-11: rank 2\n2026-10: safe driver'
    assert card['barcode'] == {'type': 'QR_CODE', 'value': 'nuqati:driver:7:plate:ABC 1234', 'alternateText': 'Show at the workshop'}
    assert card['merchantLocations'] == [{'latitude': 24.7136, 'longitude': 46.6753}]         # the workshop zone only
    arabic = g.pass_object(SETTINGS, {**CARD, 'period': 'monthly'}, 'ar', '')
    assert arabic['cardTitle']['defaultValue'] == {'language': 'ar', 'value': 'نقاطي من ورشة الريادة'} and 'logo' not in arabic
    assert arabic['textModulesData'][0]['header'] == 'الدرجة، هذا الشهر'


def test_the_company_switches_and_the_scan_link_are_the_apple_cards_own():
    hidden = g.pass_object(SETTINGS, {**CARD, 'show': {key: False for key in w.CARD_FIELD_KEYS}}, 'en', 'https://nuqati.example')
    text = json.dumps(hidden, ensure_ascii=False)
    for gone in ('ABC 1234', 'Hilux', '91.5', 'rank 2', 'Tyres'):
        assert gone not in text, gone
    assert 'barcode' not in hidden and [m['id'] for m in hidden['textModulesData']] == ['company', 'updated', 'about']
    assert hidden['header']['defaultValue']['value'] == 'Ahmed Saleh'                       # the name and the company stay
    # what is shown moves up: no empty place on the front
    some = g.pass_object(SETTINGS, {**CARD, 'show': {'score': False, 'service': False}}, 'en')
    assert [(m['id'], m['header']) for m in some['textModulesData'][:2]] == [('slot1', 'Vehicle'), ('slot2', 'Awards')]
    linked = g.pass_object(SETTINGS, {**CARD, 'scan_url': 'https://nuqati.example/api/v1/public/wallet/scan/7-abc'}, 'en')
    assert linked['barcode']['value'] == 'https://nuqati.example/api/v1/public/wallet/scan/7-abc'
    bare = g.pass_object(SETTINGS, {'driver_id': 9, 'name': '', 'company': 'A'}, 'en')
    assert bare['header']['defaultValue']['value'] == 'Driver' and 'merchantLocations' not in bare
    assert {m['id']: m['body'] for m in bare['textModulesData']}['slot2'] == 'No vehicle linked'
    many = g.pass_object(SETTINGS, {**CARD, 'awards': [f'2026-{n:02d}: rank 1' for n in range(1, 13)] * 3,
                                    'zones': [{'kind': 'workshop', 'latitude': 24.0 + n / 100, 'longitude': 46.0} for n in range(15)]}, 'en')
    assert len(many['merchantLocations']) == 10 and len({m['id']: m for m in many['textModulesData']}['my_awards']['body'].split('\n')) == g.MAX_LIST


def test_the_save_link_is_signed_with_the_service_accounts_key_as_google_asks():
    url = g.save_url(SETTINGS, CARD, 'en', 'https://nuqati.example', 1_797_000_000)
    assert url.startswith('https://pay.google.com/gp/v/save/') and ' ' not in url and len(url) < 8000
    head, claims, signature, signed = decode(url[len(g.SAVE_URL):])
    assert head == {'alg': 'RS256', 'typ': 'JWT'}
    assert {k: claims[k] for k in ('iss', 'aud', 'typ', 'iat', 'origins')} == {'iss': EMAIL, 'aud': 'google', 'typ': 'savetowallet', 'iat': 1_797_000_000, 'origins': []}
    assert claims['payload']['genericClasses'] == [g.pass_class(SETTINGS)]
    assert claims['payload']['genericObjects'] == [g.pass_object(SETTINGS, CARD, 'en', 'https://nuqati.example')]
    KEY.public_key().verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())           # raises when the signature is wrong
    assert PEM[40:90] not in url
    # Arabic survives the trip
    arabic = decode(g.save_url(SETTINGS, CARD, 'ar', '', 1)[len(g.SAVE_URL):])[1]
    assert arabic['payload']['genericObjects'][0]['cardTitle']['defaultValue']['value'] == 'نقاطي من ورشة الريادة'


def test_the_refresh_asks_google_for_a_short_token_the_standard_way():
    form = g.token_request(SETTINGS, 1_797_000_000)
    assert form['grant_type'] == 'urn:ietf:params:oauth:grant-type:jwt-bearer'
    _, claims, signature, signed = decode(form['assertion'])
    assert claims == {'iss': EMAIL, 'scope': 'https://www.googleapis.com/auth/wallet_object.issuer', 'aud': 'https://oauth2.googleapis.com/token',
                      'iat': 1_797_000_000, 'exp': 1_797_000_600}
    KEY.public_key().verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())


def test_the_routes_keep_the_key_safe_and_never_stop_the_driver():
    source = (ROOT / 'backend' / 'app' / 'features' / 'google_wallet.py').read_text(encoding='utf-8')
    assert source.count("allow(user, 'super_admin')") == 3
    assert "apple.seal(secret, json.dumps(key_file).encode('utf-8'))" in source and "if len(secret) < 32:" in source
    assert "'private_key'" not in source and 'key_file}' not in source                       # the status never carries the key
    route = source[source.index("@app.get('/api/v1/mobile/wallet/google-card'"):source.index("@app.get('/api/v1/public/wallet/logo.png')")]
    assert "dependencies=[Depends(limit('report'))]" in route and "driver = own_driver(db, user)" in route
    assert route.index('own_driver(db, user)') < route.index("raise HTTPException(503")
    assert "card = card_content(db, user, driver)" in route and "'Cache-Control': 'no-store'" in route
    assert route.index('url = rules.save_url(') < route.index('background.add_task(refresh_saved_card,')   # the driver never waits for Google
    assert 'refresh_saved_card(settings' not in route
    refresh = source[source.index('def refresh_saved_card'):source.index("@app.get('/api/v1/mobile/wallet/google-card'")]
    assert 'timeout=4.0' in refresh and 'except (httpx.HTTPError, ValueError):' in refresh and refresh.count('return False') >= 2
    me = (ROOT / 'backend' / 'app' / 'features' / 'driver_accounts.py').read_text(encoding='utf-8')
    assert "'google_wallet_card':_google_wallet_available(db)}" in me
    assert 'from .features import google_wallet' in (ROOT / 'backend' / 'app' / 'main.py').read_text(encoding='utf-8')
