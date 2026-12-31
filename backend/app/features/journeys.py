"""Journey management, step 1 (dashboard page "Journeys"). The rules: app/journey_logic.py.

* `GET  /api/v1/fleet/journeys/settings?company_id=`   the company's switch, risk factors, limits, approval routes and checks
* `PUT  /api/v1/fleet/journeys/settings`               a company admin (or the Super Admin) changes them
* `POST /api/v1/fleet/journeys/assess`                 what a planned journey would get: blocks, warnings, risk and route (nothing is saved)
* `POST /api/v1/fleet/journeys`                        a manager asks for a journey; a low risk is approved at once when the route says so
* `GET  /api/v1/fleet/journeys?company_id=&status=`    the company's journeys, the ones waiting first
* `GET  /api/v1/fleet/journeys/{id}`                   one journey with its assessment and every decision
* `POST /api/v1/fleet/journeys/{id}/decision`          approve or reject the next step
* `POST /api/v1/fleet/journeys/{id}/cancel|start|complete`

A company that has not switched the feature on can read its (empty) list and its settings; nothing else.
In this step a journey is started and completed by a manager; starting and closing it from the vehicle's tracker comes next.
Nothing here changes a score.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import driving_hours_logic as hours_rules
from .. import fleet_documents_logic as document_rules
from .. import journey_logic as rules
from .. import service_reminders_logic as reminder_rules
from ..announcement_logic import MessageError, clean_text
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope
from ..db import get_db
from ..models import AppSetting, Company, Driver, DrivingEvent, MaintenanceSchedule, Trip, User, Vehicle
from ..passenger_trips import REAL_TRIP
from .driving_hours import company_driving_hours
from .fleet_documents import reminder_days as document_reminder_days
from .fleet_settings import speed_limits_for_trips
from .scoring import calculate_safety_score, flexible_rag_policy, score_policy

READERS = ('super_admin', 'company_admin', 'fleet_manager', 'representative')
MANAGERS = rules.MANAGERS
CHANGERS = rules.ADMINS
SCORE_DAYS = 28

# the same columns in both (no text is assembled into SQL here: test_security_guards.py)
LIST_SQL = text('''SELECT j.id, j.company_id, j.vehicle_id, j.driver_id, j.requested_by, j.requested_by_name, j.origin, j.destination, j.purpose,
        j.planned_start, j.planned_end, j.road, j.weather, j.no_coverage, j.passengers, j.cargo, j.risk_score, j.risk_level, j.assessment,
        j.approval_route, j.steps_needed, j.steps_done, j.status, j.decided_at, j.started_at, j.completed_at, j.closing_note, j.created_at,
        v.plate_number, v.vehicle_class, d.full_name AS driver_name
    FROM journeys j JOIN vehicles v ON v.id = j.vehicle_id JOIN drivers d ON d.id = j.driver_id
    WHERE j.company_id = :c AND (:s = '' OR j.status = :s) AND j.planned_start >= :since
    ORDER BY (j.status = 'requested') DESC, j.planned_start DESC, j.id DESC LIMIT 300''')
ONE_SQL = text('''SELECT j.id, j.company_id, j.vehicle_id, j.driver_id, j.requested_by, j.requested_by_name, j.origin, j.destination, j.purpose,
        j.planned_start, j.planned_end, j.road, j.weather, j.no_coverage, j.passengers, j.cargo, j.risk_score, j.risk_level, j.assessment,
        j.approval_route, j.steps_needed, j.steps_done, j.status, j.decided_at, j.started_at, j.completed_at, j.closing_note, j.created_at,
        v.plate_number, v.vehicle_class, d.full_name AS driver_name
    FROM journeys j JOIN vehicles v ON v.id = j.vehicle_id JOIN drivers d ON d.id = j.driver_id
    WHERE j.id = :i''')
LOCK_SQL = text('SELECT id FROM journeys WHERE id = :i FOR UPDATE')
APPROVALS_SQL = text('''SELECT step, decision, user_id, user_name, user_role, note, created_at FROM journey_approvals
    WHERE journey_id = :i ORDER BY id''')
BUSY_SQL = text('''SELECT vehicle_id, driver_id, planned_start, planned_end FROM journeys
    WHERE company_id = :c AND status IN ('requested','approved','in_progress') AND (vehicle_id = :v OR driver_id = :d)''')
DOCUMENTS_SQL = text('''SELECT kind, expires_on, (driver_id IS NOT NULL) AS of_driver FROM fleet_documents
    WHERE company_id = :c AND expires_on IS NOT NULL AND (vehicle_id = :v OR driver_id = :d)''')
INSERT_SQL = text('''INSERT INTO journeys (company_id, vehicle_id, driver_id, requested_by, requested_by_name, origin, destination, purpose,
        planned_start, planned_end, road, weather, no_coverage, passengers, cargo, risk_score, risk_level, assessment, approval_route,
        steps_needed, status, decided_at)
    VALUES (:company, :vehicle, :driver, :by, :by_name, :origin, :destination, :purpose, :start, :end, :road, :weather, :no_coverage,
        :passengers, :cargo, :score, :level, CAST(:assessment AS jsonb), :route, :steps, :status, :decided)
    RETURNING id''')


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _company(db: Session, user: User, company_id) -> int:
    chosen = user.company_id if user.company_id is not None else company_id
    if chosen is None:
        raise HTTPException(422, 'Choose a company')
    if company_id is not None:
        scope(user, company_id)
    if db.get(Company, chosen) is None:
        raise HTTPException(404, 'Company not found')
    return chosen


def company_journeys(db: Session, company_id: int) -> dict:
    row = db.get(AppSetting, rules.setting_key(company_id))
    if row is None:
        return rules.default_settings()
    try:
        return rules.normalize(json.loads(row.value))
    except ValueError:
        return rules.default_settings()


def _settings_answer(company_id: int, settings: dict) -> dict:
    return {'company_id': company_id, 'settings': settings, 'defaults': rules.default_settings(),
            'factors': [{'id': name, 'group': spec[0], 'en': spec[2], 'ar': spec[3]} for name, spec in rules.FACTORS.items()],
            'groups': list(rules.GROUPS), 'levels': list(rules.LEVELS),
            'routes': [{'id': r, 'en': rules.ROUTE_NAMES[r][0], 'ar': rules.ROUTE_NAMES[r][1]} for r in rules.ROUTES],
            'gates': [{'id': g, 'en': rules.GATE_NAMES[g][0], 'ar': rules.GATE_NAMES[g][1]} for g in rules.GATES],
            'gate_modes': list(rules.GATE_MODES), 'roads': list(rules.ROADS), 'weather': list(rules.WEATHER), 'cargo': list(rules.CARGO),
            'max_points': rules.MAX_POINTS, 'max_hours': rules.MAX_HOURS, 'max_passengers': rules.MAX_PASSENGERS}


@app.get('/api/v1/fleet/journeys/settings')
def journey_settings(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *READERS)
    company = _company(db, user, company_id)
    return _settings_answer(company, company_journeys(db, company))


class SettingsIn(BaseModel):
    company_id: int | None = None
    settings: dict


@app.put('/api/v1/fleet/journeys/settings')
def put_journey_settings(payload: SettingsIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *CHANGERS)
    company = _company(db, user, payload.company_id)
    why = rules.problem(payload.settings)
    if why:
        raise HTTPException(422, why)
    before = company_journeys(db, company)
    after = rules.merge(before, payload.settings)
    why = rules.merged_problem(after)
    if why:
        raise HTTPException(422, why)
    key = rules.setting_key(company)
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=json.dumps(after)))
    else:
        row.value = json.dumps(after)
    audit(db, 'journey.settings_update', actor=user, target_type='company', target_id=company, company_id=company,
          request=request, detail={'changed': rules.changed(before, after)})
    db.commit()
    return _settings_answer(company, after)


# ---- what the server knows about the driver and the vehicle -------------------------------------------------------------------

class PlanIn(BaseModel):
    company_id: int | None = None
    vehicle_id: int
    driver_id: int
    origin: str = Field(max_length=160)
    destination: str = Field(max_length=160)
    purpose: str = Field(default='', max_length=300)
    planned_start: datetime
    planned_end: datetime
    road: Literal['paved', 'unpaved', 'offroad'] = 'paved'
    weather: Literal['clear', 'dust', 'fog', 'rain'] = 'clear'
    no_coverage: bool = False
    passengers: int = Field(default=0, ge=0, le=rules.MAX_PASSENGERS)
    cargo: Literal['none', 'general', 'hazardous', 'oversize'] = 'none'


def _driver_score(db: Session, company_id: int, driver_id: int):
    """(score or None, higher is better) of the driver's last 28 days, by the company's own score model."""
    since = _now() - timedelta(days=SCORE_DAYS)
    trips = list(db.scalars(select(Trip).where(Trip.company_id == company_id, Trip.driver_id == driver_id, Trip.status == 'completed',
                                               REAL_TRIP, Trip.started_at >= since)).all())
    if not trips:
        return None, True
    ids = {t.id for t in trips}
    events = [e for e in db.scalars(select(DrivingEvent).where(DrivingEvent.company_id == company_id, DrivingEvent.driver_id == driver_id,
                                                               DrivingEvent.recorded_at >= since)).all() if e.trip_id in ids]
    flexible = flexible_rag_policy(db, company_id)
    km = sum(max(0, t.distance_km or 0) for t in trips)
    result = calculate_safety_score(events, km, score_policy(db, company_id), speed_limits_for_trips(db, company_id, trips),
                                    db=db, trips=trips, flexible_policy=flexible)
    return result['score'], not (flexible is not None and flexible.get('enabled'))


def _service_overdue(db: Session, vehicle: Vehicle, today) -> bool:
    for row in db.scalars(select(MaintenanceSchedule).where(MaintenanceSchedule.company_id == vehicle.company_id,
                                                            MaintenanceSchedule.vehicle_id == vehicle.id)).all():
        state = reminder_rules.view(interval_km=row.interval_km, interval_months=row.interval_months, last_service_km=row.last_service_km,
                                    last_service_on=row.last_service_on, warning_before_km=row.warning_before_km,
                                    warning_before_days=row.warning_before_days, odometer_km=vehicle.odometer_km, today=today)['status']
        if state == 'OVERDUE':
            return True
    return False


def _judge(db: Session, company: int, plan: PlanIn, settings: dict, *, skip_journey: int | None = None) -> dict:
    """The gate and the risk of a plan: {'vehicle', 'driver', 'blocks', 'warnings', 'assessment'}."""
    why = rules.plan_problem(plan.planned_start, plan.planned_end, _now())
    if why:
        raise HTTPException(422, why)
    vehicle, driver = db.get(Vehicle, plan.vehicle_id), db.get(Driver, plan.driver_id)
    if vehicle is None or vehicle.company_id != company:
        raise HTTPException(404, 'Vehicle not found')
    if driver is None or driver.company_id != company:
        raise HTTPException(404, 'Driver not found')
    today = datetime.now(rules.RIYADH).date()
    soon = document_reminder_days(db, company)
    expired, driver_soon, vehicle_soon = [], False, False
    for kind, expires_on, of_driver in db.execute(DOCUMENTS_SQL, {'c': company, 'v': vehicle.id, 'd': driver.id}).all():
        state = document_rules.status(True, expires_on, today, soon)
        if state == 'expired':
            expired.append(kind)
        elif state == 'expiring':
            driver_soon, vehicle_soon = driver_soon or of_driver, vehicle_soon or not of_driver
    busy_vehicle = busy_driver = False
    for other_vehicle, other_driver, start, end in db.execute(BUSY_SQL, {'c': company, 'v': vehicle.id, 'd': driver.id}).all():
        if rules.overlaps(plan.planned_start, plan.planned_end, start, end):
            busy_vehicle, busy_driver = busy_vehicle or other_vehicle == vehicle.id, busy_driver or other_driver == driver.id
    hours = company_driving_hours(db, company)
    values = hours['classes'].get(vehicle.vehicle_class, {}) if hours.get('enabled', True) else {}
    checks = hours.get('checks', {})
    continuous = values.get('continuous_min') if checks.get('continuous', True) else None
    daily = values.get('daily_min') if checks.get('daily', True) else None
    score, higher = _driver_score(db, company, driver.id)
    duration = (rules._aware(plan.planned_end) - rules._aware(plan.planned_start)).total_seconds() / 60
    gate = rules.gate({'driver_active': driver.status == 'active', 'driver_is_driver': driver.kind == 'driver',
                       'vehicle_status': vehicle.status or 'active', 'driver_busy': busy_driver, 'vehicle_busy': busy_vehicle,
                       'expired_documents': expired, 'service_overdue': _service_overdue(db, vehicle, today),
                       'duration_min': duration, 'daily_min': daily, 'not_assigned': vehicle.assigned_driver_id != driver.id}, settings)
    assessment = rules.assess({'start': plan.planned_start, 'end': plan.planned_end, 'road': plan.road, 'weather': plan.weather,
                               'no_coverage': plan.no_coverage, 'passengers': plan.passengers, 'cargo': plan.cargo,
                               'vehicle_class': vehicle.vehicle_class, 'driver_score': score, 'score_higher_is_better': higher,
                               'continuous_min': continuous, 'daily_min': daily, 'driver_document_expiring': driver_soon,
                               'vehicle_document_expiring': vehicle_soon}, settings)
    return {'vehicle': vehicle, 'driver': driver, 'blocks': gate['blocks'], 'warnings': gate['warnings'], 'assessment': assessment}


def _switched_on(settings: dict) -> None:
    if not settings['enabled']:
        raise HTTPException(409, 'Journey management is not switched on for this company')


@app.post('/api/v1/fleet/journeys/assess')
def assess_journey(payload: PlanIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGERS)
    company = _company(db, user, payload.company_id)
    settings = company_journeys(db, company)
    _switched_on(settings)
    judged = _judge(db, company, payload, settings)
    return {'blocks': judged['blocks'], 'warnings': judged['warnings'], **judged['assessment']}


# ---- journeys -----------------------------------------------------------------------------------------------------------------

def _json(row, approvals=None) -> dict:
    out = {k: row[k] for k in ('id', 'company_id', 'vehicle_id', 'driver_id', 'requested_by', 'requested_by_name', 'origin', 'destination',
                               'purpose', 'planned_start', 'planned_end', 'road', 'weather', 'no_coverage', 'passengers', 'cargo',
                               'risk_score', 'risk_level', 'approval_route', 'steps_needed', 'steps_done', 'status', 'decided_at',
                               'started_at', 'completed_at', 'closing_note', 'created_at', 'plate_number', 'vehicle_class', 'driver_name')}
    assessment = row['assessment'] if isinstance(row['assessment'], dict) else json.loads(row['assessment'] or '{}')
    out['factors'], out['warnings'] = assessment.get('factors', []), assessment.get('warnings', [])
    if approvals is not None:
        out['approvals'] = [dict(a) for a in approvals]
    return out


def _clean(value: str, name: str, max_len: int, *, required: bool) -> str:
    if not value.strip():
        if required:
            raise HTTPException(422, f'{name} is required')
        return ''
    try:
        return clean_text(value, name=name, max_len=max_len, multiline=False)
    except MessageError as exc:
        raise HTTPException(422, str(exc))


@app.post('/api/v1/fleet/journeys', status_code=201)
def request_journey(payload: PlanIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGERS)
    company = _company(db, user, payload.company_id)
    settings = company_journeys(db, company)
    _switched_on(settings)
    origin = _clean(payload.origin, 'From', 160, required=True)
    destination = _clean(payload.destination, 'To', 160, required=True)
    purpose = _clean(payload.purpose, 'Purpose', 300, required=False)
    # one request at a time for a company, so two managers cannot give one vehicle or driver two journeys at once
    db.execute(text('SELECT id FROM companies WHERE id = :c FOR UPDATE'), {'c': company})
    judged = _judge(db, company, payload, settings)
    if judged['blocks']:
        # the page checks a plan first (`/assess`) and shows each block in words; this is the answer for anything that skips that
        raise HTTPException(409, 'This journey cannot be asked for: ' + ', '.join(b['id'] for b in judged['blocks']))
    assessment = judged['assessment']
    automatic = assessment['steps'] == 0
    journey_id = db.execute(INSERT_SQL, {
        'company': company, 'vehicle': payload.vehicle_id, 'driver': payload.driver_id, 'by': user.id, 'by_name': user.full_name or '',
        'origin': origin, 'destination': destination, 'purpose': purpose, 'start': payload.planned_start, 'end': payload.planned_end,
        'road': payload.road, 'weather': payload.weather, 'no_coverage': payload.no_coverage, 'passengers': payload.passengers,
        'cargo': payload.cargo, 'score': assessment['score'], 'level': assessment['level'],
        'assessment': json.dumps({'factors': assessment['factors'], 'warnings': judged['warnings'], 'bands': settings['bands'],
                                  'duration_min': assessment['duration_min']}),
        'route': assessment['route'], 'steps': assessment['steps'], 'status': 'approved' if automatic else 'requested',
        'decided': _now() if automatic else None}).scalar_one()
    audit(db, 'journey.request', actor=user, target_type='journey', target_id=journey_id, company_id=company, request=request,
          detail={'vehicle_id': payload.vehicle_id, 'driver_id': payload.driver_id, 'risk_score': assessment['score'],
                  'risk_level': assessment['level'], 'route': assessment['route'], 'automatic': automatic})
    db.commit()
    return _json(db.execute(ONE_SQL, {'i': journey_id}).mappings().one(), [])


@app.get('/api/v1/fleet/journeys')
def journey_list(company_id: int | None = None, status: str = '', days: int = 60, db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    allow(user, *READERS)
    company = _company(db, user, company_id)
    if status and status not in rules.STATUSES:
        raise HTTPException(422, 'Unknown status')
    settings = company_journeys(db, company)
    since = _now() - timedelta(days=min(max(days, 1), 366))
    rows = db.execute(LIST_SQL, {'c': company, 's': status, 'since': since}).mappings().all()
    return {'company_id': company, 'enabled': settings['enabled'], 'self_approval': settings['self_approval'],
            'waiting': sum(r['status'] == 'requested' for r in rows), 'journeys': [_json(r) for r in rows]}


def _own(db: Session, user: User, journey_id: int, *, lock: bool = False):
    """The journey, for someone of its company (the Super Admin has no company and opens any journey whose number he has)."""
    if lock:
        db.execute(LOCK_SQL, {'i': journey_id})
    row = db.execute(ONE_SQL, {'i': journey_id}).mappings().first()
    if row is None or (user.company_id is not None and row['company_id'] != user.company_id):
        raise HTTPException(404, 'Journey not found')
    return row


def _answer(db: Session, journey_id: int) -> dict:
    return _json(db.execute(ONE_SQL, {'i': journey_id}).mappings().one(), db.execute(APPROVALS_SQL, {'i': journey_id}).mappings().all())


@app.get('/api/v1/fleet/journeys/{journey_id}')
def journey_detail(journey_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *READERS)
    row = _own(db, user, journey_id)
    return _json(row, db.execute(APPROVALS_SQL, {'i': journey_id}).mappings().all())


class DecisionIn(BaseModel):
    approve: bool
    note: str = Field(default='', max_length=500)


@app.post('/api/v1/fleet/journeys/{journey_id}/decision')
def decide_journey(journey_id: int, payload: DecisionIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGERS)
    row = _own(db, user, journey_id, lock=True)
    settings = company_journeys(db, row['company_id'])
    earlier = [a['user_id'] for a in db.execute(APPROVALS_SQL, {'i': journey_id}).mappings() if a['decision'] == 'approved']
    why = rules.decide_problem(status=row['status'], route=row['approval_route'], steps_done=row['steps_done'], role=user.role,
                               user_id=user.id, requested_by=row['requested_by'], earlier=earlier, self_approval=settings['self_approval'])
    if why:
        raise HTTPException(409 if row['status'] != 'requested' else 403, why)
    note = _clean(payload.note, 'Note', 500, required=not payload.approve)
    if payload.approve and row['planned_end'] <= _now():
        raise HTTPException(409, 'The planned time of this journey has passed. Reject it and ask for a new one.')
    status, done = rules.after_decision(approve=payload.approve, route=row['approval_route'], steps_done=row['steps_done'])
    db.execute(text('''INSERT INTO journey_approvals (journey_id, company_id, step, decision, user_id, user_name, user_role, note)
                       VALUES (:j, :c, :step, :decision, :u, :name, :role, :note)'''),
               {'j': journey_id, 'c': row['company_id'], 'step': row['steps_done'] + 1, 'decision': 'approved' if payload.approve else 'rejected',
                'u': user.id, 'name': user.full_name or '', 'role': user.role, 'note': note})
    db.execute(text('''UPDATE journeys SET status = :s, steps_done = :d, decided_at = CASE WHEN :s = 'requested' THEN NULL ELSE now() END,
                       updated_at = now() WHERE id = :i'''), {'s': status, 'd': done, 'i': journey_id})
    audit(db, 'journey.decision', actor=user, target_type='journey', target_id=journey_id, company_id=row['company_id'], request=request,
          detail={'approved': payload.approve, 'step': row['steps_done'] + 1, 'status': status})
    db.commit()
    return _answer(db, journey_id)


class NoteIn(BaseModel):
    note: str = Field(default='', max_length=500)


def _move(action: str, journey_id: int, payload: NoteIn, db: Session, user: User):
    """Cancels, starts or completes the journey in the caller's transaction and gives its row as it was."""
    allow(user, *MANAGERS)
    row = _own(db, user, journey_id, lock=True)
    why = rules.move_problem(row['status'], action)
    if why:
        raise HTTPException(409, why)
    note = _clean(payload.note, 'Note', 500, required=action == 'cancel')
    if action == 'cancel':
        db.execute(text("UPDATE journeys SET status = 'cancelled', closing_note = :n, decided_at = COALESCE(decided_at, now()), updated_at = now() WHERE id = :i"),
                   {'n': note, 'i': journey_id})
    elif action == 'start':
        db.execute(text("UPDATE journeys SET status = 'in_progress', started_at = now(), updated_at = now() WHERE id = :i"), {'i': journey_id})
    else:
        db.execute(text("UPDATE journeys SET status = 'completed', completed_at = now(), closing_note = :n, updated_at = now() WHERE id = :i"),
                   {'n': note, 'i': journey_id})
    return row


@app.post('/api/v1/fleet/journeys/{journey_id}/cancel')
def cancel_journey(journey_id: int, payload: NoteIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _move('cancel', journey_id, payload, db, user)
    audit(db, 'journey.cancel', actor=user, target_type='journey', target_id=journey_id, company_id=row['company_id'], request=request)
    db.commit()
    return _answer(db, journey_id)


@app.post('/api/v1/fleet/journeys/{journey_id}/start')
def start_journey(journey_id: int, payload: NoteIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _move('start', journey_id, payload, db, user)
    audit(db, 'journey.start', actor=user, target_type='journey', target_id=journey_id, company_id=row['company_id'], request=request)
    db.commit()
    return _answer(db, journey_id)


@app.post('/api/v1/fleet/journeys/{journey_id}/complete')
def complete_journey(journey_id: int, payload: NoteIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _move('complete', journey_id, payload, db, user)
    audit(db, 'journey.complete', actor=user, target_type='journey', target_id=journey_id, company_id=row['company_id'], request=request)
    db.commit()
    return _answer(db, journey_id)
