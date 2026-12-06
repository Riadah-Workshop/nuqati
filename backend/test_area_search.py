"""Which trips passed through a place (app/area_search.py). No database."""
from datetime import datetime, timedelta, timezone

from app import area_search as a

T0 = datetime(2026, 12, 6, 8, 0, tzinfo=timezone.utc)


def at(seconds):
    return T0 + timedelta(seconds=seconds)


def north(metres):
    return 24.7 + metres / 111195.0


def test_distance_and_the_square_around_the_circle():
    assert abs(a.distance_m(24, 46, 25, 46) - 111195) < 100
    south, n, west, east = a.bounding_box(24.7, 46.7, 500)
    assert abs(a.distance_m(south, 46.7, 24.7, 46.7) - 500) < 1 and abs(a.distance_m(24.7, east, 24.7, 46.7) - 500) < 1
    assert south < 24.7 < n and west < 46.7 < east


def test_a_trip_driving_through_is_one_visit_with_its_first_and_last_point_inside():
    rows = [(7, north(m), 46.7, at(i * 10), 60 + i) for i, m in enumerate([-900, -400, -100, 150, 380, 800])]
    found = a.visits(rows, 24.7, 46.7, 500)
    assert len(found) == 1
    v = found[0]
    assert (v['trip_id'], v['entered_at'], v['left_at'], v['points'], v['max_speed_kmh']) == (7, at(10), at(40), 4, 64)
    assert abs(v['nearest_m'] - 100) < 1


def test_leaving_for_long_and_coming_back_is_two_visits_a_short_gap_is_not():
    rows = [(7, north(0), 46.7, at(0), 20), (7, north(10), 46.7, at(200), 20), (7, north(0), 46.7, at(900), 20)]
    found = a.visits(rows, 24.7, 46.7, 100)
    assert [(v['entered_at'], v['left_at'], v['points']) for v in found] == [(at(0), at(200), 2), (at(900), at(900), 1)]


def test_trips_are_kept_apart_and_put_in_order_of_arrival_and_points_outside_are_ignored():
    rows = [(9, north(0), 46.7, at(500), None), (7, north(20), 46.7, at(100), 30), (7, north(5000), 46.7, at(110), 90), (8, None, None, at(50), 10)]
    found = a.visits(rows, 24.7, 46.7, 100)
    assert [v['trip_id'] for v in found] == [7, 9]
    assert found[0]['max_speed_kmh'] == 30 and found[1]['max_speed_kmh'] is None
    assert a.visits([], 24.7, 46.7, 100) == []
