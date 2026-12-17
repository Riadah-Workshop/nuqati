"""The road pieces built from OpenStreetMap for the road speed rule (ops/roads/road_data_logic.py)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops' / 'roads'))
import road_data_logic as r  # noqa: E402

from app import road_speed_logic as s  # noqa: E402

RIYADH = (24.7136, 46.6753)
DESERT = (24.2000, 45.5000)


def test_roads_sorted_by_the_map_colours_and_trunk_has_its_own():
    assert r.category('motorway', *RIYADH) == r.HIGHWAY and r.category('motorway_link', *DESERT) == r.HIGHWAY
    assert r.category('trunk', *RIYADH) == r.TRUNK == 5 and r.category('trunk_link', *DESERT) == r.TRUNK
    assert r.category('primary', *DESERT) == r.MAIN and r.category('secondary_link', *RIYADH) == r.MAIN
    assert r.category('residential', *RIYADH) == r.RESIDENTIAL and r.category('living_street', *RIYADH) == r.RESIDENTIAL
    assert r.category('tertiary', *RIYADH) == r.LOCAL and r.category('unclassified', *DESERT) == r.LOCAL
    assert [r.category(k, *RIYADH) for k in ('service', 'footway', 'track', None)] == [None] * 4
    assert r.category('service', *RIYADH, True) == r.LOCAL and r.category('footway', *RIYADH, True) is None   # a one-way frontage road


def test_one_way_follows_the_map_and_motorways_are_one_way():
    assert r.one_way({'highway': 'motorway'}) == (True, False) and r.one_way({'highway': 'motorway', 'oneway': 'no'}) == (False, False)
    assert r.one_way({'highway': 'primary'}) == (False, False) and r.one_way({'highway': 'primary', 'oneway': 'yes'}) == (True, False)
    assert r.one_way({'highway': 'primary', 'oneway': '-1'}) == (True, True) and r.one_way({'highway': 'primary', 'junction': 'roundabout'}) == (True, False)


def test_a_straight_road_shrinks_and_a_long_piece_is_cut():
    straight = [(24.0 + i * 0.0001, 46.0) for i in range(101)]          # 100 points on a line, about 1.1 km
    assert r.simplify(straight) == [straight[0], straight[-1]]
    bent = [(24.0, 46.0), (24.001, 46.0005), (24.002, 46.0)]             # about 50 m off the line: kept
    assert r.simplify(bent) == bent
    parts = r.pieces([(24.0, 46.0), (24.0, 46.02)])                      # about 2 km
    assert len(parts) == 3 and parts[0][0] == (24.0, 46.0) and abs(parts[-1][1][1] - 46.02) < 1e-12


def test_the_lines_the_server_reads():
    out = r.lines({'highway': 'motorway', 'maxspeed': '120'}, [(24.2, 45.5), (24.2, 45.505)])
    assert out == ['3,120,1,2420000,4550000,2420000,4550500']
    assert r.lines({'highway': 'primary', 'oneway': '-1'}, [(24.2, 45.5), (24.2, 45.505)]) == ['2,0,1,2420000,4550500,2420000,4550000']
    assert r.lines({'highway': 'residential', 'maxspeed': '40'}, [(24.2, 45.5), (24.2, 45.505)]) == ['1,40,0,2420000,4550000,2420000,4550500']
    assert r.lines({'highway': 'service'}, [(24.2, 45.5), (24.2, 45.505)]) == []
    assert r.lines({'highway': 'service', 'oneway': 'yes'}, [(24.2, 45.5), (24.2, 45.505)]) == ['4,0,1,2420000,4550000,2420000,4550500']
    assert r.lines({'highway': 'trunk'}, [(24.2, 45.5), (24.2, 45.505)]) == ['5,0,0,2420000,4550000,2420000,4550500']
    assert r.lines({'highway': 'primary', 'access': 'private'}, [(24.2, 45.5), (24.2, 45.505)]) == []
    # and the server reads them back
    assert s.parse_rows('\n'.join(out) + '\nnonsense\n10,0,0,2420000,4550000,2420000,4550500\n2,0,0,0,0,0,0\n1,0,0,2420000,4550000,2420000,4550500\n') == \
        [(3, 120, 1, 24.2, 45.5, 24.2, 45.505), (1, None, 0, 24.2, 45.5, 24.2, 45.505)]
    assert s.parse_rows('5,0,0,2420000,4550000,2420000,4550500') == [(5, None, 0, 24.2, 45.5, 24.2, 45.505)]


def test_a_one_way_street_with_one_going_the_other_way_beside_it_is_a_divided_street():
    east = r.lines({'highway': 'tertiary', 'oneway': 'yes'}, [(24.3, 45.5), (24.3, 45.505)])
    west = r.lines({'highway': 'residential', 'oneway': '-1'}, [(24.3002, 45.5), (24.3002, 45.505)])      # 22 m north, drawn west
    alone = r.lines({'highway': 'tertiary', 'oneway': 'yes'}, [(24.4, 45.5), (24.4, 45.505)])
    same_way = r.lines({'highway': 'tertiary', 'oneway': 'yes'}, [(24.4002, 45.5), (24.4002, 45.505)])    # beside it, the same way
    far = r.lines({'highway': 'tertiary', 'oneway': '-1'}, [(24.4006, 45.5), (24.4006, 45.505)])          # 66 m off, the other way
    both = r.lines({'highway': 'tertiary'}, [(24.3004, 45.5), (24.3004, 45.505)])                         # two-way, beside the pair
    highway = r.lines({'highway': 'motorway'}, [(24.4004, 45.505), (24.4004, 45.5)])                       # yellow: never a partner
    done = r.pair_divided(east + west + alone + same_way + far + both + highway)
    assert [line.split(',')[0] for line in done] == ['6', '6', '4', '4', '4', '4', '3']
    assert done[0].split(',')[1:] == east[0].split(',')[1:]                                              # only the category changes
    assert r.pair_divided([]) == []
    assert s.parse_rows(done[0]) == [(6, None, 1, 24.3, 45.5, 24.3, 45.505)]
    assert s.limit_for(6, None, 1, 'LV') == (60, 'street') and s.class_of(6, 1) == 'divided'


def test_the_way_back_of_a_divided_street_need_not_be_near_when_it_carries_the_same_name():
    """The owner's note of 16 December 2026: the way back is not always beside the way forward (a wide middle, or the two part)."""
    def road(name, direction, points):
        tags = {'highway': 'tertiary', 'oneway': direction, **({'name': name} if name else {})}
        return r.named_lines(tags, points)
    forward = road('Prince Humud Street', 'yes', [(24.3, 45.5), (24.3, 45.505)])
    back = road('prince  humud street', '-1', [(24.3009, 45.5), (24.3009, 45.505)])          # 99 m north; the same name, tidied
    other = road('King Fahd Road', 'yes', [(24.5, 45.5), (24.5, 45.505)])
    other_back = road('Olaya Street', '-1', [(24.5009, 45.5), (24.5009, 45.505)])           # 99 m, another name: two streets
    plain = road(None, 'yes', [(24.6, 45.5), (24.6, 45.505)])
    plain_back = road(None, '-1', [(24.6009, 45.5), (24.6009, 45.505)])                    # 99 m, no names: too far to tell
    very_far = road('Prince Humud Street', '-1', [(24.3025, 45.5), (24.3025, 45.505)])      # 276 m: not its way back
    kept = forward + back + other + other_back + plain + plain_back + very_far
    done = r.pair_divided([line for line, _ in kept], [names for _, names in kept])
    assert [line.split(',')[0] for line in done] == ['6', '6', '4', '4', '4', '4', '4']


