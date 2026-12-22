"""Speeding judged by the road's own limit (December 2026): the pure rules, tested without a database (test_road_speed_logic.py).
The road data is loaded by features/road_speed.py; the trips are checked by road_speed_check.py.

Every number, and the name of each road class, is the company's own (Road Speed page, "Rules"; stored in app_settings
`road_speed_rules:<company>`). Since 15 December 2026 the limit comes from the road's colour on the map alone, with its own numbers for
each vehicle category (the owner: "just make based on colour, and make category Light vehicles, Heavy vehicles, Buses, Motorcycles,
along with over the limit by more than and for at least for each category"; map speed signs and the ceilings are gone).
A new company has, light vehicles and motorcycles / heavy vehicles (and medium trucks) / buses:
* highway, dark yellow (motorway and its ramps): 110 / 80 / 100;
* trunk, less dark yellow (trunk and its ramps): 80;
* main, yellow (primary, secondary and their ramps): 60;
* divided street, white with arrows and another one going the other way beside it (two carriageways): 60;
* one-way street, white with arrows alone (tertiary, unclassified, residential, living and service roads marked one way): 40;
* street, white without arrows (the same roads in both directions, and any road not in the map data): 30;
* between cities (17 December 2026): a highway, expressway or main road outside every city and town (category 7 in the road data,
  ops/roads/road_data_logic.py mark_intercity): 120 / 80 / 100 (motorcycles 120);
* turns (17 December 2026): a ramp from one road to another, a half turn (category 8): 60; a ramp that turns right round, down from a
  bridge to the road below (category 9): 40;
* a violation, for each category: more than 10 km/h over the limit for at least 10 seconds ("excessive" past the company's excessive
  margin).

Finding the road of a GPS point: only points with accuracy of 25 m or better; the roads within 30 m whose direction agrees with the
direction of travel; where several match (a highway and its ramp, two streets at a corner), the highest limit is taken, so the doubt
favours the driver. A point with no road within 30 m and no main road or highway within 100 m is on "other streets". A point with a
main road or highway within 100 m but no road that matches is "unknown" and never judged: a poor fix next to a highway must not become
a street-speed violation.
"""
import math
from datetime import timezone

CELL = 0.01                         # degrees; about 1.1 km. A road piece is at most 800 m long, so the 3 x 3 cells round a point hold it
RESIDENTIAL, MAIN, HIGHWAY, LOCAL, TRUNK, DIVIDED, INTERCITY, RAMP, LOOP = 1, 2, 3, 4, 5, 6, 7, 8, 9   # a piece's category (ops/roads/road_data_logic.py)
STREET = LOCAL                      # "other streets": also any road that is not in the map data
CATEGORIES = (RESIDENTIAL, MAIN, HIGHWAY, LOCAL, TRUNK, DIVIDED, INTERCITY, RAMP, LOOP)
YELLOW = (HIGHWAY, TRUNK, MAIN, INTERCITY, RAMP, LOOP)     # the yellow roads: a poor fix must not be judged as a street next to one
# The road classes, as the map colours them, each with the company's number and name
CLASSES = ('intercity', 'highway', 'trunk', 'main', 'ramp', 'loop', 'divided', 'oneway', 'street')
DEFAULT_NAMES = {
    'intercity': {'en': 'Between cities', 'ar': 'بين المدن'},
    'ramp': {'en': 'Turn (half)', 'ar': 'منعطف (نصف انعطاف)'},
    'loop': {'en': 'Sharp turn (full)', 'ar': 'منعطف خطر (انعطاف كامل)'},
    'highway': {'en': 'Highway', 'ar': 'طريق سريع'},
    'trunk': {'en': 'Expressway', 'ar': 'طريق شرياني'},
    'main': {'en': 'Main road', 'ar': 'طريق رئيسي'},
    'divided': {'en': 'Divided street', 'ar': 'شارع مزدوج'},
    'oneway': {'en': 'One-way street', 'ar': 'شارع باتجاه واحد'},
    'street': {'en': 'Street', 'ar': 'شارع'},
}
NAME_MAX = 40
SCHEME = 4                          # rules saved before (1: road types, 2-3: colours for all vehicles) keep their margin and time only
MAX_GAP_SECONDS = 15
MAX_ACCURACY_M = 25
MATCH_M = 30
TIE_M = 8    # the nearest matching road wins; one no more than 8 m further is a tie the GPS cannot settle, and the higher limit wins
NEAR_MAIN_M = 100
HEADING_MIN_MOVE_M = 15
MODES = ('off', 'trial', 'on')
REVIEWS = ('correct', 'wrong')

