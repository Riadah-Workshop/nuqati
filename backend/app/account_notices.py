"""Account notices by e-mail (December 2026): what leading services send when something changes on an account.

    password changed        after a change in "My account" and after a reset by link
    sign-in email changed   to the OLD address, so the owner learns of it even if someone else changed it
    new sign-in             a dashboard sign-in from an address this account has not signed in from in 90 days

Each notice is in English and Arabic, names no secret and links only to the dashboard's own address (NUQATI_PUBLIC_ORIGIN).
Sending goes through the same SMTP settings as the reset and invitation mails (NUQATI_SMTP_HOST, _PORT, _USER, _PASSWORD,
NUQATI_EMAIL_FROM). A notice is sent after the reply, and a notice that cannot be sent is logged and never fails the request.
New sign-in notices can be switched off with NUQATI_SIGN_IN_ALERTS=0.

This module imports no web framework so that its rules are tested without a server (backend/test_account_notices_logic.py).
"""
import logging
import os
import re
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage

log = logging.getLogger('nuqati.account_notices')

# Addresses that are not a person's mailbox: a driver login's placeholder, and an account that was deleted.
_NOT_A_MAILBOX = ('@login.nuqati.invalid', '@deleted.nuqati.invalid')
NEW_SIGN_IN_DAYS = 90


class DeliveryError(Exception):
    """The mail could not be sent. `configured` is False when the SMTP settings are missing."""

    def __init__(self, message: str, configured: bool = True):
        super().__init__(message)
        self.configured = configured


def mail_configured() -> bool:
    return all(os.environ.get(name, '') for name in ('NUQATI_SMTP_HOST', 'NUQATI_SMTP_USER', 'NUQATI_SMTP_PASSWORD'))


def is_mailbox(address) -> bool:
    address = str(address or '').strip().lower()
    return '@' in address and not address.endswith(_NOT_A_MAILBOX)


