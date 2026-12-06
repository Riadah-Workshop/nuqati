"""The server's rule for harsh braking, acceleration and cornering (app/harsh_events.py). No database."""
import math

from app import harsh_events as he
from app.harsh_events import Point


def speeds(kmh, step=1.0, accuracy=5.0, start=1000.0):
    return [Point(start + i * step, v, accuracy) for i, v in enumerate(kmh)]


# ---- the window ----

def test_steady_braking_over_two_seconds_is_measured():
    value = he.speed_change_ms2(speeds([60, 60, 49, 38]))
    assert math.isclose(value, -(22 / 3.6) / 2, rel_tol=1e-9)        # 3.06 m/s2


def test_one_wrong_reading_is_not_braking_or_acceleration():
    # a spike of 22 km/h in one reading: 6.1 m/s2 for the old one-pair rule
    assert he.speed_change_ms2(speeds([50, 50, 72])) is None
    assert he.speed_change_ms2(speeds([50, 50, 28])) is None
    # and the reading after it, back to normal, is a reversal inside the window
    assert he.speed_change_ms2(speeds([50, 50, 72, 50])) is None


def test_a_hard_stop_with_a_sharp_start_is_caught_one_reading_later():
    assert he.speed_change_ms2(speeds([60, 57, 40])) is None            # 85 % in one step
    assert he.speed_change_ms2(speeds([60, 57, 40, 30])) < -3            # 17 then 10: braking that goes on


def test_two_second_points_are_one_step_and_are_measured_as_they_were():
    value = he.speed_change_ms2(speeds([60, 38], step=2.0))
    assert math.isclose(value, -(22 / 3.6) / 2, rel_tol=1e-9)


def test_no_window_when_points_are_too_close_or_too_far_apart():
    assert he.speed_change_ms2(speeds([60, 38], step=1.0)) is None
    assert he.speed_change_ms2(speeds([60, 38], step=5.0)) is None
    assert he.speed_change_ms2(speeds([60])) is None and he.speed_change_ms2([]) is None


def test_crawling_and_poor_fixes_are_not_judged():
    assert he.speed_change_ms2(speeds([14, 7, 0])) is None               # below 15 km/h at both ends
    assert he.speed_change_ms2(speeds([30, 15, 0])) < -3                 # a stop from 30 is judged
    assert he.speed_change_ms2(speeds([60, 49, 38], accuracy=30.0)) is None
    assert he.speed_change_ms2([Point(0, 60, None), Point(1, 49, 5), Point(2, 38, 5)]) is None


def test_small_noise_against_the_change_is_allowed():
    # 60 -> 61 (+0.28 m/s, noise) -> 45 -> 36: the window starts at 61
    assert he.speed_change_ms2(speeds([60, 61, 45, 36])) < -3


def test_the_course_window_goes_the_short_way_round():
    change, seconds = he.window_change([(0, 350.0), (1, 20.0), (2, 50.0)], angular=True)
    assert math.isclose(change, 60.0) and seconds == 2
    assert he.window_change([(0, 0.0), (1, 0.0), (2, 60.0)], angular=True) is None     # one jump of the course


# ---- a phone's event against the trip's points ----

def test_a_phone_event_stands_when_the_points_show_it():
    points = speeds([60, 60, 49, 38, 36], start=0.0)
    stands, measured = he.phone_event_stands(points, 3.0, 'harsh_braking', 3.0)
    assert stands and measured >= 3.0


def test_a_phone_event_from_one_jump_is_refused():
    points = speeds([50, 50, 28, 50, 50], start=0.0)
    stands, measured = he.phone_event_stands(points, 2.0, 'harsh_braking', 3.0)
    assert not stands and measured == 0.0


def test_a_phone_event_in_the_wrong_direction_or_far_from_any_point_is_refused():
    points = speeds([60, 60, 49, 38, 36], start=0.0)
    assert not he.phone_event_stands(points, 3.0, 'harsh_acceleration', 3.0)[0]
    assert not he.phone_event_stands(points, 30.0, 'harsh_braking', 3.0)[0]
    assert not he.phone_event_stands([], 3.0, 'harsh_braking', 3.0)[0]


def test_a_phone_event_keeps_a_tolerance_for_thinned_points():
    # the iPhone judged 1 s points; the server has every second one and measures a little less
    points = speeds([60, 41], step=2.0, start=0.0)                       # 2.64 m/s2
    assert he.phone_event_stands(points, 2.0, 'harsh_braking', 3.0)[0]   # at least 2.4
    points = speeds([60, 45], step=2.0, start=0.0)                       # 2.08 m/s2
    assert not he.phone_event_stands(points, 2.0, 'harsh_braking', 3.0)[0]


# ---- cornering ----

def at(metres_north, metres_east, t, speed, accuracy=5.0):
    return Point(t, speed, accuracy, 24.7 + metres_north / 111320.0, 46.7 + metres_east / (111320.0 * math.cos(math.radians(24.7))))


def test_a_sharp_turn_is_measured():
    # north for 20 m, then east for 20 m, a point every 2 s at 36 km/h: 90 degrees over 2 s = 45 deg/s, 7.9 m/s2
    value = he.corner_ms2(at(0, 0, 0, 36), at(20, 0, 2, 36), at(20, 20, 4, 36), 25)
    assert math.isclose(value, 10 * math.radians(45), rel_tol=0.02)


def test_a_bend_is_not_a_turn_whatever_the_speed():
    # 20 degrees over 2 s = 10 deg/s at 120 km/h would be 5.8 m/s2 by speed alone
    east = 40 * math.sin(math.radians(20)); north = 40 + 40 * math.cos(math.radians(20))
    assert he.corner_ms2(at(0, 0, 0, 120), at(40, 0, 2, 120), at(north, east, 4, 120), 25) is None


def test_short_legs_and_poor_fixes_give_no_heading():
    assert he.corner_ms2(at(0, 0, 0, 30), at(9, 0, 1, 30), at(9, 9, 2, 30), 25) is None                      # 9 m legs (the old rule took 8 m)
    assert he.corner_ms2(at(0, 0, 0, 36, 12), at(20, 0, 2, 36, 12), at(20, 20, 4, 36, 12), 25) is None       # 20 m legs, 12 m accuracy: needs 24 m
    assert he.corner_ms2(at(0, 0, 0, 36, 30), at(40, 0, 2, 36), at(40, 40, 4, 36), 25) is None


def test_below_the_minimum_speed_or_with_a_long_gap_nothing_is_judged():
    assert he.corner_ms2(at(0, 0, 0, 20), at(20, 0, 2, 20), at(20, 20, 4, 20), 25) is None
    assert he.corner_ms2(at(0, 0, 0, 36), at(20, 0, 2, 36), at(20, 20, 12, 36), 25) is None
