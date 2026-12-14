import base64, hashlib, hmac, json, os, secrets, time
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session
from .db import get_db
from .models import User, DriverDeviceSession
from .change_log import remember_actor

ROLES = {"super_admin", "workshop_staff", "company_admin", "fleet_manager", "representative", "driver"}
security = HTTPBearer(auto_error=False)
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600000)
    return base64.urlsafe_b64encode(salt+dk).decode()
def verify_password(password: str, stored: str) -> bool:
    try:
        raw = base64.urlsafe_b64decode(stored.encode())
        return hmac.compare_digest(raw[16:], hashlib.pbkdf2_hmac('sha256', password.encode(), raw[:16], 600000))
    except (ValueError, TypeError): return False
def secret():
    s = os.environ.get('NUQATI_AUTH_SECRET', '')
    if len(s) < 32: raise RuntimeError('NUQATI_AUTH_SECRET must be at least 32 characters')
    return s.encode()
def previous_secret():
    """Optional old signing secret, accepted for verification only (never for signing).

    Rotation: set NUQATI_AUTH_SECRET_PREVIOUS to the old value, then put the new value in NUQATI_AUTH_SECRET.
    Sessions signed with the old secret keep working until they expire; remove the variable afterwards.
    """
    s = os.environ.get('NUQATI_AUTH_SECRET_PREVIOUS', '')
    if not s: return None
    if len(s) < 32: raise RuntimeError('NUQATI_AUTH_SECRET_PREVIOUS must be at least 32 characters when set')
    return s.encode()
def signature_valid(body: str, sig: str) -> bool:
    expected = hmac.new(secret(), body.encode(), hashlib.sha256).hexdigest()
    ok = hmac.compare_digest(expected, sig)
    old = previous_secret()
    if old is not None:
        ok = hmac.compare_digest(hmac.new(old, body.encode(), hashlib.sha256).hexdigest(), sig) or ok
    return ok
def encode_token(user: User, *, refresh: bool=False, session_id: str | None=None) -> str:
    lifetime = 30*24*3600 if refresh else 8*3600
    if user.role=='driver' and not session_id: raise ValueError('Driver device session is required')
    claims={'sub':user.id,'exp':int(time.time())+lifetime,'ver':int(getattr(user,'auth_version',0)),'typ':'refresh' if refresh else 'access'}
    if session_id: claims['sid']=session_id
    data = json.dumps(claims, separators=(',',':')).encode()
    body = base64.urlsafe_b64encode(data).rstrip(b'=').decode()
    sig = hmac.new(secret(),body.encode(),hashlib.sha256).hexdigest()
    return body+'.'+sig
def encode_impersonation(actor: User, target: User) -> str:
    """An access token for `target`, issued to the Super Admin `actor` (app/impersonation.py): 30 minutes, never renewed, and it
    names the Super Admin and his sign-in version so that it ends when he signs out."""
    from .impersonation import LIFETIME_SECONDS
    claims={'sub':target.id,'exp':int(time.time())+LIFETIME_SECONDS,'ver':int(getattr(target,'auth_version',0)),'typ':'access',
            'imp':actor.id,'iver':int(getattr(actor,'auth_version',0))}
    data = json.dumps(claims, separators=(',',':')).encode()
    body = base64.urlsafe_b64encode(data).rstrip(b'=').decode()
    return body+'.'+hmac.new(secret(),body.encode(),hashlib.sha256).hexdigest()

# A temporary password (users.must_change_password): what a dashboard account may still do until it has chosen its own.
PASSWORD_CHANGE_CODE = 'password_change_required'
PASSWORD_CHANGE_MESSAGE = 'Password change required (password_change_required): choose your own password in My account on the web dashboard first.'
PASSWORD_CHANGE_PATHS = frozenset({'/api/v1/account/password', '/api/v1/auth/logout', '/api/v1/auth/me'})

