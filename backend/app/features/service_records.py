"""Vehicle service records: battery and tyre invoices with warranty, and one history of every service done on a vehicle.

The driver's "Periodic maintenance" page shows the history of the vehicle the driver is linked to, and has two buttons: new
battery and new tyres. The driver gives the CURRENT odometer, the date, an optional warranty and photos of the invoice and the
warranty card. A manager can record the same for any vehicle of the company (a service done without the driver) and can attach
an invoice later to a record that has none. A wrong record is voided with a reason, never deleted.

The rules are in service_records_logic.py. Files are stored in the database (like the handover photos) and are only served to
the people who may see them. The security audit trail gets the kind, the vehicle, the odometer and the number of files, never
the file or the free text.
"""
from datetime import date, datetime, timezone

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope, limited, tenant, chosen_company
from ..db import get_db
from ..models import MaintenanceSchedule, OdometerReading, User, Vehicle
from ..rate_limits import limit
from ..service_records_logic import (DRIVER_KINDS, SCHEDULE_KINDS, Attachment, RecordError, check_attachment_count,
                                     check_odometer, check_serviced_on, clean_detail, clean_kind, clean_reason,
                                     decode_attachment, warranty_end, warranty_status)
from .maintenance import SERVICE_TYPES, _driver_vehicle, ensure_vehicle_tyre_schedules, maintenance_view

MANAGER_ROLES = ('super_admin', 'company_admin', 'fleet_manager')
_EXTENSION = {'image/jpeg': 'jpg', 'image/png': 'png', 'application/pdf': 'pdf'}


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _refuse(exc: RecordError):
    raise HTTPException(422, str(exc))


def _company(user: User, company_id: int | None) -> int:
    allow(user, *MANAGER_ROLES)
    cid=chosen_company(user,company_id)
    if cid is None:
        raise HTTPException(422, 'company_id is required')
    scope(user, cid)
    return cid


def _fetch(db: Session, *, company_id: int, vehicle_id: int | None = None, record_id: int | None = None,
           include_voided: bool = False, max_rows: int = 100):
    """The records of a company, newest first, with the number of files and of invoices (one reviewed query for every list)."""
    return db.execute(text("""
        SELECT r.id, r.vehicle_id, r.driver_id, d.full_name AS driver_name, r.recorded_by, r.recorded_by_role, r.kind,
               r.odometer_km, r.serviced_on, r.warranty_months, r.warranty_until, r.detail, r.voided_at, r.void_reason,
               r.created_at,
               (SELECT count(*) FROM vehicle_service_attachments a WHERE a.record_id = r.id) AS files,
               (SELECT count(*) FROM vehicle_service_attachments a WHERE a.record_id = r.id AND a.category = 'invoice') AS invoices
          FROM vehicle_service_records r LEFT JOIN drivers d ON d.id = r.driver_id
         WHERE r.company_id = :cid
           AND (CAST(:vid AS integer) IS NULL OR r.vehicle_id = :vid)
           AND (CAST(:rid AS integer) IS NULL OR r.id = :rid)
           AND (:voided OR r.voided_at IS NULL)
         ORDER BY r.serviced_on DESC, r.id DESC
         LIMIT :max_rows"""), {'cid': company_id, 'vid': vehicle_id, 'rid': record_id, 'voided': include_voided,
                               'max_rows': max_rows}).mappings().all()


