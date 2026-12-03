"""Driver app: the Periodic maintenance page (driver_app/vehicle_maintenance.dart, wired in driver_app/main.dart).

No Flutter needed: these read the Dart source against the backend (backend/app/features/service_records.py and
backend/app/service_records_logic.py) so the phone and the server cannot drift apart: the same routes, the same limits, the same kinds.
The page itself, the form and the layout on small phones are tested by Flutter in CI (driver_app/test/vehicle_maintenance_test.dart, job
"Driver app analyze" in ci-flutter.yml); the Dart is compiled by the same job.
"""
import re
from pathlib import Path

try:
    from backend_source import read_backend_source  # the backend code lives in app/features/*.py
except ImportError:  # started as `python -m unittest backend.test_...` from the repository root
    from .backend_source import read_backend_source

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
PAGE = (APP / "vehicle_maintenance.dart").read_text(encoding="utf-8")
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
TEST = (APP / "test" / "vehicle_maintenance_test.dart").read_text(encoding="utf-8")
LOGIC = (ROOT / "backend" / "app" / "service_records_logic.py").read_text(encoding="utf-8")
BACKEND = read_backend_source()
CI = (ROOT / ".github" / "workflows" / "ci-flutter.yml").read_text(encoding="utf-8")


def _backend_constant(name):
    return int(re.search(rf"^{name} = ([\d_]+)", LOGIC, re.M).group(1).replace("_", ""))


def test_main_opens_the_page_from_the_home_screen_next_to_the_handover_button():
    assert "import 'vehicle_maintenance.dart';" in MAIN
    # The home screen shows one row with both buttons (the user's request: handover, and near it the periodic maintenance tab).
    # Since December 2026: defined once and shown inside the pull-down panel of the home screen, on iPhone and Android alike.
    # (and, since the Settings redesign, inside the pull-down panel of the Settings tab: three mentions with the definition)
    assert MAIN.count("vehicleActions()") == 3 and "children:[messagesAction(),awardsAction(),vehicleActions()]" in MAIN
    row = MAIN[MAIN.index("Widget vehicleActions()"): MAIN.index("Widget settingsTab()")]
    assert "openVehicleHandover" in row and "openVehicleMaintenance" in row
    assert "Periodic maintenance','الصيانة الدورية'" in row
    assert "Row(" in row and "Column(" in row, "side by side, stacked on a very narrow screen"
    assert "IntrinsicHeight" in row, "both buttons take the height of the taller label"
    # Also reachable from the settings tab (in its pull-down panel, with the handover button).
    settings = MAIN[MAIN.index("Widget settingsTab()"): MAIN.index("Widget settingsTab()") + 1800]
    assert "NuqatiShortcutsPanel(" in settings and "children:[vehicleActions()]" in settings


def test_main_builds_the_page_with_the_online_token_and_refreshes_the_vehicle_after_it():
    opener = MAIN[MAIN.index("Future<void> openVehicleMaintenance()"): MAIN.index("Widget vehicleActions()")]
    assert "if(token.isEmpty)return;" in opener, "no page without a login"
    assert "VehicleMaintenancePage(" in opener and "HttpVehicleServiceApi(api:api" in opener
    assert "nuqatiValidDriverToken(api)" in opener, "the page uses a fresh token, like the handover page"
    assert "refreshVehicleCare()" in opener, "a new battery or tyres moves the odometer: the home screen reads it again"


def test_urdu_has_the_new_labels_and_every_tr_label_of_the_buttons_has_a_dictionary_entry():
    urdu = MAIN[MAIN.index("static const Map<String,String> urduLabels={"): MAIN.index("String tr(String en,String ar)")]
    for label in ("Periodic maintenance", "My Vehicle · Receive / Return"):
        assert f"'{label}':" in urdu, label


def test_the_phone_calls_only_routes_the_server_has():
    paths = set(re.findall(r"'(/api/v1/mobile/service-[a-z/$A-Za-z{}]*)", PAGE))
    assert paths, "the page must call the service-history and service-records routes"
    for path in paths:
        server = re.sub(r"\$recordId", "{record_id}", path)
        server = re.sub(r"\$fileId", "{attachment_id}", server)
        assert f"'{server}'" in BACKEND or f"'{server}'," in BACKEND or server in BACKEND, f"the server has no route {server}"
    assert "/api/v1/mobile/service-history" in paths
    assert "/api/v1/mobile/service-records" in paths
    assert any(p.endswith("/attachments") or "/attachments" in p for p in paths)


