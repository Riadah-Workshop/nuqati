"""Passenger trips, and trips the system ends (December 2026).

**Passenger.** A driver who rides in someone else's car is still carrying the phone, so the app records a trip. Marked as a passenger
trip (by the driver in the app, or by a manager afterwards) it is kept with its route and can be looked at, but it is not the
vehicle's and not the driver's driving: it adds nothing to the odometer, and scores, reports and the live map leave it out
(every such read filters on `REAL_TRIP`). A manager can turn it back into a driving trip, and the other way round.

**System end.** A trip still "active" 24 hours after it began, for which the server has received nothing for an hour, is ended by
the server so that it can be reviewed or deleted. It ends where its record ends: at the phone's own end time if it sent one,
otherwise at its last GPS point, and never later than the start of the same driver's next trip.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from . import tracker_trips
from .audit import audit
from .models import DriverLocation, OdometerReading, Trip, Vehicle
from .passenger_rules import DRIVER_WINDOW, QUIET_FOR, STALE_AFTER, _utc, driver_may_change, driver_may_set, is_stale, odometer_change, stale_end_time  # noqa: F401

# A trip that counts as driving. Use it in every read that scores, reports or shows a vehicle.
REAL_TRIP = Trip.is_passenger.is_(False)

def set_passenger(db, trip: Trip, passenger: bool, by: str, now=None) -> bool:
    """Mark (or unmark) the trip. Returns False when it already was so. The caller commits."""
    if bool(trip.is_passenger) == bool(passenger):
        return False
    now = now or datetime.now(timezone.utc)
    trip.is_passenger = bool(passenger)
    trip.passenger_set_by = by
    trip.passenger_set_at = now
    if trip.status == 'completed':
        vehicle = db.scalar(select(Vehicle).where(Vehicle.id == trip.vehicle_id).with_for_update())
        # a drive the vehicle's tracker recorded was never added from the phone: nothing to take back or put back
        if vehicle is not None and vehicle.odometer_km is not None and not tracker_trips.tracker_covers(db, vehicle.id, trip.started_at, trip.ended_at):
            ended = _utc(trip.ended_at) or _utc(trip.started_at)
            later = db.scalar(select(func.count(OdometerReading.id)).where(
                OdometerReading.vehicle_id == vehicle.id, OdometerReading.source != 'GPS_TRIP', OdometerReading.created_at > ended)) or 0
            change = odometer_change(trip.distance_km, passenger, True, later > 0)
            if change:
                vehicle.odometer_km = max(0.0, vehicle.odometer_km + change)
                # the same note form as a completed trip, so deleting the trip removes this row too
                db.add(OdometerReading(company_id=vehicle.company_id, vehicle_id=vehicle.id, reading_km=vehicle.odometer_km, source='GPS_TRIP',
                                       note=f"{'Passenger' if passenger else 'Driving'} trip #{trip.id}: {change:+.3f} km"))
    return True


def close_stale_trips(db, now=None, limit: int = 200) -> list[int]:
    """End every stale active trip (see the top of the file). Returns their ids. Commits."""
    now = now or datetime.now(timezone.utc)
    rows = db.scalars(select(Trip).where(Trip.status == 'active', Trip.started_at < now - STALE_AFTER,
                                         func.coalesce(Trip.last_upload_at, Trip.started_at) < now - QUIET_FOR)
                      .order_by(Trip.id).limit(limit).with_for_update(skip_locked=True)).all()
    closed = []
    for trip in rows:
        last_point = db.scalar(select(func.max(DriverLocation.recorded_at)).where(DriverLocation.trip_id == trip.id))
        following = db.scalar(select(func.min(Trip.started_at)).where(Trip.driver_id == trip.driver_id, Trip.id != trip.id, Trip.started_at > trip.started_at))
        trip.ended_at = stale_end_time(trip.started_at, trip.device_ended_at, last_point, following)
        trip.status = 'completed'
        trip.system_ended = True
        added = max(0.0, trip.distance_km or 0.0)
        if not trip.is_passenger and added > 0:
            vehicle = db.scalar(select(Vehicle).where(Vehicle.id == trip.vehicle_id).with_for_update())
            if vehicle is not None and vehicle.odometer_km is not None and not tracker_trips.tracker_covers(db, vehicle.id, trip.started_at, trip.ended_at):
                vehicle.odometer_km += added
                db.add(OdometerReading(company_id=vehicle.company_id, vehicle_id=vehicle.id, reading_km=vehicle.odometer_km, source='GPS_TRIP',
                                       note=f'System-ended trip #{trip.id}: +{added:.3f} km'))
        audit(db, 'trip.system_end', target_type='trip', target_id=trip.id, company_id=trip.company_id,
              detail='active for more than 24 hours with nothing received for an hour')
        closed.append(trip.id)
    db.commit()
    return closed
