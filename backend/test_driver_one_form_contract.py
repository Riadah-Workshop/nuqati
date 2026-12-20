"""Dashboard: ONE page adds a driver and edits a driver (web/src/DriverEditPage.tsx, rules in web/src/driverFormUi.ts, opened from App.tsx).

No database or browser needed: these read the source. What each field does in a browser is checked by web/scripts/check-driver-form.mjs
("Web UI in a real browser" workflow), the rules by web/tests/driver_form.test.ts, the server by test_account_type_postgres.py and the
driver tests that call /api/v1/drivers/onboard.

Why these pins: before, "+ Add driver" was a separate small form inside App.tsx (with its own boxes, rules and even a test name already
typed in) and the editor was another page with its own boxes and rules. Two places meant two sets of rules that drift. Now there is one,
and what it sends is exactly what the server's two routes accept.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "src"
FORM = (WEB / "driverFormUi.ts").read_text(encoding="utf-8")
EDITOR = (WEB / "DriverEditPage.tsx").read_text(encoding="utf-8")
APP = (WEB / "App.tsx").read_text(encoding="utf-8")
DIRECTORY = (ROOT / "backend" / "app" / "features" / "directory.py").read_text(encoding="utf-8")
RECORDS = (ROOT / "backend" / "app" / "features" / "admin_records.py").read_text(encoding="utf-8")
AUTH = (ROOT / "backend" / "app" / "features" / "auth_accounts.py").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
BROWSER = (ROOT / ".github" / "workflows" / "web-ui-browser.yml").read_text(encoding="utf-8")


def _fields(source: str, cls: str) -> set[str]:
    body = source.split(f"class {cls}(BaseModel):", 1)[1].split("\n\n", 1)[0]
    return set(re.findall(r"^\s{4}(\w+):", body, re.M))


def _type_keys(name: str) -> set[str]:
    body = FORM.split(f"export type {name} = {{", 1)[1].split("};", 1)[0]
    return set(re.findall(r"^\s+(\w+)\??:", body, re.M))


def test_adding_sends_exactly_the_fields_the_server_accepts_for_a_new_driver():
    server = _fields(DIRECTORY, "DriverOnboarding")
    assert _type_keys("DriverCreateBody") == server
    returned = FORM.split("export function createBody", 1)[1].split("\n}\n", 1)[0]
    sent = set(re.findall(r"^\s+(\w+):", returned.split("return {", 1)[1], re.M))
    sent |= set(re.findall(r"\{ (\w+): form\.\w+ \}", returned))   # sent only when chosen (the city, 20 December 2026)
    assert sent == server, sent ^ server


def test_editing_sends_only_fields_the_server_accepts_for_a_driver_change_and_never_a_company_transfer():
    server = _fields(RECORDS, "DriverEdit") - {"company_id"}
    assert _type_keys("DriverUpdateBody") == server
    changed = set(re.findall(r"changes\.(\w+) =", FORM))
    assert changed == server, "every field the person can change is sent, nothing else (a company transfer is a separate workflow)"
    assert "company_id" not in FORM.split("export function updateBody", 1)[1].split("\n}\n", 1)[0]
    assert "Company transfer requires a separate audited workflow" in RECORDS
    assert "/api/v1/drivers/${editingDriver}`,{method:'PATCH'" in APP


def test_the_limits_in_the_form_are_the_limits_of_the_server():
    # POST /api/v1/drivers/onboard
    assert re.search(r"full_name: str = Field\(min_length=2,max_length=160\)", DIRECTORY)
    assert re.search(r"phone: str = Field\(min_length=8,max_length=40\)", DIRECTORY)
    assert re.search(r"id_number: str = Field\(min_length=4,max_length=40\)", DIRECTORY)
    assert re.search(r"site_name: str = Field\(default='',max_length=160\)", DIRECTORY)
    # December 2026: a driver's password is 8 or more with letters and numbers (app/driver_password.py, test_driver_password.py)
    assert re.search(r"initial_password: str = Field\(min_length=8,max_length=128\)", DIRECTORY)
    assert "len(site_name)<2" in DIRECTORY
    for constant, value in (("MIN_NAME", 2), ("MAX_NAME", 160), ("MAX_PHONE", 40), ("MIN_ID_NUMBER", 4), ("MAX_ID_NUMBER", 40),
                            ("MIN_SITE", 2), ("MAX_SITE", 160), ("MIN_PASSWORD", 8), ("MAX_PASSWORD", 128)):
        assert f"export const {constant} = {value};" in FORM, constant
    # PATCH /api/v1/drivers/{id}
    assert re.search(r"full_name: str \| None = Field\(default=None,min_length=2,max_length=160\)", RECORDS)
    assert re.search(r"phone: str \| None = Field\(default=None,max_length=40\)", RECORDS)
    assert re.search(r"id_number: str \| None = Field\(default=None,min_length=1,max_length=40\)", RECORDS)
    assert re.search(r"site_name: str \| None = Field\(default=None,min_length=1,max_length=160\)", RECORDS)
    # the boxes stop typing the server would refuse
    for needle in ("minLength={MIN_NAME} maxLength={MAX_NAME} value={form.name}", "maxLength={MAX_PHONE} value={form.phone}",
                   "maxLength={MAX_ID_NUMBER} value={form.idNumber}", "maxLength={MAX_SITE} value={form.site}",
                   "minLength={MIN_PASSWORD} maxLength={MAX_PASSWORD}"):
        assert needle in EDITOR, needle


def test_the_phone_rule_is_the_servers_rule():
    assert "if not phone.startswith('+') or not phone[1:].isdigit() or not 9<=len(phone[1:])<=15" in DIRECTORY
    assert "digits.length >= 9 && digits.length <= 15" in FORM
    # the same four steps of normalisation, in the same order
    server = AUTH.split("def normalize_phone", 1)[1].split("return p", 1)[0]
    assert server.index("startswith('00')") < server.index("startswith('05')") < server.index("startswith('966')")
    client = FORM.split("export function normalizePhone", 1)[1].split("return p;", 1)[0]
    assert client.index("startsWith('00')") < client.index("startsWith('05')") < client.index("startsWith('966')")
    assert "'+966' + p.slice(1)" in client and "p.length === 10" in client and "p.length === 12" in client


def test_a_site_is_asked_for_only_when_the_account_is_a_company_and_never_sent_for_an_individual():
    assert "if account.account_type!='individual' and len(site_name)<2" in DIRECTORY
    assert "site_name: needsSite ? form.site.trim() : ''" in FORM
    assert "if (needsSite && form.site.trim() !== details.site_name) changes.site_name" in FORM
    assert "{needsSite&&<label>" in EDITOR
    assert "needsSite={siteRequired(activeAccount)}" in APP, "adding: from the account the top bar has selected"
    assert "needsSite={siteRequired(companies.find(c=>c.id===d.company_id))}" in APP, "editing: from the driver's own account"


def test_there_is_one_page_for_both_and_the_old_inline_form_is_gone():
    assert "<DriverEditPage key=\"new-driver\" initialKind={tab==='passengers'?'passenger':'driver'} driver={null} details={null}" in APP, "adding opens the editor with no driver"
    assert "onCreate={createDriverFromEditor}" in APP
    assert "<DriverEditPage key={d.id} driver={d} details={details}" in APP, "editing opens the same editor with the driver"
    for old in ("addDriver", "setDriverName", "setDriverPhone", "setDriverIdNumber", "setDriverSite", "setDriverVehicle", "setDriverInitialPassword",
                "driverInitialPassword", "Add Driver + Enable Login"):
        assert old not in APP, f"{old}: the separate add form was removed"
    assert "سائق تجريبي" not in APP, "a new driver starts with an empty name, not a test name"
    listing = APP.split("(tab==='drivers'||tab==='passengers') && (creatingDriver", 1)[1].split("{tab==='mobile-diagnostics'", 1)[0]
    assert "className=\"entry-form\"" not in listing, "no second form on the driver list"
    assert "onClick={beginDriverCreate}" in listing
    # the server lets exactly these three roles onboard a driver, and only those see the button
    assert "allow(user,'super_admin','company_admin','fleet_manager')" in DIRECTORY.split("def onboard_driver", 1)[1][:200]
    assert "(me.role==='super_admin'||me.role==='company_admin'||me.role==='fleet_manager')&&<button type=\"button\" className=\"primary\"" in listing


def test_adding_posts_to_the_onboard_route_and_refreshes_and_closes_like_editing_does():
    creator = APP.split("async function createDriverFromEditor", 1)[1].split("\n  }\n", 1)[0]
    assert "request('/api/v1/drivers/onboard',{method:'POST',body:JSON.stringify(driver)})" in creator
    assert "setCreatingDriver(false);await load();await loadDriverExtras();" in creator
    assert creator.index("request(") < creator.index("setCreatingDriver(false)"), "the page stays open when the server refuses"
    opener = APP.split("function beginDriverCreate()", 1)[1].split("\n  }\n", 1)[0]
    assert "Select a company in the top bar first" in opener
    assert "setCreatingDriver(false);setTab(d.kind==='passenger'?'passengers':'drivers')" in APP, "opening a driver closes the new-driver page"
    assert "(tab==='drivers'||tab==='passengers')&&editingDriver===null&&!creatingDriver&&<section className=\"nq-selection-toolbar\"" in APP


def test_the_editor_asks_before_throwing_work_away_and_shows_a_refusal_on_the_page():
    assert "if(changed&&!window.confirm(words.discard))return;" in EDITOR
    assert "setError(err instanceof Error?err.message:String(err))" in EDITOR
    assert "const problem=formProblem(driver,details,form,needsSite,lang);" in EDITOR
    assert EDITOR.index("formProblem(") < EDITOR.index("setBusy(true)"), "checked before anything is sent"
    assert "if(!changed||busy)return;" in EDITOR, "a double click cannot add the driver twice"


def test_the_temporary_password_is_typed_into_a_password_box_and_kept_nowhere():
    assert 'type="password" required minLength={MIN_PASSWORD} maxLength={MAX_PASSWORD} autoComplete="new-password"' in EDITOR
    for forbidden in ("localStorage", "sessionStorage", "console."):
        assert forbidden not in EDITOR and forbidden not in FORM, forbidden
    # nothing in the audit text or the list shows it: it only travels in the POST body
    assert "initial_password" not in APP.replace("JSON.stringify(driver)", "")
    # editing never carries a password (resetting one is its own section with its own route)
    assert "password" not in FORM.split("export function updateBody", 1)[1].split("\n}\n", 1)[0]


def test_the_vehicle_choice_is_limited_to_free_vehicles_of_the_same_company_in_both_modes():
    assert "eligibleVehicles(vehicles,companyId,driver?driver.id:null,currentVehicle)" in EDITOR
    assert "Vehicle is already assigned to a driver" in DIRECTORY
    assert "Choose a vehicle from the same company" in DIRECTORY
    assert "Select a vehicle in the same company" in RECORDS


def test_a_new_driver_has_no_status_box_and_no_phone_sign_in_controls_because_nothing_exists_yet():
    assert "{!creating&&<fieldset className=\"nq-ve-locked\" disabled={cityOnly}><section className=\"nq-ve-section\" id=\"nq-driver-access\">" in EDITOR
    assert "{!creating&&canManageAccess&&<section" in EDITOR
    assert "{creating&&<section className=\"nq-ve-section\" id=\"nq-driver-signin\">" in EDITOR
    assert "{!creating&&<span className=\"nq-ve-availability\">" in EDITOR


def test_the_form_module_has_no_imports_and_the_tests_run_in_ci():
    assert not re.search(r"^\s*import\s", FORM, re.M), "no imports, so plain Node can test it"
    for forbidden in ("fetch(", "localStorage", "sessionStorage", "document.", "window."):
        assert forbidden not in FORM, forbidden
    assert "node --experimental-strip-types --disable-warning=ExperimentalWarning --test tests/*.test.ts" in CI
    assert (ROOT / "web" / "tests" / "driver_form.test.ts").exists()
    assert "node scripts/check-driver-form.mjs" in BROWSER


def test_every_text_has_both_languages_and_the_arabic_is_not_a_copy_of_the_english():
    block = FORM.split("export function modeText", 1)[1]
    pairs = re.findall(r"(\w+): ar\s*\?\s*'([^']+)'\s*:\s*'([^']+)'", block)
    assert len(pairs) >= 16, len(pairs)
    for key, arabic, english in pairs:
        assert arabic != english, key
        assert re.search(r"[؀-ۿ]", arabic), key
