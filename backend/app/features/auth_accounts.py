"""Dashboard and driver authentication: login, password reset, e-mail change, name, driver phone/Iqama login, refresh, logout, device sessions.

Security notices (app/account_notices.py) are sent after the reply: password changed, sign-in email changed (to the old address)
and a dashboard sign-in from an address the account has not used in 90 days."""

import base64
import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import account_notices, dashboard_password, driver_password, mfa, mfa_db, root_account
from ..api_app import app
from ..audit import audit, audit_commit, client_ip
from ..auth import limited, tenant
from ..auth import (
    KEEP_COOKIE,
    UPLOAD_PASS_SECONDS,
    allow,
    clear_keep_cookie,
    current_user,
    decode_keep,
    encode_token,
    encode_upload_pass,
    hash_password,
    refresh_driver_session,
    scope,
    set_keep_cookie,
    verify_password,
)
from ..auth_limits import clear_sign_in_blocks, enforce_auth_limit, verify_or_dummy
from ..db import engine, get_db
from ..models import AppSetting, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, User

class LoginIn(BaseModel):
    email: str
    password: str
    remember: bool = False   # "Keep me signed in" (auth.set_keep_cookie)
class UserIn(BaseModel):
    email: str
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=128)
    role: str
    company_id: int | None = None

def user_view(u):
    by=getattr(u,'impersonator',None)
    return {'id':u.id,'email':u.email,'full_name':u.full_name,'role':u.role,'company_id':u.company_id,'is_active':u.is_active,
            'is_root':bool(getattr(u,'is_root',False)),
            # set while a Super Admin is signed in as this user (app/impersonation.py): the dashboard shows it on every page
            'impersonated_by':{'id':by.id,'full_name':by.full_name} if by is not None else None,
            # a custom role (app/access_control.py): the level of each page for this user, or None when he holds no custom role
            'custom_role_id':getattr(u,'custom_role_id',None),'custom_role_name':getattr(u,'custom_role_name','') or None,
            'permissions':getattr(u,'permissions',None),
            # an administrator chose the password: the dashboard asks for a new one before anything else, the driver app at sign-in
            'must_change_password':bool(getattr(u,'must_change_password',False))}

def note_new_sign_in(db:Session,user:User,request:Request,background:BackgroundTasks|None):
    """Before the sign-in is written to the audit trail: when this account has signed in before, but never from this address
    in the last 90 days, the owner gets a "new sign-in" notice after the reply (app/account_notices.py). Never fails a sign-in."""
    if background is None or not account_notices.sign_in_alerts_on() or not account_notices.is_mailbox(user.email): return
    try:
        ip=client_ip(request)
        # a savepoint, so that a failed read cannot undo what the caller has not committed yet (the second step's replay guard)
        conn=db.connection()
        with conn.begin_nested():
            row=conn.execute(text("""SELECT count(*) AS earlier, count(*) FILTER (WHERE ip IS NOT DISTINCT FROM :ip) AS here
                FROM security_audit WHERE actor_user_id=:uid AND action='auth.login' AND outcome='ok'
                AND created_at > now() - make_interval(days => :days)"""),
                {'uid':user.id,'ip':ip,'days':account_notices.NEW_SIGN_IN_DAYS}).mappings().one()
        if account_notices.is_new_sign_in(int(row['earlier']),int(row['here'])):
            background.add_task(account_notices.send_quietly,user.email,
                                account_notices.new_sign_in(ip,request.headers.get('user-agent')))
    except Exception:  # noqa: BLE001 - a notice never blocks a sign-in
        return

@app.post('/api/v1/auth/login')
def login(payload:LoginIn, request:Request, response:Response, background:BackgroundTasks, db:Session=Depends(get_db)):
    email=payload.email.strip().lower()
    enforce_auth_limit(db,request,'dashboard-login',email)
    user=db.scalar(select(User).where(User.email==email))
    if not verify_or_dummy(payload.password,user.password_hash if user and user.is_active else None):
        audit_commit(db,'auth.login',outcome='failed',actor=user,request=request,detail={'known_account':user is not None})
        raise HTTPException(401,'Invalid credentials')
    if user.role=='driver':
        audit_commit(db,'auth.login',outcome='denied',actor=user,request=request,detail={'reason':'driver_account'})
        raise HTTPException(403,'Drivers must sign in through the driver app')
    # Two-step sign-in (app/mfa.py): without NUQATI_MFA_KEY and without an enrolled account this is the old behaviour.
    step=mfa_db.login_step(db,user)
    if step=='code':
        audit_commit(db,'auth.login',outcome='pending',actor=user,request=request,detail={'second_step':'required'})
        return {'mfa_required':True,'mfa_token':mfa.encode_step_token(user,'mfa'),'token_type':'mfa','expires_in':mfa.CHALLENGE_MINUTES*60}
    if step=='setup':
        audit_commit(db,'auth.login',outcome='pending',actor=user,request=request,detail={'second_step':'setup'})
        return {'mfa_setup_required':True,'mfa_token':mfa.encode_step_token(user,'mfa_setup'),'token_type':'mfa','expires_in':mfa.SETUP_MINUTES*60}
    note_new_sign_in(db,user,request,background)
    audit_commit(db,'auth.login',actor=user,request=request,detail={'keep_signed_in':payload.remember} if payload.remember else None)
    if payload.remember: set_keep_cookie(response,user)
    else: clear_keep_cookie(response)   # unticked: an older cookie on this browser stops too
    return {'access_token':encode_token(user),'token_type':'bearer','user':user_view(user)}

