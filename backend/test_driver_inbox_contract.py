"""Driver app: the message inbox and its phone notification (driver_app/driver_inbox.dart, wired in driver_app/main.dart).

No Flutter needed: these read the Dart source against the backend (backend/app/features/announcements.py,
backend/app/announcement_logic.py) so the phone and the server cannot drift apart. What the phone announces and when, the page, and the
layout are tested by Flutter in CI (driver_app/test/driver_inbox_test.dart, job "Driver app analyze" in ci-flutter.yml).

Why this file exists: the manager's Messages tab was merged before the driver app could receive anything, and a test on a real phone
showed "the driver didn't receive". These tests pin the pieces that make a message reach the phone: the screen checks, the tracking
service checks, the notice is raised, and one message is announced once.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
INBOX = (APP / "driver_inbox.dart").read_text(encoding="utf-8")
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
TEST = (APP / "test" / "driver_inbox_test.dart").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "features" / "announcements.py").read_text(encoding="utf-8")
LOGIC = (ROOT / "backend" / "app" / "announcement_logic.py").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci-flutter.yml").read_text(encoding="utf-8")


def _block(start, end):
    first = MAIN.index(start)
    return MAIN[first: MAIN.index(end, first)]


CHECK = _block("Future<int?> nuqatiCheckInbox(String api) async {", "Future<int?> locallyActiveTrip()")


def test_the_phone_calls_only_inbox_routes_the_server_has():
    for route in ("/api/v1/mobile/inbox", "/api/v1/mobile/inbox/{announcement_id}/read", "/api/v1/mobile/inbox/read-all"):
        assert f"'{route}'" in BACKEND, route
    assert "'$api/api/v1/mobile/inbox?after_id=$afterId&limit_rows=$limit'" in INBOX
    assert "'$api/api/v1/mobile/inbox/$id/read'" in INBOX
    assert "'$api/api/v1/mobile/inbox/read-all'" in INBOX
    # The query parameters are the ones the handler declares.
    assert "def mobile_inbox(after_id: int = 0, limit_rows: int = 50" in BACKEND


def test_the_page_names_every_category_the_server_can_send():
    categories = re.search(r"^CATEGORIES = \(([^)]*)\)", LOGIC, re.M).group(1)
    for category in re.findall(r"'(\w+)'", categories):
        if category == "other":
            continue  # the default branch
        assert f"case '{category}':" in INBOX, f"no name for category {category}"


def test_messages_are_shown_as_plain_text_only():
    assert "RichText" not in INBOX and "Html" not in INBOX and "url_launcher" not in INBOX and "launchUrl" not in INBOX
    assert "Text('${item['title'] ?? ''}'" in INBOX and "Text('${item['body'] ?? ''}'" in INBOX


def test_one_check_serves_the_screen_and_the_tracking_service():
    # The tracking service (which keeps running with the app closed) checks every two minutes and shortly after it starts.
    assert "Timer.periodic(const Duration(minutes:2),(_) => unawaited(nuqatiCheckInbox(api)));" in MAIN
    assert "Future<void>.delayed(const Duration(seconds:25),()=>unawaited(nuqatiCheckInbox(api)));" in MAIN
    service = _block("void nuqatiTrackingEntry(ServiceInstance service) async {", "Future<void> nuqatiIosBackground") if "Future<void> nuqatiIosBackground" in MAIN else MAIN
    assert "nuqatiCheckInbox(api)" in service
    # The screen checks every minute, when it comes back to the front, and after the inbox page is closed.
    assert "inboxTimer=Timer.periodic(const Duration(seconds:60),(_){unawaited(refreshInbox());});" in MAIN
    resume = MAIN[MAIN.index("void didChangeAppLifecycleState"): MAIN.index("@override void dispose()")]
    assert "unawaited(refreshInbox());" in resume
    opener = _block("Future<void> openInbox() async {", "Future<void> openVehicleMaintenance()")
    assert "DriverInboxPage(" in opener and "HttpDriverInboxApi(api:api" in opener and "nuqatiValidDriverToken(api)" in opener
    assert "unawaited(refreshInbox());" in opener


def test_both_login_paths_start_the_polling_and_logout_stops_it():
    assert MAIN.count("policyTimer=Timer.periodic(const Duration(seconds:60),(_){syncDrivingPolicy();});startInboxPolling();") == 2
    logout = _block("Future<void> logout()async{", "String? _decodedLogoSource;")
    assert "inboxTimer?.cancel();inboxTimer=null;" in logout and "inboxUnread=0;" in logout
    assert "inboxTimer?.cancel();" in MAIN[MAIN.index("@override void dispose()"): MAIN.index("void startGpsWatchdog(){")]


def test_a_message_is_announced_once_per_driver():
    # The cursor is per driver: a second driver on the same phone must not inherit the first one's position.
    assert "'nuqati_inbox_notified_id:${await store.read(key:'nuqati_driver_id')??'0'}'" in CHECK
    assert "readCursor:" in CHECK and "writeCursor:" in CHECK
    # Nothing but that number is kept on the phone.
    assert "nuqati_inbox" not in MAIN.replace("nuqati_inbox_notified_id", "")
    imports = set(re.findall(r"^import '([^']+)';", INBOX, re.M))
    assert not (imports & {"package:shared_preferences/shared_preferences.dart", "package:sqflite/sqflite.dart",
                           "package:flutter_secure_storage/flutter_secure_storage.dart"}), imports


def test_the_notice_is_raised_with_a_channel_and_an_id_of_its_own():
    assert "'nuqati_messages_v1'" in CHECK and "Importance.high" in CHECK
    assert "nuqatiAlerts.show(4000+id%5000" in CHECK and "nuqatiAlerts.show(3999" in CHECK
    # No other notice uses an id in the inbox's range (3999, and 4000..8999); the maintenance reminders use 2500..3499.
    literal = {int(n) for n in re.findall(r"nuqatiAlerts\.show\((\d+)(?![\d+])", MAIN)}
    assert {i for i in literal if 3999 <= i < 9000} == {3999}, literal
    assert "2500+(reminder['schedule_id'] as int)%1000" in MAIN, "maintenance reminders use 2500..3499, below 3999"
    assert len(re.findall(r"nuqatiAlerts\.show\(\d+\+", MAIN)) == 2, "only the maintenance reminders and the inbox use a computed id"


def test_the_home_screen_shows_the_messages_button_with_the_unread_count_in_three_languages():
    assert "import 'driver_inbox.dart';" in MAIN
    # Since December 2026 the button is a method (messagesAction) shown inside the iPhone pull-down panel; choosing it closes the panel.
    home = MAIN[MAIN.index(" Widget messagesAction()=>"): MAIN.index(" Widget awardsAction()=>")]
    assert "openAndCollapse(openInbox)" in home and "secondary:inboxUnread==0" in home, "new messages turn the button to the highlighted style"
    for needle in ("'Messages ($inboxUnread new)'", "'الرسائل ($inboxUnread جديدة)'", "'پیغامات ($inboxUnread نئے)'"):
        assert needle in home, needle


def test_what_the_phone_cannot_do_without_a_push_service_is_written_down():
    assert "no push service" in MAIN or "Without a push service" in INBOX
    assert "Firebase" in INBOX


def test_ci_runs_the_inbox_tests_and_every_build_copies_and_analyzes_the_file():
    assert "flutter test --no-pub test/driver_inbox_test.dart" in CI
    for name in ("build-android.yml", "build-driver-release.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "cp driver_inbox.dart lib/driver_inbox.dart" in text, name
        assert "flutter analyze --no-pub --no-fatal-infos --no-fatal-warnings lib/driver_inbox.dart" in text, name
    assert "driver_inbox.dart" in (ROOT / ".github" / "actions" / "ios-project" / "action.yml").read_text(encoding="utf-8")
    for needle in ("Size(280, 4000)", "const scales = <double>[0.85, 1.0, 1.35, 2.0];", "const languages = <String>['en', 'ar', 'ur'];"):
        assert needle in TEST, needle
