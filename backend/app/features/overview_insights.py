"""The Overview's "needs attention" strip and safety picture (the rules: app/overview_insights_logic.py).

* `GET /api/v1/fleet/overview/insights`        what needs attention today, and the fleet's safety score, trend, behaviours and drivers
* `PUT /api/v1/fleet/overview/safety-target`   the score the company aims at (Super Admin, company admin, fleet manager)

Read by the roles that read the Overview. One company at a time. Nothing here changes a score: it reads the company's own
(features/scoring.py) over the last eight weeks."""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import overview_insights_logic as rules
from .. import service_reminders_logic as reminder_rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import AppSetting, Company, Driver, DrivingEvent, MaintenanceSchedule, Trip, User, Vehicle
from ..passenger_trips import REAL_TRIP
from .fleet_settings import speed_limits_for_trips
from .fleet_documents import reminder_days as document_reminder_days
from .geofence_zones import visits_too_long_now
from .scoring import calculate_safety_score, flexible_rag_policy, score_policy

READERS = ('super_admin', 'company_admin', 'fleet_manager', 'representative', 'workshop_staff')
RIYADH = timezone(timedelta(hours=3))


class TargetIn(BaseModel):
    target: int | None = None
    company_id: int | None = None


def _company(db: Session, user: User, company_id, *roles) -> int:
    allow(user, *roles)
    cid = chosen_company(user, company_id)
    if cid is None or not db.get(Company, cid):
        raise HTTPException(422, 'Choose a valid company')
    scope(user, cid)
    return cid


def _target(db: Session, cid: int):
    setting = db.get(AppSetting, f'safety_target:{cid}')
    try:
        return rules.clean_target(setting.value) if setting else None
    except ValueError:
        return None


def _attention(db: Session, cid: int, today) -> dict:
    one = lambda sql, **args: db.execute(text(sql), {'c': cid, **args}).scalar_one()  # noqa: E731
    counts = {
        'sos_open': one('SELECT count(*) FROM sos_alerts WHERE company_id = :c AND acknowledged_at IS NULL'),
        'tickets_open': one("SELECT count(*) FROM workshop_assistance_requests WHERE company_id = :c AND status NOT IN ('resolved', 'cancelled')"),
        'tickets_overdue': one("""SELECT count(*) FROM workshop_assistance_requests WHERE company_id = :c AND status NOT IN ('resolved', 'cancelled')
                                  AND due_on IS NOT NULL AND due_on < :t""", t=today),
        'documents_expired': one('SELECT count(*) FROM fleet_documents WHERE company_id = :c AND expires_on IS NOT NULL AND expires_on < :t', t=today),
        'documents_expiring': one('SELECT count(*) FROM fleet_documents WHERE company_id = :c AND expires_on >= :t AND expires_on <= :u',
                                  t=today, u=today + timedelta(days=document_reminder_days(db, cid))),   # the company's reminder days (18 December 2026)
        'services_overdue': 0, 'services_due_soon': 0,
        'visits_too_long': visits_too_long_now(db, cid),
        'driven_not_active': one("SELECT count(DISTINCT vehicle_id) FROM vehicle_status_events WHERE company_id = :c AND kind = 'driven' AND created_at >= :s",
                                 s=datetime.now(timezone.utc) - timedelta(days=7)),
    }
    odometers = {vehicle_id: km for vehicle_id, km in db.execute(select(Vehicle.id, Vehicle.odometer_km).where(Vehicle.company_id == cid)).all()}
    for row in db.scalars(select(MaintenanceSchedule).where(MaintenanceSchedule.company_id == cid)).all():
        if row.vehicle_id not in odometers:
            continue
        state = reminder_rules.view(interval_km=row.interval_km, interval_months=row.interval_months, last_service_km=row.last_service_km,
                                    last_service_on=row.last_service_on, warning_before_km=row.warning_before_km,
                                    warning_before_days=row.warning_before_days, odometer_km=odometers[row.vehicle_id], today=today)['status']
        if state == 'OVERDUE':
            counts['services_overdue'] += 1
        elif state == 'DUE_SOON':
            counts['services_due_soon'] += 1
    return counts


