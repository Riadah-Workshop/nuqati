"""The vehicle's own record for a period, for the reports (21 December 2026, the owner): vehicles and drivers are reported apart.

A vehicle's trips come from its tracker, else from its dashcam, else from its driver's phone (app/tracker_trips.py). So for a
period a vehicle has:

* `device`: the trips its tracker or dashcam made (table vehicle_trips), and
* `phone`: the phone trips driven in it at a time when no device was its source.

A phone trip driven while a device was the vehicle's source is not in the vehicle's record: it stays in the driver's.

Events and a score: a phone trip carries the phone's driving events, so the phone part of a vehicle's record can be scored (RAG).
A device trip carries no events yet (the tracker's and the dashcam's own events are not read yet), so that part has distance and
top speed but no score; the reports say how many kilometres that is instead of showing a score that leaves them out.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, text

from . import tracker_trips
from .models import Trip
from .passenger_trips import REAL_TRIP


def _utc(when: datetime) -> datetime:
    return when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when


def own_trips(db, company_id: int, start: datetime, end: datetime, phone_trips=None) -> dict[int, dict]:
    """vehicle_id -> {'device': [rows], 'phone': [Trip]} for the completed trips that started in [start, end).

    `phone_trips`: the company's completed real phone trips of the period, when the caller has read them already."""
    record: dict[int, dict] = {}
    rows = db.execute(text('''SELECT t.id, t.vehicle_id, t.driver_id, t.started_at, t.ended_at, t.distance_km, t.max_speed_kmh, d.kind
            FROM vehicle_trips t JOIN telematics_devices d ON d.id = t.device_id
            WHERE t.company_id = :c AND t.status = 'completed' AND t.started_at >= :a AND t.started_at < :b
            ORDER BY t.started_at, t.id'''), {'c': company_id, 'a': start, 'b': end}).mappings().all()
    for row in rows:
        record.setdefault(row['vehicle_id'], {'device': [], 'phone': []})['device'].append(dict(row))
    if phone_trips is None:
        phone_trips = list(db.scalars(select(Trip).where(Trip.company_id == company_id, Trip.started_at >= start, Trip.started_at < end,
                                                         Trip.status == 'completed', REAL_TRIP)).all())
    with_device = set(db.execute(text('SELECT DISTINCT vehicle_id FROM telematics_devices WHERE company_id = :c'), {'c': company_id}).scalars().all())
    for trip in phone_trips:
        if trip.vehicle_id is None:
            continue
        if trip.vehicle_id in with_device and tracker_trips.tracker_covers(db, trip.vehicle_id, _utc(trip.started_at), trip.ended_at and _utc(trip.ended_at)):
            continue
        record.setdefault(trip.vehicle_id, {'device': [], 'phone': []})['phone'].append(trip)
    return record


def source_of(part: dict | None) -> str:
    """'tracker', 'dashcam', 'phone', 'mixed' (more than one in the period) or '' (no trips)."""
    if not part:
        return ''
    kinds = {row['kind'] for row in part['device']} | ({'phone'} if part['phone'] else set())
    return '' if not kinds else next(iter(kinds)) if len(kinds) == 1 else 'mixed'


def figures(part: dict | None) -> dict:
    """Trips, kilometres and hours of a vehicle's record, and how many of the kilometres can be scored (the phone part)."""
    part = part or {'device': [], 'phone': []}
    phone_km = sum(max(0.0, t.distance_km or 0) for t in part['phone'])
    device_km = sum(max(0.0, r['distance_km'] or 0) for r in part['device'])
    seconds = sum(max(0.0, (t.ended_at - t.started_at).total_seconds()) for t in part['phone'] if t.ended_at and t.started_at)
    seconds += sum(max(0.0, (r['ended_at'] - r['started_at']).total_seconds()) for r in part['device'] if r['ended_at'] and r['started_at'])
    top = max([r['max_speed_kmh'] or 0 for r in part['device']], default=0)
    return {'trips': len(part['phone']) + len(part['device']), 'distance_km': round(phone_km + device_km, 2), 'driving_hours': round(seconds / 3600, 2),
            'scored_km': phone_km, 'unscored_km': round(device_km, 2), 'device_max_speed_kmh': round(top) if top else None,
            'driver_ids': sorted({t.driver_id for t in part['phone'] if t.driver_id} | {r['driver_id'] for r in part['device'] if r['driver_id']})}
