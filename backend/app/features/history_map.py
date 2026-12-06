"""Historical Tracking on a map, across many trips (December 2026):

* `GET /api/v1/fleet/events-map`: the violations of a period with their places, for the hotspot map.
* `GET /api/v1/fleet/passed-through`: which vehicles were within a distance of a place in a time range ("who was here?").

Both read one company only, chosen as every list is (auth.chosen_company), and neither is open to the driver role."""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import area_search
from ..api_app import app
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import Driver, DriverLocation, DrivingEvent, Trip, User, Vehicle
from ..passenger_trips import REAL_TRIP
from ..rate_limits import limit as rate_limit

ROLES = ('super_admin', 'company_admin', 'fleet_manager', 'representative')
EVENTS_MAX_DAYS, EVENTS_MAX = 92, 5000
AREA_MAX_DAYS, AREA_MAX_POINTS = 7, 200000


def _range(start_at: datetime, end_at: datetime, max_days: int):
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise HTTPException(422, 'Timezone offsets required')
    start_at, end_at = start_at.astimezone(timezone.utc), end_at.astimezone(timezone.utc)
    if end_at <= start_at or end_at - start_at > timedelta(days=max_days):
        raise HTTPException(422, f'Select a positive interval of at most {max_days} days')
    return start_at, end_at


def _company(user, company_id):
    allow(user, *ROLES)
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    return cid


@app.get('/api/v1/fleet/events-map', dependencies=[Depends(rate_limit('report'))])
def fleet_events_map(start_at: datetime, end_at: datetime, company_id: int | None = None, driver_id: int | None = None,
                     vehicle_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The events of the period that have a place, newest first, at most 5,000 (`truncated` says when there were more). The
    "speeding for 40 s" session rows are left out: each repeats the speeding event beside it."""
    cid = _company(user, company_id)
    start_at, end_at = _range(start_at, end_at, EVENTS_MAX_DAYS)
    query = (select(DrivingEvent, Trip.vehicle_id).join(Trip, Trip.id == DrivingEvent.trip_id)
             .where(DrivingEvent.company_id == cid, Trip.company_id == cid, REAL_TRIP, DrivingEvent.recorded_at >= start_at, DrivingEvent.recorded_at <= end_at,
                    DrivingEvent.latitude.is_not(None), DrivingEvent.longitude.is_not(None), DrivingEvent.event_type.not_like('%\\_session', escape='\\')))
    if driver_id is not None:
        query = query.where(DrivingEvent.driver_id == driver_id)
    if vehicle_id is not None:
        query = query.where(Trip.vehicle_id == vehicle_id)
    rows = db.execute(query.order_by(DrivingEvent.recorded_at.desc(), DrivingEvent.id.desc()).limit(EVENTS_MAX + 1)).all()
    return {'company_id': cid, 'start_at': start_at.isoformat(), 'end_at': end_at.isoformat(), 'truncated': len(rows) > EVENTS_MAX,
            'events': [{'id': e.id, 'type': e.event_type, 'value': e.value, 'latitude': e.latitude, 'longitude': e.longitude,
                        'recorded_at': e.recorded_at.isoformat(), 'driver_id': e.driver_id, 'vehicle_id': vehicle, 'trip_id': e.trip_id}
                       for e, vehicle in rows[:EVENTS_MAX]]}


@app.get('/api/v1/fleet/passed-through', dependencies=[Depends(rate_limit('report'))])
def fleet_passed_through(latitude: float, longitude: float, start_at: datetime, end_at: datetime, radius_m: float = 250,
                         company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Every stay of a trip within `radius_m` (50 to 5,000 m) of the place, in a range of at most 7 days, oldest first."""
    cid = _company(user, company_id)
    start_at, end_at = _range(start_at, end_at, AREA_MAX_DAYS)
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180) or not 50 <= radius_m <= 5000:
        raise HTTPException(422, 'A place on the map and a distance of 50 to 5000 m are required')
    south, north, west, east = area_search.bounding_box(latitude, longitude, radius_m)
    # the company's trips that overlap the range, then their points inside the square around the circle
    trips = select(Trip.id).where(Trip.company_id == cid, REAL_TRIP, Trip.started_at <= end_at, (Trip.ended_at.is_(None)) | (Trip.ended_at >= start_at))
    points = db.execute(select(DriverLocation.trip_id, DriverLocation.latitude, DriverLocation.longitude, DriverLocation.recorded_at, DriverLocation.speed_kmh)
                        .where(DriverLocation.trip_id.in_(trips), DriverLocation.recorded_at >= start_at, DriverLocation.recorded_at <= end_at,
                               DriverLocation.latitude >= south, DriverLocation.latitude <= north, DriverLocation.longitude >= west, DriverLocation.longitude <= east)
                        .order_by(DriverLocation.trip_id, DriverLocation.recorded_at, DriverLocation.id).limit(AREA_MAX_POINTS + 1)).all()
    found = area_search.visits(points[:AREA_MAX_POINTS], latitude, longitude, radius_m)
    by_trip = {t.id: t for t in db.scalars(select(Trip).where(Trip.id.in_({v['trip_id'] for v in found}), Trip.company_id == cid)).all()} if found else {}
    plates = {v.id: v.plate_number for v in db.scalars(select(Vehicle).where(Vehicle.id.in_({t.vehicle_id for t in by_trip.values()}))).all()} if by_trip else {}
    names = {d.id: d.full_name for d in db.scalars(select(Driver).where(Driver.id.in_({t.driver_id for t in by_trip.values()}))).all()} if by_trip else {}
    def utc(value):
        return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).isoformat()
    return {'company_id': cid, 'latitude': latitude, 'longitude': longitude, 'radius_m': radius_m, 'start_at': start_at.isoformat(),
            'end_at': end_at.isoformat(), 'truncated': len(points) > AREA_MAX_POINTS,
            'visits': [{'trip_id': v['trip_id'], 'vehicle_id': by_trip[v['trip_id']].vehicle_id, 'plate': plates.get(by_trip[v['trip_id']].vehicle_id),
                        'driver_id': by_trip[v['trip_id']].driver_id, 'driver_name': names.get(by_trip[v['trip_id']].driver_id),
                        'entered_at': utc(v['entered_at']), 'left_at': utc(v['left_at']), 'points': v['points'], 'max_speed_kmh': v['max_speed_kmh'],
                        'nearest_m': round(v['nearest_m'], 1), 'latitude': v['latitude'], 'longitude': v['longitude']}
                       for v in found if v['trip_id'] in by_trip]}