def _score(db, events, trips, policy, limits, flexible):
    km = sum(max(0, t.distance_km or 0) for t in trips)
    return calculate_safety_score(events, km, policy, limits, db=db, trips=trips, flexible_policy=flexible), km


@app.get('/api/v1/fleet/overview/insights')
def overview_insights(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, company_id, *READERS)
    today = datetime.now(RIYADH).date()
    starts = rules.week_starts(today)
    since = datetime(starts[0].year, starts[0].month, starts[0].day, tzinfo=RIYADH)
    trips = list(db.scalars(select(Trip).where(Trip.company_id == cid, Trip.status == 'completed', REAL_TRIP, Trip.started_at >= since)).all())
    trip_ids = {t.id for t in trips}
    events = [e for e in db.scalars(select(DrivingEvent).where(DrivingEvent.company_id == cid, DrivingEvent.recorded_at >= since)).all() if e.trip_id in trip_ids]
    policy, flexible, limits = score_policy(db, cid), flexible_rag_policy(db, cid), speed_limits_for_trips(db, cid, trips)

    def window(first, days):
        chosen = [t for t in trips if rules.in_days(t.started_at, first, days)]
        ids = {t.id for t in chosen}
        return [e for e in events if e.trip_id in ids], chosen

    trend = []
    for first in starts:
        result, km = _score(db, *window(first, 7), policy, limits, flexible)
        trend.append({'from': first, 'score': result['score'], 'distance_km': round(km, 1)})
    recent_first = today - timedelta(days=rules.WINDOW_DAYS - 1)
    recent_events, recent_trips = window(recent_first, rules.WINDOW_DAYS)
    now_result, now_km = _score(db, recent_events, recent_trips, policy, limits, flexible)
    before_result, _before_km = _score(db, *window(starts[0], rules.WINDOW_DAYS), policy, limits, flexible)

    names = {d.id: d.full_name for d in db.scalars(select(Driver).where(Driver.company_id == cid, Driver.kind == 'driver')).all()}
    rows = []
    for driver_id, name in names.items():
        own_trips = [t for t in recent_trips if t.driver_id == driver_id]
        if not own_trips:
            continue
        own_ids = {t.id for t in own_trips}
        own_events = [e for e in recent_events if e.trip_id in own_ids]
        result, km = _score(db, own_events, own_trips, policy, limits, flexible)
        rows.append({'driver_id': driver_id, 'driver_name': name, 'score': result['score'], 'risk': result['risk'],
                     'distance_km': round(km, 1), 'events': len(own_events)})
    counts = _attention(db, cid, today)
    return {'company_id': cid, 'today': today, 'window_days': rules.WINDOW_DAYS,
            'attention': rules.attention_items(counts), 'counts': counts,
            'safety': {'score': now_result['score'], 'previous': before_result['score'], 'change': rules.change(now_result['score'], before_result['score']),
                       'risk': now_result['risk'], 'distance_km': round(now_km, 1), 'events': len(recent_events), 'trips': len(recent_trips),
                       'target': _target(db, cid), 'trend': trend,
                       'behaviours': rules.behaviour_rows(now_result.get('categories') or {}, now_result.get('deductions')),
                       'drivers': rules.pick_drivers(rows)},
            'can_set_target': user.role in ('super_admin', 'company_admin', 'fleet_manager')}


@app.put('/api/v1/fleet/overview/safety-target')
def save_safety_target(payload: TargetIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, payload.company_id, 'super_admin', 'company_admin', 'fleet_manager')
    try:
        target = rules.clean_target(payload.target)
    except ValueError as problem:
        raise HTTPException(422, str(problem))
    key = f'safety_target:{cid}'
    setting = db.get(AppSetting, key)
    if target is None:
        if setting is not None:
            db.delete(setting)
    elif setting is None:
        db.add(AppSetting(key=key, value=str(target)))
    else:
        setting.value = str(target)
    audit(db, 'overview.safety_target', actor=user, target_type='company', target_id=cid, company_id=cid, detail={'target': target})
    db.commit()
    return {'target': target}