class DriverPhoneLogin(BaseModel):
    phone: str = Field(min_length=8,max_length=40)
    password: str
    company_id: int | None = Field(default=None,ge=1)
    device_id: str = Field(min_length=20,max_length=128,pattern=r'^[A-Za-z0-9_-]+$')

def normalize_phone(value:str)->str:
    p=''.join(c for c in value if c.isdigit() or c=='+')
    if p.startswith('00'):p='+'+p[2:]
    if p.startswith('05') and len(p)==10:p='+966'+p[1:]
    if p.startswith('966') and len(p)==12:p='+'+p
    return p

# Dashboard account recovery and self-service profile changes.
# All tokens are random, single-use and stored as SHA-256 digests only.

def _dashboard_account(u:User):
    if u.role=='driver' or u.email.endswith('@login.nuqati.invalid'):
        raise HTTPException(403,'Dashboard account required')

def _send_account_mail(to_address:str,subject:str,body:str):
    try:
        account_notices.deliver(to_address,subject,body)
    except account_notices.DeliveryError as exc:
        raise HTTPException(503 if not exc.configured else 502,str(exc)) from exc

def _account_origin():
    origin=os.environ.get('NUQATI_PUBLIC_ORIGIN','').rstrip('/')
    if not origin.startswith('https://'):
        raise HTTPException(503,'Secure public dashboard URL is not configured')
    return origin

def _create_account_token(db:Session,user_id:int,purpose:str,new_email:str|None=None,minutes:int=30):
    raw=secrets.token_urlsafe(40)
    now=datetime.now(timezone.utc)
    db.execute(text("""UPDATE dashboard_account_tokens SET used_at=:now
        WHERE user_id=:uid AND purpose=:purpose AND used_at IS NULL"""),
        {'now':now,'uid':user_id,'purpose':purpose})
    db.execute(text("""INSERT INTO dashboard_account_tokens
        (user_id,purpose,token_hash,new_email,expires_at) VALUES (:uid,:purpose,:hash,:email,:expires)"""),
        {'uid':user_id,'purpose':purpose,'hash':hashlib.sha256(raw.encode()).hexdigest(),
         'email':new_email,'expires':now+timedelta(minutes=minutes)})
    return raw

class PasswordResetRequest(BaseModel):
    email:str=Field(min_length=3,max_length=255)

@app.post('/api/v1/auth/password-reset/request')
def request_dashboard_password_reset(payload:PasswordResetRequest,request:Request,db:Session=Depends(get_db)):
    enforce_auth_limit(db,request,'password-reset-request',payload.email)
    generic={'message':'If an eligible account exists, a reset link will be emailed.'}
    email=payload.email.strip().lower()
    user=db.scalar(select(User).where(User.email==email,User.is_active==True,User.role!='driver'))
    if not user:return generic
    latest=db.execute(text("""SELECT created_at FROM dashboard_account_tokens
      WHERE user_id=:uid AND purpose='password_reset' ORDER BY id DESC LIMIT 1"""),{'uid':user.id}).scalar()
    if latest:
        if latest.tzinfo is None:latest=latest.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc)-latest<timedelta(minutes=2):return generic
    origin=_account_origin()
    try:
        token=_create_account_token(db,user.id,'password_reset')
        from urllib.parse import quote
        url=origin+'/?reset='+quote(token)
        _send_account_mail(user.email,'Nuqati password reset | إعادة تعيين كلمة المرور',
            'A password reset was requested for your Nuqati dashboard account.\n'
            'Use this one-time link within 30 minutes: '+url+'\n\n'
            'If you did not request it, ignore this email.\n\n'
            'طلب إعادة تعيين كلمة مرور نقاطي. الرابط صالح لمدة 30 دقيقة: '+url)
        audit(db,'auth.password_reset_requested',actor=user,request=request)
        db.commit()
    except HTTPException:
        db.rollback()
        # Do not reveal account existence or mail delivery status to unauthenticated visitors.
    return generic

class PasswordResetConfirm(BaseModel):
    token:str=Field(min_length=30,max_length=200)
    new_password:str=Field(min_length=12,max_length=128)

