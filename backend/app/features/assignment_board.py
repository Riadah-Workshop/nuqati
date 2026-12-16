"""The assignment board (dashboard page "Assignment board"): every vehicle on its own line with the driver who holds it, and a
manager drops a driver on a line to link him. It writes the same link as the Vehicles page and the handover
(`vehicles.assigned_driver_id`), so the app, the live map, the reports and the wallet card follow at once.

* `GET /api/v1/fleet/assignment-board?company_id=`   the vehicles, the drivers, who is on a trip, what a handover holds
* `PUT /api/v1/fleet/assignment-board/links`         one link, or two for a swap; also how the page undoes its last change

What is refused, as everywhere else: a driver with a trip running is not moved; a handover waiting for review is reviewed first.
A handover completed in the app (a condition report exists) is overridden only with a written reason, and is then closed as an
"administrative release" in the handover's own audit, exactly as the Handover page does it. The rules: app/assignment_board_logic.py.
"""
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import assignment_board_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope
from ..db import get_db
from ..models import Company, Driver, Trip, User, Vehicle
from ..vehicle_handover import HandoverAssignment, log_action, pending_trip, utc_now
from ..vehicle_status import require_assignable

OPEN_HANDOVER = ('active', 'pending_receipt', 'pending_return')
MANAGERS = ('super_admin', 'company_admin', 'fleet_manager')


def _company(db: Session, user: User, company_id) -> int:
    chosen = user.company_id if user.company_id is not None else company_id
    if chosen is None:
        raise HTTPException(422, 'Choose a company')
    if company_id is not None:
        scope(user, company_id)
    if db.get(Company, chosen) is None:
        raise HTTPException(404, 'Company not found')
    return chosen


def _handovers(db: Session, company_id: int) -> list:
    return db.scalars(select(HandoverAssignment).where(HandoverAssignment.company_id == company_id,
                                                       HandoverAssignment.status.in_(OPEN_HANDOVER))).all()


@app.get('/api/v1/fleet/assignment-board')
def assignment_board(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGERS)
    company = _company(db, user, company_id)
    vehicles = db.scalars(select(Vehicle).where(Vehicle.company_id == company).order_by(Vehicle.plate_number)).all()
    holders = {v.assigned_driver_id for v in vehicles if v.assigned_driver_id is not None}
    drivers = [d for d in db.scalars(select(Driver).where(Driver.company_id == company).order_by(Driver.full_name)).all()
               if d.kind == 'driver' and (d.status == 'active' or d.id in holders)]
    on_trip = set(db.scalars(select(Trip.driver_id).where(Trip.company_id == company, Trip.status == 'active', Trip.is_passenger.is_(False),
                                                          Trip.device_ended_at.is_(None))).all())
    open_handovers = _handovers(db, company)
    by_vehicle = {a.vehicle_id: a.status for a in open_handovers}
    by_driver = {a.driver_id: a.status for a in open_handovers}
    vehicle_of = {v.assigned_driver_id: v.id for v in vehicles if v.assigned_driver_id is not None}
    return {'company_id': company, 'min_reason': rules.MIN_REASON,
            'vehicles': [{'id': v.id, 'plate_number': v.plate_number, 'make_model': v.make_model, 'year': v.year, 'vehicle_class': v.vehicle_class, 'status': v.status or 'active',
                          'driver_id': v.assigned_driver_id, 'handover': by_vehicle.get(v.id)} for v in vehicles],
            'drivers': [{'id': d.id, 'full_name': d.full_name, 'active': d.status == 'active', 'vehicle_id': vehicle_of.get(d.id),
                         'on_trip': d.id in on_trip, 'handover': by_driver.get(d.id)} for d in drivers]}


class Link(BaseModel):
    vehicle_id: int
    driver_id: int | None = None


class LinksIn(BaseModel):
    company_id: int | None = None
    links: list[Link] = Field(min_length=1, max_length=rules.MAX_LINKS)
    confirm_replace: bool = False        # the manager agreed that a driver loses his vehicle to another driver
    activate_parked: bool = False        # the manager answered "Make it Active?" for a Parked vehicle
    reason: str | None = Field(default=None, max_length=1500)    # needed only to override a handover completed in the app


@app.put('/api/v1/fleet/assignment-board/links')
def assignment_board_link(payload: LinksIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGERS)
    company = _company(db, user, payload.company_id)
    # Lock the company's vehicles in one order, so two managers dragging at once cannot give one driver two vehicles.
    vehicles = {v.id: v for v in db.scalars(select(Vehicle).where(Vehicle.company_id == company).order_by(Vehicle.id).with_for_update()).all()}
    result = rules.plan([(link.vehicle_id, link.driver_id) for link in payload.links], {v.id: v.assigned_driver_id for v in vehicles.values()})
    if 'problem' in result:
        raise HTTPException(404 if 'not found' in result['problem'] else 422, result['problem'])
    changes = result['changes']
    if not changes:
        return {'changes': [], 'released': 0}
    for link in payload.links:
        if link.driver_id is None:
            continue
        driver = db.get(Driver, link.driver_id)
        if driver is None or driver.company_id != company:
            raise HTTPException(422, 'Driver must belong to the vehicle\'s company')
        if driver.kind != 'driver':
            raise HTTPException(422, 'A passenger has no vehicle')
        if driver.status != 'active' and vehicles[link.vehicle_id].assigned_driver_id != driver.id:
            raise HTTPException(422, 'This driver is not active')
        if vehicles[link.vehicle_id].assigned_driver_id != driver.id:
            require_assignable(db, vehicles[link.vehicle_id], driver.id, actor=user, activate_parked=payload.activate_parked)
    if result['replaced'] and not payload.confirm_replace:
        raise HTTPException(409, 'This vehicle has a driver. Confirm to replace him.')
    affected = rules.affected_drivers(changes)
    for driver_id in affected:
        if pending_trip(db, driver_id):
            name = db.get(Driver, driver_id).full_name
            raise HTTPException(409, f'{name} has a trip running. Change the vehicle after the trip ends.')
    changed_vehicles = {vehicle for vehicle, _, _ in changes}
    held = [a for a in _handovers(db, company) if a.vehicle_id in changed_vehicles or a.driver_id in affected]
    if any(a.status != 'active' for a in held):
        raise HTTPException(409, 'A handover is waiting for review. Approve or reject it on the Vehicle Handover page first.')
    if held:
        why = rules.reason_problem(payload.reason)
        if why:
            raise HTTPException(409, 'This vehicle was received in the app with a condition report. ' + why + '.')
        for a in held:
            a.status = 'administratively_released'
            a.ended_at = utc_now()
            log_action(db, company, a.vehicle_id, a.id, user, 'administrative_release', 'Assignment board: ' + ' '.join(payload.reason.split()))
    for vehicle, _, _ in changes:
        vehicles[vehicle].assigned_driver_id = None
    db.flush()                                    # nobody holds two vehicles, not even for a moment
    for vehicle, _, after in changes:
        vehicles[vehicle].assigned_driver_id = after
    audit(db, 'vehicle.assignment_board_link', actor=user, target_type='company', target_id=company, company_id=company,
          detail={'changes': [{'vehicle_id': v, 'from': before, 'to': after} for v, before, after in changes], 'released': len(held)})
    db.commit()
    return {'changes': [{'vehicle_id': v, 'from_driver_id': before, 'to_driver_id': after} for v, before, after in changes], 'released': len(held)}
