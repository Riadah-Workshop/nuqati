"""The driver's Apple Wallet card (the owner, 2026-12-10): his name, the vehicle he drives, his score for the last 7 days, the
service reminders and his awards, in the app's dark blue and green; near a workshop the card comes to the lock screen with a
welcome line.

Everything that can be decided without a database or a web framework is here, so it is tested directly
(backend/test_wallet_card_logic.py): the settings, what is written on the card, the picture, and the signed file.

A wallet card is a zip file (".pkpass") holding pass.json, the icon pictures, manifest.json (the SHA-1 of every file) and
`signature`: a PKCS #7 signature of the manifest made with the company's "Pass Type ID" certificate from Apple, with Apple's
WWDR intermediate certificate beside it. Without that certificate nothing can be made, and the app does not offer the card.

Setting it up (environment of the API):
    NUQATI_WALLET_PASS_TYPE_ID        the Pass Type ID made at developer.apple.com, for example pass.sa.alriadah.nuqati.driver
    NUQATI_WALLET_TEAM_ID             the 10-character Team ID of the Apple Developer account
    NUQATI_WALLET_CERT_P12_BASE64     the Pass Type ID certificate with its private key, exported as .p12, in base64
    NUQATI_WALLET_CERT_PASSWORD       the password of that .p12 (may be empty)
    NUQATI_WALLET_WWDR_BASE64         Apple's WWDR intermediate certificate (.cer) in base64; not needed when the .p12 holds it
    NUQATI_WALLET_WELCOME_EN / _AR    optional: the line shown near a workshop

Or, with no Mac and no commands (the owner, 2026-12-10: "I don't have Mac"), from the dashboard: the server makes the private key
and the signing request, the Super Admin uploads the request to Apple and brings back Apple's certificate. The key never leaves
the server: it is kept sealed with the server's own secret (seal / unseal below). The environment, when set, wins.
"""
import base64
import binascii
import hashlib
import hmac
import io
import json
import re
import zipfile
from urllib.parse import quote
from dataclasses import dataclass
from typing import Mapping

from cryptography import x509
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives.serialization import pkcs7, pkcs12

ENV_NAMES = ('NUQATI_WALLET_PASS_TYPE_ID', 'NUQATI_WALLET_TEAM_ID', 'NUQATI_WALLET_CERT_P12_BASE64')
MAX_LOCATIONS = 10          # Apple shows a card for at most ten places
WELCOME_DISTANCE_M = 300    # how near the workshop the card comes to the lock screen
NAVY = (15, 27, 45)         # the app's dark blue
GREEN = (98, 223, 150)      # the app's green
WELCOME = {'en': 'Welcome to Al-Riadah workshop solution', 'ar': 'مرحباً بك في حلول ورش الريادة'}
MIME = 'application/vnd.apple.pkpass'


class WalletConfigError(Exception):
    """The wallet card is set up wrongly; the message says what to correct and never holds the certificate."""


@dataclass(frozen=True)
class Settings:
    pass_type_id: str
    team_id: str
    certificate: x509.Certificate
    key: object
    intermediates: tuple
    welcome: dict


def _decode(name: str, value: str) -> bytes:
    try:
        return base64.b64decode(re.sub(r'\s+', '', value), validate=True)
    except (binascii.Error, ValueError):
        raise WalletConfigError(f'{name} is not base64. Encode the file again (base64 -w0 file) and paste the whole line.') from None


