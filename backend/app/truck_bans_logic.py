"""Truck ban times (the owner, 20 December 2026): the hours when trucks may not enter a city or use a road, as the General
Directorate of Traffic (Muroor) announces them, and the alerts the truck driver gets from them. The rules that need no database
(test_truck_bans_logic.py); the routes are in features/truck_bans.py and the phone's copy of the time rules is in
driver_app/nuqati_driver_help.dart (nuqatiTruckBan...).

A rule:

* name_en / name_ar   what the driver hears and the manager reads ("Riyadh: truck ban")
* group               the place it belongs to ("riyadh", "jeddah", "eastern"); a seasonal rule (Ramadan) pauses the group's
                      ordinary rules while its dates last, because Muroor's Ramadan table replaces the ordinary one
* area                {'kind': 'polygon', 'points': [[lat, lon], ...]} a city, or {'kind': 'road', 'points': [...], 'width_m': 60}
                      a road banned along a line
* days                0 Sunday ... 6 Saturday, the days a window starts on
* windows             [['06:00', '23:00'], ...] in Riyadh time; an end at or before the start runs past midnight
* audience            'normal' (every truck except service trucks), 'service' (service trucks only), 'all' (both)
* valid_from/valid_to optional dates (a Ramadan table); seasonal marks such a table
* enabled, note       a rule can be kept off until checked; the note says where it comes from

A truck is a vehicle of class HV (heavy) or MT (medium). Its role on the dashboard: 'normal', 'service' (service trucks: their own,
shorter ban), or 'exempt' (water tankers, refuse compactors, trucks with a permit: never alerted).

National rules (company None) are kept by the Super Admin for every company; a company may turn one off for itself and add its own.
Entering a banned area during its ban is recorded for the manager; it counts in the driver's score only when the company turns
that on (TRUCK_BAN_POINTS each, like phone use)."""
from datetime import date, datetime, time, timedelta, timezone
import math

from . import places_logic as places

RIYADH = timezone(timedelta(hours=3))
TRUCK_CLASSES = ('HV', 'MT')
ROLES = ('normal', 'service', 'exempt')
AUDIENCES = ('normal', 'service', 'all')
TRUCK_BAN_POINTS = 5
MAX_POINTS = 400


class BanError(ValueError):
    pass


def _clock(text: str) -> int:
    """'06:30' -> minutes after midnight; '24:00' is allowed as an end."""
    if not isinstance(text, str) or len(text) != 5 or text[2] != ':':
        raise BanError(f'Time must be HH:MM: {text!r}')
    try:
        hours, minutes = int(text[:2]), int(text[3:])
    except ValueError:
        raise BanError(f'Time must be HH:MM: {text!r}') from None
    if not (0 <= hours <= 24 and 0 <= minutes < 60) or (hours == 24 and minutes):
        raise BanError(f'Time must be HH:MM: {text!r}')
    return hours * 60 + minutes


def _points(raw, least: int) -> list:
    if not isinstance(raw, list) or not least <= len(raw) <= MAX_POINTS:
        raise BanError(f'The area needs {least} to {MAX_POINTS} points')
    out = []
    for pair in raw:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise BanError('Each point is [latitude, longitude]')
        lat, lon = pair
        if isinstance(lat, bool) or isinstance(lon, bool) or not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            raise BanError('Each point is [latitude, longitude]')
        if not (15 <= lat <= 33 and 34 <= lon <= 56):
            raise BanError('Points must be in Saudi Arabia')
        out.append([round(float(lat), 6), round(float(lon), 6)])
    return out


