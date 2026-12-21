"""Vehicle and driver documents, and the daily cleaning photos: the rules that need no database (test_fleet_documents_logic.py).

Documents. A vehicle has three (the yearly periodic inspection "MVPI", the insurance, the registration) and a driver has two (the
driving licence and the Iqama / ID). Each is one current record: a photo, which is optional, and the day it expires. A vehicle's
documents belong to the vehicle: whoever is linked to it sees them, and they stay when the driver changes.

Scan only (the owner, 18 December 2026). The driver never types a day or keeps a photo: he scans. The licence, the Iqama and the
registration are read from a photo (taken now or chosen from his photos) that is not kept; his ID number (the licence, the Iqama)
or his vehicle's plate (the registration) must be on it, and the expiry day read from it is saved with the number. The MVPI is the
sticker's QR code. He scans each once: again only when it expires (from the company's reminder days before), or when a manager
asks him to. A card that shows no expiry day (an old Iqama, most registrations) is saved with its photo, which waits for a manager
to set the day and is then removed. The insurance is the managers' alone: the driver sees whether it is valid and until when.
A manager adds, changes and removes any of them, and sets how many days before the last day the driver and the managers are
reminded (10 unless changed).

Cleaning. Once a day the driver of a vehicle photographs it clean: 1 to 4 photos taken with the camera at that moment. The photos
are removed 72 hours after they were taken; the line that says it was done stays.

The routes are in features/fleet_documents.py and features/vehicle_cleaning.py."""
from datetime import date, datetime, timedelta, timezone

VEHICLE_KINDS = ('mvpi', 'insurance', 'registration')
DRIVER_KINDS = ('licence', 'iqama')
# what the driver scans himself; the insurance is added by a manager only
DRIVER_SCANS = ('mvpi', 'registration', 'licence', 'iqama')
# A document is "expiring" from this many days before its last day: the company's reminder days (companies.document_reminder_days).
DEFAULT_REMINDER_DAYS = 10
MIN_REMINDER_DAYS, MAX_REMINDER_DAYS = 1, 60
EXPIRING_DAYS = DEFAULT_REMINDER_DAYS
MAX_YEARS_AHEAD = 15

CLEANING_MAX_PHOTOS = 4
CLEANING_PHOTO_TTL = timedelta(hours=72)
RIYADH = timezone(timedelta(hours=3))


class DocumentError(ValueError):
    pass


def subject_of(kind: str) -> str:
    """'vehicle' or 'driver' for a kind; '' when it is not a kind."""
    if kind in VEHICLE_KINDS:
        return 'vehicle'
    if kind in DRIVER_KINDS:
        return 'driver'
    return ''


def clean_expiry(value, today: date):
    """The expiry day as a date, or None when none was given. A day that cannot be right is refused: before the year 2000, or more
    than 15 years from today. A day already past is accepted: an expired document is exactly what a manager needs to see."""
    if value is None or value == '':
        return None
    if isinstance(value, datetime):
        value = value.date()
    if not isinstance(value, date):
        try:
            value = date.fromisoformat(str(value)[:10])
        except ValueError:
            raise DocumentError('The expiry date must be a day, as 2027-05-31') from None
    if value.year < 2000 or value > today.replace(year=today.year + MAX_YEARS_AHEAD):
        raise DocumentError('Check the expiry date')
    return value


def clean_number(value) -> str | None:
    """The document's number (18 December 2026: the ID number on a licence or an Iqama, the registration's serial): letters, digits,
    spaces and - / only, at most 32. None or '' is no number."""
    if value is None:
        return None
    text = ' '.join(str(value).split())[:32]
    if not text:
        return None
    if not all(c.isalnum() or c in ' -/' for c in text):
        raise DocumentError('The number may hold letters, digits, spaces, - and / only')
    return text


def status(has_record: bool, expires_on, today: date, soon: int = DEFAULT_REMINDER_DAYS) -> str:
    """'missing' (nothing recorded), 'no_date' (no expiry day yet: a manager sets it), 'expired', 'expiring' (`soon` days or fewer
    left: the company's reminder days), 'valid'."""
    if not has_record:
        return 'missing'
    if expires_on is None:
        return 'no_date'
    left = (expires_on - today).days
    if left < 0:
        return 'expired'
    return 'expiring' if left <= soon else 'valid'


def clean_reminder_days(value) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        raise DocumentError('The reminder days must be a number') from None
    if not MIN_REMINDER_DAYS <= days <= MAX_REMINDER_DAYS:
        raise DocumentError(f'The reminder days must be {MIN_REMINDER_DAYS} to {MAX_REMINDER_DAYS}')
    return days


def driver_may_scan(kind: str, state: str, rescan_requested: bool = False) -> bool:
    """May the driver scan this document now? Once only: when it is missing, expired or about to expire (within the reminder days),
    or when a manager asked him to scan it again. Never the insurance. A card waiting for its day ('no_date') waits for the manager."""
    if kind not in DRIVER_SCANS:
        return False
    return rescan_requested or state in ('missing', 'expired', 'expiring')


def days_left(expires_on, today: date):
    return None if expires_on is None else (expires_on - today).days


