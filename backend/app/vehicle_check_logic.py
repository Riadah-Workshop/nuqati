"""Is the driver in the vehicle the system says he holds? A check without any device in the vehicle (December 2026), worked out from
the trips the phones already record. No database here, so the rules are tested without one (test_vehicle_check_logic.py); the
routes are in features/vehicle_checks.py.

Two things are flagged for a manager to look at; nothing is decided automatically and no score changes:

* "Started away from the vehicle"   the trip's first good GPS point is more than 1 km from where that vehicle was last parked (the
                                    last point of its previous trip, whoever drove it, in the 7 days before). A driver who started in
                                    another car, or a vehicle moved without the app (a workshop visit), both show here.
* "Two phones on one vehicle"       another driver's trip on the same vehicle overlaps this one by more than 5 minutes.

Passenger trips are left out. A manager marks each one "Fine" or "Look into it", with a short note.
"""
import math
from datetime import timedelta

FAR_M = 1000              # metres between the vehicle's last parked point and the trip's first point
MAX_ACCURACY_M = 50       # a point less precise than this is not used
PARKED_WITHIN = timedelta(days=7)
OVERLAP = timedelta(minutes=5)
REVIEW_STATES = ('fine', 'investigate')
MAX_NOTE = 200
MAX_DAYS = 60


def distance_m(a, b) -> float:
    """Great-circle distance in metres between (lat, lon) pairs."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(min(1.0, math.sqrt(h)))


def checks(trips: list, first_points: dict, last_points: dict, since, now) -> list:
    """The flags for the trips that started at or after `since`, newest first.

    trips:        [{'id', 'driver_id', 'vehicle_id', 'started_at', 'ended_at' (None while running), 'is_passenger'}] (any order; include
                  the trips before `since` so a vehicle's last parked point is known)
    first_points: {trip id: (lat, lon, accuracy_m)}  the trip's first point
    last_points:  {trip id: (lat, lon, accuracy_m)}  the trip's last point
    """
    driven = sorted((t for t in trips if not t.get('is_passenger')), key=lambda t: t['started_at'])
    out = []
    for i, trip in enumerate(driven):
        if trip['started_at'] < since:
            continue
        # where the vehicle was parked: the last point of its previous trip that had ended before this one started
        previous = None
        for earlier in reversed(driven[:i]):
            if (earlier['vehicle_id'] == trip['vehicle_id'] and earlier['ended_at'] is not None and earlier['ended_at'] <= trip['started_at']
                    and trip['started_at'] - earlier['ended_at'] <= PARKED_WITHIN):
                previous = earlier
                break
        start, parked = first_points.get(trip['id']), last_points.get(previous['id']) if previous else None
        if start and parked and start[2] <= MAX_ACCURACY_M and parked[2] <= MAX_ACCURACY_M:
            far = distance_m(start, parked)
            if far > FAR_M:
                out.append({'trip_id': trip['id'], 'kind': 'far_start', 'driver_id': trip['driver_id'], 'vehicle_id': trip['vehicle_id'],
                            'started_at': trip['started_at'], 'distance_m': round(far), 'previous_trip_id': previous['id'],
                            'previous_driver_id': previous['driver_id']})
        # another driver's trip on the same vehicle at the same time
        end = trip['ended_at'] or now
        for other in driven:
            if other['id'] == trip['id'] or other['vehicle_id'] != trip['vehicle_id'] or other['driver_id'] == trip['driver_id']:
                continue
            other_end = other['ended_at'] or now
            shared = min(end, other_end) - max(trip['started_at'], other['started_at'])
            # each pair once: on the later of the two trips
            if shared > OVERLAP and (other['started_at'], other['id']) < (trip['started_at'], trip['id']):
                out.append({'trip_id': trip['id'], 'kind': 'two_phones', 'driver_id': trip['driver_id'], 'vehicle_id': trip['vehicle_id'],
                            'started_at': trip['started_at'], 'other_trip_id': other['id'], 'other_driver_id': other['driver_id'],
                            'overlap_min': round(shared.total_seconds() / 60)})
    out.sort(key=lambda c: (c['started_at'], c['trip_id']), reverse=True)
    return out


def review_problem(state, note) -> str | None:
    if state not in REVIEW_STATES:
        return 'state must be fine or investigate'
    if not isinstance(note, str) or len(note) > MAX_NOTE:
        return f'The note is at most {MAX_NOTE} characters'
    return None
