"""Driving hours: how long a driver may drive before a break, in a day and in a week, worked out from his recorded trips. No
database here, so the rules are tested without one (test_driving_hours_logic.py); the routes are in features/driving_hours.py.

The values a new company starts with are the Transport General Authority's driving-time rules as published in the press
(December 2026; the owner confirms them against the regulation itself): 4 h 30 of driving, then a break of 45 min; 9 h of
driving a day, 10 h on two days a week; 11 h of rest a day; 56 h a week; 90 h in two weeks. The same for every vehicle class.

Each company chooses, on the dashboard, which of the five checks it uses and the values for each vehicle class. Nothing here
lowers a score: a check only shows on the Driving hours page and as a warning in the driver's app.

How the trips are read
* A trip is driving from its start to its end (a trip still running ends now). Passenger trips are not driving.
* A stop shorter than the break does not reset the clock: the time before it and after it add up.
  A stop at least as long as the break (45 min) starts the count again.
* A day and a week are Riyadh time (UTC+3); a week starts on Sunday.
* The daily rest: driving with no stop of at least the rest length (11 h) may not stretch over more than 24 h minus that rest
  (13 h from the first start to the last end); a longer stretch means the rest was too short.
"""
from datetime import datetime, timedelta, timezone

RIYADH = timezone(timedelta(hours=3))

CHECKS = ('continuous', 'daily', 'rest', 'weekly', 'fortnight')
CHECK_NAMES = {
    'continuous': ('Break overdue', 'تجاوز وقت الاستراحة'),
    'daily': ('Daily driving over limit', 'تجاوز ساعات القيادة اليومية'),
    'rest': ('Rest too short', 'راحة يومية أقصر من المطلوب'),
    'weekly': ('Weekly limit', 'تجاوز ساعات القيادة الأسبوعية'),
    'fortnight': ('Two-week limit', 'تجاوز ساعات القيادة لأسبوعين'),
}
CLASSES = ('MC', 'LV', 'MT', 'HV', 'BU')

# minutes; (smallest, largest) allowed on the dashboard
FIELDS = {
    'continuous_min': (60, 600),       # driving before a break is due
    'break_min': (15, 120),            # a stop at least this long is a break
    'daily_min': (120, 900),           # driving in a day
    'extended_daily_min': (120, 900),  # on the days a longer day is allowed
    'extended_days': (0, 7),           # how many of those days in a week (a number of days, not minutes)
    'rest_min': (360, 900),            # the daily rest
    'weekly_min': (600, 5040),         # driving in a week
    'fortnight_min': (1200, 8640),     # driving in two weeks in a row
}
TGA = {'continuous_min': 270, 'break_min': 45, 'daily_min': 540, 'extended_daily_min': 600, 'extended_days': 2,
       'rest_min': 660, 'weekly_min': 3360, 'fortnight_min': 5400}

WARN_BEFORE_MIN = (30, 10)           # the app warns this many minutes before a break is due
MAX_REPORT_DAYS = 31


def setting_key(company_id: int) -> str:
    return f'driving_hours:{int(company_id)}'


def default_settings() -> dict:
    return {'enabled': True, 'checks': {c: True for c in CHECKS}, 'classes': {k: dict(TGA) for k in CLASSES}}


def normalize(stored) -> dict:
    """The company's settings, with anything missing or out of range taken from the defaults (a stored value never breaks the page)."""
    out = default_settings()
    if not isinstance(stored, dict):
        return out
    if isinstance(stored.get('enabled'), bool):
        out['enabled'] = stored['enabled']
    checks = stored.get('checks')
    if isinstance(checks, dict):
        for c in CHECKS:
            if isinstance(checks.get(c), bool):
                out['checks'][c] = checks[c]
    classes = stored.get('classes')
    if isinstance(classes, dict):
        for k in CLASSES:
            values = classes.get(k)
            if not isinstance(values, dict):
                continue
            for field, (low, high) in FIELDS.items():
                value = values.get(field)
                if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high:
                    out['classes'][k][field] = value
    return out


