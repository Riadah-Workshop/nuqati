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
    # the map's colours (15 December 2026): dark yellow 110, less dark 80, yellow 60, white with arrows 60, white 40
    assert s.limit_for(s.HIGHWAY, None, 1, 'LV') == (110, 'road') and s.limit_for(s.TRUNK, None, 0, 'LV') == (80, 'road')
    assert s.limit_for(s.MAIN, None, 0, 'LV') == (60, 'road')
    assert s.limit_for(s.DIVIDED, 40, 1, 'LV') == (60, 'street')                                                                 # divided
    assert s.limit_for(s.STREET, 50, 1, 'LV') == (40, 'street') and s.limit_for(s.RESIDENTIAL, 50, 1, 'LV') == (40, 'street')   # one way alone
    assert s.limit_for(s.STREET, 80, 0, 'LV') == (30, 'street') and s.limit_for(s.RESIDENTIAL, None, 0, 'LV') == (30, 'street')  # no arrows
    assert s.limit_for(s.MAIN, 90, 0, 'LV') == (90, 'sign') and s.limit_for(s.HIGHWAY, 120, 1, None) == (120, 'sign')
    assert s.limit_for(s.TRUNK, 100, 0, 'LV') == (100, 'sign')                     # a believable sign is used on the yellow roads
    assert s.limit_for(s.HIGHWAY, 18, 1, 'LV') == (110, 'road') and s.limit_for(s.MAIN, 160, 0, 'LV') == (60, 'road')   # map mistakes are not
    assert s.limit_for(s.HIGHWAY, None, 1, 'HV') == (80, 'road') and s.limit_for(s.HIGHWAY, None, 1, 'BU') == (100, 'road')
    assert s.limit_for(s.HIGHWAY, None, 1, 'MT') == (100, 'road') and s.limit_for(s.STREET, None, 0, 'HV') == (30, 'street')
    assert [s.class_of(c, w) for c, w in ((3, 1), (5, 0), (2, 0), (6, 1), (4, 1), (1, 1), (4, 0), (1, 0))] == \
        ['highway', 'trunk', 'main', 'divided', 'oneway', 'oneway', 'street', 'street']


def test_each_company_sets_its_own_numbers_and_names():
    mine = s.clean_rules({'scheme': 3, 'street_kmh': 25, 'main_kmh': 100, 'use_signs': False, 'ceiling_hv_kmh': 90, 'margin_kmh': 5,
                          'hold_seconds': 20, 'names': {'trunk': {'en': '  Ring  road ', 'ar': 'الدائري'}, 'main': {'en': 'x' * 41}}})
    assert s.limit_for(s.RESIDENTIAL, None, 0, 'LV', mine) == (25, 'street')
    assert s.limit_for(s.MAIN, 90, 0, 'LV', mine) == (100, 'road')                  # signs switched off
    assert s.limit_for(s.HIGHWAY, None, 1, 'HV', mine) == (90, 'road')
    assert mine['names']['trunk'] == {'en': 'Ring road', 'ar': 'الدائري'} and mine['names']['main'] == s.DEFAULT_NAMES['main']
    assert s.clean_rules(None) == s.DEFAULT_RULES and s.DEFAULT_RULES['street_kmh'] == 30 and s.DEFAULT_RULES['scheme'] == 3
    assert s.clean_rules({'scheme': 3, 'street_kmh': 5, 'oneway_kmh': '30', 'use_signs': 'no'})['street_kmh'] == 30
    odd = s.clean_rules({'sign_min_kmh': 150, 'sign_max_kmh': 100})
    assert (odd['sign_min_kmh'], odd['sign_max_kmh']) == (80, 140)
    # numbers saved for the old road types start again from the colours; the company's other numbers stay
    old = s.clean_rules({'residential_kmh': 30, 'street_kmh': 80, 'main_kmh': 110, 'highway_kmh': 140, 'margin_kmh': 7, 'use_signs': False})
    assert (old['highway_kmh'], old['trunk_kmh'], old['main_kmh'], old['divided_kmh'], old['oneway_kmh'], old['street_kmh']) == (110, 80, 60, 60, 40, 30)
    first = s.clean_rules({'scheme': 2, 'oneway_kmh': 60, 'street_kmh': 40, 'margin_kmh': 8})                     # the first colours, saved
    assert (first['oneway_kmh'], first['street_kmh'], first['margin_kmh']) == (40, 30, 8)
    assert old['margin_kmh'] == 7 and old['use_signs'] is False and 'residential_kmh' not in old
    assert s.rules_problem({'street_kmh': 30, 'use_signs': True, 'scheme': 3, 'names': {'oneway': {'ar': 'خدمة'}}}) is None
    for bad in ('x', {'street_kmh': 5}, {'nope': 3}, {'residential_kmh': 30}, {'main_kmh': 100.5}, {'main_kmh': True}, {'use_signs': 1},
                {'sign_min_kmh': 150, 'sign_max_kmh': 100}, {'scheme': 2}, {'names': {'lane': {'en': 'x'}}}, {'names': {'main': {'fr': 'x'}}},
                {'names': {'main': {'en': ''}}}, {'names': {'main': {'en': 'a\nb'}}}, {'names': {'main': 'x'}}):
        assert s.rules_problem(bad), bad
    assert s.rules_changed(s.DEFAULT_RULES, mine) == ['main_kmh', 'street_kmh', 'ceiling_hv_kmh', 'margin_kmh', 'hold_seconds', 'use_signs', 'names']
    # margin and hold time come from the company too
    judged = s.judge(drive(24.21, [96] * 25), near, 'LV')                              # 6 over a 90 sign for 24 s
    assert s.stretches(judged, 30) == [] and len(s.stretches(judged, 30, {**s.DEFAULT_RULES, 'margin_kmh': 5})) == 1
    assert s.stretches(judged, 30, {**s.DEFAULT_RULES, 'margin_kmh': 5, 'hold_seconds': 30}) == []


