"""Journey management, step 1 (31 December 2026, the owner): a journey is asked for before the vehicle moves, the system works out
how risky it is, and the risk decides who must approve it. No database here, so the rules are tested without one
(test_journey_logic.py). The routes are in features/journeys.py.

* The eligibility gate looks at what Nuqati already knows (documents, services, driving hours, the driver's link to the vehicle).
  Each company chooses per check: 'block' (the journey cannot be asked for), 'warn' (it can, and the approver sees the warning) or
  'off'.
* The risk assessment adds the points of every factor that applies, in three groups (driver, journey, vehicle), as journey risk
  tools do. A company switches factors on and off and changes their points.
* The total gives a level: low, medium or high (the company's two limits). The level gives the approval route:
  'auto' (approved at once), 'one' (one manager), 'admin' (the company admin) or 'two' (a manager, then the company admin).
* Nobody approves his own request unless the company allows it, and the two approvals of a 'two' route are two people.

Nothing here changes a driver's score.
"""
from datetime import datetime, timedelta, timezone

RIYADH = timezone(timedelta(hours=3))

LEVELS = ('low', 'medium', 'high')
ROUTES = ('auto', 'one', 'admin', 'two')
GATES = ('documents', 'maintenance', 'driving_hours')
GATE_MODES = ('block', 'warn', 'off')
ROADS = ('paved', 'unpaved', 'offroad')
WEATHER = ('clear', 'dust', 'fog', 'rain')
CARGO = ('none', 'general', 'hazardous', 'oversize')
HEAVY_CLASSES = ('MT', 'HV', 'BU')

STATUSES = ('requested', 'approved', 'rejected', 'cancelled', 'in_progress', 'completed')
OPEN = ('requested', 'approved', 'in_progress')      # a driver or a vehicle is in one open journey at a time

MAX_HOURS = 72            # the longest journey that can be planned
MAX_DAYS_AHEAD = 60
LATE_START_MIN = 15       # a journey may be asked for up to this long after its planned start
MAX_POINTS = 100
MAX_PASSENGERS = 80
SMALL_HOURS = (120, 360)  # 02:00 to 06:00, when falling asleep is most likely

# id: (group, points, English, Arabic)
FACTORS = {
    'driver_score_low': ('driver', 15, 'Driver\'s safety score is low', 'درجة سلامة السائق منخفضة'),
    'driver_document_expiring': ('driver', 5, 'A driver document expires soon', 'مستند للسائق ينتهي قريباً'),
    'long_drive': ('journey', 10, 'Longer than one driving period (a break is needed)', 'أطول من فترة قيادة واحدة (تلزم استراحة)'),
    'very_long_drive': ('journey', 20, 'Longer than a day\'s driving limit', 'أطول من حد القيادة اليومي'),
    'night': ('journey', 15, 'Driving at night', 'قيادة ليلية'),
    'small_hours': ('journey', 10, 'Driving between 2 and 6 in the morning', 'قيادة بين 2 و6 صباحاً'),
    'road_unpaved': ('journey', 15, 'Unpaved road', 'طريق غير معبد'),
    'road_offroad': ('journey', 25, 'Off-road or desert', 'خارج الطرق أو صحراء'),
    'no_coverage': ('journey', 15, 'Part of the way has no mobile coverage', 'جزء من الطريق بلا تغطية'),
    'bad_weather': ('journey', 15, 'Dust, fog or rain', 'غبار أو ضباب أو مطر'),
    'lone_remote': ('journey', 10, 'Alone in a remote area', 'منفرد في منطقة نائية'),
    'heavy_vehicle': ('vehicle', 10, 'Truck or bus', 'شاحنة أو حافلة'),
    'cargo_hazardous': ('vehicle', 25, 'Hazardous cargo', 'حمولة خطرة'),
    'cargo_oversize': ('vehicle', 15, 'Oversize cargo', 'حمولة زائدة الأبعاد'),
    'passengers': ('vehicle', 5, 'Carries passengers', 'يحمل ركاباً'),
    'vehicle_document_expiring': ('vehicle', 5, 'A vehicle document expires soon', 'مستند للمركبة ينتهي قريباً'),
}
GROUPS = ('driver', 'journey', 'vehicle')
GATE_NAMES = {
    'documents': ('Expired documents', 'مستندات منتهية'),
    'maintenance': ('Overdue service', 'صيانة متأخرة'),
    'driving_hours': ('Longer than the daily driving limit', 'أطول من حد القيادة اليومي'),
}
ROUTE_NAMES = {
    'auto': ('Approved automatically', 'اعتماد تلقائي'),
    'one': ('One manager', 'مدير واحد'),
    'admin': ('The company admin', 'مدير الشركة'),
    'two': ('A manager, then the company admin', 'مدير ثم مدير الشركة'),
}


