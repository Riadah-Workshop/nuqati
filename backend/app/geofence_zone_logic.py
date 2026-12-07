"""Geofence types, the longest visit a zone allows, the per-zone time report and the import of many zones (December 2026).

Rules only: no database and no web framework, so they are tested directly (backend/test_geofence_zone_logic.py).

- A zone has a **type**: customer, depot, workshop, fuel, restricted, other, or a company's own (`custom` with a label). The type
  is for finding, colouring and reporting; what the zone *does* is still its mode and speed limit. A `restricted` type is always
  in restricted mode. A zone saved before types existed is `restricted` when its mode is, otherwise `other`.
- A zone may have a **longest visit** in minutes. A stay longer than that is "too long", while it lasts and afterwards.
- **Import**: rows of a sheet (name, latitude, longitude, radius, type, mode, speed limit, longest visit). Circles only. Every row
  is checked; one bad row and nothing is imported, so a sheet is never half in.
"""
from __future__ import annotations

import math

KINDS = ('customer', 'depot', 'workshop', 'fuel', 'restricted', 'other', 'custom')
MAX_ZONES = 300
MAX_IMPORT_ROWS = 300
MAX_IMPORT_BYTES = 1_000_000
MAX_IMPORT_UNPACKED_BYTES = 20_000_000   # an .xlsx is a zip; one that unpacks to more than this is refused unread
VISIT_MINUTES = (5, 43200)  # five minutes to thirty days

# Column titles a sheet may use, lower case; the first row of the sheet is matched against these.
COLUMNS = {
    'name': ('name', 'zone', 'zone name', 'الاسم', 'اسم المنطقة', 'المنطقة'),
    'latitude': ('latitude', 'lat', 'خط العرض'),
    'longitude': ('longitude', 'lng', 'lon', 'long', 'خط الطول'),
    'radius_m': ('radius', 'radius (m)', 'radius m', 'radius_m', 'نصف القطر', 'نصف القطر (م)'),
    'kind': ('type', 'kind', 'النوع', 'نوع المنطقة'),
    'mode': ('mode', 'الوضع'),
    'speed_limit_kmh': ('speed limit', 'speed limit (km/h)', 'speed_limit_kmh', 'حد السرعة'),
    'max_visit_minutes': ('longest visit', 'longest visit (min)', 'max visit', 'max_visit_minutes', 'أطول زيارة', 'أطول زيارة (دقيقة)'),
}
REQUIRED = ('name', 'latitude', 'longitude')
KIND_WORDS = {
    'customer': ('customer', 'client', 'عميل'), 'depot': ('depot', 'yard', 'base', 'مستودع', 'ساحة'),
    'workshop': ('workshop', 'garage', 'ورشة'), 'fuel': ('fuel', 'fuel station', 'petrol', 'وقود', 'محطة وقود'),
    'restricted': ('restricted', 'no-go', 'no go', 'محظورة', 'محظور'), 'other': ('other', '', 'أخرى'),
}
MODE_WORDS = {'restricted': ('restricted', 'محظورة', 'محظور'), 'monitor': ('monitor', 'watch', '', 'مراقبة')}


def zone_kind(zone: dict) -> str:
    kind = zone.get('kind')
    if kind in KINDS:
        return kind
    return 'restricted' if zone.get('mode') == 'restricted' else 'other'


def zone_limit(zone: dict):
    """The longest visit in minutes, or None."""
    value = zone.get('max_visit_minutes')
    try:
        value = int(value)
    except (TypeError, ValueError):
        return None
    return value if VISIT_MINUTES[0] <= value <= VISIT_MINUTES[1] else None


def too_long(seconds, limit_minutes) -> bool:
    return limit_minutes is not None and int(seconds or 0) > limit_minutes * 60


def summary(visits: list, zones: list) -> list:
    """One line per zone for visits in a period. `visits`: zone_id, zone_name, seconds_inside, inside_now.
    Every current zone has a line, visited or not; a deleted zone that still has visits keeps one too. Busiest first."""
    by_id = {str(z.get('id')): z for z in zones}
    lines = {}
    for zone_id, zone in by_id.items():
        lines[zone_id] = _line(zone_id, zone.get('name') or zone_id, zone_kind(zone), zone.get('kind_label'), zone_limit(zone), True)
    for visit in visits:
        zone_id = str(visit['zone_id'])
        line = lines.get(zone_id)
        if line is None:
            line = lines[zone_id] = _line(zone_id, visit.get('zone_name') or zone_id, 'other', None, None, False)
        seconds = max(0, int(visit.get('seconds_inside') or 0))
        line['visits'] += 1
        line['total_seconds'] += seconds
        line['longest_seconds'] = max(line['longest_seconds'], seconds)
        if visit.get('inside_now'):
            line['inside_now'] += 1
        if too_long(seconds, line['limit_minutes']):
            line['too_long'] += 1
            if visit.get('inside_now'):
                line['too_long_now'] += 1
    for line in lines.values():
        line['average_seconds'] = round(line['total_seconds'] / line['visits']) if line['visits'] else 0
    return sorted(lines.values(), key=lambda line: (-line['too_long_now'], -line['visits'], line['zone_name'].lower()))


