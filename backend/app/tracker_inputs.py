"""The database side of a tracker's inputs (rules: app/tracker_params.py; columns: migration 0048).

* `ignition_for_points`  the receiver asks, for a batch it is about to save, whether the engine is on in each record, by the
                         device's setting.
* `panic_alerts`         the receiver hands over the saved batch: a press of the panic button raises one SOS alert.
* `reapply`              after the setting changed: the stored records of the last days get their ignition again and the
                         vehicle's trips are made again from them.
* `parameters`           the newest value of every parameter the tracker sent, for the table in the dashboard.
* `detect`               which signal follows the driving (tracker_params.detect_ignition) over the stored records.
* `trip_events`          the changes of inputs and outputs during a trip, for Historical Tracking.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from . import tracker_params as tp
from . import tracker_trips
from . import tracker_trips_logic as tl

log = logging.getLogger('nuqati.tracker_inputs')

PANIC_FRESH = timedelta(minutes=30)     # a press found in old stored records raises no alarm now
PANIC_REPEAT = timedelta(minutes=10)    # a second press while an alert of the vehicle is still open adds no second alert
DETECT_RECORDS = 20000
PARAMETER_RECORDS = 60
MAX_TRIP_EVENTS = 300
BATCH = 2000


def _fix(row) -> bool:
    return (row['satellites'] or 0) >= tl.MIN_SATELLITES and not (abs(row['latitude']) < 1e-6 and abs(row['longitude']) < 1e-6)


def ignition_for_points(device, points: list[dict]) -> None:
    """Set each point's 'ignition' by the device's setting, from the record itself (in place)."""
    for point in points:
        point['ignition'] = tp.ignition_of(device['vendor'], tp.io_of(point.get('raw_io')), device['ignition_source'])


def panic_alerts(db, device, points: list[dict], now: datetime | None = None) -> list[int]:
    """A press of the panic button (the input going from off to on) raises an SOS alert for the vehicle. Commits.

    One press, one alert: the input's last state is kept on the device. A press older than PANIC_FRESH (records the tracker had
    stored) only moves the state; a press while the vehicle already has an open tracker alert of the last PANIC_REPEAT adds none.
    Returns the ids of the alerts raised.
    """
    now = now or datetime.now(timezone.utc)
    number = tp.panic_number(device['vendor'], device['panic_input'], device['ignition_source'])
    if number is None:
        return []
    state = bool(device['panic_on'])
    raised = []
    for point in sorted(points, key=lambda p: p['recorded_at']):
        pressed = tp.inputs_of(device['vendor'], tp.io_of(point.get('raw_io'))).get(number)
        if pressed is None:
            continue
        if pressed and not state and now - point['recorded_at'] <= PANIC_FRESH:
            open_already = db.execute(text('''SELECT 1 FROM sos_alerts WHERE vehicle_id = :v AND source = 'tracker' AND acknowledged_at IS NULL
                                              AND raised_at >= :since LIMIT 1'''), {'v': device['vehicle_id'], 'since': now - PANIC_REPEAT}).first()
            if not open_already:
                fix = (point.get('satellites') or 0) >= tl.MIN_SATELLITES and not (abs(point['latitude']) < 1e-6 and abs(point['longitude']) < 1e-6)
                driver_id = db.execute(text('SELECT assigned_driver_id FROM vehicles WHERE id = :v'), {'v': device['vehicle_id']}).scalar()
                raised.append(db.execute(text('''INSERT INTO sos_alerts (company_id, driver_id, vehicle_id, raised_at, latitude, longitude, accuracy_m, source)
                        VALUES (:c, :d, :v, :t, :la, :lo, NULL, 'tracker') RETURNING id'''),
                        {'c': device['company_id'], 'd': driver_id, 'v': device['vehicle_id'], 't': point['recorded_at'],
                         'la': point['latitude'] if fix else None, 'lo': point['longitude'] if fix else None}).scalar_one())
        state = bool(pressed)
    if state != bool(device['panic_on']):
        db.execute(text('UPDATE telematics_devices SET panic_on = :s WHERE id = :id'), {'s': state, 'id': device['id']})
    db.commit()
    for alert_id in raised:
        _tell_managers(alert_id)
    return raised


def _tell_managers(alert_id: int) -> None:
    """E-mail the company's managers, off the receiver's work: the alert is stored and shown on the dashboard either way."""
    def send():
        try:
            from .connectivity_alerts import _send_manager_email
            from .db import engine
            with engine.begin() as db:
                alert = db.execute(text('''SELECT s.company_id, s.latitude, s.longitude, v.plate_number, d.full_name
                        FROM sos_alerts s LEFT JOIN vehicles v ON v.id = s.vehicle_id LEFT JOIN drivers d ON d.id = s.driver_id
                        WHERE s.id = :i'''), {'i': alert_id}).mappings().first()
                if not alert:
                    return
                users = db.execute(text('''SELECT DISTINCT email FROM users WHERE company_id = :c AND role IN ('company_admin','fleet_manager')
                                           AND is_active = TRUE AND email NOT LIKE '%@login.nuqati.invalid' '''), {'c': alert['company_id']}).scalars().all()
            if not users:
                return
            where = (f"https://maps.google.com/?q={alert['latitude']},{alert['longitude']}" if alert['latitude'] is not None
                     else 'the tracker had no GPS fix')
            who = f" Driver linked to the vehicle: {alert['full_name']}." if alert['full_name'] else ''
            body = (f"Panic button pressed in vehicle {alert['plate_number'] or ''} (its tracker).{who}\nPlace: {where}\n"
                    'Open the Nuqati dashboard (SOS alerts) to acknowledge it.\n\n'
                    f"نقاطي: ضُغط زر الطوارئ في المركبة {alert['plate_number'] or ''} (جهاز التتبع).\n")
            _send_manager_email(list(users), 'Nuqati: panic button | زر الطوارئ', body)
            with engine.begin() as db:
                db.execute(text('UPDATE sos_alerts SET email_sent_at = CURRENT_TIMESTAMP WHERE id = :i'), {'i': alert_id})
        except Exception as error:
            log.warning('NUQATI_PANIC_EMAIL_FAILED alert_id=%s error=%s', alert_id, type(error).__name__)
    threading.Thread(target=send, name='nuqati-panic-email', daemon=True).start()


def reapply(db, device, days: int) -> dict:
    """The setting changed: give the stored records of the last `days` days their ignition again, then make the trips again."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    last, changed = (since, 0), 0
    while True:
        rows = db.execute(text('''SELECT id, recorded_at, ignition, raw_io FROM telematics_points
                WHERE device_id = :d AND (recorded_at, id) > (:t, :i) ORDER BY recorded_at, id LIMIT :n'''),
                {'d': device['id'], 't': last[0], 'i': last[1], 'n': BATCH}).mappings().all()
        if not rows:
            break
        last = (rows[-1]['recorded_at'], rows[-1]['id'])
        buckets: dict[object, list[int]] = {True: [], False: [], None: []}
        for row in rows:
            now_on = tp.ignition_of(device['vendor'], tp.io_of(row['raw_io']), device['ignition_source'])
            if now_on != row['ignition']:
                buckets[now_on].append(row['id'])
        for value, ids in buckets.items():
            if ids:
                db.execute(text('UPDATE telematics_points SET ignition = :v WHERE id = ANY(:ids)'), {'v': value, 'ids': ids})
                changed += len(ids)
        if len(rows) < BATCH:
            break
    db.commit()
    result = tracker_trips.rebuild(db, device['id'], since)
    return {'records_changed': changed, 'trips_completed': result['completed'], 'trip_open': result['open']}


