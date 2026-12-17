"""Share a vehicle's live location with anyone (the owner, 17 December 2026): links made from Live Tracking, and the public answer
the link's page reads (app/location_share_logic.py, web/src/SharedLocation.tsx)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import location_share_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope
from ..db import get_db
from ..models import Company, Driver, DriverLocation, LocationShare, Trip, User, Vehicle
from ..passenger_trips import REAL_TRIP
from ..rate_limits import evaluate

MANAGERS = ('super_admin', 'company_admin', 'fleet_manager')
# The public page asks every 15 seconds; each link has its own bucket 'location_share_view', keyed by minus the link's id (never by an
# address: see rate_limits.py), so it can never meet a user's bucket.


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _running_trip(db: Session, vehicle: Vehicle):
    if not vehicle.assigned_driver_id:
        return None
    return db.scalar(select(Trip).where(Trip.vehicle_id == vehicle.id, Trip.driver_id == vehicle.assigned_driver_id,
                                        Trip.status == 'active', REAL_TRIP).order_by(Trip.started_at.desc()).limit(1))


def _trip_ended(db: Session, share: LocationShare) -> bool:
    if share.trip_id is None:
        return False
    status = db.scalar(select(Trip.status).where(Trip.id == share.trip_id))
    return status != 'active'


def _row(db: Session, share: LocationShare, now: datetime) -> dict:
    state = rules.state_of(now, _utc(share.expires_at), share.revoked_at is not None, _trip_ended(db, share))
    return {'id': share.id, 'vehicle_id': share.vehicle_id, 'created_at': _utc(share.created_at).isoformat(),
            'expires_at': _utc(share.expires_at).isoformat(), 'until_trip_end': share.trip_id is not None,
            'show_driver': share.show_driver, 'show_speed': share.show_speed, 'note': share.note or '',
            'state': state, 'opens': share.opens, 'last_opened_at': _utc(share.last_opened_at).isoformat() if share.last_opened_at else None,
            'created_by': db.scalar(select(User.full_name).where(User.id == share.created_by)) if share.created_by else None}


class ShareIn(BaseModel):
    vehicle_id: int
    hours: int | None = None
    until_trip_end: bool = False
    show_driver: bool = False
    show_speed: bool = False
    note: str | None = Field(default=None, max_length=120)


@app.post('/api/v1/fleet/location-shares', status_code=201)
def create_location_share(payload: ShareIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A new link. Its secret is in the answer only this once: the server keeps its hash."""
    allow(user, *MANAGERS)
    vehicle = db.get(Vehicle, payload.vehicle_id)
    if vehicle is None:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, vehicle.company_id)
    trip = _running_trip(db, vehicle) if payload.until_trip_end else None
    why = rules.create_problem(payload.hours, payload.until_trip_end, trip is not None)
    if why:
        raise HTTPException(422, why)
    now = _now()
    secret = rules.new_secret()
    share = LocationShare(company_id=vehicle.company_id, vehicle_id=vehicle.id, secret_hash=rules.secret_hash(secret), created_by=user.id,
                          created_at=now, expires_at=rules.expiry(now, payload.hours, payload.until_trip_end),
                          trip_id=trip.id if trip else None, show_driver=payload.show_driver, show_speed=payload.show_speed,
                          note=(payload.note or '').strip() or None)
    db.add(share)
    db.flush()
    audit(db, 'location_share.create', actor=user, target_type='vehicle', target_id=vehicle.id, company_id=vehicle.company_id, request=request,
          detail={'share_id': share.id, 'hours': payload.hours, 'until_trip_end': payload.until_trip_end,
                  'show_driver': payload.show_driver, 'show_speed': payload.show_speed})
    db.commit()
    return {**_row(db, share, now), 'secret': secret, 'path': f'/share/{secret}'}


@app.get('/api/v1/fleet/location-shares')
def list_location_shares(vehicle_id: int = Query(...), db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The vehicle's links of the last 30 days, the live ones first."""
    allow(user, *MANAGERS)
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, vehicle.company_id)
    now = _now()
    shares = db.scalars(select(LocationShare).where(LocationShare.vehicle_id == vehicle.id,
                                                    LocationShare.created_at >= text("now() - interval '30 days'"))
                        .order_by(LocationShare.created_at.desc()).limit(50)).all()
    rows = [_row(db, s, now) for s in shares]
    return {'shares': sorted(rows, key=lambda r: r['state'] != 'live')}