def load_settings(env: Mapping[str, str]) -> Settings | None:
    """None when the wallet card is not set up at all (nothing is offered and nothing is wrong); WalletConfigError when it is set up
    wrongly."""
    given = {name: (env.get(name) or '').strip() for name in ENV_NAMES}
    if not any(given.values()):
        return None
    missing = [name for name, value in given.items() if not value]
    if missing:
        raise WalletConfigError('The wallet card is half set up: ' + ', '.join(missing) + (' is' if len(missing) == 1 else ' are') + ' empty.')
    pass_type = given['NUQATI_WALLET_PASS_TYPE_ID']
    if not re.fullmatch(r'pass\.[A-Za-z0-9.\-]{3,100}', pass_type):
        raise WalletConfigError('NUQATI_WALLET_PASS_TYPE_ID must be the Pass Type ID from developer.apple.com; it starts with "pass."')
    team = given['NUQATI_WALLET_TEAM_ID'].upper()
    if not re.fullmatch(r'[A-Z0-9]{10}', team):
        raise WalletConfigError('NUQATI_WALLET_TEAM_ID must be the 10-character Team ID of the Apple Developer account.')
    password = (env.get('NUQATI_WALLET_CERT_PASSWORD') or '').encode('utf-8') or None
    try:
        key, certificate, others = pkcs12.load_key_and_certificates(_decode('NUQATI_WALLET_CERT_P12_BASE64', given['NUQATI_WALLET_CERT_P12_BASE64']), password)
    except WalletConfigError:
        raise
    except Exception:
        raise WalletConfigError('NUQATI_WALLET_CERT_P12_BASE64 could not be opened: check that it is the .p12 exported with its private key, '
                                'and that NUQATI_WALLET_CERT_PASSWORD is its password.') from None
    if key is None or certificate is None:
        raise WalletConfigError('The .p12 in NUQATI_WALLET_CERT_P12_BASE64 has no private key: export the certificate together with its key.')
    intermediates = list(others or [])
    wwdr = (env.get('NUQATI_WALLET_WWDR_BASE64') or '').strip()
    if wwdr:
        raw = _decode('NUQATI_WALLET_WWDR_BASE64', wwdr)
        try:
            intermediates.append(x509.load_pem_x509_certificate(raw) if raw.lstrip().startswith(b'-----BEGIN') else x509.load_der_x509_certificate(raw))
        except Exception:
            raise WalletConfigError("NUQATI_WALLET_WWDR_BASE64 is not a certificate: use Apple's WWDR intermediate certificate (.cer).") from None
    if not intermediates:
        raise WalletConfigError("Apple's WWDR intermediate certificate is missing: put it in NUQATI_WALLET_WWDR_BASE64.")
    welcome = {lang: (env.get(f'NUQATI_WALLET_WELCOME_{lang.upper()}') or '').strip()[:120] or WELCOME[lang] for lang in WELCOME}
    return Settings(pass_type, team, certificate, key, tuple(intermediates), welcome)


# ---- set up from the dashboard ---------------------------------------------------------------------------------------------

# Apple's intermediate certificates (public). A Pass Type ID certificate is issued by one of them; the server fetches the one that
# fits, so the Super Admin does not have to find it.
WWDR_URLS = tuple(f'https://www.apple.com/certificateauthority/AppleWWDRCAG{n}.cer' for n in (4, 3, 2, 5, 6))
REQUEST_FILE = 'nuqati-pass.certSigningRequest'


def new_request() -> tuple:
    """A new private key and the signing request to upload to Apple: (key as PEM, request as PEM)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    request = (x509.CertificateSigningRequestBuilder()
               .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Nuqati Pass'), x509.NameAttribute(NameOID.COUNTRY_NAME, 'SA')]))
               .sign(key, hashes.SHA256()))
    return (key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()),
            request.public_bytes(serialization.Encoding.PEM))


def _sealer(secret: str) -> Fernet:
    if len(secret or '') < 32:
        raise WalletConfigError('The server secret is too short to keep the wallet key safely.')
    derived = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b'nuqati wallet card key v1').derive(secret.encode('utf-8'))
    return Fernet(base64.urlsafe_b64encode(derived))


def seal(secret: str, data: bytes) -> str:
    """The private key as it is kept in the database: readable only with the server's secret."""
    return _sealer(secret).encrypt(data).decode('ascii')


def unseal(secret: str, sealed: str) -> bytes:
    try:
        return _sealer(secret).decrypt((sealed or '').encode('ascii'))
    except (InvalidToken, ValueError):
        raise WalletConfigError('The stored wallet key cannot be opened (the server secret changed). Make a new signing request.') from None