def clean_rule(raw) -> dict:
    """A rule as saved, checked."""
    if not isinstance(raw, dict):
        raise BanError('A rule is required')
    names = {}
    for key in ('name_en', 'name_ar'):
        value = str(raw.get(key) or '').strip()
        if not 2 <= len(value) <= 120:
            raise BanError(f'{key} is required (up to 120 letters)')
        names[key] = value
    group = str(raw.get('group') or '').strip().lower()
    if not 2 <= len(group) <= 40 or not all(c.isalnum() or c in '-_' for c in group):
        raise BanError('group is a short name such as riyadh')
    area = raw.get('area')
    if not isinstance(area, dict) or area.get('kind') not in ('polygon', 'road'):
        raise BanError("area.kind must be 'polygon' or 'road'")
    if area['kind'] == 'polygon':
        clean_area = {'kind': 'polygon', 'points': _points(area.get('points'), 3)}
    else:
        width = area.get('width_m', 60)
        if isinstance(width, bool) or not isinstance(width, (int, float)) or not 20 <= width <= 500:
            raise BanError('width_m must be 20 to 500')
        clean_area = {'kind': 'road', 'points': _points(area.get('points'), 2), 'width_m': int(width)}
    days = raw.get('days')
    if not isinstance(days, list) or not days or any(isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 6 for d in days):
        raise BanError('days are 0 (Sunday) to 6 (Saturday)')
    windows = raw.get('windows')
    if not isinstance(windows, list) or not 1 <= len(windows) <= 6:
        raise BanError('1 to 6 time windows are needed')
    clean_windows = []
    for window in windows:
        if not isinstance(window, (list, tuple)) or len(window) != 2:
            raise BanError("A window is ['HH:MM', 'HH:MM']")
        start, end = _clock(window[0]), _clock(window[1])
        if start == 24 * 60 or start == end:
            raise BanError('A window must have a length')
        clean_windows.append([window[0], window[1]])
    audience = raw.get('audience', 'normal')
    if audience not in AUDIENCES:
        raise BanError(f"audience must be one of {', '.join(AUDIENCES)}")
    valid = {}
    for key in ('valid_from', 'valid_to'):
        value = raw.get(key)
        if value in (None, ''):
            valid[key] = None
            continue
        try:
            valid[key] = date.fromisoformat(str(value)).isoformat()
        except ValueError:
            raise BanError(f'{key} must be a date (YYYY-MM-DD)') from None
    if valid['valid_from'] and valid['valid_to'] and valid['valid_from'] > valid['valid_to']:
        raise BanError('valid_from must be before valid_to')
    note = str(raw.get('note') or '').strip()[:300]
    # each truck class has its own list (20 December 2026); a rule without a class (only from before then) is for both
    vehicle_class = raw.get('vehicle_class')
    if vehicle_class not in (None, '', *TRUCK_CLASSES):
        raise BanError('vehicle_class must be HV or MT')
    # the country and the cities the rule covers (20 December 2026): a company is shown the bans of its sites' cities
    country = str(raw.get('country') or 'SA').upper()
    if country not in places.COUNTRIES:
        raise BanError('country must be a known country code')
    cities = raw.get('cities') or []
    if not isinstance(cities, list) or len(cities) > 20 or any(not places.city_ok(c, country) for c in cities):
        raise BanError('cities must be cities of the rule\'s country')
    return {**names, 'vehicle_class': vehicle_class or None, 'country': country, 'cities': sorted(set(cities)), 'group': group, 'area': clean_area, 'days': sorted(set(days)), 'windows': clean_windows, 'audience': audience,
            **valid, 'seasonal': bool(raw.get('seasonal', False)), 'enabled': bool(raw.get('enabled', True)), 'note': note}


def is_truck(vehicle_class) -> bool:
    return vehicle_class in TRUCK_CLASSES


def applies(rule: dict, role: str, vehicle_class=None) -> bool:
    """Is this truck (by its role and class) under this rule? An exempt truck never is."""
    if role == 'exempt':
        return False
    if vehicle_class is not None and rule.get('vehicle_class') not in (None, vehicle_class):
        return False
    audience = rule.get('audience', 'normal')
    return audience == 'all' or audience == role


def _in_dates(rule: dict, day: date) -> bool:
    start, end = rule.get('valid_from'), rule.get('valid_to')
    return (not start or day.isoformat() >= start) and (not end or day.isoformat() <= end)


def active_rules(rules, day: date) -> list:
    """The rules that count on this day: enabled, within their dates, and an ordinary rule not paused by a seasonal one of its group."""
    live = [r for r in rules if r.get('enabled', True) and _in_dates(r, day)]
    seasonal_groups = {r['group'] for r in live if r.get('seasonal')}
    return [r for r in live if r.get('seasonal') or r['group'] not in seasonal_groups]