def current_user(creds: HTTPAuthorizationCredentials | None = Depends(security), db:Session=Depends(get_db), request: Request = None) -> User:
    if creds is None: raise HTTPException(401, 'Login required', headers={'WWW-Authenticate':'Bearer'})
    try:
        body,sig=creds.credentials.split('.')
        if not signature_valid(body,sig): raise ValueError()
        payload=json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
        if payload['exp'] < time.time() or payload.get('typ','access')!='access': raise ValueError()
        user=db.get(User, int(payload['sub']))
        if not user or not user.is_active: raise ValueError()
        if int(payload.get('ver',0))!=int(getattr(user,'auth_version',0)): raise ValueError()
        if user.role=='driver':
            locked=db.get(DriverDeviceSession,user.id)
            if not locked or not payload.get('sid') or not hmac.compare_digest(str(payload['sid']),locked.session_id): raise ValueError()
        if payload.get('imp') is not None:
            # A Super Admin signed in as this user (app/impersonation.py). Checked on every request; what is the user's own to
            # change is refused; and what is done is recorded under the Super Admin's name (audit.audit, change_log.remember_actor).
            from . import impersonation
            actor=db.get(User,int(payload['imp']))
            if not impersonation.session_stands(actor,user,payload.get('iver')): raise ValueError()
            if request is not None and impersonation.blocked(request.method,request.url.path):
                raise HTTPException(403,'Not available while signed in as another user: this is for the user to do himself')
            user.impersonator=actor
        elif user.role!='driver' and getattr(user,'must_change_password',False) and request is not None \
                and request.url.path not in PASSWORD_CHANGE_PATHS:
            # An administrator chose this password: nothing else until the person chooses their own. Not for a driver (the app asks
            # at sign-in, and trip and GPS uploads must never be refused), nor while a Super Admin is signed in as this user.
            raise HTTPException(403,PASSWORD_CHANGE_MESSAGE,headers={'X-Nuqati-Code':PASSWORD_CHANGE_CODE})
        # A custom role (app/access_control.py) only reduces: it is judged first, on the path, and every check below still runs.
        user.permissions=None;user.custom_role_name=''
        if getattr(user,'custom_role_id',None) is not None:
            from . import access_control
            from sqlalchemy import text as _sql
            held=db.execute(_sql('SELECT name, permissions FROM company_roles WHERE id = :i AND company_id = :c'),
                            {'i':user.custom_role_id,'c':user.company_id}).first()
            # a role that cannot be read gives nothing, never everything
            user.permissions=access_control.clean_permissions(held[1] if held else {})
            user.custom_role_name=held[0] if held else ''
            if request is not None:
                allowed,why=access_control.decide(request.method,request.url.path,user.permissions)
                if not allowed: raise HTTPException(403,why)
        user.acting_company=acting_company(request,user)
        remember_actor(db,user,request)  # the change log records this account for what the request changes
        return user
    except (ValueError, KeyError, TypeError, json.JSONDecodeError): raise HTTPException(401,'Invalid or expired session')
# "Keep me signed in" on the dashboard. A signed token in a cookie the page's scripts cannot read (HttpOnly), sent only to
# /api/v1/auth/web (Path) and only from the dashboard's own site (SameSite=Strict, HTTPS only). Each use replaces it, so it
# ends after KEEP_IDLE_DAYS without use and in any case KEEP_DAYS after the password sign-in. Signing out, changing the password,
# a reset or deactivation end it at once (auth_version). Only for dashboard accounts; drivers have their own phone session.
KEEP_COOKIE = 'nuqati_keep'
KEEP_PATH = '/api/v1/auth/web'
KEEP_DAYS = 30
KEEP_IDLE_DAYS = 7
def encode_keep(user: User, until: int | None = None) -> tuple[str, int]:
    """The cookie value and its lifetime in seconds. `until`: the absolute end, kept when the cookie is renewed."""
    now = int(time.time())
    until = until if until is not None else now + KEEP_DAYS*24*3600
    exp = min(until, now + KEEP_IDLE_DAYS*24*3600)
    claims = {'sub': user.id, 'exp': exp, 'until': until, 'ver': int(getattr(user,'auth_version',0)), 'typ': 'keep'}
    body = base64.urlsafe_b64encode(json.dumps(claims, separators=(',',':')).encode()).rstrip(b'=').decode()
    return body+'.'+hmac.new(secret(),body.encode(),hashlib.sha256).hexdigest(), max(0, exp-now)