def _line(zone_id, name, kind, label, limit, exists):
    return {'zone_id': zone_id, 'zone_name': name, 'kind': kind, 'kind_label': label, 'limit_minutes': limit, 'exists': exists,
            'visits': 0, 'total_seconds': 0, 'average_seconds': 0, 'longest_seconds': 0, 'inside_now': 0, 'too_long': 0, 'too_long_now': 0}


# ---- import ---------------------------------------------------------------------------------------------------------------------

def _text(value) -> str:
    return '' if value is None else str(value).strip()


def header_map(first_row: list) -> dict:
    """Which column holds what: {field: index}. Unknown columns are ignored."""
    found = {}
    for index, cell in enumerate(first_row):
        title = _text(cell).lower()
        for field, names in COLUMNS.items():
            if title in names and field not in found:
                found[field] = index
    return found


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    text = _text(value).replace(',', '.')
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _word(value, words: dict):
    text = _text(value).lower()
    for key, names in words.items():
        if text in names:
            return key
    return None


def read_rows(rows: list, existing_names: list, room: int) -> dict:
    """Check a sheet. `rows`: lists of cells, the first is the titles. `existing_names`: names the company already uses.
    `room`: how many more zones the company may have. Returns {'zones': [...], 'problems': [{'row', 'problem'}], 'rows': n}.
    `zones` is empty whenever there is a problem."""
    problems = []
    if not rows:
        return {'zones': [], 'problems': [{'row': 1, 'problem': 'The sheet is empty'}], 'rows': 0}
    columns = header_map(rows[0])
    missing = [field for field in REQUIRED if field not in columns]
    if missing:
        return {'zones': [], 'rows': 0, 'problems': [{'row': 1, 'problem': 'The first row must have the titles: Name, Latitude, Longitude (missing: ' + ', '.join(missing) + ')'}]}
    body = [(number, row) for number, row in enumerate(rows[1:], start=2) if any(_text(cell) for cell in row)]
    if not body:
        return {'zones': [], 'problems': [{'row': 2, 'problem': 'There are no zones under the titles'}], 'rows': 0}
    if len(body) > MAX_IMPORT_ROWS:
        return {'zones': [], 'rows': len(body), 'problems': [{'row': 1, 'problem': f'At most {MAX_IMPORT_ROWS} zones in one sheet'}]}
    if len(body) > room:
        problems.append({'row': 1, 'problem': f'The sheet has {len(body)} zones but the company has room for {max(0, room)} more (the most is {MAX_ZONES})'})
    taken = {name.strip().lower() for name in existing_names}
    zones = []
    for number, row in body:
        def cell(field):
            index = columns.get(field)
            return row[index] if index is not None and index < len(row) else None
        def bad(problem):
            problems.append({'row': number, 'problem': problem})
        name = _text(cell('name'))
        if not name or len(name) > 80:
            bad('The name is missing' if not name else 'The name is longer than 80 characters')
        elif name.lower() in taken:
            bad(f'The name "{name}" is already used')
        else:
            taken.add(name.lower())
        latitude, longitude = _number(cell('latitude')), _number(cell('longitude'))
        if latitude is None or not -90 <= latitude <= 90:
            bad('The latitude must be a number from -90 to 90')
        if longitude is None or not -180 <= longitude <= 180:
            bad('The longitude must be a number from -180 to 180')
        radius = 200.0 if _text(cell('radius_m')) == '' else _number(cell('radius_m'))
        if radius is None or not 50 <= radius <= 20000:
            bad('The radius must be from 50 to 20000 metres')
        raw_kind = _text(cell('kind'))
        kind, label = _word(raw_kind, KIND_WORDS), None
        if kind is None:
            kind, label = 'custom', raw_kind[:40]
        mode = _word(cell('mode'), MODE_WORDS)
        if mode is None:
            bad('The mode must be Monitor or Restricted')
        if kind == 'restricted':
            mode = 'restricted'
        speed = None if _text(cell('speed_limit_kmh')) == '' else _number(cell('speed_limit_kmh'))
        if _text(cell('speed_limit_kmh')) != '' and (speed is None or not 10 <= speed <= 200):
            bad('The speed limit must be from 10 to 200 km/h, or empty')
        visit = None if _text(cell('max_visit_minutes')) == '' else _number(cell('max_visit_minutes'))
        if _text(cell('max_visit_minutes')) != '' and (visit is None or visit != int(visit) or not VISIT_MINUTES[0] <= visit <= VISIT_MINUTES[1]):
            bad(f'The longest visit must be whole minutes from {VISIT_MINUTES[0]} to {VISIT_MINUTES[1]}, or empty')
        zones.append({'name': name, 'latitude': latitude, 'longitude': longitude, 'radius_m': radius, 'mode': mode or 'monitor',
                      'speed_limit_kmh': speed, 'vehicle_ids': None, 'shape': 'circle', 'polygon_points': None,
                      'kind': kind, 'kind_label': label, 'max_visit_minutes': int(visit) if visit is not None else None})
    return {'zones': [] if problems else zones, 'problems': problems[:100], 'rows': len(body)}
