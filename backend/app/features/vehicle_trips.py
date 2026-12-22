"""The vehicle's own record of trips (21 December 2026, the owner): vehicles and drivers are kept apart.

* A vehicle WITH a tracker: its trips are the tracker's (ignition on to ignition off, table vehicle_trips).
* A vehicle with a dashcam and no tracker: its trips are the dashcam's, made the same way (app/tracker_trips.py). A dashcam beside
  a tracker gives video only.
* A vehicle with neither, or while its device sent nothing: its trips are its driver's phone trips, as before.
* The driver's record stays the phone trips (/api/v1/fleet/trips/search), whatever the vehicle has.

The two routes answer in the shape of the phone-trip routes (/api/v1/fleet/trips/search and /{id}/route), so the pages that
show one vehicle (Live Tracking's panel, Historical Tracking's day) draw either source. A device trip (source 'tracker' or 'dashcam') has a NEGATIVE id in
these answers, so it can never be taken for a phone trip with the same number, and each trip carries the path of its route.
"""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import tracker_inputs, tracker_trips
from .. import tracker_trips_logic as tl
from ..api_app import app
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import Driver, DrivingEvent, Trip, User, Vehicle
from ..passenger_trips import REAL_TRIP

DASHBOARD_ROLES = ('super_admin', 'company_admin', 'fleet_manager', 'representative', 'workshop_staff')
MAX_ROUTE_POINTS = 10000


def _iso(when):
    return when.isoformat() if when else None


def _utc(when: datetime) -> datetime:
    return when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when


@app.get('/api/v1/fleet/vehicle-trips/search')
def search_vehicle_trips(start_at: datetime, end_at: datetime, company_id: int | None = None, vehicle_id: int | None = None,
                         limit: int = 500, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *DASHBOARD_ROLES)
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise HTTPException(422, 'Timezone offsets required')
    start_at = start_at.astimezone(timezone.utc)
    end_at = end_at.astimezone(timezone.utc)
    if end_at <= start_at or end_at - start_at > timedelta(days=366):
        raise HTTPException(422, 'Select a positive interval of at most 366 days')
    if vehicle_id is not None:
        vehicle = db.get(Vehicle, vehicle_id)
        if not vehicle or vehicle.company_id != cid:
            raise HTTPException(404, 'Vehicle not found')
    limit = max(1, min(limit, 2000))
    names = {d.id: d.full_name for d in db.scalars(select(Driver).where(Driver.company_id == cid)).all()}

    tracker_rows = db.execute(text('''SELECT t.id, t.vehicle_id, t.driver_id, t.started_at, t.ended_at, t.status, t.distance_km, t.max_speed_kmh,
            t.start_reason, t.end_reason, d.kind FROM vehicle_trips t JOIN telematics_devices d ON d.id = t.device_id
            WHERE t.company_id = :c AND t.started_at >= :a AND t.started_at <= :b AND (CAST(:v AS integer) IS NULL OR t.vehicle_id = :v)
            ORDER BY t.started_at, t.id LIMIT :n'''), {'c': cid, 'a': start_at, 'b': end_at, 'v': vehicle_id, 'n': limit + 1}).mappings().all()
    trips = [{'id': -row['id'], 'source': row['kind'], 'route_path': f"/api/v1/fleet/vehicle-trips/{row['id']}/route",
              'driver_id': row['driver_id'], 'driver_name': names.get(row['driver_id']) if row['driver_id'] else None,
              'vehicle_id': row['vehicle_id'], 'started_at': _iso(row['started_at']), 'ended_at': _iso(row['ended_at']),
              'status': row['status'], 'distance_km': row['distance_km'], 'max_speed_kmh': row['max_speed_kmh'], 'event_count': 0,
              'start_reason': row['start_reason'], 'end_reason': row['end_reason']} for row in tracker_rows]

    # the phone trips of the vehicles in the list, left out while the vehicle's tracker was its source
    with_tracker = set(db.execute(text('SELECT DISTINCT vehicle_id FROM telematics_devices WHERE company_id = :c'), {'c': cid}).scalars().all())
    query = select(Trip).where(Trip.company_id == cid, Trip.started_at >= start_at, Trip.started_at <= end_at, REAL_TRIP)
    if vehicle_id is not None:
        query = query.where(Trip.vehicle_id == vehicle_id)
    phone_rows = list(db.scalars(query.order_by(Trip.started_at.asc(), Trip.id.asc()).limit(limit + 1)).all())
    phone_rows = [t for t in phone_rows
                  if t.vehicle_id not in with_tracker or not tracker_trips.tracker_covers(db, t.vehicle_id, _utc(t.started_at), t.ended_at and _utc(t.ended_at))]
    event_counts = {}
    if phone_rows:
        for tid, count in db.execute(select(DrivingEvent.trip_id, func.count(DrivingEvent.id))
                                     .where(DrivingEvent.trip_id.in_([t.id for t in phone_rows])).group_by(DrivingEvent.trip_id)):
            event_counts[tid] = count
    trips += [{'id': t.id, 'source': 'phone', 'route_path': f'/api/v1/fleet/trips/{t.id}/route',
               'driver_id': t.driver_id, 'driver_name': names.get(t.driver_id, 'Unknown'), 'vehicle_id': t.vehicle_id,
               'started_at': _iso(_utc(t.started_at)), 'ended_at': _iso(t.ended_at and _utc(t.ended_at)), 'status': t.status,
               'distance_km': t.distance_km, 'max_speed_kmh': None, 'event_count': event_counts.get(t.id, 0),
               'start_reason': None, 'end_reason': None} for t in phone_rows]
    trips.sort(key=lambda t: (t['started_at'], t['id']))
    truncated = len(trips) > limit or len(tracker_rows) > limit
    return {'company_id': cid, 'start_at': start_at.isoformat(), 'end_at': end_at.isoformat(), 'truncated': truncated, 'trips': trips[:limit]}


