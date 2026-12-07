"""The "Invoices and warranty" section of Maintenance (web/src/ServiceRecords.tsx, serviceRecordsUi.ts, service-records.css, App.tsx).

No browser needed: these read the TypeScript source. They keep the screen wired to routes that exist, keep its limits equal to the
server's (a drift would make the form accept what the server refuses, or refuse what it accepts), keep invoices out of storage and
away from unauthenticated links, and stop the tour contract from drifting (the sidebar keeps exactly six groups). The rules the
form uses are tested in plain Node (web/tests/service_records.test.ts); the screen itself runs in real Chrome in the "Web UI in a
real browser" workflow (web/scripts/check-service-records.mjs).
"""
import re
from pathlib import Path

from app import service_records_logic as server

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "web" / "src"
APP = (SRC / "App.tsx").read_text(encoding="utf-8")
SCREEN = (SRC / "ServiceRecords.tsx").read_text(encoding="utf-8")
LOGIC = (SRC / "serviceRecordsUi.ts").read_text(encoding="utf-8")
CSS = (SRC / "service-records.css").read_text(encoding="utf-8")
FEATURE = (ROOT / "backend" / "app" / "features" / "service_records.py").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github" / "workflows" / "web-ui-browser.yml").read_text(encoding="utf-8")


def _number(name: str) -> int:
    found = re.search(rf"export const {name} = ([\d_]+)", LOGIC)
    assert found, f"{name} is not exported by serviceRecordsUi.ts"
    return int(found.group(1).replace("_", ""))


def _list(name: str) -> list[str]:
    found = re.search(rf"export const {name} = \[([^\]]*)\]", LOGIC)
    assert found, f"{name} is not exported by serviceRecordsUi.ts"
    return re.findall(r"'([^']+)'", found.group(1))


def _served() -> set[str]:
    """The manager routes of the feature module (not the driver's /mobile/ ones), {params} normalised."""
    return {re.sub(r"\{[^}]+\}", "{}", m.group(1)) for m in re.finditer(r"@app\.(?:get|post)\('(/api/v1/service-records[^']*)'", FEATURE)}


def test_every_request_the_screen_makes_is_a_real_manager_route():
    served = _served()
    assert len(served) >= 4, "no routes found: the pattern in this test is out of date"
    called = {re.sub(r"\$\{[^}]+\}", "{}", m.group(0)) for m in re.finditer(r"/api/v1/service-records[^`'\"?]*", SCREEN)}
    assert called, "the screen makes no API calls?"
    for path in called:
        assert path in served, f"{path} is not served by service_records.py"
    assert "/mobile/" not in SCREEN, "the dashboard uses the manager routes only; the driver's routes are for the app"
    # what it can do: list, record, add files, download a file, void. It can never delete a record or a file.
    for needle in ("'/api/v1/service-records' + scopeQuery", "/attachments`, { method: 'POST'", "/void`, { method: 'POST'"):
        assert needle in SCREEN, needle
    assert "DELETE" not in SCREEN, "a record is voided with a reason, never deleted"


def test_the_limits_are_the_servers_limits():
    assert _number("MAX_FILE_BYTES") == server.MAX_ATTACHMENT_BYTES
    assert _number("MAX_FILES_PER_REQUEST") == server.MAX_ATTACHMENTS_PER_REQUEST
    assert _number("MAX_FILES_PER_RECORD") == server.MAX_ATTACHMENTS_PER_RECORD
    assert _number("DETAIL_MAX") == server.DETAIL_MAX
    assert _number("REASON_MAX") == server.REASON_MAX
    assert _number("WARRANTY_MAX_MONTHS") == server.WARRANTY_MAX_MONTHS
    assert _number("OLDEST_YEARS") == server.OLDEST_YEARS
    assert _number("MAX_ODOMETER_KM") == server.MAX_ODOMETER_KM
    assert sorted(_list("KINDS")) == sorted(server.KINDS), "the form must offer exactly the services the server knows"
    assert sorted(_list("CATEGORIES")) == sorted(server.CATEGORIES)
    assert set(re.search(r"ACCEPT = '([^']+)'", LOGIC).group(1).split(",")) == set(server.MIME_TYPES)
    assert server.EXPIRING_DAYS == 30 and "Ends within 30 days" in LOGIC, "the screen words the server's 30-day 'expiring' window"


