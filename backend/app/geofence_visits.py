"""How long a vehicle stays inside a geofence.

Every accepted GPS point of a trip (accuracy 25 m or better, the same gate as the entry and exit events) is checked against the
company's geofences that apply to the vehicle:

- inside, and no open visit for this vehicle and zone: a visit opens at this point (`started_inside` when it is the trip's
  first point, so the vehicle may have been inside before: the time inside is then at least what is shown);
- outside, and a visit is open: it closes at this point;
- inside again within 2 minutes of closing: the same visit opens again, so GPS wobble at the edge does not split one stay.

Visits are kept per vehicle, not per trip: a vehicle parked inside overnight is one visit, closed by the first point outside on
a later trip. Recorded whether or not the entry and exit events are switched on. Raw SQL on purpose (table from revision 0016).
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import text

REJOIN = timedelta(minutes=2)
GOOD_ACCURACY_M = 25


def record(db, trip, data, captured, *, first_point: bool, zones, contains) -> None:
    if data.accuracy_m > GOOD_ACCURACY_M:
        return
    if not zones:
        return
    # One read for the vehicle's open visits, whatever the number of zones (it was one read for each zone).
    open_visits = {row.zone_id: row for row in db.execute(text("SELECT id, zone_id FROM geofence_visits WHERE vehicle_id=:v AND exited_at IS NULL"),
                                                           {'v': trip.vehicle_id})}
    for zone in zones:
        if zone.get('vehicle_ids') is not None and trip.vehicle_id not in zone['vehicle_ids']:
            continue
        zone_id = str(zone.get('id', ''))[:64]
        if not zone_id:
            continue
        inside = contains(zone, data.latitude, data.longitude)
        open_visit = open_visits.get(zone_id)
        if inside and open_visit is None:
            recent = db.execute(text("""SELECT id FROM geofence_visits WHERE vehicle_id=:v AND zone_id=:z AND exited_at IS NOT NULL
                                        AND exited_at >= :since AND exited_at <= :at ORDER BY exited_at DESC LIMIT 1"""),
                                {'v': trip.vehicle_id, 'z': zone_id, 'since': captured - REJOIN, 'at': captured}).first()
            if recent is not None:
                db.execute(text("UPDATE geofence_visits SET exited_at=NULL, exit_trip_id=NULL WHERE id=:id"), {'id': recent.id})
            else:
                db.execute(text("""INSERT INTO geofence_visits (company_id, vehicle_id, driver_id, zone_id, zone_name, entered_at,
                                   entry_trip_id, started_inside) VALUES (:c, :v, :d, :z, :n, :at, :t, :s)"""),
                           {'c': trip.company_id, 'v': trip.vehicle_id, 'd': trip.driver_id, 'z': zone_id,
                            'n': str(zone.get('name') or zone_id)[:160], 'at': captured, 't': trip.id, 's': first_point})
        elif not inside and open_visit is not None:
            db.execute(text("""UPDATE geofence_visits SET exited_at=GREATEST(:at, entered_at), exit_trip_id=:t
                               WHERE id=:id"""), {'at': captured, 't': trip.id, 'id': open_visit.id})
