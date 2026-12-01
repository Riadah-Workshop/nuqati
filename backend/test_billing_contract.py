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
