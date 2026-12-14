"""Deleting an account and taking a copy of one's data (December 2026): the rules, without a database or a web framework.

The routes are in app/features/account_lifecycle.py and the table in migration 0030. What happens, in the words the apps use:

* Anyone signed in (driver, passenger, dashboard account) asks from the app or from My account, with their password. Accounts here
  are made by the company, so the company completes the request (as in Samsara, Motive and other fleet apps): a Company Admin for
  the company's people, a Super Admin for the workshop's own accounts and for requests from the public page.
* Someone without the app asks on the public page /delete-account (Google Play asks for one); the reply never says whether an
  account exists.
* Completing a request anonymises the account at once: name, email, phone and Iqama / ID are replaced, the password is replaced by
  a random one, sign-in and two-step secrets and phone sessions are removed, and every session ends. Trips, scores and vehicle
  records stay with the company without the person's name, because the company keeps them for safety, insurance and legal reasons
  (docs/compliance/RETENTION_SCHEDULE.md). The account cannot be restored.
* A copy of one's own data (Saudi PDPL right of access) is a JSON file from My account.
"""
import re
import secrets

SOURCES = ('app', 'web', 'public')
STATUSES = ('pending', 'completed', 'declined', 'cancelled')
DELETED_NAME = 'Deleted account'
DELETED_DRIVER_NAME = 'Deleted driver'
DELETED_DOMAIN = 'deleted.nuqati.invalid'
REASON_MAX = 500
CONTACT_MAX = 255
NOTE_MAX = 500
EXPORT_TRIP_DAYS = 365
EXPORT_SIGN_IN_DAYS = 90
COMPANY_ROLES = ('company_admin', 'fleet_manager', 'representative', 'driver')


def clean_text(value, limit: int) -> str:
    """One line, single spaces, at most `limit` characters."""
    return ' '.join(str(value or '').split())[:limit]


def clean_contact(value) -> str:
    """An email address or a phone number (8 to 15 digits), or '' when it is neither."""
    text = clean_text(value, CONTACT_MAX)
    if re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', text):
        return text.lower()
    digits = re.sub(r'\D', '', text)
    if 8 <= len(digits) <= 15 and re.fullmatch(r'[+\d\s().-]+', text):
        return text
    return ''


def deleted_email(user_id: int, token: str | None = None) -> str:
    """A unique address that is never a mailbox: the email column is unique and NOT NULL."""
    return f'deleted-{int(user_id)}-{token or secrets.token_hex(6)}@{DELETED_DOMAIN}'


def is_deleted_email(address) -> bool:
    return str(address or '').lower().endswith('@' + DELETED_DOMAIN)


def request_refusal(role: str, is_root: bool, impersonated: bool) -> str:
    """Why this account cannot ask to be deleted here, or ''."""
    if impersonated:
        return 'Not available while signed in as another user: this is for the user to do himself'
    if is_root:
        return 'The root account cannot be deleted. Hand the platform to another owner first.'
    return ''


def handler_refusal(handler_role: str, handler_company, handler_id: int, request_company, target_role: str | None,
                    target_id: int | None, target_is_root: bool = False) -> str:
    """Why this person cannot complete or decline the request, or '' when they can.

    A Super Admin handles every request. A Company Admin handles the requests of their own company's people, never a request from
    the public page (it names no company), never a Super Admin's or the workshop's own accounts, and never their own request."""
    if target_is_root:
        return 'The root account cannot be deleted'
    if handler_role == 'super_admin':
        if target_id is not None and target_id == handler_id:
            return 'Another administrator completes your own request'
        return ''
    if handler_role != 'company_admin':
        return 'Insufficient permissions'
    if request_company is None or handler_company != request_company:
        return 'Company access denied'
    if target_role is not None and target_role not in COMPANY_ROLES:
        return 'Insufficient permissions'
    if target_id is not None and target_id == handler_id:
        return 'Another administrator completes your own request'
    return ''


def mask_middle(value) -> str:
    """'+966512345678' -> '+96******678': how a list shows a phone or an ID to an administrator who does not need all of it."""
    text = str(value or '')
    if len(text) <= 5:
        return '*' * len(text)
    return text[:3] + '*' * (len(text) - 6) + text[-3:]


def export_document(*, generated_at: str, account: dict, driver: dict | None, trips: list, sign_ins: list,
                    deletion_requests: list) -> dict:
    """The copy of one's own data, in the order a person reads it. Every value is already plain JSON."""
    return {
        'about': {
            'what': 'A copy of the personal data Nuqati keeps about your account (Saudi Personal Data Protection Law, right of access).',
            'what_ar': 'نسخة من البيانات الشخصية التي يحتفظ بها نقاطي عن حسابك (نظام حماية البيانات الشخصية، حق الوصول).',
            'generated_at': generated_at,
            'trips_period_days': EXPORT_TRIP_DAYS,
            'sign_ins_period_days': EXPORT_SIGN_IN_DAYS,
            'more': 'Your company keeps the full trip records (routes and events). Ask your company administrator for them.',
        },
        'account': account,
        'driver': driver,
        'trips': trips,
        'sign_ins': sign_ins,
        'deletion_requests': deletion_requests,
    }