@app.post('/api/v1/fleet/location-shares/{share_id}/stop')
def stop_location_share(share_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGERS)
    share = db.get(LocationShare, share_id)
    if share is None:
        raise HTTPException(404, 'Link not found')
    scope(user, share.company_id)
    if share.revoked_at is None:
        share.revoked_at = _now()
        share.revoked_by = user.id
        audit(db, 'location_share.stop', actor=user, target_type='vehicle', target_id=share.vehicle_id, company_id=share.company_id,
              request=request, detail={'share_id': share.id})
        db.commit()
    return _row(db, share, _now())


def _latest_point(db: Session, vehicle: Vehicle) -> dict | None:
    if not vehicle.assigned_driver_id:
        return None
    loc = db.scalar(select(DriverLocation).where(
        DriverLocation.company_id == vehicle.company_id, DriverLocation.driver_id == vehicle.assigned_driver_id,
        DriverLocation.accuracy_m >= 0, DriverLocation.accuracy_m <= rules.MAX_ACCURACY_M,
        DriverLocation.trip_id.in_(select(Trip.id).where(Trip.vehicle_id == vehicle.id, REAL_TRIP))
    ).order_by(DriverLocation.recorded_at.desc(), DriverLocation.id.desc()).limit(1))
    if loc is None:
        return None
    return {'latitude': loc.latitude, 'longitude': loc.longitude, 'accuracy_m': loc.accuracy_m,
            'speed_kmh': float(loc.speed_kmh) if loc.speed_kmh is not None else None, 'recorded_at': _utc(loc.recorded_at)}


def _privacy_on(db: Session, driver_id: int | None) -> bool:
    if not driver_id:
        return False
    row = db.execute(text('SELECT privacy_enabled FROM mobile_privacy_audit WHERE driver_id = :d ORDER BY selected_at DESC LIMIT 1'),
                     {'d': driver_id}).first()
    return bool(row and row[0])


@app.get('/api/v1/public/location-shares/{secret}')
def public_location_share(secret: str, first: bool = False, db: Session = Depends(get_db)):
    """The page of a shared link (no account). A wrong, stopped, ended or expired link says only that it is not available."""
    if not rules.plausible_secret(secret):
        raise HTTPException(404, 'This link is not available.')
    share = db.scalar(select(LocationShare).where(LocationShare.secret_hash == rules.secret_hash(secret)))
    if share is None:
        raise HTTPException(404, 'This link is not available.')
    decision = evaluate('location_share_view', -share.id)
    if decision.refuse:
        raise HTTPException(429, 'Too many requests. Try again in a minute.', headers={'Retry-After': str(decision.retry_after)})
    now = _now()
    state = rules.state_of(now, _utc(share.expires_at), share.revoked_at is not None, _trip_ended(db, share))
    if state != 'live':
        raise HTTPException(410, {'stopped': 'This link was stopped by the company.', 'ended': 'The trip has ended, so this link has ended.',
                                  'expired': 'This link has expired.'}[state])
    vehicle = db.get(Vehicle, share.vehicle_id)
    company = db.scalar(select(Company.name).where(Company.id == share.company_id)) or ''
    if first:
        share.opens = (share.opens or 0) + 1
        share.last_opened_at = now
        db.commit()
    driver_name = db.scalar(select(Driver.full_name).where(Driver.id == vehicle.assigned_driver_id)) if vehicle.assigned_driver_id else None
    return rules.public_view(plate=vehicle.plate_number, make_model=vehicle.make_model, company=company, expires_at=_utc(share.expires_at),
                             now=now, point=_latest_point(db, vehicle), privacy=_privacy_on(db, vehicle.assigned_driver_id),
                             show_driver=share.show_driver, driver_name=driver_name, show_speed=share.show_speed)


def shared_until(db: Session, vehicle_id: int | None) -> str | None:
    """For the driver's app: until when his vehicle's location is shared by a link, or None."""
    if not vehicle_id:
        return None
    now = _now()
    latest = None
    for share in db.scalars(select(LocationShare).where(LocationShare.vehicle_id == vehicle_id, LocationShare.revoked_at.is_(None),
                                                        LocationShare.expires_at > now)).all():
        if not _trip_ended(db, share):
            until = _utc(share.expires_at)
            latest = until if latest is None or until > latest else latest
    return latest.isoformat() if latest else None
