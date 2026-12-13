"""Write the road pieces Nuqati's speed rule needs, from an OpenStreetMap file (rules: road_data_logic.py).

    python3 ops/roads/road_data.py roads.osm.pbf > roads.csv

Needs the `osmium` package (the workflow road-speed-data.yml installs it).
"""
import sys
from pathlib import Path

import osmium

sys.path.insert(0, str(Path(__file__).resolve().parent))
from road_data_logic import lines  # noqa: E402


class Roads(osmium.SimpleHandler):
    def __init__(self, out):
        super().__init__()
        self.out = out
        self.written = 0
        self.skipped = 0

    def way(self, w):
        if 'highway' not in w.tags:
            return
        try:
            points = [(n.location.lat, n.location.lon) for n in w.nodes]
        except osmium.InvalidLocationError:
            self.skipped += 1
            return
        for line in lines({t.k: t.v for t in w.tags}, points):
            self.out.write(line + '\n')
            self.written += 1


def main():
    roads = Roads(sys.stdout)
    roads.apply_file(sys.argv[1], locations=True)
    sys.stderr.write(f'pieces written: {roads.written:,}; roads left out (points outside the file): {roads.skipped:,}\n')


if __name__ == '__main__':
    main()
