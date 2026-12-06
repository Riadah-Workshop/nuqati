"""Driver app: the redesigned Periodic maintenance and Vehicle handover screens.

No Flutter needed: these read the Dart source against the backend so a redesign cannot change what is sent to the server, what the
server's words look like on the phone, or where the shared widgets live. The look and the layout on small phones, large fonts, Arabic and
Urdu are tested by Flutter in CI (driver_app/test/vehicle_handover_test.dart and vehicle_maintenance_test.dart, job "Driver app analyze"
in ci-flutter.yml).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
HANDOVER = (APP / "vehicle_handover.dart").read_text(encoding="utf-8")
MAINTENANCE = (APP / "vehicle_maintenance.dart").read_text(encoding="utf-8")
ADAPTIVE = (APP / "nuqati_adaptive.dart").read_text(encoding="utf-8")
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
SERVER = (ROOT / "backend" / "app" / "vehicle_handover.py").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci-flutter.yml").read_text(encoding="utf-8")

NEW_WIDGETS = [
    "NuqatiStatusBanner", "NuqatiVehicleCard", "NuqatiChip", "NuqatiReminderRow", "NuqatiStepHeader",
    "NuqatiPhotoTile", "NuqatiPhotoGrid", "NuqatiToggleChip", "NuqatiBottomBar",
]


def server_literal(name: str) -> set:
    """The words of `name: Literal[...]` in the server's pydantic models."""
    match = re.search(rf"{name}: Literal\[([^\]]*)\]", SERVER)
    assert match, name
    return set(re.findall(r"'(\w+)'", match.group(1)))


def dart_list(name: str) -> list:
    match = re.search(rf"const List<String> {name} = \[([^\]]*)\];", HANDOVER)
    assert match, name
    return re.findall(r"'(\w+)'", match.group(1))


def words_table() -> dict:
    body = re.search(r"const Map<String, List<String>> _handoverWords = \{(.*?)\n\};", HANDOVER, re.S).group(1)
    return {key: re.findall(r"'([^']*)'", rest) for key, rest in re.findall(r"'(\w+)': \[([^\]]*)\]", body)}


def test_the_new_widgets_sit_above_the_icon_painter():
    # test_app_icon_contract.py reads everything after `class NuqatiMarkPainter`; the widgets must not be in that part.
    marker = ADAPTIVE.index("class NuqatiMarkPainter")
    for name in NEW_WIDGETS + ["NuqatiLevel"]:
        found = re.search(rf"^(?:class|enum) {name}\b", ADAPTIVE, re.M)
        assert found, name
        assert found.start() < marker, f"{name} must be above NuqatiMarkPainter"


def test_both_pages_use_the_shared_widgets_not_their_own_copies():
    for name in ["NuqatiStatusBanner", "NuqatiVehicleCard", "NuqatiChip", "NuqatiReminderRow"]:
        assert name in MAINTENANCE, name
    for name in ["NuqatiVehicleCard", "NuqatiStatusBanner", "NuqatiStepHeader", "NuqatiPhotoTile", "NuqatiPhotoGrid", "NuqatiToggleChip", "NuqatiBottomBar", "NuqatiSegmented", "NuqatiChip"]:
        assert name in HANDOVER, name
    assert "import 'nuqati_adaptive.dart';" in HANDOVER and "import 'nuqati_adaptive.dart';" in MAINTENANCE
    # nuqati_adaptive.dart is already copied by every build; the pages must not need a new library file.
    imports = re.findall(r"^import '([\w]+\.dart)';", HANDOVER + MAINTENANCE, re.M)
    assert set(imports) <= {"nuqati_adaptive.dart", "nuqati_network.dart"}, imports


def test_the_handover_still_calls_only_routes_the_server_has():
    routes = set(re.findall(r"@router\.(?:get|post)\('([^']+)'", SERVER))
    calls = set(re.findall(r"'(/driver/\w+)'", HANDOVER))
    calls |= {"/vehicles/{vehicle_id}/history", "/inspections/{inspection_id}"}  # built with $ interpolation
    assert {"/driver/status", "/driver/receive", "/driver/return"} <= calls
    assert calls <= routes, calls - routes
    assert "apiCall('/vehicles/$selectedVehicleId/history')" in HANDOVER
    assert "apiCall('/inspections/$id')" in HANDOVER
    assert "apiCall(receiving ? '/driver/receive' : '/driver/return'" in HANDOVER


def test_the_inspection_body_is_the_servers_model():
    body = re.search(r"body: \{(.*?)\n      \}\);", HANDOVER, re.S).group(1)
    sent = set(re.findall(r"'(\w+)':", body))
    model = re.search(r"class InspectionInput\(BaseModel\):(.*?)\n\n\n", SERVER, re.S).group(1)
    fields = set(re.findall(r"^    (\w+):", model, re.M))
    assert sent == fields, (sent ^ fields)
    damage_model = re.search(r"class DamageInput\(BaseModel\):(.*?)\n\n\n", SERVER, re.S).group(1)
    for field in re.findall(r"^    (\w+):", damage_model, re.M):
        assert f"'{field}':" in HANDOVER, field
    for field in ("category", "note", "data_base64", "mime_type"):
        assert f"'{field}':" in HANDOVER, field


