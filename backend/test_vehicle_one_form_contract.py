"""Dashboard: ONE page adds a vehicle and edits a vehicle (web/src/VehicleEditPage.tsx, rules in web/src/vehicleFormUi.ts, opened from App.tsx).

No database or browser needed: these read the source. What each field does in a browser is checked by web/scripts/check-vehicle-form.mjs
("Web UI in a real browser" workflow), the rules by web/tests/vehicle_form.test.ts, the server by test_vehicle_class_postgres.py.

Why these pins: before, "Add a new vehicle" was a separate small form in App.tsx with its own boxes and rules, and the editor was another
page with its own. Two places meant two sets of rules that drift (a field added to one and forgotten in the other). Now there is one, and
what it sends is exactly what the server's two schemas accept.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "src"
FORM = (WEB / "vehicleFormUi.ts").read_text(encoding="utf-8")
EDITOR = (WEB / "VehicleEditPage.tsx").read_text(encoding="utf-8")
APP = (WEB / "App.tsx").read_text(encoding="utf-8")
SCHEMAS = (ROOT / "backend" / "app" / "schemas.py").read_text(encoding="utf-8")
RECORDS = (ROOT / "backend" / "app" / "features" / "admin_records.py").read_text(encoding="utf-8")
DIRECTORY = (ROOT / "backend" / "app" / "features" / "directory.py").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
BROWSER = (ROOT / ".github" / "workflows" / "web-ui-browser.yml").read_text(encoding="utf-8")


def _fields(source: str, cls: str) -> set[str]:
    body = source.split(f"class {cls}(BaseModel):", 1)[1].split("\n\n", 1)[0]
    return set(re.findall(r"^\s{4}(\w+):", body, re.M))


def _type_keys(name: str) -> set[str]:
    body = FORM.split(f"export type {name} = {{", 1)[1].split("};", 1)[0]
    return set(re.findall(r"^\s+(\w+)\??:", body, re.M))


def test_adding_sends_exactly_the_fields_the_server_accepts_for_a_new_vehicle():
    server = _fields(SCHEMAS, "VehicleCreate")
    assert _type_keys("VehicleCreateBody") == server
    returned = FORM.split("export function createBody", 1)[1].split("\n}\n", 1)[0]
    sent = set(re.findall(r"^\s+(\w+):", returned.split("return {", 1)[1], re.M))
    assert sent == server, sent ^ server


def test_editing_sends_only_fields_the_server_accepts_for_a_vehicle_change():
    assert _type_keys("VehicleUpdateBody") == _fields(RECORDS, "VehicleEdit")
    changed = set(re.findall(r"changes\.(\w+) =", FORM))
    assert changed == _fields(RECORDS, "VehicleEdit"), "every server field can be sent, nothing else"
    assert "'/api/v1/vehicles/${editingVehicleId}',{method:'PATCH'" in APP.replace("`", "'") or "/api/v1/vehicles/${editingVehicleId}`,{method:'PATCH'" in APP


def test_the_boxes_stop_the_typing_the_server_would_refuse():
    # server limits: plate 40, door 40, make/model 120 (a PATCH refuses more, a POST would store it)
    assert re.search(r"plate_number: str = Field\(min_length=1, max_length=40\)", SCHEMAS)
    assert re.search(r"door_number: str \| None = Field\(default=None, max_length=40\)", SCHEMAS)
    assert "maxLength={40} value={form.plate}" in EDITOR
    assert "maxLength={40} value={form.door}" in EDITOR
    # make and model are drop lists; what can be typed under "Other" (50 + space + 69) always fits the server's 120
    assert "maxLength={MAX_MAKE_OTHER} value={form.makeOther}" in EDITOR
    assert EDITOR.count("maxLength={MAX_MODEL_OTHER} value={form.modelOther}") == 2
    catalog = (WEB / "vehicleCatalog.ts").read_text(encoding="utf-8")
    other, model_other, total = (int(re.search(rf"export const {name} = (\d+)", catalog).group(1)) for name in ("MAX_MAKE_OTHER", "MAX_MODEL_OTHER", "MAX_MAKE_MODEL"))
    assert other + 1 + model_other == total == 120
    assert "max_length=120" in RECORDS.split("class VehicleEdit", 1)[1].split("make_model", 1)[1][:60]
    # the year is a drop list of 1990-2040 (plus an older or newer year already stored); the page still refuses what the server would
    assert "<select value={form.year}" in EDITOR and "yearOptions(" in EDITOR
    assert "MIN_YEAR = 1900" in FORM and "MAX_YEAR = 2100" in FORM
    assert "ge=1900,le=2100" in RECORDS


def test_there_is_one_page_for_both_and_the_old_inline_form_is_gone():
    assert "vehicle={null} companyId={Number(activeCompanyId)}" in APP, "adding opens the editor with no vehicle"
    assert "onCreate={createVehicleFromEditor}" in APP
    assert "vehicle={target} companyId={target.company_id}" in APP, "editing opens the same editor with the vehicle"
    for old in ("addVehicle", "setNewVehicleClass", "newVehicleClass", "setVehicleOdometer", "setVehicleDoorNumber", "setVehicleYear"):
        assert old not in APP, f"{old}: the separate add form was removed"
    listing = APP.split("tab==='vehicles' && (creatingVehicle", 1)[1].split("GPS hardware devices", 1)[0]
    assert "className=\"entry-form\"" not in listing, "no second form on the vehicle list"
    assert "onClick={beginVehicleCreate}" in listing
    assert "(me.role==='super_admin'||me.role==='company_admin')&&<button type=\"button\" className=\"primary\"" in listing
    # the server lets exactly these two roles create
    assert "allow(user,'super_admin','company_admin')" in DIRECTORY.split("def create_vehicle", 1)[1][:200]


def test_adding_posts_to_the_create_route_and_refreshes_and_closes_like_editing_does():
    creator = APP.split("async function createVehicleFromEditor", 1)[1].split("\n  }\n", 1)[0]
    assert "request('/api/v1/vehicles',{method:'POST',body:JSON.stringify(vehicle)})" in creator
    assert "await load();setCreatingVehicle(false);" in creator
    assert "setVehicleSaving" in creator, "a double click cannot add the vehicle twice"
    assert "if(vehicleSaving)return;" in creator
    opener = APP.split("function beginVehicleCreate()", 1)[1].split("\n  }\n", 1)[0]
    assert "Add a company first." in opener and "if(!activeCompanyId)" in opener
    assert "setCreatingVehicle(false);setEditingVehicleId(v.id)" in APP, "opening a vehicle closes the new-vehicle page"


def test_the_editor_asks_before_throwing_work_away_and_shows_a_refusal_on_the_page():
    assert "if(hasChanges&&!window.confirm(words.discard))return;" in EDITOR
    assert "setError(err instanceof Error?err.message:String(err))" in EDITOR
    assert "const problem=formProblem(vehicle,form,mayCorrect,lang);" in EDITOR
    assert EDITOR.index("formProblem(") < EDITOR.index("setBusy(true)"), "checked before anything is sent"


def test_a_new_vehicle_never_sends_an_odometer_correction_and_an_edit_keeps_its_rule():
    created = FORM.split("export function createBody", 1)[1].split("\n}\n", 1)[0]
    assert "correction" not in created
    assert "const mayCorrect=!creating&&canCorrectOdometer;" in EDITOR
    assert "disabled={!editable||(!creating&&!canCorrectOdometer)}" in EDITOR, "only a super administrator types in the odometer of an existing vehicle"
    assert "canCorrectOdometer={false}" in APP.split("vehicle={null}", 1)[1][:400]
    assert "canCorrectOdometer={me.role==='super_admin'}" in APP


def test_the_driver_choice_is_limited_to_free_drivers_of_the_same_company_in_both_modes():
    assert "eligibleDrivers(drivers,ownCompany,vehicles,vehicle?vehicle.id:null,vehicle?.assigned_driver_id)" in EDITOR
    assert "Driver must belong to the vehicle company" in DIRECTORY, "the server refuses another company's driver as well"


def test_the_form_module_imports_only_the_catalogue_and_the_tests_run_in_ci():
    imports = re.findall(r"^\s*import\s.*?from\s+'([^']+)'", FORM, re.M)
    # .ts endings so plain Node can run it; tsconfig allows it. vehicleClasses.ts is the list of classes and imports nothing.
    assert imports == ["./vehicleCatalog.ts", "./vehicleClasses.ts"], imports
    assert "import " not in (ROOT / "web" / "src" / "vehicleClasses.ts").read_text(encoding="utf-8").split("export const VEHICLE_CLASSES")[1]
    assert '"allowImportingTsExtensions": true' in (ROOT / "web" / "tsconfig.json").read_text(encoding="utf-8")
    for forbidden in ("fetch(", "localStorage", "sessionStorage", "document.", "window."):
        assert forbidden not in FORM, forbidden
    assert "node --experimental-strip-types --disable-warning=ExperimentalWarning --test tests/*.test.ts" in CI
    assert (ROOT / "web" / "tests" / "vehicle_form.test.ts").exists()
    assert "node scripts/check-vehicle-form.mjs" in BROWSER


def test_every_text_has_both_languages_and_the_arabic_is_not_a_copy_of_the_english():
    block = FORM.split("export function modeText", 1)[1]
    pairs = re.findall(r"(\w+): ar \? '([^']+)' : '([^']+)'", block)
    assert len(pairs) >= 20, len(pairs)
    for key, arabic, english in pairs:
        assert arabic != english, key
        assert re.search(r"[؀-ۿ]", arabic), key
