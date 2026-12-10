"""Counting how much of Saudi Arabia's road network has a posted speed limit in OpenStreetMap: the pure rules.

Step 1 of the road speed limit trial (docs: the project's "road speed limit trial proposal"). Nothing here reads a file or needs
a library, so the unit tests run anywhere; count_coverage.py feeds it the roads.
"""
import re

# Roads a vehicle drives on, most important first. Links (ramps) are counted with their road.
ROAD_TYPES = ('motorway', 'trunk', 'primary', 'secondary', 'tertiary', 'unclassified', 'residential', 'living_street', 'service')
MAIN_TYPES = ('motorway', 'trunk', 'primary', 'secondary')     # where speeding matters most; the trial's first answer

# The cities where most of the driving is: south, west, north, east.
CITIES = {'Riyadh': (24.40, 46.40, 25.05, 47.05), 'Jeddah': (21.25, 39.05, 21.90, 39.40), 'Makkah': (21.30, 39.70, 21.55, 39.98),
          'Madinah': (24.35, 39.45, 24.60, 39.75), 'Dammam / Khobar': (26.15, 49.90, 26.55, 50.25)}


def road_type(highway) -> str | None:
    """The road type of a `highway` value, or None for what is not driven on (footways, tracks, roads being built)."""
    value = str(highway or '')
    if value.endswith('_link'):
        value = value[:-5]
    return value if value in ROAD_TYPES else None


def posted_limit(maxspeed) -> int | None:
    """The posted limit in km/h from a `maxspeed` value, or None when it is not a plain number ('signals', 'SA:urban', '')."""
    text = str(maxspeed or '').strip().lower()
    match = re.fullmatch(r'(\d{1,3})(?:\s*(km/h|kmh|kph|mph))?', text)
    if not match:
        return None
    value = int(match.group(1))
    if match.group(2) == 'mph':
        value = round(value * 1.609344)
    return value if 5 <= value <= 160 else None


def city_of(lat, lon) -> str | None:
    for name, (south, west, north, east) in CITIES.items():
        if south <= lat <= north and west <= lon <= east:
            return name
    return None


class Count:
    """Kilometres of road, split by road type and by city, with and without a posted limit."""

    def __init__(self):
        self.by_type = {name: [0.0, 0.0] for name in ROAD_TYPES}       # [all km, km with a posted limit]
        self.by_city = {name: [0.0, 0.0] for name in CITIES}           # main roads only
        self.limits = {}                                               # posted limit -> km
        self.truck_km = 0.0                                            # km with a separate limit for trucks
        self.cameras = 0

    def add(self, highway, maxspeed, km, lat=None, lon=None, truck_limit=None):
        kind = road_type(highway)
        if kind is None or not km or km <= 0:
            return
        limit = posted_limit(maxspeed)
        self.by_type[kind][0] += km
        if limit is not None:
            self.by_type[kind][1] += km
            self.limits[limit] = self.limits.get(limit, 0.0) + km
        if posted_limit(truck_limit) is not None:
            self.truck_km += km
        city = city_of(lat, lon) if lat is not None and lon is not None and kind in MAIN_TYPES else None
        if city:
            self.by_city[city][0] += km
            if limit is not None:
                self.by_city[city][1] += km


def share(part, whole) -> str:
    return f'{100 * part / whole:.0f} %' if whole > 0 else 'no roads'


def report(count: Count, area: str) -> str:
    """The result as a Markdown page (shown on the workflow's summary)."""
    lines = [f'# Posted speed limits in OpenStreetMap: {area}', '',
             '| Road type | Kilometres | With a posted limit | Share |', '|---|---:|---:|---:|']
    for name in ROAD_TYPES:
        total, posted = count.by_type[name]
        lines.append(f'| {name} | {total:,.0f} | {posted:,.0f} | {share(posted, total)} |')
    main_total = sum(count.by_type[name][0] for name in MAIN_TYPES)
    main_posted = sum(count.by_type[name][1] for name in MAIN_TYPES)
    lines += [f'| **Main roads ({", ".join(MAIN_TYPES)})** | **{main_total:,.0f}** | **{main_posted:,.0f}** | **{share(main_posted, main_total)}** |', '',
              '## Main roads inside the big cities', '', '| City | Kilometres | With a posted limit | Share |', '|---|---:|---:|---:|']
    for name, (total, posted) in count.by_city.items():
        lines.append(f'| {name} | {total:,.0f} | {posted:,.0f} | {share(posted, total)} |')
    lines += ['', '## The limits that are posted', '', '| Limit (km/h) | Kilometres |', '|---:|---:|']
    for limit in sorted(count.limits):
        if count.limits[limit] >= 1:
            lines.append(f'| {limit} | {count.limits[limit]:,.0f} |')
    lines += ['', f'Roads with a separate limit for trucks: {count.truck_km:,.0f} km.', f'Speed cameras marked on the map: {count.cameras:,}.', '',
              'Data: © OpenStreetMap contributors (Open Database License), Geofabrik extract.']
    return '\n'.join(lines) + '\n'