def problem(payload) -> str | None:
    """Why the settings sent from the dashboard cannot be kept, or None."""
    if not isinstance(payload, dict):
        return 'Settings must be an object'
    if 'enabled' in payload and not isinstance(payload['enabled'], bool):
        return 'enabled must be true or false'
    checks = payload.get('checks', {})
    if not isinstance(checks, dict) or any(c not in CHECKS or not isinstance(v, bool) for c, v in checks.items()):
        return 'Unknown check or value: ' + ', '.join(CHECKS)
    classes = payload.get('classes', {})
    if not isinstance(classes, dict):
        return 'classes must be an object'
    for k, values in classes.items():
        if k not in CLASSES or not isinstance(values, dict):
            return f'Unknown vehicle class: {k}'
        for field, value in values.items():
            if field not in FIELDS:
                return f'Unknown value: {field}'
            low, high = FIELDS[field]
            if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                return f'{k} {field} must be a whole number from {low} to {high}'
        merged = {**TGA, **values}
        if merged['extended_daily_min'] < merged['daily_min']:
            return f'{k}: the longer day cannot be shorter than the normal day'
        if merged['break_min'] >= merged['rest_min']:
            return f'{k}: the break must be shorter than the daily rest'
        if merged['continuous_min'] > merged['daily_min']:
            return f'{k}: driving before a break cannot be longer than the day'
        if merged['fortnight_min'] < merged['weekly_min']:
            return f'{k}: two weeks cannot allow less than one week'
    return None


def merge(before: dict, payload: dict) -> dict:
    """The settings after a change: what is not sent keeps its value."""
    after = normalize(before)
    if 'enabled' in payload:
        after['enabled'] = payload['enabled']
    after['checks'].update(payload.get('checks', {}))
    for k, values in payload.get('classes', {}).items():
        after['classes'][k].update(values)
    return normalize(after)


def changed(before: dict, after: dict) -> list:
    out = []
    if before['enabled'] != after['enabled']:
        out.append('enabled')
    out += [f'checks.{c}' for c in CHECKS if before['checks'][c] != after['checks'][c]]
    out += [f'{k}.{f}' for k in CLASSES for f in FIELDS if before['classes'][k][f] != after['classes'][k][f]]
    return out


# --- reading the trips -------------------------------------------------------------------------------------------------------

def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def intervals(trips, now: datetime) -> list:
    """(start, end) of the driving, sorted and joined where trips overlap. `trips`: (started_at, ended_at or None, is_passenger)."""
    now = _aware(now)
    spans = []
    for started, ended, passenger in trips:
        if passenger or started is None:
            continue
        start, end = _aware(started), _aware(ended) if ended is not None else now
        end = min(end, now)
        if end > start:
            spans.append((start, end))
    spans.sort()
    joined = []
    for start, end in spans:
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(joined[-1][1], end))
        else:
            joined.append((start, end))
    return joined


def _minutes(delta: timedelta) -> float:
    return delta.total_seconds() / 60


def _local_day(moment: datetime):
    return moment.astimezone(RIYADH).date()


def _week_start(day):
    return day - timedelta(days=(day.weekday() + 1) % 7)       # Sunday


def per_day(spans) -> dict:
    """Minutes of driving on each Riyadh day (a trip over midnight is split)."""
    out = {}
    for start, end in spans:
        cursor = start
        while cursor < end:
            local = cursor.astimezone(RIYADH)
            midnight = datetime(local.year, local.month, local.day, tzinfo=RIYADH) + timedelta(days=1)
            piece_end = min(end, midnight.astimezone(timezone.utc))
            day = local.date()
            out[day] = out.get(day, 0.0) + _minutes(piece_end - cursor)
            cursor = piece_end
    return out


