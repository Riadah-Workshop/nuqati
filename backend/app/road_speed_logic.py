"""Speeding judged by the road's own limit (December 2026): the pure rules, tested without a database (test_road_speed_logic.py).
The road data is loaded by features/road_speed.py; the trips are checked by road_speed_check.py.

The owner's rule:
* streets: 80 km/h;
* main roads (primary, secondary, and trunk roads inside the big cities): 90 to 110, and 110 where the map has no sign;
* highways between cities (motorways, and trunk roads outside the big cities): 120 to 140, and 140 where the map has no sign.
A speed sign in OpenStreetMap is used when it is a believable number for a public road (80 to 140); other values in the map (6, 18,
36 km/h...) are mistakes and are not used. Trucks and buses keep their own ceiling: a heavy truck at most 80, a medium truck and a
bus at most 100, even on a 140 highway.

A violation: more than 10 km/h over the limit for 10 seconds or more ("excessive" when the company's excessive margin is passed).

Finding the road of a GPS point: only points with accuracy of 25 m or better; the main roads and highways within 30 m whose
direction agrees with the direction of travel; where several match (a highway and its ramp), the highest limit is taken, so the doubt
favours the driver. A point with no main road or highway within 100 m is on a street (80). A point with one within 100 m but none
that matches is "unknown" and never judged: a poor fix next to a highway must not become an 80 km/h violation.
"""
import math

CELL = 0.01                         # degrees; about 1.1 km. A road piece is at most 800 m long, so the 3 x 3 cells round a point hold it
STREET, MAIN, HIGHWAY = 1, 2, 3
CATEGORY_NAMES = {STREET: 'street', MAIN: 'main', HIGHWAY: 'highway'}
DEFAULT_LIMIT = {STREET: 80, MAIN: 110, HIGHWAY: 140}
RANGE = {STREET: (80, 80), MAIN: (90, 110), HIGHWAY: (120, 140)}
BELIEVABLE_SIGN = (80, 140)
CLASS_CEILING = {'HV': 80, 'MT': 100, 'BU': 100}
MARGIN_KMH = 10
HOLD_SECONDS = 10
MAX_GAP_SECONDS = 15
MAX_ACCURACY_M = 25
MATCH_M = 30
NEAR_MAIN_M = 100
HEADING_MIN_MOVE_M = 15
MODES = ('off', 'trial', 'on')
REVIEWS = ('correct', 'wrong')


def cell_of(lat: float, lon: float) -> tuple:
    return math.floor(lat / CELL), math.floor(lon / CELL)


def cells_around(lat: float, lon: float) -> list:
    cy, cx = cell_of(lat, lon)
    return [(cy + dy, cx + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]


def limit_for(category: int, posted, vehicle_class: str | None) -> tuple:
    """(limit km/h, where it comes from): 'sign' (a believable sign in the map), 'road' (the road type's default) or 'street'."""
    if category == STREET:
        limit, source = DEFAULT_LIMIT[STREET], 'street'
    elif posted and BELIEVABLE_SIGN[0] <= posted <= BELIEVABLE_SIGN[1]:
        limit, source = int(posted), 'sign'
    else:
        limit, source = DEFAULT_LIMIT.get(category, DEFAULT_LIMIT[STREET]), 'road'
    ceiling = CLASS_CEILING.get(vehicle_class or '')
    return (min(limit, ceiling) if ceiling else limit), source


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


def road_of(lat: float, lon: float, heading, pieces: list, vehicle_class: str | None):
    """(limit, source, category) of the road under a point, or None when it cannot be told (see the module's text)."""
    near_main, best = False, None
    for piece in pieces:
        far = distance_to_piece(lat, lon, piece)
        if far <= NEAR_MAIN_M:
            near_main = True
        if far <= MATCH_M and direction_agrees(heading, piece):
            limit, source = limit_for(piece[0], piece[1], vehicle_class)
            if best is None or limit > best[0]:
                best = (limit, source, piece[0])
    if best is not None:
        return best
    if near_main:
        return None
    limit, source = limit_for(STREET, None, vehicle_class)
    return limit, source, STREET


def judge(points: list, pieces_near, vehicle_class: str | None) -> list:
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
        road = road_of(lat, lon, heading, pieces_near(lat, lon), vehicle_class)
        out.append({'t': t, 'lat': lat, 'lon': lon, 'speed': float(speed or 0.0), 'limit': road[0] if road else None,
                    'source': road[1] if road else 'unknown', 'category': road[2] if road else None})
    return out


def stretches(judged: list, excessive_margin: float) -> list:
    """Stretches of speeding: over the limit by more than MARGIN_KMH for HOLD_SECONDS or longer, points at most MAX_GAP_SECONDS apart.
    An unknown point or a gap ends a stretch."""
    found, run = [], []

    def close():
        if len(run) >= 2 and (run[-1]['t'] - run[0]['t']).total_seconds() >= HOLD_SECONDS:
            peak = max(run, key=lambda p: p['speed'] - p['limit'])
            over = peak['speed'] - peak['limit']
            found.append({'started_at': run[0]['t'], 'ended_at': run[-1]['t'], 'seconds': round((run[-1]['t'] - run[0]['t']).total_seconds()),
                          'peak_kmh': round(peak['speed'], 1), 'limit_kmh': peak['limit'], 'source': peak['source'],
                          'category': CATEGORY_NAMES.get(peak['category'], 'street'), 'latitude': peak['lat'], 'longitude': peak['lon'],
                          'kind': 'excessive_speeding' if over > excessive_margin else 'speeding'})
        run.clear()

    for p in judged:
        if run and (p['t'] - run[-1]['t']).total_seconds() > MAX_GAP_SECONDS:
            close()
        if p['limit'] is not None and p['speed'] > p['limit'] + MARGIN_KMH:
            run.append(p)
        else:
            close()
    close()
    return found


def coverage(judged: list) -> dict:
    """Kilometres of the trip by where the limit came from: sign, road (type's default), street, unknown."""
    km = {'sign': 0.0, 'road': 0.0, 'street': 0.0, 'unknown': 0.0}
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
        if cat not in (MAIN, HIGHWAY) or not 0 <= sign <= 200 or one_way not in (0, 1):
            continue
        lat1, lon1, lat2, lon2 = a / 1e5, b / 1e5, c / 1e5, d / 1e5
        if not (15 <= lat1 <= 33 and 33 <= lon1 <= 57 and 15 <= lat2 <= 33 and 33 <= lon2 <= 57):
            continue                     # outside Saudi Arabia and its neighbours: not ours
        out.append((cat, sign or None, one_way, lat1, lon1, lat2, lon2))
    return out