def test_white_streets_follow_the_arrows_and_a_poor_match_near_a_highway_stays_unknown():
    street = (1, None, 0, 24.25, 45.50, 24.25, 45.508)
    judged = s.judge(drive(24.25, [45] * 15), lambda lat, lon: [street], 'LV')
    found = s.stretches(judged, 30)
    assert found and found[0]['limit_kmh'] == 30 and found[0]['category'] == 'street' and found[0]['source'] == 'street'
    one_way = (4, None, 1, 24.25, 45.50, 24.25, 45.508)
    assert s.road_of(24.2502, 45.504, 90.0, [one_way], 'LV') == (40, 'street', 'oneway')
    assert s.road_of(24.2502, 45.504, 90.0, [(6, None, 1, 24.25, 45.50, 24.25, 45.508)], 'LV') == (60, 'street', 'divided')
    assert s.road_of(24.2502, 45.504, 90.0, [street], 'LV') == (30, 'street', 'street')
    assert s.road_of(24.2507, 45.504, 90.0, [street], 'LV') == (30, 'street', 'street')     # 78 m off a street, no yellow road near
    trunk = (5, None, 0, 24.25, 45.50, 24.25, 45.508)
    assert s.road_of(24.2502, 45.504, 270.0, [trunk], 'LV') == (80, 'road', 'trunk')
    assert s.road_of(24.2506, 45.504, 90.0, [trunk], 'LV') is None                          # 66 m off a trunk road: unknown


def test_a_point_is_put_on_the_right_road():
    assert s.road_of(24.2001, 45.504, 90.0, near(0, 0), 'LV') == (110, 'road', 'highway')       # about 11 m off, going east
    assert s.road_of(24.2001, 45.504, 270.0, near(0, 0), 'LV') is None                         # wrong way on a one-way road: not matched, near a main road
    assert s.road_of(24.2101, 45.504, 270.0, near(0, 0), 'LV') == (90, 'sign', 'main')          # two-way road: either direction
    assert s.road_of(24.2005, 45.504, 90.0, near(0, 0), 'LV') is None                          # 55 m off: too far to match, too near to be a street
    assert s.road_of(24.23, 45.504, 90.0, near(0, 0), 'LV') == (30, 'street', 'street')         # far from both: a street
    # side by side, the higher limit wins: a highway and a 90 road both within 30 m
    close_main = (2, 90, 0, 24.2002, 45.50, 24.2002, 45.508)
    assert s.road_of(24.2001, 45.504, 90.0, [HIGHWAY, close_main], 'LV') == (110, 'road', 'highway')


def test_speeding_must_last_ten_seconds_and_be_more_than_ten_over():
    judged = s.judge(drive(24.21, [95] * 3 + [105] * 12 + [95] * 3), near, 'LV')            # the 90 road
    found = s.stretches(judged, excessive_margin=30)
    assert len(found) == 1 and found[0]['seconds'] == 11 and found[0]['limit_kmh'] == 90 and found[0]['source'] == 'sign'
    assert found[0]['kind'] == 'speeding' and found[0]['category'] == 'main' and found[0]['peak_kmh'] == 105
    assert s.stretches(s.judge(drive(24.21, [105] * 9), near, 'LV'), 30) == []                    # 8 seconds: not enough
    assert s.stretches(s.judge(drive(24.21, [100] * 20), near, 'LV'), 30) == []                   # exactly 10 over: not more than 10
    fast = s.stretches(s.judge(drive(24.21, [125] * 12), near, 'LV'), 30)
    assert fast[0]['kind'] == 'excessive_speeding'
    assert s.stretches(s.judge(drive(24.2, [115] * 15), near, 'LV'), 30) == []                     # 115 on the 110 highway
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