def setting_key(company_id: int) -> str:
    return f'journeys:{company_id}'


def default_settings() -> dict:
    return {'enabled': False, 'self_approval': False, 'night_from_min': 19 * 60, 'night_to_min': 5 * 60, 'low_score_below': 80,
            'bands': {'medium': 20, 'high': 45},
            'routes': {'low': 'auto', 'medium': 'one', 'high': 'two'},
            'gates': {'documents': 'block', 'maintenance': 'warn', 'driving_hours': 'warn'},
            'factors': {name: {'on': True, 'points': spec[1]} for name, spec in FACTORS.items()}}


def _whole(value, low: int, high: int):
    """`value` as a whole number inside the limits, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        return None
    return int(value) if low <= value <= high else None


def problem(payload) -> str | None:
    """What is wrong with a settings change (any part may be left out), or None."""
    if not isinstance(payload, dict):
        return 'Settings must be an object'
    unknown = set(payload) - set(default_settings())
    if unknown:
        return 'Unknown setting: ' + sorted(unknown)[0]
    for name in ('enabled', 'self_approval'):
        if name in payload and not isinstance(payload[name], bool):
            return f'{name} must be true or false'
    for name in ('night_from_min', 'night_to_min'):
        if name in payload and _whole(payload[name], 0, 1439) is None:
            return 'Night hours must be a time of day'
    if 'low_score_below' in payload and _whole(payload['low_score_below'], 0, 100) is None:
        return 'The low score limit must be 0 to 100'
    bands = payload.get('bands')
    if bands is not None:
        if not isinstance(bands, dict) or set(bands) - {'medium', 'high'}:
            return 'Risk limits must be medium and high'
        if any(_whole(v, 1, 1000) is None for v in bands.values()):
            return 'A risk limit must be a whole number from 1 to 1000'
    routes = payload.get('routes')
    if routes is not None:
        if not isinstance(routes, dict) or set(routes) - set(LEVELS):
            return 'Approval routes are set for low, medium and high'
        if any(v not in ROUTES for v in routes.values()):
            return 'Unknown approval route'
    gates = payload.get('gates')
    if gates is not None:
        if not isinstance(gates, dict) or set(gates) - set(GATES):
            return 'Unknown check'
        if any(v not in GATE_MODES for v in gates.values()):
            return 'A check is block, warn or off'
    factors = payload.get('factors')
    if factors is not None:
        if not isinstance(factors, dict) or set(factors) - set(FACTORS):
            return 'Unknown risk factor'
        for value in factors.values():
            if not isinstance(value, dict) or set(value) - {'on', 'points'}:
                return 'A risk factor has "on" and "points"'
            if 'on' in value and not isinstance(value['on'], bool):
                return 'A risk factor is on or off'
            if 'points' in value and _whole(value['points'], 0, MAX_POINTS) is None:
                return f'Points must be a whole number from 0 to {MAX_POINTS}'
    return None


def merge(before: dict, payload: dict) -> dict:
    """The settings after a (checked) change."""
    after = {k: (dict(v) if isinstance(v, dict) else v) for k, v in before.items()}
    after['factors'] = {k: dict(v) for k, v in before['factors'].items()}
    for name in ('enabled', 'self_approval'):
        if name in payload:
            after[name] = payload[name]
    for name in ('night_from_min', 'night_to_min', 'low_score_below'):
        if name in payload:
            after[name] = int(payload[name])
    for name in ('bands', 'routes', 'gates'):
        for key, value in (payload.get(name) or {}).items():
            after[name][key] = int(value) if name == 'bands' else value
    for key, value in (payload.get('factors') or {}).items():
        if 'on' in value:
            after['factors'][key]['on'] = value['on']
        if 'points' in value:
            after['factors'][key]['points'] = int(value['points'])
    return after


def merged_problem(after: dict) -> str | None:
    """Checks that need the whole of the settings."""
    if after['bands']['high'] <= after['bands']['medium']:
        return 'The high limit must be above the medium limit'
    if after['night_from_min'] == after['night_to_min']:
        return 'Night must have a start and a different end'
    return None


def normalize(stored) -> dict:
    """Stored settings made whole: anything missing or wrong takes its default. Raises ValueError when nothing can be read."""
    if not isinstance(stored, dict):
        raise ValueError('not an object')
    kept = {k: v for k, v in stored.items() if k in default_settings()}
    result = default_settings()
    for name in ('bands', 'routes', 'gates', 'factors'):
        if not isinstance(kept.get(name, {}), dict):
            kept.pop(name)
        else:
            known = result[name]
            kept[name] = {k: v for k, v in kept.get(name, {}).items() if k in known}
    for key in list(kept):
        if problem({key: kept[key]}) is not None:
            kept.pop(key)
    result = merge(result, kept)
    if merged_problem(result) is not None:
        fresh = default_settings()
        result['bands'], result['night_from_min'], result['night_to_min'] = fresh['bands'], fresh['night_from_min'], fresh['night_to_min']
    return result


def changed(before: dict, after: dict) -> list:
    """The names of what a change touched, for the audit."""
    out = [k for k in ('enabled', 'self_approval', 'night_from_min', 'night_to_min', 'low_score_below') if before[k] != after[k]]
    for name in ('bands', 'routes', 'gates', 'factors'):
        out += [f'{name}.{k}' for k in after[name] if before[name].get(k) != after[name][k]]
    return out


# ---- the plan -----------------------------------------------------------------------------------------------------------------

def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def plan_problem(start: datetime, end: datetime, now: datetime) -> str | None:
    start, end, now = _aware(start), _aware(end), _aware(now)
    if end <= start:
        return 'The arrival must be after the departure'
    if end - start > timedelta(hours=MAX_HOURS):
        return f'A journey is at most {MAX_HOURS} hours'
    if start < now - timedelta(minutes=LATE_START_MIN):
        return 'The departure time has passed'
    if start > now + timedelta(days=MAX_DAYS_AHEAD):
        return f'A journey is planned at most {MAX_DAYS_AHEAD} days ahead'
    return None


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return _aware(a_start) < _aware(b_end) and _aware(b_start) < _aware(a_end)


def minutes_inside(start: datetime, end: datetime, from_min: int, to_min: int) -> int:
    """Minutes of the journey that fall inside a daily window given in minutes of the Riyadh day; the window may pass midnight."""
    start, end = _aware(start).astimezone(RIYADH), _aware(end).astimezone(RIYADH)
    if end <= start or from_min == to_min:
        return 0
    total = 0.0
    day = start.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    while day < end:
        window_start = day + timedelta(minutes=from_min)
        window_end = day + timedelta(minutes=to_min) + (timedelta(days=1) if to_min <= from_min else timedelta())
        low, high = max(start, window_start), min(end, window_end)
        if high > low:
            total += (high - low).total_seconds() / 60
        day += timedelta(days=1)
    return int(round(total))


# ---- the gate and the risk ------------------------------------------------------------------------------------------------------

def gate(facts: dict, settings: dict) -> dict:
    """{'blocks': [...], 'warnings': [...]}, each {'id', 'detail'}. Facts: driver_active, driver_is_driver, vehicle_status,
    driver_busy, vehicle_busy, expired_documents (list of kinds), service_overdue, duration_min, daily_min, not_assigned."""
    blocks, warnings = [], []

    def say(name, detail=None, always=False):
        mode = 'block' if always else settings['gates'].get(name, 'off')
        if mode == 'off':
            return
        (blocks if mode == 'block' else warnings).append({'id': name, 'detail': detail})

    if not facts.get('driver_is_driver', True):
        say('driver_passenger', always=True)
    if not facts.get('driver_active', True):
        say('driver_inactive', always=True)
    if facts.get('vehicle_status', 'active') != 'active':
        say('vehicle_not_active', facts.get('vehicle_status'), always=True)
    if facts.get('driver_busy'):
        say('driver_busy', always=True)
    if facts.get('vehicle_busy'):
        say('vehicle_busy', always=True)
    if facts.get('expired_documents'):
        say('documents', sorted(facts['expired_documents']))
    if facts.get('service_overdue'):
        say('maintenance')
    daily = facts.get('daily_min')
    if daily and facts.get('duration_min', 0) > daily:
        say('driving_hours', daily)
    if facts.get('not_assigned'):
        warnings.append({'id': 'not_assigned', 'detail': None})
    return {'blocks': blocks, 'warnings': warnings}


def level_of(score: int, bands: dict) -> str:
    return 'high' if score >= bands['high'] else 'medium' if score >= bands['medium'] else 'low'


def steps_needed(route: str) -> int:
    return {'auto': 0, 'one': 1, 'admin': 1, 'two': 2}[route]


def assess(facts: dict, settings: dict) -> dict:
    """The risk of a planned journey. Facts: start, end, road, weather, no_coverage, passengers, cargo, vehicle_class, driver_score
    (None when unknown), score_higher_is_better, continuous_min, daily_min, driver_document_expiring, vehicle_document_expiring."""
    start, end = _aware(facts['start']), _aware(facts['end'])
    duration = (end - start).total_seconds() / 60
    road, remote = facts.get('road', 'paved'), False
    applies = set()
    score = facts.get('driver_score')
    if score is not None and facts.get('score_higher_is_better', True) and score < settings['low_score_below']:
        applies.add('driver_score_low')
    if facts.get('driver_document_expiring'):
        applies.add('driver_document_expiring')
    daily, continuous = facts.get('daily_min'), facts.get('continuous_min')
    if daily and duration > daily:
        applies.add('very_long_drive')
    elif continuous and duration > continuous:
        applies.add('long_drive')
    if minutes_inside(start, end, settings['night_from_min'], settings['night_to_min']) > 0:
        applies.add('night')
    if minutes_inside(start, end, *SMALL_HOURS) > 0:
        applies.add('small_hours')
    if road == 'unpaved':
        applies.add('road_unpaved')
        remote = True
    elif road == 'offroad':
        applies.add('road_offroad')
        remote = True
    if facts.get('no_coverage'):
        applies.add('no_coverage')
        remote = True
    if facts.get('weather', 'clear') != 'clear':
        applies.add('bad_weather')
    passengers = facts.get('passengers') or 0
    if remote and passengers == 0:
        applies.add('lone_remote')
    if facts.get('vehicle_class') in HEAVY_CLASSES:
        applies.add('heavy_vehicle')
    if facts.get('cargo') == 'hazardous':
        applies.add('cargo_hazardous')
    elif facts.get('cargo') == 'oversize':
        applies.add('cargo_oversize')
    if passengers > 0:
        applies.add('passengers')
    if facts.get('vehicle_document_expiring'):
        applies.add('vehicle_document_expiring')
    rows = [{'id': name, 'group': FACTORS[name][0], 'points': settings['factors'][name]['points']}
            for name in FACTORS if name in applies and settings['factors'][name]['on']]
    total = sum(row['points'] for row in rows)
    level = level_of(total, settings['bands'])
    route = settings['routes'][level]
    return {'score': total, 'level': level, 'route': route, 'steps': steps_needed(route), 'factors': rows,
            'duration_min': int(round(duration))}


# ---- approval -------------------------------------------------------------------------------------------------------------------

MANAGERS = ('super_admin', 'company_admin', 'fleet_manager')
ADMINS = ('super_admin', 'company_admin')


def decide_problem(*, status: str, route: str, steps_done: int, role: str, user_id: int, requested_by, earlier: list,
                   self_approval: bool) -> str | None:
    """Why this person cannot approve or reject the journey's next step, or None. `earlier` holds who approved the steps before."""
    if status != 'requested':
        return 'This journey is not waiting for approval'
    step = steps_done + 1
    needs_admin = route == 'admin' or (route == 'two' and step == 2)
    if role not in (ADMINS if needs_admin else MANAGERS):
        return 'This step is for the company admin' if needs_admin else 'Only a manager approves a journey'
    if role != 'super_admin' and not self_approval and requested_by is not None and user_id == requested_by:
        return 'You asked for this journey. Someone else approves it.'
    if user_id in earlier:
        return 'You approved the first step. Someone else approves the second.'
    return None


def after_decision(*, approve: bool, route: str, steps_done: int) -> tuple:
    """(status, steps_done) after one decision on a requested journey."""
    if not approve:
        return 'rejected', steps_done
    done = steps_done + 1
    return ('approved' if done >= steps_needed(route) else 'requested'), done


def move_problem(status: str, action: str) -> str | None:
    """Why a journey in `status` cannot be cancelled, started or completed, or None."""
    allowed = {'cancel': ('requested', 'approved'), 'start': ('approved',), 'complete': ('in_progress',)}[action]
    if status in allowed:
        return None
    return {'cancel': 'Only a journey that has not started can be cancelled', 'start': 'Only an approved journey can start',
            'complete': 'Only a journey in progress can be completed'}[action]
