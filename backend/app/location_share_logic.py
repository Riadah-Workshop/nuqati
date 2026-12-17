"""Share a vehicle's live location (the owner, 17 December 2026, after Samsara's and Motive's live sharing links).

A manager makes a link for one vehicle that anyone can open without an account, for a set time (1, 4 or 24 hours) or until the trip
that is running ends (at most 24 hours). The link shows the vehicle on a map; the driver's name and the speed only when the manager
chose so. The person who opens it may show where they are: that stays in their browser and never reaches the server. A link can be
stopped at any time. Only a hash of the link's secret is kept. No database here.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta

HOURS = (1, 4, 24)
UNTIL_TRIP_END_CAP_HOURS = 24
FRESH_SECONDS = 300        # as Live Tracking: a point no older than 5 minutes is live
MAX_ACCURACY_M = 100
POLL_SECONDS = 15


def new_secret() -> str:
    return secrets.token_urlsafe(24)          # 32 characters, 192 bits


def secret_hash(secret: str) -> str:
    return hashlib.sha256(secret.encode('utf-8')).hexdigest()


def plausible_secret(secret: str) -> bool:
    return 20 <= len(secret or '') <= 64 and all(c.isalnum() or c in '-_' for c in secret)


def expiry(now: datetime, hours: int | None, until_trip_end: bool) -> datetime:
    """When a new link ends; a link until the trip's end ends at the latest after 24 hours."""
    if until_trip_end:
        return now + timedelta(hours=UNTIL_TRIP_END_CAP_HOURS)
    if hours not in HOURS:
        raise ValueError('hours')
    return now + timedelta(hours=hours)


def create_problem(hours: int | None, until_trip_end: bool, trip_running: bool) -> str | None:
    if until_trip_end:
        return None if trip_running else 'This vehicle has no trip running. Choose 1, 4 or 24 hours.'
    if hours not in HOURS:
        return 'Choose 1, 4 or 24 hours, or until the trip ends.'
    return None


def state_of(now: datetime, expires_at: datetime, revoked: bool, trip_ended: bool) -> str:
    """'live', 'stopped' (by a manager), 'ended' (the trip it followed ended) or 'expired'."""
    if revoked:
        return 'stopped'
    if trip_ended:
        return 'ended'
    if now >= expires_at:
        return 'expired'
    return 'live'


def motion(speed_kmh: float | None, age_seconds: float | None) -> str:
    """As Live Tracking: moving from 5 km/h, stopped up to 2 km/h, else not sure; 'stale' when the last point is old."""
    if age_seconds is None or speed_kmh is None:
        return 'unknown'
    if age_seconds > FRESH_SECONDS:
        return 'stale'
    return 'moving' if speed_kmh >= 5 else 'stopped' if speed_kmh <= 2 else 'unknown'


def public_view(*, plate: str, make_model: str | None, company: str, expires_at: datetime, now: datetime,
                point: dict | None, privacy: bool, show_driver: bool, driver_name: str | None, show_speed: bool) -> dict:
    """What the person who opens the link sees: never the driver's name or the speed unless the manager chose so."""
    view = {'state': 'live', 'plate': plate, 'make_model': make_model or '', 'company': company,
            'expires_at': expires_at.isoformat(), 'poll_seconds': POLL_SECONDS,
            'driver_name': driver_name if show_driver and driver_name else None,
            'position': None, 'motion': 'unknown', 'privacy': bool(privacy)}
    if privacy or point is None:
        return view
    age = max(0.0, (now - point['recorded_at']).total_seconds())
    view['position'] = {'latitude': round(point['latitude'], 6), 'longitude': round(point['longitude'], 6),
                        'accuracy_m': round(point['accuracy_m']), 'recorded_at': point['recorded_at'].isoformat(),
                        'age_seconds': round(age), 'heading': point.get('heading'),
                        'speed_kmh': round(point['speed_kmh']) if show_speed and point.get('speed_kmh') is not None else None}
    view['motion'] = motion(point.get('speed_kmh'), age)
    return view
