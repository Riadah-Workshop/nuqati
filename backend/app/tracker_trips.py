"""The database side of the vehicle's own trips (rules: app/tracker_trips_logic.py; table vehicle_trips, migration 0046).

Called by the tracker receiver after it has saved a batch of points (`apply_new_points`), by the receiver's timer for a
tracker that went quiet (`close_silent_trips`), and by a manager who asks for a vehicle's trips to be made again
(`rebuild`). All three hold the device row locked, so one tracker's trips are only ever worked on by one of them.

Source of the vehicle's record (21 December 2026, the owner), in this order: its tracker; else its dashcam (a dashcam with its own SIM
and GPS reports positions as a tracker does: telematics_devices.kind = 'dashcam'); else its driver's phone. So a dashcam's positions
make trips only while the vehicle's tracker is not its source (`tracker_is_source`); beside a tracker the dashcam gives video only.

Mileage: a vehicle with a tracker (or a dashcam as its source) takes its kilometres from that device's trips. Each kept trip adds its distance to the
vehicle once, with an odometer reading of source GPS_TRACKER; making the trips again takes the old additions back first.
`tracker_covers` tells the phone-trip code to leave the vehicle's mileage alone while the tracker is the vehicle's source.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from . import tracker_params as tp
from . import tracker_trips_logic as tl

log = logging.getLogger('nuqati.tracker_trips')

BATCH = 2000                    # points read at a time
DRIVER_LINK_WINDOW = timedelta(hours=12)   # a trip older than this when it is made gets no driver: the link may have changed since
LAST_ID = 9223372036854775807
# A tracker that reported in the last day is the vehicle's source (it sleeps and wakes every few hours when parked); one silent
# for longer is not, and the vehicle falls back on its driver's phone, as a vehicle without a tracker.
TRACKER_IS_SOURCE_FOR = timedelta(hours=24)


def _at(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, timezone.utc)


def _seconds(when: datetime | None) -> float | None:
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.timestamp()


def _value(raw_io: str | None, key: int | None):
    if not raw_io or key is None:
        return None
    try:
        return json.loads(raw_io).get('io', {}).get(str(key))
    except (ValueError, AttributeError):
        return None


def odometer_of(raw_io: str | None, vendor: str = 'teltonika') -> float | None:
    """The tracker's own odometer in metres from the stored record, when the make has one and sent it."""
    value = _value(raw_io, tp.odometer_key(vendor))
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else None


def movement_of(raw_io: str | None, vendor: str = 'teltonika') -> bool | None:
    """Whether the tracker's accelerometer says the vehicle moves, when the make has that signal and sent it."""
    value = _value(raw_io, tp.movement_key(vendor))
    return bool(value) if isinstance(value, int) else None


def _point(row, vendor: str) -> tl.Point:
    return tl.Point(movement=movement_of(row['raw_io'], vendor), seconds=_seconds(row['recorded_at']), lat=row['latitude'], lon=row['longitude'],
                    speed_kmh=float(row['speed_kmh'] or 0), satellites=int(row['satellites'] or 0),
                    ignition=row['ignition'], odometer_m=odometer_of(row['raw_io'], vendor))


def _open_trip(row) -> tl.OpenTrip:
    pair = lambda a, b: (row[a], row[b]) if row[a] is not None and row[b] is not None else None     # noqa: E731
    anchor = (row['anchor_latitude'], row['anchor_longitude'], _seconds(row['anchor_at'])) if row['anchor_at'] is not None else None
    return tl.OpenTrip(started_s=_seconds(row['started_at']), last_s=_seconds(row['last_point_at']), by=row['start_reason'],
                       measured_m=row['measured_m'], max_speed_kmh=row['max_speed_kmh'], anchor=anchor,
                       start_pos=pair('start_latitude', 'start_longitude'), end_pos=pair('end_latitude', 'end_longitude'),
                       odometer_start_m=row['odometer_start_m'], odometer_last_m=row['odometer_last_m'],
                       still_since_s=_seconds(row['still_since']))


def _lock_device(db, device_id: int):
    return db.execute(text('''SELECT id, company_id, vehicle_id, kind, vendor, trip_cursor_at FROM telematics_devices
                              WHERE id = :id FOR UPDATE'''), {'id': device_id}).mappings().first()


def _active_row(db, device_id: int):
    return db.execute(text("SELECT * FROM vehicle_trips WHERE device_id = :d AND status = 'active'"), {'d': device_id}).mappings().first()