def _sunday_index(day: date) -> int:
    return (day.weekday() + 1) % 7


def banned_at(rule: dict, moment: datetime) -> bool:
    """Is the rule's ban on at this moment (Riyadh time)? A window that runs past midnight belongs to the day it starts on."""
    local = moment.astimezone(RIYADH)
    minute = local.hour * 60 + local.minute
    today, yesterday = local.date(), local.date() - timedelta(days=1)
    for start_text, end_text in rule['windows']:
        start, end = _clock(start_text), _clock(end_text)
        overnight = end <= start
        if _sunday_index(today) in rule['days'] and _in_dates(rule, today):
            if start <= minute < (24 * 60 if overnight else end):
                return True
        if overnight and _sunday_index(yesterday) in rule['days'] and _in_dates(rule, yesterday) and minute < end:
            return True
    return False


def minutes_until_ban(rule: dict, moment: datetime, horizon: int = 120):
    """Minutes until the ban starts (0 = on now), or None if it does not start within `horizon` minutes."""
    for step in range(0, horizon + 1):
        if banned_at(rule, moment + timedelta(minutes=step)):
            return step
    return None


def ban_ends_at(rule: dict, moment: datetime):
    """When the ban that is on now ends (Riyadh time), at most a day ahead; None when it is not on."""
    if not banned_at(rule, moment):
        return None
    local = moment.astimezone(RIYADH).replace(second=0, microsecond=0)
    for step in range(1, 24 * 60 + 1):
        if not banned_at(rule, local + timedelta(minutes=step)):
            return local + timedelta(minutes=step)
    return None


