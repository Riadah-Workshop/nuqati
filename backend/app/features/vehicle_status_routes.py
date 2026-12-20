"""Vehicle status routes (December 2026; rules: app/vehicle_status_logic.py).

* `PUT /api/v1/vehicles/{id}/status`          company admin, Super Admin (20 December 2026): In workshop, Accident, or `in_service` to
                                               put it back (then Active or Parked by its driver link). Leaving Active with a driver needs
                                               `confirm_unassign`; the answer without it is 409 naming the driver.
* `GET /api/v1/vehicles/{id}/status-history`  the changes and the trips driven while not Active, newest first.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import vehicle_status_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope
from ..db import get_db
from ..models import Driver, Trip, User, Vehicle
from ..vehicle_status import set_status
from ..vehicle_handover import HandoverAssignment, log_action, utc_now
from .push import notify_drivers

MANAGERS = ('super_admin', 'company_admin', 'fleet_manager')
CHANGERS = ('super_admin', 'company_admin')    # the owner, 20 December 2026: only the company admin chooses In workshop or Accident
RIYADH = timezone(timedelta(hours=3))


class StatusIn(BaseModel):
    status: str = Field(max_length=20)
    note: str | None = Field(default=None, max_length=2000)
    accident_on: date | None = None
    confirm_unassign: bool = False


@app.put('/api/v1/vehicles/{vehicle_id}/status')
def put_vehicle_status(vehicle_id: int, payload: StatusIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *CHANGERS)
    vehicle = db.scalar(select(Vehicle).where(Vehicle.id == vehicle_id).with_for_update())
    if vehicle is None:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, vehicle.company_id)
    current = vehicle.status or rules.DEFAULT
    today = datetime.now(RIYADH).date()
    why = rules.change_problem(current, payload.status, payload.note, payload.accident_on, today)
    if why:
        raise HTTPException(422, why)
    target = rules.automatic(vehicle.assigned_driver_id) if payload.status == rules.BACK_IN_SERVICE else payload.status
    removed = None
    if vehicle.assigned_driver_id is not None and not rules.can_have_driver(target):
        driver = db.get(Driver, vehicle.assigned_driver_id)
        name = driver.full_name if driver else f'#{vehicle.assigned_driver_id}'
        if not payload.confirm_unassign:
            raise HTTPException(409, f'{name} drives {vehicle.plate_number}. Confirm to remove him from it.')
        running = db.scalar(select(Trip.id).where(Trip.driver_id == vehicle.assigned_driver_id, Trip.vehicle_id == vehicle.id, Trip.status == 'active').limit(1))
        if running:
            raise HTTPException(409, f'{name} has a trip running in {vehicle.plate_number}. Change the status after the trip ends.')
        removed = vehicle.assigned_driver_id
        for held in db.scalars(select(HandoverAssignment).where(HandoverAssignment.vehicle_id == vehicle.id,
                                                                HandoverAssignment.ended_at.is_(None))).all():
            held.status = 'administratively_released'
            held.ended_at = utc_now()
            log_action(db, vehicle.company_id, vehicle.id, held.id, user, 'administrative_release', f'Vehicle status: {rules.name(target)}')
        vehicle.assigned_driver_id = None
    set_status(db, vehicle, target, actor=user, note=payload.note, accident_on=payload.accident_on, driver_id=removed)
    audit(db, 'vehicle.status_update', actor=user, target_type='vehicle', target_id=vehicle.id, company_id=vehicle.company_id, request=request,
          detail={'from': current, 'to': target, 'driver_removed': removed is not None})
    db.commit()
    if removed is not None:
        notify_drivers([removed], 'vehicle')    # "Your vehicle was changed by your company"; never blocks
    return {'vehicle_id': vehicle.id, 'status': vehicle.status, 'status_changed_at': vehicle.status_changed_at.isoformat(),
            'driver_removed_id': removed}


@app.get('/api/v1/vehicles/{vehicle_id}/status-history')
def vehicle_status_history(vehicle_id: int, limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGERS, 'representative', 'workshop_staff')
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, vehicle.company_id)
    rows = db.execute(text("""SELECT e.id, e.kind, e.from_status, e.to_status, e.note, e.accident_on, e.created_at, e.trip_id,
                                     u.full_name AS actor, d.full_name AS driver
                                FROM vehicle_status_events e
                                LEFT JOIN users u ON u.id = e.actor_user_id
                                LEFT JOIN drivers d ON d.id = e.driver_id AND d.company_id = e.company_id
                               WHERE e.vehicle_id = :v ORDER BY e.created_at DESC, e.id DESC LIMIT :n"""), {'v': vehicle.id, 'n': limit}).mappings().all()
    return {'vehicle_id': vehicle.id, 'status': vehicle.status or rules.DEFAULT,
            'status_changed_at': vehicle.status_changed_at.isoformat() if vehicle.status_changed_at else None,
            'events': [{'id': r['id'], 'kind': r['kind'], 'from': r['from_status'], 'to': r['to_status'], 'note': r['note'],
                        'accident_on': r['accident_on'].isoformat() if r['accident_on'] else None, 'at': r['created_at'].isoformat(),
                        'by': r['actor'], 'driver': r['driver'], 'trip_id': r['trip_id']} for r in rows]}