def _add_mileage(db, vehicle_id: int, trip_id: int, km: float) -> float:
    """Add a finished trip's kilometres to the vehicle, once. Returns what was added."""
    if km <= 0:
        return 0.0
    vehicle = db.execute(text('SELECT company_id, odometer_km FROM vehicles WHERE id = :v FOR UPDATE'), {'v': vehicle_id}).mappings().first()
    if not vehicle or vehicle['odometer_km'] is None:
        return 0.0
    reading = vehicle['odometer_km'] + km
    db.execute(text('UPDATE vehicles SET odometer_km = :r WHERE id = :v'), {'r': reading, 'v': vehicle_id})
    db.execute(text('''INSERT INTO odometer_readings (company_id, vehicle_id, reading_km, source, note, created_at)
                       VALUES (:c, :v, :r, 'GPS_TRACKER', :note, CURRENT_TIMESTAMP)'''),
               {'c': vehicle['company_id'], 'v': vehicle_id, 'r': reading, 'note': f'Tracker trip #{trip_id}: +{km:.3f} km'})
    return km


def _take_back_mileage(db, vehicle_id: int, trip_id: int, km: float):
    if km <= 0:
        return
    db.execute(text('SELECT 1 FROM vehicles WHERE id = :v FOR UPDATE'), {'v': vehicle_id})
    db.execute(text('UPDATE vehicles SET odometer_km = GREATEST(0, odometer_km - :km) WHERE id = :v AND odometer_km IS NOT NULL'),
               {'km': km, 'v': vehicle_id})
    db.execute(text("DELETE FROM odometer_readings WHERE vehicle_id = :v AND source = 'GPS_TRACKER' AND note LIKE :note"),
               {'v': vehicle_id, 'note': f'Tracker trip #{trip_id}: %'})


def _driver_for(db, vehicle_id: int, started_s: float, now: datetime) -> int | None:
    if now - _at(started_s) > DRIVER_LINK_WINDOW:
        return None
    return db.execute(text('SELECT assigned_driver_id FROM vehicles WHERE id = :v'), {'v': vehicle_id}).scalar()


def _working_values(trip: tl.OpenTrip) -> dict:
    lat = lambda pos: pos[0] if pos else None       # noqa: E731
    lon = lambda pos: pos[1] if pos else None       # noqa: E731
    return {'last': _at(trip.last_s), 'by': trip.by, 'km': trip.distance_m / 1000, 'top': trip.max_speed_kmh,
            'slat': lat(trip.start_pos), 'slon': lon(trip.start_pos), 'elat': lat(trip.end_pos), 'elon': lon(trip.end_pos),
            'measured': trip.measured_m,
            'alat': trip.anchor[0] if trip.anchor else None, 'alon': trip.anchor[1] if trip.anchor else None,
            'aat': _at(trip.anchor[2]) if trip.anchor else None,
            'ostart': trip.odometer_start_m, 'olast': trip.odometer_last_m,
            'still': _at(trip.still_since_s) if trip.still_since_s is not None else None}


def _save_open(db, device, row_id: int | None, trip: tl.OpenTrip, now: datetime) -> int:
    values = _working_values(trip)
    if row_id is None:
        return db.execute(text('''INSERT INTO vehicle_trips (company_id, vehicle_id, device_id, driver_id, started_at, status, start_reason,
                distance_km, max_speed_kmh, start_latitude, start_longitude, end_latitude, end_longitude, last_point_at, measured_m,
                anchor_latitude, anchor_longitude, anchor_at, odometer_start_m, odometer_last_m, still_since)
            VALUES (:c, :v, :d, :driver, :started, 'active', :by, :km, :top, :slat, :slon, :elat, :elon, :last, :measured,
                :alat, :alon, :aat, :ostart, :olast, :still) RETURNING id'''),
            {**values, 'c': device['company_id'], 'v': device['vehicle_id'], 'd': device['id'], 'started': _at(trip.started_s),
             'driver': _driver_for(db, device['vehicle_id'], trip.started_s, now)}).scalar_one()
    db.execute(text('''UPDATE vehicle_trips SET start_reason = :by, distance_km = :km, max_speed_kmh = :top,
            start_latitude = :slat, start_longitude = :slon, end_latitude = :elat, end_longitude = :elon, last_point_at = :last,
            measured_m = :measured, anchor_latitude = :alat, anchor_longitude = :alon, anchor_at = :aat,
            odometer_start_m = :ostart, odometer_last_m = :olast, still_since = :still WHERE id = :id'''), {**values, 'id': row_id})
    return row_id