def detect(db, device, days: int) -> dict:
    rows = db.execute(text('''SELECT latitude, longitude, speed_kmh, satellites, raw_io FROM telematics_points
            WHERE device_id = :d AND recorded_at >= :since ORDER BY recorded_at DESC, id DESC LIMIT :n'''),
            {'d': device['id'], 'since': datetime.now(timezone.utc) - timedelta(days=days), 'n': DETECT_RECORDS}).mappings().all()
    return tp.detect_ignition(device['vendor'], [{'io': tp.io_of(r['raw_io']), 'speed_kmh': float(r['speed_kmh'] or 0), 'fix': _fix(r)} for r in rows])


def parameters(db, device) -> dict:
    """The newest value of every parameter the tracker sent in its last records, grouped, with when each was last sent."""
    rows = db.execute(text('''SELECT recorded_at, received_at, latitude, longitude, speed_kmh, heading, satellites, altitude_m, ignition, raw_io
            FROM telematics_points WHERE device_id = :d ORDER BY recorded_at DESC, id DESC LIMIT :n'''),
            {'d': device['id'], 'n': PARAMETER_RECORDS}).mappings().all()
    vendor, source = device['vendor'], device['ignition_source']
    resolved = tp.resolved_source(vendor, source)
    panic = tp.panic_number(vendor, device['panic_input'], source)
    settings = {'ignition_source': source, 'ignition_resolved': resolved, 'panic_input': device['panic_input'], 'panic_resolved': panic,
                'first_input': tp.first_input(vendor)}
    if not rows:
        return {'device_id': device['id'], 'recorded_at': None, 'received_at': None, 'settings': settings, 'parameters': [], 'inputs': []}
    newest = rows[0]
    fix = _fix(newest)
    position = [
        ('latitude', 'Latitude', 'خط العرض', newest['latitude'] if fix else None, f"{newest['latitude']:.6f}" if fix else 'no fix'),
        ('longitude', 'Longitude', 'خط الطول', newest['longitude'] if fix else None, f"{newest['longitude']:.6f}" if fix else 'no fix'),
        ('speed', 'Speed', 'السرعة', newest['speed_kmh'], f"{round(newest['speed_kmh'] or 0)} km/h"),
        ('heading', 'Heading', 'الاتجاه', newest['heading'], f"{newest['heading'] or 0}°"),
        ('altitude', 'Altitude', 'الارتفاع', newest['altitude_m'], f"{newest['altitude_m'] or 0} m"),
        ('satellites', 'Satellites', 'الأقمار الصناعية', newest['satellites'], str(newest['satellites'] or 0)),
        ('ignition', 'Ignition (as Nuqati reads it)', 'التشغيل (كما يقرؤه نقاطي)', newest['ignition'],
         'unknown' if newest['ignition'] is None else 'on' if newest['ignition'] else 'off'),
    ]
    found = [{'key': key, 'group': 'position', 'name_en': en, 'name_ar': ar, 'kind': 'bool' if key == 'ignition' else 'num',
              'value': value, 'text': shown, 'recorded_at': newest['recorded_at']} for key, en, ar, value, shown in position]
    seen = set()
    inputs: dict[int, dict] = {}
    for row in rows:
        io = tp.io_of(row['raw_io'])
        for item in tp.describe(vendor, io):
            if item['key'] not in seen:
                seen.add(item['key'])
                found.append({**item, 'recorded_at': row['recorded_at']})
        for number, on in tp.inputs_of(vendor, io).items():
            inputs.setdefault(number, {'number': number, 'on': on, 'recorded_at': row['recorded_at']})
    for number, item in inputs.items():
        item['role'] = 'ignition' if resolved == f'input:{number}' else 'panic' if panic == number else ''
    order = {group: n for n, group in enumerate(tp.GROUPS)}
    found.sort(key=lambda item: order.get(item['group'], len(order)))
    return {'device_id': device['id'], 'recorded_at': newest['recorded_at'], 'received_at': newest['received_at'], 'settings': settings,
            'parameters': found, 'inputs': [inputs[n] for n in sorted(inputs)]}


def trip_events(device, rows) -> list[dict]:
    """The inputs and outputs that changed during a trip. `rows`: the trip's records, oldest first (recorded_at, latitude,
    longitude, satellites, raw_io). The first record only sets the starting states."""
    vendor = device['vendor']
    resolved = tp.resolved_source(vendor, device['ignition_source'])
    panic = tp.panic_number(vendor, device['panic_input'], device['ignition_source'])
    state: dict[tuple[str, int], bool] = {}
    events = []
    for row in rows:
        io = tp.io_of(row['raw_io'])
        for kind, values in (('input', tp.inputs_of(vendor, io)), ('output', tp.outputs_of(vendor, io))):
            for number, on in values.items():
                before = state.get((kind, number))
                state[(kind, number)] = on
                if before is None or before == on:
                    continue
                role = '' if kind == 'output' else 'ignition' if resolved == f'input:{number}' else 'panic' if panic == number else ''
                fix = _fix(row)
                events.append({'recorded_at': row['recorded_at'].isoformat(), 'kind': kind, 'number': number, 'on': on, 'role': role,
                               'latitude': row['latitude'] if fix else None, 'longitude': row['longitude'] if fix else None})
                if len(events) >= MAX_TRIP_EVENTS:
                    return events
    return events
