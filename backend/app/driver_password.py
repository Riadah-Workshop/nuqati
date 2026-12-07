"""The password of a driver or passenger account (December 2026): at least 8 characters with letters and numbers.

Shorter than a dashboard password (12) on purpose: it is typed on a phone, the account opens one driver's own app on one
reserved phone, and sign-in attempts are limited. Symbols are allowed and not required. Used where a driver's password is set:
adding the driver, a manager's reset with a typed password, and the driver's own change in the app. The dashboard and the app
say the same before sending (web/src/driverFormUi.ts, driver_app/main.dart)."""

MIN_LENGTH = 8
MAX_LENGTH = 128
MESSAGE = 'The password needs 8 or more characters, with letters and numbers'


def problem(password) -> str:
    """Why this password cannot be set, or '' when it can."""
    if not isinstance(password, str) or not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        return MESSAGE
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        return MESSAGE
    return ''
