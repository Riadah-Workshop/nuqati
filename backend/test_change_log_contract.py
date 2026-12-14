"""The change log (December 2026): what changed in the database and who changed it. Source checks.

The rows are written by PostgreSQL triggers (migration 0017), the API states the signed-in account for each transaction
(app/change_log.py), `GET /api/v1/change-log` reads them and the dashboard has a page for it. docs/CHANGE_LOG.md describes all of it,
and this test keeps that document's lists equal to the code. The behaviour is tested on PostgreSQL by test_change_log_postgres.py."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"
VERSIONS = APP / "migrations" / "versions"
SQL = (VERSIONS / "0017_change_log.sql").read_text(encoding="utf-8")
MIGRATION = (VERSIONS / "0017_change_log.py").read_text(encoding="utf-8")
MODULE = (APP / "change_log.py").read_text(encoding="utf-8")
VIEW = (APP / "features" / "change_log_view.py").read_text(encoding="utf-8")
AUTH = (APP / "auth.py").read_text(encoding="utf-8")
MIGRATE = (APP / "migrate.py").read_text(encoding="utf-8")
DOC = (ROOT / "docs" / "CHANGE_LOG.md").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
WEB = ROOT / "web" / "src"
PAGE = (WEB / "ChangeLog.tsx").read_text(encoding="utf-8")
WORDS = (WEB / "changeLogUi.ts").read_text(encoding="utf-8")
DASHBOARD = (WEB / "App.tsx").read_text(encoding="utf-8")


def excluded_tables() -> set[str]:
    """The list as the newest revision that replaces it leaves it (0017 made it; 0028 and 0030 made it longer)."""
    body = SQL[SQL.index("CREATE FUNCTION nuqati_change_log_excluded()"):]
    body = body[:body.index("$$;")]
    names = set(re.findall(r"'([a-z_]+)'", body))
    for path in sorted(VERSIONS.glob("0*.py")):
        text = path.read_text(encoding="utf-8")
        if "CREATE OR REPLACE FUNCTION nuqati_change_log_excluded()" in text and "EXCLUDED_NOW" in text:
            now = text[text.index("EXCLUDED_BEFORE = "):text.index("def _excluded")]
            names = set(re.findall(r"'([a-z_]+)'", now))
    return names


def every_table() -> set[str]:
    names = set()
    for path in list(VERSIONS.glob("*.sql")) + list(VERSIONS.glob("*.py")):
        names |= set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(?:public\.)?([a-z_]+)", path.read_text(encoding="utf-8")))
    return names - {"ci_probe"}


def documented(heading: str) -> set[str]:
    section = DOC[DOC.index(heading):]
    section = section[:section.index("\n## ", 5)] if "\n## " in section[5:] else section
    return set(re.findall(r"`([a-z_]+)`", section))


def test_this_is_the_newest_revision_and_ci_expects_it():
    newest = sorted(p.name[:4] for p in VERSIONS.glob("0*.py"))[-1]
    assert newest == "0030", "a new revision was added: move the pins in ci.yml and the expectations of this test"
    assert 'revision = "0017"' in MIGRATION and 'down_revision = "0016"' in MIGRATION
    assert CI.count(f'= "{newest}"') >= 3
    assert "|change_log|road_|account_deletion' added.txt" in CI, "the log's table, functions and triggers are on the list of objects an adopted database may gain"
    assert "backend/test_change_log_postgres.py" in CI
    probe = f"{int(newest) + 1:04d}"
    assert f'down_revision = "{newest}"' in CI and f'revision = "{probe}"' in CI


def test_every_table_is_logged_or_excluded_with_a_reason_in_the_document():
    tables, excluded = every_table(), excluded_tables()
    assert len(tables) >= 55
    logged = tables - excluded
    assert documented("## 3. What is recorded") >= logged, sorted(logged - documented("## 3. What is recorded"))
    assert documented("## 4. What is not recorded") >= (excluded & tables), sorted((excluded & tables) - documented("## 4. What is not recorded"))
    assert not (documented("## 3. What is recorded") & excluded), "a table is listed as recorded and is excluded"
    # the choices that matter most
    for name in ("companies", "users", "drivers", "vehicles", "maintenance_schedules", "odometer_readings", "app_settings", "vehicle_service_records", "handover_assignments"):
        assert name in logged, name
    for name in ("driver_locations", "telematics_points", "trips", "driving_events", "security_audit", "user_mfa", "dashboard_account_tokens", "change_log"):
        assert name in excluded, name


def test_the_trigger_hides_secrets_and_coordinates_and_cannot_break_a_change():
    value = SQL[SQL.index("CREATE FUNCTION nuqati_change_log_value"):SQL.index("-- The trigger.")]
    assert "(password|secret|token|hash|recovery|otp|latitude|longitude)" in value and "lower(col) IN ('lat', 'lng', 'lon')" in value
    assert "length(v #>> '{}') > 2000" in value
    row = SQL[SQL.index("CREATE FUNCTION nuqati_change_log_row()"):SQL.index("CREATE FUNCTION nuqati_change_log_excluded()")]
    assert "EXCEPTION WHEN OTHERS THEN" in row and "RAISE WARNING" in row, "a failure to log is a warning, never a failed change"
    assert "IF body - 'auth_version' - 'updated_at' = '{}'::jsonb THEN" in row, "an update that changed nothing (or only bookkeeping) is not logged"
    assert "current_setting('nuqati.actor_id', true)" in row and "session_user" in row
    assert "FOR EACH ROW EXECUTE FUNCTION nuqati_change_log_row(%L, %L, %L)" in SQL
    assert "RAISE EXCEPTION 'change_log is append-only'" in SQL and "BEFORE UPDATE OR DELETE ON change_log" in SQL and "BEFORE TRUNCATE ON change_log" in SQL
    assert SQL.rstrip().endswith("SELECT nuqati_change_log_attach();")


def test_the_api_states_the_account_for_each_transaction_and_never_for_longer():
    assert "set_config('nuqati.actor_id', :actor_id, true), set_config('nuqati.actor_label', :actor_label, true)" in MODULE, "transaction-local (true)"
    assert "@event.listens_for(Session, 'after_begin')" in MODULE and "connection.dialect.name == 'postgresql'" in MODULE
    assert "remember_actor(db,user,request)" in AUTH
    # the request's first transaction is already open when the account becomes known: it is stated at once, not only on the next begin
    assert "if open_on_postgres:\n        db.execute(_STATE_ACTOR, {'actor_id': actor[0], 'actor_label': actor[1]})" in MODULE
    assert re.search(r"_UPLOADS = re\.compile\(r'\^/api/v1/mobile/\(trips/\\d\+/\(sample\|samples\|safety-event\)\|tracking-heartbeat", MODULE)
    # a new table added by a later migration is attached without anyone remembering to
    assert MIGRATE.index('command.upgrade(alembic_config(), "head")') < MIGRATE.index("attach_change_log(engine)\n        return 0")
    assert "nuqati_change_log_attach()" in MIGRATE


def test_reading_is_for_admins_and_limited_to_their_company():
    assert "allow(user, 'super_admin', 'company_admin')" in VIEW and VIEW.count("allow(user, 'super_admin', 'company_admin')") == 2
    assert "company_id = tenant(user) if limited(user) else None" in VIEW and "platform_rows=user.role == 'super_admin'" in VIEW
    assert "from .features import change_log_view" in (APP / "main.py").read_text(encoding="utf-8")
    # no SQL is built from what the caller sends
    read = MODULE[MODULE.index("def read("):MODULE.index("def logged_tables")]
    assert "{where}" in read and all(piece in read for piece in (":table", ":row_id", ":action", ":actor", ":since", ":until", ":q", ":cid"))
    assert "f'" not in read.replace('f"""SELECT', "") and '.format(' not in read


def test_a_permanently_deleted_company_does_not_live_on_in_the_log():
    assert "def erase_company(db, company_id: int)" in MODULE and "DELETE FROM change_log WHERE company_id = :cid" in MODULE
    records = (APP / "features" / "admin_records.py").read_text(encoding="utf-8")
    assert records.index("change_log.erase_company(db,company_id)") < records.index("purge_company_records(db,company_id)\n        db.execute(delete(Company)")
    assert "IF current_setting('nuqati.change_log_off', true) = 'on' THEN" in SQL


def test_the_dashboard_has_the_page_for_admins():
    assert "{id:'change-log',emoji:'🧾',label:lang==='en'?'Change Log':'سجل التغييرات'" in DASHBOARD
    assert "['users','roles','billing','settings','change-log','my-account']] as const" in DASHBOARD
    assert "const canSeeChanges=me.role==='super_admin'||me.role==='company_admin';" in DASHBOARD and "(n.id!=='change-log'||canSeeChanges)" in DASHBOARD
    assert "{tab==='change-log'&&canSeeChanges&&<ChangeLog key={activeCompanyId} request={request} lang={lang}/>}" in DASHBOARD
    assert "request(`/api/v1/change-log?${q}`)" in PAGE and "request('/api/v1/change-log/tables')" in PAGE
    assert "fetch(" not in PAGE and "localStorage" not in PAGE
    # every logged table has words in both languages
    named = set(re.findall(r"^\s+(?:,\s*)?([a-z_]+): \['", WORDS, re.M)) | set(re.findall(r"[{,] ([a-z_]+): \['", WORDS))
    missing = (every_table() - excluded_tables()) - named
    assert not missing, sorted(missing)
    assert (ROOT / "web" / "tests" / "change_log.test.ts").exists()


def test_the_document_says_the_things_an_owner_needs():
    for piece in ("## 1. What it is", "## 2. Who is recorded", "## 3. What is recorded", "## 4. What is not recorded", "## 5. What is hidden",
                  "## 6. Reading it", "## 7. It cannot be edited", "## 8. How long it is kept", "## 9. Adding a table", "## 10. Limits",
                  "X-Nuqati-Company", "nuqati.change_log_prune", "session_user", "[hidden]"):
        assert piece in DOC, piece
    for other in ("ARCHITECTURE.md", "compliance/RETENTION_SCHEDULE.md"):
        assert "CHANGE_LOG.md" in (ROOT / "docs" / other).read_text(encoding="utf-8"), other