def read_certificate(raw: bytes) -> x509.Certificate:
    """A certificate file as Apple gives it (.cer, DER) or as text (PEM)."""
    try:
        return x509.load_pem_x509_certificate(raw) if raw.lstrip().startswith(b'-----BEGIN') else x509.load_der_x509_certificate(raw)
    except Exception:
        raise WalletConfigError('That file is not a certificate. Upload the .cer file downloaded from Apple.') from None


def _name_part(certificate: x509.Certificate, oid) -> str:
    found = certificate.subject.get_attributes_for_oid(oid)
    return str(found[0].value).strip() if found else ''


def certificate_facts(certificate: x509.Certificate) -> dict:
    """What a Pass Type ID certificate says about itself: Apple writes the Pass Type ID (UID) and the team (OU) into it."""
    pass_type, team = _name_part(certificate, NameOID.USER_ID), _name_part(certificate, NameOID.ORGANIZATIONAL_UNIT_NAME).upper()
    if not re.fullmatch(r'pass\.[A-Za-z0-9.\-]{3,100}', pass_type):
        raise WalletConfigError('This is not a Pass Type ID certificate (it names no "pass." identifier). In Apple\'s page choose '
                                '"Pass Type ID Certificate".')
    if not re.fullmatch(r'[A-Z0-9]{10}', team):
        raise WalletConfigError('The certificate does not name the Apple team. Download it again from Apple.')
    expires = getattr(certificate, 'not_valid_after_utc', None) or certificate.not_valid_after
    return {'pass_type_id': pass_type, 'team_id': team, 'expires_on': expires.date().isoformat()}


def belongs_to(certificate: x509.Certificate, key_pem: bytes) -> bool:
    """True when the certificate was made from this server's signing request."""
    key = serialization.load_pem_private_key(key_pem, password=None)
    def spki(public):
        return public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return spki(certificate.public_key()) == spki(key.public_key())


def issued_by(certificate: x509.Certificate, issuer: x509.Certificate) -> bool:
    try:
        certificate.verify_directly_issued_by(issuer)
        return True
    except Exception:
        return False


def stored_config(certificate: x509.Certificate, intermediate: x509.Certificate) -> dict:
    """What is kept beside the sealed key once Apple's certificate is accepted. Nothing here is secret."""
    pem = serialization.Encoding.PEM
    return {**certificate_facts(certificate), 'certificate_pem': certificate.public_bytes(pem).decode('ascii'),
            'intermediate_pem': intermediate.public_bytes(pem).decode('ascii')}


def settings_from_stored(config: dict, key_pem: bytes, env: Mapping[str, str]) -> Settings:
    certificate = read_certificate(str(config.get('certificate_pem') or '').encode('ascii'))
    intermediate = read_certificate(str(config.get('intermediate_pem') or '').encode('ascii'))
    facts = certificate_facts(certificate)
    if not belongs_to(certificate, key_pem):
        raise WalletConfigError('The stored certificate does not fit the stored key. Upload the certificate made from the last signing request.')
    welcome = {lang: (env.get(f'NUQATI_WALLET_WELCOME_{lang.upper()}') or '').strip()[:120] or WELCOME[lang] for lang in WELCOME}
    return Settings(facts['pass_type_id'], facts['team_id'], certificate, serialization.load_pem_private_key(key_pem, password=None),
                    (intermediate,), welcome)


# ---- what a company shows on its drivers' cards ---------------------------------------------------------------------------------
# The owner, 2026-12-10: "from the company account can select what needed to be shown". The driver's name and "From Al-Riadah
# Workshop" are always there; each of these can be turned off by the company's admin. Everything is on until turned off.
CARD_FIELDS = {
    'score': ('Score', 'الدرجة'),
    'vehicle': ('Vehicle (plate, model, year)', 'المركبة (اللوحة، الطراز، السنة)'),
    'service': ('Service reminders', 'تذكيرات الصيانة'),
    'awards': ('Awards', 'الجوائز'),
    'qr': ('QR code for the workshop', 'رمز QR للورشة'),
}
CARD_FIELD_KEYS = tuple(CARD_FIELDS)


