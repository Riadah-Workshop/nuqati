"""Speeding judged by the road's own limit (app/road_speed_logic.py)."""
from datetime import datetime, timedelta, timezone

from app import road_speed_logic as s

T0 = datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc)
# a highway running east along latitude 24.2, one way eastwards; a main road along 24.21 with a 90 sign in the map (not used)
HIGHWAY = (3, None, 1, 24.2, 45.50, 24.2, 45.508)
MAIN_90 = (2, 90, 0, 24.21, 45.50, 24.21, 45.508)


def near(lat, lon):
    return [HIGHWAY, MAIN_90]


def drive(lat, speeds, start_lon=45.5005, step_lon=0.0004, accuracy=8, every=1):
    """Points eastwards along a latitude, one per `every` seconds."""
    return [(T0 + timedelta(seconds=i * every), lat, start_lon + i * step_lon * every, accuracy, v) for i, v in enumerate(speeds)]


def test_the_owners_limits_by_colour_and_vehicle_category():
    # light vehicles: dark yellow 110, less dark 80, yellow 60, divided white 60, one-way white 40, white 30; no map signs
    lv = [s.limit_for(c, 90, w, 'LV')[0] for c, w in ((3, 1), (5, 0), (2, 0), (6, 1), (4, 1), (1, 0))]
    assert lv == [110, 80, 60, 60, 40, 30]
    assert s.limit_for(s.MAIN, 90, 0, 'LV') == (60, 'road') and s.limit_for(s.STREET, 50, 1, 'LV') == (40, 'street')
    assert s.limit_for(s.HIGHWAY, None, 1, 'HV') == (80, 'road') and s.limit_for(s.HIGHWAY, None, 1, 'MT') == (80, 'road')
    assert s.limit_for(s.HIGHWAY, None, 1, 'BU') == (100, 'road') and s.limit_for(s.HIGHWAY, None, 1, 'MC') == (110, 'road')
    assert s.limit_for(s.HIGHWAY, None, 1, None) == (110, 'road') and s.limit_for(s.STREET, None, 0, 'HV') == (30, 'street')
    assert [s.class_of(c, w) for c, w in ((3, 1), (5, 0), (2, 0), (6, 1), (4, 1), (1, 1), (4, 0), (1, 0))] == \
        ['highway', 'trunk', 'main', 'divided', 'oneway', 'oneway', 'street', 'street']
    assert [s.group_of(v) for v in ('LV', 'HV', 'MT', 'BU', 'MC', None, 'XX')] == ['lv', 'hv', 'hv', 'bu', 'mc', 'lv', 'lv']
    assert len(s.FIELDS) == 44 and not any('sign' in k or 'ceiling' in k for k in s.FIELDS)


