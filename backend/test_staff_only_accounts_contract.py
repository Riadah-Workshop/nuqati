"""Nuqati is for client companies' staff only (December 2026): no sign-up, administrators make and control the accounts. Source checks
of what that needs; the behaviour is tested on PostgreSQL by test_staff_accounts_postgres.py.

* Taking access away ends every session for good (deactivation, a driver made inactive or archived, a new sign-in Iqama).
* An administrator e-mails a reset link (never sees it) and lifts a sign-in block.
* A password an administrator chose must be replaced: refused by the server for dashboard accounts, asked by the driver app (the
  server never refuses a driver for it, so trips and GPS always upload).
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def function(source, name):
    """The text of one Python function: from its `def` to the next top-level statement."""
    start = source.index(f"def {name}(")
    following = re.search(r"\n(?:@|def |class |[A-Z_]+\s*=|#)", source[start + 1:])
    return source[start:start + 1 + following.start()] if following else source[start:]


AUTH = read("backend", "app", "auth.py")
LIMITS = read("backend", "app", "auth_limits.py")
ACCOUNTS = read("backend", "app", "features", "auth_accounts.py")
DIRECTORY = read("backend", "app", "features", "directory.py")
RECORDS = read("backend", "app", "features", "admin_records.py")
DRIVER_ACCOUNTS = read("backend", "app", "features", "driver_accounts.py")
INVITATIONS = read("backend", "app", "features", "invitations.py")
MODELS = read("backend", "app", "models.py")
DRIVER_APP = read("driver_app", "main.dart")
WEB = read("web", "src", "App.tsx")
DRIVER_PAGE = read("web", "src", "DriverEditPage.tsx")


def test_there_is_no_sign_up():
    routes = []
    for path in (APP / "features").glob("*.py"):
        routes += re.findall(r"@app\.(?:post|put)\(\s*['\"]([^'\"]+)['\"]", path.read_text(encoding="utf-8"))
    assert routes, "the routes were not found"
    for route in routes:
        assert not re.search(r"sign-?up|/(auth|account|accounts|users)/register", route, re.I), f"{route}: Nuqati has no public sign-up"
    # the only routes that create a dashboard or driver account are an administrator's
    assert "allow(user,'super_admin','company_admin')" in function(DIRECTORY, "add_user")
    assert "allow(user,'super_admin','company_admin','fleet_manager')" in function(DIRECTORY, "onboard_driver")
    assert "allow(admin,'super_admin')" in function(INVITATIONS, "invite_user")
    assert "allow(user,'super_admin')" in function(DRIVER_ACCOUNTS, "create_driver_account")


def test_the_column_and_its_revision():
    revision = read("backend", "app", "migrations", "versions", "0030_must_change_password.py")
    assert 'revision = "0030"' in revision and 'down_revision = "0029"' in revision
    assert "ADD COLUMN must_change_password boolean NOT NULL DEFAULT false" in revision
    assert "DROP COLUMN must_change_password" in revision
    assert "must_change_password: Mapped[bool] = mapped_column(default=False, server_default=sql_text('false'), nullable=False)" in MODELS
    assert "'must_change_password':bool(getattr(u,'must_change_password',False))" in ACCOUNTS, "sign-in answers and /auth/me carry it"


def test_a_password_an_administrator_chose_is_marked_and_the_persons_own_clears_it():
    for source, name in ((DIRECTORY, "add_user"), (DIRECTORY, "onboard_driver"), (DRIVER_ACCOUNTS, "create_driver_account")):
        assert "must_change_password=True" in function(source, name), name
    assert "account.must_change_password=True" in function(ACCOUNTS, "admin_reset_driver_password")
    for source, name in ((ACCOUNTS, "confirm_dashboard_password_reset"), (ACCOUNTS, "change_dashboard_password"),
                         (ACCOUNTS, "driver_change_password"), (INVITATIONS, "accept_invitation")):
        assert "must_change_password=False" in function(source, name), name
    assert "must_change_password" not in function(ACCOUNTS, "admin_send_password_reset"), "a reset link lets the person choose"


def test_the_server_refuses_a_dashboard_account_until_it_has_its_own_password_but_never_a_driver():
    check = function(AUTH, "current_user")
    assert "elif user.role!='driver' and getattr(user,'must_change_password',False)" in check, "not a driver, not while signed in as"
    assert "raise HTTPException(403,PASSWORD_CHANGE_MESSAGE,headers={'X-Nuqati-Code':PASSWORD_CHANGE_CODE})" in check
    assert "PASSWORD_CHANGE_CODE = 'password_change_required'" in AUTH
    assert "PASSWORD_CHANGE_PATHS = frozenset({'/api/v1/account/password', '/api/v1/auth/logout', '/api/v1/auth/me'})" in AUTH
    # the routes it lets through exist
    assert "@app.post('/api/v1/account/password')" in ACCOUNTS and "@app.post('/api/v1/auth/logout')" in ACCOUNTS
    assert "@app.get('/api/v1/auth/me')" in ACCOUNTS


def test_taking_access_away_ends_every_session():
    ends = function(ACCOUNTS, "end_sessions")
    assert "auth_version=auth_version+1" in ends and "db.delete(reserved)" in ends
    deactivate = function(DIRECTORY, "deactivate_user")
    assert deactivate.index("target.is_active=False") < deactivate.index("end_sessions(db,target.id)") < deactivate.index("db.commit()")
    edit_user = function(RECORDS, "edit_user")
    assert "if changes.get('is_active') is False:" in edit_user and "end_sessions(db,target.id)" in edit_user
    edit_driver = function(RECORDS, "edit_driver")
    assert "changes.get('status') in ('inactive','archived')" in edit_driver
    assert "changes['id_number'].strip()!=(id_number_before or '')" in edit_driver
    assert "end_sessions(db,login_id)" in edit_driver
    assert edit_driver.index("id_number_before=") < edit_driver.index("setattr(meta,key,changes[key].strip())")


def test_an_administrator_helps_someone_who_cannot_sign_in():
    assert "@app.post('/api/v1/users/{user_id}/send-password-reset')" in ACCOUNTS
    assert "@app.post('/api/v1/users/{user_id}/unlock-sign-in')" in ACCOUNTS
    assert "@app.post('/api/v1/drivers/{driver_id}/unlock-sign-in')" in ACCOUNTS
    scope = function(ACCOUNTS, "_account_for_admin")
    assert "allow(admin,'super_admin','company_admin')" in scope and "root_account.guard(db,admin,target)" in scope
    assert "{'fleet_manager','representative','driver'} if drivers else {'fleet_manager','representative'}" in scope
    send = function(ACCOUNTS, "admin_send_password_reset")
    assert "_create_account_token(db,target.id,'password_reset')" in send and "_send_account_mail(" in send
    assert re.search(r"return \{'status':'sent','email':target\.email\}", send), "the link is never returned"
    assert "audit(db,'auth.password_reset_sent'" in send
    unlock = function(ACCOUNTS, "_unlock")
    for identity in ("('driver-iqama',", "('driver-phone',", "('driver-password',", "('dashboard-login',target.email)",
                     "('password-reset-request',target.email)", "f'user:{target.id}'"):
        assert identity in unlock, identity
    assert "clear_sign_in_blocks(db,identities,ips)" in unlock and "audit(db,'auth.sign_in_unlocked'" in unlock
    # the names the sign-ins count under are the ones unlocked
    for endpoint in ("'dashboard-login'", "'driver-phone'", "'driver-iqama'", "'driver-password'", "'password-reset-request'"):
        assert f"enforce_auth_limit(db,request,{endpoint}" in ACCOUNTS, endpoint
    enforce = function(LIMITS, "enforce_auth_limit")
    assert "_identity_label(endpoint, identity)" in enforce and "_pair_label(endpoint, ip, identity)" in enforce


def test_the_throttle_keys_unlocked_are_the_keys_counted():
    pytest.importorskip("fastapi")
    from app import auth_limits

    class Recorder:
        def __init__(self):
            self.keys = []

        def execute(self, statement, params):
            self.keys = params["keys"]
            return type("Result", (), {"rowcount": len(self.keys)})()

    db = Recorder()
    cleared = auth_limits.clear_sign_in_blocks(db, [("dashboard-login", " Person@Example.COM "), ("driver-iqama", "")], ["203.0.113.5"])
    assert cleared == 2
    assert sorted(db.keys) == sorted([auth_limits._key("identity:dashboard-login:person@example.com"),
                                      auth_limits._key("pair:dashboard-login:203.0.113.5:person@example.com")])
    assert auth_limits.clear_sign_in_blocks(db, [], ["203.0.113.5"]) == 0


def test_the_driver_app_asks_for_the_drivers_own_password_after_sign_in():
    login = DRIVER_APP[DRIVER_APP.index(" Future<void> login()async{"):]
    login = login[:login.index("\n Future<")]
    assert "final typedPassword=password.text;" in login
    assert login.index("final typedPassword=password.text;") < login.index("password.clear();")
    assert "if(r['user']['must_change_password']==true&&mounted)await requireOwnPassword(typedPassword);" in login
    assert login.index("requireOwnPassword(typedPassword)") < login.index("reconcileBackendTripStateAtLogin()")
    ask = DRIVER_APP[DRIVER_APP.index(" Future<void> requireOwnPassword("):]
    ask = ask[:ask.index("\n Future<")]
    assert "barrierDismissible:false" in ask and "PopScope(canPop:false" in ask, "the step cannot be skipped"
    assert "call('/api/v1/mobile/change-password',method:'POST',body:{'current_password':currentPassword,'new_password':next})" in ask
    assert "nuqatiDriverPasswordOk(next)" in ask and "NuqatiBiometric.updatePassword(nuqatiSecureStorage,next)" in ask
    assert "tr('Choose your own password','اختر كلمة مرور خاصة بك')" in ask


def test_the_dashboard_screens():
    assert "if(mustChooseOwnPassword(me)) return <div className=\"login-screen\"><form className=\"login-card\" onSubmit={updateOwnPassword}>" in WEB
    assert WEB.index("if(mustChooseOwnPassword(me)) return") < WEB.index("const canManage=me.role==='super_admin';")
    assert "if(!mustChooseOwnPassword(user))return load();" in WEB, "nothing is loaded before the password is the person's own"
    assert "request(`/api/v1/users/${u.id}/send-password-reset`,{method:'POST'})" in WEB
    assert "request(`/api/v1/users/${id}/unlock-sign-in`,{method:'POST'})" in WEB
    assert "request(`/api/v1/drivers/${editingDriver}/unlock-sign-in`,{method:'POST'})" in WEB
    users = read("web", "src", "UsersAccess.tsx")   # the Users & Access list is its own page since December 2026
    assert "label: en ? 'Send password reset link' : 'إرسال رابط إعادة تعيين كلمة المرور'" in users
    assert "label: en ? 'Unlock sign-in' : 'فك حظر الدخول'" in users
    assert "canReset={u=>canSendResetLink(me,u)} canUnlock={u=>canUnlock(me,u)}" in WEB
    assert "onUnlockSignIn={unlockDriverSignIn}" in WEB
    assert "t('Unlock sign-in (after wrong attempts)','فك حظر الدخول (بعد محاولات خاطئة)')" in DRIVER_PAGE


def test_the_store_documents_say_who_the_apps_are_for():
    ios = read("docs", "IOS.md")
    operations = read("docs", "OPERATIONS.md")
    assert "Nuqati is for client companies' staff only." in ios and "Unlisted App Distribution" in ios and "Custom Apps" in ios
    assert "## 20. Who the apps are for: client companies' staff only (store listings)" in operations
    assert "Managed Google Play" in operations and "private app" in operations
    assert "there is no sign-up" in ios.lower() and "no sign-up" in operations.lower()