def fields_key(company_id: int) -> str:
    return f'wallet_card_fields:{int(company_id)}'


def clean_fields(value) -> dict:
    """The full list of switches from whatever was sent or stored: only a real `False` hides something."""
    return {key: not (isinstance(value, dict) and value.get(key) is False) for key in CARD_FIELD_KEYS}


def fields_from_stored(text) -> dict:
    try:
        return clean_fields(json.loads(text)) if text else clean_fields(None)
    except (TypeError, ValueError):
        return clean_fields(None)


def fields_problem(value) -> str:
    if not isinstance(value, dict):
        return 'Send what the card shows as a list of on / off switches'
    unknown = sorted(str(key)[:40] for key in value if key not in CARD_FIELDS)
    if unknown:
        return 'Unknown part of the card: ' + ', '.join(unknown[:5])
    if any(not isinstance(value[key], bool) for key in value):
        return 'Each part of the card is either shown (true) or hidden (false)'
    return ''


def fields_catalogue() -> list:
    return [{'key': key, 'name_en': en, 'name_ar': ar} for key, (en, ar) in CARD_FIELDS.items()]


# ---- the QR code: a scan is recorded and opens WhatsApp to the workshop ----------------------------------------------------------
# The owner, 2026-12-10: when someone scans the card, send the workshop's WhatsApp number the time, the plate, the company, the car's
# details, the odometer and the last services; "or if not possible" record it in the system. Both happen: the code is a link to
# this server, which records the scan and then opens WhatsApp on the scanner's phone with the message written, addressed to the
# workshop's number. (The server cannot send a WhatsApp message by itself without a WhatsApp Business account.)
SCAN_PATH = '/api/v1/public/wallet/scan/'


SCAN_HOURLY_LIMIT = 6        # recorded scans of one card in an hour; more answer a page without the vehicle's details


def scan_version_key(driver_id: int) -> str:
    """The number of the driver's current card (app_settings). It goes up each time a card is issued, so the QR code of an
    earlier card (a screenshot, a photo of the phone) stops working."""
    return f'wallet_scan_version:{int(driver_id)}'


def read_scan_version(stored) -> int:
    try:
        value = int(str(stored or '').strip())
    except ValueError:
        return 1
    return value if 1 <= value <= 999_999 else 1


def scan_token(secret: str, driver_id: int, version: int = 1) -> str:
    """The code inside the QR: the driver's number, the card's number and a signature only this server can make."""
    body = f'{int(driver_id)}-{int(version)}'
    signature = hmac.new(secret.encode('utf-8'), f'nuqati wallet scan v2:{body}'.encode('ascii'), hashlib.sha256).digest()[:15]
    return body + '-' + base64.urlsafe_b64encode(signature).decode('ascii')


def read_scan_token(secret: str, token) -> tuple | None:
    """(driver, card number) of a scanned code, or None when the code was not made by this server."""
    match = re.fullmatch(r'([1-9][0-9]{0,11})-([1-9][0-9]{0,5})-([A-Za-z0-9_\-]{20})', str(token or ''))
    if not match or len(secret or '') < 32:
        return None
    driver_id, version = int(match.group(1)), int(match.group(2))
    return (driver_id, version) if hmac.compare_digest(scan_token(secret, driver_id, version), match.group(0)) else None


def scan_url(origin: str, secret: str, driver_id: int, version: int = 1) -> str | None:
    """The link in the QR code; None when the server does not know its own public HTTPS address."""
    origin = (origin or '').strip().rstrip('/')
    if not origin.startswith('https://') or len(secret or '') < 32:
        return None
    return origin + SCAN_PATH + scan_token(secret, driver_id, version)


def whatsapp_number(raw) -> str:
    """A phone number as WhatsApp's link wants it: digits only, with the country code. A Saudi number written 05... becomes
    9665...; '' when it is not a usable number."""
    digits = re.sub(r'\D', '', str(raw or ''))
    if digits.startswith('00'):
        digits = digits[2:]
    if len(digits) == 10 and digits.startswith('05'):
        digits = '966' + digits[1:]
    elif len(digits) == 9 and digits.startswith('5'):
        digits = '966' + digits
    return digits if 10 <= len(digits) <= 15 else ''