def test_the_form_shows_every_status_and_service_the_server_can_send():
    for status in ("none", "active", "expiring", "expired"):
        assert re.search(rf"\b{status}: \{{ en:", LOGIC), f"no text for the warranty status {status}"
    for kind in server.KINDS:
        assert f"{kind}: {{ en:" in LOGIC, f"no text for {kind}"
    # the server's own words for the flags the screen relies on
    for field in ("needs_invoice", "warranty_status", "recorded_by_role", "void_reason", "driver_name", "voided"):
        assert field in FEATURE, f"the server no longer sends {field}"
        assert field in LOGIC or field in SCREEN, f"the screen does not use {field}"


def test_the_section_is_in_maintenance_for_the_three_dashboard_roles_only():
    compact = APP.replace(" ", "")
    assert "import ServiceRecords from './ServiceRecords'" in APP
    assert "'service-records'|" in compact, "the section belongs to the maintenance section union"
    assert "canService=['super_admin','company_admin','fleet_manager'].includes(me.role)" in compact
    # December 2026: it is a page under the "Service history" tab
    assert "...(canService?[['service-records'," in compact, "the menu entry is hidden from other roles"
    assert "maintenanceSection==='service-records'&&canService&&<ServiceRecords" in compact, "it must also be refused when rendering"
    assert re.search(r"<ServiceRecords key=\{`\$\{activeCompanyId\}-\$\{maintenanceVehicle\}`\}[^>]*companyId=\{activeCompanyId\}", APP), \
        "it must remount when the company or the vehicle changes"
    assert "vehicleId={maintenanceVehicle}" in APP and "token={token}" in APP and "api={API}" in APP


def test_sidebar_still_has_the_six_tour_groups():
    groups = re.search(r"\(\[(\[.*?\])\] as const\)\.map\(\(ids,index\)", APP, flags=re.S)
    assert groups, "the sidebar group list moved"
    assert len(re.findall(r"\[(?:'[a-z-]+',?)+\]", groups.group(1))) == 6, "the guided tour has one step per group: do not add a group"


def test_invoices_are_fetched_with_the_login_token_and_never_kept_or_linked():
    assert "Authorization: `Bearer ${token}`" in SCREEN and "cache: 'no-store'" in SCREEN, "a file is downloaded with the token, never from a plain link"
    assert "window.open(" not in SCREEN and "href={`${api}" not in SCREEN, "no address that works without the token"
    assert "localStorage" not in SCREEN and "sessionStorage" not in SCREEN, "invoices are never kept in the browser"
    assert "dangerouslySetInnerHTML" not in SCREEN and ".innerHTML" not in SCREEN, "typed text is shown as plain text only"
    assert SCREEN.count("URL.revokeObjectURL") >= 3, "every blob address is released (preview replaced, closed, page left, download done)"
    assert "createImageBitmap" in SCREEN and "bitmap.close()" in SCREEN


def test_a_photo_is_made_smaller_and_a_big_pdf_is_refused_before_anything_is_sent():
    assert "shrinkPlan(" in SCREEN and "SHRINK_ATTEMPTS" in SCREEN and "'image/jpeg'" in SCREEN
    assert "fileProblem" in LOGIC and "MAX_PHOTO_INPUT_BYTES" in LOGIC
    # the save button and the upload button are guarded by the same rules the tests cover
    assert "recordProblem(" in SCREEN and "filesProblem(" in SCREEN and "voidProblem(" in SCREEN
    assert "disabled={!!problem || !!pickedProblem || busy}" in SCREEN
    assert "disabled={busy || !reason.trim()}" in SCREEN, "voiding needs a written reason"


def test_a_slow_answer_for_the_previous_vehicle_cannot_replace_the_current_list():
    assert "latest.current" in SCREEN and "mine !== latest.current" in SCREEN


def test_both_languages_and_right_to_left_layout():
    assert "dir={ar ? 'rtl' : 'ltr'}" in SCREEN
    assert "lang === 'ar'" in SCREEN and "ar ? '" in SCREEN
    for physical in ("margin-left", "margin-right", "padding-left", "padding-right", "text-align:left", "text-align:right", "left:", "right:", "float:"):
        assert physical not in CSS.replace(" ", ""), f"{physical} breaks the Arabic layout; use logical properties"
    assert "margin-inline-start" in CSS


def test_logic_module_has_no_imports_so_plain_node_can_test_it():
    assert not re.search(r"^\s*(import|export \* from|export \{[^}]*\} from)\b", LOGIC, flags=re.M), "serviceRecordsUi.ts must stay import-free"


def test_browser_workflow_runs_the_screen_check():
    assert "node scripts/check-service-records.mjs" in WORKFLOW
    check = (ROOT / "web" / "scripts" / "check-service-records.mjs").read_text(encoding="utf-8")
    for control in ("'photo'", "'void'", "'layout'"):
        assert control in check, f"the control run {control} is missing: a check that cannot fail proves nothing"