@app.post('/api/v1/auth/password-reset/confirm')
def confirm_dashboard_password_reset(payload:PasswordResetConfirm,request:Request,background:BackgroundTasks,db:Session=Depends(get_db)):
    enforce_auth_limit(db,request,'password-reset-confirm',hashlib.sha256(payload.token.encode()).hexdigest())
    now=datetime.now(timezone.utc)
    token_hash=hashlib.sha256(payload.token.encode()).hexdigest()
    row=db.execute(text("""SELECT id,user_id,expires_at,used_at FROM dashboard_account_tokens
      WHERE token_hash=:hash AND purpose='password_reset' FOR UPDATE"""),{'hash':token_hash}).mappings().first()
    if not row or row['used_at'] or (row['expires_at'].replace(tzinfo=timezone.utc) if row['expires_at'].tzinfo is None else row['expires_at'])<=now:
        raise HTTPException(400,'Invalid or expired reset link')
    user=db.get(User,row['user_id'])
    if not user or not user.is_active or user.role=='driver':raise HTTPException(400,'Invalid or expired reset link')
    weak=dashboard_password.problem(payload.new_password,user.email)
    if weak:raise HTTPException(422,weak)
    user.password_hash=hash_password(payload.new_password)
    user.must_change_password=False   # the person chose it
    db.execute(text('UPDATE users SET auth_version=auth_version+1 WHERE id=:id'),{'id':user.id})
    db.execute(text('UPDATE dashboard_account_tokens SET used_at=:now WHERE user_id=:uid AND used_at IS NULL'),{'now':now,'uid':user.id})
    audit(db,'auth.password_reset_completed',actor=user,request=request)
    db.commit()
    background.add_task(account_notices.send_quietly,user.email,account_notices.password_changed(now,by_reset=True))
    return {'status':'password_changed'}

class ChangePasswordIn(BaseModel):
    current_password:str
    new_password:str=Field(min_length=12,max_length=128)

@app.post('/api/v1/account/password')
def change_dashboard_password(payload:ChangePasswordIn,request:Request,background:BackgroundTasks,db:Session=Depends(get_db),user:User=Depends(current_user)):
    _dashboard_account(user)
    enforce_auth_limit(db,request,'dashboard-password-change',f'user:{user.id}')
    if not verify_password(payload.current_password,user.password_hash):raise HTTPException(400,'Current password is incorrect')
    if verify_password(payload.new_password,user.password_hash):raise HTTPException(400,'Choose a different password')
    weak=dashboard_password.problem(payload.new_password,user.email)
    if weak:raise HTTPException(422,weak)
    user.password_hash=hash_password(payload.new_password)
    user.must_change_password=False   # the person chose it
    now=datetime.now(timezone.utc)
    db.execute(text('UPDATE users SET auth_version=auth_version+1 WHERE id=:id'),{'id':user.id})
    db.execute(text('UPDATE dashboard_account_tokens SET used_at=:now WHERE user_id=:uid AND used_at IS NULL'),{'now':now,'uid':user.id})
    audit(db,'account.password_changed',actor=user,request=request)
    db.commit()
    background.add_task(account_notices.send_quietly,user.email,account_notices.password_changed(now))
    return {'status':'password_changed','sign_in_again':True}

class EmailChangeRequest(BaseModel):
    current_password:str
    new_email:str=Field(min_length=3,max_length=255)

@app.post('/api/v1/account/email/request')
def request_dashboard_email_change(payload:EmailChangeRequest,db:Session=Depends(get_db),user:User=Depends(current_user)):
    _dashboard_account(user)
    if not verify_password(payload.current_password,user.password_hash):raise HTTPException(400,'Current password is incorrect')
    target=payload.new_email.strip().lower()
    if '@' not in target or target.startswith('@') or target.endswith('@') or ' ' in target:
        raise HTTPException(422,'Enter a valid email address')
    if target==user.email:raise HTTPException(400,'Email is unchanged')
    if db.scalar(select(User).where(User.email==target)):raise HTTPException(409,'Email already in use')
    now=datetime.now(timezone.utc)
    latest=db.execute(text("""SELECT created_at FROM dashboard_account_tokens
      WHERE user_id=:uid AND purpose='email_change' ORDER BY id DESC LIMIT 1"""),{'uid':user.id}).scalar()
    if latest:
        if latest.tzinfo is None:latest=latest.replace(tzinfo=timezone.utc)
        if now-latest<timedelta(minutes=2):raise HTTPException(429,'Please wait before requesting another email change')
    origin=_account_origin()
    token=_create_account_token(db,user.id,'email_change',target)
    from urllib.parse import quote
    url=origin+'/?confirm_email='+quote(token)
    try:
        _send_account_mail(target,'Verify your new Nuqati email | تأكيد البريد الجديد',
            'Please confirm this email address for your Nuqati account within 30 minutes: '+url+'\n'
            'If you did not request this, ignore this email.\n\n'
            'يرجى تأكيد بريد حساب نقاطي الجديد خلال 30 دقيقة: '+url)
    except HTTPException:
        db.rollback();raise
    audit(db,'account.email_change_requested',actor=user)
    db.commit()
    return {'status':'confirmation_sent'}

class EmailChangeConfirm(BaseModel):
    token:str=Field(min_length=30,max_length=200)