def scan_message(facts: dict) -> str:
    """The WhatsApp message for the workshop. `facts`: when (text), plate, company, model, year, vehicle_class, odometer_km,
    services (list of {kind, serviced_on, odometer_km}). Nothing about the driver."""
    def km(value):
        return f'{round(float(value)):,} km' if isinstance(value, (int, float)) else 'not recorded'
    car = ' '.join(str(part) for part in (facts.get('model'), facts.get('year')) if part).strip() or 'not recorded'
    lines = ['Nuqati wallet card scanned', f"Time: {facts.get('when') or ''}", f"Plate: {facts.get('plate') or 'no vehicle linked'}",
             f"Company: {facts.get('company') or ''}", f'Vehicle: {car}', f"Odometer: {km(facts.get('odometer_km'))}"]
    services = [s for s in (facts.get('services') or []) if isinstance(s, dict)][:5]
    if services:
        lines.append('Last services:')
        lines += [f"- {service_name(s.get('kind'), 'en')}, {s.get('serviced_on') or ''}, {km(s.get('odometer_km'))}" for s in services]
    else:
        lines.append('Last services: none recorded')
    return '\n'.join(lines)[:1500]


def whatsapp_url(number: str, message: str) -> str:
    return f'https://wa.me/{number}?text={quote(message, safe="")}'


# ---- what is written on the card -------------------------------------------------------------------------------------------

WORDS = {
    'driver': ('Driver', 'السائق'), 'score': ('Score, 7 days', 'الدرجة، 7 أيام'), 'score_month': ('Score, this month', 'الدرجة، هذا الشهر'), 'vehicle': ('Vehicle', 'المركبة'),
    'model': ('Model', 'الطراز'), 'service': ('Next service', 'الصيانة القادمة'), 'awards': ('Awards', 'الجوائز'),
    # the owner, 2026-12-10: "the card to mention our workshop, that Nuqati is from Al-Riadah Workshop"
    'from': ('From', 'من'), 'workshop': ('Al-Riadah Workshop', 'ورشة الريادة'),
    'nuqati_from': ('Nuqati from Al-Riadah Workshop', 'نقاطي من ورشة الريادة'),
    'company': ('Company', 'الشركة'), 'reminders': ('Service reminders', 'تذكيرات الصيانة'), 'my_awards': ('My awards', 'جوائزي'),
    'updated': ('Updated', 'آخر تحديث'), 'about': ('About this card', 'عن هذه البطاقة'),
    'about_text': ('Your Nuqati driver card. Open the Nuqati app and press "Update my card" to refresh the numbers.',
                   'بطاقة السائق في نقاطي. افتح تطبيق نقاطي واضغط «تحديث بطاقتي» لتحديث الأرقام.'),
    'none': ('None yet', 'لا يوجد بعد'), 'no_vehicle': ('No vehicle linked', 'لا مركبة مرتبطة'), 'no_score': ('Not enough driving', 'قيادة غير كافية'),
    'show': ('Show at the workshop', 'أظهرها في الورشة'), 'km_left': ('{n} km left', 'باقٍ {n} كم'), 'overdue_km': ('Overdue by {n} km', 'متأخرة {n} كم'),
    'due_now': ('Due now', 'مستحقة الآن'), 'ok': ('OK', 'سليمة'),
}
SERVICES = {'engine_oil': ('Engine oil', 'زيت المحرك'), 'gear_oil': ('Gear oil', 'زيت القير'), 'spark_plugs': ('Spark plugs', 'شمعات الإشعال'),
            'tyres': ('Tyres', 'الإطارات'), 'tires': ('Tyres', 'الإطارات')}
URGENCY = {'overdue': 0, 'due': 1, 'due_soon': 2}


def word(key: str, language: str) -> str:
    return WORDS[key][1 if language == 'ar' else 0]


def clean_language(language) -> str:
    return 'ar' if language == 'ar' else 'en'


