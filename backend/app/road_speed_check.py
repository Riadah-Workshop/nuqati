"""Checking completed trips against the road's own speed limit (the rules: road_speed_logic.py). Runs in the API's background monitor
(connectivity_alerts.py), a few trips a minute, only for companies whose setting `road_speed` (Configuration) is 'trial' or 'on',
and only once road data has been loaded (features/road_speed.py).

* 'trial': each stretch of speeding is written to road_speed_findings; nothing else changes.
* 'on':    the same, and a stretch the phone did not already flag (the company's own rule) becomes a speeding event of the trip, so it
           counts in the score, the reports and the driver's list like any other. Where the road's limit is known the road's rule
           alone judges (23 December 2026): the phone's event by the general rule is not recorded there (road_limit_at).

A trip is checked once (a line in road_speed_trips), within three days of its end. A failure is logged and the trip is marked
'failed' so it is not tried again and again; it never touches the trip itself.
"""
import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import road_speed_logic as rules

log = logging.getLogger('nuqati.road_speed')
ACTIVE_KEY = 'road_data:active'
WITHIN = timedelta(days=3)
PER_ROUND = 20


def company_rules(db: Session, company_id: int) -> dict:
    """The company's own numbers (Road Speed page, Rules), or the defaults."""
    value = db.execute(text('SELECT value FROM app_settings WHERE key = :k'), {'k': rules.rules_key(company_id)}).scalar()
    try:
        return rules.clean_rules(json.loads(value) if value else None)
    except ValueError:
        return rules.clean_rules(None)


def active_version(db: Session) -> dict | None:
    value = db.execute(text('SELECT value FROM app_settings WHERE key = :k'), {'k': ACTIVE_KEY}).scalar()
    try:
        data = json.loads(value) if value else None
    except ValueError:
        return None
    return data if isinstance(data, dict) and isinstance(data.get('version'), int) else None


def _pieces(db: Session, version: int, points: list) -> dict:
    cells = set()
    for _, lat, lon, _, _ in points:
        cells.update(rules.cells_around(lat, lon))
    if not cells:
        return {}
    ys, xs = sorted({c[0] for c in cells}), sorted({c[1] for c in cells})
    out = {}
    for row in db.execute(text('''SELECT cell_y, cell_x, category, sign, one_way, lat1, lon1, lat2, lon2 FROM road_segments
                                  WHERE version = :v AND cell_y BETWEEN :y0 AND :y1 AND cell_x BETWEEN :x0 AND :x1'''),
                          {'v': version, 'y0': ys[0], 'y1': ys[-1], 'x0': xs[0], 'x1': xs[-1]}).all():
        if (row[0], row[1]) in cells:
            out.setdefault((row[0], row[1]), []).append((row[2], row[3], 1 if row[4] else 0, row[5], row[6], row[7], row[8]))
    return out


def road_limit_at(db: Session, trip, at) -> int | None:
    """The road's own limit where the trip was at `at`, when the company judges speeding by it (setting 'on'). None when the setting
    is off or on trial, or the road cannot be told there. The owner, 23 December 2026: "if the road's speed is there, the driver is
    judged by the road's speed and not by the general speed; if it is not clear, the general speed applies." So the phone's event
    by the general rule (over 100 on a 110 road) is not recorded where this gives a number (features/trips.py); the road's rule
    judges that stretch when the trip is checked."""
    from .features.geofence_zones import phase4_settings

    if phase4_settings(db, trip.company_id).get('road_speed', 'off') != 'on':
        return None
    active = active_version(db)
    if active is None:
        return None
    vehicle_class = db.execute(text("SELECT COALESCE(vehicle_class, 'LV') FROM vehicles WHERE id = :v"), {'v': trip.vehicle_id}).scalar() or 'LV'
    # the half minute before gives the direction of travel, which the matching needs
    points = [tuple(r) for r in db.execute(text('''SELECT recorded_at, latitude, longitude, accuracy_m, speed_kmh FROM driver_locations
                                                   WHERE trip_id = :t AND recorded_at BETWEEN :a AND :b ORDER BY recorded_at, id'''),
                                           {'t': trip.id, 'a': at - timedelta(seconds=30), 'b': at + timedelta(seconds=5)}).all()]
    pieces = _pieces(db, active['version'], points)

    def near(lat, lon):
        found = []
        for cell in rules.cells_around(lat, lon):
            found += pieces.get(cell, [])
        return found

    return rules.limit_at(rules.judge(points, near, vehicle_class, company_rules(db, trip.company_id)), at)


