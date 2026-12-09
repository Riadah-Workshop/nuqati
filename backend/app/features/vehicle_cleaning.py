"""Daily cleaning photos of a vehicle (the rules: app/fleet_documents_logic.py).

The driver's app, once a day, 1 to 4 photos taken with the camera at that moment:

* `GET  /api/v1/mobile/cleaning/today`     done today or not, and how many photos
* `POST /api/v1/mobile/cleaning/photo`     one photo; the first one makes the day's line, at most four a day. `taken_at` (optional) is
                                           when it was taken: photos taken with no internet are sent later and count for their day

The dashboard (Vehicle Cleaning, beside Vehicle Handover):

* `GET    /api/v1/fleet/cleaning`                          the lines of a period, and per driver the days cleaned of the days driven
* `GET    /api/v1/fleet/cleaning/{id}/photos/{photo_id}`   one photo
* `DELETE /api/v1/fleet/cleaning/{id}`                     a manager removes a line and its photos (for example photos of another car)

Photos are removed 72 hours after they were taken (`purge_cleaning_photos`, run by the connection monitor); the line stays as the
record that the vehicle was cleaned that day."""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import fleet_documents_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import Driver, User, Vehicle
from ..rate_limits import limit
from ..service_records_logic import RecordError, decode_attachment
from .shared import own_driving_driver

MANAGER_ROLES = ('super_admin', 'company_admin', 'fleet_manager')


class PhotoIn(BaseModel):
    mime_type: str = Field(max_length=24)
    data_base64: str = Field(max_length=1_300_000)
    # when the photo was taken on the phone; sent later when the phone had no internet (rules.cleaning_taken_at)
    taken_at: datetime | None = None


def _now():
    return datetime.now(timezone.utc)


def _same_photo(db: Session, line_id: int, taken: datetime) -> bool:
    return db.execute(text('SELECT 1 FROM vehicle_cleaning_photos WHERE cleaning_id = :i AND created_at = :t LIMIT 1'), {'i': line_id, 't': taken}).first() is not None


def _today_line(db: Session, driver_id: int, day):
    return db.execute(text('SELECT id, vehicle_id, photo_count, created_at FROM vehicle_cleaning WHERE driver_id = :d AND day = :day'),
                      {'d': driver_id, 'day': day}).mappings().first()