@app.get('/api/v1/fleet/vehicle-trips/{trip_id}/route')
def vehicle_trip_route(trip_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *DASHBOARD_ROLES)
    trip = db.execute(text('''SELECT t.*, d.kind FROM vehicle_trips t JOIN telematics_devices d ON d.id = t.device_id
                              WHERE t.id = :id'''), {'id': abs(trip_id)}).mappings().first()
    if not trip:
        raise HTTPException(404, 'Trip not found')
    scope(user, trip['company_id'])
    until = trip['ended_at'] or trip['last_point_at']
    rows = db.execute(text('''SELECT recorded_at, latitude, longitude, speed_kmh, heading, satellites, ignition, raw_io FROM telematics_points
            WHERE device_id = :d AND recorded_at >= :a AND recorded_at <= :b ORDER BY recorded_at, id LIMIT :n'''),
            {'d': trip['device_id'], 'a': trip['started_at'], 'b': until, 'n': MAX_ROUTE_POINTS + 1}).mappings().all()
    truncated = len(rows) > MAX_ROUTE_POINTS
    device = db.execute(text('SELECT vendor, ignition_source, panic_input FROM telematics_devices WHERE id = :d'), {'d': trip['device_id']}).mappings().first()
    points = [{'latitude': r['latitude'], 'longitude': r['longitude'], 'recorded_at': _iso(r['recorded_at']),
               'speed_kmh': r['speed_kmh'] if r['speed_kmh'] is not None and 0 <= r['speed_kmh'] <= tl.MAX_SPEED_KMH else None,
               'accuracy_m': None, 'heading': r['heading'], 'ignition': r['ignition']}
              for r in rows[:MAX_ROUTE_POINTS]
              # a record without a fix has no position (the tracker sends 0,0)
              if (r['satellites'] or 0) >= tl.MIN_SATELLITES and not (abs(r['latitude']) < 1e-6 and abs(r['longitude']) < 1e-6)]
    return {'trip_id': -trip['id'], 'source': trip['kind'], 'status': trip['status'], 'is_passenger': False, 'vehicle_id': trip['vehicle_id'],
            'driver_id': trip['driver_id'], 'started_at': _iso(trip['started_at']), 'ended_at': _iso(trip['ended_at']),
            'distance_km': trip['distance_km'], 'max_speed_kmh': trip['max_speed_kmh'] or None,
            'start_reason': trip['start_reason'], 'end_reason': trip['end_reason'],
            'points': points, 'start': points[0] if points else None, 'end': points[-1] if points else None,
            'truncated': truncated, 'violations': [],
            # the inputs and outputs of the tracker that changed during the trip (a door, the panic button, a relay)
            'input_events': tracker_inputs.trip_events(device, rows[:MAX_ROUTE_POINTS]) if device else []}


