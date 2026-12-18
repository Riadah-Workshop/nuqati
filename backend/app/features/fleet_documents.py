"""Vehicle and driver documents (the rules: app/fleet_documents_logic.py).

The driver's app (Settings > My documents):

* `GET  /api/v1/mobile/documents`                 his own two documents, and the three of the vehicle he is linked to
* `PUT  /api/v1/mobile/documents/mvpi`            the MVPI read from the sticker's QR code: the expiry day and the serial
* `POST /api/v1/mobile/documents/{kind}/read`     a scanned licence, Iqama or registration (features/document_scan.py)
* `GET  /api/v1/mobile/documents/{kind}/photo`    the photo

Scan only (the owner, 18 December 2026): the driver no longer types a day or adds a photo; each document is scanned once, and again
only when it expires or a manager asks (rules.driver_may_scan). The insurance is a manager's. The rules: fleet_documents_logic.py.

A vehicle's documents belong to the vehicle: the next driver linked to it sees what the last one photographed. The dashboard
(a section of the vehicle's form and of the driver's form; Super Admin, company admin, fleet manager):

* `GET    /api/v1/fleet/documents`                                      every vehicle and driver of the company with its documents
* `PUT    /api/v1/fleet/documents/{subject}/{subject_id}/{kind}`        add or change one
* `DELETE /api/v1/fleet/documents/{subject}/{subject_id}/{kind}`        remove one
* `GET    /api/v1/fleet/documents/{subject}/{subject_id}/{kind}/photo`  the photo
* `POST   /api/v1/fleet/documents/{subject}/{subject_id}/{kind}/rescan` ask the driver to scan it again
* `PUT    /api/v1/fleet/document-settings`                              the company's reminder days

A photo is kept only of a scanned card that shows no expiry day, until a manager sets the day from it; it is stored in the
database, made smaller and stripped of metadata (as invoices are), and served only to people of the company."""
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

