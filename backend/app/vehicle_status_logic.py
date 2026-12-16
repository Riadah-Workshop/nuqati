"""Vehicle status (December 2026, approved by the owner): every vehicle has one status, and only an Active vehicle can have a driver.

* active       in service; the only status that can have a driver
* parked       available, not in use; giving it a driver asks "Make it Active?" (a driver receiving it in the app makes it Active)
* in_workshop  at the workshop
* accident     after an accident; needs the date and a short note
* inactive     out of service

Changing an Active vehicle with a driver to another status removes the driver, after the manager confirms; the driver is told by a
push message. Every change is kept (vehicle_status_events) with who made it, when, and the note. Driving a vehicle that is not
Active is still recorded (safety first) and noted for the managers. Leading products do the same: Fleetio's statuses Active,
Inactive, In Shop, Out of Service with a status history; Motive's out-of-service marking with its downtime history.
No database here: tested in test_vehicle_status_logic.py.
"""
from __future__ import annotations

from datetime import date

STATUSES = ('active', 'parked', 'in_workshop', 'accident', 'inactive')
DEFAULT = 'active'
NAMES = {
    'active': ('Active', 'نشطة'),
    'parked': ('Parked', 'متوقفة'),
    'in_workshop': ('In workshop', 'في الورشة'),
    'accident': ('Accident', 'حادث'),
    'inactive': ('Inactive', 'خارج الخدمة'),
}
NOTE_MAX = 500
ACCIDENT_NOTE_MIN = 3
ACCIDENT_DAYS_BACK = 365


def name(status: str, lang: str = 'en') -> str:
    pair = NAMES.get(status, (status, status))
    return pair[1] if lang == 'ar' else pair[0]


def can_have_driver(status: str | None) -> bool:
    return (status or DEFAULT) == 'active'


def clean_note(note: str | None) -> str | None:
    text = ' '.join((note or '').split())
    return text[:NOTE_MAX] or None


def change_problem(current: str, new: str, note: str | None, accident_on: date | None, today: date) -> str | None:
    """Why a change cannot be made, or None."""
    if new not in STATUSES:
        return 'Status must be one of: ' + ', '.join(STATUSES)
    if new == current:
        return f'The vehicle is already {name(new)}'
    if note is not None and len(' '.join(note.split())) > NOTE_MAX:
        return f'The note can be at most {NOTE_MAX} characters'
    if new == 'accident':
        if accident_on is None:
            return 'An accident needs its date'
        if accident_on > today:
            return 'The accident date cannot be in the future'
        if (today - accident_on).days > ACCIDENT_DAYS_BACK:
            return 'The accident date is more than a year ago'
        if len(clean_note(note) or '') < ACCIDENT_NOTE_MIN:
            return 'An accident needs a short note'
    elif accident_on is not None:
        return 'Only an accident has a date'
    return None


def refusal(plate: str, status: str | None) -> str:
    """The answer when a driver is given a vehicle that is not Active: "RUH 1237 is In workshop"."""
    if (status or DEFAULT) == 'parked':
        return f'{plate} is Parked. Make it Active to give it a driver.'
    return f'{plate} is {name(status or DEFAULT)}. Only an Active vehicle can have a driver.'
