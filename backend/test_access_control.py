"""Custom roles (app/access_control.py): the rules without a database, and the wiring read from the source."""
import glob
import re
from pathlib import Path
from types import SimpleNamespace

from app import access_control as ac

ROOT = Path(__file__).resolve().parent
AUTH = (ROOT / "app" / "auth.py").read_text(encoding="utf-8")
ROUTES = (ROOT / "app" / "features" / "access_roles.py").read_text(encoding="utf-8")


def perms(**levels):
    return ac.clean_permissions({key.replace("_", "-"): value for key, value in levels.items()})


def every_route():
    found = set()
    for path in glob.glob(str(ROOT / "app" / "**" / "*.py"), recursive=True):
        source = Path(path).read_text(encoding="utf-8")
        prefix = re.search(r"APIRouter\(prefix=['\"]([^'\"]+)", source)
        for kind, method, route in re.findall(r"@(app|router)\.(get|post|put|patch|delete)\(\s*['\"]([^'\"]+)", source):
            found.add((method.upper(), (prefix.group(1) if prefix and kind == "router" else "") + route))
    return found


def test_every_route_of_the_server_has_a_rule():
    routes = every_route()
    assert len(routes) > 250
    without = sorted(f"{method} {path}" for method, path in routes if ac.rule_for(re.sub(r"\{[^}]+\}", "1", path)) is None)
    assert not without, "give these routes a rule in app/access_control.py (a page, OPEN or READ_ONLY):\n" + "\n".join(without)