@app.post('/api/v1/auth/email-change/confirm')
def confirm_dashboard_email_change(payload:EmailChangeConfirm,request:Request,background:BackgroundTasks,db:Session=Depends(get_db)):
    enforce_auth_limit(db,request,'email-change-confirm',hashlib.sha256(payload.token.encode()).hexdigest())
    now=datetime.now(timezone.utc)
    row=db.execute(text("""SELECT id,user_id,new_email,expires_at,used_at FROM dashboard_account_tokens
      WHERE token_hash=:hash AND purpose='email_change' FOR UPDATE"""),
      {'hash':hashlib.sha256(payload.token.encode()).hexdigest()}).mappings().first()
    if not row or row['used_at'] or (row['expires_at'].replace(tzinfo=timezone.utc) if row['expires_at'].tzinfo is None else row['expires_at'])<=now:
        raise HTTPException(400,'Invalid or expired confirmation link')
    user=db.get(User,row['user_id'])
    if not user or not user.is_active or user.role=='driver':raise HTTPException(400,'Invalid confirmation link')
    if db.scalar(select(User).where(User.email==row['new_email'])):raise HTTPException(409,'Email already in use')
    old_email=user.email
    user.email=row['new_email']
    db.execute(text('UPDATE users SET auth_version=auth_version+1 WHERE id=:id'),{'id':user.id})
    db.execute(text('UPDATE dashboard_account_tokens SET used_at=:now WHERE user_id=:uid AND used_at IS NULL'),{'now':now,'uid':user.id})
    audit(db,'account.email_changed',actor=user,request=request)
    db.commit()
    # the old address hears of it: if someone else made the change, the owner still learns (as the large account services do)
    background.add_task(account_notices.send_quietly,old_email,account_notices.email_changed(row['new_email'],now))
    return {'status':'email_changed','sign_in_again':True}

class ProfileIn(BaseModel):
    full_name:str=Field(min_length=2,max_length=160)