def _state(db: Session, d: Driver) -> dict:
    day = rules.riyadh_day(_now())
    line = _today_line(db, d.id, day)
    vehicle = db.scalar(select(Vehicle).where(Vehicle.company_id == d.company_id, Vehicle.assigned_driver_id == d.id))
    count = line['photo_count'] if line else 0
    return {'day': day.isoformat(), 'done': bool(line), 'photos': count, 'max_photos': rules.CLEANING_MAX_PHOTOS,
            'can_add': vehicle is not None and rules.may_add_cleaning_photo(count), 'plate_number': vehicle.plate_number if vehicle else None,
            'photo_hours': int(rules.CLEANING_PHOTO_TTL.total_seconds() // 3600)}


@app.get('/api/v1/mobile/cleaning/today', dependencies=[Depends(limit('report'))])
def driver_cleaning_today(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _state(db, own_driving_driver(db, user))


@app.post('/api/v1/mobile/cleaning/photo', status_code=201, dependencies=[Depends(limit('service_upload'))])
def driver_cleaning_photo(payload: PhotoIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = own_driving_driver(db, user)
    vehicle = db.scalar(select(Vehicle).where(Vehicle.company_id == d.company_id, Vehicle.assigned_driver_id == d.id))
    if vehicle is None:
        raise HTTPException(409, 'No vehicle is linked to you')
    if payload.mime_type not in ('image/jpeg', 'image/png'):
        raise HTTPException(422, 'A cleaning photo must be a picture taken with the camera')
    try:
        photo = decode_attachment('invoice', payload.mime_type, payload.data_base64)
    except RecordError as error:
        raise HTTPException(422, str(error))
    # the day is the day the photo was taken: photos taken with no internet arrive later, sometimes the next day
    taken = rules.cleaning_taken_at(payload.taken_at, _now())
    day = rules.riyadh_day(taken)
    # one line per driver and day: serialize on the driver so that two photos sent together make one line
    db.scalar(select(Driver).where(Driver.id == d.id).with_for_update())
    line = _today_line(db, d.id, day)
    if line is None:
        try:
            line_id = db.execute(text('''INSERT INTO vehicle_cleaning (company_id, vehicle_id, driver_id, day) VALUES (:c, :v, :d, :day) RETURNING id'''),
                                 {'c': d.company_id, 'v': vehicle.id, 'd': d.id, 'day': day}).scalar_one()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, 'Try again')
        count = 0
    else:
        line_id, count = line['id'], line['photo_count']
        # the phone sends a saved photo again when it never heard the first answer: the same photo is not stored twice
        if payload.taken_at is not None and _same_photo(db, line_id, taken):
            db.rollback()
            return _state(db, d)
    if not rules.may_add_cleaning_photo(count):
        raise HTTPException(409, f'That day already has {rules.CLEANING_MAX_PHOTOS} photos')
    db.execute(text('INSERT INTO vehicle_cleaning_photos (cleaning_id, company_id, mime_type, size_bytes, data, created_at) VALUES (:i, :c, :m, :s, :b, :t)'),
               {'i': line_id, 'c': d.company_id, 'm': photo.mime_type, 's': photo.size, 'b': photo.data, 't': taken})
    db.execute(text('UPDATE vehicle_cleaning SET photo_count = photo_count + 1 WHERE id = :i'), {'i': line_id})
    db.commit()
    return _state(db, d)


def purge_cleaning_photos(db: Session) -> int:
    """Remove the cleaning photos older than 72 hours. The lines stay. Returns how many photos went."""
    removed = db.execute(text('DELETE FROM vehicle_cleaning_photos WHERE created_at < :t'), {'t': rules.photo_purge_before(_now())}).rowcount
    db.commit()
    return int(removed or 0)


@app.get('/api/v1/fleet/cleaning', dependencies=[Depends(limit('report'))])
def fleet_cleaning(days: int = 7, company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The cleaning lines of the last `days` days (1 to 62), newest first, with the photos that still exist; and per driver how many
    of the days he drove he also sent photos."""
    allow(user, *MANAGER_ROLES)
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    if not 1 <= days <= 62:
        raise HTTPException(422, 'Choose 1 to 62 days')
    today = rules.riyadh_day(_now())
    first = today - timedelta(days=days - 1)
    lines = db.execute(text('''SELECT c.id, c.day, c.driver_id, d.full_name, c.vehicle_id, v.plate_number, c.photo_count, c.created_at
                               FROM vehicle_cleaning c
                               JOIN drivers d ON d.id = c.driver_id AND d.company_id = c.company_id
                               JOIN vehicles v ON v.id = c.vehicle_id AND v.company_id = c.company_id
                               WHERE c.company_id = :c AND c.day >= :f ORDER BY c.day DESC, c.created_at DESC LIMIT 2000'''),
                       {'c': cid, 'f': first}).mappings().all()
    photos = {}
    for row in db.execute(text('''SELECT p.id, p.cleaning_id FROM vehicle_cleaning_photos p JOIN vehicle_cleaning c ON c.id = p.cleaning_id
                                  WHERE c.company_id = :c AND c.day >= :f ORDER BY p.id'''), {'c': cid, 'f': first}).mappings():
        photos.setdefault(row['cleaning_id'], []).append(row['id'])
    # the days each driver drove (a real trip, not a passenger trip), by the Riyadh calendar
    driven = {row['driver_id']: row['days'] for row in db.execute(text('''
        SELECT t.driver_id, COUNT(DISTINCT (t.started_at AT TIME ZONE 'Asia/Riyadh')::date) AS days
        FROM trips t WHERE t.company_id = :c AND t.is_passenger = false AND (t.started_at AT TIME ZONE 'Asia/Riyadh')::date >= :f
        GROUP BY t.driver_id'''), {'c': cid, 'f': first}).mappings()}
    cleaned = {}
    for line in lines:
        cleaned[line['driver_id']] = cleaned.get(line['driver_id'], 0) + 1
    names = {d.id: d.full_name for d in db.scalars(select(Driver).where(Driver.company_id == cid, Driver.kind == 'driver'))}
    summary = sorted(({'driver_id': i, 'full_name': names[i], 'driven_days': driven.get(i, 0), 'cleaned_days': cleaned.get(i, 0),
                       'rate': rules.cleaning_rate(cleaned.get(i, 0), driven.get(i, 0))}
                      for i in names if driven.get(i, 0) or cleaned.get(i, 0)), key=lambda r: (r['rate'] if r['rate'] is not None else 101, r['full_name']))
    return {'company_id': cid, 'days': days, 'first_day': first.isoformat(), 'photo_hours': int(rules.CLEANING_PHOTO_TTL.total_seconds() // 3600),
            'lines': [{'id': l['id'], 'day': l['day'].isoformat(), 'driver_id': l['driver_id'], 'full_name': l['full_name'],
                       'vehicle_id': l['vehicle_id'], 'plate_number': l['plate_number'], 'photo_count': l['photo_count'],
                       'created_at': l['created_at'].isoformat(), 'photo_ids': photos.get(l['id'], [])} for l in lines],
            'drivers': summary}


@app.get('/api/v1/fleet/cleaning/{cleaning_id}/photos/{photo_id}', dependencies=[Depends(limit('report'))])
def fleet_cleaning_photo(cleaning_id: int, photo_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGER_ROLES)
    row = db.execute(text('SELECT id, company_id, mime_type, data FROM vehicle_cleaning_photos WHERE id = :p AND cleaning_id = :i'),
                     {'p': photo_id, 'i': cleaning_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Photo not found (photos are removed after 72 hours)')
    scope(user, row['company_id'])
    return Response(bytes(row['data']), media_type=row['mime_type'],
                    headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


@app.delete('/api/v1/fleet/cleaning/{cleaning_id}')
def delete_cleaning(cleaning_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGER_ROLES)
    row = db.execute(text('SELECT id, company_id, driver_id, day FROM vehicle_cleaning WHERE id = :i'), {'i': cleaning_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Not found')
    scope(user, row['company_id'])
    db.execute(text('DELETE FROM vehicle_cleaning WHERE id = :i'), {'i': cleaning_id})
    audit(db, 'cleaning.delete', actor=user, target_type='driver', target_id=row['driver_id'], company_id=row['company_id'],
          detail={'day': row['day'].isoformat()})
    db.commit()
    return {'removed': True}
