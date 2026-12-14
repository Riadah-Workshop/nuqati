"""Service reminders and service programs (the rules: app/service_reminders_logic.py).

* `GET    /api/v1/service-reminders`                    every reminder of the company with its state, what is left and a forecast day
* `PUT    /api/v1/service-reminders`                    add or change one reminder of one vehicle
* `DELETE /api/v1/service-reminders/{reminder_id}`      remove one (the tyre reminder every vehicle has cannot be removed)
* `POST   /api/v1/service-reminders/{reminder_id}/done` the service was done: the reminder starts again from that reading and day
* `GET    /api/v1/service-programs`                     the company's programs
* `POST   /api/v1/service-programs`                     make one: a name, what it applies to, its services
* `PUT    /api/v1/service-programs/{program_id}`        change it
* `DELETE /api/v1/service-programs/{program_id}`        remove it; the reminders it made stay on each vehicle
* `POST   /api/v1/service-programs/{program_id}/apply`  write its services onto every vehicle it applies to

Reading: the roles that read maintenance. Changing: Super Admin, company admin and fleet manager (a custom role can take
"Maintenance Alerts: manage" away). Changes go to the security audit. Reminders live in `maintenance_schedules`."""
from datetime import date, datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import service_reminders_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import Company, MaintenanceSchedule, Trip, User, Vehicle
from ..passenger_trips import REAL_TRIP

READERS = ('super_admin', 'company_admin', 'fleet_manager', 'representative', 'workshop_staff')
RIYADH = timezone(timedelta(hours=3))
MAX_PROGRAMS = 50


class ReminderIn(BaseModel):
    vehicle_id: int
    service_type: str = Field(max_length=32)
    custom_name: str = Field(default='', max_length=120)
    interval_km: float | None = None
    interval_months: int | None = None
    last_service_km: float | None = Field(default=None, ge=0, le=3000000)
    last_service_on: date | None = None
    warning_before_km: float = 500
    warning_before_days: int = 14
    id: int | None = None


class DoneIn(BaseModel):
    reading_km: float | None = Field(default=None, ge=0, le=3000000)
    done_on: date | None = None


class ProgramItemIn(BaseModel):
    service_type: str = Field(max_length=32)
    custom_name: str = Field(default='', max_length=120)
    interval_km: float | None = None
    interval_months: int | None = None
    warning_before_km: float = 500
    warning_before_days: int = 14


class ProgramIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    target_kind: str = 'all'
    target_class: str | None = None
    group_id: int | None = None
    items: list[ProgramItemIn] = Field(min_length=1, max_length=30)
    company_id: int | None = None


def _today() -> date:
    return datetime.now(RIYADH).date()


def _company(db: Session, user: User, company_id, *roles) -> int:
    allow(user, *roles)
    cid = chosen_company(user, company_id)
    if cid is None or not db.get(Company, cid):
        raise HTTPException(422, 'Choose a valid company')
    scope(user, cid)
    return cid


def _daily_km(db: Session, cid: int) -> dict:
    """Each vehicle's average distance a day over the last 30 days of real trips (for the forecast day)."""
    since = datetime.now(timezone.utc) - timedelta(days=30)
    rows = db.execute(select(Trip.vehicle_id, func.sum(Trip.distance_km)).where(
        Trip.company_id == cid, Trip.status == 'completed', REAL_TRIP, Trip.ended_at >= since, Trip.vehicle_id.is_not(None)).group_by(Trip.vehicle_id)).all()
    return {vehicle_id: float(total or 0) / 30 for vehicle_id, total in rows}


