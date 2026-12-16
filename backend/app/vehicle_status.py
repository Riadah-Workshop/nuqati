"""Vehicle status with the database (rules: vehicle_status_logic.py). Used by every place that gives a vehicle a driver."""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import vehicle_status_logic as rules
from .models import User, Vehicle, VehicleStatusEvent


def record(db: Session, vehicle: Vehicle, kind: str, to_status: str, *, from_status: str | None = None, note: str | None = None,
           accident_on: date | None = None, actor: User | None = None, driver_id: int | None = None, trip_id: int | None = None) -> None:
    db.add(VehicleStatusEvent(company_id=vehicle.company_id, vehicle_id=vehicle.id, kind=kind, from_status=from_status, to_status=to_status,
                              note=rules.clean_note(note), accident_on=accident_on, actor_user_id=actor.id if actor else None,
                              driver_id=driver_id, trip_id=trip_id))


def set_status(db: Session, vehicle: Vehicle, new: str, *, actor: User | None, note: str | None = None, accident_on: date | None = None,
               driver_id: int | None = None) -> None:
    before = vehicle.status or rules.DEFAULT
    vehicle.status = new
    vehicle.status_changed_at = datetime.now(timezone.utc)
    record(db, vehicle, 'change', new, from_status=before, note=note, accident_on=accident_on, actor=actor, driver_id=driver_id)


def require_assignable(db: Session, vehicle: Vehicle, driver_id: int | None, *, actor: User | None, activate_parked: bool = False) -> None:
    """Refuses (409) to give a driver to a vehicle that is not Active. A Parked vehicle is made Active when the caller said so (the
    manager answered "Make it Active?", or a driver received it in the app)."""
    if driver_id is None or rules.can_have_driver(vehicle.status):
        return
    if vehicle.status == 'parked' and activate_parked:
        set_status(db, vehicle, 'active', actor=actor, note='Given a driver', driver_id=driver_id)
        return
    raise HTTPException(409, rules.refusal(vehicle.plate_number, vehicle.status))
