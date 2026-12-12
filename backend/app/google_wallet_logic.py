"""The driver's card in Google Wallet (Android): the same card as the Apple one, in Google's format. The pure rules.

Google's "generic pass" is two things: a *class* (the layout, shared by every card) and an *object* (one driver's card). Both travel
inside a signed link, `https://pay.google.com/gp/v/save/<token>`: the driver opens it and Google Wallet offers to save the card.
The token is a JWT signed with the key of a Google Cloud service account that the Super Admin uploads once on the dashboard
(features/google_wallet.py). What is on the card, the company's show / hide switches and the QR code are the Apple card's own
(wallet_card_logic.py): one card, two wallets.

Nothing here talks to Google or to the database, so it is tested without either (test_google_wallet_logic.py).
"""
import base64
import json
import re
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from . import wallet_card_logic as apple

SAVE_URL = 'https://pay.google.com/gp/v/save/'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
API = 'https://walletobjects.googleapis.com/walletobjects/v1'
SCOPE = 'https://www.googleapis.com/auth/wallet_object.issuer'
CLASS_SUFFIX = 'nuqati_driver_v1'      # one layout for every card; a new layout takes a new suffix
LOGO_PATH = '/api/v1/public/wallet/logo.png'
MAX_LOCATIONS = 10                     # Google's limit of places per card
MAX_LIST = 8                           # reminders and awards on the back: the link must stay short enough to open
SLOTS = ('slot1', 'slot2', 'slot3', 'slot4')   # the four places on the front, filled with what the company shows


class GoogleWalletConfigError(Exception):
    """The setup is there but wrong. The message says what to fix and never holds a key."""


@dataclass(frozen=True)
class Settings:
    issuer_id: str
    client_email: str
    private_key: rsa.RSAPrivateKey


def clean_issuer_id(value) -> str:
    """Google's Issuer ID: digits only (it is shown in the Google Pay & Wallet console)."""
    text = ''.join(str(value or '').split())
    if not re.fullmatch(r'\d{6,24}', text):
        raise GoogleWalletConfigError('The Issuer ID is the long number shown in the Google Pay & Wallet console (digits only).')
    return text


def read_key_file(text) -> dict:
    """The service account's key file (JSON) as Google hands it out. Returns {'client_email', 'private_key'}."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        raise GoogleWalletConfigError('This is not the key file. Choose the .json file downloaded for the service account.') from None
    if not isinstance(data, dict) or data.get('type') != 'service_account':
        raise GoogleWalletConfigError('This file is not a service account key. In Google Cloud: the service account, Keys, Add key, JSON.')
    email, key = str(data.get('client_email') or '').strip(), str(data.get('private_key') or '')
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.iam\.gserviceaccount\.com', email):
        raise GoogleWalletConfigError('The key file has no service account email.')
    load_key(key)
    return {'client_email': email, 'private_key': key}


def load_key(pem: str) -> rsa.RSAPrivateKey:
    try:
        key = serialization.load_pem_private_key(pem.encode('ascii'), password=None)
    except (ValueError, TypeError, UnicodeError):
        raise GoogleWalletConfigError('The key inside the file cannot be read. Download a new key for the service account.') from None
    if not isinstance(key, rsa.RSAPrivateKey):
        raise GoogleWalletConfigError('The key inside the file is not an RSA key.')
    return key


def settings_from_stored(config: dict, key_file: dict) -> Settings:
    return Settings(clean_issuer_id(config.get('issuer_id')), str(key_file.get('client_email') or ''), load_key(str(key_file.get('private_key') or '')))


# ---- the card ---------------------------------------------------------------------------------------------------------------

def _text(value: str, language: str) -> dict:
    return {'defaultValue': {'language': language, 'value': value}}


def class_id(settings: Settings) -> str:
    return f'{settings.issuer_id}.{CLASS_SUFFIX}'


def object_id(settings: Settings, driver_id: int) -> str:
    return f'{settings.issuer_id}.nuqati-driver-{int(driver_id)}'      # one card per driver: saving again is the same card


def _slot(name: str) -> dict:
    return {'firstValue': {'fields': [{'fieldPath': f"object.textModulesData['{name}']"}]}}


def pass_class(settings: Settings) -> dict:
    """The layout: two rows of two on the front. What stands in each place is the object's own (see front_items)."""
    return {'id': class_id(settings),
            'classTemplateInfo': {'cardTemplateOverride': {'cardRowTemplateInfos': [
                {'twoItems': {'startItem': _slot('slot1'), 'endItem': _slot('slot2')}},
                {'twoItems': {'startItem': _slot('slot3'), 'endItem': _slot('slot4')}}]}}}


def front_items(card: dict, language: str) -> list:
    """What the front shows, in order, as (label, value): only the parts the company shows."""
    show = apple.clean_fields(card.get('show'))
    vehicle = card.get('vehicle') or {}
    plate = str(vehicle.get('plate') or '').strip()
    reminders = apple.sort_reminders(card.get('reminders'))
    score = card.get('score')
    items = []
    if show['score']:
        items.append((apple.word('score_month' if card.get('period') == 'monthly' else 'score', language), apple.number_text(score) if score is not None else '—'))
    if show['vehicle']:
        items.append((apple.word('vehicle', language), plate or apple.word('no_vehicle', language)))
    if show['service']:
        items.append((apple.word('service', language), apple.reminder_line(reminders[0], language) if reminders else apple.word('none', language)))
    if show['awards']:
        items.append((apple.word('awards', language), str(len(card.get('awards') or []))))
    return items