def test_each_company_sets_its_own_numbers_names_and_margin_per_category():
    mine = s.clean_rules({'scheme': 4, 'lv_street_kmh': 25, 'hv_main_kmh': 50, 'bu_margin_kmh': 5, 'mc_hold_seconds': 20,
                          'names': {'trunk': {'en': '  Ring  road ', 'ar': 'الدائري'}, 'main': {'en': 'x' * 41}}})
    assert s.limit_for(s.RESIDENTIAL, None, 0, 'LV', mine) == (25, 'street') and s.limit_for(s.MAIN, 90, 0, 'HV', mine) == (50, 'road')
    assert (mine['bu_margin_kmh'], mine['lv_margin_kmh'], mine['mc_hold_seconds'], mine['hv_hold_seconds']) == (5, 10, 20, 10)
    assert mine['names']['trunk'] == {'en': 'Ring road', 'ar': 'الدائري'} and mine['names']['main'] == s.DEFAULT_NAMES['main']
    assert s.clean_rules(None) == s.DEFAULT_RULES and s.DEFAULT_RULES['scheme'] == 4
    assert s.clean_rules({'scheme': 4, 'lv_street_kmh': 5, 'lv_oneway_kmh': '30'})['lv_street_kmh'] == 30
    # saved before the categories: the road numbers start from the defaults; the one margin and time go to every category
    old = s.clean_rules({'scheme': 3, 'street_kmh': 25, 'main_kmh': 100, 'margin_kmh': 7, 'hold_seconds': 15, 'use_signs': False})
    assert old['lv_street_kmh'] == 30 and old['lv_main_kmh'] == 60 and all(old[f'{g}_margin_kmh'] == 7 and old[f'{g}_hold_seconds'] == 15 for g in s.GROUPS)
    assert 'use_signs' not in old and 'margin_kmh' not in old
    assert s.rules_problem({'lv_street_kmh': 30, 'scheme': 4, 'names': {'oneway': {'ar': 'خدمة'}}}) is None
    for bad in ('x', {'lv_street_kmh': 5}, {'nope': 3}, {'street_kmh': 30}, {'use_signs': True}, {'ceiling_hv_kmh': 80}, {'hv_main_kmh': 100.5},
                {'hv_main_kmh': True}, {'lv_margin_kmh': 50}, {'bu_hold_seconds': 2}, {'scheme': 3}, {'names': {'lane': {'en': 'x'}}},
                {'names': {'main': {'fr': 'x'}}}, {'names': {'main': {'en': ''}}}, {'names': {'main': {'en': 'a\nb'}}}, {'names': {'main': 'x'}}):
        assert s.rules_problem(bad), bad
    assert s.rules_changed(s.DEFAULT_RULES, mine) == ['lv_street_kmh', 'hv_main_kmh', 'bu_margin_kmh', 'mc_hold_seconds', 'names']
    # margin and time come from the vehicle's own category
    judged = s.judge(drive(24.21, [66] * 25), near, 'BU')                              # 6 over the 60 main road for 24 s
    assert s.stretches(judged, 30, s.DEFAULT_RULES, 'BU') == [] and len(s.stretches(judged, 30, mine, 'BU')) == 1
    assert s.stretches(judged, 30, {**mine, 'bu_hold_seconds': 30}, 'BU') == []
    assert s.stretches(s.judge(drive(24.21, [66] * 25), near, 'LV', mine), 30, mine, 'LV') == []    # light vehicles keep 10


def test_white_streets_follow_the_arrows_and_a_poor_match_near_a_highway_stays_unknown():
    street = (1, None, 0, 24.25, 45.50, 24.25, 45.508)
    judged = s.judge(drive(24.25, [45] * 15), lambda lat, lon: [street], 'LV')
    found = s.stretches(judged, 30)
    assert found and found[0]['limit_kmh'] == 30 and found[0]['category'] == 'street' and found[0]['source'] == 'street'
    one_way = (4, None, 1, 24.25, 45.50, 24.25, 45.508)
    assert s.road_of(24.2502, 45.504, 90.0, [one_way], 'LV') == (40, 'street', 'oneway')
    assert s.road_of(24.2502, 45.504, 90.0, [(6, None, 1, 24.25, 45.50, 24.25, 45.508)], 'LV') == (60, 'street', 'divided')
    assert s.road_of(24.2502, 45.504, 90.0, [street], 'LV') == (30, 'street', 'street')
    assert s.road_of(24.2507, 45.504, 90.0, [street], 'LV') is None     # 78 m off a street: not on the map (23 Dec 2026: the general speed, not 30)
    trunk = (5, None, 0, 24.25, 45.50, 24.25, 45.508)
    assert s.road_of(24.2502, 45.504, 270.0, [trunk], 'LV') == (80, 'road', 'trunk')
    assert s.road_of(24.2506, 45.504, 90.0, [trunk], 'LV') is None                          # 66 m off a trunk road: unknown


def test_a_point_is_put_on_the_right_road():
    assert s.road_of(24.2001, 45.504, 90.0, near(0, 0), 'LV') == (110, 'road', 'highway')       # about 11 m off, going east
    assert s.road_of(24.2001, 45.504, 270.0, near(0, 0), 'LV') is None                         # wrong way on a one-way road: not matched, near a main road
    assert s.road_of(24.2101, 45.504, 270.0, near(0, 0), 'LV') == (60, 'road', 'main')          # two-way road: either direction; its sign is not used
    assert s.road_of(24.2005, 45.504, 90.0, near(0, 0), 'LV') is None                          # 55 m off: too far to match, too near to be a street
    assert s.road_of(24.23, 45.504, 90.0, near(0, 0), 'LV') is None                            # far from both: not on the map, the general speed applies
    # side by side and as near as each other (the GPS cannot tell them apart): the higher limit wins
    close_main = (2, 90, 0, 24.2002, 45.50, 24.2002, 45.508)
    assert s.road_of(24.2001, 45.504, 90.0, [HIGHWAY, close_main], 'LV') == (110, 'road', 'highway')


