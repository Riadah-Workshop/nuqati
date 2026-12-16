"""Vehicle status rules (app/vehicle_status_logic.py)."""
from datetime import date

from app import vehicle_status_logic as s

TODAY = date(2026, 12, 16)


def test_five_statuses_and_only_active_has_a_driver():
    assert s.STATUSES == ('active', 'parked', 'in_workshop', 'accident', 'inactive') and s.DEFAULT == 'active'
    assert [s.can_have_driver(x) for x in s.STATUSES] == [True, False, False, False, False]
    assert s.can_have_driver(None), "a vehicle saved before statuses is Active"
    assert s.name('in_workshop') == 'In workshop' and s.name('accident', 'ar') == 'حادث'


def test_what_a_change_needs():
    assert s.change_problem('active', 'in_workshop', None, None, TODAY) is None
    assert s.change_problem('active', 'active', None, None, TODAY) == 'The vehicle is already Active'
    assert 'one of' in s.change_problem('active', 'sold', None, None, TODAY)
    assert s.change_problem('active', 'accident', 'Rear bumper hit', date(2026, 12, 15), TODAY) is None
    assert s.change_problem('active', 'accident', 'Rear bumper hit', None, TODAY) == 'An accident needs its date'
    assert s.change_problem('active', 'accident', '  ', date(2026, 12, 15), TODAY) == 'An accident needs a short note'
    assert s.change_problem('active', 'accident', 'x' * 10, date(2026, 12, 17), TODAY) == 'The accident date cannot be in the future'
    assert 'more than a year' in s.change_problem('active', 'accident', 'x' * 10, date(2025, 12, 1), TODAY)
    assert s.change_problem('active', 'parked', None, date(2026, 12, 15), TODAY) == 'Only an accident has a date'
    assert 'at most' in s.change_problem('active', 'parked', 'x' * 501, None, TODAY)
    assert s.clean_note('  two   words ') == 'two words' and s.clean_note('') is None


def test_the_refusal_names_the_plate_and_the_status():
    assert s.refusal('RUH 1237', 'in_workshop') == 'RUH 1237 is In workshop. Only an Active vehicle can have a driver.'
    assert s.refusal('RUH 1237', 'parked') == 'RUH 1237 is Parked. Make it Active to give it a driver.'