# The vehicle categories, each with its own number for every road and its own margin and time (the vehicle classes of the fleet:
# MT, medium trucks, go with heavy vehicles; a vehicle without a class is a light vehicle).
GROUPS = ('lv', 'hv', 'bu', 'mc')
GROUP_OF = {'LV': 'lv', 'HV': 'hv', 'MT': 'hv', 'BU': 'bu', 'MC': 'mc'}
GROUP_ROADS = {
    'lv': {'intercity': 120, 'highway': 110, 'trunk': 80, 'main': 60, 'ramp': 60, 'loop': 40, 'divided': 60, 'oneway': 40, 'street': 30},
    'hv': {'intercity': 80, 'highway': 80, 'trunk': 80, 'main': 60, 'ramp': 60, 'loop': 40, 'divided': 60, 'oneway': 40, 'street': 30},
    'bu': {'intercity': 100, 'highway': 100, 'trunk': 80, 'main': 60, 'ramp': 60, 'loop': 40, 'divided': 60, 'oneway': 40, 'street': 30},
    'mc': {'intercity': 120, 'highway': 110, 'trunk': 80, 'main': 60, 'ramp': 60, 'loop': 40, 'divided': 60, 'oneway': 40, 'street': 30},
}
# The company's numbers: (default, smallest, largest).
FIELDS = {}
for _g in GROUPS:
    for _c in CLASSES:
        FIELDS[f'{_g}_{_c}_kmh'] = (GROUP_ROADS[_g][_c], 10, 160)
    FIELDS[f'{_g}_margin_kmh'] = (10, 0, 40)
    FIELDS[f'{_g}_hold_seconds'] = (10, 3, 60)
ROAD_FIELDS = tuple(f'{g}_{c}_kmh' for g in GROUPS for c in CLASSES)
DEFAULT_RULES = {**{k: v[0] for k, v in FIELDS.items()}, 'scheme': SCHEME,
                 'names': {c: dict(n) for c, n in DEFAULT_NAMES.items()}}


def group_of(vehicle_class) -> str:
    return GROUP_OF.get(vehicle_class or '', 'lv')


def class_of(category: int, one_way) -> str:
    """The road class of a piece: its map colour; the white roads split by the one-way arrows."""
    if category == INTERCITY:
        return 'intercity'
    if category == RAMP:
        return 'ramp'
    if category == LOOP:
        return 'loop'
    if category == HIGHWAY:
        return 'highway'
    if category == TRUNK:
        return 'trunk'
    if category == MAIN:
        return 'main'
    if category == DIVIDED:
        return 'divided'
    return 'oneway' if one_way else 'street'


def _name(value) -> str | None:
    if not isinstance(value, str) or not all(ch.isprintable() for ch in value):
        return None                   # a line break or a control character
    value = ' '.join(value.split())
    return value if 0 < len(value) <= NAME_MAX else None


def rules_key(company_id: int) -> str:
    return f'road_speed_rules:{int(company_id)}'


def clean_rules(stored) -> dict:
    """The company's rules, with anything missing or out of range taken from the defaults (a stored value never breaks a check)."""
    out = {**DEFAULT_RULES, 'names': {c: dict(n) for c, n in DEFAULT_NAMES.items()}}
    if not isinstance(stored, dict):
        return out
    def whole(value, low, high):
        return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high

    if stored.get('scheme') == SCHEME:
        for key, (_, low, high) in FIELDS.items():
            if whole(stored.get(key), low, high):
                out[key] = stored[key]
    else:
        # saved before the vehicle categories: the road numbers start from the defaults, the one margin and time go to every category
        for g in GROUPS:
            if whole(stored.get('margin_kmh'), 0, 40):
                out[f'{g}_margin_kmh'] = stored['margin_kmh']
            if whole(stored.get('hold_seconds'), 3, 60):
                out[f'{g}_hold_seconds'] = stored['hold_seconds']
    names = stored.get('names') if isinstance(stored.get('names'), dict) else {}
    for c in CLASSES:
        given = names.get(c) if isinstance(names.get(c), dict) else {}
        for lang in ('en', 'ar'):
            value = _name(given.get(lang))
            if value:
                out['names'][c][lang] = value
    return out


