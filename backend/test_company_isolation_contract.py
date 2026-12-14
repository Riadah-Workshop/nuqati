"""Company isolation (December 2026): source checks.

Server: a company account is always limited to its own company; a Super Admin is limited to the company named in the X-Nuqati-Company
header (app/auth.py). Dashboard: that header is added in ONE place to every API request (web/src/companyScope.ts), the dashboard starts
again from empty when the company changes, and company pages are not shown while no company is chosen.
The behaviour itself is tested on PostgreSQL by test_company_isolation_postgres.py."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "backend" / "app"
AUTH = (APP_DIR / "auth.py").read_text(encoding="utf-8")
WEB = ROOT / "web" / "src"
APP = (WEB / "App.tsx").read_text(encoding="utf-8")
SCOPE = (WEB / "companyScope.ts").read_text(encoding="utf-8")
MAIN = (WEB / "main.tsx").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

# Every place that still tests for the Super Admin role by hand, with the reason it may. A new list endpoint must use limited()/tenant()
# or chosen_company() instead; adding a line here needs the same kind of reason.
ALLOWED_ROLE_TESTS = {
    "auth.py": 4,                       # the helpers themselves and scope()
    "concept_reports.py": 1,            # audit entry of an export (which company the export was for)
    "connectivity_alerts.py": 1,        # returns [] when no company is known
    "report_subscriptions.py": 4,       # create (company from the form), list (already requires a company), by-id checks
    "features/driver_accounts.py": 2,   # by-id company checks (driver logo)
    "features/mobile_audit.py": 4,      # approve / revoke one privacy request by id
    "features/photos.py": 1,            # one photo by id
    "features/admin_records.py": 3,     # editing one user / one vehicle by id
    "features/security_audit_log.py": 1,  # the platform's own audit log (see docs)
    "features/billing.py": 1,           # the platform's billing
    "features/directory.py": 5,         # users list (own rule below), create / deactivate one user, companies list
    "features/monthly_reports.py": 1,   # audit entry of an export
    "features/trips.py": 1,             # one trip by id
    "features/fleet_overview.py": 1,    # company accounts cannot name another company
    "features/assistance.py": 1,        # the working company for a Super Admin
    "features/change_log_view.py": 1,   # only a Super Admin also sees the rows that belong to no company; the company itself uses tenant()
    "make_root.py": 1, "root_account.py": None, "bootstrap_admin.py": None, "schemas.py": None, "models.py": None,
}
ROLE_TEST = re.compile(r"user\.role *[!=]= *'super_admin'")


def test_no_endpoint_decides_by_hand_that_a_super_admin_sees_every_company():
    found = {}
    for path in sorted(APP_DIR.rglob("*.py")):
        if "migrations" in path.parts:
            continue
        name = path.relative_to(APP_DIR).as_posix()
        count = len(ROLE_TEST.findall(path.read_text(encoding="utf-8")))
        if count:
            found[name] = count
    for name, count in found.items():
        assert name in ALLOWED_ROLE_TESTS, f"{name}: a new Super Admin role test; lists must use limited()/tenant() or chosen_company()"
        allowed = ALLOWED_ROLE_TESTS[name]
        assert allowed is None or count <= allowed, f"{name}: {count} Super Admin role tests, {allowed} are accounted for"


def test_the_rule_lives_in_auth():
    for piece in ("ACTING_COMPANY_HEADER='x-nuqati-company'", "def acting_company(request, user)", "def limited(user) -> bool:", "def tenant(user)",
                  "def chosen_company(user, company_id", "if raw=='none': return 0", "user.acting_company=acting_company(request,user)"):
        assert piece in AUTH, piece
    # the header is read only for a Super Admin: it can never widen a company account
    body = AUTH[AUTH.index("def acting_company(request, user)"):AUTH.index("def limited(user)")]
    assert "getattr(user,'role',None)!='super_admin': return None" in body
    assert "raise HTTPException(422,'Invalid company selection')" in body


def test_the_main_lists_use_the_rule():
    expected = {
        "features/directory.py": ["q.where(Driver.company_id==tenant(user))", "q.where(Vehicle.company_id==tenant(user))", "q.where(OdometerReading.company_id==tenant(user))",
                                  "cid = tenant(user) if limited(user) else None", "or_(User.company_id==tenant(user),User.company_id.is_(None))"],
        "features/maintenance.py": ["q.where(MaintenanceSchedule.company_id==tenant(user))", "'WHERE h.company_id=:company' if limited(user) else 'WHERE 1=1'"],
        "features/admin_records.py": ["q.where(Driver.company_id==tenant(user))"],
        "features/driver_accounts.py": ["q.where(Driver.company_id==tenant(user))"],
        "features/geofence_zones.py": ["cid=chosen_company(user,company_id)"],
        "features/fleet_overview.py": ["company_id = chosen_company(user, company_id)"],
        "vehicle_handover.py": ["company_id = chosen_company(user, company_id)"],
        "features/assistance.py": ["if user.role=='super_admin' and cid is None: cid=tenant(user)"],
    }
    for name, pieces in expected.items():
        text = (APP_DIR / name).read_text(encoding="utf-8")
        for piece in pieces:
            assert piece in text, (name, piece)
    audit = (APP_DIR / "features" / "mobile_audit.py").read_text(encoding="utf-8")
    assert audit.count("tenant(user)") >= 6


def test_the_dashboard_names_the_company_on_every_request_in_one_place():
    assert "export const COMPANY_HEADER = 'X-Nuqati-Company';" in SCOPE
    assert "window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {" in SCOPE and "url.includes('/api/v1/')" in SCOPE
    assert "return scope === null ? 'none' : scope;" in SCOPE, "before the user is known nothing of any company may arrive"
    assert "scope = user.role === 'super_admin' ? (storedCompany(user.id) || 'none') : '';" in SCOPE
    assert MAIN.index("installCompanyScope();") < MAIN.index("createRoot("), "installed before the dashboard renders"


def test_the_scope_is_set_before_anything_is_loaded_and_a_switch_starts_again():
    assert "function adoptUser(user:Me){scopeForUser(user);setMe(user);}" in APP
    assert "setMe(data.user)" not in APP and ".then(setMe)" not in APP, "the signed-in user is only ever set through adoptUser"
    # the user is adopted (and the scope set) before anything is loaded; nothing is loaded while a temporary password must be replaced
    assert "request('/api/v1/auth/me').then((user:Me)=>{adoptUser(user);if(!mustChooseOwnPassword(user))return load();})" in APP
    choose = APP[APP.index("function chooseActiveCompany(companyId:string){"):]
    choose = choose[:choose.index("\n  }")]
    assert choose.index("setCompanyScope(companyId||'none');") < choose.index("onCompanyChanged(me);")
    assert "<Dashboard key={epoch} initialMe={kept.current} onCompanyChanged={user=>{kept.current=user;setEpoch(e=>e+1);}}/>" in APP
    assert "setCompanyScope(null);setToken('');setMe(null);" in APP, "signing out forgets the company"


def test_company_pages_wait_for_a_company():
    assert "const needsCompany=me.role==='super_admin'&&!activeCompany&&!['companies','users','billing','settings','change-log','my-account'].includes(tab);" in APP
    assert "{needsCompany?<section className=\"panel nq-choose-company\" role=\"status\">" in APP
    gate = APP.index("{needsCompany?<section")
    for page in ("{tab==='vehicles'", "{(tab==='drivers'||tab==='passengers')", "{tab==='handover'&&handoverView==='cleaning'", "{tab==='maintenance'", "{tab==='live-tracking'", "{tab==='historical-tracking'", "{tab==='overview'"):
        assert APP.index(page, gate) > gate, page


def test_ci_runs_the_live_test():
    assert "backend/test_company_isolation_postgres.py" in CI
