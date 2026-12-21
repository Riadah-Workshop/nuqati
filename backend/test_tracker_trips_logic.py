"""How a tracker's points become the vehicle's trips (app/tracker_trips_logic.py): start on ignition on, end on ignition off,
end at the last point when the tracker goes quiet, movement when the tracker reports no ignition, and no trip for a key that
was turned and back. No database needed."""
import math

from app import tracker_trips_logic as tl
from app.tracker_trips_logic import Point

LAT, LON = 26.2172, 50.1971        # Al-Khobar
M_PER_DEG_LAT = 111320.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT))


def at(t, north_m=0.0, east_m=0.0, *, speed=0.0, ign=True, sats=9, odo=None, moving=None):
    return Point(float(t), LAT + north_m / M_PER_DEG_LAT, LON + east_m / M_PER_DEG_LON, speed, sats, ign, odo, moving)


def drive(start_t, seconds, kmh, every=30, *, from_m=0.0, ign=True, odo_from=None):
    """Points along a straight road at a steady speed."""
    v = kmh / 3.6
    return [at(start_t + t, from_m + v * t, speed=kmh, ign=ign, odo=None if odo_from is None else odo_from + v * t)
            for t in range(0, seconds + 1, every)]


def test_ignition_on_starts_and_ignition_off_ends():
    points = [at(0, ign=False)] + drive(60, 600, 60) + [at(700, 10000, ign=False)]
    closed, still_open = tl.advance(None, points)
    assert still_open is None and len(closed) == 1
    trip = closed[0]
    assert (trip.started_s, trip.ended_s, trip.by, trip.end_reason) == (60.0, 700.0, 'ignition', 'ignition_off')
    assert 9900 <= trip.distance_m <= 10050, trip.distance_m       # 10 minutes at 60 km/h
    assert trip.max_speed_kmh == 60 and trip.kept


def test_trip_stays_open_until_ignition_goes_off():
    closed, still_open = tl.advance(None, drive(0, 300, 50))
    assert closed == [] and still_open is not None and still_open.started_s == 0 and still_open.last_s == 300
    closed, still_open = tl.advance(still_open, drive(330, 300, 50, from_m=50 / 3.6 * 330))
    assert closed == [] and 8600 <= still_open.distance_m <= 8800      # 630 s at 50 km/h, continued across two batches
    closed, still_open = tl.advance(still_open, [at(700, 9000, ign=False)])
    assert still_open is None and closed[0].ended_s == 700


def test_points_in_one_batch_or_many_give_the_same_trip():
    points = [at(0, ign=False)] + drive(60, 1200, 80) + [at(1300, 27000, ign=False)]
    whole, _ = tl.advance(None, points)
    closed, trip = [], None
    for i in range(0, len(points), 7):
        done, trip = tl.advance(trip, points[i:i + 7])
        closed += done
    assert closed == whole


def test_silence_ends_the_trip_at_its_last_point():
    first = drive(0, 600, 60)
    closed, still_open = tl.advance(None, first + [at(600 + tl.NO_DATA_END_S + 1, 10000, speed=40)])
    assert len(closed) == 1 and (closed[0].ended_s, closed[0].end_reason) == (600.0, 'no_data')
    assert still_open is not None and still_open.started_s == 600 + tl.NO_DATA_END_S + 1     # ignition is on: a new trip
    assert not tl.is_silent(still_open, still_open.last_s + tl.NO_DATA_END_S)
    assert tl.is_silent(still_open, still_open.last_s + tl.NO_DATA_END_S + 1)
    assert tl.close_for_silence(still_open).ended_s == still_open.last_s


def test_key_turned_and_back_is_not_kept_but_long_idling_is():
    closed, _ = tl.advance(None, [at(0), at(20), at(40, ign=False)])
    assert len(closed) == 1 and not closed[0].kept
    closed, _ = tl.advance(None, [at(t) for t in range(0, 601, 60)] + [at(660, ign=False)])
    assert closed[0].kept and closed[0].distance_m == 0                 # eleven minutes with the engine on, standing


def test_parked_jitter_with_ignition_on_adds_nothing():
    points = [at(t, north_m=(4 if t % 60 else -4), east_m=(3 if t % 90 else -3), speed=0) for t in range(0, 1800, 30)]
    _, still_open = tl.advance(None, points)
    assert still_open.distance_m == 0


def test_points_without_a_fix_are_not_positions():
    points = [at(0, sats=0), Point(30.0, 0.0, 0.0, 0.0, 0, True)] + drive(60, 300, 60) + [Point(400.0, 0.0, 0.0, 0.0, 0, False)]
    closed, _ = tl.advance(None, points)
    trip = closed[0]
    assert trip.started_s == 0 and trip.ended_s == 400                 # the times come from the ignition, fix or not
    assert trip.start_pos is not None and abs(trip.start_pos[0] - LAT) < 1e-3   # the first point that had a fix
    assert 4900 <= trip.distance_m <= 5050                              # no leap to 0,0 and back


def test_a_jump_is_not_driving():
    points = [at(0), at(30, 300, speed=36), at(60, 90000, speed=36), at(90, 90300, speed=36), at(120, 90600, ign=False, speed=0)]
    closed, _ = tl.advance(None, points)
    assert 850 <= closed[0].distance_m <= 950                           # 300 m before the jump and 600 m after it


