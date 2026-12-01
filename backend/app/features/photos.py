"""Driver photos and vehicle photos: one picture each, added and shown on the dashboard.

A manager adds, replaces and removes the photo of a driver or of a vehicle on the same page that edits it (and when adding a new one).
The driver app does not take or show photos. The rules for a picture are in photos_logic.py; the picture is stored in the database
(like the handover photos and the service invoices) and is served back exactly as it was stored.

Who may do what, always inside their own company (a super administrator in any):
    driver photo     see, add, replace, remove:  super administrator, company administrator, fleet manager (the people who add drivers)
    vehicle photo    add, replace, remove:       super administrator, company administrator (the people who edit vehicles)
                     see:                        those, and the fleet manager, representative and workshop staff (who can list vehicles)
A record of another company is answered "not found", the same as one that does not exist, so ids cannot be probed.

A photo of a person is personal data: it is sent with `Cache-Control: private, no-store` and `nosniff`, it is never part of any list,
report, public page or certificate, and the security audit trail records who changed it and the size, never the picture.
"""
from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user
from ..db import get_db
from ..models import Driver, User, Vehicle
from ..photos_logic import EXTENSION, MAX_BASE64_CHARS, PhotoError, decode_photo
from ..rate_limits import limit

DRIVER_ROLES = ('super_admin', 'company_admin', 'fleet_manager')
VEHICLE_WRITE_ROLES = ('super_admin', 'company_admin')
VEHICLE_READ_ROLES = ('super_admin', 'company_admin', 'fleet_manager', 'representative', 'workshop_staff')

# Plain statements, one set for each kind: nothing is assembled from text, every value is a bound parameter.
_INFO_DRIVER = 'SELECT mime_type, width, height, size_bytes, updated_at FROM driver_photos WHERE driver_id = :id'
_INFO_VEHICLE = 'SELECT mime_type, width, height, size_bytes, updated_at FROM vehicle_photos WHERE vehicle_id = :id'
_DATA_DRIVER = 'SELECT mime_type, data FROM driver_photos WHERE driver_id = :id'
_DATA_VEHICLE = 'SELECT mime_type, data FROM vehicle_photos WHERE vehicle_id = :id'
_DELETE_DRIVER = 'DELETE FROM driver_photos WHERE driver_id = :id'
_DELETE_VEHICLE = 'DELETE FROM vehicle_photos WHERE vehicle_id = :id'
_PUT_DRIVER = """
    INSERT INTO driver_photos (driver_id, mime_type, width, height, size_bytes, sha256, data, updated_by, updated_at)
    VALUES (:id, :mime, :width, :height, :size, :sha, :data, :uid, CURRENT_TIMESTAMP)
    ON CONFLICT (driver_id) DO UPDATE SET mime_type = EXCLUDED.mime_type, width = EXCLUDED.width, height = EXCLUDED.height,
        size_bytes = EXCLUDED.size_bytes, sha256 = EXCLUDED.sha256, data = EXCLUDED.data, updated_by = EXCLUDED.updated_by,
        updated_at = EXCLUDED.updated_at
    RETURNING updated_at"""
_PUT_VEHICLE = """
    INSERT INTO vehicle_photos (vehicle_id, mime_type, width, height, size_bytes, sha256, data, updated_by, updated_at)
    VALUES (:id, :mime, :width, :height, :size, :sha, :data, :uid, CURRENT_TIMESTAMP)
    ON CONFLICT (vehicle_id) DO UPDATE SET mime_type = EXCLUDED.mime_type, width = EXCLUDED.width, height = EXCLUDED.height,
        size_bytes = EXCLUDED.size_bytes, sha256 = EXCLUDED.sha256, data = EXCLUDED.data, updated_by = EXCLUDED.updated_by,
        updated_at = EXCLUDED.updated_at
    RETURNING updated_at"""


class PhotoIn(BaseModel):
    mime_type: str = Field(max_length=24)
    data_base64: str = Field(max_length=MAX_BASE64_CHARS)


def _owner(db: Session, user: User, model, owner_id: int, name: str):
    """The driver or vehicle, or 404 when it does not exist or belongs to another company (never a hint which)."""
    row = db.get(model, owner_id)
    if row is None or (user.role != 'super_admin' and row.company_id != user.company_id):
        raise HTTPException(404, f'{name} not found')
    return row


def _info_json(row) -> dict:
    if row is None:
        return {'has_photo': False}
    return {'has_photo': True, 'mime_type': row['mime_type'], 'width': row['width'], 'height': row['height'],
            'size_bytes': row['size_bytes'], 'updated_at': row['updated_at'].isoformat()}


def _decode(payload: PhotoIn):
    try:
        return decode_photo(payload.mime_type, payload.data_base64)
    except PhotoError as exc:
        raise HTTPException(422, str(exc)) from None


def _image(row, owner_id: int, noun: str) -> Response:
    if row is None:
        raise HTTPException(404, 'No photo')
    return Response(bytes(row['data']), media_type=row['mime_type'],
                    headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                             'Content-Disposition': f'inline; filename="{noun}-{owner_id}.{EXTENSION[row["mime_type"]]}"'})


# ---------------------------------------------------------------- drivers