def decode_keep(value: str | None, db: Session) -> tuple[User, int]:
    try:
        body,sig=(value or '').split('.')
        if not signature_valid(body,sig): raise ValueError()
        payload=json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
        if payload.get('typ')!='keep' or payload['exp']<time.time() or payload['until']<time.time(): raise ValueError()
        user=db.get(User,int(payload['sub']))
        if not user or not user.is_active or user.role=='driver': raise ValueError()
        if int(payload.get('ver',0))!=int(getattr(user,'auth_version',0)): raise ValueError()
        return user, int(payload['until'])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError): raise HTTPException(401,'Sign in again')
def set_keep_cookie(response, user: User, until: int | None = None) -> None:
    value, max_age = encode_keep(user, until)
    response.set_cookie(KEEP_COOKIE, value, max_age=max_age, path=KEEP_PATH, httponly=True, secure=True, samesite='strict')
def clear_keep_cookie(response) -> None:
    response.delete_cookie(KEEP_COOKIE, path=KEEP_PATH, httponly=True, secure=True, samesite='strict')
# An upload pass: what a driver's phone keeps after signing out (or handing the car back) so the trips it recorded before can still
# be uploaded. It is not a session: it opens no screen and reads nothing, it is accepted only by the trip upload routes
# (trip_upload_user below) and only for trips that began before it was issued. It lasts 14 days and stops working at once when
# the account is disabled or its sign-in is reset (auth_version), like every other token.
UPLOAD_PASS_SECONDS = 14*24*3600
def encode_upload_pass(user: User) -> str:
    now = int(time.time())
    claims = {'sub': user.id, 'exp': now+UPLOAD_PASS_SECONDS, 'iat': now, 'ver': int(getattr(user,'auth_version',0)), 'typ': 'upload'}
    body = base64.urlsafe_b64encode(json.dumps(claims, separators=(',',':')).encode()).rstrip(b'=').decode()
    return body+'.'+hmac.new(secret(),body.encode(),hashlib.sha256).hexdigest()
def trip_upload_user(creds: HTTPAuthorizationCredentials | None = Depends(security), db:Session=Depends(get_db)) -> User:
    """The trip upload routes: a normal driver session, or an upload pass. With a pass, `user.upload_pass_issued_at` is set
    (seconds since 1970) and the routes refuse trips that began after it; with a session it is None."""
    if creds is None: raise HTTPException(401, 'Login required', headers={'WWW-Authenticate':'Bearer'})
    try:
        body,sig=creds.credentials.split('.')
        payload=json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
    except (ValueError, TypeError, json.JSONDecodeError): raise HTTPException(401,'Invalid or expired session')
    if not isinstance(payload,dict) or payload.get('typ')!='upload':
        user=current_user(creds,db)
        user.upload_pass_issued_at=None
        return user
    try:
        if not signature_valid(body,sig) or payload['exp']<time.time(): raise ValueError()
        user=db.get(User,int(payload['sub']))
        if not user or not user.is_active or user.role!='driver': raise ValueError()
        if int(payload.get('ver',0))!=int(getattr(user,'auth_version',0)): raise ValueError()
        user.upload_pass_issued_at=int(payload['iat'])
        return user
    except (ValueError, KeyError, TypeError): raise HTTPException(401,'Upload pass expired or revoked')
# A widget pass (December 2026): what the Home Screen widgets keep so they can read the driver's own score at 5 AM without the app
# being opened. It reads one thing, the driver's score (features/scoring.py, /api/v1/mobile/score-widget), and nothing else; it is
# bound to the phone's session, so signing out, signing in on another phone, a disabled account or a reset password end it at once.
WIDGET_PASS_SECONDS = 30*24*3600
def encode_widget_pass(user: User, session_id: str) -> str:
    now = int(time.time())
    claims = {'sub': user.id, 'exp': now+WIDGET_PASS_SECONDS, 'iat': now, 'ver': int(getattr(user,'auth_version',0)), 'sid': session_id, 'typ': 'widget'}
    body = base64.urlsafe_b64encode(json.dumps(claims, separators=(',',':')).encode()).rstrip(b'=').decode()
    return body+'.'+hmac.new(secret(),body.encode(),hashlib.sha256).hexdigest()
