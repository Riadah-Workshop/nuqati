"""Scan a document to fill its number and expiry day (the owner, 18 December 2026): the driving licence, the Iqama / ID and the vehicle
registration (Istimara). The driver photographs the card; the server reads its text (features/document_scan.py, Tesseract, Arabic
and English) and these rules pick the number and the expiry day out of it. Nothing is saved until the driver checks and confirms.

Rules, kept simple because the text read from a photo is never perfect:

* Arabic-Indic digits (٠١٢٣…, ۰۱۲۳…) count as digits. The direction marks the readers put around them, the Arabic kashida and the
  Arabic date separator are taken out first. A Hijri year read with its first digit as 0 (٠٤٤٩, the thin ١ is often read so) is 14xx.
* Dates: day/month/year or year/month/day, with / - . or spaces. A year from 1400 to 1500 is Hijri (Umm al-Qura) and is turned into
  the Gregorian day. The expiry day is the latest date on the card (birth and issue days come before it).
* Number: a licence and an Iqama / ID carry the holder's 10-digit ID number (starting with 1 for a citizen, 2 for a resident); the
  registration carries its 8- or 9-digit serial number (رقم التسلسل). When the number cannot be told, none is offered.
No database here.
"""
from __future__ import annotations

import re
from datetime import date

from hijridate import Hijri

KINDS = ('licence', 'iqama', 'registration')
_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹', '01234567890123456789')
_SEP = r'[/\-.\s]{1,3}'
_YMD = re.compile(rf'(?<!\d)(1[3-5]\d\d|20\d\d){_SEP}(\d{{1,2}}){_SEP}(\d{{1,2}})(?!\d)')
_DMY = re.compile(rf'(?<!\d)(\d{{1,2}}){_SEP}(\d{{1,2}}){_SEP}(1[3-5]\d\d|20\d\d)(?!\d)')
_ID = re.compile(r'(?<!\d)([12]\d{9})(?!\d)')
_SERIAL = re.compile(r'(?<!\d)(\d{8,9})(?!\d)')


_MARKS = dict.fromkeys(map(ord, '\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u061c\u0640'), None)
_YEAR_FIRST = re.compile(r'(?<!\d)0(4\d\d)(?=\s{0,2}[/\-.])')     # ٠٤٤٩/٠٧/٢٢: a Hijri year whose ١ was read as ٠
_YEAR_LAST = re.compile(r'(?<=[/\-.])(\s{0,2})0(4\d\d)(?!\d)')


def normalise(text: str) -> str:
    clean = (text or '').translate(_DIGITS).translate(_MARKS).replace('\u060d', '/').replace('\\', '/')
    return _YEAR_LAST.sub(r'\g<1>1\2', _YEAR_FIRST.sub(r'1\1', clean))


def _day(year: int, month: int, day_: int) -> date | None:
    try:
        if 1400 <= year <= 1500:
            return Hijri(year, month, day_).to_gregorian()
        if 2000 <= year <= 2099:
            return date(year, month, day_)
    except (ValueError, OverflowError):
        return None
    return None