@app.patch('/api/v1/account/profile')
def update_own_profile(payload:ProfileIn,request:Request,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """A dashboard account changes the name it is shown by. A driver's or passenger's name is part of the company's driver
    record and is changed by the company (Drivers page), as in other fleet apps."""
    _dashboard_account(user)
    name=' '.join(payload.full_name.split())
    if len(name)<2:raise HTTPException(422,'Enter your name')
    if name!=user.full_name:
        before=user.full_name
        user.full_name=name
        audit(db,'account.profile_changed',actor=user,request=request,detail={'field':'full_name','before':before,'after':name})
        db.commit()
    return user_view(user)

@app.post('/api/v1/auth/logout')
def dashboard_logout(request:Request,response:Response,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """Ends every dashboard session of this user: tokens issued before now stop working. Drivers use /auth/driver-logout."""
    _dashboard_account(user)
    db.execute(text('UPDATE users SET auth_version=auth_version+1 WHERE id=:id'),{'id':user.id})
    audit(db,'auth.logout',actor=user,request=request)
    db.commit()
    clear_keep_cookie(response)
    return {'status':'logged_out'}

@app.post('/api/v1/auth/web/refresh')
def dashboard_keep_signed_in(request:Request,response:Response,db:Session=Depends(get_db)):
    """Opens the dashboard without a password while "Keep me signed in" lasts: a new access token and a renewed cookie."""
    if request.headers.get('x-nuqati-web')!='1': raise HTTPException(403,'Dashboard only')   # a plain cross-site form cannot set it
    try:
        user,until=decode_keep(request.cookies.get(KEEP_COOKIE),db)
    except HTTPException:
        ended=JSONResponse({'detail':'Sign in again'},status_code=401)
        clear_keep_cookie(ended)   # an expired or revoked cookie is removed from the browser
        return ended
    set_keep_cookie(response,user,until)
    return {'access_token':encode_token(user),'token_type':'bearer','user':user_view(user)}

# Driver device reservation is serialized by locking the user row. A second
# phone cannot race a concurrent login, even with multiple API workers.
# No lease timeout: a device remains reserved until an authenticated online
# logout or an administrator explicitly releases the lost device.
def reserve_driver_device(db:Session, user:User, device_id:str) -> str:
    db.execute(select(User.id).where(User.id==user.id).with_for_update()).one()
    existing=db.get(DriverDeviceSession,user.id)
    if existing and not secrets.compare_digest(existing.device_id,device_id):
        raise HTTPException(409,'DRIVER_ALREADY_LOGGED_IN_ON_ANOTHER_DEVICE')
    if existing:
        existing.last_login_at=datetime.now(timezone.utc)
        sid=existing.session_id
    else:
        sid=secrets.token_hex(32)
        db.add(DriverDeviceSession(user_id=user.id,device_id=device_id,session_id=sid))
    db.commit()
    return sid

def end_sessions(db:Session, user_id:int) -> bool:
    """Ends every sign-in of an account when an administrator takes its access away (deactivated, a driver made inactive or
    archived, a driver's sign-in Iqama changed): access, refresh and upload tokens and the dashboard's "Keep me signed in" cookie stop
    working (auth_version), and a driver's phone reservation is removed. So turning the account on again later does not bring an
    old session back: the person signs in again. Returns whether a phone was signed in. The caller audits and commits."""
    db.execute(text('UPDATE users SET auth_version=auth_version+1 WHERE id=:id'),{'id':user_id})
    reserved=db.get(DriverDeviceSession,user_id)
    if reserved: db.delete(reserved)
    return reserved is not None

def driver_login_user_id(db:Session, driver_id:int) -> int | None:
    """The login account linked to a driver record, if any."""
    return db.scalar(select(DriverAccount.user_id).where(DriverAccount.driver_id==driver_id))

@app.post('/api/v1/auth/driver-phone-login')
def driver_phone_login(payload:DriverPhoneLogin,request:Request,db:Session=Depends(get_db)):
    phone=normalize_phone(payload.phone)
    enforce_auth_limit(db,request,'driver-phone',phone)
    digits=''.join(ch for ch in phone if ch.isdigit())
    variants={digits}
    if digits.startswith('966') and len(digits)==12:
        variants.update({'0'+digits[3:],digits[3:],'00'+digits})
    # DB-side normalization also matches pre-existing formatted phone numbers.
    normalized=func.regexp_replace(Driver.phone,'[^0-9]','','g')
    q=(select(Driver,User).join(DriverAccount,DriverAccount.driver_id==Driver.id)
       .join(User,User.id==DriverAccount.user_id)
       .where(User.role=='driver',User.is_active==True,Driver.status=='active',
              normalized.in_(variants)))
    if payload.company_id is not None: q=q.where(Driver.company_id==payload.company_id)
    candidates=db.execute(q.limit(25)).all()
    matches=[u for d,u in candidates if verify_password(payload.password,u.password_hash)]
    if not candidates: verify_or_dummy(payload.password,None)
    if not matches:
        # filed under the account when only one matches, as a dashboard's failed sign-in is: "Unlock sign-in" finds its address here
        audit_commit(db,'auth.driver_login',outcome='failed',actor=candidates[0][1] if len(candidates)==1 else None,request=request,
                     detail={'method':'phone','known_account':bool(candidates)})
        raise HTTPException(401,'Invalid phone or password')
    if len(matches)!=1:
        raise HTTPException(409,'Multiple driver accounts match. Provide your company ID to sign in.')
    u=matches[0]
    try: sid=reserve_driver_device(db,u,payload.device_id)
    except HTTPException as exc:
        audit_commit(db,'auth.driver_login',outcome='denied',actor=u,request=request,detail={'reason':str(exc.detail)})
        raise
    audit_commit(db,'auth.driver_login',actor=u,request=request)
    return {'access_token':encode_token(u,session_id=sid),'refresh_token':encode_token(u,refresh=True,session_id=sid),'token_type':'bearer','user':user_view(u)}

class DriverIqamaLogin(BaseModel):
    iqama: str = Field(min_length=10, max_length=10)
    password: str
    company_id: int | None = Field(default=None,ge=1)
    device_id: str = Field(min_length=20,max_length=128,pattern=r'^[A-Za-z0-9_-]+$')

@app.post('/api/v1/auth/driver-iqama-login')
def driver_iqama_login(payload:DriverIqamaLogin,request:Request,db:Session=Depends(get_db)):
    iqama=payload.iqama.strip()
    if not (len(iqama)==10 and iqama.isascii() and iqama.isdigit()): raise HTTPException(422,'Enter a 10-digit Iqama / ID number')
    enforce_auth_limit(db,request,'driver-iqama',iqama)
    q=(select(Driver,User).join(DriverMetadata,DriverMetadata.driver_id==Driver.id)
       .join(DriverAccount,DriverAccount.driver_id==Driver.id).join(User,User.id==DriverAccount.user_id)
       .where(DriverMetadata.id_number==iqama,Driver.status=='active',
              User.role=='driver',User.is_active==True))
    if payload.company_id is not None: q=q.where(Driver.company_id==payload.company_id)
    candidates=db.execute(q.limit(25)).all()
    matches=[u for d,u in candidates if verify_password(payload.password,u.password_hash)]
    if not candidates: verify_or_dummy(payload.password,None)
    if not matches:
        # filed under the account when only one matches, as a dashboard's failed sign-in is: "Unlock sign-in" finds its address here
        audit_commit(db,'auth.driver_login',outcome='failed',actor=candidates[0][1] if len(candidates)==1 else None,request=request,
                     detail={'method':'iqama','known_account':bool(candidates)})
        raise HTTPException(401,'Invalid Iqama or password')
    if len(matches)!=1: raise HTTPException(409,'Multiple driver accounts match. Provide your company ID to sign in.')
    u=matches[0]
    try: sid=reserve_driver_device(db,u,payload.device_id)
    except HTTPException as exc:
        audit_commit(db,'auth.driver_login',outcome='denied',actor=u,request=request,detail={'reason':str(exc.detail)})
        raise
    audit_commit(db,'auth.driver_login',actor=u,request=request)
    return {'access_token':encode_token(u,session_id=sid),'refresh_token':encode_token(u,refresh=True,session_id=sid),'token_type':'bearer','user':user_view(u)}

class DriverRefreshRequest(BaseModel):
    refresh_token: str

@app.post('/api/v1/auth/driver-refresh')
def driver_refresh(payload:DriverRefreshRequest, db:Session=Depends(get_db)):
    user,sid=refresh_driver_session(payload.refresh_token,db)
    return {'access_token':encode_token(user,session_id=sid),'refresh_token':encode_token(user,refresh=True,session_id=sid),'token_type':'bearer'}

class DriverLogoutRequest(BaseModel):
    # The phone still has trips to upload: it gets an upload pass (auth.encode_upload_pass) so they go on uploading after sign-out.
    keep_uploading: bool = False

@app.post('/api/v1/auth/driver-logout')
def driver_online_logout(request:Request,payload:DriverLogoutRequest | None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'driver')
    # The server revokes both access and refresh tokens before the client
    # deletes its credentials. No offline logout can release this reservation.
    db.execute(select(User.id).where(User.id==user.id).with_for_update()).one()
    locked=db.get(DriverDeviceSession,user.id)
    if not locked: raise HTTPException(401,'Driver session already revoked')
    # Recheck the exact signed session AFTER taking the user row lock. Without
    # this, a logout racing an administrator's release/new phone login could
    # accidentally delete the newly authorized phone's session.
    try:
        bearer=request.headers.get('authorization','').split(' ',1)[1]
        body=bearer.split('.',1)[0]
        submitted=json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4))).get('sid')
    except (IndexError,ValueError,TypeError,AttributeError):
        raise HTTPException(401,'Invalid driver session')
    if not submitted or not secrets.compare_digest(locked.session_id,str(submitted)):
        raise HTTPException(401,'Driver session changed; login again')
    link=db.scalar(select(DriverAccount).where(DriverAccount.user_id==user.id))
    driver=db.get(Driver,link.driver_id) if link else None
    if driver:
        # Audit the actual server-side logout, not an offline queued intention.
        db.execute(text('INSERT INTO mobile_lifecycle_audit(event_id,company_id,driver_id,event_type,occurred_at) VALUES (:i,:c,:d,\'logout\',:a)'),
                   {'i':'logout_'+secrets.token_hex(20),'c':driver.company_id,'d':driver.id,'a':datetime.now(timezone.utc)})
    audit(db,'auth.driver_logout',actor=user,request=request)
    upload=payload is not None and payload.keep_uploading
    if upload:
        audit(db,'auth.driver_upload_pass_issued',actor=user,request=request)
    db.delete(locked)
    db.commit()
    if upload:
        return {'status':'logged_out','upload_token':encode_upload_pass(user),'upload_token_expires_in':UPLOAD_PASS_SECONDS}
    return {'status':'logged_out'}

