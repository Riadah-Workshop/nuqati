"""Driving hours (dashboard page "Driving hours", and a line on the app's Driving page). The rules: app/driving_hours_logic.py.

* `GET /api/v1/fleet/driving-hours/settings?company_id=`   the company's checks and values per vehicle class
* `PUT /api/v1/fleet/driving-hours/settings`              a company admin (or the Super Admin) changes them
* `GET /api/v1/fleet/driving-hours?company_id=&days=`     every driver: today, this week, since his last break, what was broken
                                                          (`&format=csv` for the export)
* `GET /api/v1/mobile/driving-hours`                      the driver's own: when his next break is due, for the app's line and warnings

Settings live in app_settings (`driving_hours:<company id>`); with nothing stored a company has the TGA values for every class.
Nothing here changes a score.
"""
import csv
import io
import json
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import driving_hours_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope
from ..db import get_db
from ..models import AppSetting, Company, Driver, Trip, User, Vehicle
from ..rate_limits import limit
from .shared import own_driver

READERS = ('super_admin', 'company_admin', 'fleet_manager', 'representative')
CHANGERS = ('super_admin', 'company_admin')


def _company(db: Session, user: User, company_id) -> int:
    chosen = user.company_id if user.company_id is not None else company_id
    if chosen is None:
        raise HTTPException(422, 'Choose a company')
    if company_id is not None:
        scope(user, company_id)
    if db.get(Company, chosen) is None:
        raise HTTPException(404, 'Company not found')
    return chosen


def company_driving_hours(db: Session, company_id: int) -> dict:
    row = db.get(AppSetting, rules.setting_key(company_id))
    if row is None:
        return rules.default_settings()
    try:
        return rules.normalize(json.loads(row.value))
    except ValueError:
        return rules.default_settings()


def _settings_answer(company_id: int, settings: dict) -> dict:
    return {'company_id': company_id, 'settings': settings, 'tga': rules.TGA, 'classes': list(rules.CLASSES),
            'fields': {k: list(v) for k, v in rules.FIELDS.items()},
            'checks': [{'id': c, 'en': rules.CHECK_NAMES[c][0], 'ar': rules.CHECK_NAMES[c][1]} for c in rules.CHECKS]}


@app.get('/api/v1/fleet/driving-hours/settings')
def driving_hours_settings(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *READERS)
    company = _company(db, user, company_id)
    return _settings_answer(company, company_driving_hours(db, company))


class DrivingHoursIn(BaseModel):
    company_id: int | None = None
    settings: dict


@app.put('/api/v1/fleet/driving-hours/settings')
def put_driving_hours_settings(payload: DrivingHoursIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *CHANGERS)
    company = _company(db, user, payload.company_id)
    why = rules.problem(payload.settings)
    if why:
        raise HTTPException(422, why)
    before = company_driving_hours(db, company)
    after = rules.merge(before, payload.settings)
    key = rules.setting_key(company)
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=json.dumps(after)))
    else:
        row.value = json.dumps(after)
    audit(db, 'driving_hours.settings_update', actor=user, target_type='company', target_id=company, company_id=company,
          request=request, detail={'changed': rules.changed(before, after)})
    db.commit()
    return _settings_answer(company, after)


def _trips(db: Session, company_id: int, since: datetime, driver_id: int | None = None) -> dict:
    """(started, ended, passenger, vehicle) per driver, oldest first. A trip the phone has said ended counts as ended then; a trip
    still open whose phone has sent nothing for 20 minutes counts as ended at its last upload (a phone switched off mid-trip must not
    keep a driver "driving" all night); a trip closed without an end time is left out."""
    query = select(Trip.driver_id, Trip.started_at, Trip.ended_at, Trip.device_ended_at, Trip.is_passenger, Trip.vehicle_id,
                   Trip.status, Trip.last_upload_at) \
        .where(Trip.company_id == company_id, (Trip.ended_at.is_(None)) | (Trip.ended_at >= since)).order_by(Trip.started_at)
    if driver_id is not None:
        query = query.where(Trip.driver_id == driver_id)
    out = {}
    quiet = datetime.now(timezone.utc) - timedelta(minutes=20)
    for d, started, ended, device_ended, passenger, vehicle, status, uploaded in db.execute(query).all():
        end = ended or device_ended
        if end is None and status != 'active':
            continue
        if end is None and uploaded is not None and rules._aware(uploaded) < quiet:
            end = uploaded
        out.setdefault(d, []).append((started, end, bool(passenger), vehicle))
    return out


