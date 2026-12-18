"""Vehicle and driver documents (the rules: app/fleet_documents_logic.py).

The driver's app (Settings > My documents):

* `GET  /api/v1/mobile/documents`                 his own two documents, and the three of the vehicle he is linked to
* `PUT  /api/v1/mobile/documents/{kind}`          save one: a photo, the expiry day, or both
* `GET  /api/v1/mobile/documents/{kind}/photo`    the photo

A vehicle's documents belong to the vehicle: the next driver linked to it sees what the last one photographed. The dashboard
(a section of the vehicle's form and of the driver's form; Super Admin, company admin, fleet manager):

* `GET    /api/v1/fleet/documents`                                      every vehicle and driver of the company with its documents
* `PUT    /api/v1/fleet/documents/{subject}/{subject_id}/{kind}`        add or change one
* `DELETE /api/v1/fleet/documents/{subject}/{subject_id}/{kind}`        remove one
* `GET    /api/v1/fleet/documents/{subject}/{subject_id}/{kind}/photo`  the photo

Photos are stored in the database, made smaller and stripped of metadata (as invoices are), and served only to people of the company."""
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import fleet_documents_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import Driver, User, Vehicle
from ..rate_limits import limit
from ..service_records_logic import RecordError, decode_attachment
from .shared import own_driver

MANAGER_ROLES = ('super_admin', 'company_admin', 'fleet_manager')
_EXTENSION = {'image/jpeg': 'jpg', 'image/png': 'png', 'application/pdf': 'pdf'}

ONE_SQL = '''SELECT id, kind, expires_on, doc_number, mime_type, size_bytes, by_driver, updated_at FROM fleet_documents
             WHERE company_id = :c AND kind = :k
               AND ((CAST(:v AS integer) IS NOT NULL AND vehicle_id = CAST(:v AS integer))
                 OR (CAST(:d AS integer) IS NOT NULL AND driver_id = CAST(:d AS integer)))'''


class DocumentIn(BaseModel):
    # the day it expires (2027-05-31); None leaves the stored day as it is, '' clears it
    expires_on: str | None = Field(default=None, max_length=10)
    # the document's number (18 December 2026); None leaves the stored number as it is, '' clears it
    number: str | None = Field(default=None, max_length=40)
    mime_type: str | None = Field(default=None, max_length=24)
    data_base64: str | None = Field(default=None, max_length=1_300_000)


def _today():
    return rules.riyadh_day(datetime.now(timezone.utc))


def _item(kind: str, row, today) -> dict:
    expires = row['expires_on'] if row else None
    state = rules.status(row is not None, expires, today)
    return {'kind': kind, 'status': state, 'expires_on': expires.isoformat() if expires else None,
            'days_left': rules.days_left(expires, today), 'has_photo': bool(row and row['mime_type']),
            'by_driver': bool(row and row['by_driver']), 'updated_at': row['updated_at'].isoformat() if row else None,
            'number': (row.get('doc_number') if row else None) or None}