@app.post('/api/v1/drivers/{driver_id}/release-device-session')
def admin_release_driver_device(driver_id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin')
    driver=db.get(Driver,driver_id)
    if not driver: raise HTTPException(404,'Driver not found')
    scope(user,driver.company_id)
    link=db.scalar(select(DriverAccount).where(DriverAccount.driver_id==driver_id))
    if not link: raise HTTPException(404,'Driver login not linked')
    db.execute(select(User.id).where(User.id==link.user_id).with_for_update()).one()
    locked=db.get(DriverDeviceSession,link.user_id)
    if locked: db.delete(locked)
    audit(db,'driver.device_release',actor=user,target_type='driver',target_id=driver_id,company_id=driver.company_id,detail={'had_session':locked is not None})
    db.commit()
    return {'status':'released','driver_id':driver_id,'had_session':locked is not None}

def _admin_driver_link(db:Session,user:User,driver_id:int):
    """The driver and the login linked to it, for an administrator of the same company (or a super admin)."""
    allow(user,'super_admin','company_admin')
    driver=db.get(Driver,driver_id)
    if not driver: raise HTTPException(404,'Driver not found')
    scope(user,driver.company_id)
    link=db.scalar(select(DriverAccount).where(DriverAccount.driver_id==driver_id))
    return driver,link

@app.get('/api/v1/drivers/{driver_id}/device-session')
def admin_driver_device_session(driver_id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """Whether a phone currently holds the driver's sign-in. Shows when it was taken, never the device or session identifiers."""
    driver,link=_admin_driver_link(db,user,driver_id)
    if not link: return {'driver_id':driver.id,'linked':False,'active':False,'since':None,'last_login_at':None}
    row=db.get(DriverDeviceSession,link.user_id)
    return {'driver_id':driver.id,'linked':True,'active':row is not None,
            'since':row.created_at.isoformat() if row and row.created_at else None,
            'last_login_at':row.last_login_at.isoformat() if row and row.last_login_at else None}

# No look-alike characters (0/O, 1/l/I), no symbols: an administrator reads this out or sends it, the driver types it on a phone.
_TEMPORARY_PASSWORD_ALPHABET='ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'

def _temporary_password()->str:
    return '-'.join(''.join(secrets.choice(_TEMPORARY_PASSWORD_ALPHABET) for _ in range(4)) for _ in range(3))

class DriverPasswordResetIn(BaseModel):
    new_password:str|None=Field(default=None,min_length=8,max_length=128)
    release_device:bool=False

@app.post('/api/v1/drivers/{driver_id}/reset-password')
def admin_reset_driver_password(driver_id:int,payload:DriverPasswordResetIn,request:Request,response:Response,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """Sets a new password for a driver who forgot it. Without `new_password` the server makes a temporary one and returns it once.

    Every token the driver holds stops working (`auth_version`). `release_device` also frees the phone reservation,
    for the lost-phone case. The password itself is never written to the audit trail or the logs.
    """
    driver,link=_admin_driver_link(db,user,driver_id)
    if not link: raise HTTPException(404,'Driver login not linked')
    db.execute(select(User.id).where(User.id==link.user_id).with_for_update()).one()
    account=db.get(User,link.user_id)
    if not account or account.role!='driver': raise HTTPException(404,'Driver login not linked')
    generated=payload.new_password is None
    if not generated and driver_password.problem(payload.new_password): raise HTTPException(422,driver_password.MESSAGE)
    new_password=payload.new_password or _temporary_password()
    account.password_hash=hash_password(new_password)
    account.must_change_password=True   # an administrator chose it: the app asks the driver for their own at the next sign-in
    db.execute(text('UPDATE users SET auth_version=auth_version+1 WHERE id=:id'),{'id':account.id})
    released=False
    if payload.release_device:
        reserved=db.get(DriverDeviceSession,account.id)
        if reserved: db.delete(reserved); released=True
    audit(db,'driver.password_reset',actor=user,target_type='driver',target_id=driver_id,company_id=driver.company_id,
          request=request,detail={'generated':generated,'released_device':released})
    db.commit()
    response.headers['Cache-Control']='no-store'
    result={'status':'password_reset','driver_id':driver_id,'released_device':released}
    if generated: result['temporary_password']=new_password
    return result

class DriverChangePasswordIn(BaseModel):
    current_password:str=Field(min_length=1,max_length=128)
    new_password:str=Field(min_length=8,max_length=128)

@app.post('/api/v1/mobile/change-password')
def driver_change_password(payload:DriverChangePasswordIn,request:Request,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """A driver changes their own password in the app (the temporary one an administrator handed out, or any time).

    The single device session stays valid: a driver has only one phone, and signing it out here would only lock the driver out.
    """
    allow(user,'driver')
    enforce_auth_limit(db,request,'driver-password',str(user.id))
    if not verify_password(payload.current_password,user.password_hash): raise HTTPException(400,'Current password is incorrect')
    if verify_password(payload.new_password,user.password_hash): raise HTTPException(400,'Choose a different password')
    if driver_password.problem(payload.new_password): raise HTTPException(422,driver_password.MESSAGE)
    user.password_hash=hash_password(payload.new_password)
    user.must_change_password=False   # the driver chose it
    audit(db,'account.password_changed',actor=user,request=request,detail={'by':'driver'})
    db.commit()
    return {'status':'password_changed'}

@app.post('/api/v1/mobile/login-ack')
def driver_login_ack(db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'driver')
    link=db.scalar(select(DriverAccount).where(DriverAccount.user_id==user.id))
    if not link: raise HTTPException(403,'Driver account not linked')
    d=db.get(Driver,link.driver_id)
    if not d or d.status!='active': raise HTTPException(403,'Driver inactive')
    timestamp=datetime.now(timezone.utc).isoformat()
    key=f'driver_login_ack:{d.id}'
    entry=db.get(AppSetting,key)
    if entry: entry.value=timestamp
    else: db.add(AppSetting(key=key,value=timestamp))
    db.commit()
    return {'status':'acknowledged','driver_id':d.id,'last_login_at':timestamp}

@app.get('/api/v1/drivers/login-acknowledgments')
def driver_login_acknowledgments(db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager')
    drivers=list(db.scalars(select(Driver).where(True if not limited(user) else Driver.company_id==tenant(user))).all())
    ids={d.id for d in drivers}
    rows=db.scalars(select(AppSetting).where(AppSetting.key.like('driver_login_ack:%'))).all()
    result={}
    for entry in rows:
        try: driver_id=int(entry.key.split(':')[-1])
        except ValueError: continue
        if driver_id in ids: result[str(driver_id)]=entry.value
    return {'last_logins':result}

# ---- An administrator helps someone who cannot sign in (December 2026) -------------------------------------------------------
# The accounts are made by administrators (there is no sign-up), so an administrator is who helps: a Super Admin for any account; a
# Company Admin for the fleet managers, representatives and (to unlock) drivers of their own company, as for deactivation.
def _account_for_admin(db:Session, admin:User, user_id:int, *, drivers:bool) -> User:
    allow(admin,'super_admin','company_admin')
    target=db.get(User,user_id)
    if not target: raise HTTPException(404,'User not found')
    root_account.guard(db,admin,target)
    if admin.role!='super_admin':
        scope(admin,target.company_id)
        if target.role not in ({'fleet_manager','representative','driver'} if drivers else {'fleet_manager','representative'}):
            raise HTTPException(403,'Cannot manage this role')
    return target

@app.post('/api/v1/users/{user_id}/send-password-reset')
def admin_send_password_reset(user_id:int,request:Request,db:Session=Depends(get_db),admin:User=Depends(current_user)):
    """E-mails a dashboard account the same one-time reset link as "Forgot password?" (30 minutes). The link is never returned:
    only the person who reads that mailbox can use it. Drivers have no e-mail: their password is reset in the driver's page."""
    target=_account_for_admin(db,admin,user_id,drivers=False)
    if target.role=='driver' or target.email.endswith('@login.nuqati.invalid'):
        raise HTTPException(422,"A driver signs in with the Iqama: reset the driver's password on the driver's page")
    if not target.is_active: raise HTTPException(409,'This account is not active: send the invitation again instead')
    latest=db.execute(text("""SELECT created_at FROM dashboard_account_tokens
      WHERE user_id=:uid AND purpose='password_reset' ORDER BY id DESC LIMIT 1"""),{'uid':target.id}).scalar()
    if latest:
        if latest.tzinfo is None:latest=latest.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc)-latest<timedelta(minutes=2):raise HTTPException(429,'A reset link was sent less than 2 minutes ago')
    origin=_account_origin()
    token=_create_account_token(db,target.id,'password_reset')
    from urllib.parse import quote
    url=origin+'/?reset='+quote(token)
    try:
        _send_account_mail(target.email,'Nuqati password reset | إعادة تعيين كلمة المرور',
            'Your Nuqati administrator sent you a link to choose a new password for your dashboard account.\n'
            'Use this one-time link within 30 minutes: '+url+'\n\n'
            'If you did not expect it, ignore this email and tell your administrator.\n\n'
            'أرسل لك مسؤول نقاطي رابطاً لاختيار كلمة مرور جديدة. الرابط صالح لمدة 30 دقيقة: '+url)
    except HTTPException:
        db.rollback();raise
    audit(db,'auth.password_reset_sent',actor=admin,target_type='user',target_id=target.id,company_id=target.company_id,
          request=request,detail={'role':target.role})
    db.commit()
    return {'status':'sent','email':target.email}

def _unlock(db:Session, admin:User, target:User, request:Request, *, driver_id:int | None=None) -> dict:
    """Removes the sign-in throttle counters (app/auth_limits.py) kept on this account's identifiers."""
    identities=[]
    if target.role=='driver':
        identities.append(('driver-password',str(target.id)))
        link=db.scalar(select(DriverAccount).where(DriverAccount.user_id==target.id))
        driver=db.get(Driver,link.driver_id) if link else None
        if driver:
            driver_id=driver.id
            meta=db.get(DriverMetadata,driver.id)
            if meta and meta.id_number: identities.append(('driver-iqama',meta.id_number.strip()))
            phone=normalize_phone(driver.phone or '')
            # the forms the phone may have been typed in, as the sign-in normalises them (normalize_phone)
            for typed in {phone, phone[4:] if phone.startswith('+966') and len(phone)==13 else ''}:
                if typed: identities.append(('driver-phone',typed))
    else:
        identities += [('dashboard-login',target.email),('password-reset-request',target.email),
                       ('dashboard-mfa',f'user:{target.id}'),('dashboard-mfa-manage',f'user:{target.id}')]
    # the addresses this account failed to sign in from lately (the pair counters are keyed on the address as well)
    ips=[row[0] for row in db.execute(text("""SELECT DISTINCT ip FROM security_audit WHERE actor_user_id=:uid AND ip IS NOT NULL
        AND action IN ('auth.login','auth.driver_login') AND outcome IN ('failed','denied') AND created_at > :since"""),
        {'uid':target.id,'since':datetime.now(timezone.utc)-timedelta(days=1)})]
    cleared=clear_sign_in_blocks(db,identities,ips)
    audit(db,'auth.sign_in_unlocked',actor=admin,target_type='driver' if driver_id is not None else 'user',
          target_id=driver_id if driver_id is not None else target.id,company_id=target.company_id,request=request,detail={'cleared':cleared})
    db.commit()
    return {'status':'unlocked','cleared':cleared}

@app.post('/api/v1/users/{user_id}/unlock-sign-in')
def admin_unlock_sign_in(user_id:int,request:Request,db:Session=Depends(get_db),admin:User=Depends(current_user)):
    """Lets someone who tried too many times sign in again at once instead of waiting (up to 5 minutes)."""
    return _unlock(db,admin,_account_for_admin(db,admin,user_id,drivers=True),request)

@app.post('/api/v1/drivers/{driver_id}/unlock-sign-in')
def admin_unlock_driver_sign_in(driver_id:int,request:Request,db:Session=Depends(get_db),admin:User=Depends(current_user)):
    """The same, from the driver's page (by driver record)."""
    driver,link=_admin_driver_link(db,admin,driver_id)
    if not link: raise HTTPException(404,'Driver login not linked')
    account=db.get(User,link.user_id)
    if not account or account.role!='driver': raise HTTPException(404,'Driver login not linked')
    return _unlock(db,admin,account,request,driver_id=driver.id)

@app.get('/api/v1/auth/me')
def me(user:User=Depends(current_user)):
    return user_view(user)
