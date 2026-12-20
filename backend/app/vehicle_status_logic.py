"""Vehicle status (December 2026, approved by the owner; made automatic on 20 December 2026): every vehicle has one status.

* active       set by itself: a driver is linked
* parked       set by itself: no driver is linked
* in_workshop  chosen by the company admin: at the workshop (no driver)
* accident     chosen by the company admin: after an accident; needs the date and a short note (no driver)

Active and Parked follow the driver link everywhere it changes (a trigger on vehicles, migration 0045); In workshop and Accident stay
until the company admin puts the vehicle back in service, when it is Active or Parked again by its driver link. "Inactive" was removed.

Changing an Active vehicle with a driver to another status removes the driver, after the manager confirms; the driver is told by a
push message. Every change is kept (vehicle_status_events) with who made it, when, and the note. Driving a vehicle that is not
Active is still recorded (safety first) and noted for the managers. Leading products do the same: Fleetio's statuses Active,
Inactive, In Shop, Out of Service with a status history; Motive's out-of-service marking with its downtime history.
No database here: tested in test_vehicle_status_logic.py.
"""
from __future__ import annotations

from datetime import date

STATUSES = ('active', 'parked', 'in_workshop', 'accident')
AUTOMATIC = ('active', 'parked')            # follow the driver link
CHOSEN = ('in_workshop', 'accident')        # only the company admin sets them
BACK_IN_SERVICE = 'in_service'              # what the company admin sends to leave In workshop or Accident
DEFAULT = 'active'
NAMES = {
    'active': ('Active', 'نشطة'),
    'parked': ('Parked', 'متوقفة'),
    'in_workshop': ('In workshop', 'في الورشة'),
    'accident': ('Accident', 'حادث'),
    'inactive': ('Inactive', 'خارج الخدمة'),    # history before 20 December 2026 only
}
NOTE_MAX = 500
ACCIDENT_NOTE_MIN = 3
ACCIDENT_DAYS_BACK = 365


def name(status: str, lang: str = 'en') -> str:
    pair = NAMES.get(status, (status, status))
    return pair[1] if lang == 'ar' else pair[0]


def can_have_driver(status: str | None) -> bool:
    """A vehicle in the workshop or after an accident has no driver; any other gets one (and becomes Active by itself)."""
    return (status or DEFAULT) not in CHOSEN


def automatic(driver_id) -> str:
    return 'active' if driver_id is not None else 'parked'


def clean_note(note: str | None) -> str | None:
    text = ' '.join((note or '').split())
    return text[:NOTE_MAX] or None


def change_problem(current: str, new: str, note: str | None, accident_on: date | None, today: date) -> str | None:
    """Why a change cannot be made, or None. Only In workshop, Accident and back in service can be chosen."""
    if new == BACK_IN_SERVICE:
        return None if current in CHOSEN else 'The vehicle is already in service'
    if new not in CHOSEN:
        return 'Choose In workshop or Accident; Active and Parked follow the driver link by themselves'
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
    """The answer when a driver is given a vehicle in the workshop or after an accident: "RUH 1237 is In workshop"."""
    return f'{plate} is {name(status or DEFAULT)}. Put it back in service to give it a driver.'