def dates_in(text: str) -> list[date]:
    """Every date the text holds, as Gregorian days, in order of appearance, without repeats."""
    clean = normalise(text)
    found: list[tuple[int, date]] = []
    for m in _YMD.finditer(clean):
        d = _day(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            found.append((m.start(), d))
    for m in _DMY.finditer(clean):
        d = _day(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if d:
            found.append((m.start(), d))
    out: list[date] = []
    for _, d in sorted(found, key=lambda x: x[0]):
        if d not in out:
            out.append(d)
    return out


def number_in(text: str, kind: str) -> str | None:
    clean = normalise(text)
    if kind in ('licence', 'iqama'):
        ids = list(dict.fromkeys(_ID.findall(clean)))
        return ids[0] if len(ids) == 1 else (max(ids, key=clean.count) if ids else None)
    if kind == 'registration':
        # the serial only from next to its label (الرقم التسلسلي): the card holds other long numbers (the owner's ID)
        lines = clean.split('\n')
        near = '\n'.join('\n'.join(lines[max(0, i - 1):i + 2]) for i, line in enumerate(lines) if 'تسلسل' in line)
        serials = [s for s in dict.fromkeys(_SERIAL.findall(near)) if not _ID.fullmatch(s)]
        return serials[0] if len(serials) == 1 else None
    return None


def read(text: str, kind: str, today: date) -> dict:
    """{'number', 'expires_on' (yyyy-mm-dd), 'dates' (all found)} from the text of one card. An expiry day more than 15 years ahead
    or before 2000 is not offered (the same bounds as a typed day)."""
    days = [d for d in dates_in(text) if date(2000, 1, 1) <= d <= today.replace(year=today.year + 15)]
    expiry = max(days) if days else None
    return {'number': number_in(text, kind), 'expires_on': expiry.isoformat() if expiry else None,
            'dates': [d.isoformat() for d in days]}


# ---- The check (the owner, 18 December 2026) ---------------------------------------------------------------------------------------
# A scanned card is saved only when it is the driver's own: the Iqama / ID and the licence carry his ID number (the one he signs in
# with, driver_metadata.id_number), the registration carries his vehicle's plate. Otherwise it is refused ("This is not your Iqama /
# ID"). The expiry day is taken only from next to its label (تاريخ الانتهاء, EXP): a card without one (the older Iqama and
# registration cards) gives none, so the issue day is never taken for it.
EXPIRY_WORDS = re.compile(r'نتهاء|التهاء|نتقاء|انتها|ينتهي|تنتهي|EXP|Expir', re.IGNORECASE)
# Saudi plate letters, Arabic to the Latin letters printed beside them
PLATE_LETTERS = {'ا': 'A', 'أ': 'A', 'إ': 'A', 'ب': 'B', 'ح': 'J', 'د': 'D', 'ر': 'R', 'س': 'S', 'ص': 'X', 'ط': 'T', 'ع': 'E', 'ق': 'G',
                 'ك': 'K', 'ل': 'L', 'م': 'Z', 'ن': 'N', 'ه': 'H', 'هـ': 'H', 'و': 'U', 'ى': 'V', 'ي': 'V'}
_LATIN_PLATE = re.compile(r'(?<![A-Z0-9])(\d{1,4})\s{0,3}([A-Z])\s{0,3}([A-Z])\s{0,3}([A-Z])?(?![A-Z0-9])')


def _distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def digit_runs(text: str) -> list[str]:
    """Runs of 8 to 11 digits, also when the card prints them in two groups ("20734 15800")."""
    clean = normalise(text)
    runs = re.findall(r'(?<!\d)\d{8,11}(?!\d)', clean)
    runs += [a + b for a, b in re.findall(r'(?<!\d)(\d{4,6}) (\d{4,6})(?!\d)', clean) if 8 <= len(a + b) <= 11]
    return list(dict.fromkeys(runs))


def id_verdict(text: str, own_id: str) -> str:
    """'ok' (his number is on the card, read with at most 2 digits wrong or missing), 'other' (a clear ID number that is far from
    his), 'unread'."""
    own = re.sub(r'\D', '', normalise(own_id or ''))
    runs = digit_runs(text)
    if own and any(abs(len(r) - len(own)) <= 1 and _distance(r, own) <= 2 for r in runs):
        return 'ok'
    if own and any(_ID.fullmatch(r) and _distance(r, own) >= 4 for r in runs):
        return 'other'
    return 'unread'


def plate_parts(plate: str) -> tuple[str, str]:
    """('6200', 'AXR') from a plate as kept ('6200 AXR', '6200AXR', 'أ ص ر ٦٢٠٠'): its digits and its Latin letters."""
    text = normalise(plate or '').upper()
    digits = ''.join(c for c in text if c.isdigit())
    letters = ''.join(PLATE_LETTERS.get(c, c) for c in text if c.isalpha())
    return digits, letters


def plate_verdict(text: str, own_plate: str) -> str:
    """'ok' when the card shows his vehicle's plate (the letters in either order: the card prints them as the plate reads), 'other'
    when it shows another plate, 'unread'."""
    digits, letters = plate_parts(own_plate)
    # the owner, 18 December 2026: only the plate in English (Latin letters and digits) on the card counts, the Arabic is not looked
    # at; spaces do not matter. Each line keeps only A-Z and 0-9, and his plate is looked for in it (letters before or after the
    # digits, in either order).
    if digits and letters:
        wanted = {digits + letters, digits + letters[::-1], letters + digits, letters[::-1] + digits}
        for line in text.upper().split('\n'):
            compact = ''.join(c for c in line if ('A' <= c <= 'Z') or ('0' <= c <= '9'))
            if any(w in compact for w in wanted):
                return 'ok'
    seen = []
    for m in _LATIN_PLATE.finditer(text.upper()):   # English only: Arabic digits are not turned into digits here
        seen.append((m.group(1), ''.join(g for g in m.groups()[1:] if g)))
    for d, l in seen:
        if d == digits and (l == letters or l == letters[::-1] or sorted(l) == sorted(letters)):
            return 'ok'
    if any(d != digits or sorted(l) != sorted(letters) for d, l in seen if len(l) >= 2):
        return 'other'
    return 'unread'


def expiry_in(text: str, today: date) -> str | None:
    """The day next to an expiry label: on its line, else on the line before or after; the latest of them. Without one (the label
    misread), the latest day still to come: a card's issue day and its holder's birthday are never in the future (the owner, 18
    December 2026: an expiry in Hijri or Gregorian, Arabic or English digits, must be read)."""
    lines = normalise(text).split('\n')
    found: list[date] = []
    for i, line in enumerate(lines):
        if not EXPIRY_WORDS.search(line):
            continue
        near = dates_in(line)
        if not near:
            near = dates_in('\n'.join(lines[max(0, i - 1):i + 2]))
        found += near
    found = [d for d in found if date(2000, 1, 1) <= d <= today.replace(year=today.year + 15)]
    if not found:
        found = [d for d in dates_in('\n'.join(lines)) if today < d <= today.replace(year=today.year + 15)]
    return max(found).isoformat() if found else None


def check(text: str, kind: str, today: date, *, own_id: str = '', own_plate: str = '') -> dict:
    """What a scanned card gives: {'verdict': 'ok' | 'other' | 'unread' | 'unchecked', 'number', 'expires_on'}."""
    if kind in ('licence', 'iqama'):
        verdict = id_verdict(text, own_id) if own_id else 'unchecked'
        number = re.sub(r'\D', '', normalise(own_id)) if verdict == 'ok' else number_in(text, kind)
    elif kind == 'registration':
        verdict = plate_verdict(text, own_plate) if own_plate else 'unchecked'
        number = number_in(text, kind)
    else:
        return {'verdict': 'unread', 'number': None, 'expires_on': None}
    return {'verdict': verdict, 'number': number, 'expires_on': expiry_in(text, today)}