def _reminder_view(row: MaintenanceSchedule, vehicle: Vehicle, today: date, daily: dict, programs: dict) -> dict:
    computed = rules.view(interval_km=row.interval_km, interval_months=row.interval_months, last_service_km=row.last_service_km,
                          last_service_on=row.last_service_on, warning_before_km=row.warning_before_km,
                          warning_before_days=row.warning_before_days, odometer_km=vehicle.odometer_km, today=today,
                          daily_km=daily.get(vehicle.id))
    english, arabic = rules.service_name(row.service_type, row.custom_name)
    return {'id': row.id, 'vehicle_id': vehicle.id, 'plate': vehicle.plate_number, 'make_model': vehicle.make_model,
            'service_type': row.service_type, 'custom_name': row.custom_name, 'name_en': english, 'name_ar': arabic,
            'interval_km': row.interval_km or None, 'interval_months': row.interval_months,
            'last_service_km': row.last_service_km, 'last_service_on': row.last_service_on,
            'warning_before_km': row.warning_before_km, 'warning_before_days': row.warning_before_days,
            'odometer_km': vehicle.odometer_km, 'core': row.service_type in rules.CORE,
            'program_id': row.program_id, 'program_name': programs.get(row.program_id), **computed}


def _program_names(db: Session, cid: int) -> dict:
    return {row[0]: row[1] for row in db.execute(text('SELECT id, name FROM service_programs WHERE company_id = :c'), {'c': cid})}


@app.get('/api/v1/service-reminders')
def service_reminders(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, company_id, *READERS)
    vehicles = {v.id: v for v in db.scalars(select(Vehicle).where(Vehicle.company_id == cid)).all()}
    rows = db.scalars(select(MaintenanceSchedule).where(MaintenanceSchedule.company_id == cid)).all()
    today, daily, programs = _today(), _daily_km(db, cid), _program_names(db, cid)
    reminders = sorted((_reminder_view(row, vehicles[row.vehicle_id], today, daily, programs) for row in rows if row.vehicle_id in vehicles), key=rules.urgency)
    with_trouble = {item['vehicle_id'] for item in reminders if item['status'] in ('OVERDUE', 'DUE_SOON')}
    return {'company_id': cid, 'today': today, 'summary': {**rules.summary(item['status'] for item in reminders), 'vehicles': len(vehicles),
                                                           'vehicles_needing_service': len(with_trouble)},
            'reminders': reminders,
            'services': [{'code': code, 'en': en, 'ar': ar, 'core': code in rules.CORE} for code, (en, ar) in rules.CATALOG.items()],
            'can_manage': user.role in rules.MANAGERS}


@app.put('/api/v1/service-reminders')
def save_service_reminder(payload: ReminderIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *rules.MANAGERS)
    vehicle = db.get(Vehicle, payload.vehicle_id)
    if vehicle is None:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, vehicle.company_id)
    name = rules.clean_name(payload.custom_name) if payload.service_type == 'CUSTOM' else ''
    problem = rules.interval_problem(payload.service_type, name, payload.interval_km, payload.interval_months,
                                     payload.warning_before_km, payload.warning_before_days)
    if problem:
        raise HTTPException(422, problem)
    if payload.last_service_on is not None and payload.last_service_on > _today():
        raise HTTPException(422, 'The last service day cannot be in the future')
    same = select(MaintenanceSchedule).where(MaintenanceSchedule.company_id == vehicle.company_id, MaintenanceSchedule.vehicle_id == vehicle.id)
    row = db.scalar(same.where(MaintenanceSchedule.id == payload.id)) if payload.id is not None else None
    if payload.id is not None and row is None:
        raise HTTPException(404, 'Reminder not found for this vehicle')
    twin = db.scalar(same.where(MaintenanceSchedule.service_type == payload.service_type, MaintenanceSchedule.custom_name == name))
    if twin is not None and (row is None or twin.id != row.id):
        if row is not None:
            raise HTTPException(409, 'This vehicle already has a reminder for this service')
        row = twin   # adding a service the vehicle already has changes that reminder
    created = row is None
    if created:
        row = MaintenanceSchedule(company_id=vehicle.company_id, vehicle_id=vehicle.id, service_type=payload.service_type, custom_name=name,
                                  interval_km=0, last_service_km=0)
        db.add(row)
    elif row.service_type != payload.service_type and row.service_type in rules.CORE:
        raise HTTPException(422, 'This reminder keeps its service; add another reminder instead')
    row.service_type, row.custom_name = payload.service_type, name
    row.interval_km = float(payload.interval_km) if payload.interval_km and payload.interval_km > 0 else 0
    row.interval_months = payload.interval_months if payload.interval_months and payload.interval_months > 0 else None
    row.warning_before_km, row.warning_before_days = payload.warning_before_km, payload.warning_before_days
    if payload.last_service_km is not None:
        row.last_service_km = payload.last_service_km
    elif created:
        row.last_service_km = vehicle.odometer_km or 0   # a new reminder counts from where the vehicle is today
    if payload.last_service_on is not None:
        row.last_service_on = payload.last_service_on
    elif row.interval_months and row.last_service_on is None:
        row.last_service_on = _today()
    row.program_id = None   # set by hand: it is this vehicle's own from now on
    db.flush()
    audit(db, 'service_reminder.save', actor=user, target_type='vehicle', target_id=vehicle.id, company_id=vehicle.company_id,
          detail={'service': payload.service_type, 'interval_km': row.interval_km or None, 'interval_months': row.interval_months, 'created': created})
    db.commit()
    db.refresh(row)
    return _reminder_view(row, vehicle, _today(), _daily_km(db, vehicle.company_id), _program_names(db, vehicle.company_id))


