"""The decisions behind passenger trips and trips the system ends, with no database (see app/passenger_trips.py for what they mean).
Kept apart so they are tested on their own (backend/test_passenger_trips.py)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

STALE_AFTER = timedelta(hours=24)       # active this long after it began ...
QUIET_FOR = timedelta(hours=1)          # ... with nothing received for this long: the phone is not still uploading it
DRIVER_WINDOW = timedelta(minutes=10)   # how long after a trip ended the driver's own app may still change the mark


def _utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def odometer_change(distance_km, becomes_passenger: bool, completed: bool, later_manual_reading: bool) -> float:
    """What marking or unmarking a trip does to its vehicle's odometer, in km.

    Only a completed trip has been added to the odometer, so only a completed trip is taken back out (or put in). When someone has
    typed an odometer reading after the trip, that reading is the truth and nothing is changed."""
    distance = max(0.0, distance_km or 0.0)
    if not completed or later_manual_reading or distance <= 0:
        return 0.0
    return -distance if becomes_passenger else distance


def driver_may_change(trip, now=None) -> bool:
    """The driver's own app may change the mark while the trip runs and for a short while after it ended."""
    if trip.status == 'active':
        return True
    ended = _utc(trip.ended_at)
    return ended is not None and (now or datetime.now(timezone.utc)) - ended <= DRIVER_WINDOW


def driver_may_set(trip, wanted, now=None) -> bool:
    """Passenger mode is one-way for the driver (December 2026): his app may turn it on while it may change the trip at all, and
    may never turn it off again. A trip marked by mistake is put right by a manager."""
    if not driver_may_change(trip, now):
        return False
    return not (bool(getattr(trip, 'is_passenger', False)) and not wanted)


def stale_end_time(started_at, device_ended_at=None, last_point_at=None, next_trip_started_at=None):
    """When a trip the system ends is taken to have ended."""
    started = _utc(started_at)
    ended = _utc(device_ended_at) or _utc(last_point_at) or started
    following = _utc(next_trip_started_at)
    if following is not None and following > started and following < ended:
        ended = following
    return max(started, ended)


def is_stale(started_at, last_upload_at, now) -> bool:
    started = _utc(started_at)
    return now - started > STALE_AFTER and now - (_utc(last_upload_at) or started) > QUIET_FOR