def _inside_polygon(lat: float, lon: float, points) -> bool:
    inside = False
    j = len(points) - 1
    for i in range(len(points)):
        yi, xi = points[i]
        yj, xj = points[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _metres(lat1, lon1, lat2, lon2) -> float:
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return 6371000 * math.hypot(x, y)


def distance_m(lat: float, lon: float, area: dict) -> float:
    """0 inside the area; otherwise the distance to its edge (a road: to its line, less half its width)."""
    points = area['points']
    if area['kind'] == 'polygon' and _inside_polygon(lat, lon, points):
        return 0.0
    ring = points + [points[0]] if area['kind'] == 'polygon' else points
    best = float('inf')
    for (a_lat, a_lon), (b_lat, b_lon) in zip(ring, ring[1:]):
        scale = math.cos(math.radians(lat))
        ax, ay, bx, by, px, py = a_lon * scale, a_lat, b_lon * scale, b_lat, lon * scale, lat
        dx, dy = bx - ax, by - ay
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        best = min(best, _metres(lat, lon, ay + t * dy, (ax + t * dx) / scale))
    if area['kind'] == 'road':
        return max(0.0, best - area.get('width_m', 60) / 2)
    return best


def inside(lat: float, lon: float, area: dict) -> bool:
    return distance_m(lat, lon, area) == 0.0


# ---- national rules, as published by Muroor (seeded by migration 0040; the Super Admin keeps them up to date) -------------------

_BOXES = {  # the cities' boxes (south, west, north, east), as ops/roads/road_data_logic.py CITY_BOXES
    'riyadh': (24.40, 46.40, 25.05, 47.05),
    'jeddah': (21.25, 39.05, 21.90, 39.40),
    'eastern': (26.15, 49.90, 26.55, 50.25),
}


def _box(group: str) -> dict:
    s, w, n, e = _BOXES[group]
    return {'kind': 'polygon', 'points': [[s, w], [s, e], [n, e], [n, w]]}


SUN_THU, FRI_SAT = [0, 1, 2, 3, 4], [5, 6]


def national_rules(ramadan: tuple, riyadh_second: tuple) -> list:
    """The rules to start with. `ramadan` is (first, last day) of Ramadan 1448, `riyadh_second` (19 Ramadan, 5 Shawwal), both
    Gregorian ISO dates, worked out from the Umm al-Qura calendar by the migration."""
    riyadh_note = 'Muroor (published August 2023). Check against the latest announcement on @eMoroor before relying on it.'
    jeddah_note = 'Muroor (published September 2020). Check against the latest announcement on @eMoroor before relying on it.'
    ramadan_note = 'Muroor Ramadan table (as announced for Ramadan 1445-1447); check the Ramadan 1448 announcement.'
    road_note = 'Line drawn approximately: check it on the map, then turn it on.'
    r1, r_end = ramadan
    r19, shawwal5 = riyadh_second
    first18 = (date.fromisoformat(r19) - timedelta(days=1)).isoformat()
    rules = [
        # Riyadh, ordinary days
        dict(name_en='Riyadh: truck ban', name_ar='الرياض: منع الشاحنات', group='riyadh', area=_box('riyadh'), days=SUN_THU,
             windows=[['06:00', '23:00']], audience='normal', note=riyadh_note),
        dict(name_en='Riyadh: truck ban', name_ar='الرياض: منع الشاحنات', group='riyadh', area=_box('riyadh'), days=FRI_SAT,
             windows=[['14:00', '02:00']], audience='normal', note=riyadh_note),
        dict(name_en='Riyadh: service truck ban', name_ar='الرياض: منع الشاحنات الخدمية', group='riyadh', area=_box('riyadh'),
             days=SUN_THU, windows=[['06:00', '09:00'], ['15:00', '18:00']], audience='service', note=riyadh_note),
        dict(name_en='Riyadh: service truck ban', name_ar='الرياض: منع الشاحنات الخدمية', group='riyadh', area=_box('riyadh'),
             days=FRI_SAT, windows=[['16:00', '22:00']], audience='service', note=riyadh_note),
        # Riyadh roads banned all day (approximate lines, off until checked)
        dict(name_en='King Fahd Road: no trucks', name_ar='طريق الملك فهد: ممنوع على الشاحنات', group='riyadh-roads',
             area={'kind': 'road', 'width_m': 80, 'points': [[24.8110, 46.6265], [24.7740, 46.6560], [24.7290, 46.6750],
                                                             [24.6900, 46.6860], [24.6500, 46.7010], [24.6120, 46.7120]]},
             days=SUN_THU + FRI_SAT, windows=[['00:00', '24:00']], audience='all', enabled=False, note=road_note),
        dict(name_en='Makkah Road (Khurais): no trucks', name_ar='طريق مكة (خريص): ممنوع على الشاحنات', group='riyadh-roads',
             area={'kind': 'road', 'width_m': 80, 'points': [[24.6700, 46.6250], [24.6790, 46.6650], [24.6900, 46.7100],
                                                             [24.7000, 46.7550], [24.7130, 46.8000]]},
             days=SUN_THU + FRI_SAT, windows=[['00:00', '24:00']], audience='all', enabled=False, note=road_note),
        # Jeddah, ordinary days (desalination tankers and refuse compactors are exempt: role 'exempt')
        dict(name_en='Jeddah: truck ban', name_ar='جدة: منع الشاحنات', group='jeddah', area=_box('jeddah'), days=[0, 1, 2, 3],
             windows=[['06:00', '09:00'], ['12:00', '22:00']], audience='all', note=jeddah_note),
        dict(name_en='Jeddah: truck ban', name_ar='جدة: منع الشاحنات', group='jeddah', area=_box('jeddah'), days=[4],
             windows=[['06:00', '09:00'], ['12:00', '01:00']], audience='all', note=jeddah_note),
        dict(name_en='Jeddah: truck ban', name_ar='جدة: منع الشاحنات', group='jeddah', area=_box('jeddah'), days=[5],
             windows=[['16:00', '01:00']], audience='all', note=jeddah_note),
        dict(name_en='Jeddah: truck ban', name_ar='جدة: منع الشاحنات', group='jeddah', area=_box('jeddah'), days=[6],
             windows=[['16:00', '22:00']], audience='all', note=jeddah_note),
        # Ramadan 1448
        dict(name_en='Riyadh: truck ban (Ramadan)', name_ar='الرياض: منع الشاحنات (رمضان)', group='riyadh', area=_box('riyadh'),
             days=SUN_THU, windows=[['08:00', '01:00']], audience='normal', valid_from=r1, valid_to=first18, seasonal=True, note=ramadan_note),
        dict(name_en='Riyadh: truck ban (Ramadan)', name_ar='الرياض: منع الشاحنات (رمضان)', group='riyadh', area=_box('riyadh'),
             days=FRI_SAT, windows=[['15:00', '02:00']], audience='normal', valid_from=r1, valid_to=first18, seasonal=True, note=ramadan_note),
        dict(name_en='Riyadh: service truck ban (Ramadan)', name_ar='الرياض: منع الشاحنات الخدمية (رمضان)', group='riyadh',
             area=_box('riyadh'), days=SUN_THU, windows=[['08:00', '11:00'], ['15:00', '18:00']], audience='service',
             valid_from=r1, valid_to=first18, seasonal=True, note=ramadan_note),
        dict(name_en='Riyadh: service truck ban (Ramadan)', name_ar='الرياض: منع الشاحنات الخدمية (رمضان)', group='riyadh',
             area=_box('riyadh'), days=FRI_SAT, windows=[['16:00', '22:00']], audience='service',
             valid_from=r1, valid_to=first18, seasonal=True, note=ramadan_note),
        dict(name_en='Riyadh: truck ban (end of Ramadan)', name_ar='الرياض: منع الشاحنات (آخر رمضان)', group='riyadh',
             area=_box('riyadh'), days=SUN_THU + FRI_SAT, windows=[['17:00', '01:00']], audience='normal',
             valid_from=r19, valid_to=shawwal5, seasonal=True, note=ramadan_note),
        dict(name_en='Jeddah: truck ban (Ramadan)', name_ar='جدة: منع الشاحنات (رمضان)', group='jeddah', area=_box('jeddah'),
             days=[0, 1, 2, 3], windows=[['09:00', '19:00'], ['21:00', '01:00']], audience='all', valid_from=r1, valid_to=r_end,
             seasonal=True, note=ramadan_note),
        dict(name_en='Jeddah: truck ban (Ramadan)', name_ar='جدة: منع الشاحنات (رمضان)', group='jeddah', area=_box('jeddah'),
             days=[4], windows=[['09:00', '19:00'], ['21:00', '03:00']], audience='all', valid_from=r1, valid_to=r_end,
             seasonal=True, note=ramadan_note),
        dict(name_en='Jeddah: truck ban (Ramadan)', name_ar='جدة: منع الشاحنات (رمضان)', group='jeddah', area=_box('jeddah'),
             days=[5], windows=[['16:00', '19:00'], ['21:00', '03:00']], audience='all', valid_from=r1, valid_to=r_end,
             seasonal=True, note=ramadan_note),
        dict(name_en='Jeddah: truck ban (Ramadan)', name_ar='جدة: منع الشاحنات (رمضان)', group='jeddah', area=_box('jeddah'),
             days=[6], windows=[['16:00', '19:00'], ['21:00', '01:00']], audience='all', valid_from=r1, valid_to=r_end,
             seasonal=True, note=ramadan_note),
        dict(name_en='Dammam, Khobar, Dhahran: truck ban (Ramadan)', name_ar='الدمام والخبر والظهران: منع الشاحنات (رمضان)',
             group='eastern', area=_box('eastern'), days=SUN_THU, windows=[['09:00', '11:00'], ['15:00', '18:00'], ['21:00', '24:00']],
             audience='all', valid_from=r1, valid_to=r_end, seasonal=True, note=ramadan_note),
        dict(name_en='Dammam, Khobar, Dhahran: truck ban (Ramadan)', name_ar='الدمام والخبر والظهران: منع الشاحنات (رمضان)',
             group='eastern', area=_box('eastern'), days=FRI_SAT, windows=[['15:00', '18:00'], ['21:00', '24:00']],
             audience='all', valid_from=r1, valid_to=r_end, seasonal=True, note=ramadan_note),
    ]
    return [clean_rule({**r, 'cities': places.rule_cities(r)}) for r in rules]

