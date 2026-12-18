"""Scan a document to fill its number and expiry day (the owner, 18 December 2026): the driving licence, the Iqama / ID and the vehicle
registration (Istimara). The driver photographs the card; the server reads its text (features/document_scan.py, Tesseract, Arabic
and English) and these rules pick the number and the expiry day out of it. Nothing is saved until the driver checks and confirms.

Rules, kept simple because the text read from a photo is never perfect:

* Arabic-Indic digits (٠١٢٣…, ۰۱۲۳…) count as digits.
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


def normalise(text: str) -> str:
    return (text or '').translate(_DIGITS)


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
        serials = [s for s in dict.fromkeys(_SERIAL.findall(clean)) if not _ID.fullmatch(s)]
        return serials[0] if len(serials) == 1 else None
    return None


def read(text: str, kind: str, today: date) -> dict:
    """{'number', 'expires_on' (yyyy-mm-dd), 'dates' (all found)} from the text of one card. An expiry day more than 15 years ahead
    or before 2000 is not offered (the same bounds as a typed day)."""
    days = [d for d in dates_in(text) if date(2000, 1, 1) <= d <= today.replace(year=today.year + 15)]
    expiry = max(days) if days else None
    return {'number': number_in(text, kind), 'expires_on': expiry.isoformat() if expiry else None,
            'dates': [d.isoformat() for d in days]}
