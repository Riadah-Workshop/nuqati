"""Passenger accounts: the rules that need no database (app/rider_rules.py)."""
from datetime import datetime, timedelta, timezone

from app import rider_rules as r

T = datetime(2026, 12, 6, 7, 0, tzinfo=timezone.utc)


def test_kind_is_driver_or_passenger_and_nothing_else():
    assert r.clean_kind('driver') == 'driver' and r.clean_kind(' Passenger ') == 'passenger'
    assert r.clean_kind('admin') == '' and r.clean_kind(None) == '' and r.clean_kind('') == ''


def test_a_code_has_six_characters_that_cannot_be_misread():
    picks = iter('AB2C3D')
    assert r.new_code(lambda alphabet: next(picks)) == 'AB2C3D'
    assert not set('01OI') & set(r.CODE_ALPHABET)


def test_the_code_is_read_from_the_sticker_or_from_typing():
    assert r.clean_code('NUQATI-BUS:AB2C3D') == 'AB2C3D'
    assert r.clean_code(' ab2 c3d ') == 'AB2C3D' and r.clean_code('ab2-c3d') == 'AB2C3D'
    assert r.clean_code(r.qr_text('ZZ9999')) == 'ZZ9999'
    for bad in ('', 'AB2C3', 'AB2C3D7', 'AB0C3D', 'https://example.com', 'NUQATI-BUS:', None):
        assert r.clean_code(bad) == '', bad


def test_on_board_until_checked_out_or_sixteen_hours():
    assert r.is_open(T, None, T + timedelta(hours=15, minutes=59))
    assert not r.is_open(T, None, T + timedelta(hours=16, minutes=1))
    assert not r.is_open(T, T + timedelta(minutes=30), T + timedelta(minutes=31))
    assert r.state(T, None, T + timedelta(hours=1)) == 'on_board'
    assert r.state(T, T + timedelta(hours=1), T + timedelta(hours=2)) == 'done'
    assert r.state(T, None, T + timedelta(hours=17)) == 'no_check_out'


def test_arrived_safely_only_after_a_check_out_once_and_within_three_hours():
    out = T + timedelta(minutes=40)
    assert r.may_confirm_arrival(out, None, out + timedelta(minutes=5))
    assert r.may_confirm_arrival(out, None, out + timedelta(hours=3))
    assert not r.may_confirm_arrival(out, None, out + timedelta(hours=3, minutes=1))
    assert not r.may_confirm_arrival(None, None, out), 'still on the bus'
    assert not r.may_confirm_arrival(out, out + timedelta(minutes=2), out + timedelta(minutes=5)), 'already confirmed'


def test_minutes_on_board_and_naive_times():
    assert r.minutes_on_board(T, T + timedelta(minutes=47, seconds=20)) == 47
    assert r.minutes_on_board(T, None) is None
    assert r.is_open(T.replace(tzinfo=None), None, T + timedelta(hours=1)), 'a time without a zone is read as UTC'


def test_a_month_is_its_first_instant_to_the_next_months():
    assert r.month_range('2026-12') == (datetime(2026, 12, 1, tzinfo=timezone.utc), datetime(2027, 1, 1, tzinfo=timezone.utc))
    assert r.month_range('2026-02')[1] == datetime(2026, 3, 1, tzinfo=timezone.utc)
    for bad in ('2026', '2026-13', 'december', '', None):
        assert r.month_range(bad) is None, bad
