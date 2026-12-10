"""Step 1 of the road speed limit trial: counting the posted limits of OpenStreetMap's roads (ops/roads/coverage_logic.py)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops' / 'roads'))
import coverage_logic as c  # noqa: E402


def test_only_roads_a_vehicle_drives_on_are_counted_and_ramps_go_with_their_road():
    assert [c.road_type(v) for v in ('motorway', 'motorway_link', 'trunk_link', 'residential', 'service')] == ['motorway', 'motorway', 'trunk', 'residential', 'service']
    assert [c.road_type(v) for v in ('footway', 'track', 'construction', 'cycleway', '', None, 'path')] == [None] * 7


def test_a_posted_limit_is_a_plain_number():
    assert [c.posted_limit(v) for v in ('120', ' 80 ', '50 km/h', '60kph', '30 mph')] == [120, 80, 50, 60, 48]
    assert [c.posted_limit(v) for v in ('', None, 'signals', 'SA:urban', 'none', '0', '300', '50;80', 'walk')] == [None] * 9


def test_the_big_cities():
    assert c.city_of(24.7136, 46.6753) == 'Riyadh' and c.city_of(21.4858, 39.1925) == 'Jeddah' and c.city_of(21.4225, 39.8262) == 'Makkah'
    assert c.city_of(26.4207, 50.0888) == 'Dammam / Khobar' and c.city_of(24.4672, 39.6112) == 'Madinah' and c.city_of(18.2, 42.5) is None


def test_the_count_and_its_page():
    count = c.Count()
    count.add('motorway', '120', 10.0, 24.7, 46.7, truck_limit='80')
    count.add('motorway_link', None, 1.0, 24.7, 46.7)
    count.add('primary', '80', 3.0, 21.5, 39.2)
    count.add('residential', '', 6.0, 24.7, 46.7)          # a city's small streets are not in the city table
    count.add('footway', '10', 5.0, 24.7, 46.7)            # not a road
    count.add('primary', '60', 0, 24.7, 46.7)              # no length
    count.cameras = 3
    assert count.by_type['motorway'] == [11.0, 10.0] and count.by_type['primary'] == [3.0, 3.0] and count.by_type['residential'] == [6.0, 0.0]
    assert count.by_city['Riyadh'] == [11.0, 10.0] and count.by_city['Jeddah'] == [3.0, 3.0]
    assert count.limits == {120: 10.0, 80: 3.0} and count.truck_km == 10.0
    page = c.report(count, 'Saudi Arabia')
    assert '| motorway | 11 | 10 | 91 % |' in page and '| residential | 6 | 0 | 0 % |' in page and '| tertiary | 0 | 0 | no roads |' in page
    assert '| **Main roads (motorway, trunk, primary, secondary)** | **14** | **13** | **93 %** |' in page
    assert '| Riyadh | 11 | 10 | 91 % |' in page and '| 120 | 10 |' in page
    assert 'separate limit for trucks: 10 km' in page and 'Speed cameras marked on the map: 3.' in page and 'OpenStreetMap contributors' in page


def test_the_workflow_reads_public_data_only_and_runs_by_hand_or_for_its_own_files():
    text = (ROOT / '.github' / 'workflows' / 'road-speed-coverage.yml').read_text(encoding='utf-8')
    assert 'workflow_dispatch:' in text and 'ops/roads/**' in text and 'contents: read' in text
    assert 'secrets.' not in text and 'download.geofabrik.de/asia/gcc-states-latest.osm.pbf' in text
    assert 'python ops/roads/count_coverage.py roads.osm.pbf "$AREA"' in text