def _save_closed(db, device, row_id: int | None, trip: tl.ClosedTrip, now: datetime) -> int | None:
    """Write a trip that ended. A trip too small to keep leaves no row. Returns the row's id, or None."""
    if not trip.kept:
        if row_id is not None:
            db.execute(text('DELETE FROM vehicle_trips WHERE id = :id'), {'id': row_id})
        return None
    lat = lambda pos: pos[0] if pos else None       # noqa: E731
    lon = lambda pos: pos[1] if pos else None       # noqa: E731
    values = {'ended': _at(trip.ended_s), 'by': trip.by, 'reason': trip.end_reason, 'km': trip.distance_m / 1000, 'top': trip.max_speed_kmh,
              'slat': lat(trip.start_pos), 'slon': lon(trip.start_pos), 'elat': lat(trip.end_pos), 'elon': lon(trip.end_pos)}
    if row_id is None:
        row_id = db.execute(text('''INSERT INTO vehicle_trips (company_id, vehicle_id, device_id, driver_id, started_at, ended_at, status,
                start_reason, end_reason, distance_km, max_speed_kmh, start_latitude, start_longitude, end_latitude, end_longitude, last_point_at)
            VALUES (:c, :v, :d, :driver, :started, :ended, 'completed', :by, :reason, :km, :top, :slat, :slon, :elat, :elon, :ended)
            RETURNING id'''),
            {**values, 'c': device['company_id'], 'v': device['vehicle_id'], 'd': device['id'], 'started': _at(trip.started_s),
             'driver': _driver_for(db, device['vehicle_id'], trip.started_s, now)}).scalar_one()
    else:
        db.execute(text('''UPDATE vehicle_trips SET ended_at = :ended, status = 'completed', start_reason = :by, end_reason = :reason,
                distance_km = :km, max_speed_kmh = :top, start_latitude = :slat, start_longitude = :slon,
                end_latitude = :elat, end_longitude = :elon, still_since = NULL WHERE id = :id'''), {**values, 'id': row_id})
    added = _add_mileage(db, device['vehicle_id'], row_id, trip.distance_m / 1000)
    if added:
        db.execute(text('UPDATE vehicle_trips SET odometer_added_km = :km WHERE id = :id'), {'km': added, 'id': row_id})
    return row_id


def _run(db, device, after: datetime | None, from_at: datetime | None, now: datetime) -> dict:
    """Turn the device's points into trips: those newer than `after`, or from `from_at` on (one of the two)."""
    active = _active_row(db, device['id'])
    row_id = active['id'] if active else None
    trip = _open_trip(active) if active else None
    newest = after
    made = 0
    # strictly after `after`, or from `from_at` on
    last_seen = (after if after is not None else from_at - timedelta(microseconds=1), LAST_ID)
    while True:
        rows = db.execute(text('''SELECT id, recorded_at, latitude, longitude, speed_kmh, satellites, ignition, raw_io
                FROM telematics_points WHERE device_id = :d AND (recorded_at, id) > (:t, :i)
                ORDER BY recorded_at, id LIMIT :n'''), {'d': device['id'], 't': last_seen[0], 'i': last_seen[1], 'n': BATCH}).mappings().all()
        if not rows:
            break
        last_seen = (rows[-1]['recorded_at'], rows[-1]['id'])
        newest = rows[-1]['recorded_at']
        # one point at a time, so that each trip that ends is written before the next one starts
        for row in rows:
            closed, still_open = tl.advance(trip, [_point(row, device['vendor'])])
            for done in closed:
                made += 1 if _save_closed(db, device, row_id, done, now) else 0
                row_id = None
            trip = still_open
            if trip is not None and row_id is None:
                row_id = _save_open(db, device, None, trip, now)
        if len(rows) < BATCH:
            break
    if trip is not None:
        _save_open(db, device, row_id, trip, now)
    if newest is not None:
        db.execute(text('UPDATE telematics_devices SET trip_cursor_at = :t WHERE id = :id'), {'t': newest, 'id': device['id']})
    return {'completed': made, 'open': trip is not None}


def _rebuild_locked(db, device, from_at: datetime, now: datetime) -> dict:
    affected = db.execute(text('''SELECT id, started_at, odometer_added_km FROM vehicle_trips
            WHERE device_id = :d AND (ended_at IS NULL OR ended_at >= :t)'''), {'d': device['id'], 't': from_at}).mappings().all()
    start = min([from_at] + [row['started_at'] for row in affected])
    for row in affected:
        _take_back_mileage(db, device['vehicle_id'], row['id'], row['odometer_added_km'])
    if affected:
        db.execute(text('DELETE FROM vehicle_trips WHERE id = ANY(:ids)'), {'ids': [row['id'] for row in affected]})
    result = _run(db, device, None, start, now)
    result['replaced'] = len(affected)
    return result