def test_the_phone_and_the_server_share_one_set_of_limits():
    assert f"maxServicePhotoBytes = {_backend_constant('MAX_ATTACHMENT_BYTES')};" in PAGE
    assert f"photos.length >= {_backend_constant('MAX_ATTACHMENTS_PER_REQUEST')}" in PAGE
    assert f"files < {_backend_constant('MAX_ATTACHMENTS_PER_RECORD')}" in PAGE
    assert f"km > {_backend_constant('MAX_ODOMETER_KM')}" in PAGE
    assert f"value > {_backend_constant('WARRANTY_MAX_MONTHS')}" in PAGE
    detail_max = int(re.search(r"^DETAIL_MAX = (\d+)", LOGIC, re.M).group(1)) if re.search(r"^DETAIL_MAX = (\d+)", LOGIC, re.M) else 240
    assert f"detail.trim().length > {detail_max}" in PAGE
    assert f"maxLength: {detail_max}" in PAGE


def test_the_two_driver_buttons_are_the_kinds_the_server_lets_a_driver_add():
    driver_kinds = re.search(r"^DRIVER_KINDS = \(([^)]*)\)", LOGIC, re.M).group(1)
    assert set(re.findall(r"'(\w+)'", driver_kinds)) == {"BATTERY", "TYRES"}
    assert "openForm('BATTERY')" in PAGE and "openForm('TYRES')" in PAGE
    assert PAGE.count("openForm('") == 2, "nothing else can be added from the phone"
    kinds = re.search(r"^KINDS = \(([^)]*)\)", LOGIC, re.M).group(1)
    for kind in re.findall(r"'(\w+)'", kinds):
        assert f"case '{kind}':" in PAGE, f"the page has no name for {kind}"


def test_the_page_is_online_only_and_keeps_nothing_on_the_phone():
    imports = set(re.findall(r"^import '([^']+)';", PAGE, re.M))
    forbidden = {"package:shared_preferences/shared_preferences.dart", "package:sqflite/sqflite.dart",
                 "package:flutter_secure_storage/flutter_secure_storage.dart", "package:path_provider/path_provider.dart"}
    assert not (imports & forbidden), imports & forbidden
    assert ".writeAsBytes" not in PAGE and ".writeAsString" not in PAGE and "openWrite(" not in PAGE
    # The camera's temporary file is deleted as soon as it was read.
    assert "File(file.path).delete()" in PAGE
    # The camera is used (not the gallery): the invoice is photographed now.
    assert "ImageSource.camera" in PAGE and "ImageSource.gallery" not in PAGE
    # Words to the driver say so.
    assert "Nothing is kept on this phone" in PAGE


def test_a_record_without_an_invoice_is_allowed_but_asked_about_and_can_be_completed_later():
    assert "save-without-invoice" in PAGE and "Needs invoice" in PAGE
    assert "needs_invoice" in PAGE
    assert "addInvoiceLater" in PAGE and "'add-invoice-${record['id']}'" in PAGE
    # Only his own records get the buttons; the server enforces it too.
    assert "final mine = record['mine'] == true;" in PAGE and "if (mine && files < " in PAGE
    assert "head['recorded_by'] != user.id" in BACKEND, "the server only lets the driver add to records he made himself"
    assert BACKEND.count("_own_record(db, user, record_id)") == 1, "adding files is the only thing that checks the maker"
    # The papers belong to the vehicle: whoever has the vehicle now opens the files of every record on it.
    assert BACKEND.count("_vehicle_record(db, user, record_id)") == 2, "listing and reading files follow the vehicle"
    vehicle_check = BACKEND[BACKEND.index("def _vehicle_record"): BACKEND.index("@app.post('/api/v1/mobile/service-records/{record_id}/attachments'")]
    assert "head['vehicle_id'] != vehicle.id" in vehicle_check and "head['voided_at'] is not None" in vehicle_check
    assert "recorded_by" not in vehicle_check, "any record of the vehicle, not only his own"
    assert "if (files > 0) ...[" in PAGE and "'view-files-${record['id']}'" in PAGE, "every record with papers can be opened"


def test_the_page_follows_the_other_driver_screens_for_layout_and_languages():
    # Every Text that can be long sits in Flexible/Expanded or in a column; buttons wrap instead of overflowing.
    assert "Flexible(child: Text(label" in PAGE
    assert "textDirection: rtl ? TextDirection.rtl : TextDirection.ltr" in PAGE
    for language in ("'ar'", "'ur'"):
        assert language in PAGE
    # The Flutter test renders it in three languages, five widths and four font sizes.
    for needle in ("Size(280, 4000)", "const scales = <double>[0.85, 1.0, 1.35, 2.0];", "const languages = <String>['en', 'ar', 'ur'];"):
        assert needle in TEST, needle


def test_ci_runs_the_page_tests_and_every_build_copies_and_analyzes_the_file():
    assert "flutter test --no-pub test/vehicle_maintenance_test.dart" in CI
    for name in ("build-android.yml", "build-driver-release.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "cp vehicle_maintenance.dart lib/vehicle_maintenance.dart" in text, name
        assert "flutter analyze --no-pub --no-fatal-infos --no-fatal-warnings lib/vehicle_maintenance.dart" in text, name
    assert "vehicle_maintenance.dart" in (ROOT / ".github" / "actions" / "ios-project" / "action.yml").read_text(encoding="utf-8")