def test_every_page_of_a_rule_is_a_real_page_and_every_page_has_a_rule():
    used = set()
    for prefix, pages, read_pages, lookup in ac.RULES:
        assert prefix.startswith("/api/v1/") and pages, prefix
        assert set(pages) <= set(ac.PAGES) and set(read_pages) <= set(ac.PAGES), prefix
        used |= set(pages)
    assert used == set(ac.PAGES), "a page nobody can be given, or a rule for a page that does not exist"
    dashboard = (ROOT.parent / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
    for page in ac.PAGES:
        assert f"{{id:'{page}'," in dashboard, f"{page} is not a page of the dashboard"


def test_a_role_with_nothing_reads_only_what_everyone_needs():
    nothing = perms()
    for method, path in (("GET", "/api/v1/auth/me"), ("POST", "/api/v1/auth/logout"), ("POST", "/api/v1/account/password"),
                         ("GET", "/api/v1/vehicles"), ("GET", "/api/v1/drivers"), ("GET", "/api/v1/companies"), ("GET", "/api/v1/billing/status")):
        assert ac.decide(method, path, nothing)[0], (method, path)
    for method, path in (("GET", "/api/v1/drivers/details"), ("GET", "/api/v1/drivers/5/photo"), ("GET", "/api/v1/vehicles/5/photo"),
                         ("GET", "/api/v1/fleet/live-snapshot"), ("GET", "/api/v1/users"), ("GET", "/api/v1/fleet/documents"),
                         ("GET", "/api/v1/fleet/sos-alerts"), ("GET", "/api/v1/change-log"), ("POST", "/api/v1/vehicles"),
                         ("PATCH", "/api/v1/drivers/5"), ("PATCH", "/api/v1/companies/3"), ("PUT", "/api/v1/admin/branding"),
                         ("GET", "/api/v1/something-new"), ("POST", "/api/v1/roles")):
        assert not ac.decide(method, path, nothing)[0], (method, path)


def test_view_reads_and_manage_changes():
    viewer = perms(vehicles="view", live_tracking="view", documents="view")
    assert ac.decide("GET", "/api/v1/fleet/live-snapshot", viewer)[0]
    assert ac.decide("GET", "/api/v1/fleet/documents", viewer)[0]
    allowed, why = ac.decide("POST", "/api/v1/vehicles", viewer)
    assert not allowed and "view this page but not change it" in why
    assert not ac.decide("PUT", "/api/v1/fleet/documents/vehicle/5/mvpi", viewer)[0]
    assert not ac.decide("POST", "/api/v1/fleet/live-position-request", viewer)[0]
    manager = perms(vehicles="manage", documents="manage")
    assert ac.decide("POST", "/api/v1/vehicles", manager)[0] and ac.decide("DELETE", "/api/v1/vehicles/5", manager)[0]
    assert ac.decide("DELETE", "/api/v1/fleet/documents/vehicle/5/mvpi", manager)[0]
    assert not ac.decide("POST", "/api/v1/drivers/onboard", manager)[0], "manage on one page is not manage on another"


def test_a_page_reads_what_it_shows_from_other_pages_but_cannot_change_it():
    live = perms(live_tracking="view")
    assert ac.decide("GET", "/api/v1/fleet/phase4/zones", live)[0], "the map shows the geofences"
    assert ac.decide("GET", "/api/v1/fleet/trips/9/route", live)[0]
    assert not ac.decide("POST", "/api/v1/fleet/phase4/zones", live)[0]
    assert not ac.decide("DELETE", "/api/v1/fleet/trips/9", live)[0]
    assert ac.decide("POST", "/api/v1/fleet/trips/9/passenger", perms(passenger_trips="manage"))[0]


def test_a_prefix_does_not_swallow_a_longer_name():
    assert ac.rule_for("/api/v1/maintenance/mobile-diagnostics")[1] == ("mobile-diagnostics",)
    assert ac.rule_for("/api/v1/maintenance/smart-oil/3")[1] == ("maintenance",)
    assert ac.rule_for("/api/v1/maintenance-schedules")[1] == ("maintenance",)
    assert ac.rule_for("/api/v1/fleet/report-subscriptions/4")[1] == ("reports",)
    assert ac.rule_for("/api/v1/vehicles-export") is None
    assert ac.rule_for("/api/v1/invitations/accept") == "open"
    assert ac.rule_for("/api/v1/users/7/role")[1] == ("users",)


def test_permissions_are_cleaned_and_unknown_pages_start_closed():
    cleaned = ac.clean_permissions({"vehicles": "manage", "drivers": "everything", "made-up": "manage"})
    assert cleaned["vehicles"] == "manage" and cleaned["drivers"] == "none" and "made-up" not in cleaned
    assert set(cleaned) == set(ac.PAGES)
    assert ac.clean_permissions(None) == {page: "none" for page in ac.PAGES}
    assert ac.clean_name("  Night   supervisor ") == "Night supervisor" and len(ac.clean_name("x" * 200)) == 60


def test_nobody_gives_more_than_he_has():
    assert ac.covers(None, perms(users="manage")), "no custom role: limited only by the account type"
    mine = perms(vehicles="manage", drivers="view")
    assert ac.covers(mine, perms(vehicles="view", drivers="view"))
    assert not ac.covers(mine, perms(drivers="manage"))
    assert not ac.covers(mine, perms(reports="view"))


def test_who_may_be_given_a_role():
    someone = lambda role, uid=7: SimpleNamespace(id=uid, role=role, is_active=True)
    assert ac.assign_problem("company_admin", 1, someone("fleet_manager")) == ""
    assert ac.assign_problem("company_admin", 1, someone("representative")) == ""
    assert ac.assign_problem("super_admin", 1, someone("company_admin")) == ""
    assert ac.assign_problem("company_admin", 1, someone("company_admin")), "only a Super Admin limits a company admin"
    assert ac.assign_problem("company_admin", 1, someone("super_admin")) and ac.assign_problem("company_admin", 1, someone("driver"))
    assert ac.assign_problem("company_admin", 7, someone("fleet_manager", 7)), "not oneself"
    assert ac.assign_problem("fleet_manager", 1, someone("representative")) and ac.assign_problem("super_admin", 1, None) == "User not found"


def test_the_check_runs_on_every_request_before_anything_else_is_decided():
    check = AUTH[AUTH.index("def current_user("):AUTH.index("# \"Keep me signed in\"")]
    assert "if getattr(user,'custom_role_id',None) is not None:" in check
    assert "WHERE id = :i AND company_id = :c" in check, "a role of another company gives nothing"
    assert "access_control.clean_permissions(held[1] if held else {})" in check, "a role that cannot be read gives nothing, never everything"
    assert "if not allowed: raise HTTPException(403,why)" in check
    assert check.index("access_control.decide(") < check.index("user.acting_company=acting_company(request,user)")
    assert "user.permissions=None" in check, "no custom role: nothing here applies"


def test_the_routes_are_for_admins_of_the_company_and_a_held_role_cannot_be_deleted():
    for name in ("list_roles", "create_role"):
        body = ROUTES[ROUTES.index(f"def {name}("):]
        assert "_company(user, " in body[:400], name
    assert "allow(user, 'super_admin', 'company_admin')" in ROUTES[ROUTES.index("def _company("):ROUTES.index("def _checked(")]
    helper = ROUTES[ROUTES.index("def _role("):ROUTES.index("@app.get('/api/v1/roles')")]
    assert "allow(user, 'super_admin', 'company_admin')" in helper and "scope(user, row['company_id'])" in helper
    delete = ROUTES[ROUTES.index("def delete_role("):ROUTES.index("@app.put('/api/v1/users/{user_id}/role')")]
    assert "if holders:" in delete and "raise HTTPException(409" in delete
    migration = (ROOT / "app" / "migrations" / "versions" / "0021_access_roles.py").read_text(encoding="utf-8")
    assert "ON DELETE RESTRICT" in migration
    assign = ROUTES[ROUTES.index("def assign_role("):]
    assert "rules.assign_problem(user.role, user.id, target)" in assign and "scope(user, target.company_id)" in assign
    assert "WHERE id = :i AND company_id = :c" in assign, "a role of another company cannot be given"
    assert assign.count("You cannot give more than your own role has") == 2
    assert "You cannot change the role you hold yourself" in ROUTES
    for action in ("role.create", "role.update", "role.delete", "user.role_assign"):
        assert f"audit(db, '{action}'" in ROUTES, action


def test_the_dashboard_follows_a_role_and_has_the_page_to_make_them():
    web = ROOT.parent / "web" / "src"
    app = (web / "App.tsx").read_text(encoding="utf-8")
    assert "const allowed=nav.filter(n=>ids.some(id=>id===n.id)&&can(me.permissions,n.id)&&" in app, "the menu shows only the pages the role includes"
    assert "(n.id!=='roles'||((me.role==='super_admin'||me.role==='company_admin')&&can(me.permissions,'users','manage')))" in app
    assert "{tab==='roles'&&(me.role==='super_admin'||me.role==='company_admin')&&<RolesAccess" in app
    assert "if(!me?.permissions||can(me.permissions,tab))return;" in app, "a page the role leaves out is never the page in view"
    assert "{viewOnly(me.permissions,tab)&&<section className=\"nq-view-only\" role=\"status\">" in app
    assert "||!can(me.permissions,'sos-alerts')){setOpenSos([]);return;}" in app, "no polling of what the role does not include"
    page = (web / "RolesAccess.tsx").read_text(encoding="utf-8")
    for call in ("`/api/v1/roles${query}`", "'/api/v1/roles',{method:'POST',body}", "`/api/v1/roles/${editing.id}`,{method:'PUT',body}",
                 "`/api/v1/roles/${role.id}`,{method:'DELETE'}", "`/api/v1/users/${person.id}/role`,{method:'PUT'", "'/api/v1/users',{method:'POST'"):
        assert call in page, call
    assert "disabled={role.holders>0}" in page, "a role that someone holds cannot be deleted from the page either"
    assert "disabled={!allowed}" in page, "someone limited himself cannot tick more than he has"
    assert "localStorage" not in page and "dangerouslySetInnerHTML" not in page
