"""Vehicle status rules (app/vehicle_status_logic.py)."""
from datetime import date

from app import vehicle_status_logic as s

TODAY = date(2026, 12, 16)


def test_four_statuses_active_and_parked_by_themselves():
    # 20 December 2026, the owner: Active with a driver, Parked without (by themselves); In workshop and Accident chosen; Inactive removed
    assert s.STATUSES == ('active', 'parked', 'in_workshop', 'accident') and s.DEFAULT == 'active'
    assert s.AUTOMATIC == ('active', 'parked') and s.CHOSEN == ('in_workshop', 'accident')
    assert [s.can_have_driver(x) for x in s.STATUSES] == [True, True, False, False]
    assert s.can_have_driver(None), "a vehicle saved before statuses can have a driver"
    assert s.automatic(7) == 'active' and s.automatic(None) == 'parked'
    assert s.name('in_workshop') == 'In workshop' and s.name('accident', 'ar') == 'حادث' and s.name('inactive') == 'Inactive'


def test_what_a_change_needs():
    assert s.change_problem('active', 'in_workshop', None, None, TODAY) is None
    assert 'by themselves' in s.change_problem('active', 'active', None, None, TODAY)
    assert 'by themselves' in s.change_problem('active', 'parked', None, None, TODAY)
    assert 'by themselves' in s.change_problem('active', 'sold', None, None, TODAY)
    assert s.change_problem('in_workshop', 'in_workshop', None, None, TODAY) == 'The vehicle is already In workshop'
    assert s.change_problem('in_workshop', 'in_service', None, None, TODAY) is None
    assert s.change_problem('parked', 'in_service', None, None, TODAY) == 'The vehicle is already in service'
    assert s.change_problem('active', 'accident', 'Rear bumper hit', date(2026, 12, 15), TODAY) is None
    assert s.change_problem('active', 'accident', 'Rear bumper hit', None, TODAY) == 'An accident needs its date'
    assert s.change_problem('active', 'accident', '  ', date(2026, 12, 15), TODAY) == 'An accident needs a short note'
    assert s.change_problem('active', 'accident', 'x' * 10, date(2026, 12, 17), TODAY) == 'The accident date cannot be in the future'
    assert 'more than a year' in s.change_problem('active', 'accident', 'x' * 10, date(2025, 12, 1), TODAY)
    assert s.change_problem('active', 'in_workshop', None, date(2026, 12, 15), TODAY) == 'Only an accident has a date'
    assert 'at most' in s.change_problem('active', 'in_workshop', 'x' * 501, None, TODAY)
    assert s.clean_note('  two   words ') == 'two words' and s.clean_note('') is None


def test_the_refusal_names_the_plate_and_the_status():
    assert s.refusal('RUH 1237', 'in_workshop') == 'RUH 1237 is In workshop. Put it back in service to give it a driver.'
    assert s.refusal('RUH 1237', 'accident') == 'RUH 1237 is Accident. Put it back in service to give it a driver.'
