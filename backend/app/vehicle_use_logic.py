"""Vehicle use for the Overview (December 2026): which vehicles are working and which stand idle.

A vehicle is idle when its last real trip started more than IDLE_DAYS days ago, or it never had one. The list helps a
manager reassign, rent out, sell or stop renting a vehicle; the busiest vehicles show which may need service sooner.
No database here: the route in features/fleet_overview.py gathers the rows and calls summarise()."""
from datetime import datetime, timezone

IDLE_DAYS = 7
IDLE_LIST_MAX = 8
BUSIEST_MAX = 3


def _utc(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def summarise(vehicles, last_trip, recent, now: datetime, idle_days: int = IDLE_DAYS):
    """vehicles: [{'id','plate','make_model','driver'}]; last_trip: {vehicle_id: started_at of its latest real trip};
    recent: {vehicle_id: (km, trips)} over the last idle_days days."""
    now = _utc(now)
    idle, used = [], 0
    for v in vehicles:
        last = last_trip.get(v['id'])
        days = None if last is None else max(0, (now - _utc(last)).days)
        if last is not None and days < idle_days:
            used += 1
            continue
        idle.append({'vehicle_id': v['id'], 'plate': v['plate'], 'make_model': v.get('make_model') or '',
                     'driver': v.get('driver'), 'last_trip_at': _utc(last).isoformat() if last is not None else None,
                     'days_idle': days})
    # never used first, then the longest idle; plate breaks ties so the order is stable
    idle.sort(key=lambda r: (r['days_idle'] is not None, -(r['days_idle'] or 0), r['plate']))
    busiest = sorted(({'vehicle_id': v['id'], 'plate': v['plate'], 'driver': v.get('driver'),
                       'km': round(recent[v['id']][0], 1), 'trips': recent[v['id']][1]}
                      for v in vehicles if v['id'] in recent and recent[v['id']][0] > 0),
                     key=lambda r: (-r['km'], r['plate']))[:BUSIEST_MAX]
    total = len(vehicles)
    return {'idle_days': idle_days, 'vehicle_count': total, 'used': used, 'idle_count': len(idle),
            'used_pct': round(100 * used / total) if total else 0,
            'idle': idle[:IDLE_LIST_MAX], 'busiest': busiest, 'as_of': now.isoformat()}