def _items(db: Session, company_id: int, kinds, *, vehicle_id=None, driver_id=None) -> list:
    today = _today()
    rows = {}
    for kind in kinds:
        rows[kind] = db.execute(text(ONE_SQL), {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    return [_item(kind, rows[kind], today) for kind in kinds]


def _save_document(db: Session, *, company_id: int, kind: str, payload: DocumentIn, user: User, by_driver: bool, vehicle_id=None, driver_id=None) -> dict:
    today = _today()
    try:
        new_day = None if payload.expires_on is None else rules.clean_expiry(payload.expires_on, today)
        new_number = None if payload.number is None else rules.clean_number(payload.number)
    except rules.DocumentError as error:
        raise HTTPException(422, str(error))
    photo = None
    if payload.data_base64:
        try:
            photo = decode_attachment('invoice', payload.mime_type or '', payload.data_base64)
        except RecordError as error:
            raise HTTPException(422, str(error))
    current = db.execute(text(ONE_SQL), {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    if current is None and photo is None and new_day is None and new_number is None:
        raise HTTPException(422, 'Add a photo or the expiry date')
    if current is None:
        db.execute(text('''INSERT INTO fleet_documents (company_id, vehicle_id, driver_id, kind, expires_on, doc_number, mime_type, size_bytes,
                                                        sha256, data, uploaded_by, by_driver)
                           VALUES (:c, :v, :d, :k, :e, :n, :m, :s, :h, :b, :u, :bd)'''),
                   {'c': company_id, 'v': vehicle_id, 'd': driver_id, 'k': kind, 'e': new_day, 'n': new_number, 'm': photo.mime_type if photo else None,
                    's': photo.size if photo else 0, 'h': photo.sha256 if photo else None, 'b': photo.data if photo else None,
                    'u': user.id, 'bd': by_driver})
    else:
        if payload.expires_on is not None:
            db.execute(text('UPDATE fleet_documents SET expires_on = :e, updated_at = now(), uploaded_by = :u, by_driver = :bd WHERE id = :i'),
                       {'e': new_day, 'u': user.id, 'bd': by_driver, 'i': current['id']})
        if payload.number is not None:
            db.execute(text('UPDATE fleet_documents SET doc_number = :n, updated_at = now(), uploaded_by = :u, by_driver = :bd WHERE id = :i'),
                       {'n': new_number, 'u': user.id, 'bd': by_driver, 'i': current['id']})
        if photo is not None:
            db.execute(text('''UPDATE fleet_documents SET mime_type = :m, size_bytes = :s, sha256 = :h, data = :b, updated_at = now(),
                                                         uploaded_by = :u, by_driver = :bd WHERE id = :i'''),
                       {'m': photo.mime_type, 's': photo.size, 'h': photo.sha256, 'b': photo.data, 'u': user.id, 'bd': by_driver, 'i': current['id']})
    audit(db, 'document.save', actor=user, target_type='vehicle' if vehicle_id else 'driver', target_id=vehicle_id or driver_id,
          company_id=company_id, detail={'kind': kind, 'has_picture': photo is not None, 'expiry': payload.expires_on is not None,
                                             'number': payload.number is not None, 'by_driver': by_driver})
    db.commit()
    row = db.execute(text(ONE_SQL), {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    return _item(kind, row, today)


def _photo(db: Session, *, company_id: int, kind: str, vehicle_id=None, driver_id=None) -> Response:
    row = db.execute(text('''SELECT id, mime_type, data FROM fleet_documents
                             WHERE company_id = :c AND kind = :k AND data IS NOT NULL
                               AND ((CAST(:v AS integer) IS NOT NULL AND vehicle_id = CAST(:v AS integer))
                                 OR (CAST(:d AS integer) IS NOT NULL AND driver_id = CAST(:d AS integer)))'''),
                     {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'No photo')
    return Response(bytes(row['data']), media_type=row['mime_type'],
                    headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                             'Content-Disposition': f'inline; filename="document-{row["id"]}.{_EXTENSION.get(row["mime_type"], "bin")}"'})


# ---------------------------------------------------------------- the driver's app

def _own(db: Session, user: User, kind: str):
    """The driver, and for a vehicle document the vehicle he is linked to now."""
    subject = rules.subject_of(kind)
    if not subject:
        raise HTTPException(404, 'Unknown document')
    d = own_driver(db, user)
    if subject == 'driver':
        return d, None
    vehicle = db.scalar(select(Vehicle).where(Vehicle.company_id == d.company_id, Vehicle.assigned_driver_id == d.id))
    if vehicle is None:
        raise HTTPException(409, 'No vehicle is linked to you')
    return d, vehicle


@app.get('/api/v1/mobile/documents', dependencies=[Depends(limit('report'))])
def driver_documents(db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = own_driver(db, user)
    vehicle = db.scalar(select(Vehicle).where(Vehicle.company_id == d.company_id, Vehicle.assigned_driver_id == d.id)) if d.kind == 'driver' else None
    return {'driver': _items(db, d.company_id, rules.DRIVER_KINDS, driver_id=d.id),
            'vehicle': {'vehicle_id': vehicle.id, 'plate_number': vehicle.plate_number,
                        'items': _items(db, d.company_id, rules.VEHICLE_KINDS, vehicle_id=vehicle.id)} if vehicle else None}


@app.put('/api/v1/mobile/documents/{kind}', dependencies=[Depends(limit('service_upload'))])
def driver_save_document(kind: str, payload: DocumentIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d, vehicle = _own(db, user, kind)
    return _save_document(db, company_id=d.company_id, kind=kind, payload=payload, user=user, by_driver=True,
                 vehicle_id=vehicle.id if vehicle else None, driver_id=None if vehicle else d.id)


@app.get('/api/v1/mobile/documents/{kind}/photo', dependencies=[Depends(limit('report'))])
def driver_document_photo(kind: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d, vehicle = _own(db, user, kind)
    return _photo(db, company_id=d.company_id, kind=kind, vehicle_id=vehicle.id if vehicle else None, driver_id=None if vehicle else d.id)


# ---------------------------------------------------------------- the dashboard

def _subject(db: Session, user: User, subject: str, subject_id: int, kind: str):
    """The company, and the vehicle or driver id, after checking the person may manage it and the kind fits the subject."""
    allow(user, *MANAGER_ROLES)
    if rules.subject_of(kind) != subject:
        raise HTTPException(404, 'Unknown document')
    row = db.get(Vehicle if subject == 'vehicle' else Driver, subject_id)
    if row is None:
        raise HTTPException(404, 'Not found')
    scope(user, row.company_id)
    return row.company_id, (subject_id if subject == 'vehicle' else None), (subject_id if subject == 'driver' else None)


@app.get('/api/v1/fleet/documents', dependencies=[Depends(limit('report'))])
def fleet_documents(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Every vehicle and every driver of the company with the state of each document, and how many need attention."""
    allow(user, *MANAGER_ROLES)
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    today = _today()
    rows = db.execute(text('''SELECT id, vehicle_id, driver_id, kind, expires_on, doc_number, mime_type, size_bytes, by_driver, updated_at
                              FROM fleet_documents WHERE company_id = :c'''), {'c': cid}).mappings().all()
    by_vehicle = {(r['vehicle_id'], r['kind']): r for r in rows if r['vehicle_id'] is not None}
    by_driver = {(r['driver_id'], r['kind']): r for r in rows if r['driver_id'] is not None}
    vehicles = [{'vehicle_id': v.id, 'plate_number': v.plate_number, 'make_model': v.make_model or '',
                 'items': [_item(k, by_vehicle.get((v.id, k)), today) for k in rules.VEHICLE_KINDS]}
                for v in db.scalars(select(Vehicle).where(Vehicle.company_id == cid).order_by(Vehicle.plate_number))]
    drivers = [{'driver_id': d.id, 'full_name': d.full_name, 'account_kind': d.kind,
                # a passenger has no driving licence to show
                'items': [_item(k, by_driver.get((d.id, k)), today) for k in rules.DRIVER_KINDS if not (d.kind == 'passenger' and k == 'licence')]}
               for d in db.scalars(select(Driver).where(Driver.company_id == cid).order_by(Driver.full_name))]
    attention = sum(1 for group in (vehicles, drivers) for subject in group for item in subject['items'] if rules.needs_attention(item['status']))
    expired = sum(1 for group in (vehicles, drivers) for subject in group for item in subject['items'] if item['status'] == 'expired')
    return {'company_id': cid, 'vehicles': vehicles, 'drivers': drivers, 'needs_attention': attention, 'expired': expired,
            'expiring_days': rules.EXPIRING_DAYS}


@app.put('/api/v1/fleet/documents/{subject}/{subject_id}/{kind}', dependencies=[Depends(limit('service_upload'))])
def fleet_save_document(subject: str, subject_id: int, kind: str, payload: DocumentIn, db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    cid, vehicle_id, driver_id = _subject(db, user, subject, subject_id, kind)
    return _save_document(db, company_id=cid, kind=kind, payload=payload, user=user, by_driver=False, vehicle_id=vehicle_id, driver_id=driver_id)


@app.delete('/api/v1/fleet/documents/{subject}/{subject_id}/{kind}')
def fleet_delete_document(subject: str, subject_id: int, kind: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid, vehicle_id, driver_id = _subject(db, user, subject, subject_id, kind)
    removed = db.execute(text('''DELETE FROM fleet_documents WHERE company_id = :c AND kind = :k
                                   AND ((CAST(:v AS integer) IS NOT NULL AND vehicle_id = CAST(:v AS integer))
                                     OR (CAST(:d AS integer) IS NOT NULL AND driver_id = CAST(:d AS integer)))'''),
                         {'c': cid, 'k': kind, 'v': vehicle_id, 'd': driver_id}).rowcount
    if removed:
        audit(db, 'document.delete', actor=user, target_type=subject, target_id=subject_id, company_id=cid, detail={'kind': kind})
        db.commit()
    return {'removed': bool(removed)}


@app.get('/api/v1/fleet/documents/{subject}/{subject_id}/{kind}/photo', dependencies=[Depends(limit('report'))])
def fleet_document_photo(subject: str, subject_id: int, kind: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid, vehicle_id, driver_id = _subject(db, user, subject, subject_id, kind)
    return _photo(db, company_id=cid, kind=kind, vehicle_id=vehicle_id, driver_id=driver_id)


# ---- reminders to the driver ---------------------------------------------------------------------------------------------------------

REMINDER_LINK = 'document_reminder'
DUE_SQL = '''SELECT f.company_id, f.kind, f.expires_on, f.driver_id AS own_driver, v.assigned_driver_id AS holder, v.plate_number
    FROM fleet_documents f LEFT JOIN vehicles v ON v.id = f.vehicle_id
    WHERE f.expires_on IS NOT NULL AND f.expires_on <= :until'''


def send_document_reminders(db: Session, now: datetime | None = None) -> int:
    """Tells drivers about their own documents, and those of the vehicle they hold, that are about to expire or have expired: one
    message a day at most, in the app's Messages with a notification, on the days of rules.REMINDER_DAYS. A vehicle's document goes
    to whoever holds the vehicle that day. Called every few minutes by the monitor (app/connectivity_alerts.py); sends only during
    the day in Riyadh. Returns how many drivers were told. Safe with several server processes: one at a time, and each driver's
    message of the day is looked for before it is written."""
    import json
    from .announcements import reachable_drivers
    from .push import notify_drivers
    now = now or datetime.now(timezone.utc)
    if not rules.reminder_hours(now):
        return 0
    today = rules.riyadh_day(now)
    day_start = datetime(today.year, today.month, today.day, tzinfo=rules.RIYADH)
    due: dict = {}
    for row in db.execute(text(DUE_SQL), {'until': today + rules.timedelta(days=max(rules.REMINDER_DAYS))}).mappings().all():
        left = rules.days_left(row['expires_on'], today)
        driver_id = row['own_driver'] if row['own_driver'] is not None else row['holder']
        if driver_id is None or not rules.reminder_due(left):
            continue
        plate = '' if row['own_driver'] is not None else (row['plate_number'] or '')
        due.setdefault((row['company_id'], driver_id), []).append((left, rules.reminder_line(row['kind'], left, row['expires_on'], plate)))
    db.rollback()
    told = []
    reachable: dict = {}
    for (company_id, driver_id), found in sorted(due.items()):
        if company_id not in reachable:
            reachable[company_id] = {r[0] for r in reachable_drivers(db, company_id)}
        if driver_id not in reachable[company_id]:
            continue
        # one process at a time, so two of them cannot both find "not sent yet" (the lock ends with this transaction)
        db.execute(text('SELECT pg_advisory_xact_lock(815001)'))
        if db.execute(text('SELECT 1 FROM announcements WHERE link_kind = :k AND link_id = :d AND created_at >= :s LIMIT 1'),
                      {'k': REMINDER_LINK, 'd': driver_id, 's': day_start}).first():
            db.rollback()
            continue
        body = rules.reminder_body([line for _left, line in sorted(found, key=lambda item: item[0])])
        announcement_id = db.execute(text("""INSERT INTO announcements (company_id, created_by, category, title, body, audience_kind, audience, link_kind, link_id)
                                             VALUES (:c, NULL, 'other', :t, :b, 'drivers', :a, :k, :d) RETURNING id"""),
                                     {'c': company_id, 't': rules.REMINDER_TITLE, 'b': body, 'a': json.dumps({'driver_ids': [driver_id]}),
                                      'k': REMINDER_LINK, 'd': driver_id}).scalar_one()
        db.execute(text('INSERT INTO announcement_recipients (announcement_id, driver_id) VALUES (:a, :d)'), {'a': announcement_id, 'd': driver_id})
        db.commit()
        told.append(driver_id)
    db.rollback()
    if told:
        notify_drivers(told)
    return len(told)
