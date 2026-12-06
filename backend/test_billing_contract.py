"""Subscriptions: the database, the API, the pause for a company that has not paid and the workflows must agree.

No database needed: these read the source. The rules with fixed dates are in test_billing_logic.py, the behaviour on a real database in
test_billing_postgres.py.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"
MIGRATION = (APP / "migrations" / "versions" / "0010_subscriptions.py").read_text(encoding="utf-8")
ROUTES = (APP / "features" / "billing.py").read_text(encoding="utf-8")
GATE = (APP / "billing_gate.py").read_text(encoding="utf-8")
STORE = (APP / "billing_db.py").read_text(encoding="utf-8")
LOGIC = (APP / "billing_logic.py").read_text(encoding="utf-8")
API_APP = (APP / "api_app.py").read_text(encoding="utf-8")
MAIN = (APP / "main.py").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def t_count(text, needle):
    return text.count(needle)


def test_the_migration_adds_the_three_tables_after_0009_and_changes_nothing_else():
    assert 'revision = "0010"' in MIGRATION and 'down_revision = "0009"' in MIGRATION
    assert MIGRATION.count("CREATE TABLE ") == 3
    for table in ("billing_config", "company_subscriptions", "billing_invoices"):
        assert f"CREATE TABLE {table} (" in MIGRATION and f"DROP TABLE {table}" in MIGRATION.split("def downgrade")[1]
    assert "ALTER TABLE" not in MIGRATION, "no existing table is changed"
    assert "CONSTRAINT billing_config_single_row CHECK (id = 1)" in MIGRATION, "one row of settings"
    assert "INSERT INTO billing_config (id) VALUES (1)" in MIGRATION
    assert "enabled boolean DEFAULT false NOT NULL" in MIGRATION, "everything is off until a super administrator switches it on"
    assert "FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE" in MIGRATION
    assert t_count(MIGRATION, "billing_period IN ('monthly', 'quarterly', 'yearly')") == 2, "a subscription and an invoice name one of the three periods"
    assert "CHECK (status IN ('open', 'paid', 'void'))" in MIGRATION
    assert "WHERE status <> 'void'" in MIGRATION, "a cancelled period can be invoiced again"
    assert "(status = 'paid') = (paid_at IS NOT NULL AND paid_method IS NOT NULL)" in MIGRATION, "paid means paid_at and a method"


def test_no_card_or_bank_detail_is_stored_anywhere():
    for forbidden in ("card_number", "cvv", "cvc", "expiry", "iban", "account_number", "pan "):
        assert forbidden not in MIGRATION.lower() and forbidden not in STORE.lower(), forbidden
    assert "paid_reference character varying(120)" in MIGRATION, "only a short reference text, such as a transfer number"


def test_every_route_exists_with_the_roles_of_the_design():
    expected = (("get", "/api/v1/billing/status"), ("get", "/api/v1/billing/invoices"), ("put", "/api/v1/billing/plan"),
                ("post", "/api/v1/billing/cancel"), ("post", "/api/v1/billing/resume"), ("get", "/api/v1/billing/config"),
                ("put", "/api/v1/billing/config"), ("get", "/api/v1/billing/companies"), ("put", "/api/v1/billing/companies/{company_id}"),
                ("post", "/api/v1/billing/invoices/{invoice_id}/mark-paid"), ("post", "/api/v1/billing/invoices/{invoice_id}/void"))
    for method, path in expected:
        assert f"@app.{method}('{path}')" in ROUTES, (method, path)
    assert len(re.findall(r"^@app\.", ROUTES, re.M)) == len(expected), "no route outside the list"
    assert "COMPANY_ROLES = ('company_admin', 'fleet_manager', 'representative')" in ROUTES
    assert "CHANGE_ROLES = ('company_admin',)" in ROUTES, "only the company administrator chooses a period or cancels"
    for name in ("billing_get_config", "billing_set_config", "billing_companies", "billing_set_company", "billing_mark_paid", "billing_void_invoice"):
        handler = ROUTES.split(f"def {name}(")[1].split("\n@app.")[0]
        assert "allow(user, 'super_admin')" in handler, f"{name}: the super administrator only"
    for name in ("billing_set_plan", "billing_cancel", "billing_resume"):
        handler = ROUTES.split(f"def {name}(")[1].split("\n@app.")[0]
        assert "allow(user, 'super_admin', *CHANGE_ROLES)" in handler and handler.index("allow(") < handler.index("_company(") < handler.index("_need_billing_on("), name


def test_changing_things_is_audited_with_who_and_what_and_never_the_payment_reference():
    for action in ("billing.config_set", "billing.company_set", "billing.plan_set", "billing.cancel", "billing.resume", "billing.invoice_paid",
                   "billing.invoice_void"):
        assert f"'{action}'" in ROUTES
    paid = ROUTES.split("def billing_mark_paid(")[1].split("\n@app.")[0]
    audit_call = paid[paid.index("audit("):paid.index("store.run_cycle")]
    assert "reference" not in audit_call, "the free text reference stays out of the audit trail"


def test_the_pause_is_one_global_check_that_only_looks_at_changes_by_managers_of_a_company():
    assert "from .billing_gate import billing_gate" in API_APP and "dependencies=[Depends(billing_gate)]" in API_APP
    assert 'CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})' in GATE
    assert 'OPEN_PREFIXES = ("/api/v1/auth/", "/api/v1/account/", "/api/v1/billing/")' in GATE, "sign in, own account and billing are never paused"
    roles = re.search(r"CHECKED_ROLES = frozenset\(\{(.*?)\}\)", GATE).group(1)
    assert "driver" not in roles and "super_admin" not in roles, "drivers keep recording and the super administrator is never paused"
    assert "raise HTTPException(402, LOCKED_MESSAGE)" in GATE
    assert "company_id is None" in GATE
    for forbidden in ("from .api_app", "from .features", "import features"):
        assert forbidden not in GATE and forbidden not in STORE, f"the check and the store never import the application ({forbidden})"


def test_the_rules_decide_everything_and_the_store_only_fetches_and_stores():
    for forbidden in ("fastapi", "sqlalchemy", "pydantic", "datetime.now", "utcnow", "import os", "random"):
        assert forbidden not in LOGIC, f"billing_logic.py stays pure: {forbidden}"
    for rule in ("def standing(", "def next_invoice_period(", "def quote(", "def clean_config_changes("):
        assert rule in LOGIC
        assert rule not in STORE and rule not in ROUTES
    assert "bl.standing(" in STORE and "bl.next_invoice_period(" in STORE and "bl.quote(" in STORE
    assert not re.search(r'f"[^"]*\b(SELECT|INSERT|UPDATE|DELETE)\b', STORE), "no SQL is assembled from text"


def test_billing_is_off_until_a_super_administrator_switches_it_on():
    assert "enabled: bool = False" in LOGIC
    assert "if not config.enabled:" in STORE.split("def standing_of_company")[1].split("def ")[0]
    assert "Billing is not switched on." in ROUTES


def test_the_routes_are_loaded_and_the_tests_are_run_by_the_workflows():
    assert "from .features import billing  # noqa: F401" in MAIN
    assert "--ignore=backend/test_billing_postgres.py" in CI and CI.count("backend/test_billing_postgres.py") >= 2


# ---------------------------------------------------------------- the dashboard pages

WEB = ROOT / "web"
UI = (WEB / "src" / "billingUi.ts").read_text(encoding="utf-8")
PAGES = {name: (WEB / "src" / name).read_text(encoding="utf-8") for name in ("Billing.tsx", "BillingCompany.tsx", "BillingAdmin.tsx", "BillingBanner.tsx")}
APP_TSX = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github" / "workflows" / "web-ui-browser.yml").read_text(encoding="utf-8")


def _route_patterns():
    """The billing routes as regular expressions (a {name} in the path matches a number or a ${...} of the page)."""
    out = set()
    for _method, path in re.findall(r"@app\.(get|put|post)\('(/api/v1/billing[^']*)'\)", ROUTES):
        out.add("^" + re.sub(r"\\\{[a-z_]+\\\}", r"(\\d+|\\$\\{[^}]+\\})", re.escape(path)) + "$")
    return out


def test_every_path_the_pages_call_is_a_route_that_exists():
    patterns = [re.compile(p) for p in _route_patterns()]
    called = set()
    for name, source in PAGES.items():
        for path in re.findall(r"""['`](/api/v1/billing[^'`?]*)""", source):
            called.add(path)
            assert any(p.match(path) for p in patterns), f"{name} calls {path}, which no route answers"
    for needed in ("/api/v1/billing/status", "/api/v1/billing/invoices", "/api/v1/billing/plan", "/api/v1/billing/cancel", "/api/v1/billing/resume",
                   "/api/v1/billing/config", "/api/v1/billing/companies"):
        assert needed in called, f"no page calls {needed}"
    assert any(p.startswith("/api/v1/billing/invoices/${") and p.endswith("/mark-paid") for p in called)
    assert any(p.startswith("/api/v1/billing/invoices/${") and p.endswith("/void") for p in called)


def test_the_limits_words_and_choices_of_the_pages_equal_the_servers():
    from app import billing_logic as rules

    limits = dict(re.findall(r"(\w+): (\d+)", re.search(r"export const LIMITS = \{(.*?)\} as const", UI).group(1)))
    assert int(limits["price"]) == rules.MAX_PRICE
    assert int(limits["discount"]) == rules.MAX_DISCOUNT and int(limits["tax"]) == rules.MAX_TAX
    assert (int(limits["trial_days"]), int(limits["grace_days"]), int(limits["invoice_lead_days"])) == (365, 90, 60), "the same bounds as clean_config_changes"
    for needle in ("whole_days(value, 0, 365,", "whole_days(value, 0, 90,", "whole_days(value, 0, 60,"):
        assert needle in LOGIC
    assert tuple(re.findall(r"'(\w+)'", re.search(r"export const PERIODS = \[(.*?)\]", UI).group(1))) == rules.PERIODS
    assert tuple(re.findall(r"'(\w+)'", re.search(r"export const PAY_METHODS = \[(.*?)\]", UI).group(1))) == rules.PAYMENT_METHODS
    for what, length in (("REFERENCE_MAX", 120), ("REASON_MAX", 300), ("NOTE_MAX", 300)):
        assert f"export const {what} = {length};" in UI
    assert "ref) > 120" in LOGIC.replace("len(ref) > 120", "ref) > 120") and "len(text) > 300" in LOGIC
    # every standing the server can report has words, in both languages
    words = re.search(r"const STATUS_TEXT.*?\n\};", UI, re.S).group(0)
    for status in rules.STATUSES:
        assert re.search(rf"\b{status}: \{{ en: '[^']+', ar: '[^']+' \}}", words), status


def test_the_server_refusal_that_pauses_changes_is_recognised_by_the_page():
    assert "subscription of this company has ended" in rules_locked_message()
    assert "subscription of this company has ended" in UI, "failureText finds the server's own sentence"
    assert "if(r.status===402){setBillingTick(t=>t+1);throw new Error(lockedMessage(lang));}" in APP_TSX


def rules_locked_message():
    from app import billing_logic as rules

    return rules.LOCKED_MESSAGE


def test_the_menu_entry_and_the_banner_are_for_the_right_roles():
    assert "const canSeeBilling=['super_admin','company_admin','fleet_manager','representative'].includes(me.role);" in APP_TSX
    assert "const isCompanyManager=['company_admin','fleet_manager','representative'].includes(me.role);" in APP_TSX
    assert "{isCompanyManager&&<BillingBanner " in APP_TSX, "the banner is for the managers of a company (the super administrator is never paused)"
    assert "n.id!=='billing'||canSeeBilling" in APP_TSX and "'users','billing','settings','change-log','my-account'" in APP_TSX
    assert "tab==='billing'&&canSeeBilling&&<Billing " in APP_TSX
    # the roles the page offers each action to are the ones the server allows
    company = PAGES["BillingCompany.tsx"]
    assert "const canChange = admin || role === 'company_admin';" in company and "CHANGE_ROLES = ('company_admin',)" in ROUTES
    assert "const canSeeInvoices = admin || role === 'company_admin' || role === 'fleet_manager';" in company
    assert "allow(user, 'super_admin', 'company_admin', 'fleet_manager')" in ROUTES.split("def billing_invoices(")[1].split("\n@app.")[0]
    assert "if (role === 'super_admin') return <BillingAdmin" in PAGES["Billing.tsx"]


def test_the_pages_never_hold_a_card_or_a_secret_and_never_work_out_the_standing_themselves():
    for name, source in {**PAGES, "billingUi.ts": UI}.items():
        for forbidden in ("card_number", "cvv", "cvc", "localStorage", "sessionStorage", "dangerouslySetInnerHTML"):
            assert forbidden not in source, f"{name}: {forbidden}"
    for rule in ("trial_end(", "next_invoice_period(", "def standing", "Date.now()", "new Date()"):
        assert rule not in UI, f"billingUi.ts must only show what the server sent ({rule})"
    assert "Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Riyadh'" in UI


def test_the_workflow_runs_the_browser_check_and_the_tests_run_in_plain_node():
    assert "run: node scripts/check-billing.mjs" in WORKFLOW and "name: Subscription pages work in a real browser" in WORKFLOW
    assert "Subscription" in WORKFLOW.split("name: Web UI in a real browser")[1].split("jobs:")[0], "the header comment of the workflow mentions it"
    assert (WEB / "tests" / "billing.test.ts").exists()
    check = (WEB / "scripts" / "check-billing.mjs").read_text(encoding="utf-8")
    assert "['paid'," in check and "['layout'," in check, "the two control runs that must fail"