def test_where_the_two_carriageways_part_or_one_bends_away_the_street_stays_divided():
    def road(direction, points):
        return r.named_lines({'highway': 'residential', 'oneway': direction, 'name': 'Prince Humud Street'}, points)
    # the screenshot: the two run side by side, then the way forward bends away from the way back for a stretch
    beside = road('yes', [(24.3, 45.5), (24.3, 45.502)])
    back = road('-1', [(24.3002, 45.5), (24.3002, 45.502)])
    bends = road('yes', [(24.3, 45.502), (24.2993, 45.505)])           # 314 m on, drifting away from the way back
    on = road('yes', [(24.2993, 45.505), (24.2993, 45.511)])           # 600 m more, alone: past 500 m, back to a one-way street
    kept = beside + back + bends + on
    done = r.pair_divided([line for line, _ in kept], [names for _, names in kept])
    assert [line.split(',')[0] for line in done] == ['6', '6', '6', '1']



def test_yellow_roads_outside_every_city_and_town_are_between_cities():
    """The owner, 17 December 2026. A town: a cell (about 1.1 km) with 15 residential street pieces or more, and the ring round it."""
    town = [f'1,0,0,{2350000 + i * 30},{4500050},{2350000 + i * 30},{4500090}' for i in range(15)]     # 15 streets in cell 2350:4500
    village = [f'1,0,0,{2360000 + i * 30},{4500050},{2360000 + i * 30},{4500090}' for i in range(14)]  # 14: not a town
    roads = [
        '3,0,1,2350500,4500500,2350500,4500900',   # highway in the town
        '3,0,1,2350500,4501500,2350500,4501900',   # the next cell: the town's edge, still town
        '3,0,1,2350500,4503500,2350500,4503900',   # three cells on: between cities
        '5,0,1,2360500,4500500,2360500,4500900',   # expressway past the village: between cities
        '2,0,0,2350500,4505500,2350500,4505900',   # main road out in the desert: between cities
        '4,0,0,2350500,4505500,2350500,4505900',   # a white street out there: unchanged
        '3,0,1,2470000,4670000,2470000,4670400',   # inside Riyadh's box: always in a city
    ]
    done = r.mark_intercity(town + village + roads)
    assert [line.split(',')[0] for line in done[len(town) + len(village):]] == ['3', '3', '7', '7', '7', '4', '3']
    assert done[:len(town) + len(village)] == town + village


