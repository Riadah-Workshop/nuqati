"""The GPS clean-up (docs/compliance/RETENTION_SCHEDULE.md, R1; the setting and its limits: app/gps_retention_logic.py).

OFF unless the server setting NUQATI_GPS_RETENTION_DAYS holds a number of days (120 or more). Unset, empty or 0 keeps everything.

What goes once it is set to N days:

* `driver_locations`: every point of a trip that ended more than N days ago, a whole trip at a time, so no route is left half drawn.
  A trip still active is never touched.
* `mobile_gps_sample_receipts`: the "this point is already stored" receipts of the same trips.
* `telematics_points`: tracker points (Teltonika) recorded more than N days ago.

What stays: the trip row itself (times, distance, driver, vehicle), driving events (they carry their own place and follow R2, still to
be decided), odometer readings and everything else. A report about a period older than N days that reads points (a route on the map,
speeding duration, "who was here") has nothing left to read for that period.

Runs about every six hours from the API's monitor thread (app/connectivity_alerts.py), in small batches with a pause between them and a
ceiling per run, and writes one security_audit row per run that found something (`retention.gps_purge`: the days, the cut-off and the
counts; never a place). With NUQATI_GPS_RETENTION_DRY_RUN=1 it only counts.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timezone

from sqlalchemy import text

from . import gps_retention_logic as rules
from .audit import audit

log = logging.getLogger(__name__)


def _settings(days, dry_run):
    if days is None:
        days, problem = rules.retention_days(os.environ.get(rules.DAYS_SETTING))
        if problem:
            log.warning('NUQATI_GPS_RETENTION_REFUSED %s', problem)
    else:
        days, problem = rules.retention_days(str(days))
        if problem:
            raise ValueError(problem)
    if dry_run is None:
        dry_run = rules.is_dry_run(os.environ.get(rules.DRY_RUN_SETTING))
    return days, dry_run


def _count(db, before) -> dict:
    """What a real run would delete now (dry run)."""
    locations = db.execute(text('''SELECT count(*) FROM driver_locations l JOIN trips t ON t.id = l.trip_id
        WHERE t.status <> 'active' AND COALESCE(t.ended_at, t.started_at) < :before'''), {'before': before}).scalar()
    receipts = db.execute(text('''SELECT count(*) FROM mobile_gps_sample_receipts r JOIN trips t ON t.id = r.trip_id
        WHERE t.status <> 'active' AND COALESCE(t.ended_at, t.started_at) < :before'''), {'before': before}).scalar()
    trackers = db.execute(text('SELECT count(*) FROM telematics_points WHERE recorded_at < :before'), {'before': before}).scalar()
    return {'trips': None, 'driver_locations': int(locations or 0), 'mobile_gps_sample_receipts': int(receipts or 0),
            'telematics_points': int(trackers or 0)}


def _delete(db, before, pause_seconds) -> dict:
    counts = {'trips': 0, 'driver_locations': 0, 'mobile_gps_sample_receipts': 0, 'telematics_points': 0}
    batches = 0
    # Trips that ended before the cut-off and still have points or receipts. Uses the index on driver_locations.trip_id and the
    # primary key of the receipts (trip_id first), so it stays cheap once the old points are gone.
    while batches < rules.BATCHES_PER_RUN:
        trip_ids = [row[0] for row in db.execute(text('''SELECT t.id FROM trips t
            WHERE t.status <> 'active' AND COALESCE(t.ended_at, t.started_at) < :before
              AND (EXISTS (SELECT 1 FROM driver_locations l WHERE l.trip_id = t.id)
                   OR EXISTS (SELECT 1 FROM mobile_gps_sample_receipts r WHERE r.trip_id = t.id))
            ORDER BY t.id LIMIT :n'''), {'before': before, 'n': rules.TRIPS_PER_BATCH})]
        if not trip_ids:
            break
        counts['driver_locations'] += db.execute(text('DELETE FROM driver_locations WHERE trip_id = ANY(:t)'), {'t': trip_ids}).rowcount or 0
        counts['mobile_gps_sample_receipts'] += db.execute(text('DELETE FROM mobile_gps_sample_receipts WHERE trip_id = ANY(:t)'),
                                                           {'t': trip_ids}).rowcount or 0
        counts['trips'] += len(trip_ids)
        db.commit()
        batches += 1
        if pause_seconds:
            time.sleep(pause_seconds)
    # Tracker points, one vehicle at a time (the index is vehicle_id, recorded_at).
    vehicle_ids = [row[0] for row in db.execute(text('SELECT id FROM vehicles ORDER BY id'))]
    for vehicle_id in vehicle_ids:
        while batches < rules.BATCHES_PER_RUN:
            gone = db.execute(text('''DELETE FROM telematics_points WHERE id IN (
                SELECT id FROM telematics_points WHERE vehicle_id = :v AND recorded_at < :before LIMIT :n)'''),
                {'v': vehicle_id, 'before': before, 'n': rules.ROWS_PER_BATCH}).rowcount or 0
            db.commit()
            counts['telematics_points'] += gone
            if gone < rules.ROWS_PER_BATCH:
                break
            batches += 1
            if pause_seconds:
                time.sleep(pause_seconds)
    # The vehicle's own trips stay, as phone trips do, but the positions kept on them (where the trip started and ended) are precise
    # locations and go with the points they came from.
    db.execute(text('''UPDATE vehicle_trips SET start_latitude = NULL, start_longitude = NULL, end_latitude = NULL, end_longitude = NULL,
            anchor_latitude = NULL, anchor_longitude = NULL, anchor_at = NULL
        WHERE status <> 'active' AND COALESCE(ended_at, started_at) < :before
          AND (start_latitude IS NOT NULL OR end_latitude IS NOT NULL OR anchor_latitude IS NOT NULL)'''), {'before': before})
    db.commit()
    counts['finished'] = batches < rules.BATCHES_PER_RUN
    return counts


def purge_old_gps(db, now: datetime | None = None, days: int | None = None, dry_run: bool | None = None,
                  pause_seconds: float | None = None) -> dict:
    """Delete (or, in a dry run, count) the GPS points older than the setting allows. Returns what it did. Commits.

    days and dry_run default to the server settings; tests pass them. Returns {'enabled': False} while the clean-up is off."""
    days, dry_run = _settings(days, dry_run)
    if days <= 0:
        return {'enabled': False}
    now = now or datetime.now(timezone.utc)
    before = rules.delete_before(now, days)
    pause = rules.PAUSE_SECONDS if pause_seconds is None else pause_seconds
    counts = _count(db, before) if dry_run else _delete(db, before, pause)
    found = counts['driver_locations'] + counts['mobile_gps_sample_receipts'] + counts['telematics_points']
    result = {'enabled': True, 'dry_run': dry_run, 'days': days, 'before': before.isoformat(), **counts}
    if found:
        audit(db, 'retention.gps_purge', target_type='retention', target_id='R1',
              detail={'days': days, 'before': before.date().isoformat(), 'dry_run': dry_run, 'trips': counts['trips'],
                      'gps_points': counts['driver_locations'], 'receipts': counts['mobile_gps_sample_receipts'],
                      'tracker_points': counts['telematics_points']})
        db.commit()
        log.info('NUQATI_GPS_RETENTION dry_run=%s days=%s before=%s trips=%s gps_points=%s receipts=%s tracker_points=%s',
                 dry_run, days, before.date().isoformat(), counts['trips'], counts['driver_locations'],
                 counts['mobile_gps_sample_receipts'], counts['telematics_points'])
    return result