def deliver(to_address: str, subject: str, body: str) -> None:
    """Send one plain-text mail. Raises DeliveryError; callers decide whether that matters."""
    if not mail_configured():
        raise DeliveryError('Email delivery is not configured', configured=False)
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = f'Nuqati <{os.environ.get("NUQATI_EMAIL_FROM", "noreply@al-riadah.sa")}>'
    msg['To'] = to_address
    msg.set_content(body)
    try:
        with smtplib.SMTP(os.environ['NUQATI_SMTP_HOST'], int(os.environ.get('NUQATI_SMTP_PORT', '587')), timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(os.environ['NUQATI_SMTP_USER'], os.environ['NUQATI_SMTP_PASSWORD'])
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as exc:
        raise DeliveryError('Email delivery is unavailable. Please try later.') from exc


def send_quietly(to_address: str, notice: tuple[str, str]) -> bool:
    """Send a notice built below. Never raises: a notice must not undo or fail what it reports."""
    if not is_mailbox(to_address):
        return False
    subject, body = notice
    try:
        deliver(to_address, subject, body)
        return True
    except DeliveryError as exc:
        log.warning('account notice not sent (%s): %s', subject.split('|')[0].strip(), exc)
    except Exception:  # noqa: BLE001 - a notice never takes the request down
        log.exception('account notice failed')
    return False


def sign_in_alerts_on() -> bool:
    return os.environ.get('NUQATI_SIGN_IN_ALERTS', '1').strip().lower() not in ('0', 'false', 'no', 'off')


def is_new_sign_in(earlier_sign_ins: int, earlier_from_here: int) -> bool:
    """A sign-in deserves a notice when the account has signed in before, but never from this address in the period.
    The very first sign-in is not news to the owner (they just set the password)."""
    return earlier_sign_ins > 0 and earlier_from_here == 0


def mask_email(address) -> str:
    """'ahmed@company.sa' -> 'a****@company.sa': enough for the owner to recognise, not enough to copy."""
    address = str(address or '').strip()
    if '@' not in address:
        return '***'
    name, domain = address.rsplit('@', 1)
    return (name[:1] or '*') + '*' * max(3, min(len(name) - 1, 8)) + '@' + domain


_BROWSERS = (('Edg/', 'Edge'), ('OPR/', 'Opera'), ('SamsungBrowser', 'Samsung Internet'), ('Firefox/', 'Firefox'),
             ('CriOS', 'Chrome'), ('Chrome/', 'Chrome'), ('Safari/', 'Safari'), ('Dart/', 'Nuqati Manager app'))
_SYSTEMS = (('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'), ('Windows', 'Windows'), ('Mac OS X', 'macOS'),
            ('CrOS', 'ChromeOS'), ('Linux', 'Linux'))


def device_summary(user_agent) -> str:
    """'Chrome on Windows' from a User-Agent header; 'Unknown device' when it says nothing we know."""
    agent = str(user_agent or '')
    browser = next((name for mark, name in _BROWSERS if mark in agent), '')
    system = next((name for mark, name in _SYSTEMS if mark in agent), '')
    if browser and system:
        return f'{browser} on {system}'
    return browser or system or 'Unknown device'


def _when(moment: datetime | None) -> str:
    moment = moment or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')


def _dashboard() -> str:
    origin = os.environ.get('NUQATI_PUBLIC_ORIGIN', '').rstrip('/')
    return origin if re.match(r'^https://[^\s/]+', origin) else ''


def _not_you_en() -> str:
    where = _dashboard()
    return ('If this was not you, reset your password now' + (f' ({where}, "Forgot password?")' if where else ' from the sign-in page')
            + ' and tell your company administrator.')


def _not_you_ar() -> str:
    where = _dashboard()
    return ('إذا لم تكن أنت، أعد تعيين كلمة المرور الآن' + (f' ({where}، "نسيت كلمة المرور؟")' if where else ' من صفحة تسجيل الدخول')
            + ' وأبلغ مسؤول شركتك.')


def password_changed(moment: datetime | None = None, by_reset: bool = False) -> tuple[str, str]:
    how_en = 'with a reset link' if by_reset else 'from My account'
    how_ar = 'باستخدام رابط إعادة التعيين' if by_reset else 'من صفحة حسابي'
    return ('Your Nuqati password was changed | تم تغيير كلمة مرور نقاطي',
            f'The password of your Nuqati account was changed {how_en} on {_when(moment)}.\n'
            'Every session that was signed in with the old password has been signed out.\n'
            f'{_not_you_en()}\n\n'
            f'تم تغيير كلمة مرور حسابك في نقاطي {how_ar} بتاريخ {_when(moment)}.\n'
            'تم تسجيل الخروج من كل الجلسات التي كانت تستخدم كلمة المرور القديمة.\n'
            f'{_not_you_ar()}')


def email_changed(new_address: str, moment: datetime | None = None) -> tuple[str, str]:
    """Sent to the OLD address."""
    masked = mask_email(new_address)
    return ('Your Nuqati sign-in email was changed | تم تغيير بريد الدخول إلى نقاطي',
            f'The sign-in email of your Nuqati account was changed to {masked} on {_when(moment)}.\n'
            'This address will no longer receive notices for the account.\n'
            'If this was not you, contact your company administrator at once: they can disable the account and set it right.\n\n'
            f'تم تغيير بريد الدخول لحسابك في نقاطي إلى {masked} بتاريخ {_when(moment)}.\n'
            'لن يستقبل هذا العنوان إشعارات الحساب بعد الآن.\n'
            'إذا لم تكن أنت، تواصل فوراً مع مسؤول شركتك لإيقاف الحساب وتصحيحه.')


def new_sign_in(ip: str | None, user_agent: str | None, moment: datetime | None = None) -> tuple[str, str]:
    device = device_summary(user_agent)
    where = ip or 'unknown address'
    return ('New sign-in to your Nuqati account | تسجيل دخول جديد إلى حسابك في نقاطي',
            f'Your Nuqati account was signed in to on {_when(moment)} from {device} ({where}).\n'
            f'We send this when the account signs in from an address it has not used in the last {NEW_SIGN_IN_DAYS} days.\n'
            f'If this was you, there is nothing to do. {_not_you_en()}\n\n'
            f'تم تسجيل الدخول إلى حسابك في نقاطي بتاريخ {_when(moment)} من {device} ({where}).\n'
            f'نرسل هذا الإشعار عند الدخول من عنوان لم يُستخدم خلال آخر {NEW_SIGN_IN_DAYS} يوماً.\n'
            f'إذا كنت أنت فلا حاجة لأي إجراء. {_not_you_ar()}')
