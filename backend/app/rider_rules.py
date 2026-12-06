"""Passenger accounts (bus riders): the rules that need no database, so they are tested without one (test_rider_rules.py).

A passenger is a person of the company who signs in to the app but never drives: `drivers.kind = 'passenger'`. He boards a bus by
scanning the code on its sticker (or typing it), which writes one attendance line; he leaves with "Check out"; and he can raise an SOS.
The routes are in features/passenger_accounts.py."""
from datetime import datetime, timedelta, timezone

KINDS = ('driver', 'passenger')
# No 0/O/1/I: the code is also read from a sticker and typed.
CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CODE_LENGTH = 6
QR_PREFIX = 'NUQATI-BUS:'
# A boarding nobody closed: after this long it is closed by the system at the time of the next boarding, or shown as "no check-out".
OPEN_FOR = timedelta(hours=16)
# "I arrived safely" can be sent for this long after the check-out.
ARRIVAL_WINDOW = timedelta(hours=3)
# The bus's place is shown to a passenger only while it is fresh.
BUS_FRESH_FOR = timedelta(minutes=15)


def clean_kind(value) -> str:
    """'driver' or 'passenger'; anything else is refused by the caller ('' here)."""
    text = str(value or '').strip().lower()
    return text if text in KINDS else ''


def new_code(pick) -> str:
    """A boarding code; `pick` chooses one character of an alphabet (secrets.choice in the server)."""
    return ''.join(pick(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def clean_code(text) -> str:
    """The code inside what was scanned or typed: 'NUQATI-BUS:AB2C3D', 'ab2c3d' and ' AB2 C3D ' all give 'AB2C3D'; '' when it is not a code."""
    value = str(text or '').strip().upper()
    if value.startswith(QR_PREFIX):
        value = value[len(QR_PREFIX):]
    value = ''.join(ch for ch in value if ch not in ' -')
    if len(value) != CODE_LENGTH or any(ch not in CODE_ALPHABET for ch in value):
        return ''
    return value


def qr_text(code: str) -> str:
    return QR_PREFIX + code


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def is_open(checked_in_at: datetime, checked_out_at, now: datetime) -> bool:
    """On the bus now: boarded, not checked out, and not longer ago than a boarding can stay open."""
    return checked_out_at is None and _utc(now) - _utc(checked_in_at) <= OPEN_FOR


def state(checked_in_at: datetime, checked_out_at, now: datetime) -> str:
    """'on_board', 'done', or 'no_check_out' (boarded, never checked out, and too long ago to still be on the bus)."""
    if checked_out_at is not None:
        return 'done'
    return 'on_board' if is_open(checked_in_at, None, now) else 'no_check_out'


def may_confirm_arrival(checked_out_at, arrived_safe_at, now: datetime) -> bool:
    return checked_out_at is not None and arrived_safe_at is None and timedelta(0) <= _utc(now) - _utc(checked_out_at) <= ARRIVAL_WINDOW


def minutes_on_board(checked_in_at: datetime, checked_out_at):
    if checked_out_at is None:
        return None
    return max(0, round((_utc(checked_out_at) - _utc(checked_in_at)).total_seconds() / 60))


def month_range(month: str):
    """'2026-12' -> (first instant of the month, first instant of the next), UTC; None when it is not a month."""
    try:
        year, number = (int(part) for part in str(month).split('-'))
        start = datetime(year, number, 1, tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None
    end = datetime(year + 1, 1, 1, tzinfo=timezone.utc) if number == 12 else datetime(year, number + 1, 1, tzinfo=timezone.utc)
    return start, end
