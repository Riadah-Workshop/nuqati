"""Vehicle checks (Vehicle Handover page, "Is this the right vehicle?"): trips that started away from where the vehicle was parked,
and two phones driving one vehicle at once. The rules: app/vehicle_check_logic.py.

* `GET  /api/v1/fleet/vehicle-checks?company_id=&days=`   the flags of the last days, with any review
* `POST /api/v1/fleet/vehicle-checks/{trip_id}/review`    a manager marks one "fine" or "investigate", with a note

A review is kept in the security audit (`vehicle_check.review`); the newest review of a trip counts.
"""
import json
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import vehicle_check_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import Driver, Trip, User, Vehicle

READERS = ('super_admin', 'company_admin', 'fleet_manager', 'representative')
REVIEWERS = ('super_admin', 'company_admin', 'fleet_manager')


def _company(user: User, company_id) -> int:
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    return cid


def _points(db: Session, trip_ids: list, first: bool) -> dict:
    if not trip_ids:
        return {}
    first_sql = '''SELECT DISTINCT ON (trip_id) trip_id, latitude, longitude, accuracy_m FROM driver_locations
                   WHERE trip_id = ANY(:ids) AND accuracy_m <= :acc ORDER BY trip_id, recorded_at ASC, id ASC'''
    last_sql = '''SELECT DISTINCT ON (trip_id) trip_id, latitude, longitude, accuracy_m FROM driver_locations
                  WHERE trip_id = ANY(:ids) AND accuracy_m <= :acc ORDER BY trip_id, recorded_at DESC, id DESC'''
    rows = db.execute(text(first_sql if first else last_sql), {'ids': trip_ids, 'acc': rules.MAX_ACCURACY_M}).all()
    return {r[0]: (r[1], r[2], r[3]) for r in rows}


def _reviews(db: Session, company_id: int, since: datetime) -> dict:
    out = {}
    for created, detail, name in db.execute(text('''SELECT a.created_at, a.detail, u.full_name FROM security_audit a LEFT JOIN users u ON u.id = a.actor_user_id
                                                    WHERE a.action = 'vehicle_check.review' AND a.company_id = :c AND a.created_at > :s
                                                    ORDER BY a.id ASC'''), {'c': company_id, 's': since}).all():
        try:
            d = json.loads(detail or '{}')
        except ValueError:
            continue
        if isinstance(d.get('trip_id'), int):
            out[d['trip_id']] = {'state': d.get('state'), 'note': d.get('note') or '', 'by': name or '', 'at': created.isoformat() if created else None}
    return out


@app.get('/api/v1/fleet/vehicle-checks')
def fleet_vehicle_checks(company_id: int | None = None, days: int = Query(14, ge=1, le=rules.MAX_DAYS), db: Session = Depends(get_db),
                         user: User = Depends(current_user)):
    allow(user, *READERS)
    cid = _company(user, company_id)
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    # the trips of the period, and those of the week before (a vehicle's last parked point)
    rows = db.execute(select(Trip.id, Trip.driver_id, Trip.vehicle_id, Trip.started_at, Trip.ended_at, Trip.device_ended_at, Trip.is_passenger, Trip.status)
                      .where(Trip.company_id == cid, Trip.started_at >= since - rules.PARKED_WITHIN)).all()
    trips = [{'id': r[0], 'driver_id': r[1], 'vehicle_id': r[2], 'started_at': r[3], 'ended_at': r[4] or r[5] or (None if r[7] == 'active' else r[3]),
              'is_passenger': bool(r[6])} for r in rows]
    ids = [t['id'] for t in trips]
    found = rules.checks(trips, _points(db, ids, True), _points(db, ids, False), since, now)
    names = {d.id: d.full_name for d in db.scalars(select(Driver).where(Driver.company_id == cid)).all()}
    plates = {v.id: v.plate_number for v in db.scalars(select(Vehicle).where(Vehicle.company_id == cid)).all()}
    reviews = _reviews(db, cid, since - timedelta(days=1))
    out = []
    for c in found:
        out.append({**c, 'started_at': c['started_at'].isoformat(), 'driver': names.get(c['driver_id'], ''), 'plate_number': plates.get(c['vehicle_id'], ''),
                    'other_driver': names.get(c.get('other_driver_id') or c.get('previous_driver_id'), ''), 'review': reviews.get(c['trip_id'])})
    return {'company_id': cid, 'days': days, 'far_m': rules.FAR_M, 'checks': out,
            'open': sum(1 for c in out if c['review'] is None)}


class ReviewIn(BaseModel):
    state: str = Field(max_length=20)
    note: str = Field(default='', max_length=rules.MAX_NOTE)


@app.post('/api/v1/fleet/vehicle-checks/{trip_id}/review')
def review_vehicle_check(trip_id: int, payload: ReviewIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *REVIEWERS)
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise HTTPException(404, 'Trip not found')
    scope(user, trip.company_id)
    why = rules.review_problem(payload.state, payload.note.strip())
    if why:
        raise HTTPException(422, why)
    audit(db, 'vehicle_check.review', actor=user, target_type='trip', target_id=trip.id, company_id=trip.company_id, request=request,
          detail={'trip_id': trip.id, 'state': payload.state, 'note': payload.note.strip()})
    db.commit()
    return {'trip_id': trip.id, 'state': payload.state, 'note': payload.note.strip()}