def test_on_the_service_road_beside_the_highway_the_nearer_road_wins():
    """The owner, 16 December 2026: King Fahd Road and its service road; the service road was given the highway's 110."""
    service = (2, 0, 1, 24.20025, 45.50, 24.20025, 45.508)                                     # 28 m north of the highway, same way
    assert s.road_of(24.20022, 45.504, 90.0, [HIGHWAY, service], 'LV') == (60, 'road', 'main')     # 3 m off the service road
    assert s.road_of(24.20003, 45.504, 90.0, [HIGHWAY, service], 'LV') == (110, 'road', 'highway') # 3 m off the highway
    assert s.road_of(24.200125, 45.504, 90.0, [HIGHWAY, service], 'LV') == (110, 'road', 'highway'), 'half way: a tie, the higher'


def test_speeding_must_last_ten_seconds_and_be_more_than_ten_over():
    judged = s.judge(drive(24.21, [65] * 3 + [75] * 12 + [65] * 3), near, 'LV')             # the 60 main road
    found = s.stretches(judged, excessive_margin=30)
    assert len(found) == 1 and found[0]['seconds'] == 11 and found[0]['limit_kmh'] == 60 and found[0]['source'] == 'road'
    assert found[0]['kind'] == 'speeding' and found[0]['category'] == 'main' and found[0]['peak_kmh'] == 75
    assert s.stretches(s.judge(drive(24.21, [75] * 9), near, 'LV'), 30) == []                     # 8 seconds: not enough
    assert s.stretches(s.judge(drive(24.21, [70] * 20), near, 'LV'), 30) == []                    # exactly 10 over: not more than 10
    fast = s.stretches(s.judge(drive(24.21, [95] * 12), near, 'LV'), 30)
    assert fast[0]['kind'] == 'excessive_speeding'
    assert s.stretches(s.judge(drive(24.2, [115] * 15), near, 'LV'), 30) == []                     # 115 on the 110 highway
    truck = s.stretches(s.judge(drive(24.2, [95] * 15), near, 'HV'), 30, None, 'HV')
    assert truck and truck[0]['limit_kmh'] == 80                                                    # heavy vehicles: 80 on the highway


def test_poor_fixes_and_gaps_are_not_judged():
    assert s.judge(drive(24.21, [130] * 15, accuracy=40), near, 'LV') == []
    gappy = drive(24.21, [130] * 12, every=20)                                                     # one point every 20 s
    assert s.stretches(s.judge(gappy, near, 'LV'), 30) == []


def test_kilometres_by_where_the_limit_came_from_and_the_phones_own_events():
    later = [(t + timedelta(seconds=11), lat, lon, acc, v) for t, lat, lon, acc, v in drive(24.23, [60] * 11, start_lon=45.6)]
    judged = s.judge(drive(24.2, [100] * 11) + later, near, 'LV')
    km = s.coverage(judged)
    assert 0.35 < km['road'] < 0.45 and km['street'] == 0 and 0.35 < km['unknown'] < 0.45 and km['sign'] == 0 and km['residential'] == 0   # off the map: unknown
    stretch = {'started_at': T0, 'ended_at': T0 + timedelta(seconds=12)}
    assert s.already_flagged(stretch, [T0 + timedelta(seconds=14)]) and not s.already_flagged(stretch, [T0 + timedelta(seconds=30)])
    assert s.cell_of(24.2, 45.5) == (2420, 4550) and len(s.cells_around(24.2, 45.5)) == 9