def apply_new_points(db, device_id: int, oldest_new: datetime, now: datetime | None = None) -> dict:
    """After new points were saved for a device. `oldest_new` is the oldest of them. Commits."""
    now = now or datetime.now(timezone.utc)
    device = _lock_device(db, device_id)
    if not device:
        return {'completed': 0, 'open': False}
    if _video_only(db, device, oldest_new, now):
        # the vehicle's tracker is its source: these positions make no trips. The cursor moves on, so that the dashcam starts
        # from its new positions, not from these, on the day the tracker is no longer the source.
        db.execute(text('''UPDATE telematics_devices SET trip_cursor_at = (SELECT max(recorded_at) FROM telematics_points WHERE device_id = :d)
                           WHERE id = :d'''), {'d': device_id})
        db.commit()
        return {'completed': 0, 'open': False}
    cursor = device['trip_cursor_at']
    if cursor is not None and oldest_new <= cursor:
        # points older than what was already used (the tracker sends its newest records first, or kept some back): make the
        # trips again from there, so the result is the same in whatever order the points arrived
        result = _rebuild_locked(db, device, oldest_new, now)
    elif cursor is None:
        first = db.execute(text('SELECT min(recorded_at) FROM telematics_points WHERE device_id = :d'), {'d': device_id}).scalar()
        result = _run(db, device, None, first, now) if first is not None else {'completed': 0, 'open': False}
    else:
        result = _run(db, device, cursor, None, now)
    db.commit()
    return result


def rebuild(db, device_id: int, from_at: datetime, now: datetime | None = None) -> dict:
    """Make a device's trips again from `from_at` (a manager asked, or the rules changed). Commits."""
    now = now or datetime.now(timezone.utc)
    device = _lock_device(db, device_id)
    if not device or _video_only(db, device, from_at, now):
        db.rollback()
        return {'completed': 0, 'open': False, 'replaced': 0}
    result = _rebuild_locked(db, device, from_at, now)
    db.commit()
    return result


def close_silent_trips(db, now: datetime | None = None) -> int:
    """End the open trips whose tracker has sent nothing for NO_DATA_END_S. Commits. Returns how many were ended."""
    now = now or datetime.now(timezone.utc)
    quiet_before = now - timedelta(seconds=tl.NO_DATA_END_S)
    stale = db.execute(text("SELECT device_id FROM vehicle_trips WHERE status = 'active' AND last_point_at < :t"), {'t': quiet_before}).scalars().all()
    ended = 0
    for device_id in stale:
        device = _lock_device(db, device_id)
        active = _active_row(db, device_id) if device else None
        if active and active['last_point_at'] < quiet_before:
            _save_closed(db, device, active['id'], tl.close_for_silence(_open_trip(active)), now)
            ended += 1
        db.commit()
    return ended


def tracker_is_source(db, vehicle_id: int, started_at: datetime, ended_at: datetime | None) -> bool:
    """Did a TRACKER of the vehicle report during this time or in the day before? Then the tracker is the vehicle's source and
    a dashcam on the same vehicle gives video only."""
    ended_at = ended_at or datetime.now(timezone.utc)
    return bool(db.execute(text('''SELECT 1 FROM telematics_points p JOIN telematics_devices d ON d.id = p.device_id
            WHERE p.vehicle_id = :v AND d.enabled AND d.kind = 'tracker' AND p.recorded_at BETWEEN :a AND :b LIMIT 1'''),
            {'v': vehicle_id, 'a': started_at - TRACKER_IS_SOURCE_FOR, 'b': ended_at}).first())


def _video_only(db, device, started_at: datetime, ended_at: datetime) -> bool:
    return device['kind'] == 'dashcam' and tracker_is_source(db, device['vehicle_id'], started_at, ended_at)


def tracker_covers(db, vehicle_id: int, started_at: datetime, ended_at: datetime | None) -> bool:
    """Was a device of the vehicle (its tracker, or its dashcam) its source at this time: did one report during it or in the day
    before? Then the vehicle's record (trips, mileage) for that time is the device's, and a phone trip is only the driver's."""
    ended_at = ended_at or datetime.now(timezone.utc)
    return bool(db.execute(text('''SELECT 1 FROM telematics_points p JOIN telematics_devices d ON d.id = p.device_id
            WHERE p.vehicle_id = :v AND d.enabled AND p.recorded_at BETWEEN :a AND :b LIMIT 1'''),
            {'v': vehicle_id, 'a': started_at - TRACKER_IS_SOURCE_FOR, 'b': ended_at}).first())