ONE_SQL = '''SELECT id, kind, expires_on, doc_number, mime_type, size_bytes, by_driver, rescan_requested, updated_at FROM fleet_documents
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


def reminder_days(db: Session, company_id: int) -> int:
    days = db.execute(text('SELECT document_reminder_days FROM companies WHERE id = :c'), {'c': company_id}).scalar()
    return int(days) if days else rules.DEFAULT_REMINDER_DAYS


def _item(kind: str, row, today, soon: int = rules.DEFAULT_REMINDER_DAYS) -> dict:
    expires = row['expires_on'] if row else None
    state = rules.status(row is not None, expires, today, soon)
    rescan = bool(row and row.get('rescan_requested'))
    return {'kind': kind, 'status': state, 'expires_on': expires.isoformat() if expires else None,
            'days_left': rules.days_left(expires, today), 'has_photo': bool(row and row['mime_type']),
            'by_driver': bool(row and row['by_driver']), 'updated_at': row['updated_at'].isoformat() if row else None,
            'number': (row.get('doc_number') if row else None) or None,
            # scan only (18 December 2026): may the driver scan it now, did a manager ask him to, and is it his to scan at all
            'can_scan': rules.driver_may_scan(kind, state, rescan), 'rescan_requested': rescan,
            'driver_scans': kind in rules.DRIVER_SCANS}


def _items(db: Session, company_id: int, kinds, *, vehicle_id=None, driver_id=None) -> list:
    today = _today()
    soon = reminder_days(db, company_id)
    rows = {}
    for kind in kinds:
        rows[kind] = db.execute(text(ONE_SQL), {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    return [_item(kind, rows[kind], today, soon) for kind in kinds]


def store_scan(db: Session, *, company_id: int, kind: str, user: User, number, expires_on, photo=None, vehicle_id=None,
               driver_id=None) -> dict:
    """Saves what the driver scanned: the number and the expiry day; the photo only when the card shows no day (a manager reads it
    from the photo), and any photo kept before goes. The manager's request to scan again is done."""
    keep = photo if expires_on is None else None
    current = db.execute(text(ONE_SQL), {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    values = {'e': expires_on, 'n': number, 'm': keep.mime_type if keep else None, 's': keep.size if keep else 0,
              'h': keep.sha256 if keep else None, 'b': keep.data if keep else None, 'u': user.id}
    if current is None:
        db.execute(text('''INSERT INTO fleet_documents (company_id, vehicle_id, driver_id, kind, expires_on, doc_number, mime_type, size_bytes,
                                                        sha256, data, uploaded_by, by_driver)
                           VALUES (:c, :v, :d, :k, :e, :n, :m, :s, :h, :b, :u, true)'''),
                   {**values, 'c': company_id, 'v': vehicle_id, 'd': driver_id, 'k': kind})
    else:
        db.execute(text('''UPDATE fleet_documents SET expires_on = :e, doc_number = COALESCE(:n, doc_number), mime_type = :m, size_bytes = :s,
                                  sha256 = :h, data = :b, uploaded_by = :u, by_driver = true, rescan_requested = false, updated_at = now()
                           WHERE id = :i'''), {**values, 'i': current['id']})
    audit(db, 'document.scan', actor=user, target_type='vehicle' if vehicle_id else 'driver', target_id=vehicle_id or driver_id,
          company_id=company_id, detail={'kind': kind, 'expiry': expires_on is not None, 'kept_picture': keep is not None})
    db.commit()
    row = db.execute(text(ONE_SQL), {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    return _item(kind, row, _today(), reminder_days(db, company_id))


def scan_allowed(db: Session, *, company_id: int, kind: str, vehicle_id=None, driver_id=None) -> bool:
    row = db.execute(text(ONE_SQL), {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    state = rules.status(row is not None, row['expires_on'] if row else None, _today(), reminder_days(db, company_id))
    return rules.driver_may_scan(kind, state, bool(row and row['rescan_requested']))


LOCKED = ('Already scanned. You can scan it again when it is about to expire, or when your manager asks you to.',
          'تم مسحه. يمكنك مسحه مرة أخرى عند قرب انتهائه أو إذا طلب منك مديرك ذلك.')


def _save_document(db: Session, *, company_id: int, kind: str, payload: DocumentIn, user: User, by_driver: bool, vehicle_id=None, driver_id=None) -> dict:
    today = _today()
    try:
        new_day = None if payload.expires_on is None else rules.clean_expiry(payload.expires_on, today)
        new_number = None if payload.number is None else rules.clean_number(payload.number)
    except rules.DocumentError as error:
        raise HTTPException(422, str(error))
    if payload.data_base64:
        # scan only (18 December 2026): document photos are not kept, only the day and the number
        raise HTTPException(422, 'Photos of documents are not kept: set the number and the expiry date')
    photo = None
    current = db.execute(text(ONE_SQL), {'c': company_id, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    if current is None and new_day is None and new_number is None:
        raise HTTPException(422, 'Add the number or the expiry date')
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
            if new_day is not None:   # the day is set: the photo kept to read it from goes
                db.execute(text('UPDATE fleet_documents SET data = NULL, mime_type = NULL, size_bytes = 0, sha256 = NULL WHERE id = :i'),
                           {'i': current['id']})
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
    return _item(kind, row, today, reminder_days(db, company_id))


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
    """Only the MVPI, as read from the sticker's QR code (the day and the serial). Every other document is scanned (POST .../read);
    the insurance is the manager's."""
    d, vehicle = _own(db, user, kind)
    if kind != 'mvpi':
        raise HTTPException(403, 'Scan this document' if kind in rules.DRIVER_SCANS else 'Your manager adds this document')
    if payload.data_base64 or not payload.expires_on:
        raise HTTPException(422, 'Scan the sticker')
    if not scan_allowed(db, company_id=d.company_id, kind=kind, vehicle_id=vehicle.id):
        raise HTTPException(409, LOCKED[0])
    try:
        day = rules.clean_expiry(payload.expires_on, _today())
        number = None if payload.number is None else rules.clean_number(payload.number)
    except rules.DocumentError as error:
        raise HTTPException(422, str(error))
    return store_scan(db, company_id=d.company_id, kind=kind, user=user, number=number, expires_on=day, vehicle_id=vehicle.id)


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
    soon = reminder_days(db, cid)
    rows = db.execute(text('''SELECT id, vehicle_id, driver_id, kind, expires_on, doc_number, mime_type, size_bytes, by_driver, rescan_requested, updated_at
                              FROM fleet_documents WHERE company_id = :c'''), {'c': cid}).mappings().all()
    by_vehicle = {(r['vehicle_id'], r['kind']): r for r in rows if r['vehicle_id'] is not None}
    by_driver = {(r['driver_id'], r['kind']): r for r in rows if r['driver_id'] is not None}
    vehicles = [{'vehicle_id': v.id, 'plate_number': v.plate_number, 'make_model': v.make_model or '',
                 'items': [_item(k, by_vehicle.get((v.id, k)), today, soon) for k in rules.VEHICLE_KINDS]}
                for v in db.scalars(select(Vehicle).where(Vehicle.company_id == cid).order_by(Vehicle.plate_number))]
    drivers = [{'driver_id': d.id, 'full_name': d.full_name, 'account_kind': d.kind,
                # a passenger has no driving licence to show
                'items': [_item(k, by_driver.get((d.id, k)), today, soon) for k in rules.DRIVER_KINDS if not (d.kind == 'passenger' and k == 'licence')]}
               for d in db.scalars(select(Driver).where(Driver.company_id == cid).order_by(Driver.full_name))]
    attention = sum(1 for group in (vehicles, drivers) for subject in group for item in subject['items'] if rules.needs_attention(item['status']))
    expired = sum(1 for group in (vehicles, drivers) for subject in group for item in subject['items'] if item['status'] == 'expired')
    return {'company_id': cid, 'vehicles': vehicles, 'drivers': drivers, 'needs_attention': attention, 'expired': expired,
            'expiring_days': soon, 'reminder_days': soon}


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


def _message_driver(db: Session, company_id: int, driver_id: int, title: str, body: str, link_kind: str) -> None:
    """One message in the driver's app (Messages), with a notification."""
    import json
    from .push import notify_drivers
    announcement_id = db.execute(text("""INSERT INTO announcements (company_id, created_by, category, title, body, audience_kind, audience, link_kind, link_id)
                                         VALUES (:c, NULL, 'other', :t, :b, 'drivers', :a, :k, :d) RETURNING id"""),
                                 {'c': company_id, 't': title, 'b': body, 'a': json.dumps({'driver_ids': [driver_id]}), 'k': link_kind,
                                  'd': driver_id}).scalar_one()
    db.execute(text('INSERT INTO announcement_recipients (announcement_id, driver_id) VALUES (:a, :d)'), {'a': announcement_id, 'd': driver_id})
    db.commit()
    notify_drivers([driver_id])


@app.post('/api/v1/fleet/documents/{subject}/{subject_id}/{kind}/rescan', dependencies=[Depends(limit('service_upload'))])
def fleet_ask_rescan(subject: str, subject_id: int, kind: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A manager asks the driver to scan a document again (18 December 2026): the scan opens once for him, and he is told."""
    cid, vehicle_id, driver_id = _subject(db, user, subject, subject_id, kind)
    if kind not in rules.DRIVER_SCANS:
        raise HTTPException(422, 'The driver does not scan this document')
    current = db.execute(text(ONE_SQL), {'c': cid, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    if current is not None:
        db.execute(text('UPDATE fleet_documents SET rescan_requested = true, updated_at = now() WHERE id = :i'), {'i': current['id']})
    plate = ''
    holder = driver_id
    if vehicle_id is not None:
        vehicle = db.get(Vehicle, vehicle_id)
        holder, plate = vehicle.assigned_driver_id, vehicle.plate_number or ''
    audit(db, 'document.rescan', actor=user, target_type=subject, target_id=subject_id, company_id=cid, detail={'kind': kind})
    db.commit()
    if holder is not None:
        _message_driver(db, cid, holder, rules.RESCAN_TITLE, rules.rescan_body(kind, plate), 'document_rescan')
    row = db.execute(text(ONE_SQL), {'c': cid, 'k': kind, 'v': vehicle_id, 'd': driver_id}).mappings().first()
    return {**_item(kind, row, _today(), reminder_days(db, cid)), 'told_driver': holder is not None}


class DocumentSettingsIn(BaseModel):
    company_id: int | None = None
    reminder_days: int


@app.put('/api/v1/fleet/document-settings', dependencies=[Depends(limit('service_upload'))])
def fleet_document_settings(payload: DocumentSettingsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """How many days before a document's last day the driver and the managers are reminded (and the driver may scan the renewed one)."""
    allow(user, *MANAGER_ROLES)
    cid = chosen_company(user, payload.company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    try:
        days = rules.clean_reminder_days(payload.reminder_days)
    except rules.DocumentError as error:
        raise HTTPException(422, str(error))
    db.execute(text('UPDATE companies SET document_reminder_days = :n WHERE id = :c'), {'n': days, 'c': cid})
    audit(db, 'document.settings', actor=user, target_type='company', target_id=cid, company_id=cid, detail={'reminder_days': days})
    db.commit()
    return {'company_id': cid, 'reminder_days': days}


# ---- reminders to the driver ---------------------------------------------------------------------------------------------------------

REMINDER_LINK = 'document_reminder'
DUE_SQL = '''SELECT f.company_id, f.kind, f.expires_on, f.driver_id AS own_driver, v.assigned_driver_id AS holder, v.plate_number,
           d.full_name AS driver_name, c.name AS company_name, c.document_reminder_days AS first_day
    FROM fleet_documents f LEFT JOIN vehicles v ON v.id = f.vehicle_id LEFT JOIN drivers d ON d.id = f.driver_id
    JOIN companies c ON c.id = f.company_id
    WHERE f.expires_on IS NOT NULL AND f.expires_on <= :until'''


def send_document_reminders(db: Session, now: datetime | None = None) -> int:
    """Tells drivers about their own documents, and those of the vehicle they hold, that are about to expire or have expired: one
    message a day at most, in the app's Messages with a notification, on the company's reminder days (rules.reminder_due: its
    reminder day, 7, 3, 1 and 0 days before, then weekly). A vehicle's document goes to whoever holds the vehicle that day; the
    insurance is the managers' and is not sent to the driver. On the same days the company's managers get one e-mail listing every
    document due (send_manager_reminders). Called every few minutes by the monitor (app/connectivity_alerts.py); sends only during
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
    managers: dict = {}
    for row in db.execute(text(DUE_SQL), {'until': today + rules.timedelta(days=rules.MAX_REMINDER_DAYS)}).mappings().all():
        left = rules.days_left(row['expires_on'], today)
        if not rules.reminder_due(left, row['first_day'] or rules.DEFAULT_REMINDER_DAYS):
            continue
        plate = '' if row['own_driver'] is not None else (row['plate_number'] or '')
        managers.setdefault((row['company_id'], row['company_name'] or ''), []).append(
            (left, rules.reminder_line(row['kind'], left, row['expires_on'], plate or (row['driver_name'] or ''))))
        driver_id = row['own_driver'] if row['own_driver'] is not None else row['holder']
        if driver_id is None or row['kind'] not in rules.DRIVER_SCANS:
            continue
        due.setdefault((row['company_id'], driver_id), []).append((left, rules.reminder_line(row['kind'], left, row['expires_on'], plate)))
    db.rollback()
    send_manager_reminders(db, today, managers)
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


def send_manager_reminders(db: Session, today, due: dict) -> int:
    """One e-mail a day at most to each company's admins and fleet managers listing its documents due today (the owner, 18 December
    2026: the managers are reminded too). The day is written first (document_admin_reminders), so two processes never both send.
    Without the e-mail settings nothing is sent. Returns how many companies were sent."""
    from ..account_notices import is_mailbox, mail_configured, send_quietly
    if not due or not mail_configured():
        return 0
    sent = 0
    for (company_id, company_name), found in sorted(due.items()):
        claimed = db.execute(text('''INSERT INTO document_admin_reminders (company_id, sent_on) VALUES (:c, :d)
                                     ON CONFLICT DO NOTHING RETURNING company_id'''), {'c': company_id, 'd': today}).first()
        db.commit()
        if claimed is None:
            continue
        notice = rules.manager_reminder(company_name, [line for _left, line in sorted(found, key=lambda item: item[0])])
        for (address,) in db.execute(text('''SELECT email FROM users WHERE company_id = :c AND is_active
                                             AND role IN ('company_admin', 'fleet_manager')'''), {'c': company_id}).all():
            if is_mailbox(address):
                send_quietly(address, notice)
        db.rollback()
        sent += 1
    return sent