def check_trip(db: Session, trip_id: int, mode: str, version: int, excessive_margin: float, company_rules: dict | None = None) -> int:
    trip = db.execute(text('''SELECT t.id, t.company_id, t.driver_id, COALESCE(v.vehicle_class, 'LV') FROM trips t
                              LEFT JOIN vehicles v ON v.id = t.vehicle_id WHERE t.id = :t'''), {'t': trip_id}).first()
    points = [tuple(r) for r in db.execute(text('''SELECT recorded_at, latitude, longitude, accuracy_m, speed_kmh FROM driver_locations
                                                   WHERE trip_id = :t ORDER BY recorded_at, id'''), {'t': trip_id}).all()]
    pieces = _pieces(db, version, points)

    def near(lat, lon):
        found = []
        for cell in rules.cells_around(lat, lon):
            found += pieces.get(cell, [])
        return found

    judged = rules.judge(points, near, trip[3], company_rules)
    found = rules.stretches(judged, excessive_margin, company_rules, trip[3])
    km = rules.coverage(judged)
    phone = [r[0] for r in db.execute(text('''SELECT recorded_at FROM driving_events WHERE trip_id = :t
                                              AND event_type IN ('speeding', 'excessive_speeding')'''), {'t': trip_id}).all()]
    for f in found:
        flagged = rules.already_flagged(f, phone)
        event_id = None
        if mode == 'on' and not flagged:
            event_id = db.execute(text('''INSERT INTO driving_events (company_id, driver_id, trip_id, event_type, value, latitude, longitude, recorded_at)
                                          VALUES (:c, :d, :t, :k, :v, :la, :lo, :at) RETURNING id'''),
                                  {'c': trip[1], 'd': trip[2], 't': trip_id, 'k': f['kind'], 'v': f['peak_kmh'], 'la': f['latitude'],
                                   'lo': f['longitude'], 'at': f['started_at']}).scalar()
        db.execute(text('''INSERT INTO road_speed_findings (company_id, driver_id, trip_id, vehicle_class, kind, started_at, ended_at, seconds,
                               peak_kmh, limit_kmh, source, category, latitude, longitude, phone_flagged, mode, event_id)
                           VALUES (:c, :d, :t, :cls, :k, :s, :e, :sec, :peak, :lim, :src, :cat, :la, :lo, :ph, :m, :ev)'''),
                   {'c': trip[1], 'd': trip[2], 't': trip_id, 'cls': trip[3], 'k': f['kind'], 's': f['started_at'], 'e': f['ended_at'],
                    'sec': f['seconds'], 'peak': f['peak_kmh'], 'lim': f['limit_kmh'], 'src': f['source'], 'cat': f['category'],
                    'la': f['latitude'], 'lo': f['longitude'], 'ph': flagged, 'm': mode, 'ev': event_id})
    db.execute(text('''INSERT INTO road_speed_trips (trip_id, company_id, mode, road_data_version, km_sign, km_road, km_residential, km_street,
                           km_unknown, findings)
                       VALUES (:t, :c, :m, :v, :a, :b, :r, :s, :u, :n) ON CONFLICT (trip_id) DO NOTHING'''),
               {'t': trip_id, 'c': trip[1], 'm': mode, 'v': version, 'a': km['sign'], 'b': km['road'], 'r': km['residential'], 's': km['street'],
                'u': km['unknown'], 'n': len(found)})
    return len(found)


def check_trips(db: Session, now: datetime | None = None, limit: int = PER_ROUND) -> int:
    """Check up to `limit` trips that ended in the last three days and are not checked yet. Returns how many were checked."""
    from .features.geofence_zones import phase4_settings
    from .features.scoring import score_policy

    active = active_version(db)
    if active is None:
        return 0
    now = now or datetime.now(timezone.utc)
    rows = db.execute(text('''SELECT t.id, t.company_id FROM trips t
                              WHERE t.status = 'completed' AND COALESCE(t.is_passenger, false) = false AND t.ended_at > :since
                                AND NOT EXISTS (SELECT 1 FROM road_speed_trips r WHERE r.trip_id = t.id)
                              ORDER BY t.ended_at LIMIT 200'''), {'since': now - WITHIN}).all()
    modes, margins, numbers, done = {}, {}, {}, 0
    for trip_id, company_id in rows:
        if company_id not in modes:
            modes[company_id] = phase4_settings(db, company_id).get('road_speed', 'off')
            margins[company_id] = float(score_policy(db, company_id).get('excessive_speed_margin_kmh', 30) or 30)
            numbers[company_id] = company_rules(db, company_id)
        if modes[company_id] not in ('trial', 'on'):
            continue
        try:
            check_trip(db, trip_id, modes[company_id], active['version'], margins[company_id], numbers[company_id])
            db.commit()
        except Exception:
            db.rollback()
            log.exception('NUQATI_ROAD_SPEED_CHECK_FAILED trip=%s', trip_id)
            db.execute(text('''INSERT INTO road_speed_trips (trip_id, company_id, mode, road_data_version) VALUES (:t, :c, 'failed', :v)
                               ON CONFLICT (trip_id) DO NOTHING'''), {'t': trip_id, 'c': company_id, 'v': active['version']})
            db.commit()
        done += 1
        if done >= limit:
            break
    return done
