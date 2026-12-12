"""Is the driver in the right vehicle (app/vehicle_check_logic.py)."""
from datetime import datetime, timedelta, timezone

from app import vehicle_check_logic as v

T0 = datetime(2026, 12, 13, 5, 0, tzinfo=timezone.utc)
YARD = (24.7136, 46.6753, 8.0)
NEAR = (24.7160, 46.6760, 10.0)        # about 270 m away
FAR = (24.7400, 46.7000, 10.0)         # about 3.8 km away


def trip(id_, driver, vehicle, start_min, length_min=None, passenger=False):
    start = T0 + timedelta(minutes=start_min)
    return {'id': id_, 'driver_id': driver, 'vehicle_id': vehicle, 'started_at': start,
            'ended_at': None if length_min is None else start + timedelta(minutes=length_min), 'is_passenger': passenger}


def run(trips, first, last, since_min=-10_000, now_min=3000):
    return v.checks(trips, first, last, T0 + timedelta(minutes=since_min), T0 + timedelta(minutes=now_min))


def test_distance():
    assert 260 < v.distance_m(YARD, NEAR) < 290 and 3600 < v.distance_m(YARD, FAR) < 4000 and v.distance_m(YARD, YARD) == 0


def test_a_trip_that_starts_where_the_vehicle_was_parked_is_fine():
    trips = [trip(1, 10, 100, 0, 60), trip(2, 20, 100, 120, 30)]
    assert run(trips, {1: YARD, 2: NEAR}, {1: YARD, 2: NEAR}) == []


def test_a_trip_that_starts_far_from_the_vehicle_is_flagged():
    trips = [trip(1, 10, 100, 0, 60), trip(2, 20, 100, 120, 30)]
    found = run(trips, {1: NEAR, 2: FAR}, {1: YARD, 2: FAR})
    assert len(found) == 1 and found[0]['kind'] == 'far_start' and found[0]['trip_id'] == 2
    assert 3600 < found[0]['distance_m'] < 4000 and found[0]['previous_trip_id'] == 1 and found[0]['previous_driver_id'] == 10


def test_what_is_not_judged():
    trips = [trip(1, 10, 100, 0, 60), trip(2, 20, 100, 120, 30)]
    assert run(trips, {2: (*FAR[:2], 120.0)}, {1: YARD}) == []                      # a vague first point
    assert run(trips, {2: FAR}, {}) == []                                           # nothing known of where it was parked
    old = [trip(1, 10, 100, 0, 60), trip(2, 20, 100, 60 + 8 * 1440, 30)]
    assert run(old, {2: FAR}, {1: YARD}) == []                                      # parked more than a week before
    passenger = [trip(1, 10, 100, 0, 60), trip(2, 20, 100, 120, 30, passenger=True)]
    assert run(passenger, {2: FAR}, {1: YARD}) == []                                # a passenger trip
    assert run(trips, {2: FAR}, {1: YARD}, since_min=200) == []                     # before the period shown


def test_two_phones_on_one_vehicle_are_flagged_once():
    trips = [trip(1, 10, 100, 0, 60), trip(2, 20, 100, 30, 60), trip(3, 10, 100, 200, 3), trip(4, 30, 100, 201, 3)]
    found = run(trips, {}, {})
    assert [(c['kind'], c['trip_id'], c['other_trip_id'], c['overlap_min']) for c in found] == [('two_phones', 2, 1, 30)]   # 2 min shared is not enough
    same_driver = [trip(1, 10, 100, 0, 60), trip(2, 10, 100, 30, 60)]
    assert run(same_driver, {}, {}) == []
    running = [trip(1, 10, 100, 0), trip(2, 20, 100, 100)]
    assert [c['trip_id'] for c in run(running, {}, {}, now_min=200)] == [2]


def test_reviews():
    assert v.review_problem('fine', '') is None and v.review_problem('investigate', 'Called him') is None
    assert v.review_problem('maybe', '') and v.review_problem('fine', 'x' * 201)