def _class_of(trips: list, classes: dict, held) -> str:
    """The class of the vehicle the driver drove last, else the one he holds, else a light vehicle."""
    for *_, vehicle in reversed(trips):
        if vehicle in classes:
            return classes[vehicle]
    return classes.get(held, 'LV')


def driver_state(db: Session, driver: Driver, now: datetime | None = None) -> tuple:
    """(settings, vehicle class, analysis) for one driver."""
    now = now or datetime.now(timezone.utc)
    settings = company_driving_hours(db, driver.company_id)
    trips = _trips(db, driver.company_id, now - timedelta(days=15), driver.id).get(driver.id, [])
    vehicles = {v.id: v.vehicle_class for v in db.scalars(select(Vehicle).where(Vehicle.company_id == driver.company_id)).all()}
    held = db.scalar(select(Vehicle.id).where(Vehicle.company_id == driver.company_id, Vehicle.assigned_driver_id == driver.id))
    cls = _class_of(trips, vehicles, held)
    return settings, cls, rules.analyse([t[:3] for t in trips], settings['classes'][cls], settings['checks'], now)


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


@app.get('/api/v1/fleet/driving-hours')
def fleet_driving_hours(company_id: int | None = None, days: int = Query(7, ge=1, le=rules.MAX_REPORT_DAYS), format: str = Query('json', pattern='^(json|csv)$'),
                        db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *READERS)
    company = _company(db, user, company_id)
    now = datetime.now(timezone.utc)
    settings = company_driving_hours(db, company)
    # two weeks more than shown, so the two-week check and the first day's rest see what came before
    by_driver = _trips(db, company, now - timedelta(days=days + 15))
    vehicles = db.scalars(select(Vehicle).where(Vehicle.company_id == company)).all()
    classes = {v.id: v.vehicle_class for v in vehicles}
    held = {v.assigned_driver_id: v.id for v in vehicles if v.assigned_driver_id is not None}
    since = now - timedelta(days=days)
    out = []
    for d in db.scalars(select(Driver).where(Driver.company_id == company).order_by(Driver.full_name)).all():
        trips = by_driver.get(d.id, [])
        if d.kind != 'driver' or (d.status != 'active' and not trips):
            continue
        cls = _class_of(trips, classes, held.get(d.id))
        state = rules.analyse([t[:3] for t in trips], settings['classes'][cls], settings['checks'], now)
        state['findings'] = [f for f in state['findings'] if f['at'] >= since]
        out.append({'driver_id': d.id, 'name': d.full_name, 'vehicle_class': cls, 'state': state})
    if format == 'csv':
        buffer = io.StringIO()
        csv.writer(buffer).writerows(rules.report_rows(out))
        return Response(content='﻿' + buffer.getvalue(), media_type='text/csv; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="driving-hours-{now.date().isoformat()}.csv"', 'Cache-Control': 'no-store'})
    return {'company_id': company, 'days': days, 'enabled': settings['enabled'], 'checks': settings['checks'],
            'names': {c: {'en': rules.CHECK_NAMES[c][0], 'ar': rules.CHECK_NAMES[c][1]} for c in rules.CHECKS},
            'drivers': [{**d, 'state': {**{k: _iso(v) for k, v in d['state'].items() if k != 'findings'},
                                        'findings': [{k: _iso(v) for k, v in f.items() if k != 'block_start'} for f in d['state']['findings']]}}
                        for d in out] if settings['enabled'] else []}


@app.get('/api/v1/mobile/driving-hours', dependencies=[Depends(limit('report'))])
def mobile_driving_hours(db: Session = Depends(get_db), user: User = Depends(current_user)):
    driver = own_driver(db, user)
    settings, cls, state = driver_state(db, driver)
    if not settings['enabled'] or driver.kind != 'driver':
        return {'enabled': False}
    values = settings['classes'][cls]
    return {'enabled': True, 'vehicle_class': cls, 'checks': settings['checks'], 'continuous_min': values['continuous_min'],
            'break_min': values['break_min'], 'warn_before_min': list(rules.WARN_BEFORE_MIN),
            'driving_now': state['driving_now'], 'since_break_min': state['since_break_min'], 'today_min': state['today_min'],
            'today_left_min': state['today_left_min'], 'week_min': state['week_min'], 'break_due_in_min': state['break_due_in_min'],
            'break_due_at': _iso(state['break_due_at']), 'line_en': rules.app_line(state, True), 'line_ar': rules.app_line(state, False)}