@app.get('/api/v1/drivers/{driver_id}/photo/info', dependencies=[Depends(limit('report'))])
def driver_photo_info(driver_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *DRIVER_ROLES)
    _owner(db, user, Driver, driver_id, 'Driver')
    return _info_json(db.execute(text(_INFO_DRIVER), {'id': driver_id}).mappings().first())


@app.get('/api/v1/drivers/{driver_id}/photo', dependencies=[Depends(limit('report'))])
def get_driver_photo(driver_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *DRIVER_ROLES)
    _owner(db, user, Driver, driver_id, 'Driver')
    return _image(db.execute(text(_DATA_DRIVER), {'id': driver_id}).mappings().first(), driver_id, 'driver')


@app.put('/api/v1/drivers/{driver_id}/photo', dependencies=[Depends(limit('photo_upload'))])
def put_driver_photo(driver_id: int, payload: PhotoIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *DRIVER_ROLES)
    driver = _owner(db, user, Driver, driver_id, 'Driver')
    photo = _decode(payload)
    replaced = db.execute(text(_INFO_DRIVER), {'id': driver_id}).first() is not None
    updated_at = db.execute(text(_PUT_DRIVER), {'id': driver_id, 'mime': photo.mime_type, 'width': photo.width, 'height': photo.height,
                                                'size': photo.size, 'sha': photo.sha256, 'data': photo.data, 'uid': user.id}).scalar_one()
    audit(db, 'driver.photo_set', actor=user, target_type='driver', target_id=driver_id, company_id=driver.company_id, request=request,
          detail={'size_bytes': photo.size, 'width': photo.width, 'height': photo.height, 'replaced': replaced})
    db.commit()
    return {'has_photo': True, 'mime_type': photo.mime_type, 'width': photo.width, 'height': photo.height, 'size_bytes': photo.size,
            'updated_at': updated_at.isoformat()}


@app.delete('/api/v1/drivers/{driver_id}/photo', dependencies=[Depends(limit('photo_upload'))])
def delete_driver_photo(driver_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *DRIVER_ROLES)
    driver = _owner(db, user, Driver, driver_id, 'Driver')
    removed = db.execute(text(_DELETE_DRIVER), {'id': driver_id}).rowcount
    if removed:
        audit(db, 'driver.photo_remove', actor=user, target_type='driver', target_id=driver_id, company_id=driver.company_id, request=request)
    db.commit()
    return {'has_photo': False}


# ---------------------------------------------------------------- vehicles

@app.get('/api/v1/vehicles/{vehicle_id}/photo/info', dependencies=[Depends(limit('report'))])
def vehicle_photo_info(vehicle_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *VEHICLE_READ_ROLES)
    _owner(db, user, Vehicle, vehicle_id, 'Vehicle')
    return _info_json(db.execute(text(_INFO_VEHICLE), {'id': vehicle_id}).mappings().first())


@app.get('/api/v1/vehicles/{vehicle_id}/photo', dependencies=[Depends(limit('report'))])
def get_vehicle_photo(vehicle_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *VEHICLE_READ_ROLES)
    _owner(db, user, Vehicle, vehicle_id, 'Vehicle')
    return _image(db.execute(text(_DATA_VEHICLE), {'id': vehicle_id}).mappings().first(), vehicle_id, 'vehicle')


@app.put('/api/v1/vehicles/{vehicle_id}/photo', dependencies=[Depends(limit('photo_upload'))])
def put_vehicle_photo(vehicle_id: int, payload: PhotoIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *VEHICLE_WRITE_ROLES)
    vehicle = _owner(db, user, Vehicle, vehicle_id, 'Vehicle')
    photo = _decode(payload)
    replaced = db.execute(text(_INFO_VEHICLE), {'id': vehicle_id}).first() is not None
    updated_at = db.execute(text(_PUT_VEHICLE), {'id': vehicle_id, 'mime': photo.mime_type, 'width': photo.width, 'height': photo.height,
                                                 'size': photo.size, 'sha': photo.sha256, 'data': photo.data, 'uid': user.id}).scalar_one()
    audit(db, 'vehicle.photo_set', actor=user, target_type='vehicle', target_id=vehicle_id, company_id=vehicle.company_id, request=request,
          detail={'size_bytes': photo.size, 'width': photo.width, 'height': photo.height, 'replaced': replaced})
    db.commit()
    return {'has_photo': True, 'mime_type': photo.mime_type, 'width': photo.width, 'height': photo.height, 'size_bytes': photo.size,
            'updated_at': updated_at.isoformat()}


@app.delete('/api/v1/vehicles/{vehicle_id}/photo', dependencies=[Depends(limit('photo_upload'))])
def delete_vehicle_photo(vehicle_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *VEHICLE_WRITE_ROLES)
    vehicle = _owner(db, user, Vehicle, vehicle_id, 'Vehicle')
    removed = db.execute(text(_DELETE_VEHICLE), {'id': vehicle_id}).rowcount
    if removed:
        audit(db, 'vehicle.photo_remove', actor=user, target_type='vehicle', target_id=vehicle_id, company_id=vehicle.company_id, request=request)
    db.commit()
    return {'has_photo': False}