def analyse(trips, values: dict, checks: dict, now: datetime) -> dict:
    """What the driver's trips say against one set of values: the time driven since his last break, today, this week; when the
    next break is due; and every time a check was broken, newest first."""
    now = _aware(now)
    spans = intervals(trips, now)
    breaks = timedelta(minutes=values['break_min'])
    findings = []

    # continuous driving: add up until a stop of at least the break length
    since_break, block_start, last_end = 0.0, None, None
    for start, end in spans:
        if last_end is None or start - last_end >= breaks:
            since_break, block_start = 0.0, start
        before = since_break
        since_break += _minutes(end - start)
        if checks.get('continuous') and before <= values['continuous_min'] < since_break:
            at = start + timedelta(minutes=values['continuous_min'] - before)
            findings.append({'check': 'continuous', 'at': at, 'over_min': 0, 'block_start': block_start})
        if checks.get('continuous') and since_break > values['continuous_min']:
            findings[-1]['over_min'] = round(since_break - values['continuous_min'])
        last_end = end
    driving_now = last_end is not None and now - last_end < breaks
    current = since_break if driving_now else 0.0

    # the day
    days = per_day(spans)
    if checks.get('daily'):
        weeks_extended = {}
        for day in sorted(days):
            minutes = days[day]
            if minutes <= values['daily_min']:
                continue
            week = _week_start(day)
            used = weeks_extended.get(week, 0)
            if minutes <= values['extended_daily_min'] and used < values['extended_days']:
                weeks_extended[week] = used + 1          # one of the longer days the week allows
                continue
            limit = values['extended_daily_min'] if used < values['extended_days'] else values['daily_min']
            findings.append({'check': 'daily', 'at': datetime(day.year, day.month, day.day, 23, 59, tzinfo=RIYADH).astimezone(timezone.utc),
                             'over_min': round(minutes - limit), 'day': day.isoformat()})

    # the daily rest
    if checks.get('rest'):
        rest = timedelta(minutes=values['rest_min'])
        stretch = timedelta(hours=24) - rest
        clusters = []
        for start, end in spans:
            if clusters and start - clusters[-1][1] < rest:
                clusters[-1][1] = end
            else:
                clusters.append([start, end])
        for first, last in clusters:
            if last - first > stretch:
                findings.append({'check': 'rest', 'at': first + stretch, 'over_min': round(_minutes(last - first - stretch))})

    # the week and two weeks
    weeks = {}
    for day, minutes in days.items():
        weeks[_week_start(day)] = weeks.get(_week_start(day), 0.0) + minutes
    for week in sorted(weeks):
        end_of_week = datetime(week.year, week.month, week.day, tzinfo=RIYADH) + timedelta(days=7)
        if checks.get('weekly') and weeks[week] > values['weekly_min']:
            findings.append({'check': 'weekly', 'at': min(now, end_of_week.astimezone(timezone.utc)),
                             'over_min': round(weeks[week] - values['weekly_min']), 'week': week.isoformat()})
        pair = weeks[week] + weeks.get(week - timedelta(days=7), 0.0)
        if checks.get('fortnight') and pair > values['fortnight_min']:
            findings.append({'check': 'fortnight', 'at': min(now, end_of_week.astimezone(timezone.utc)),
                             'over_min': round(pair - values['fortnight_min']), 'week': week.isoformat()})

    today = _local_day(now)
    this_week = _week_start(today)
    findings.sort(key=lambda f: f['at'], reverse=True)
    left = values['continuous_min'] - current
    return {
        'driving_now': driving_now,
        'since_break_min': round(current),
        'today_min': round(days.get(today, 0.0)),
        'week_min': round(weeks.get(this_week, 0.0)),
        'break_due_in_min': round(left) if checks.get('continuous') and driving_now else None,
        'break_due_at': (now + timedelta(minutes=left)) if checks.get('continuous') and driving_now else None,
        'today_left_min': round(values['daily_min'] - days.get(today, 0.0)) if checks.get('daily') else None,
        'findings': findings,
    }


def app_line(state: dict, english: bool = True) -> str | None:
    """The short line on the app's Driving page."""
    due = state.get('break_due_in_min')
    if due is None:
        return None
    if due <= 0:
        return 'Take a break now' if english else 'خذ استراحة الآن'
    hours, minutes = divmod(int(due), 60)
    when = (f'{hours} h {minutes} min' if hours else f'{minutes} min') if english else (f'{hours} س {minutes} د' if hours else f'{minutes} د')
    return f'Break in {when}' if english else f'استراحة بعد {when}'


def report_rows(drivers: list) -> list:
    """CSV rows for the export: one line per finding. `drivers`: [{'name', 'vehicle_class', 'state'}]."""
    rows = [['Driver', 'Vehicle class', 'Check', 'When (Riyadh)', 'Minutes over']]
    for d in drivers:
        for f in d['state']['findings']:
            rows.append([d['name'], d['vehicle_class'], CHECK_NAMES[f['check']][0],
                         f['at'].astimezone(RIYADH).strftime('%Y-%m-%d %H:%M'), str(f['over_min'])])
    return rows