def service_name(service_type, language: str) -> str:
    known = SERVICES.get(str(service_type or ''))
    if known:
        return known[1 if language == 'ar' else 0]
    return str(service_type or '').replace('_', ' ').strip().capitalize()[:40]


def number_text(value) -> str:
    """'92' for a whole number, '91.5' otherwise; Western digits, as in the app."""
    rounded = round(float(value), 1)
    return str(int(rounded)) if rounded == int(rounded) else f'{rounded:.1f}'


def reminder_line(reminder: dict, language: str) -> str:
    """'Engine oil: 1,200 km left' / 'Engine oil: Overdue by 300 km' / 'Engine oil: OK'."""
    name = service_name(reminder.get('service_type'), language)
    remaining = reminder.get('remaining_km')
    if isinstance(remaining, (int, float)):
        text = (word('overdue_km', language) if remaining < 0 else word('km_left', language)).format(n=f'{abs(round(remaining)):,}')
    else:
        text = word('due_now', language) if reminder.get('status') in ('overdue', 'due') else word('ok', language)
    return f'{name}: {text}'


def sort_reminders(reminders) -> list:
    """Most urgent first: overdue, due, due soon, then by the distance left."""
    def key(reminder):
        remaining = reminder.get('remaining_km')
        return (URGENCY.get(reminder.get('status'), 3), remaining if isinstance(remaining, (int, float)) else float('inf'))
    return sorted((r for r in reminders or [] if isinstance(r, dict)), key=key)


def workshop_locations(zones, welcome: str) -> list:
    """The company's workshop zones (Geofence Location, type "workshop") as the places where the card comes to the lock screen.
    At most ten; a zone without a centre is left out."""
    places = []
    for zone in zones or []:
        if not isinstance(zone, dict) or zone.get('kind') != 'workshop':
            continue
        latitude, longitude = zone.get('latitude'), zone.get('longitude')
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (latitude, longitude)):
            continue
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            continue
        places.append({'latitude': round(float(latitude), 6), 'longitude': round(float(longitude), 6), 'relevantText': welcome})
        if len(places) == MAX_LOCATIONS:
            break
    return places


