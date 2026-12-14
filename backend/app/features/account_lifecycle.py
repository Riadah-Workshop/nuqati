"""Deleting an account and a copy of one's own data (December 2026). The rules are in app/account_deletion_logic.py.

The person (any signed-in account: driver, passenger, dashboard):
* `GET    /api/v1/account/deletion-request`     their open request, or null
* `POST   /api/v1/account/deletion-request`     ask, with their password (driver app, Nuqati Manager, My account)
* `DELETE /api/v1/account/deletion-request`     take the request back while it is open
  (`POST /api/v1/account/deletion-request/cancel` does the same, for the apps)
* `GET    /api/v1/account/export`               a copy of their own data as a JSON file (PDPL right of access)

Without an account or the app (Google Play's web deletion link):
* `POST /api/v1/public/account-deletion-request`  contact details and a message; the reply never says whether an account exists

The company (Company Admin) or the workshop (Super Admin):
* `GET  /api/v1/account-deletion-requests`                 open requests first
* `POST /api/v1/account-deletion-requests/{id}/complete`  anonymise the account now and end every session
* `POST /api/v1/account-deletion-requests/{id}/decline`   with the reason, which the person is told

Everything is recorded in the security audit. `/api/v1/account/...` is refused while a Super Admin is signed in as someone
(app/impersonation.py), so nobody asks or takes a copy in another person's name.
"""
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import account_deletion_logic as rules
from .. import root_account
from ..api_app import app
from ..audit import audit, audit_commit
from ..auth import current_user, hash_password, verify_password
from ..auth_limits import enforce_auth_limit
from ..db import get_db
from ..models import Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, User
from .auth_accounts import _send_account_mail

log = logging.getLogger('nuqati.account_lifecycle')
ADMIN_ROLES = ('super_admin', 'company_admin')


def _mail_quietly(to_address: str, subject: str, body: str) -> None:
    """A notice about a request: sent after the reply, never failing it, never to a placeholder or deleted address."""
    if not to_address or '@' not in to_address or to_address.endswith('@login.nuqati.invalid') or rules.is_deleted_email(to_address):
        return
    try:
        _send_account_mail(to_address, subject, body)
    except HTTPException as exc:
        log.warning('account deletion notice not sent: %s', exc.detail)
    except Exception:  # noqa: BLE001 - a notice never takes the request down
        log.exception('account deletion notice failed')


def _handlers(db: Session, company_id: int | None) -> list[str]:
    """Who hears of a new request: the company's active Company Admins, or the Super Admins when there are none."""
    rows = []
    if company_id is not None:
        rows = db.scalars(select(User.email).where(User.company_id == company_id, User.role == 'company_admin',
                                                   User.is_active == True)).all()  # noqa: E712
    if not rows:
        rows = db.scalars(select(User.email).where(User.role == 'super_admin', User.is_active == True)).all()  # noqa: E712
    return [r for r in rows if r][:20]


def _open_request(db: Session, user_id: int):
    return db.execute(text("""SELECT id, source, reason, status, requested_at FROM account_deletion_requests
        WHERE user_id=:u AND status='pending' ORDER BY id DESC LIMIT 1"""), {'u': user_id}).mappings().first()


def _request_view(row) -> dict | None:
    if not row:
        return None
    return {'id': row['id'], 'source': row['source'], 'reason': row['reason'], 'status': row['status'],
            'requested_at': row['requested_at'].isoformat() if row['requested_at'] else None}