def rules_problem(payload) -> str | None:
    """Why the rules sent from the dashboard cannot be kept, or None."""
    if not isinstance(payload, dict):
        return 'Rules must be an object'
    for key, value in payload.items():
        if key == 'scheme':
            if value != SCHEME:
                return f'scheme must be {SCHEME}'
            continue
        if key == 'names':
            if not isinstance(value, dict) or any(c not in CLASSES for c in value):
                return 'names must name the road classes: ' + ', '.join(CLASSES)
            for c, given in value.items():
                if not isinstance(given, dict) or any(lang not in ('en', 'ar') for lang in given):
                    return f'names.{c} must have en and ar'
                for lang, text in given.items():
                    if _name(text) is None:
                        return f'names.{c}.{lang}: 1 to {NAME_MAX} characters'
            continue
        if key not in FIELDS:
            return f'Unknown value: {key}'
        _, low, high = FIELDS[key]
        if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
            return f'{key} must be a whole number from {low} to {high}'
    return None


def rules_changed(before: dict, after: dict) -> list:
    return [k for k in list(FIELDS) + ['names'] if before.get(k) != after.get(k)]


def cell_of(lat: float, lon: float) -> tuple:
    return math.floor(lat / CELL), math.floor(lon / CELL)


def cells_around(lat: float, lon: float) -> list:
    cy, cx = cell_of(lat, lon)
    return [(cy + dy, cx + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]


# Offline maps (the owner, 16 December 2026): the phone keeps the road pieces of the driver's own region, downloaded on Wi-Fi, so the
# road's limit works without internet. The region: every cell he drove in during the last 30 days with the ring round it, and his
# city round the cell he drives in most (15 km each way). At most REGION_MAX_CELLS cells.
REGION_DAYS = 30
REGION_CITY_CELLS = 13          # 13 cells of about 1.1 km each way round the busiest cell
REGION_MAX_CELLS = 3000
REGION_BATCH = 100              # cells per download request (a few hundred KB on Wi-Fi)


def region_cells(driven: dict, city_cells: int = REGION_CITY_CELLS, cap: int = REGION_MAX_CELLS) -> list:
    """The cells of the driver's region, the ones nearest his busiest cell first. driven: {(cell_y, cell_x): points there}."""
    if not driven:
        return []
    home = max(driven, key=lambda c: (driven[c], -c[0], -c[1]))
    cells = {(home[0] + dy, home[1] + dx) for dy in range(-city_cells, city_cells + 1) for dx in range(-city_cells, city_cells + 1)}
    for cy, cx in driven:
        cells.update((cy + dy, cx + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    ordered = sorted(cells, key=lambda c: (max(abs(c[0] - home[0]), abs(c[1] - home[1])), c))
    return ordered[:cap]


# Phones from before 17 December 2026 know categories 1-6 only, and would take a new one for a white street (40 or 30) on a highway.
# They are sent the old category until they update: between cities as a highway, a turn as a main road. The new app asks for
# categories=2 (the version of the categories it knows).
FOR_OLD_APPS = {INTERCITY: HIGHWAY, RAMP: MAIN, LOOP: MAIN}


def for_app(category: int, known: int) -> int:
    return category if known >= 2 else FOR_OLD_APPS.get(category, category)


def limit_for(category: int, posted, one_way, vehicle_class: str | None, rules: dict | None = None) -> tuple:
    """(limit km/h, where it comes from): the company's number for the road's colour and the vehicle's category; 'road' on a yellow
    road, 'street' on a white one. A speed sign in the map (`posted`) is not used (the owner, 15 December 2026)."""
    r = rules or DEFAULT_RULES
    limit = r[f'{group_of(vehicle_class)}_{class_of(category, one_way)}_kmh']
    return limit, ('road' if category in YELLOW else 'street')


def _xy(lat0: float, lat: float, lon: float) -> tuple:
    """Metres east and north on a flat plane round latitude lat0 (good to well under a metre over a few kilometres)."""
    return lon * 111_320.0 * math.cos(math.radians(lat0)), lat * 110_540.0


def distance_to_piece(lat: float, lon: float, piece) -> float:
    """Metres from a point to a road piece (category, sign, one_way, lat1, lon1, lat2, lon2)."""
    px, py = _xy(lat, lat, lon)
    ax, ay = _xy(lat, piece[3], piece[4])
    bx, by = _xy(lat, piece[5], piece[6])
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def bearing(lat1, lon1, lat2, lon2) -> float:
    """Degrees clockwise from north, from the first point to the second."""
    x1, y1 = _xy(lat1, lat1, lon1)
    x2, y2 = _xy(lat1, lat2, lon2)
    return math.degrees(math.atan2(x2 - x1, y2 - y1)) % 360


def _angle(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return 360 - d if d > 180 else d


def direction_agrees(heading, piece) -> bool:
    if heading is None:
        return True
    along = bearing(piece[3], piece[4], piece[5], piece[6])
    if piece[2]:
        return _angle(heading, along) <= 45
    return _angle(heading, along) <= 45 or _angle(heading, along) >= 135


def road_of(lat: float, lon: float, heading, pieces: list, vehicle_class: str | None, rules: dict | None = None):
    """(limit, source, road class) of the road under a point, or None when it cannot be told (see the module's text)."""
    # 16 December 2026 (the owner: a service road beside the highway was given the highway's 110): the nearest road wins, not the
    # highest; only roads within TIE_M of the nearest, which the GPS cannot tell apart, go to the higher limit.
    near_main, found = False, []
    for piece in pieces:
        far = distance_to_piece(lat, lon, piece)
        if far <= NEAR_MAIN_M and piece[0] in YELLOW:
            near_main = True
        if far <= MATCH_M and direction_agrees(heading, piece):
            limit, source = limit_for(piece[0], piece[1], piece[2], vehicle_class, rules)
            found.append((far, limit, source, class_of(piece[0], piece[2])))
    if found:
        nearest = min(f[0] for f in found)
        best = max((f for f in found if f[0] <= nearest + TIE_M), key=lambda f: f[1])
        return best[1], best[2], best[3]
    if near_main:
        return None
    limit, source = limit_for(LOCAL, None, 0, vehicle_class, rules)
    return limit, source, 'street'


def judge(points: list, pieces_near, vehicle_class: str | None, rules: dict | None = None) -> list:
    """Each usable point with its road: [{'t', 'lat', 'lon', 'speed', 'limit', 'source', 'category'}] (limit None when unknown).
    `points`: (time, lat, lon, accuracy_m, speed_kmh) oldest first; `pieces_near(lat, lon)`: the road pieces round a point."""
    out, last_fix = [], None
    for t, lat, lon, accuracy, speed in points:
        if accuracy is None or accuracy > MAX_ACCURACY_M:
            continue
        heading = None
        if last_fix is not None and math.hypot(*[a - b for a, b in zip(_xy(lat, lat, lon), _xy(lat, last_fix[0], last_fix[1]))]) >= HEADING_MIN_MOVE_M:
            heading = bearing(last_fix[0], last_fix[1], lat, lon)
        if heading is not None or last_fix is None:
            last_fix = (lat, lon)
        road = road_of(lat, lon, heading, pieces_near(lat, lon), vehicle_class, rules)
        out.append({'t': t, 'lat': lat, 'lon': lon, 'speed': float(speed or 0.0), 'limit': road[0] if road else None,
                    'source': road[1] if road else 'unknown', 'category': road[2] if road else None})
    return out


def stretches(judged: list, excessive_margin: float, rules: dict | None = None, vehicle_class: str | None = None) -> list:
    """Stretches of speeding: over the limit by more than the company's margin for its hold time or longer, points at most
    MAX_GAP_SECONDS apart. An unknown point or a gap ends a stretch."""
    r = rules or DEFAULT_RULES
    g = group_of(vehicle_class)
    margin, hold = r[f'{g}_margin_kmh'], r[f'{g}_hold_seconds']
    found, run = [], []

    def close():
        if len(run) >= 2 and (run[-1]['t'] - run[0]['t']).total_seconds() >= hold:
            peak = max(run, key=lambda p: p['speed'] - p['limit'])
            over = peak['speed'] - peak['limit']
            found.append({'started_at': run[0]['t'], 'ended_at': run[-1]['t'], 'seconds': round((run[-1]['t'] - run[0]['t']).total_seconds()),
                          'peak_kmh': round(peak['speed'], 1), 'limit_kmh': peak['limit'], 'source': peak['source'],
                          'category': peak['category'] if peak['category'] in CLASSES else 'street', 'latitude': peak['lat'], 'longitude': peak['lon'],
                          'kind': 'excessive_speeding' if over > excessive_margin else 'speeding'})
        run.clear()

    for p in judged:
        if run and (p['t'] - run[-1]['t']).total_seconds() > MAX_GAP_SECONDS:
            close()
        if p['limit'] is not None and p['speed'] > p['limit'] + margin:
            run.append(p)
        else:
            close()
    close()
    return found


def coverage(judged: list) -> dict:
    """Kilometres of the trip by where the limit came from: sign, road (a yellow road's number), street (a white street's), unknown
    ('residential' stays for trips checked before the map colours)."""
    km = {'sign': 0.0, 'road': 0.0, 'residential': 0.0, 'street': 0.0, 'unknown': 0.0}
    for a, b in zip(judged, judged[1:]):
        if not 0 < (b['t'] - a['t']).total_seconds() <= 60:
            continue          # a gap (or points out of order): the distance is not known
        ax, ay = _xy(a['lat'], a['lat'], a['lon'])
        bx, by = _xy(a['lat'], b['lat'], b['lon'])
        metres = math.hypot(bx - ax, by - ay)
        if metres / (b['t'] - a['t']).total_seconds() > 70:
            continue          # faster than 250 km/h: a jump of the GPS, not driving
        km[a['source']] = km.get(a['source'], 0.0) + metres / 1000
    return {k: round(v, 3) for k, v in km.items()}


def limit_at(judged: list, at, slack_seconds: int = 5):
    """The road's limit at a moment of the trip: that of the judged point nearest in time, at most `slack_seconds` away. None when
    there is no such point or the road could not be told there (the company's general speed rule applies then)."""
    def seconds(t):
        return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()
    best = min(judged, key=lambda p: abs(seconds(p['t']) - seconds(at)), default=None)
    if best is None or abs(seconds(best['t']) - seconds(at)) > slack_seconds:
        return None
    return best['limit']


def already_flagged(stretch: dict, phone_times: list, slack_seconds: int = 5) -> bool:
    """True when the phone's own speeding event (the company's rule) falls in the stretch: the trip already has a violation there."""
    start = stretch['started_at'].timestamp() - slack_seconds
    end = stretch['ended_at'].timestamp() + slack_seconds
    return any(start <= t.timestamp() <= end for t in phone_times)


def parse_rows(text: str) -> list:
    """Road pieces from the build's CSV lines `category,sign,one_way,lat1e5,lon1e5,lat2e5,lon2e5` (ops/roads/road_data.py)."""
    out = []
    for line in text.splitlines():
        parts = line.strip().split(',')
        if len(parts) != 7:
            continue
        try:
            cat, sign, one_way, a, b, c, d = (int(x) for x in parts)
        except ValueError:
            continue
        if cat not in CATEGORIES or not 0 <= sign <= 200 or one_way not in (0, 1):
            continue
        lat1, lon1, lat2, lon2 = a / 1e5, b / 1e5, c / 1e5, d / 1e5
        if not (15 <= lat1 <= 33 and 33 <= lon1 <= 57 and 15 <= lat2 <= 33 and 33 <= lon2 <= 57):
            continue                     # outside Saudi Arabia and its neighbours: not ours
        out.append((cat, sign or None, one_way, lat1, lon1, lat2, lon2))
    return out