def widget_user(creds: HTTPAuthorizationCredentials | None = Depends(security), db:Session=Depends(get_db)) -> User:
    if creds is None: raise HTTPException(401, 'Login required', headers={'WWW-Authenticate':'Bearer'})
    try:
        body,sig=creds.credentials.split('.')
        if not signature_valid(body,sig): raise ValueError()
        payload=json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
        if not isinstance(payload,dict) or payload.get('typ')!='widget' or payload['exp']<time.time(): raise ValueError()
        user=db.get(User,int(payload['sub']))
        if not user or not user.is_active or user.role!='driver': raise ValueError()
        if int(payload.get('ver',0))!=int(getattr(user,'auth_version',0)): raise ValueError()
        locked=db.get(DriverDeviceSession,user.id)
        if not locked or not hmac.compare_digest(str(payload.get('sid','')),locked.session_id): raise ValueError()
        return user
    except (ValueError, KeyError, TypeError, json.JSONDecodeError): raise HTTPException(401,'Widget pass expired or revoked')
def allow(user:User, *roles):
    if user.role not in roles: raise HTTPException(403,'Insufficient permissions')
# ---- Company isolation for a Super Admin (December 2026) --------------------------------------------------------------------------------
# Every other role belongs to one company and is always limited to it. A Super Admin belongs to none, so lists used to return every
# company's rows and each dashboard page had to remember to filter. The dashboard now states the company it is working in with the
# X-Nuqati-Company header on every request, and the server applies it to every list:
#   header = a company id  -> lists are limited to that company;
#   header = "none"        -> no company is chosen: lists are empty (company 0 does not exist);
#   no header              -> every company, as before (scripts and older clients; never the dashboard).
# The header is ignored for every other role: it cannot widen what a company account sees.
ACTING_COMPANY_HEADER='x-nuqati-company'
def acting_company(request, user) -> int | None:
    if request is None or getattr(user,'role',None)!='super_admin': return None
    raw=(request.headers.get(ACTING_COMPANY_HEADER) or '').strip().lower()
    if not raw: return None
    if raw=='none': return 0
    try: value=int(raw)
    except ValueError: raise HTTPException(422,'Invalid company selection')
    if value<1: raise HTTPException(422,'Invalid company selection')
    return value
def limited(user) -> bool:
    """Whether a list must be limited to one company: always, except for a Super Admin who stated no company."""
    return user.role!='super_admin' or getattr(user,'acting_company',None) is not None
def tenant(user) -> int | None:
    """The company a limited list shows: the user's own, or the one a Super Admin is working in (0 = none chosen)."""
    return user.company_id if user.role!='super_admin' else getattr(user,'acting_company',None)
def chosen_company(user, company_id: int | None) -> int | None:
    """For an endpoint with a company_id parameter: a company account always gets its own company; a Super Admin gets the company asked
    for, or, when none is asked for, the one they are working in."""
    if user.role!='super_admin': return user.company_id
    return company_id if company_id is not None else tenant(user)
def scope(user:User, company_id:int):
    if user.role != 'super_admin' and user.company_id != company_id: raise HTTPException(403,'Company access denied')


def refresh_driver_session(refresh_token: str, db: Session) -> tuple[User, str]:
    # Refresh credentials are never accepted as API access tokens.
    try:
        body, sig = refresh_token.split('.')
        if not signature_valid(body, sig): raise ValueError()
        payload = json.loads(base64.urlsafe_b64decode(body+'='*(-len(body)%4)))
        if payload.get('typ') != 'refresh' or payload['exp'] < time.time(): raise ValueError()
        user = db.get(User, int(payload['sub']))
        if not user or not user.is_active or user.role != 'driver': raise ValueError()
        if int(payload.get('ver',0)) != int(getattr(user,'auth_version',0)): raise ValueError()
        locked=db.get(DriverDeviceSession,user.id)
        if not locked or not payload.get('sid') or not hmac.compare_digest(str(payload['sid']),locked.session_id): raise ValueError()
        return user, locked.session_id
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, AttributeError):
        raise HTTPException(401, 'Refresh session expired or revoked')
