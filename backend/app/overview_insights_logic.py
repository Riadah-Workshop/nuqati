"""The Overview's "needs attention" strip and safety picture (December 2026): the rules that need no database
(test_overview_insights_logic.py).

    attention   what a manager should look at today, most serious first: open SOS alerts, overdue workshop tickets, overdue
                services, expired documents, then what is coming (services due soon, documents expiring, tickets still open).
                A line with nothing to show is left out; with none left the strip says all is in order.
    safety      the fleet's safety score over the last 28 days and the 28 before, a point for each of the last eight weeks, the
                behaviours behind it, and the best and the weakest drivers. The score is the company's own (features/scoring.py),
                worked out for the whole fleet as it is for one driver: all events over all distance.
    target      the score the company aims at (50 to 100), set by a manager; none until one is set.

The route is features/overview_insights.py."""
from datetime import date, datetime, timedelta, timezone

WINDOW_DAYS = 28
WEEKS = 8
TARGET_MIN, TARGET_MAX = 50, 100
LIST_SIZE = 5
# (key, page of the dashboard it opens, serious)
ATTENTION = (
    ('sos_open', 'sos-alerts', True),
    ('tickets_overdue', 'assistance', True),
    ('services_overdue', 'maintenance', True),
    ('documents_expired', 'vehicles', True),
    ('visits_too_long', 'safety', True),
    ('driven_not_active', 'vehicles', True),      # trips in the last 7 days in a vehicle that was not Active (December 2026)
    ('services_due_soon', 'maintenance', False),
    ('documents_expiring', 'vehicles', False),
    ('tickets_open', 'assistance', False),
)
BEHAVIOURS = ('speeding', 'excessive_speeding', 'harsh_braking', 'harsh_acceleration', 'harsh_cornering')


def attention_items(counts: dict) -> list:
    """The lines of the strip, in order, leaving out what is zero. Open tickets are shown only beyond the overdue ones."""
    out = []
    for key, page, serious in ATTENTION:
        count = int(counts.get(key) or 0)
        if key == 'tickets_open':
            count = max(0, count - int(counts.get('tickets_overdue') or 0))
        if count > 0:
            out.append({'key': key, 'count': count, 'page': page, 'serious': serious})
    return out


def week_starts(today: date, weeks: int = WEEKS) -> list:
    """The first day of each of the last `weeks` seven-day spans, oldest first; the last span ends today."""
    return [today - timedelta(days=7 * (weeks - index) - 1) for index in range(weeks)]


def as_utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)


def in_days(moment: datetime, first: date, days: int, offset_hours: int = 3) -> bool:
    """Is this moment inside the `days` Riyadh days that start on `first`?"""
    local = (as_utc(moment) + timedelta(hours=offset_hours)).date()
    return first <= local < first + timedelta(days=days)


def change(now, before):
    """Points gained (+) or lost (-) against the period before; None when either is unknown."""
    return None if now is None or before is None else round(now - before, 1)


def clean_target(value):
    """A whole number from 50 to 100, or None for "no target"."""
    if value is None or value == '':
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError('The target must be a whole number')
    if isinstance(value, bool) or not TARGET_MIN <= number <= TARGET_MAX:
        raise ValueError(f'The target must be between {TARGET_MIN} and {TARGET_MAX}')
    return number


def pick_drivers(rows: list, size: int = LIST_SIZE) -> dict:
    """Best and weakest by score among drivers that have one. A driver is never in both lists: with few drivers the weakest list
    holds only those left after the best. Ties: more distance ranks higher among the best."""
    scored = [row for row in rows if row.get('score') is not None]
    best = sorted(scored, key=lambda r: (-r['score'], -r['distance_km'], r['driver_name']))[:size]
    taken = {row['driver_id'] for row in best}
    weakest = sorted((r for r in scored if r['driver_id'] not in taken), key=lambda r: (r['score'], -r['distance_km'], r['driver_name']))[:size]
    return {'best': best, 'weakest': weakest, 'scored': len(scored), 'unscored': len(rows) - len(scored)}


def behaviour_rows(counts: dict, deductions: dict | None = None) -> list:
    """The behaviours behind the score, the one costing most first: its events and the points it takes off (when the score model
    gives them)."""
    # the kinds are the score model's own (the flexible model also counts aggressive acceleration and braking)
    kinds = [kind for kind in BEHAVIOURS if kind in counts] + sorted(kind for kind in counts if kind not in BEHAVIOURS)
    rows = [{'kind': kind, 'events': int(counts.get(kind) or 0), 'points': None if not deductions else round(float(deductions.get(kind) or 0), 1)} for kind in kinds]
    rows = [row for row in rows if row['events'] > 0]
    return sorted(rows, key=lambda r: (-(r['points'] or 0), -r['events'], r['kind']))