def pass_json(settings: Settings, card: dict, language: str) -> dict:
    """The card itself. `card`: driver_id, name, company, vehicle (plate, model, year or None), score, period, rag, reminders, awards (list of
    'YYYY-MM kind' lines), zones, updated (text)."""
    language = clean_language(language)
    show = clean_fields(card.get('show'))      # what the company chose to show; everything when it chose nothing
    vehicle = card.get('vehicle') or {}
    plate = str(vehicle.get('plate') or '').strip()
    model = ' '.join(str(part) for part in (vehicle.get('model'), vehicle.get('year')) if part).strip()
    reminders = sort_reminders(card.get('reminders'))
    awards = [str(line)[:80] for line in (card.get('awards') or [])][:24]
    score = card.get('score')
    front_service = [{'key': 'next', 'label': word('service', language),
                      'value': reminder_line(reminders[0], language) if reminders else word('none', language)}]
    fields = {
        'headerFields': [{'key': 'score', 'label': word('score_month' if card.get('period') == 'monthly' else 'score', language),
                          'value': number_text(score) if score is not None else '—'}] if show['score'] else [],
        'primaryFields': [{'key': 'name', 'label': word('driver', language), 'value': str(card.get('name') or '')[:60]}],
        'secondaryFields': ([{'key': 'plate', 'label': word('vehicle', language), 'value': plate or word('no_vehicle', language)}] if show['vehicle'] else [])
                           + (front_service if show['service'] else []),
        'auxiliaryFields': [{'key': 'from', 'label': word('from', language), 'value': word('workshop', language)}]
                           + ([{'key': 'model', 'label': word('model', language), 'value': model or '—'}] if show['vehicle'] else [])
                           + ([{'key': 'awards', 'label': word('awards', language), 'value': str(len(card.get('awards') or []))}] if show['awards'] else []),
        'backFields': [{'key': 'nuqati_from', 'label': 'Nuqati', 'value': word('nuqati_from', language)},
                       {'key': 'company', 'label': word('company', language), 'value': str(card.get('company') or '')[:80]}]
                      + ([{'key': 'reminders', 'label': word('reminders', language),
                           'value': '\n'.join(reminder_line(r, language) for r in reminders) or word('none', language)}] if show['service'] else [])
                      + ([{'key': 'my_awards', 'label': word('my_awards', language), 'value': '\n'.join(awards) or word('none', language)}] if show['awards'] else [])
                      + [{'key': 'updated', 'label': word('updated', language), 'value': str(card.get('updated') or '')},
                         {'key': 'about', 'label': word('about', language), 'value': word('about_text', language)}],
    }
    driver_id = int(card['driver_id'])
    # the link that records the scan and opens WhatsApp to the workshop; without a public address, the plain code as before
    code = card.get('scan_url') or (f'nuqati:driver:{driver_id}' + (f':plate:{plate}' if plate and show['vehicle'] else ''))
    body = {
        'formatVersion': 1,
        'passTypeIdentifier': settings.pass_type_id,
        'teamIdentifier': settings.team_id,
        'serialNumber': f'nuqati-driver-{driver_id}',     # one card per driver: adding it again replaces the old one
        'organizationName': 'Al-Riadah Workshop',           # the name over the welcome line on the lock screen
        'description': 'Nuqati from Al-Riadah Workshop: driver card',
        'logoText': 'Nuqati',
        'backgroundColor': 'rgb(%d, %d, %d)' % NAVY,
        'foregroundColor': 'rgb(255, 255, 255)',
        'labelColor': 'rgb(%d, %d, %d)' % GREEN,
        'sharingProhibited': True,                          # a card with a name and a score is not for forwarding
        'generic': fields,
    }
    if show['qr']:
        body['barcodes'] = [{'format': 'PKBarcodeFormatQR', 'message': code, 'messageEncoding': 'utf-8', 'altText': word('show', language)}]
    places = workshop_locations(card.get('zones'), settings.welcome[language])
    if places:
        body['locations'] = places
        body['maxDistance'] = WELCOME_DISTANCE_M
    return body


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def icon_png(size: int) -> bytes:
    """The card's icon: a green ring on the app's dark blue. Drawn here, so the repository carries no picture to keep in step."""
    from PIL import Image, ImageDraw
    scale = 4
    image = Image.new('RGB', (size * scale, size * scale), NAVY)
    draw = ImageDraw.Draw(image)
    edge, width = size * scale * 0.2, max(2, int(size * scale * 0.12))
    draw.ellipse((edge, edge, size * scale - edge, size * scale - edge), outline=GREEN, width=width)
    out = io.BytesIO()
    image.resize((size, size), Image.LANCZOS).save(out, format='PNG')
    return out.getvalue()


def pictures() -> dict:
    return {'icon.png': icon_png(29), 'icon@2x.png': icon_png(58), 'icon@3x.png': icon_png(87),
            'logo.png': icon_png(50), 'logo@2x.png': icon_png(100)}


# ---- the signed file -------------------------------------------------------------------------------------------------------

def manifest(files: Mapping[str, bytes]) -> bytes:
    return json.dumps({name: hashlib.sha1(data).hexdigest() for name, data in sorted(files.items())}, sort_keys=True).encode('utf-8')


def sign(settings: Settings, manifest_bytes: bytes) -> bytes:
    builder = pkcs7.PKCS7SignatureBuilder().set_data(manifest_bytes).add_signer(settings.certificate, settings.key, hashes.SHA256())
    for certificate in settings.intermediates:
        builder = builder.add_certificate(certificate)
    return builder.sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary])


def build(settings: Settings, card: dict, language: str) -> bytes:
    """The .pkpass file for one driver."""
    files = dict(pictures())
    files['pass.json'] = json.dumps(pass_json(settings, card, language), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    listing = manifest(files)
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(name, data)
        archive.writestr('manifest.json', listing)
        archive.writestr('signature', sign(settings, listing))
    return out.getvalue()
