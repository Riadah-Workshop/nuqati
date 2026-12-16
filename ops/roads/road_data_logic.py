"""The road pieces Nuqati's speed rule needs, from OpenStreetMap: the pure rules (tested in backend/test_road_data_logic.py).
road_data.py reads the map file with osmium and writes the pieces; the server loads them (backend/app/features/road_speed.py).

Kept, with the category the server gives its limit by; since 15 December 2026 the categories follow the map's colours (each company
sets the number and the name of each colour):

* highway (3), dark yellow: motorway (and its ramps);
* trunk (5), less dark yellow: trunk (and its ramps), in the cities and between them;
* main (2), yellow: primary, secondary (and their ramps);
* residential (1): residential and living streets; street (4): tertiary and unclassified roads (and tertiary ramps), and service roads
  marked one way (the frontage roads beside the highways). White on the map: the server's number follows the one-way arrows.
Other service roads (car parks, yards), tracks and paths are left out: a point there is on "other streets" (white) on the server.

Each road is simplified (points closer than 5 m to the straight line are dropped) and cut into pieces of at most 800 m. One line per
piece: `category,sign,one_way,lat1e5,lon1e5,lat2e5,lon2e5` (category 1 residential, 2 main, 3 highway, 4 street, 5 trunk, 6 divided
street; sign 0 when the map has none; one way 1 or 0;
coordinates in 1e-5 degrees, about a metre).
"""
import math

from coverage_logic import posted_limit, road_type

RESIDENTIAL, MAIN, HIGHWAY, LOCAL, TRUNK, DIVIDED = 1, 2, 3, 4, 5, 6
WHITE = (RESIDENTIAL, LOCAL)
PAIR_M = 40.0          # a one-way white street with one going the other way within 40 m is one divided street (two carriageways)
PAIR_ANGLE = 30.0      # "the other way": within 30 degrees of opposite
SIMPLIFY_M = 5.0
MAX_PIECE_M = 800.0

# The big cities, as boxes (south, west, north, east). Until December 2026 a trunk road inside one was a city main road; trunk roads
# now have their own colour everywhere, and the boxes stay for in_city().
CITY_BOXES = (
    (24.40, 46.40, 25.05, 47.05),   # Riyadh
    (21.25, 39.05, 21.90, 39.40),   # Jeddah
    (21.30, 39.70, 21.55, 39.98),   # Makkah
    (24.35, 39.45, 24.60, 39.75),   # Madinah
    (26.15, 49.90, 26.55, 50.25),   # Dammam / Khobar
    (21.20, 40.30, 21.35, 40.50),   # Taif
    (18.15, 42.40, 18.35, 42.65),   # Abha / Khamis Mushait
    (26.25, 43.85, 26.45, 44.10),   # Buraidah
    (28.30, 36.45, 28.45, 36.65),   # Tabuk
    (27.45, 41.60, 27.60, 41.75),   # Hail
    (16.85, 42.50, 16.95, 42.60),   # Jazan
    (17.45, 44.10, 17.60, 44.25),   # Najran
)


def in_city(lat: float, lon: float) -> bool:
    return any(s <= lat <= n and w <= lon <= e for s, w, n, e in CITY_BOXES)


def category(highway, lat: float, lon: float, one_way_road: bool = False) -> int | None:
    kind = road_type(highway)
    if kind == 'motorway':
        return HIGHWAY
    if kind == 'trunk':
        return TRUNK
    if kind in ('primary', 'secondary'):
        return MAIN
    if kind in ('residential', 'living_street'):
        return RESIDENTIAL
    if kind in ('tertiary', 'unclassified'):
        return LOCAL
    if kind == 'service' and one_way_road:
        return LOCAL          # a frontage road beside a highway: white with arrows on the map
    return None


def one_way(tags: dict) -> tuple:
    """(one way, reversed): OpenStreetMap's oneway tag, with motorways and roundabouts one way unless tagged otherwise."""
    value = str(tags.get('oneway') or '').lower()
    if value == '-1':
        return True, True
    if value in ('yes', 'true', '1'):
        return True, False
    if value == 'no':
        return False, False
    highway = str(tags.get('highway') or '')
    return (highway in ('motorway', 'motorway_link') or tags.get('junction') in ('roundabout', 'circular')), False


def _xy(lat0, lat, lon):
    return lon * 111_320.0 * math.cos(math.radians(lat0)), lat * 110_540.0