def _head(db: Session, record_id: int):
    """Who a record belongs to, before anything else is done with it."""
    row = db.execute(text("""
        SELECT r.id, r.company_id, r.vehicle_id, r.recorded_by, r.voided_at, r.kind,
               (SELECT count(*) FROM vehicle_service_attachments a WHERE a.record_id = r.id) AS files
          FROM vehicle_service_records r WHERE r.id = :rid"""), {'rid': record_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Service record not found')
    return row


def company_service_counts(db: Session, company_id: int) -> dict:
    """What a permanent company deletion would remove (shown in its preview)."""
    records = db.execute(text('SELECT count(*) FROM vehicle_service_records WHERE company_id = :c'), {'c': company_id}).scalar_one()
    files = db.execute(text('SELECT count(*) FROM vehicle_service_attachments WHERE company_id = :c'), {'c': company_id}).scalar_one()
    return {'vehicle_service_records': int(records), 'vehicle_service_attachments': int(files)}


def vehicle_has_service_records(db: Session, vehicle_id: int) -> bool:
    return db.execute(text('SELECT 1 FROM vehicle_service_records WHERE vehicle_id = :v LIMIT 1'), {'v': vehicle_id}).first() is not None


def _record_json(row, *, viewer_id: int | None = None, manager: bool) -> dict:
    until = row['warranty_until']
    out = {
        'id': row['id'], 'vehicle_id': row['vehicle_id'], 'kind': row['kind'], 'odometer_km': float(row['odometer_km']),
        'serviced_on': row['serviced_on'].isoformat(), 'warranty_months': row['warranty_months'],
        'warranty_until': until.isoformat() if until else None, 'warranty_status': warranty_status(until, _today()),
        'detail': row['detail'], 'files': int(row['files']), 'invoices': int(row['invoices']),
        # a new battery or new tyres without an invoice is flagged so somebody can add it later
        'needs_invoice': row['kind'] in DRIVER_KINDS and int(row['invoices']) == 0 and row['voided_at'] is None,
        'recorded_by_role': 'driver' if row['recorded_by_role'] == 'driver' else 'manager',
        'created_at': row['created_at'].isoformat(), 'voided': row['voided_at'] is not None,
    }
    if manager:
        out.update({'driver_id': row['driver_id'], 'driver_name': row['driver_name'], 'void_reason': row['void_reason'],
                    'voided_at': row['voided_at'].isoformat() if row['voided_at'] else None})
    else:
        out['mine'] = viewer_id is not None and row['recorded_by'] == viewer_id
    return out


def _decode(items) -> list[Attachment]:
    try:
        return [decode_attachment(i.category, i.mime_type, i.data_base64) for i in items]
    except RecordError as exc:
        _refuse(exc)


def _insert_attachment(db: Session, record_id: int, company_id: int, item: Attachment, user_id: int) -> int:
    return db.execute(text("""
        INSERT INTO vehicle_service_attachments (record_id, company_id, category, mime_type, size_bytes, sha256, data, uploaded_by)
        VALUES (:rid, :cid, :cat, :mime, :size, :sha, :data, :uid) RETURNING id"""),
                      {'rid': record_id, 'cid': company_id, 'cat': item.category, 'mime': item.mime_type, 'size': item.size,
                       'sha': item.sha256, 'data': item.data, 'uid': user_id}).scalar_one()


def insert_record(db: Session, *, vehicle: Vehicle, driver_id: int | None, recorder: User, kind: str, odometer_km: float,
                  serviced_on: date, warranty_months: int | None = None, warranty_until: date | None = None, detail: str = '',
                  attachments: list[Attachment] | None = None) -> tuple[int, bool]:
    """Add the record (and its files) to the caller's transaction. Returns (record id, whether a maintenance schedule moved).

    A service on a kind that has a maintenance schedule moves the schedule's "last service" up to this odometer (never down),
    so the reminders start counting from it."""
    record_id = db.execute(text("""
        INSERT INTO vehicle_service_records (company_id, vehicle_id, driver_id, recorded_by, recorded_by_role, kind, odometer_km,
                                             serviced_on, warranty_months, warranty_until, detail)
        VALUES (:cid, :vid, :did, :uid, :role, :kind, :km, :on, :months, :until, :detail)
        RETURNING id"""), {'cid': vehicle.company_id, 'vid': vehicle.id, 'did': driver_id, 'uid': recorder.id,
                           'role': recorder.role, 'kind': kind, 'km': odometer_km, 'on': serviced_on, 'months': warranty_months,
                           'until': warranty_until, 'detail': detail}).scalar_one()
    for item in attachments or []:
        _insert_attachment(db, record_id, vehicle.company_id, item, recorder.id)
    moved = False
    if kind in SCHEDULE_KINDS:
        if kind == 'TYRES':
            ensure_vehicle_tyre_schedules(db, vehicle.company_id)
        moved = db.execute(text("""
            UPDATE maintenance_schedules SET last_service_km = :km, updated_at = now()
             WHERE company_id = :cid AND vehicle_id = :vid AND service_type = :kind AND last_service_km < :km"""),
                           {'km': odometer_km, 'cid': vehicle.company_id, 'vid': vehicle.id, 'kind': kind}).rowcount > 0
    return record_id, moved


def _create(db: Session, request: Request | None, *, vehicle: Vehicle, driver_id: int | None, recorder: User, by_driver: bool,
            payload, kind: str) -> dict:
    """Validate, record, move the odometer (driver) and the schedule, audit, commit."""
    attachments = _decode(payload.attachments)
    try:
        check_attachment_count(0, len(attachments))
        km = check_odometer(payload.odometer_km, vehicle.odometer_km, by_driver=by_driver)
        on = check_serviced_on(payload.serviced_on, _today())
        months, until = warranty_end(on, payload.warranty_months, payload.warranty_until)
        note = clean_detail(payload.detail)
    except RecordError as exc:
        _refuse(exc)
    record_id, schedule_moved = insert_record(db, vehicle=vehicle, driver_id=driver_id, recorder=recorder, kind=kind,
                                              odometer_km=km, serviced_on=on, warranty_months=months, warranty_until=until,
                                              detail=note, attachments=attachments)
    if by_driver and (vehicle.odometer_km is None or km > vehicle.odometer_km):
        # the driver gave the current reading: the vehicle's odometer moves up to it, like every other driver submission
        vehicle.odometer_km = km
        db.add(OdometerReading(company_id=vehicle.company_id, vehicle_id=vehicle.id, reading_km=km, source='SERVICE_RECORD',
                               note=f'Driver #{driver_id} recorded {kind} service'))
    audit(db, 'service_record.create', actor=recorder, target_type='vehicle_service_record', target_id=record_id,
          company_id=vehicle.company_id, request=request,
          detail={'kind': kind, 'vehicle_id': vehicle.id, 'odometer_km': km, 'files': len(attachments), 'by': recorder.role})
    db.commit()
    return {'id': record_id, 'kind': kind, 'odometer_km': km, 'schedule_updated': schedule_moved,
            'warranty_until': until.isoformat() if until else None}


def _attach(db: Session, request: Request, user: User, head, items) -> dict:
    if head['voided_at'] is not None:
        raise HTTPException(409, 'This record was voided')
    files = _decode(items)
    try:
        check_attachment_count(int(head['files']), len(files))
    except RecordError as exc:
        _refuse(exc)
    ids = [_insert_attachment(db, head['id'], head['company_id'], item, user.id) for item in files]
    audit(db, 'service_record.attach', actor=user, target_type='vehicle_service_record', target_id=head['id'],
          company_id=head['company_id'], request=request, detail={'kind': head['kind'], 'files_added': len(ids), 'by': user.role})
    db.commit()
    return {'id': head['id'], 'attachment_ids': ids, 'files': int(head['files']) + len(ids)}


def _file_list(db: Session, record_id: int) -> dict:
    rows = db.execute(text("""
        SELECT id, category, mime_type, size_bytes, created_at FROM vehicle_service_attachments
         WHERE record_id = :rid ORDER BY id"""), {'rid': record_id}).mappings().all()
    return {'record_id': record_id, 'items': [{'id': r['id'], 'category': r['category'], 'mime_type': r['mime_type'],
                                               'size_bytes': r['size_bytes'], 'created_at': r['created_at'].isoformat()}
                                              for r in rows]}


def _file(db: Session, record_id: int, attachment_id: int) -> Response:
    row = db.execute(text("""
        SELECT id, mime_type, data FROM vehicle_service_attachments WHERE id = :aid AND record_id = :rid"""),
                     {'aid': attachment_id, 'rid': record_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'File not found')
    return Response(bytes(row['data']), media_type=row['mime_type'],
                    headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                             'Content-Disposition': f'inline; filename="service-{record_id}-{row["id"]}.{_EXTENSION[row["mime_type"]]}"'})


# ---------------------------------------------------------------- bodies

class AttachmentIn(BaseModel):
    category: str = Field(default='invoice', max_length=16)
    mime_type: str = Field(max_length=24)
    data_base64: str = Field(max_length=1_300_000)


class RecordIn(BaseModel):
    kind: str = Field(max_length=24)
    odometer_km: float = Field(ge=0, le=3_000_000)
    serviced_on: date
    warranty_months: int | None = Field(default=None, ge=0, le=120)
    warranty_until: date | None = None
    detail: str = Field(default='', max_length=1000)
    attachments: list[AttachmentIn] = Field(default_factory=list, max_length=3)


class ManagerRecordIn(RecordIn):
    vehicle_id: int
    driver_id: int | None = None


class AttachmentsIn(BaseModel):
    attachments: list[AttachmentIn] = Field(min_length=1, max_length=3)


class VoidIn(BaseModel):
    reason: str = Field(max_length=2000)


# ---------------------------------------------------------------- the driver

@app.get('/api/v1/mobile/service-history', dependencies=[Depends(limit('report'))])
def driver_service_history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The vehicle the driver is linked to: its maintenance schedules and the history of services recorded on it."""
    driver, vehicle = _driver_vehicle(db, user)
    ensure_vehicle_tyre_schedules(db, vehicle.company_id)
    db.commit()
    schedules = db.scalars(select(MaintenanceSchedule).where(MaintenanceSchedule.company_id == vehicle.company_id,
                                                              MaintenanceSchedule.vehicle_id == vehicle.id,
                                                              MaintenanceSchedule.service_type.in_(SERVICE_TYPES))  # the services the app knows
                           .order_by(MaintenanceSchedule.service_type)).all()
    records = [_record_json(r, viewer_id=user.id, manager=False)
               for r in _fetch(db, company_id=vehicle.company_id, vehicle_id=vehicle.id)]
    seen, warranties = set(), []
    for record in records:  # newest first: the latest battery and the latest tyres that carry a warranty
        if record['kind'] in DRIVER_KINDS and record['kind'] not in seen and record['warranty_until']:
            seen.add(record['kind'])
            warranties.append({'kind': record['kind'], 'warranty_until': record['warranty_until'], 'status': record['warranty_status']})
    return {'vehicle': {'id': vehicle.id, 'plate_number': vehicle.plate_number, 'make_model': vehicle.make_model,
                        'odometer_km': vehicle.odometer_km},
            'can_add': list(DRIVER_KINDS), 'schedules': [maintenance_view(s, vehicle) for s in schedules],
            'records': records, 'warranties': warranties}


@app.post('/api/v1/mobile/service-records', dependencies=[Depends(limit('service_upload'))])
def driver_add_record(payload: RecordIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """New battery or new tyres on the vehicle the driver is linked to, with the CURRENT odometer."""
    driver, vehicle = _driver_vehicle(db, user)
    try:
        kind = clean_kind(payload.kind, DRIVER_KINDS)
    except RecordError as exc:
        _refuse(exc)
    return _create(db, request, vehicle=vehicle, driver_id=driver.id, recorder=user, by_driver=True, payload=payload, kind=kind)


def _own_record(db: Session, user: User, record_id: int):
    driver, vehicle = _driver_vehicle(db, user)
    head = _head(db, record_id)
    if head['vehicle_id'] != vehicle.id or head['company_id'] != vehicle.company_id or head['recorded_by'] != user.id:
        raise HTTPException(404, 'Service record not found')   # not his: the same answer as "does not exist"
    return head


def _vehicle_record(db: Session, user: User, record_id: int):
    """A record on the vehicle the driver is linked to NOW, whoever made it. The papers belong to the vehicle, not to the driver who
    happened to hold it: when the vehicle is returned and somebody else receives it, he opens the invoices and warranty cards of the
    earlier services. The earlier driver is no longer linked, so he loses all of it. A record voided by a manager is closed to him."""
    driver, vehicle = _driver_vehicle(db, user)
    head = _head(db, record_id)
    if head['vehicle_id'] != vehicle.id or head['company_id'] != vehicle.company_id or head['voided_at'] is not None:
        raise HTTPException(404, 'Service record not found')
    return head


@app.post('/api/v1/mobile/service-records/{record_id}/attachments', dependencies=[Depends(limit('service_upload'))])
def driver_add_files(record_id: int, payload: AttachmentsIn, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    """Add the invoice or the warranty card later to a record the driver made himself (the papers of other records are read-only
    for him; a manager attaches those)."""
    return _attach(db, request, user, _own_record(db, user, record_id), payload.attachments)


@app.get('/api/v1/mobile/service-records/{record_id}/attachments', dependencies=[Depends(limit('report'))])
def driver_list_files(record_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _vehicle_record(db, user, record_id)
    return _file_list(db, record_id)


@app.get('/api/v1/mobile/service-records/{record_id}/attachments/{attachment_id}', dependencies=[Depends(limit('report'))])
def driver_get_file(record_id: int, attachment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _vehicle_record(db, user, record_id)
    return _file(db, record_id, attachment_id)


# ---------------------------------------------------------------- the manager

def _manager_head(db: Session, user: User, record_id: int):
    allow(user, *MANAGER_ROLES)
    head = _head(db, record_id)
    scope(user, head['company_id'])
    return head


@app.get('/api/v1/service-records', dependencies=[Depends(limit('report'))])
def list_service_records(vehicle_id: int | None = None, company_id: int | None = None, db: Session = Depends(get_db),
                         user: User = Depends(current_user)):
    allow(user, *MANAGER_ROLES)
    if vehicle_id is not None:
        vehicle = db.get(Vehicle, vehicle_id)
        if vehicle is None:
            raise HTTPException(404, 'Vehicle not found')
        scope(user, vehicle.company_id)
        cid = vehicle.company_id
    else:
        cid = _company(user, company_id)
    rows = _fetch(db, company_id=cid, vehicle_id=vehicle_id, include_voided=True, max_rows=500)
    return {'company_id': cid, 'items': [_record_json(r, manager=True) for r in rows]}


@app.post('/api/v1/service-records', dependencies=[Depends(limit('service_upload'))])
def manager_add_record(payload: ManagerRecordIn, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    """A service done without the driver (or an old one): any vehicle of the company, any kind, the odometer AT the service."""
    allow(user, *MANAGER_ROLES)
    vehicle = db.get(Vehicle, payload.vehicle_id)
    if vehicle is None:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, vehicle.company_id)
    try:
        kind = clean_kind(payload.kind)
    except RecordError as exc:
        _refuse(exc)
    if payload.driver_id is not None and db.execute(text('SELECT 1 FROM drivers WHERE id = :d AND company_id = :c'),
                                                    {'d': payload.driver_id, 'c': vehicle.company_id}).first() is None:
        raise HTTPException(422, 'That driver does not belong to this company')
    return _create(db, request, vehicle=vehicle, driver_id=payload.driver_id, recorder=user, by_driver=False, payload=payload, kind=kind)


@app.post('/api/v1/service-records/{record_id}/attachments', dependencies=[Depends(limit('service_upload'))])
def manager_add_files(record_id: int, payload: AttachmentsIn, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(current_user)):
    return _attach(db, request, user, _manager_head(db, user, record_id), payload.attachments)


@app.get('/api/v1/service-records/{record_id}/attachments', dependencies=[Depends(limit('report'))])
def manager_list_files(record_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _manager_head(db, user, record_id)
    return _file_list(db, record_id)


@app.get('/api/v1/service-records/{record_id}/attachments/{attachment_id}', dependencies=[Depends(limit('report'))])
def manager_get_file(record_id: int, attachment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _manager_head(db, user, record_id)
    return _file(db, record_id, attachment_id)


@app.post('/api/v1/service-records/{record_id}/void')
def void_service_record(record_id: int, payload: VoidIn, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    """A wrong record stays in the history, marked void with the reason. The maintenance schedule is not moved back."""
    head = _manager_head(db, user, record_id)
    try:
        reason = clean_reason(payload.reason)
    except RecordError as exc:
        _refuse(exc)
    done = db.execute(text("""
        UPDATE vehicle_service_records SET voided_at = now(), voided_by = :u, void_reason = :r
         WHERE id = :id AND voided_at IS NULL"""), {'u': user.id, 'r': reason, 'id': record_id}).rowcount
    if not done:
        raise HTTPException(409, 'This record was already voided')
    audit(db, 'service_record.void', actor=user, target_type='vehicle_service_record', target_id=record_id,
          company_id=head['company_id'], request=request, detail={'kind': head['kind'], 'vehicle_id': head['vehicle_id']})
    db.commit()
    return {'id': record_id, 'voided': True, 'schedule_unchanged': True}
