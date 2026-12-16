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
    assert s.parse_rows('\n'.join(out) + '\nnonsense\n7,0,0,2420000,4550000,2420000,4550500\n2,0,0,0,0,0,0\n1,0,0,2420000,4550000,2420000,4550500\n') == \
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