def _off_line(p, a, b, lat0) -> float:
    px, py = _xy(lat0, *p)
    ax, ay = _xy(lat0, *a)
    bx, by = _xy(lat0, *b)
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify(points: list, tolerance: float = SIMPLIFY_M) -> list:
    """Douglas-Peucker on (lat, lon) points, without recursion (long desert roads have thousands of points)."""
    if len(points) <= 2:
        return list(points)
    lat0 = points[0][0]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        far, index = 0.0, None
        for i in range(first + 1, last):
            d = _off_line(points[i], points[first], points[last], lat0)
            if d > far:
                far, index = d, i
        if index is not None and far > tolerance:
            keep[index] = True
            stack += [(first, index), (index, last)]
    return [p for p, k in zip(points, keep) if k]


def pieces(points: list, max_m: float = MAX_PIECE_M) -> list:
    """Consecutive pairs of points, a long one cut into equal parts of at most max_m."""
    out = []
    for a, b in zip(points, points[1:]):
        ax, ay = _xy(a[0], *a)
        bx, by = _xy(a[0], *b)
        parts = max(1, math.ceil(math.hypot(bx - ax, by - ay) / max_m))
        for i in range(parts):
            f1, f2 = i / parts, (i + 1) / parts
            out.append(((a[0] + (b[0] - a[0]) * f1, a[1] + (b[1] - a[1]) * f1), (a[0] + (b[0] - a[0]) * f2, a[1] + (b[1] - a[1]) * f2)))
    return out


def lines(tags: dict, points: list) -> list:
    """The output lines for one road, or [] when it is not a main road or highway (or is private)."""
    if len(points) < 2 or tags.get('access') in ('private', 'no'):
        return []
    lat, lon = points[len(points) // 2]
    single, backwards = one_way(tags)
    cat = category(tags.get('highway'), lat, lon, single)
    if cat is None:
        return []
    if backwards:
        points = list(reversed(points))
    sign = posted_limit(tags.get('maxspeed')) or 0
    out = []
    for a, b in pieces(simplify(points)):
        out.append(f'{cat},{sign},{int(single)},{round(a[0] * 1e5)},{round(a[1] * 1e5)},{round(b[0] * 1e5)},{round(b[1] * 1e5)}')
    return out


def _bearing(a, b) -> float:
    lat0 = (a[0] + b[0]) / 2
    (ax, ay), (bx, by) = _xy(lat0, *a), _xy(lat0, *b)
    return math.degrees(math.atan2(bx - ax, by - ay)) % 360


def _across(p, a, b, lat0):
    """Metres from p to the piece a-b, or None when p is not beside it (its foot falls outside the piece)."""
    px, py = _xy(lat0, p[0], p[1])
    ax, ay = _xy(lat0, a[0], a[1])
    bx, by = _xy(lat0, b[0], b[1])
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    if length == 0:
        return None
    t = ((px - ax) * dx + (py - ay) * dy) / length
    if not 0.0 <= t <= 1.0:
        return None
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def pair_divided(out: list) -> list:
    """The owner's rule of 15 December 2026: a white one-way street with another white one-way street going the other way beside it
    (within 40 m) is one divided street, category 6 (60 km/h by default); alone it stays a one-way street (40); both ways, 30.
    Takes and returns the lines of lines(); a piece is divided when its middle is beside a piece going the other way."""
    pieces_ = []
    for text in out:
        cat, sign, single, a, b, c, d = (int(x) for x in text.split(','))
        pieces_.append([cat, sign, single, (a / 1e5, b / 1e5), (c / 1e5, d / 1e5)])
    grid: dict = {}
    for i, (cat, _, single, a, b) in enumerate(pieces_):
        if cat in WHITE and single:
            for lat in range(int(min(a[0], b[0]) * 1000) - 1, int(max(a[0], b[0]) * 1000) + 2):
                for lon in range(int(min(a[1], b[1]) * 1000) - 1, int(max(a[1], b[1]) * 1000) + 2):
                    grid.setdefault((lat, lon), []).append(i)
    for i, piece in enumerate(pieces_):
        cat, _, single, a, b = piece
        if cat not in WHITE or not single:
            continue
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        heading = _bearing(a, b)
        for j in grid.get((int(middle[0] * 1000), int(middle[1] * 1000)), []):
            if j == i:
                continue
            _, _, _, oa, ob = pieces_[j]
            turn = abs((_bearing(oa, ob) - heading + 180) % 360 - 180)
            far = _across(middle, oa, ob, middle[0])
            if turn >= 180 - PAIR_ANGLE and far is not None and far <= PAIR_M:
                piece[0] = DIVIDED
                break
    return [f'{cat},{sign},{single},{round(a[0] * 1e5)},{round(a[1] * 1e5)},{round(b[0] * 1e5)},{round(b[1] * 1e5)}'
            for cat, sign, single, a, b in pieces_]