def _own_reminder(db: Session, user: User, reminder_id: int):
    allow(user, *rules.MANAGERS)
    row = db.get(MaintenanceSchedule, reminder_id)
    if row is None:
        raise HTTPException(404, 'Reminder not found')
    scope(user, row.company_id)
    vehicle = db.get(Vehicle, row.vehicle_id)
    if vehicle is None:
        raise HTTPException(404, 'Vehicle not found')
    return row, vehicle


@app.delete('/api/v1/service-reminders/{reminder_id}')
def delete_service_reminder(reminder_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row, vehicle = _own_reminder(db, user, reminder_id)
    if row.service_type == 'TYRES':
        raise HTTPException(422, 'Every vehicle keeps its tyre reminder; change its interval instead')
    service = row.service_type
    db.delete(row)
    audit(db, 'service_reminder.delete', actor=user, target_type='vehicle', target_id=vehicle.id, company_id=vehicle.company_id, detail={'service': service})
    db.commit()
    return {'deleted': True}


@app.post('/api/v1/service-reminders/{reminder_id}/done')
def service_reminder_done(reminder_id: int, payload: DoneIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row, vehicle = _own_reminder(db, user, reminder_id)
    today = _today()
    done_on = payload.done_on or today
    if done_on > today:
        raise HTTPException(422, 'The service day cannot be in the future')
    reading = payload.reading_km if payload.reading_km is not None else vehicle.odometer_km
    if row.interval_km and reading is None:
        raise HTTPException(422, 'Enter the odometer reading at the service')
    before = row.last_service_km
    if reading is not None:
        row.last_service_km = reading
    row.last_service_on = done_on
    row.updated_at = datetime.now(timezone.utc)
    audit(db, 'service_reminder.done', actor=user, target_type='vehicle', target_id=vehicle.id, company_id=vehicle.company_id,
          detail={'service': row.service_type, 'reading_km': reading, 'previous_km': before, 'done_on': done_on.isoformat()})
    db.commit()
    db.refresh(row)
    return _reminder_view(row, vehicle, today, _daily_km(db, vehicle.company_id), _program_names(db, vehicle.company_id))


# ---- service programs ----------------------------------------------------------------------------------------------------------------

def _program_view(db: Session, row) -> dict:
    items = [dict(item) for item in db.execute(text('''SELECT service_type, custom_name, interval_km, interval_months, warning_before_km, warning_before_days
                                                       FROM service_program_items WHERE program_id = :p ORDER BY id'''), {'p': row['id']}).mappings().all()]
    for item in items:
        item['name_en'], item['name_ar'] = rules.service_name(item['service_type'], item['custom_name'])
    return {'id': row['id'], 'name': row['name'], 'target_kind': row['target_kind'], 'target_class': row['target_class'], 'group_id': row['group_id'],
            'group_name': row['group_name'], 'applied_at': row['applied_at'], 'items': items, 'vehicles': len(_target_vehicles(db, row))}


PROGRAM_ONE_SQL = text('''SELECT p.id, p.company_id, p.name, p.target_kind, p.target_class, p.group_id, p.applied_at, g.name AS group_name
                           FROM service_programs p LEFT JOIN vehicle_groups g ON g.id = p.group_id WHERE p.id = :i''')
PROGRAM_LIST_SQL = text('''SELECT p.id, p.company_id, p.name, p.target_kind, p.target_class, p.group_id, p.applied_at, g.name AS group_name
                            FROM service_programs p LEFT JOIN vehicle_groups g ON g.id = p.group_id WHERE p.company_id = :c ORDER BY p.name''')


def _target_vehicles(db: Session, program) -> list:
    """The vehicles a program applies to today: all of the company, one class, or one group."""
    query = select(Vehicle).where(Vehicle.company_id == program['company_id'])
    if program['target_kind'] == 'class':
        query = query.where(Vehicle.vehicle_class == program['target_class'])
    elif program['target_kind'] == 'group':
        if program['group_id'] is None:
            return []   # its group was deleted: it applies to nothing until it is given another
        ids = [row[0] for row in db.execute(text('SELECT id FROM vehicles WHERE company_id = :c AND group_id = :g'),
                                            {'c': program['company_id'], 'g': program['group_id']})]
        if not ids:
            return []
        query = query.where(Vehicle.id.in_(ids))
    return list(db.scalars(query).all())


def _own_program(db: Session, user: User, program_id: int):
    allow(user, *rules.MANAGERS)
    row = db.execute(PROGRAM_ONE_SQL, {'i': program_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Program not found')
    scope(user, row['company_id'])
    return row


def _checked_program(db: Session, cid: int, payload: ProgramIn):
    name = rules.clean_name(payload.name)
    if not name:
        raise HTTPException(422, 'Give the program a name')
    problem = rules.target_problem(payload.target_kind, payload.target_class, payload.group_id)
    if problem:
        raise HTTPException(422, problem)
    if payload.target_kind == 'group' and not db.execute(text('SELECT 1 FROM vehicle_groups WHERE id = :g AND company_id = :c'),
                                                         {'g': payload.group_id, 'c': cid}).first():
        raise HTTPException(404, 'Vehicle group not found')
    items, seen = [], set()
    for item in payload.items:
        custom = rules.clean_name(item.custom_name) if item.service_type == 'CUSTOM' else ''
        problem = rules.interval_problem(item.service_type, custom, item.interval_km, item.interval_months, item.warning_before_km, item.warning_before_days)
        if problem:
            raise HTTPException(422, f'{rules.service_name(item.service_type, custom)[0]}: {problem}')
        if (item.service_type, custom) in seen:
            raise HTTPException(422, f'{rules.service_name(item.service_type, custom)[0]} is in the program twice')
        seen.add((item.service_type, custom))
        items.append({'t': item.service_type, 'n': custom, 'km': item.interval_km if item.interval_km and item.interval_km > 0 else None,
                      'm': item.interval_months if item.interval_months and item.interval_months > 0 else None,
                      'wk': item.warning_before_km, 'wd': item.warning_before_days})
    return name, items


def _write_items(db: Session, program_id: int, items) -> None:
    db.execute(text('DELETE FROM service_program_items WHERE program_id = :p'), {'p': program_id})
    for item in items:
        db.execute(text('''INSERT INTO service_program_items (program_id, service_type, custom_name, interval_km, interval_months, warning_before_km, warning_before_days)
                           VALUES (:p, :t, :n, :km, :m, :wk, :wd)'''), {**item, 'p': program_id})


@app.get('/api/v1/service-programs')
def service_programs(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, company_id, *READERS)
    rows = db.execute(PROGRAM_LIST_SQL, {'c': cid}).mappings().all()
    groups = [dict(row) for row in db.execute(text('SELECT id, name FROM vehicle_groups WHERE company_id = :c ORDER BY name'), {'c': cid}).mappings().all()]
    return {'company_id': cid, 'programs': [_program_view(db, row) for row in rows], 'groups': groups}


@app.post('/api/v1/service-programs', status_code=201)
def create_service_program(payload: ProgramIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, payload.company_id, *rules.MANAGERS)
    name, items = _checked_program(db, cid, payload)
    if db.execute(text('SELECT count(*) FROM service_programs WHERE company_id = :c'), {'c': cid}).scalar_one() >= MAX_PROGRAMS:
        raise HTTPException(422, f'A company can have at most {MAX_PROGRAMS} programs')
    try:
        program_id = db.execute(text('''INSERT INTO service_programs (company_id, name, target_kind, target_class, group_id, created_by)
                                        VALUES (:c, :n, :k, :cl, :g, :u) RETURNING id'''),
                                {'c': cid, 'n': name, 'k': payload.target_kind, 'cl': payload.target_class if payload.target_kind == 'class' else None,
                                 'g': payload.group_id if payload.target_kind == 'group' else None, 'u': user.id}).scalar_one()
        _write_items(db, program_id, items)
        audit(db, 'service_program.create', actor=user, target_type='service_program', target_id=program_id, company_id=cid,
              detail={'name': name, 'services': len(items), 'applies_to': payload.target_kind})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'A program with this name exists')
    return _program_view(db, db.execute(PROGRAM_ONE_SQL, {'i': program_id}).mappings().first())


@app.put('/api/v1/service-programs/{program_id}')
def update_service_program(program_id: int, payload: ProgramIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _own_program(db, user, program_id)
    name, items = _checked_program(db, row['company_id'], payload)
    try:
        db.execute(text('''UPDATE service_programs SET name = :n, target_kind = :k, target_class = :cl, group_id = :g, updated_at = now() WHERE id = :i'''),
                   {'n': name, 'k': payload.target_kind, 'cl': payload.target_class if payload.target_kind == 'class' else None,
                    'g': payload.group_id if payload.target_kind == 'group' else None, 'i': program_id})
        _write_items(db, program_id, items)
        audit(db, 'service_program.update', actor=user, target_type='service_program', target_id=program_id, company_id=row['company_id'],
              detail={'name': name, 'services': len(items), 'applies_to': payload.target_kind})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'A program with this name exists')
    return _program_view(db, db.execute(PROGRAM_ONE_SQL, {'i': program_id}).mappings().first())


@app.delete('/api/v1/service-programs/{program_id}')
def delete_service_program(program_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _own_program(db, user, program_id)
    # its services go with it; the reminders it made stay on each vehicle (ON DELETE CASCADE / SET NULL in migration 0023)
    db.execute(text('DELETE FROM service_programs WHERE id = :i'), {'i': program_id})
    audit(db, 'service_program.delete', actor=user, target_type='service_program', target_id=program_id, company_id=row['company_id'],
          detail={'name': row['name']})
    db.commit()
    return {'deleted': True}


@app.post('/api/v1/service-programs/{program_id}/apply')
def apply_service_program(program_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Writes the program's services onto every vehicle it applies to. A vehicle that already has the service keeps its last
    service reading and day and takes the program's interval and warnings; a vehicle that does not gets a new reminder that
    counts from its odometer and from today."""
    program = _own_program(db, user, program_id)
    items = db.execute(text('''SELECT service_type, custom_name, interval_km, interval_months, warning_before_km, warning_before_days
                               FROM service_program_items WHERE program_id = :p'''), {'p': program_id}).mappings().all()
    vehicles = _target_vehicles(db, program)
    today = _today()
    added = changed = 0
    for vehicle in vehicles:
        existing = {(row.service_type, row.custom_name): row for row in db.scalars(select(MaintenanceSchedule).where(
            MaintenanceSchedule.company_id == vehicle.company_id, MaintenanceSchedule.vehicle_id == vehicle.id)).all()}
        for item in items:
            row = existing.get((item['service_type'], item['custom_name']))
            if row is None:
                row = MaintenanceSchedule(company_id=vehicle.company_id, vehicle_id=vehicle.id, service_type=item['service_type'],
                                          custom_name=item['custom_name'], last_service_km=vehicle.odometer_km or 0, interval_km=0)
                db.add(row)
                added += 1
            else:
                changed += 1
            row.interval_km = float(item['interval_km'] or 0)
            row.interval_months = item['interval_months']
            row.warning_before_km, row.warning_before_days = item['warning_before_km'], item['warning_before_days']
            if row.interval_months and row.last_service_on is None:
                row.last_service_on = today
            row.program_id = program_id
    db.execute(text('UPDATE service_programs SET applied_at = now() WHERE id = :i'), {'i': program_id})
    audit(db, 'service_program.apply', actor=user, target_type='service_program', target_id=program_id, company_id=program['company_id'],
          detail={'name': program['name'], 'vehicles': len(vehicles), 'added': added, 'changed': changed})
    db.commit()
    return {'vehicles': len(vehicles), 'added': added, 'changed': changed}


# ---- telling the driver -----------------------------------------------------------------------------------------------------------------

def send_service_reminders(db: Session, now: datetime | None = None) -> int:
    """Tells each driver about the services of the vehicle he holds that are due soon or overdue: a message in the app's Messages
    with a phone notification (rules.notice_due: once a week, sooner only when something became overdue). Called every few minutes
    by the monitor (app/connectivity_alerts.py); sends only during the day in Riyadh. Returns how many drivers were told. Safe with
    several server processes: one at a time, and each driver's latest service message is looked for before one is written."""
    import json
    from .. import fleet_documents_logic as day_rules
    from .announcements import reachable_drivers
    from .push import notify_drivers
    now = now or datetime.now(timezone.utc)
    if not day_rules.reminder_hours(now):
        return 0
    today = day_rules.riyadh_day(now)
    due: dict = {}
    for cid in [row[0] for row in db.execute(text('SELECT DISTINCT company_id FROM maintenance_schedules')).all()]:
        vehicles = {v.id: v for v in db.scalars(select(Vehicle).where(Vehicle.company_id == cid, Vehicle.assigned_driver_id.is_not(None))).all()}
        if not vehicles:
            continue
        daily = _daily_km(db, cid)
        for row in db.scalars(select(MaintenanceSchedule).where(MaintenanceSchedule.company_id == cid,
                                                                MaintenanceSchedule.vehicle_id.in_(list(vehicles)))).all():
            vehicle = vehicles[row.vehicle_id]
            item = _reminder_view(row, vehicle, today, daily, {})
            if item['status'] in ('OVERDUE', 'DUE_SOON'):
                due.setdefault((cid, vehicle.assigned_driver_id), []).append(item)
    db.rollback()
    told = []
    reachable: dict = {}
    for (company_id, driver_id), items in sorted(due.items(), key=lambda pair: pair[0]):
        if company_id not in reachable:
            reachable[company_id] = {r[0] for r in reachable_drivers(db, company_id)}
        if driver_id not in reachable[company_id]:
            continue
        # one process at a time, so two of them cannot both find "not told yet" (the lock ends with this transaction)
        db.execute(text('SELECT pg_advisory_xact_lock(815002)'))
        last = db.execute(text('''SELECT title, created_at FROM announcements WHERE link_kind = :k AND link_id = :d
                                   ORDER BY created_at DESC LIMIT 1'''), {'k': rules.NOTICE_LINK, 'd': driver_id}).first()
        last_day = day_rules.riyadh_day(last[1]) if last else None
        if not rules.notice_due(items, last[0] if last else None, last_day, today):
            db.rollback()
            continue
        announcement_id = db.execute(text("""INSERT INTO announcements (company_id, created_by, category, title, body, audience_kind, audience, link_kind, link_id)
                                             VALUES (:c, NULL, 'other', :t, :b, 'drivers', :a, :k, :d) RETURNING id"""),
                                     {'c': company_id, 't': rules.notice_title(items), 'b': rules.notice_body(items),
                                      'a': json.dumps({'driver_ids': [driver_id]}), 'k': rules.NOTICE_LINK, 'd': driver_id}).scalar_one()
        db.execute(text('INSERT INTO announcement_recipients (announcement_id, driver_id) VALUES (:a, :d)'), {'a': announcement_id, 'd': driver_id})
        db.commit()
        told.append(driver_id)
    db.rollback()
    if told:
        notify_drivers(told)
    return len(told)
