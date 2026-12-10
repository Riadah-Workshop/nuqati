"""Count the posted speed limits of the roads in an OpenStreetMap file and write the result as a Markdown page.

    python3 ops/roads/count_coverage.py roads.osm.pbf "Saudi Arabia" > coverage.md

Needs the `osmium` package (the workflow installs it). The rules are in coverage_logic.py.
"""
import sys
from pathlib import Path

import osmium

sys.path.insert(0, str(Path(__file__).resolve().parent))
from coverage_logic import Count, report, road_type  # noqa: E402


class Roads(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.count = Count()
        self.skipped = 0

    def node(self, n):
        if n.tags.get('highway') == 'speed_camera':
            self.count.cameras += 1

    def way(self, w):
        highway = w.tags.get('highway')
        if road_type(highway) is None or w.tags.get('access') in ('private', 'no'):
            return
        try:
            km = osmium.geom.haversine_distance(w.nodes) / 1000.0
            first = w.nodes[0].location
            lat, lon = first.lat, first.lon
        except (osmium.InvalidLocationError, RuntimeError, IndexError):
            self.skipped += 1          # a road whose points are outside the file
            return
        self.count.add(highway, w.tags.get('maxspeed'), km, lat, lon, w.tags.get('maxspeed:hgv'))


def main():
    path, area = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'the file'
    roads = Roads()
    roads.apply_file(path, locations=True)
    sys.stdout.write(report(roads.count, area))
    sys.stdout.write(f'\nRoads left out because their points are not in the file: {roads.skipped:,}.\n')


if __name__ == '__main__':
    main()