def test_the_offline_region_is_the_city_round_the_busiest_cell_and_every_cell_driven():
    assert s.region_cells({}) == []
    region = s.region_cells({(2470, 4670): 500, (2480, 4700): 3})          # Riyadh most days, once 30 km away
    assert region[0] == (2470, 4670) and len(set(region)) == len(region)
    assert all((2470 + dy, 4670 + dx) in region for dy in (-13, 13) for dx in (-13, 13)), 'the city: 13 cells each way'
    assert (2480, 4700) in region and (2481, 4701) in region and (2482, 4702) not in region, 'a cell driven, with its ring'
    assert len(region) == 27 * 27 + 9 and len(s.region_cells({(2470, 4670): 1}, cap=50)) == 50


def test_between_cities_has_its_own_numbers_for_each_category():
    """The owner, 17 December 2026: between cities, from leaving a city to entering the next, with numbers the company can change."""
    assert s.class_of(s.INTERCITY, 1) == 'intercity' and s.INTERCITY in s.YELLOW and s.CLASSES[0] == 'intercity'
    assert [s.limit_for(s.INTERCITY, None, 1, v)[0] for v in ('LV', 'HV', 'MT', 'BU', 'MC')] == [120, 80, 80, 100, 120]
    assert s.limit_for(s.INTERCITY, None, 1, 'LV') == (120, 'road')
    mine = s.clean_rules({'scheme': 4, 'lv_intercity_kmh': 140, 'names': {'intercity': {'en': 'Desert road', 'ar': 'طريق صحراوي'}}})
    assert s.limit_for(s.INTERCITY, None, 1, 'LV', mine)[0] == 140 and mine['names']['intercity']['en'] == 'Desert road'
    assert s.clean_rules({'scheme': 4, 'lv_highway_kmh': 100})['lv_intercity_kmh'] == 120, 'rules saved before keep the new default'
    assert s.rules_problem({'lv_intercity_kmh': 161}) and s.rules_problem({'lv_intercity_kmh': 140}) is None
    assert s.parse_rows('7,0,1,2420000,4550000,2420000,4550500') == [(7, None, 1, 24.2, 45.5, 24.2, 45.505)]


def test_turns_have_their_own_numbers_half_60_full_40():
    """The owner, 17 December 2026: a ramp from one road to another (a half turn) 60; down from a bridge, turning right round, 40."""
    assert (s.class_of(s.RAMP, 1), s.class_of(s.LOOP, 1)) == ('ramp', 'loop') and s.RAMP in s.YELLOW and s.LOOP in s.YELLOW
    assert [s.limit_for(s.RAMP, None, 1, v)[0] for v in ('LV', 'HV', 'BU', 'MC')] == [60] * 4
    assert [s.limit_for(s.LOOP, None, 1, v)[0] for v in ('LV', 'HV', 'BU', 'MC')] == [40] * 4
    mine = s.clean_rules({'scheme': 4, 'hv_loop_kmh': 30})
    assert s.limit_for(s.LOOP, None, 1, 'HV', mine)[0] == 30 and s.clean_rules({'scheme': 4})['lv_ramp_kmh'] == 60
    # on the loop, a few metres from it, the loop's 40 wins over the highway 25 m away (the nearest road)
    loop = (9, 0, 1, 24.20022, 45.50, 24.20022, 45.508)
    assert s.road_of(24.20022, 45.504, 90.0, [HIGHWAY, loop], 'LV') == (40, 'road', 'loop')


def test_the_limit_at_a_moment_is_that_of_the_nearest_judged_point():
    """23 December 2026: where the road's limit is known the general speed does not apply; where it is not, it does."""
    t0 = datetime(2026, 12, 23, 9, tzinfo=timezone.utc)
    judged = [{'t': t0, 'limit': 110}, {'t': t0 + timedelta(seconds=10), 'limit': None}, {'t': (t0 + timedelta(seconds=20)).replace(tzinfo=None), 'limit': 60}]
    assert s.limit_at(judged, t0 + timedelta(seconds=2)) == 110
    assert s.limit_at(judged, t0 + timedelta(seconds=9)) is None, 'the road could not be told there'
    assert s.limit_at(judged, t0 + timedelta(seconds=21)) == 60, 'a time without a zone is UTC'
    assert s.limit_at(judged, t0 + timedelta(seconds=40)) is None and s.limit_at([], t0) is None, 'no point near that moment'