def test_tracker_odometer_is_used_when_it_makes_sense():
    # one point every 5 minutes on a winding road: the points measure less than was driven, the tracker's odometer knows
    points = [at(0, odo=1000000), at(300, 2000, speed=50, odo=1004200), at(600, 4000, speed=50, odo=1008400), at(660, 4000, ign=False, odo=1008400)]
    closed, _ = tl.advance(None, points)
    assert closed[0].distance_m == 8400
    assert tl.trip_distance_m(4000, 1000000, 900000) == 4000            # an odometer that went backwards is not used
    assert tl.trip_distance_m(4000, 0, 5000000) == 4000                 # nor one that disagrees wildly
    assert tl.trip_distance_m(4000, None, 1008400) == 4000


def test_no_ignition_signal_falls_back_on_movement():
    moving = drive(100, 600, 40, ign=None)
    end_m = 40 / 3.6 * 600
    standing = [at(700 + t, end_m, speed=0, ign=None) for t in range(30, 421, 30)]
    closed, still_open = tl.advance(None, [at(0, ign=None), at(50, ign=None)] + moving + standing)
    assert still_open is None and len(closed) == 1
    trip = closed[0]
    assert (trip.by, trip.end_reason, trip.started_s) == ('movement', 'stopped', 100.0)
    assert trip.ended_s == 730                                          # where it stopped, not five minutes later
    assert 6550 <= trip.distance_m <= 6700


def test_a_short_stop_does_not_end_a_movement_trip():
    a = drive(0, 300, 40, ign=None)
    red_light = [at(300 + t, 40 / 3.6 * 300, speed=0, ign=None) for t in range(30, 121, 30)]
    b = drive(450, 300, 40, from_m=40 / 3.6 * 300, ign=None)
    closed, still_open = tl.advance(None, a + red_light + b)
    assert closed == [] and still_open.still_since_s is None


def test_old_points_are_ignored_by_an_open_trip():
    _, still_open = tl.advance(None, drive(0, 300, 60))
    closed, after = tl.advance(still_open, [at(100, 99999, speed=200), at(300, 5000, ign=False)])
    assert closed == [] and after == still_open


# ---- the ignition wire is not connected: the tracker reports ignition off for ever (21 December 2026, the owner) ----------------
def test_ignition_reported_off_while_the_vehicle_moves_is_a_trip_by_movement():
    end_m = 60 / 3.6 * 600
    parked_before = [at(t, ign=False) for t in range(0, 91, 30)]
    driving = drive(100, 600, 60, ign=False)
    red_light = [at(700 + t, end_m, speed=0, ign=False) for t in range(30, 121, 30)]            # two minutes: the trip goes on
    onward = drive(850, 300, 60, from_m=end_m, ign=False)
    parked_after = [at(1150 + t, end_m + 5000, speed=0, ign=False) for t in range(30, 421, 30)]
    closed, still_open = tl.advance(None, parked_before + driving + red_light + onward + parked_after)
    assert still_open is None and len(closed) == 1
    trip = closed[0]
    assert (trip.by, trip.end_reason, trip.started_s, trip.ended_s) == ('movement', 'stopped', 100.0, 1180.0)
    assert 14700 <= trip.distance_m <= 15100 and trip.kept


def test_five_kmh_is_not_enough_and_just_above_it_is():
    assert tl.advance(None, [at(0, speed=5.0, ign=False), at(30, 40, speed=5.0, ign=False)]) == ([], None)
    _, still_open = tl.advance(None, [at(0, speed=5.1, ign=False)])
    assert still_open is not None and still_open.by == 'movement'


def test_the_accelerometer_starts_and_holds_a_trip_without_any_speed():
    # no fix under a roof, the accelerometer says moving; then out on the road; then still
    points = [at(0, sats=0, ign=False, moving=True), at(30, sats=0, ign=False, moving=True)]
    points += [at(60 + t, 10 * t, speed=36, ign=False, moving=True) for t in range(0, 301, 30)]
    points += [at(360 + t, 3000, speed=0, ign=False, moving=False) for t in range(30, 361, 30)]
    closed, still_open = tl.advance(None, points)
    assert still_open is None and closed[0].started_s == 0 and closed[0].ended_s == 390 and closed[0].kept
    # a parked vehicle that is shaken for ten minutes goes nowhere: no trip is kept
    shaken = [at(t, ign=False, moving=True) for t in range(0, 601, 30)] + [at(600 + t, ign=False, moving=False) for t in range(30, 361, 30)]
    closed, still_open = tl.advance(None, shaken)
    assert still_open is None and len(closed) == 1 and not closed[0].kept


def test_a_connected_wire_still_rules():
    # ignition off ends the trip at once, also at speed: the tracker's next record may be an hour away
    closed, still_open = tl.advance(None, drive(0, 300, 60) + [at(330, 5500, speed=20, ign=False)])
    assert still_open is None and (closed[0].by, closed[0].end_reason, closed[0].ended_s) == ('ignition', 'ignition_off', 330.0)
    # a movement trip becomes an ignition trip when the wire reports on, and then ends with the ignition
    closed, still_open = tl.advance(None, drive(0, 120, 40, ign=False) + [at(150, 1700, speed=40, ign=True), at(180, 2000, speed=0, ign=False)])
    assert still_open is None and (closed[0].by, closed[0].end_reason, closed[0].ended_s) == ('ignition', 'ignition_off', 180.0)