# ---- the tracker's last position, for Live Tracking (features/live_tracking.py) --------------------------------------------------
TRACKER_USED_FOR = tracker_trips.TRACKER_IS_SOURCE_FOR      # a tracker silent for longer is not the vehicle's source: the phone is, as before
MOVING_FRESH_S = 900                        # ignition on: a position this recent is current
PARKED_FRESH_S = 7 * 3600                   # ignition off: the tracker sleeps and wakes every few hours


def tracker_positions(db: Session, company_id: int, now: datetime) -> dict:
    """vehicle_id -> the newest position with a fix of the vehicle's device, for the company's vehicles whose device reported in
    the last day. A vehicle with a tracker and a dashcam is shown where its tracker is (the tracker is its source)."""
    rows = db.execute(text('''SELECT DISTINCT ON (p.vehicle_id) p.vehicle_id, p.recorded_at, p.latitude, p.longitude, p.speed_kmh,
                p.heading, p.ignition, d.kind
            FROM telematics_points p JOIN telematics_devices d ON d.id = p.device_id
            WHERE p.company_id = :c AND d.enabled AND p.recorded_at >= :since AND p.recorded_at <= :soon
              AND p.satellites >= :sats AND NOT (abs(p.latitude) < 0.000001 AND abs(p.longitude) < 0.000001)
            ORDER BY p.vehicle_id, (d.kind = 'tracker') DESC, p.recorded_at DESC, p.id DESC'''),
            {'c': company_id, 'since': now - TRACKER_USED_FOR, 'soon': now + timedelta(seconds=30), 'sats': tl.MIN_SATELLITES}).mappings().all()
    # the newest record of each, fix or not: the ignition state is as fresh as the last record, not as the last fix
    states = {r['vehicle_id']: r for r in db.execute(text('''SELECT DISTINCT ON (p.vehicle_id) p.vehicle_id, p.recorded_at, p.ignition
            FROM telematics_points p JOIN telematics_devices d ON d.id = p.device_id
            WHERE p.company_id = :c AND d.enabled AND p.recorded_at >= :since AND p.recorded_at <= :soon
            ORDER BY p.vehicle_id, (d.kind = 'tracker') DESC, p.recorded_at DESC, p.id DESC'''),
            {'c': company_id, 'since': now - TRACKER_USED_FOR, 'soon': now + timedelta(seconds=30)}).mappings().all()}
    on_trip = set(db.execute(text("SELECT vehicle_id FROM vehicle_trips WHERE company_id = :c AND status = 'active'"), {'c': company_id}).scalars().all())
    found = {}
    for r in rows:
        last = states.get(r['vehicle_id'], r)
        ignition = last['ignition']
        age = max(0.0, (now - r['recorded_at']).total_seconds())
        heard = max(0.0, (now - last['recorded_at']).total_seconds())
        speed = float(r['speed_kmh'] or 0)
        if ignition is False:
            state = 'stationary' if heard <= PARKED_FRESH_S else 'stale'
            speed = 0.0
        elif age <= MOVING_FRESH_S:
            state = 'moving' if speed >= 5 else 'stationary' if speed <= 2 else 'uncertain'
        else:
            state = 'stale'
        found[r['vehicle_id']] = {'latitude': r['latitude'], 'longitude': r['longitude'], 'speed_kmh': speed, 'heading': r['heading'],
                                  'recorded_at': r['recorded_at'], 'age_seconds': age, 'ignition': ignition, 'state': state, 'source': r['kind'],
                                  'trip_active': r['vehicle_id'] in on_trip}
    return found