def merchant_locations(zones) -> list:
    """The company's workshop zones as the places where Google Wallet reminds the driver of his card (Google words the reminder)."""
    return [{'latitude': place['latitude'], 'longitude': place['longitude']} for place in apple.workshop_locations(zones, '')][:MAX_LOCATIONS]


def pass_object(settings: Settings, card: dict, language: str, origin: str = '') -> dict:
    """One driver's card. `card` is the Apple card's own dict (features/wallet_card.py, card_content)."""
    language = apple.clean_language(language)
    show = apple.clean_fields(card.get('show'))
    vehicle = card.get('vehicle') or {}
    plate = str(vehicle.get('plate') or '').strip()
    model = ' '.join(str(part) for part in (vehicle.get('model'), vehicle.get('year')) if part).strip()
    reminders = apple.sort_reminders(card.get('reminders'))[:MAX_LIST]
    awards = [str(line)[:80] for line in (card.get('awards') or [])][:MAX_LIST]
    driver_id = int(card['driver_id'])
    modules = [{'id': SLOTS[i], 'header': label, 'body': value} for i, (label, value) in enumerate(front_items(card, language))]
    modules.append({'id': 'company', 'header': apple.word('company', language), 'body': str(card.get('company') or '')[:80]})
    if show['vehicle'] and model:
        modules.append({'id': 'model', 'header': apple.word('model', language), 'body': model})
    if show['service']:
        modules.append({'id': 'reminders', 'header': apple.word('reminders', language),
                        'body': '\n'.join(apple.reminder_line(r, language) for r in reminders) or apple.word('none', language)})
    if show['awards']:
        modules.append({'id': 'my_awards', 'header': apple.word('my_awards', language), 'body': '\n'.join(awards) or apple.word('none', language)})
    modules += [{'id': 'updated', 'header': apple.word('updated', language), 'body': str(card.get('updated') or '')},
                {'id': 'about', 'header': apple.word('about', language), 'body': apple.word('about_text', language)}]
    body = {
        'id': object_id(settings, driver_id), 'classId': class_id(settings), 'state': 'ACTIVE', 'genericType': 'GENERIC_OTHER',
        'cardTitle': _text(apple.word('nuqati_from', language), language),      # "Nuqati from Al-Riadah Workshop"
        'subheader': _text(apple.word('driver', language), language),
        'header': _text(str(card.get('name') or '')[:60] or apple.word('driver', language), language),
        'hexBackgroundColor': '#%02x%02x%02x' % apple.NAVY,
        'textModulesData': modules,
    }
    if origin.startswith('https://'):
        body['logo'] = {'sourceUri': {'uri': origin.rstrip('/') + LOGO_PATH}, 'contentDescription': _text('Nuqati', language)}
    if show['qr']:
        # the same code as the Apple card: the link that records the scan and opens WhatsApp to the workshop
        code = card.get('scan_url') or (f'nuqati:driver:{driver_id}' + (f':plate:{plate}' if plate and show['vehicle'] else ''))
        body['barcode'] = {'type': 'QR_CODE', 'value': code, 'alternateText': apple.word('show', language)}
    places = merchant_locations(card.get('zones'))
    if places:
        body['merchantLocations'] = places
    return body


# ---- signing ----------------------------------------------------------------------------------------------------------------

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def sign_jwt(settings: Settings, claims: dict) -> str:
    """A JWT signed with the service account's key (RS256), as Google asks."""
    head = _b64(json.dumps({'alg': 'RS256', 'typ': 'JWT'}, separators=(',', ':')).encode())
    body = _b64(json.dumps(claims, separators=(',', ':'), ensure_ascii=False).encode('utf-8'))
    signature = settings.private_key.sign(f'{head}.{body}'.encode('ascii'), padding.PKCS1v15(), hashes.SHA256())
    return f'{head}.{body}.{_b64(signature)}'


def save_claims(settings: Settings, card: dict, language: str, origin: str, now: int) -> dict:
    return {'iss': settings.client_email, 'aud': 'google', 'typ': 'savetowallet', 'iat': int(now), 'origins': [],
            'payload': {'genericClasses': [pass_class(settings)], 'genericObjects': [pass_object(settings, card, language, origin)]}}


def save_url(settings: Settings, card: dict, language: str, origin: str, now: int) -> str:
    """The link the Android app opens: Google Wallet shows the card and a Save button."""
    return SAVE_URL + sign_jwt(settings, save_claims(settings, card, language, origin, now))


def token_request(settings: Settings, now: int) -> dict:
    """The form that asks Google for a short-lived access token, to refresh a card that is already saved."""
    assertion = sign_jwt(settings, {'iss': settings.client_email, 'scope': SCOPE, 'aud': TOKEN_URL, 'iat': int(now), 'exp': int(now) + 600})
    return {'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer', 'assertion': assertion}