# The driver and the managers are reminded on the company's reminder day (10 unless changed), 7, 3 and 1 days before a document's
# last day (those not before the first), on the day itself, and then once a week while it stays expired.
REMINDER_FROM_HOUR, REMINDER_UNTIL_HOUR = 9, 21   # Riyadh time: nobody's phone rings at night for a document
KIND_WORDS = {'mvpi': ('Periodic inspection (MVPI)', 'الفحص الدوري'), 'insurance': ('Vehicle insurance', 'تأمين المركبة'),
              'registration': ('Vehicle registration', 'استمارة المركبة'), 'licence': ('Driving licence', 'رخصة القيادة'),
              'iqama': ('Iqama / ID', 'الإقامة / الهوية')}


def reminder_days_for(first: int = DEFAULT_REMINDER_DAYS) -> tuple:
    return tuple(sorted({first, *(d for d in (7, 3, 1, 0) if d <= first)}, reverse=True))


def reminder_due(left, first: int = DEFAULT_REMINDER_DAYS) -> bool:
    """Is today a day to remind about a document with this many days left? None (no expiry day) is never reminded."""
    if left is None:
        return False
    return left in reminder_days_for(first) or (left < 0 and (-left) % 7 == 0)


def reminder_hours(moment: datetime) -> bool:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return REMINDER_FROM_HOUR <= moment.astimezone(RIYADH).hour < REMINDER_UNTIL_HOUR


def reminder_line(kind: str, left: int, expires_on, plate: str = '') -> tuple:
    """(English, Arabic): one line of a reminder for one document."""
    en, ar = KIND_WORDS[kind]
    if plate:
        en, ar = f'{en} of {plate}', f'{ar} ({plate})'
    day = expires_on.isoformat()
    if left < 0:
        return f'{en}: expired on {day}.', f'{ar}: انتهى في {day}.'
    if left == 0:
        return f'{en}: expires today.', f'{ar}: ينتهي اليوم.'
    if left == 1:
        return f'{en}: expires tomorrow ({day}).', f'{ar}: ينتهي غداً ({day}).'
    return f'{en}: expires in {left} days ({day}).', f'{ar}: ينتهي خلال {left} يوماً ({day}).'


REMINDER_TITLE = 'Document reminder · تذكير بالمستندات'


def reminder_body(lines) -> str:
    """The message a driver reads: the English lines, then the Arabic ones, then what to do."""
    english = [en for en, _ in lines] + ['After renewing, open Settings > My digital documents and scan it.']
    arabic = [ar for _, ar in lines] + ['بعد التجديد افتح الإعدادات > وثائقي الرقمية وامسحه.']
    return '\n'.join(english) + '\n\n' + '\n'.join(arabic)


RESCAN_TITLE = 'Scan again · امسح مرة أخرى'


def rescan_body(kind: str, plate: str = '') -> str:
    en, ar = KIND_WORDS[kind]
    if plate:
        en, ar = f'{en} of {plate}', f'{ar} ({plate})'
    return (f'Your manager asks you to scan the {en} again: open Settings > My digital documents and press Scan.\n\n'
            f'يطلب منك مديرك مسح {ar} مرة أخرى: افتح الإعدادات > وثائقي الرقمية واضغط مسح.')


def manager_reminder(company: str, lines) -> tuple:
    """(subject, body) of the e-mail the company's managers get on a reminder day: every document of the company due, both languages."""
    subject = f'Nuqati: documents to renew · مستندات تحتاج تجديداً ({company})'
    english = ['These documents expire soon or have expired:'] + [f'- {en}' for en, _ in lines] + ['Open the vehicle or the driver in Nuqati to see them.']
    arabic = ['هذه المستندات تنتهي قريباً أو انتهت:'] + [f'- {ar}' for _, ar in lines] + ['افتح المركبة أو السائق في نقاطي لرؤيتها.']
    return subject, '\n'.join(english) + '\n\n' + '\n'.join(arabic)


def needs_attention(state: str) -> bool:
    return state in ('missing', 'no_date', 'expired', 'expiring')


def riyadh_day(moment: datetime) -> date:
    """The calendar day in Riyadh of a moment: "once a day" is the driver's day, not the server's."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(RIYADH).date()


def may_add_cleaning_photo(photos_today: int) -> bool:
    return 0 <= photos_today < CLEANING_MAX_PHOTOS


CLEANING_CLOCK_ALLOWANCE = timedelta(minutes=5)


def cleaning_taken_at(taken_at, now: datetime) -> datetime:
    """The moment a cleaning photo counts for. The app sends when the photo was taken, because a driver with no internet takes
    the photos and the phone sends them later (the owner, 2026-12-09). That moment is believed only while the photo would still
    be kept: not older than the 72 hours photos live, and not in the future (five minutes allowed for the phone's clock).
    Anything else, or no moment at all (an app not yet updated), counts as now."""
    if not isinstance(taken_at, datetime):
        return now
    if taken_at.tzinfo is None:
        taken_at = taken_at.replace(tzinfo=timezone.utc)
    if taken_at > now + CLEANING_CLOCK_ALLOWANCE or taken_at <= now - CLEANING_PHOTO_TTL:
        return now
    return min(taken_at, now)


def photo_purge_before(now: datetime) -> datetime:
    """Cleaning photos taken before this moment are removed."""
    return now - CLEANING_PHOTO_TTL


def cleaning_rate(cleaned_days: int, driven_days: int):
    """The share of the days he drove on which he sent cleaning photos, 0 to 100; None when he drove on no day."""
    if driven_days <= 0:
        return None
    return round(100 * min(cleaned_days, driven_days) / driven_days)
