"""A Super Admin signs in as a company's user (app/impersonation.py): the rules without a database, and the wiring read from the source."""
from pathlib import Path
from types import SimpleNamespace

from app import impersonation as imp

APP = Path(__file__).resolve().parent / "app"
AUTH = (APP / "auth.py").read_text(encoding="utf-8")
AUDIT = (APP / "audit.py").read_text(encoding="utf-8")
CHANGES = (APP / "change_log.py").read_text(encoding="utf-8")
ROUTES = (APP / "features" / "impersonation.py").read_text(encoding="utf-8")


def user(role="company_admin", uid=7, active=True, version=3):
    return SimpleNamespace(id=uid, role=role, is_active=active, auth_version=version, full_name="A", email="a@example.com")


def test_only_a_super_admin_can_start_and_only_for_a_company_dashboard_account():
    assert imp.target_problem("super_admin", 1, user()) == ""
    for role in ("fleet_manager", "representative", "workshop_staff"):
        assert imp.target_problem("super_admin", 1, user(role)) == "", role
    assert imp.target_problem("company_admin", 1, user()), "a company admin cannot"
    assert imp.target_problem("super_admin", 1, user("super_admin")), "never another Super Admin"
    assert imp.target_problem("super_admin", 1, user("driver")), "never a driver's phone login"
    assert imp.target_problem("super_admin", 1, user(active=False)), "never a deactivated account"
    assert imp.target_problem("super_admin", 7, user(uid=7)), "never oneself"
    assert imp.target_problem("super_admin", 1, None) == "User not found"


def test_a_reason_is_required_and_stored_as_one_short_line():
    assert imp.clean_reason("  helping   add\n drivers ") == "helping add drivers"
    assert imp.clean_reason("ok") == "" and imp.clean_reason("") == "" and imp.clean_reason(None) == ""
    assert len(imp.clean_reason("x" * 500)) == 200


def test_what_is_the_users_own_cannot_be_changed_and_everything_can_be_read():
    for method, path in (("POST", "/api/v1/account/password"), ("POST", "/api/v1/account/email/request"), ("POST", "/api/v1/auth/logout"),
                         ("POST", "/api/v1/auth/mfa/enroll"), ("POST", "/api/v1/auth/mfa/disable"), ("POST", "/api/v1/users"),
                         ("PATCH", "/api/v1/users/5"), ("DELETE", "/api/v1/users/5"), ("POST", "/api/v1/users/5/mfa/reset"),
                         ("POST", "/api/v1/admin/impersonate"), ("post", "/api/v1/auth/web/refresh")):
        assert imp.blocked(method, path), (method, path)
    for method, path in (("GET", "/api/v1/auth/me"), ("GET", "/api/v1/users"), ("POST", "/api/v1/drivers/onboard"),
                         ("POST", "/api/v1/fleet/phase4/zones"), ("PUT", "/api/v1/fleet/phase4/zones/ab12"), ("POST", "/api/v1/admin/impersonate/stop")):
        assert not imp.blocked(method, path), (method, path)


def test_the_session_ends_when_the_super_admin_signs_out_is_demoted_or_deactivated():
    admin = user("super_admin", uid=1, version=4)
    assert imp.session_stands(admin, user(), 4)
    assert not imp.session_stands(admin, user(), 3), "he signed out since (the version moved)"
    assert not imp.session_stands(user("super_admin", uid=1, active=False, version=4), user(), 4)
    assert not imp.session_stands(user("company_admin", uid=1, version=4), user(), 4)
    assert not imp.session_stands(None, user(), 4)
    assert not imp.session_stands(admin, user("super_admin", uid=9), 4), "the user became a Super Admin"
    assert not imp.session_stands(admin, user("driver"), 4)
    assert not imp.session_stands(admin, user(), None) and not imp.session_stands(admin, user(), "x")
    assert imp.LIFETIME_SECONDS == 30 * 60


def test_the_token_names_the_super_admin_and_is_checked_on_every_request():
    token = AUTH[AUTH.index("def encode_impersonation("):AUTH.index("def current_user(")]
    assert "'imp':actor.id,'iver':int(getattr(actor,'auth_version',0))" in token and "LIFETIME_SECONDS" in token and "'typ':'access'" in token
    assert "refresh" not in token, "it cannot be renewed"
    check = AUTH[AUTH.index("def current_user("):AUTH.index("# \"Keep me signed in\"")]
    assert "if payload.get('imp') is not None:" in check
    assert "if not impersonation.session_stands(actor,user,payload.get('iver')): raise ValueError()" in check
    assert "impersonation.blocked(request.method,request.url.path)" in check and "raise HTTPException(403," in check
    assert check.index("user.impersonator=actor") < check.index("remember_actor(db,user,request)"), "the change log learns who it really is"


def test_what_is_done_is_recorded_under_the_super_admins_name():
    assert "by = getattr(actor, 'impersonator', None)" in AUDIT and "'as_user_id': getattr(actor, 'id', None)" in AUDIT
    assert "actor, actor_email = by, None" in AUDIT
    assert "by = getattr(user, 'impersonator', None)" in CHANGES and "label(actor_label(by), actor_label(user))" in CHANGES
    assert imp.label("Riad · super_admin", "Sami · fleet_manager") == "Riad · super_admin as Sami · fleet_manager"


def test_starting_and_stopping_are_audited_and_the_dashboard_is_told():
    start = ROUTES[ROUTES.index("def start_impersonation("):ROUTES.index("@app.post('/api/v1/admin/impersonate/stop')")]
    assert "allow(user, 'super_admin')" in start and "impersonation.target_problem(user.role, user.id, target)" in start
    assert "impersonation.clean_reason(payload.reason)" in start
    assert start.index("audit(db, 'admin.impersonate_start'") < start.index("db.commit()") < start.index("encode_impersonation(user, target)"), \
        "no token without the record"
    assert "company_id=target.company_id" in start, "the company's own audit shows it"
    assert "audit(db, 'admin.impersonate_stop'" in ROUTES
    view = (APP / "features" / "auth_accounts.py").read_text(encoding="utf-8")
    assert "'impersonated_by':{'id':by.id,'full_name':by.full_name} if by is not None else None" in view
