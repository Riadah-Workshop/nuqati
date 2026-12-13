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
    assert s.limit_for(s.STREET, 40, 'LV') == (80, 'street')                    # other streets are 80 whatever their sign
    assert s.limit_for(s.RESIDENTIAL, 50, 'LV') == (20, 'residential')          # streets inside neighbourhoods: 20
    assert s.limit_for(s.MAIN, None, 'LV') == (110, 'road') and s.limit_for(s.HIGHWAY, None, 'LV') == (140, 'road')
    assert s.limit_for(s.MAIN, 90, 'LV') == (90, 'sign') and s.limit_for(s.HIGHWAY, 120, None) == (120, 'sign')
    assert s.limit_for(s.HIGHWAY, 100, 'LV') == (100, 'sign')                   # a believable sign is used
    assert s.limit_for(s.HIGHWAY, 18, 'LV') == (140, 'road') and s.limit_for(s.MAIN, 160, 'LV') == (110, 'road')   # map mistakes are not
    assert s.limit_for(s.HIGHWAY, None, 'HV') == (80, 'road') and s.limit_for(s.HIGHWAY, None, 'BU') == (100, 'road')
    assert s.limit_for(s.HIGHWAY, None, 'MT') == (100, 'road') and s.limit_for(s.STREET, None, 'HV') == (80, 'street')


def test_each_company_sets_its_own_numbers():
    mine = s.clean_rules({'residential_kmh': 30, 'main_kmh': 100, 'use_signs': False, 'ceiling_hv_kmh': 90, 'margin_kmh': 5, 'hold_seconds': 20})
    assert s.limit_for(s.RESIDENTIAL, None, 'LV', mine) == (30, 'residential')
    assert s.limit_for(s.MAIN, 90, 'LV', mine) == (100, 'road')                  # signs switched off
    assert s.limit_for(s.HIGHWAY, None, 'HV', mine) == (90, 'road')
    assert s.clean_rules(None) == s.DEFAULT_RULES and s.DEFAULT_RULES['residential_kmh'] == 20 and s.DEFAULT_RULES['street_kmh'] == 80
    assert s.clean_rules({'residential_kmh': 5, 'street_kmh': '30', 'use_signs': 'no', 'sign_min_kmh': 150, 'sign_max_kmh': 100})['residential_kmh'] == 20
    odd = s.clean_rules({'sign_min_kmh': 150, 'sign_max_kmh': 100})
    assert (odd['sign_min_kmh'], odd['sign_max_kmh']) == (80, 140)
    assert s.rules_problem({'residential_kmh': 30, 'use_signs': True}) is None
    for bad in ('x', {'residential_kmh': 5}, {'nope': 3}, {'main_kmh': 100.5}, {'main_kmh': True}, {'use_signs': 1}, {'sign_min_kmh': 150, 'sign_max_kmh': 100}):
        assert s.rules_problem(bad), bad
    assert s.rules_changed(s.DEFAULT_RULES, mine) == ['residential_kmh', 'main_kmh', 'ceiling_hv_kmh', 'margin_kmh', 'hold_seconds', 'use_signs']
    # margin and hold time come from the company too
    judged = s.judge(drive(24.21, [96] * 25), near, 'LV')                              # 6 over a 90 sign for 24 s
    assert s.stretches(judged, 30) == [] and len(s.stretches(judged, 30, {**s.DEFAULT_RULES, 'margin_kmh': 5})) == 1
    assert s.stretches(judged, 30, {**s.DEFAULT_RULES, 'margin_kmh': 5, 'hold_seconds': 30}) == []


def test_a_neighbourhood_street_is_twenty_and_a_poor_match_near_a_highway_stays_unknown():
    street = (1, None, 0, 24.25, 45.50, 24.25, 45.508)
    judged = s.judge(drive(24.25, [35] * 15), lambda lat, lon: [street], 'LV')
    found = s.stretches(judged, 30)
    assert found and found[0]['limit_kmh'] == 20 and found[0]['category'] == 'residential' and found[0]['source'] == 'residential'
    # a residential street next to nothing else: matched; near a highway only a highway counts as "near a main road"
    assert s.road_of(24.2502, 45.504, 90.0, [street], 'LV') == (20, 'residential', s.RESIDENTIAL)
    assert s.road_of(24.2507, 45.504, 90.0, [street], 'LV') == (80, 'street', s.STREET)     # 78 m off a street, no main road near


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
    assert 0.35 < km['road'] < 0.45 and 0.35 < km['street'] < 0.45 and km['sign'] == 0 and km['residential'] == 0
    stretch = {'started_at': T0, 'ended_at': T0 + timedelta(seconds=12)}
    assert s.already_flagged(stretch, [T0 + timedelta(seconds=14)]) and not s.already_flagged(stretch, [T0 + timedelta(seconds=30)])
    assert s.cell_of(24.2, 45.5) == (2420, 4550) and len(s.cells_around(24.2, 45.5)) == 9
