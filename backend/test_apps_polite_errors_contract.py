"""Both apps: no debug window, errors reported to the server for support and said politely (December 2026).

Source-level checks; the Dart itself is compiled and tested by Flutter in CI (driver_app/test/driving_board_test.dart)."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
DRIVER = ROOT / "driver_app"
MAIN = (DRIVER / "main.dart").read_text(encoding="utf-8")
NETWORK = (DRIVER / "nuqati_network.dart").read_text(encoding="utf-8")
ADAPTIVE = (DRIVER / "nuqati_adaptive.dart").read_text(encoding="utf-8")
MANAGER = (ROOT / "manager_app" / "main.dart").read_text(encoding="utf-8")
SERVER = (ROOT / "backend" / "app" / "features" / "app_errors.py").read_text(encoding="utf-8")
RULES = (ROOT / "backend" / "app" / "app_errors_logic.py").read_text(encoding="utf-8")
WORKFLOWS = ROOT / ".github" / "workflows"


def test_the_driver_app_has_no_debug_window():
    for gone in ("showDiagnostics", "bug_report", "'Diagnostics'", "Nuqati diagnostics", "Copy log"):
        assert gone not in MAIN, gone
    assert "debugShowCheckedModeBanner:false" in MAIN and "debugShowCheckedModeBanner: false" in MANAGER
    # the log still reaches support on the server
    assert "Future<void> nuqatiUploadDiagnostics() async {" in MAIN


def test_the_test_builds_are_release_builds():
    for name in ("build-android.yml", "build-manager-android.yml"):
        text = (WORKFLOWS / name).read_text(encoding="utf-8")
        assert "flutter build apk --release" in text and "--debug" not in text and "app-debug.apk" not in text, name
    for name in ("build-driver-release.yml", "build-manager-release-fixed-version.yml", "release-ios.yml", "build-android.yml", "build-manager-android.yml"):
        assert "--dart-define=NUQATI_BUILD=" in (WORKFLOWS / name).read_text(encoding="utf-8"), f"{name}: a report says which app version it came from"


def test_both_apps_send_to_the_route_the_server_has_and_only_when_signed_in():
    assert "@app.post('/api/v1/mobile/app-errors'" in SERVER
    assert "Uri.parse('$base/api/v1/mobile/app-errors')" in NETWORK and "Uri.parse('$api/api/v1/mobile/app-errors')" in MANAGER
    assert "if (base == null || token == null || token.isEmpty) return;" in NETWORK
    assert "managerErrorToken.isEmpty || !api.startsWith('https://')) return;" in MANAGER
    fields = set(re.findall(r"^    (\w+): ", SERVER.split("class ErrorReportIn(BaseModel):")[1].split("class ErrorBatchIn")[0], re.M))
    for source in (NETWORK, MANAGER):
        sent = set(re.findall(r"'(\w+)': ", source.split("add(<String, dynamic>{")[1].split("});")[0]))
        assert sent == fields, (sent ^ fields)
    assert "queue.take(10)" in NETWORK and "_managerErrorQueue.take(10)" in MANAGER and "MAX_REPORTS = 10" in RULES


def test_a_report_is_cleaned_on_the_phone_the_same_way_as_on_the_server():
    for pattern in (r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}", r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", r"-?\d{1,3}\.\d{4,}", r"\d{6,}"):
        assert pattern in NETWORK and pattern in MANAGER and pattern in RULES, pattern
    assert "'23456789ABCDEFGHJKMNPQRSTVWXYZ'" in NETWORK and "'23456789ABCDEFGHJKMNPQRSTVWXYZ'" in MANAGER and "'23456789ABCDEFGHJKMNPQRSTVWXYZ'" in RULES
    # nothing about errors is written to the phone's storage
    reporter = NETWORK.split("// Errors: reported to the server for support")[1]
    for forbidden in ("SharedPreferences", "FlutterSecureStorage", "sqflite", "File(", "writeAsString", "print("):
        assert forbidden not in reporter, forbidden
    # a network failure is ordinary: not reported
    assert "if (nuqatiIsOrdinaryNetworkError(error)) return null;" in NETWORK
    assert "if (managerIsNetworkError(error) || error is ManagerNotice) return null;" in MANAGER


def test_errors_are_caught_everywhere_and_said_politely():
    for hook in ("FlutterError.onError=", "PlatformDispatcher.instance.onError=", "ErrorWidget.builder=", "nuqatiErrors.configure(app:'driver',api:api,"):
        assert hook in MAIN, hook
    for hook in ("FlutterError.onError = ", "platformDispatcher.onError = ", "ErrorWidget.builder = "):
        assert hook in MANAGER, hook
    assert "scaffoldMessengerKey:nuqatiMessengerKey" in MAIN and "scaffoldMessengerKey: managerMessengerKey" in MANAGER
    assert "class NuqatiPoliteErrorBox extends StatelessWidget" in ADAPTIVE and "class ManagerPoliteErrorBox extends StatelessWidget" in MANAGER
    for source in (NETWORK, MANAGER):
        assert "Sorry, something went wrong. We have told our support team and they will look into it. Please try again." in source
        assert "عذراً، حدث خطأ. أبلغنا فريق الدعم وسيعملون على حله." in source
    # no raw exception text reaches a person any more
    assert not re.search(r"message\s*=\s*'[^']*\$e'", MANAGER) and "throw Exception(" not in MANAGER
    for raw in ("errorText=e.toString()", "تعذر حفظ العداد')}: $e'", "تعذر تأكيد الصيانة')}: $e'", "${e.toString()}"):
        assert raw not in MAIN, raw
    for name in ("vehicle_maintenance.dart", "driver_inbox.dart", "driver_awards.dart"):
        text = (DRIVER / name).read_text(encoding="utf-8")
        assert "return error.toString();" not in text and "return nuqatiUserMessage(language, error);" in text, name
    assert "return nuqatiUserMessage(widget.language, e);" in (DRIVER / "vehicle_handover.dart").read_text(encoding="utf-8")
    tests = (DRIVER / "test" / "driving_board_test.dart").read_text(encoding="utf-8")
    for name in ("is replaced before a report leaves the phone", "a network failure is not reported", "told politely, in three languages", "the polite box replaces a failed part"):
        assert name in tests, name
