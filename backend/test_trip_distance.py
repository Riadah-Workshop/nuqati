"""How the server turns GPS samples into trip kilometres (app/trip_distance.py): measured from the last counted point, so slow
traffic counts the same at one sample a second (iPhone) and one every two seconds (Android), while a parked phone adds nothing.
No database needed. The endpoint itself is checked on PostgreSQL in test_class_thresholds_postgres.py."""
import math
import random

from app import trip_distance as td
from app.trip_distance import Point

LAT, LON = 24.7136, 46.6753
M_PER_DEG_LAT = 111320.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT))


def at(north_m, east_m=0.0, *, t, speed_kmh, acc=5.0):
    return Point(LAT + north_m / M_PER_DEG_LAT, LON + east_m / M_PER_DEG_LON, acc, speed_kmh, float(t))


def old_rule(points):
    """The rule before this change (previous sample, 5 m minimum), kept here to show the difference."""
    total, prev = 0.0, None
    for p in points:
        if prev is not None and prev.accuracy_m <= 30 and p.accuracy_m <= 30:
            el, m = p.seconds - prev.seconds, td.metres(prev, p)
            if el > 0 and 5 <= m <= min(80 * el, 1000) and m / el <= max(12.0, p.speed_kmh / 3.6 + 8.0):
                total += m
        prev = p
    return total


def creep(kmh, every_s, seconds):
    v = kmh / 3.6
    return [at(v * t, t=t, speed_kmh=kmh) for t in range(0, seconds + 1, every_s)]


def test_slow_traffic_counts_at_both_sampling_rates():
    for every in (1, 2):                                   # iPhone about 1 Hz, Android every 2 s
        points = creep(6, every, 300)                      # 5 minutes at 6 km/h: 500 m
        assert old_rule(points) < 50, 'the old rule lost almost all of it'
        assert 470 <= td.distance_m(points) <= 505, every


def test_iphone_and_android_agree_on_the_same_slow_drive():
    one, two = td.distance_m(creep(8, 1, 240)), td.distance_m(creep(8, 2, 240))
    assert abs(one - two) <= 0.03 * max(one, two)


def test_normal_and_fast_driving_count_every_metre():
    for kmh in (40, 110):
        points = creep(kmh, 1, 120)
        assert abs(td.distance_m(points) - kmh / 3.6 * 120) < 0.005 * kmh / 3.6 * 120


def test_a_parked_phone_adds_nothing():
    rng = random.Random(7)
    points, ex, ey = [], 0.0, 0.0
    for t in range(1800):                                   # 30 minutes parked, slowly wandering GPS error, 0 speed
        ex, ey = 0.92 * ex + rng.gauss(0, 1.2), 0.92 * ey + rng.gauss(0, 1.2)
        points.append(at(ey, ex, t=t, speed_kmh=abs(rng.gauss(0, 0.3))))
    assert td.distance_m(points) == 0.0


def test_parked_drift_with_a_wrong_speed_reading_does_not_count():
    # the phone claims 5 km/h but the point has only drifted 12 m in two minutes: drift, not driving
    assert td.step(at(0, t=0, speed_kmh=0), at(12, t=120, speed_kmh=5)).counted_m == 0.0


def test_a_gps_spike_is_not_counted_and_the_trip_carries_on():
    points = creep(30, 1, 20)
    spike = at(300, 300, t=10.5, speed_kmh=30)              # about 400 m away half a second later
    total = td.distance_m(points[:11] + [spike] + points[11:])
    assert abs(total - td.distance_m(points)) < 20


def test_a_long_gap_is_not_counted():
    a, b = at(0, t=0, speed_kmh=60), at(1500, t=60, speed_kmh=60)  # 1.5 km in a minute: plausible speed but over the 1 km limit
    s = td.step(a, b)
    assert s.counted_m == 0 and s.new_anchor


def test_poor_accuracy_never_counts_or_anchors():
    s = td.step(at(0, t=0, speed_kmh=20), at(50, t=10, speed_kmh=20, acc=31))
    assert s.counted_m == 0 and not s.new_anchor
    assert td.step(None, at(0, t=0, speed_kmh=0, acc=40)) == td.Step(0.0, False)
    assert td.step(None, at(0, t=0, speed_kmh=0)) == td.Step(0.0, True)


def test_samples_out_of_order_are_ignored():
    assert td.step(at(0, t=10, speed_kmh=20), at(30, t=10, speed_kmh=20)) == td.Step(0.0, False)