@app.get('/api/v1/account/deletion-request')
def my_deletion_request(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {'request': _request_view(_open_request(db, user.id))}


class DeletionRequestIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    reason: str = Field(default='', max_length=rules.REASON_MAX)
    source: str = Field(default='web', pattern=r'^(app|web)$')


@app.post('/api/v1/account/deletion-request', status_code=201)
def request_account_deletion(payload: DeletionRequestIn, request: Request, background: BackgroundTasks,
                             db: Session = Depends(get_db), user: User = Depends(current_user)):
    refusal = rules.request_refusal(user.role, bool(getattr(user, 'is_root', False)), getattr(user, 'impersonator', None) is not None)
    if refusal:
        raise HTTPException(403 if 'signed in as' in refusal else 409, refusal)
    enforce_auth_limit(db, request, 'account-deletion', f'user:{user.id}')
    if not verify_password(payload.current_password, user.password_hash):
        audit_commit(db, 'account.deletion_requested', outcome='failed', actor=user, request=request, detail={'reason': 'password'})
        raise HTTPException(400, 'Current password is incorrect')
    existing = _open_request(db, user.id)
    if existing:
        return {'status': 'already_requested', 'request': _request_view(existing)}
    try:
        row = db.execute(text("""INSERT INTO account_deletion_requests (user_id, company_id, source, reason)
            VALUES (:u, :c, :s, :r) RETURNING id, source, reason, status, requested_at"""),
            {'u': user.id, 'c': user.company_id, 's': payload.source, 'r': rules.clean_text(payload.reason, rules.REASON_MAX)}).mappings().one()
        audit(db, 'account.deletion_requested', actor=user, request=request, target_type='user', target_id=user.id,
              detail={'source': payload.source, 'request_id': row['id']})
        db.commit()
    except IntegrityError:
        db.rollback()   # two taps at once: the partial unique index keeps one open request
        return {'status': 'already_requested', 'request': _request_view(_open_request(db, user.id))}
    for address in _handlers(db, user.company_id):
        background.add_task(_mail_quietly, address, 'Nuqati: a request to delete an account | طلب حذف حساب',
                            'A person asked for their Nuqati account to be deleted. Open the dashboard, Drivers (Company Admin) or Users & Access '
                            '(Super Admin), "Requests to delete an account", to complete or decline it within 30 days.\n\n'
                            'طلب شخص حذف حسابه في نقاطي. افتح لوحة التحكم، السائقون (مسؤول الشركة) أو المستخدمون والصلاحيات (المشرف العام)، '
                            '"طلبات حذف الحساب" لإتمامه أو رفضه خلال 30 يوماً.')
    background.add_task(_mail_quietly, user.email, 'Nuqati: we received your request to delete your account | استلمنا طلب حذف حسابك',
                        'We received your request to delete your Nuqati account. Your company completes it, normally within 30 days, '
                        'and you will be told. Until then you can take the request back in the app or in My account.\n\n'
                        'استلمنا طلب حذف حسابك في نقاطي. تُتم شركتك الطلب عادة خلال 30 يوماً وسنبلغك بذلك. '
                        'يمكنك سحب الطلب قبل ذلك من التطبيق أو من صفحة حسابي.')
    return {'status': 'requested', 'request': _request_view(row)}


@app.delete('/api/v1/account/deletion-request')
def cancel_account_deletion(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    existing = _open_request(db, user.id)
    if not existing:
        raise HTTPException(404, 'No open request')
    db.execute(text("""UPDATE account_deletion_requests SET status='cancelled', handled_at=now(), handled_by=:u
        WHERE id=:i AND status='pending'"""), {'u': user.id, 'i': existing['id']})
    audit(db, 'account.deletion_cancelled', actor=user, request=request, target_type='user', target_id=user.id,
          detail={'request_id': existing['id']})
    db.commit()
    return {'status': 'cancelled'}


@app.post('/api/v1/account/deletion-request/cancel')
def cancel_account_deletion_from_app(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The same as DELETE, for the apps' HTTP helpers, which send only GET and POST."""
    return cancel_account_deletion(request, db, user)


class PublicDeletionIn(BaseModel):
    contact: str = Field(min_length=3, max_length=rules.CONTACT_MAX)
    company: str = Field(default='', max_length=160)
    message: str = Field(default='', max_length=rules.REASON_MAX)


@app.post('/api/v1/public/account-deletion-request', status_code=202)
def public_account_deletion_request(payload: PublicDeletionIn, request: Request, background: BackgroundTasks,
                                    db: Session = Depends(get_db)):
    """For someone who no longer has the app. Throttled; the same reply whatever is sent, so it tells nobody who has an account."""
    enforce_auth_limit(db, request, 'account-deletion-public', payload.contact)
    generic = {'status': 'received', 'message': 'If the details match an account, the workshop will contact you to confirm and complete '
               'the deletion within 30 days.'}
    contact = rules.clean_contact(payload.contact)
    if not contact:
        raise HTTPException(422, 'Enter the email address or phone number of the account')
    company = rules.clean_text(payload.company, 160)
    reason = rules.clean_text((f'[{company}] ' if company else '') + payload.message, rules.REASON_MAX)
    db.execute(text("""INSERT INTO account_deletion_requests (source, contact, reason) VALUES ('public', :c, :r)"""),
               {'c': contact, 'r': reason})
    audit(db, 'account.deletion_requested', request=request, detail={'source': 'public'})
    db.commit()
    for address in _handlers(db, None):
        background.add_task(_mail_quietly, address, 'Nuqati: a request to delete an account (public page) | طلب حذف حساب',
                            'Someone asked on the public page for an account to be deleted. Confirm who they are before completing it: '
                            'dashboard, Users & Access, "Requests to delete an account".\n\n'
                            'طلب شخص من الصفحة العامة حذف حساب. تحقّق من هويته قبل الإتمام: لوحة التحكم، المستخدمون والصلاحيات، "طلبات حذف الحساب".')
    return generic


@app.get('/api/v1/account-deletion-requests')
def list_deletion_requests(status: str = 'pending', db: Session = Depends(get_db), user: User = Depends(current_user)):
    if user.role not in ADMIN_ROLES:
        raise HTTPException(403, 'Insufficient permissions')
    if status not in (*rules.STATUSES, 'all'):
        raise HTTPException(422, 'Unknown status')
    # the WHERE clause is joined from the fixed predicates below; every value is a bound parameter
    parts, params = ['TRUE'], {}
    if status != 'all':
        parts.append('r.status = :s'); params['s'] = status
    if user.role == 'company_admin':
        parts.append('r.company_id = :c'); params['c'] = user.company_id
    elif getattr(user, 'acting_company', None) is not None:
        parts.append('(r.company_id = :c OR r.company_id IS NULL)'); params['c'] = user.acting_company
    where = ' AND '.join(parts)
    rows = db.execute(text(f"""SELECT r.id, r.user_id, r.company_id, r.source, r.contact, r.reason, r.status, r.requested_at,
            r.handled_at, r.note, u.full_name, u.email, u.role, c.name AS company_name, d.id AS driver_id
        FROM account_deletion_requests r
        LEFT JOIN users u ON u.id = r.user_id
        LEFT JOIN companies c ON c.id = r.company_id
        LEFT JOIN driver_accounts da ON da.user_id = r.user_id
        LEFT JOIN drivers d ON d.id = da.driver_id
        WHERE {where}
        ORDER BY (r.status = 'pending') DESC, r.requested_at DESC LIMIT 500"""), params).mappings().all()
    return [{
        'id': r['id'], 'user_id': r['user_id'], 'company_id': r['company_id'], 'company_name': r['company_name'],
        'source': r['source'], 'status': r['status'], 'reason': r['reason'], 'note': r['note'],
        'requested_at': r['requested_at'].isoformat() if r['requested_at'] else None,
        'handled_at': r['handled_at'].isoformat() if r['handled_at'] else None,
        # a public request names no account: the contact is how to reach the person and confirm who they are
        'contact': r['contact'] if r['source'] == 'public' else '',
        'full_name': r['full_name'], 'role': r['role'], 'driver_id': r['driver_id'],
        'email': r['email'] if r['email'] and not r['email'].endswith('@login.nuqati.invalid') else '',
    } for r in rows]


class HandleIn(BaseModel):
    note: str = Field(default='', max_length=rules.NOTE_MAX)


def _claim(db: Session, user: User, request_id: int):
    """The open request, locked, after checking that this administrator may handle it."""
    if user.role not in ADMIN_ROLES:
        raise HTTPException(403, 'Insufficient permissions')
    row = db.execute(text("""SELECT id, user_id, company_id, source, status FROM account_deletion_requests WHERE id=:i FOR UPDATE"""),
                     {'i': request_id}).mappings().first()
    if not row:
        raise HTTPException(404, 'Request not found')
    if row['status'] != 'pending':
        raise HTTPException(409, 'This request was already handled')
    target = db.get(User, row['user_id']) if row['user_id'] else None
    refusal = rules.handler_refusal(user.role, user.company_id, user.id, row['company_id'], target.role if target else None,
                                    target.id if target else None, bool(target is not None and target.is_root))
    if refusal:
        raise HTTPException(403, refusal)
    if target is not None:
        root_account.guard(db, user, target)
    return row, target


def anonymise(db: Session, target: User) -> dict:
    """Remove the person from the account, now. Trips and scores stay with the company without the name."""
    db.execute(select(User.id).where(User.id == target.id).with_for_update()).one()
    target.full_name = rules.DELETED_NAME
    target.email = rules.deleted_email(target.id)
    target.password_hash = hash_password(secrets.token_urlsafe(32))
    target.is_active = False
    target.custom_role_id = None
    db.execute(text('UPDATE users SET auth_version=auth_version+1 WHERE id=:id'), {'id': target.id})
    for statement in ('DELETE FROM dashboard_account_tokens WHERE user_id=:id', 'DELETE FROM user_mfa_recovery_codes WHERE user_id=:id',
                      'DELETE FROM user_mfa WHERE user_id=:id', 'DELETE FROM account_invitations WHERE user_id=:id'):
        db.execute(text(statement), {'id': target.id})
    session = db.get(DriverDeviceSession, target.id)
    if session:
        db.delete(session)
    driver_id = None
    link = db.scalar(select(DriverAccount).where(DriverAccount.user_id == target.id))
    if link:
        driver = db.get(Driver, link.driver_id)
        if driver:
            driver_id = driver.id
            driver.full_name, driver.phone, driver.status = rules.DELETED_DRIVER_NAME, '', 'archived'
            meta = db.get(DriverMetadata, driver.id)
            if meta:
                meta.id_number = ''
            for statement in ('DELETE FROM driver_photos WHERE driver_id=:d', 'DELETE FROM push_devices WHERE driver_id=:d'):
                db.execute(text(statement), {'d': driver.id})
    return {'driver_id': driver_id}


@app.post('/api/v1/account-deletion-requests/{request_id}/complete')
def complete_deletion_request(request_id: int, payload: HandleIn, request: Request, background: BackgroundTasks,
                              db: Session = Depends(get_db), user: User = Depends(current_user)):
    row, target = _claim(db, user, request_id)
    old_email = target.email if target is not None else ''
    done = anonymise(db, target) if target is not None else {'driver_id': None}
    db.execute(text("""UPDATE account_deletion_requests SET status='completed', handled_at=now(), handled_by=:h, note=:n,
        contact='' WHERE id=:i"""), {'h': user.id, 'n': rules.clean_text(payload.note, rules.NOTE_MAX), 'i': request_id})
    audit(db, 'account.deletion_completed', actor=user, request=request, target_type='user' if target is not None else None,
          target_id=target.id if target is not None else None, company_id=row['company_id'],
          detail={'request_id': request_id, 'source': row['source'], 'driver_id': done['driver_id']})
    db.commit()
    if old_email:
        background.add_task(_mail_quietly, old_email, 'Nuqati: your account was deleted | تم حذف حسابك',
                            'Your Nuqati account was deleted as you asked. Your name and contact details were removed; trip records '
                            'your company must keep no longer carry your name. This is the last email you will receive from us.\n\n'
                            'تم حذف حسابك في نقاطي كما طلبت. أُزيل اسمك وبيانات التواصل، ولم تعد سجلات الرحلات التي تحتفظ بها شركتك '
                            'تحمل اسمك. هذه آخر رسالة تصلك منا.')
    return {'status': 'completed', 'request_id': request_id, 'driver_id': done['driver_id']}


@app.post('/api/v1/account-deletion-requests/{request_id}/decline')
def decline_deletion_request(request_id: int, payload: HandleIn, request: Request, background: BackgroundTasks,
                             db: Session = Depends(get_db), user: User = Depends(current_user)):
    note = rules.clean_text(payload.note, rules.NOTE_MAX)
    if len(note) < 3:
        raise HTTPException(422, 'Write the reason: the person is told')
    row, target = _claim(db, user, request_id)
    db.execute(text("""UPDATE account_deletion_requests SET status='declined', handled_at=now(), handled_by=:h, note=:n WHERE id=:i"""),
               {'h': user.id, 'n': note, 'i': request_id})
    audit(db, 'account.deletion_declined', actor=user, request=request, target_type='user' if target is not None else None,
          target_id=target.id if target is not None else None, company_id=row['company_id'], detail={'request_id': request_id})
    db.commit()
    if target is not None:
        background.add_task(_mail_quietly, target.email, 'Nuqati: your request to delete your account | طلب حذف حسابك',
                            f'Your company did not complete your request to delete your Nuqati account. Their reason: {note}\n'
                            'Contact your company administrator if you have questions.\n\n'
                            f'لم تُتم شركتك طلب حذف حسابك في نقاطي. السبب: {note}\nتواصل مع مسؤول شركتك لأي استفسار.')
    return {'status': 'declined', 'request_id': request_id}


@app.get('/api/v1/account/export')
def export_my_data(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A copy of one's own data as a JSON file. Throttled (it reads a year of trips) and recorded."""
    enforce_auth_limit(db, request, 'account-export', f'user:{user.id}')
    now = datetime.now(timezone.utc)
    company = db.get(Company, user.company_id) if user.company_id else None
    account = {'id': user.id, 'full_name': user.full_name, 'role': user.role, 'company': company.name if company else None,
               'email': '' if user.email.endswith('@login.nuqati.invalid') else user.email, 'active': user.is_active}
    driver_view, trips = None, []
    link = db.scalar(select(DriverAccount).where(DriverAccount.user_id == user.id))
    driver = db.get(Driver, link.driver_id) if link else None
    if driver:
        meta = db.get(DriverMetadata, driver.id)
        driver_view = {'id': driver.id, 'full_name': driver.full_name, 'phone': driver.phone, 'status': driver.status,
                       'kind': getattr(driver, 'kind', 'driver'), 'iqama_or_id': meta.id_number if meta else None,
                       'site': meta.site_name if meta else None}
        rows = db.execute(text("""SELECT t.id, t.started_at, t.ended_at, t.distance_km, t.status, v.plate_number,
                (SELECT count(*) FROM driving_events e WHERE e.trip_id = t.id) AS events
            FROM trips t LEFT JOIN vehicles v ON v.id = t.vehicle_id
            WHERE t.driver_id = :d AND t.started_at > :since ORDER BY t.started_at DESC LIMIT 5000"""),
            {'d': driver.id, 'since': now - timedelta(days=rules.EXPORT_TRIP_DAYS)}).mappings().all()
        trips = [{'id': r['id'], 'started_at': r['started_at'].isoformat() if r['started_at'] else None,
                  'ended_at': r['ended_at'].isoformat() if r['ended_at'] else None, 'distance_km': round(float(r['distance_km'] or 0), 2),
                  'status': r['status'], 'vehicle': r['plate_number'], 'safety_events': int(r['events'])} for r in rows]
    sign_ins = [{'at': r['created_at'].isoformat(), 'action': r['action'], 'outcome': r['outcome'], 'ip': r['ip']}
                for r in db.execute(text("""SELECT created_at, action, outcome, ip FROM security_audit
                    WHERE actor_user_id = :u AND action IN ('auth.login', 'auth.driver_login', 'auth.logout', 'auth.driver_logout')
                    AND created_at > :since ORDER BY created_at DESC LIMIT 1000"""),
                    {'u': user.id, 'since': now - timedelta(days=rules.EXPORT_SIGN_IN_DAYS)}).mappings().all()]
    requests_ = [_request_view(r) for r in db.execute(text("""SELECT id, source, reason, status, requested_at
        FROM account_deletion_requests WHERE user_id = :u ORDER BY id DESC LIMIT 50"""), {'u': user.id}).mappings().all()]
    audit(db, 'account.data_exported', actor=user, request=request, detail={'trips': len(trips)})
    db.commit()
    document = rules.export_document(generated_at=now.isoformat(), account=account, driver=driver_view, trips=trips,
                                     sign_ins=sign_ins, deletion_requests=requests_)
    return Response(json.dumps(document, ensure_ascii=False, indent=2), media_type='application/json',
                    headers={'Content-Disposition': f'attachment; filename="nuqati-my-data-{now:%Y%m%d}.json"',
                             'Cache-Control': 'no-store'})
