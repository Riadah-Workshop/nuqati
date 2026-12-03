"""Vehicle service records: the rules, with no web framework and no database (so they run in plain tests).

A record says "this service was done on this date at this odometer reading". Two kinds matter most to drivers: a new BATTERY
and new TYRES, each with an invoice and a warranty. The other kinds (engine oil, spark plugs, gearbox oil) appear in the same
history so a vehicle's whole maintenance story is in one place.

Everything a person types is plain text; an attachment is checked by its own bytes, never by its file name.
"""
from __future__ import annotations

import base64
import binascii
import calendar
import hashlib
from dataclasses import dataclass
from datetime import date

from . import image_shrink
from .announcement_logic import MessageError, clean_text

KINDS = ('ENGINE_OIL', 'SPARK_PLUGS', 'TRANSMISSION_OIL', 'TYRES', 'BATTERY')
DRIVER_KINDS = ('BATTERY', 'TYRES')                                       # what the driver's buttons can add
SCHEDULE_KINDS = ('ENGINE_OIL', 'SPARK_PLUGS', 'TRANSMISSION_OIL', 'TYRES')  # kinds that have a maintenance schedule
CATEGORIES = ('invoice', 'warranty', 'other')
MIME_TYPES = ('image/jpeg', 'image/png', 'application/pdf')

DETAIL_MAX = 240
REASON_MAX = 300
MAX_ODOMETER_KM = 3_000_000
WARRANTY_MAX_MONTHS = 120
EXPIRING_DAYS = 30
OLDEST_YEARS = 15
MAX_ATTACHMENT_BYTES = 950_000
MAX_ATTACHMENTS_PER_REQUEST = 3
MAX_ATTACHMENTS_PER_RECORD = 6


class RecordError(ValueError):
    """A request the rules refuse; the message is safe to show to the person."""


def clean_kind(kind: str, allowed: tuple[str, ...] = KINDS) -> str:
    if kind not in allowed:
        raise RecordError('Unknown kind of service')
    return kind


def clean_detail(value, *, name: str = 'Detail', max_len: int = DETAIL_MAX) -> str:
    """Optional free text (brand, which tyres, the workshop): plain text, direction-override characters removed."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return ''
    try:
        return clean_text(value, name=name, max_len=max_len, multiline=False)
    except MessageError as exc:
        raise RecordError(str(exc)) from None


def clean_reason(value) -> str:
    """A written reason (voiding a record) is required."""
    try:
        return clean_text(value, name='Reason', max_len=REASON_MAX, multiline=False)
    except MessageError as exc:
        raise RecordError(str(exc)) from None


def add_months(day: date, months: int) -> date:
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def check_serviced_on(day: date, today: date) -> date:
    """Not in the future (one day of slack: the phone's date can be a day ahead of the server's UTC date) and not ancient."""
    if day.toordinal() > today.toordinal() + 1:
        raise RecordError('The service date cannot be in the future')
    if day < add_months(today, -12 * OLDEST_YEARS):
        raise RecordError(f'The service date is more than {OLDEST_YEARS} years ago')
    return day


def warranty_end(serviced_on: date, months: int | None, until: date | None) -> tuple[int | None, date | None]:
    """(months as entered, the warranty's last day). An end date wins over months; 0 months means no warranty."""
    if months is not None and not 0 <= months <= WARRANTY_MAX_MONTHS:
        raise RecordError(f'Warranty must be between 0 and {WARRANTY_MAX_MONTHS} months')
    if until is not None:
        if until < serviced_on:
            raise RecordError('The warranty cannot end before the service date')
        if until > add_months(serviced_on, WARRANTY_MAX_MONTHS):
            raise RecordError(f'The warranty cannot be longer than {WARRANTY_MAX_MONTHS} months')
        return months, until
    if months:
        return months, add_months(serviced_on, months)
    return months, None


def warranty_status(until: date | None, today: date) -> str:
    """none (no warranty given), active, expiring (30 days or less left) or expired."""
    if until is None:
        return 'none'
    if until < today:
        return 'expired'
    return 'expiring' if (until - today).days <= EXPIRING_DAYS else 'active'


def check_odometer(km: float, current: float | None, *, by_driver: bool) -> float:
    """The driver gives the CURRENT reading (never below what is recorded: the vehicle's odometer then moves up to it).
    A manager records a PAST service, so the reading may be lower than today's, but never higher than the recorded
    odometer (that would mean the vehicle's odometer is stale and must be corrected first, with an audit entry)."""
    if isinstance(km, bool) or not isinstance(km, (int, float)) or km != km or not 0 <= km <= MAX_ODOMETER_KM:
        raise RecordError('Odometer reading is not valid')
    if current is not None:
        if by_driver and km < current:
            raise RecordError('Odometer cannot be lower than the recorded mileage. Ask an administrator for an audited correction.')
        if not by_driver and km > current:
            raise RecordError("The odometer at the service is higher than the vehicle's recorded odometer. Correct the vehicle odometer first.")
    return float(km)


@dataclass(frozen=True)
class Attachment:
    category: str
    mime_type: str
    data: bytes
    sha256: str

    @property
    def size(self) -> int:
        return len(self.data)


def _matches_type(mime: str, data: bytes) -> bool:
    if mime == 'image/jpeg':
        return data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9')
    if mime == 'image/png':
        return data.startswith(b'\x89PNG\r\n\x1a\n')
    if mime == 'application/pdf':
        return data.startswith(b'%PDF-') and b'%%EOF' in data[-1100:]
    return False


def decode_attachment(category: str, mime_type: str, data_base64: str) -> Attachment:
    if category not in CATEGORIES:
        raise RecordError('Unknown attachment category')
    if mime_type not in MIME_TYPES:
        raise RecordError('Attachments must be JPEG, PNG or PDF')
    try:
        data = base64.b64decode(data_base64, validate=True)
    except (ValueError, binascii.Error):
        raise RecordError('Invalid file encoding') from None
    if not 0 < len(data) <= MAX_ATTACHMENT_BYTES:
        raise RecordError('Each file must be under 950 KB; reduce the picture quality or the PDF size')
    if not _matches_type(mime_type, data):
        raise RecordError(f'The file does not look like a {mime_type.split("/")[1].upper()}')
    # Pictures are stored smaller: upright, at most 1600 px (text stays readable), no metadata (app/image_shrink.py). PDFs as they came.
    small = image_shrink.shrink(data, mime_type, max_side=image_shrink.DOCUMENT_MAX_SIDE, quality=image_shrink.DOCUMENT_QUALITY)
    return Attachment(category, small.mime_type, small.data, hashlib.sha256(small.data).hexdigest())


def check_attachment_count(existing: int, incoming: int) -> None:
    if incoming > MAX_ATTACHMENTS_PER_REQUEST:
        raise RecordError(f'At most {MAX_ATTACHMENTS_PER_REQUEST} files at a time')
    if existing + incoming > MAX_ATTACHMENTS_PER_RECORD:
        raise RecordError(f'A record can hold at most {MAX_ATTACHMENTS_PER_RECORD} files')