def test_ramps_are_half_turns_and_loops_down_from_a_bridge_are_full_turns():
    """The owner, 17 December 2026. A ramp of a yellow road turning 180 degrees or more: a full turn (9); less: a half turn (8)."""
    import math
    slip = [(24.3, 45.5), (24.3005, 45.5005), (24.301, 45.5007), (24.3015, 45.5008)]       # bends off gently: about 60 degrees
    loop = [(24.3 + 0.0006 * math.sin(math.radians(a)), 45.5 + 0.0006 * math.cos(math.radians(a))) for a in range(0, 271, 15)]
    assert r.turn_degrees(slip) < 90 and 200 < r.turn_degrees(loop) < 290
    assert {line.split(',')[0] for line in r.lines({'highway': 'motorway_link'}, slip)} == {'8'}
    assert {line.split(',')[0] for line in r.lines({'highway': 'trunk_link', 'oneway': 'yes'}, loop)} == {'9'}
    assert {line.split(',')[0] for line in r.lines({'highway': 'primary_link'}, slip)} == {'8'}
    assert {line.split(',')[0] for line in r.lines({'highway': 'tertiary_link'}, slip)} == {'4'}, 'a white road\'s ramp stays white'
    assert {line.split(',')[0] for line in r.lines({'highway': 'motorway'}, loop)} == {'3'}, 'only ramps'
    assert r.mark_intercity(r.lines({'highway': 'motorway_link'}, slip))[0].startswith('8,'), 'a turn keeps its number between cities'
