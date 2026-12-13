"""Speeding judged by the road's own limit (app/road_speed_logic.py)."""
from datetime import datetime, timedelta, timezone

from app import road_speed_logic as s

T0 = datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc)
# a highway running east along latitude 24.2, one way eastwards, with no sign; a main road along 24.21 with a 90 sign
HIGHWAY = (3, None, 1, 24.2, 45.50, 24.2, 45.508)
MAIN_90 = (2, 90, 0, 24.21, 45.50, 24.21, 45.508)


def near(lat, lon):
    return [HIGHWAY, MAIN_90]


def drive(lat, speeds, start_lon=45.5005, step_lon=0.0004, accuracy=8, every=1):
    """Points eastwards along a latitude, one per `every` seconds."""
    return [(T0 + timedelta(seconds=i * every), lat, start_lon + i * step_lon * every, accuracy, v) for i, v in enumerate(speeds)]


def test_the_owners_limits():
    assert s.limit_for(s.STREET, 40, 'LV') == (80, 'street')                    # a street is 80 whatever its sign
    assert s.limit_for(s.MAIN, None, 'LV') == (110, 'road') and s.limit_for(s.HIGHWAY, None, 'LV') == (140, 'road')
    assert s.limit_for(s.MAIN, 90, 'LV') == (90, 'sign') and s.limit_for(s.HIGHWAY, 120, None) == (120, 'sign')
    assert s.limit_for(s.HIGHWAY, 100, 'LV') == (100, 'sign')                   # a believable sign is used
    assert s.limit_for(s.HIGHWAY, 18, 'LV') == (140, 'road') and s.limit_for(s.MAIN, 160, 'LV') == (110, 'road')   # map mistakes are not
    assert s.limit_for(s.HIGHWAY, None, 'HV') == (80, 'road') and s.limit_for(s.HIGHWAY, None, 'BU') == (100, 'road')
    assert s.limit_for(s.HIGHWAY, None, 'MT') == (100, 'road') and s.limit_for(s.STREET, None, 'HV') == (80, 'street')


def test_a_point_is_put_on_the_right_road():
    assert s.road_of(24.2001, 45.504, 90.0, near(0, 0), 'LV') == (140, 'road', s.HIGHWAY)       # about 11 m off, going east
    assert s.road_of(24.2001, 45.504, 270.0, near(0, 0), 'LV') is None                         # wrong way on a one-way road: not matched, near a main road
    assert s.road_of(24.2101, 45.504, 270.0, near(0, 0), 'LV') == (90, 'sign', s.MAIN)          # two-way road: either direction
    assert s.road_of(24.2005, 45.504, 90.0, near(0, 0), 'LV') is None                          # 55 m off: too far to match, too near to be a street
    assert s.road_of(24.23, 45.504, 90.0, near(0, 0), 'LV') == (80, 'street', s.STREET)         # far from both: a street
    # side by side, the higher limit wins: a highway and a 90 road both within 30 m
    close_main = (2, 90, 0, 24.2002, 45.50, 24.2002, 45.508)
    assert s.road_of(24.2001, 45.504, 90.0, [HIGHWAY, close_main], 'LV') == (140, 'road', s.HIGHWAY)


def test_speeding_must_last_ten_seconds_and_be_more_than_ten_over():
    judged = s.judge(drive(24.21, [95] * 3 + [105] * 12 + [95] * 3), near, 'LV')            # the 90 road
    found = s.stretches(judged, excessive_margin=30)
    assert len(found) == 1 and found[0]['seconds'] == 11 and found[0]['limit_kmh'] == 90 and found[0]['source'] == 'sign'
    assert found[0]['kind'] == 'speeding' and found[0]['category'] == 'main' and found[0]['peak_kmh'] == 105
    assert s.stretches(s.judge(drive(24.21, [105] * 9), near, 'LV'), 30) == []                    # 8 seconds: not enough
    assert s.stretches(s.judge(drive(24.21, [100] * 20), near, 'LV'), 30) == []                   # exactly 10 over: not more than 10
    fast = s.stretches(s.judge(drive(24.21, [125] * 12), near, 'LV'), 30)
    assert fast[0]['kind'] == 'excessive_speeding'
    assert s.stretches(s.judge(drive(24.2, [145] * 15), near, 'LV'), 30) == []                     # 145 on the 140 highway
    truck = s.stretches(s.judge(drive(24.2, [95] * 15), near, 'HV'), 30)
    assert truck and truck[0]['limit_kmh'] == 80                                                    # a heavy truck stays at 80


def test_poor_fixes_and_gaps_are_not_judged():
    assert s.judge(drive(24.21, [130] * 15, accuracy=40), near, 'LV') == []
    gappy = drive(24.21, [130] * 12, every=20)                                                     # one point every 20 s
    assert s.stretches(s.judge(gappy, near, 'LV'), 30) == []


def test_kilometres_by_where_the_limit_came_from_and_the_phones_own_events():
    later = [(t + timedelta(seconds=11), lat, lon, acc, v) for t, lat, lon, acc, v in drive(24.23, [60] * 11, start_lon=45.6)]
    judged = s.judge(drive(24.2, [100] * 11) + later, near, 'LV')
    km = s.coverage(judged)
    assert 0.35 < km['road'] < 0.45 and 0.35 < km['street'] < 0.45 and km['sign'] == 0
    stretch = {'started_at': T0, 'ended_at': T0 + timedelta(seconds=12)}
    assert s.already_flagged(stretch, [T0 + timedelta(seconds=14)]) and not s.already_flagged(stretch, [T0 + timedelta(seconds=30)])
    assert s.cell_of(24.2, 45.5) == (2420, 4550) and len(s.cells_around(24.2, 45.5)) == 9