def test_the_choices_are_exactly_the_servers_values():
    assert set(dart_list("_engineValues")) == server_literal("engine_status")
    assert set(dart_list("_interiorValues")) == server_literal("interior_status")
    assert set(dart_list("_damageKinds")) == server_literal("kind")
    assert set(re.findall(r"'(\w+)'", re.search(r"options\(const \[([^\]]*)\]\)", HANDOVER).group(1))) == server_literal("status")
    required = set(re.search(r"REQUIRED_PHOTOS = \{([^}]*)\}", SERVER).group(1).replace("'", "").replace(" ", "").split(","))
    assert set(dart_list("handoverRequiredPhotos")) == required
    assert len(dart_list("handoverRequiredPhotos")) == 8


def test_every_server_word_has_three_languages():
    table = words_table()
    needed = set(dart_list("_engineValues")) | set(dart_list("_interiorValues")) | set(dart_list("_damageKinds")) | set(dart_list("handoverEquipment")) | {"existing", "new"}
    assert needed <= set(table), needed - set(table)
    for key in needed:
        english, arabic, urdu = table[key]
        assert len({english, arabic, urdu}) == 3, key
        assert re.search(r"[؀-ۿ]", arabic) and re.search(r"[؀-ۿ]", urdu), key
        assert "_" not in english, key


def test_no_server_code_is_shown_to_the_driver_raw():
    # The old page showed "spare tire" (the code with its underscore removed), "scratch", "pending_receipt" and "warning" as they came.
    assert "item.replaceAll('_'" not in HANDOVER
    assert "'${assignment!['status']}'" not in HANDOVER
    assert "child: Text(value)" not in HANDOVER
    assert "${priorInspection!['engine_status']}" not in HANDOVER
    assert "ONLINE ONLY" not in HANDOVER and "ONLINE ONLY" not in MAINTENANCE


def test_online_only_is_unchanged():
    # Maintenance stays online-only. The handover keeps an unfinished receipt or return on the phone since December 2026 (owner's
    # request: resume after a lost connection or a closed app); see test_driver_handover_draft_contract.py.
    for forbidden in ("SharedPreferences", "sqflite", "FlutterSecureStorage", "path_provider", "getApplicationDocumentsDirectory", "writeAsBytes", "writeAsString", "openWrite"):
        assert forbidden not in MAINTENANCE, f"maintenance: {forbidden}"
    for forbidden in ("SharedPreferences", "sqflite", "FlutterSecureStorage", "path_provider"):
        assert forbidden not in HANDOVER, f"handover: {forbidden} (the draft folder is given by main.dart)"
    assert "File(file.path).delete()" in HANDOVER, "the camera's temporary file is deleted as soon as it is read"
    assert "Cache-Control" in HANDOVER and "no-store" in HANDOVER


def test_the_handover_constructor_and_its_caller_are_unchanged():
    required = ["api", "language", "accessToken", "canSwitchVehicle", "onAssignmentChanged"]
    ctor = re.search(r"const VehicleHandoverPage\(\{([^}]*)\}\)", HANDOVER).group(1)
    for name in required:
        assert f"required this.{name}" in ctor, name
    assert "this.pickPhoto" in ctor and "required this.pickPhoto" not in ctor, "the test camera is optional"
    assert "this.draftFolder" in ctor and "required this.draftFolder" not in ctor, "the draft folder is optional (tests)"
    call = re.search(r"VehicleHandoverPage\((.*?)\)\)", MAIN, re.S)
    assert call, "main.dart builds the handover page"
    for name in required:
        assert f"{name}:" in call.group(1), name


def test_the_message_is_not_hidden_below_the_form():
    # The old page put the message after the last panel of a long list. Now it is in the bar above the button (or a banner when there is no bar).
    assert "handover-message" in HANDOVER
    assert "NuqatiBottomBar" in HANDOVER
    assert "keyboardOpen" in HANDOVER, "the bar steps aside while the keyboard is open"
    assert "scrollToStep(" in HANDOVER


def test_the_handover_rules_are_one_function_used_by_the_page_and_the_button():
    assert "HandoverTodo handoverTodo(" in HANDOVER
    submit = HANDOVER[HANDOVER.index("Future<void> submit()"):HANDOVER.index("// ---- layout")]
    assert "todo()" in submit, "submit() validates with the same rules as the line above the button"
    assert "handoverTodoText(" in HANDOVER


def test_maintenance_keeps_its_keys_and_statuses():
    for key in ("add-battery", "add-tyres", "retry", "summary", "toggle-history"):
        assert f"Key('{key}')" in MAINTENANCE, key
    assert "Key('add-invoice-${record['id']}')" in MAINTENANCE
    assert "Key('view-files-${record['id']}')" in MAINTENANCE
    assert "openForm('BATTERY')" in MAINTENANCE and "openForm('TYRES')" in MAINTENANCE
    for status in ("OK", "DUE_SOON", "OVERDUE"):
        assert f"case '{status}':" in MAINTENANCE, status
    for status in ("active", "expiring", "expired"):
        assert f"case '{status}':" in MAINTENANCE, status
    assert "sortSchedules(" in MAINTENANCE and "maintenanceSummary(" in MAINTENANCE


def test_ci_runs_the_new_and_the_updated_tests_and_the_files_are_copied():
    assert "flutter test --no-pub test/vehicle_handover_test.dart" in CI
    assert "flutter test --no-pub test/vehicle_maintenance_test.dart" in CI
    for name in ("vehicle_handover_test.dart", "vehicle_maintenance_test.dart"):
        assert (APP / "test" / name).is_file(), name
    test = (APP / "test" / "vehicle_handover_test.dart").read_text(encoding="utf-8")
    for name in NEW_WIDGETS:
        assert name in test, f"{name} has no test"
