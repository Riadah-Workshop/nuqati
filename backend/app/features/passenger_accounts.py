"""Passenger accounts: the bus rider's side of the app, and the manager's attendance sheet and SOS list (December 2026).

A passenger is a `drivers` row with kind 'passenger' (app/rider_rules.py): he signs in as a driver does, but has no vehicle and records
no trips. The app asks:

* `GET  /api/v1/mobile/passenger/home`        what the home screen shows: on a bus or not, the bus, the office number
* `POST /api/v1/mobile/passenger/check-in`    board the bus whose code was scanned or typed
* `POST /api/v1/mobile/passenger/check-out`   leave it
* `POST /api/v1/mobile/passenger/arrived`     "I arrived safely", after the check-out
* `GET  /api/v1/mobile/passenger/attendance`  his own lines of a month
* `POST /api/v1/mobile/sos`                   raise an SOS (any app account: a driver's phone may send one too)

The passenger's place is sent with a check-in, a check-out and an SOS, and at no other time. The dashboard asks:

* `GET  /api/v1/fleet/attendance`                        the attendance sheet of a period
* `GET  /api/v1/fleet/sos-alerts`                        the SOS list (open ones first)
* `POST /api/v1/fleet/sos-alerts/{id}/acknowledge`       a manager says he has seen it
* `POST /api/v1/fleet/vehicles/{id}/boarding-code`       the code for a bus's sticker (made the first time)

Every fleet route reads one company only (auth.chosen_company) and none is open to the driver role."""
import logging
import secrets
import threading
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import rider_rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import engine, get_db
from ..models import Driver, DriverLocation, Trip, User, Vehicle
from .assistance import assistance_contacts
from .shared import own_driver, own_passenger

log = logging.getLogger('nuqati.passengers')
ROLES = ('super_admin', 'company_admin', 'fleet_manager', 'representative')
SHEET_MAX_DAYS, SHEET_MAX = 92, 5000


class Place(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=100000)


class CheckIn(Place):
    code: str = Field(min_length=1, max_length=64)


class Acknowledge(BaseModel):
    note: str = Field(default='', max_length=500)


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.isoformat() if value is not None else None


def _open_line(db, driver_id: int, now: datetime):
    row = db.execute(text('''SELECT id, vehicle_id, checked_in_at, checked_out_at, arrived_safe_at FROM passenger_attendance
                             WHERE driver_id = :d ORDER BY checked_in_at DESC, id DESC LIMIT 1'''), {'d': driver_id}).mappings().first()
    return row, bool(row and rider_rules.is_open(row['checked_in_at'], row['checked_out_at'], now))


def _bus(db, vehicle_id: int, company_id: int, now: datetime):
    """What a passenger may know about a bus of his company: plate, model, door number, its driver's name and number, and where it
    is when a place newer than 15 minutes exists."""
    v = db.get(Vehicle, vehicle_id)
    if v is None or v.company_id != company_id:
        return None
    driver = db.get(Driver, v.assigned_driver_id) if v.assigned_driver_id else None
    place = db.execute(select(DriverLocation.latitude, DriverLocation.longitude, DriverLocation.recorded_at)
                       .join(Trip, Trip.id == DriverLocation.trip_id)
                       .where(Trip.vehicle_id == v.id, Trip.company_id == company_id, DriverLocation.company_id == company_id,
                              DriverLocation.recorded_at >= now - rider_rules.BUS_FRESH_FOR)
                       .order_by(DriverLocation.recorded_at.desc()).limit(1)).first()
    return {'vehicle_id': v.id, 'plate_number': v.plate_number, 'make_model': v.make_model or '', 'door_number': v.door_number or '',
            'driver_name': driver.full_name if driver else '', 'driver_phone': driver.phone if driver else '',
            'position': {'latitude': place[0], 'longitude': place[1], 'recorded_at': _iso(place[2])} if place else None}


def _home(db, d: Driver):
    now = _now()
    row, on_board = _open_line(db, d.id, now)
    return {'on_board': on_board,
            'attendance_id': row['id'] if row else None,
            'checked_in_at': _iso(row['checked_in_at']) if row else None,
            'checked_out_at': _iso(row['checked_out_at']) if row else None,
            'can_confirm_arrival': bool(row and rider_rules.may_confirm_arrival(row['checked_out_at'], row['arrived_safe_at'], now)),
            'arrived_safe_at': _iso(row['arrived_safe_at']) if row else None,
            # the bus he is on, or the last one he rode
            'bus': _bus(db, row['vehicle_id'], d.company_id, now) if row else None,
            'office_phone': assistance_contacts(db).get('manager', '')}


@app.get('/api/v1/mobile/passenger/home')
def passenger_home(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _home(db, own_passenger(db, user))


@app.post('/api/v1/mobile/passenger/check-in', status_code=201)
def passenger_check_in(payload: CheckIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = own_passenger(db, user)
    code = rider_rules.clean_code(payload.code)
    if not code:
        raise HTTPException(422, 'This is not a bus code')
    v = db.scalar(select(Vehicle).where(Vehicle.boarding_code == code, Vehicle.company_id == d.company_id))
    if v is None:
        raise HTTPException(404, 'No bus of your company has this code')
    # one boarding at a time: serialize on the person, then close whatever was left open
    db.scalar(select(Driver).where(Driver.id == d.id).with_for_update())
    now = _now()
    row, on_board = _open_line(db, d.id, now)
    if on_board and row['vehicle_id'] == v.id:
        return _home(db, d)  # scanned twice: the boarding that exists stands
    if row and row['checked_out_at'] is None:
        db.execute(text('UPDATE passenger_attendance SET checked_out_at = :t, system_closed = true WHERE id = :i AND checked_out_at IS NULL'),
                   {'t': now, 'i': row['id']})
    db.execute(text('''INSERT INTO passenger_attendance (company_id, driver_id, vehicle_id, checked_in_at, in_latitude, in_longitude)
                       VALUES (:c, :d, :v, :t, :la, :lo)'''),
               {'c': d.company_id, 'd': d.id, 'v': v.id, 't': now, 'la': payload.latitude, 'lo': payload.longitude})
    db.commit()
    return _home(db, d)


@app.post('/api/v1/mobile/passenger/check-out')
def passenger_check_out(payload: Place, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = own_passenger(db, user)
    now = _now()
    row, on_board = _open_line(db, d.id, now)
    if not on_board:
        raise HTTPException(409, 'You are not checked in to a bus')
    db.execute(text('''UPDATE passenger_attendance SET checked_out_at = :t, out_latitude = :la, out_longitude = :lo
                       WHERE id = :i AND checked_out_at IS NULL'''), {'t': now, 'la': payload.latitude, 'lo': payload.longitude, 'i': row['id']})
    db.commit()
    return _home(db, d)


@app.post('/api/v1/mobile/passenger/arrived')
def passenger_arrived(db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = own_passenger(db, user)
    now = _now()
    row, _on_board = _open_line(db, d.id, now)
    if not row or not rider_rules.may_confirm_arrival(row['checked_out_at'], row['arrived_safe_at'], now):
        raise HTTPException(409, 'There is no finished ride to confirm')
    db.execute(text('UPDATE passenger_attendance SET arrived_safe_at = :t WHERE id = :i AND arrived_safe_at IS NULL'), {'t': now, 'i': row['id']})
    db.commit()
    return _home(db, d)


def _line(row, now):
    return {'id': row['id'], 'driver_id': row['driver_id'], 'passenger_name': row['passenger_name'], 'vehicle_id': row['vehicle_id'],
            'plate_number': row['plate_number'], 'door_number': row['door_number'] or '',
            'checked_in_at': _iso(row['checked_in_at']), 'checked_out_at': _iso(row['checked_out_at']),
            'in_latitude': row['in_latitude'], 'in_longitude': row['in_longitude'],
            'out_latitude': row['out_latitude'], 'out_longitude': row['out_longitude'],
            'system_closed': bool(row['system_closed']), 'arrived_safe_at': _iso(row['arrived_safe_at']),
            'state': 'no_check_out' if row['system_closed'] else rider_rules.state(row['checked_in_at'], row['checked_out_at'], now),
            'minutes': None if row['system_closed'] else rider_rules.minutes_on_board(row['checked_in_at'], row['checked_out_at'])}


SHEET_SQL = '''SELECT a.id, a.driver_id, d.full_name AS passenger_name, a.vehicle_id, v.plate_number, v.door_number,
                      a.checked_in_at, a.checked_out_at, a.in_latitude, a.in_longitude, a.out_latitude, a.out_longitude,
                      a.system_closed, a.arrived_safe_at
               FROM passenger_attendance a
               JOIN drivers d ON d.id = a.driver_id AND d.company_id = a.company_id
               JOIN vehicles v ON v.id = a.vehicle_id AND v.company_id = a.company_id
               WHERE a.company_id = :c AND a.checked_in_at >= :s AND a.checked_in_at < :e
                 AND (CAST(:v AS integer) IS NULL OR a.vehicle_id = CAST(:v AS integer))
                 AND (CAST(:d AS integer) IS NULL OR a.driver_id = CAST(:d AS integer))
               ORDER BY a.checked_in_at DESC, a.id DESC LIMIT :n'''


@app.get('/api/v1/mobile/passenger/attendance')
def passenger_own_attendance(month: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = own_passenger(db, user)
    bounds = rider_rules.month_range(month)
    if bounds is None:
        raise HTTPException(422, 'Month must be YYYY-MM')
    now = _now()
    rows = db.execute(text(SHEET_SQL), {'c': d.company_id, 's': bounds[0], 'e': bounds[1], 'v': None, 'd': d.id, 'n': 400}).mappings().all()
    lines = [_line(row, now) for row in rows]
    return {'month': month, 'days': len({line['checked_in_at'][:10] for line in lines}), 'lines': lines}


def _notify_managers(alert_id: int, company_id: int, name: str, plate: str, latitude, longitude, crash: str = '') -> None:
    """Tell the company's managers by e-mail, off the request: the SOS is stored and shown on the dashboard whether or not this works.
    `crash`: for a possible crash the phone found (crash_checks.py), what happened ('no_answer' or 'help'); the e-mail says so."""
    def send():
        try:
            from ..connectivity_alerts import _send_manager_email
            with engine.begin() as db:
                users = db.execute(text('''SELECT DISTINCT email FROM users WHERE company_id = :c AND role IN ('company_admin','fleet_manager')
                                           AND is_active = TRUE AND email NOT LIKE '%@login.nuqati.invalid' '''), {'c': company_id}).scalars().all()
            if not users:
                return
            where = f'https://maps.google.com/?q={latitude},{longitude}' if latitude is not None and longitude is not None else 'no location was sent'
            if crash:
                what = 'did not answer "Are you OK?" within 30 seconds' if crash == 'no_answer' else 'asked for help'
                what_ar = 'لم يرد على سؤال «هل أنت بخير؟» خلال 30 ثانية' if crash == 'no_answer' else 'طلب المساعدة'
                body = (f'Possible crash: the phone of {name}' + (f' (vehicle {plate})' if plate else '') + f' felt a hard impact and the vehicle '
                        f'stopped. The driver {what}.\nPlace: {where}\nCall the driver, then acknowledge it on the Nuqati dashboard (SOS alerts).\n\n'
                        f'نقاطي: احتمال حادث. رصد هاتف {name}' + (f' (المركبة {plate})' if plate else '') + f' صدمة قوية وتوقفت المركبة، والسائق {what_ar}.\n')
                subject = 'Nuqati: possible crash | احتمال حادث'
            else:
                body = (f'SOS from {name}' + (f' on bus {plate}' if plate else '') + f'.\nPlace: {where}\n'
                        'Open the Nuqati dashboard (SOS alerts) to acknowledge it.\n\n'
                        f'نقاطي: نداء استغاثة من {name}' + (f' في الحافلة {plate}' if plate else '') + '.\n')
                subject = 'Nuqati: SOS | نداء استغاثة'
            _send_manager_email(list(users), subject, body)
            with engine.begin() as db:
                db.execute(text('UPDATE sos_alerts SET email_sent_at = CURRENT_TIMESTAMP WHERE id = :i'), {'i': alert_id})
        except Exception as error:  # never the passenger's problem
            log.warning('NUQATI_SOS_EMAIL_FAILED alert_id=%s error=%s', alert_id, type(error).__name__)
    threading.Thread(target=send, name='nuqati-sos-email', daemon=True).start()


@app.post('/api/v1/mobile/sos', status_code=201)
def raise_sos(payload: Place, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = own_driver(db, user)
    now = _now()
    # a second press within a minute is the same emergency: answer with the alert that exists
    recent = db.execute(text('''SELECT id, raised_at FROM sos_alerts WHERE driver_id = :d AND acknowledged_at IS NULL AND raised_at >= :t
                                ORDER BY raised_at DESC LIMIT 1'''), {'d': d.id, 't': now - timedelta(minutes=1)}).mappings().first()
    if recent:
        if payload.latitude is not None and payload.longitude is not None:
            db.execute(text('UPDATE sos_alerts SET latitude = :la, longitude = :lo, accuracy_m = :a WHERE id = :i'),
                       {'la': payload.latitude, 'lo': payload.longitude, 'a': payload.accuracy_m, 'i': recent['id']})
            db.commit()
        return {'id': recent['id'], 'raised_at': _iso(recent['raised_at']), 'repeated': True}
    vehicle_id = None
    if d.kind == 'passenger':
        row, on_board = _open_line(db, d.id, now)
        vehicle_id = row['vehicle_id'] if on_board else None
    else:
        vehicle_id = db.scalar(select(Vehicle.id).where(Vehicle.assigned_driver_id == d.id, Vehicle.company_id == d.company_id))
    alert_id = db.execute(text('''INSERT INTO sos_alerts (company_id, driver_id, vehicle_id, raised_at, latitude, longitude, accuracy_m)
                                  VALUES (:c, :d, :v, :t, :la, :lo, :a) RETURNING id'''),
                          {'c': d.company_id, 'd': d.id, 'v': vehicle_id, 't': now, 'la': payload.latitude, 'lo': payload.longitude,
                           'a': payload.accuracy_m}).scalar()
    audit(db, 'sos.raise', actor=user, target_type='driver', target_id=d.id, company_id=d.company_id, detail={'alert_id': alert_id})
    db.commit()
    plate = db.scalar(select(Vehicle.plate_number).where(Vehicle.id == vehicle_id)) if vehicle_id else ''
    _notify_managers(alert_id, d.company_id, d.full_name, plate or '', payload.latitude, payload.longitude)
    return {'id': alert_id, 'raised_at': _iso(now), 'repeated': False}


def _company(user, company_id):
    allow(user, *ROLES)
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    return cid


@app.get('/api/v1/fleet/attendance')
def fleet_attendance(start_at: datetime, end_at: datetime, company_id: int | None = None, vehicle_id: int | None = None,
                     driver_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The boardings that began in the period, newest first, at most 5,000 (`truncated` says when there were more)."""
    cid = _company(user, company_id)
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise HTTPException(422, 'Timezone offsets required')
    if end_at <= start_at or end_at - start_at > timedelta(days=SHEET_MAX_DAYS):
        raise HTTPException(422, f'Select a positive interval of at most {SHEET_MAX_DAYS} days')
    now = _now()
    rows = db.execute(text(SHEET_SQL), {'c': cid, 's': start_at, 'e': end_at, 'v': vehicle_id, 'd': driver_id, 'n': SHEET_MAX + 1}).mappings().all()
    lines = [_line(row, now) for row in rows[:SHEET_MAX]]
    return {'company_id': cid, 'truncated': len(rows) > SHEET_MAX, 'lines': lines,
            'passengers': len({line['driver_id'] for line in lines}), 'buses': len({line['vehicle_id'] for line in lines})}


@app.get('/api/v1/fleet/sos-alerts')
def fleet_sos_alerts(company_id: int | None = None, open_only: bool = False, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The SOS alerts of the company: the ones nobody has acknowledged first, then the newest; at most 200."""
    cid = _company(user, company_id)
    rows = db.execute(text('''SELECT s.id, s.driver_id, d.full_name AS name, d.phone, d.kind, s.vehicle_id, v.plate_number, s.raised_at, s.source,
                                     s.latitude, s.longitude, s.accuracy_m, s.acknowledged_at, u.full_name AS acknowledged_by, s.note
                              FROM sos_alerts s
                              LEFT JOIN drivers d ON d.id = s.driver_id AND d.company_id = s.company_id
                              LEFT JOIN vehicles v ON v.id = s.vehicle_id AND v.company_id = s.company_id
                              LEFT JOIN users u ON u.id = s.acknowledged_by
                              WHERE s.company_id = :c AND (NOT :o OR s.acknowledged_at IS NULL)
                              ORDER BY (s.acknowledged_at IS NULL) DESC, s.raised_at DESC LIMIT 200'''), {'c': cid, 'o': bool(open_only)}).mappings().all()
    crashes = crash_alert_ids(db, cid)
    return {'company_id': cid, 'open': sum(1 for row in rows if row['acknowledged_at'] is None),
            'alerts': [{'id': row['id'], 'driver_id': row['driver_id'], 'name': row['name'] or '', 'phone': row['phone'] or '', 'kind': row['kind'] or '',
                        'source': row['source'],  # 'tracker': the panic button wired to the vehicle's tracker; the driver is whoever is linked, or nobody
                        'vehicle_id': row['vehicle_id'], 'plate_number': row['plate_number'] or '', 'raised_at': _iso(row['raised_at']),
                        'latitude': row['latitude'], 'longitude': row['longitude'], 'accuracy_m': row['accuracy_m'],
                        'acknowledged_at': _iso(row['acknowledged_at']), 'acknowledged_by': row['acknowledged_by'] or '', 'note': row['note'] or '',
                        'crash': crashes.get(row['id'])}
                       for row in rows]}


def crash_alert_ids(db: Session, company_id: int) -> dict:
    """{SOS alert id: 'no_answer' or 'help'} for the alerts a possible crash raised (crash_checks.py records them in the audit)."""
    import json
    out = {}
    for (detail,) in db.execute(text('''SELECT detail FROM security_audit WHERE action = 'crash.check' AND company_id = :c
                                         AND detail LIKE '%"sos_alert_id":%' ORDER BY id DESC LIMIT 500'''), {'c': company_id}).all():
        try:
            d = json.loads(detail or '{}')
        except ValueError:
            continue
        if isinstance(d.get('sos_alert_id'), int):
            out[d['sos_alert_id']] = d.get('outcome')
    return out


@app.post('/api/v1/fleet/sos-alerts/{alert_id}/acknowledge')
def acknowledge_sos(alert_id: int, payload: Acknowledge, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', 'company_admin', 'fleet_manager')
    row = db.execute(text('SELECT id, company_id, acknowledged_at FROM sos_alerts WHERE id = :i'), {'i': alert_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Alert not found')
    scope(user, row['company_id'])
    if row['acknowledged_at'] is None:
        db.execute(text('UPDATE sos_alerts SET acknowledged_at = :t, acknowledged_by = :u, note = :n WHERE id = :i AND acknowledged_at IS NULL'),
                   {'t': _now(), 'u': user.id, 'n': payload.note.strip(), 'i': alert_id})
        audit(db, 'sos.acknowledge', actor=user, target_type='sos_alert', target_id=alert_id, company_id=row['company_id'])
        db.commit()
    return {'id': alert_id, 'status': 'acknowledged'}


@app.post('/api/v1/fleet/vehicles/{vehicle_id}/boarding-code')
def vehicle_boarding_code(vehicle_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The code for the bus's boarding sticker. Made the first time it is asked for and kept: a printed sticker stays valid."""
    allow(user, 'super_admin', 'company_admin', 'fleet_manager')
    v = db.get(Vehicle, vehicle_id)
    if v is None:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, v.company_id)
    if not v.boarding_code:
        for _attempt in range(6):
            code = rider_rules.new_code(secrets.choice)
            if db.scalar(select(Vehicle.id).where(Vehicle.boarding_code == code)) is None:
                v.boarding_code = code
                break
        else:
            raise HTTPException(503, 'Could not make a code; try again')
        audit(db, 'vehicle.boarding_code', actor=user, target_type='vehicle', target_id=v.id, company_id=v.company_id)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, 'Try again')
    return {'vehicle_id': v.id, 'plate_number': v.plate_number, 'door_number': v.door_number or '', 'code': v.boarding_code,
            'qr_text': rider_rules.qr_text(v.boarding_code)}
