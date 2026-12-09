"""Driver app: the "My awards" page (driver_app/driver_awards.dart, wired in driver_app/main.dart).

No Flutter needed: these read the Dart source against the backend (backend/app/features/recognition.py, the driver's side) and the web
(web/src/recognitionUi.ts) so the phone, the server and the dashboard cannot drift apart. The words, the page and the layout are tested by
Flutter in CI (driver_app/test/driver_awards_test.dart, job "Driver app analyze" in ci-flutter.yml).

Why these pins: the page shows personal data of colleagues (the honour roll), so what the server sends and what the phone reads must be
exactly the same set of fields, and the one thing the phone can write (the hide-my-name choice) must be the field the server accepts.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
AWARDS = (APP / "driver_awards.dart").read_text(encoding="utf-8")
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
NETWORK = (APP / "nuqati_network.dart").read_text(encoding="utf-8")
TEST = (APP / "test" / "driver_awards_test.dart").read_text(encoding="utf-8")
SERVER = (ROOT / "backend" / "app" / "features" / "recognition.py").read_text(encoding="utf-8")
LOGIC = (ROOT / "backend" / "app" / "recognition_logic.py").read_text(encoding="utf-8")
WEB = (ROOT / "web" / "src" / "recognitionUi.ts").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci-flutter.yml").read_text(encoding="utf-8")


def _server_block(start, end):
    first = SERVER.index(start)
    return SERVER[first: SERVER.index(end, first)]


DRIVER_SIDE = _server_block("# ---- the driver's side", "# ---- the public check behind the QR code")


def test_the_phone_calls_only_routes_the_server_has_and_with_the_right_method():
    assert "@app.get('/api/v1/mobile/recognition'," in SERVER
    assert "@app.get('/api/v1/mobile/recognition/{month}'," in SERVER
    assert "@app.put('/api/v1/mobile/recognition/preferences')" in SERVER
    assert "nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/recognition')," in AWARDS
    assert "nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/recognition/${Uri.encodeComponent(month)}')" in AWARDS
    assert "nuqatiHttpPut(Uri.parse('$api/api/v1/mobile/recognition/preferences')" in AWARDS
    # the fixed route is declared before the one with a month in it, or "preferences" would be read as a month
    assert SERVER.index("'/api/v1/mobile/recognition/preferences'") < SERVER.index("'/api/v1/mobile/recognition/{month}'")


def test_the_one_thing_the_phone_writes_is_the_field_the_server_accepts():
    assert re.search(r"class PreferencesIn\(BaseModel\):\s+hide_name: bool", SERVER)
    assert "jsonEncode(<String, dynamic>{'hide_name': hide})" in AWARDS
    # nothing else is written: the page has no other POST, PUT, PATCH or DELETE
    assert AWARDS.count("nuqatiHttpPut(") == 1
    for forbidden in ("nuqatiHttpPost(", "http.post", "http.put", "http.patch", "http.delete"):
        assert forbidden not in AWARDS, forbidden


def test_the_phone_reads_exactly_the_fields_the_server_sends():
    summary = _server_block("def mobile_recognition(db", "@app.get('/api/v1/mobile/recognition/{month}'")
    for key in ("months", "latest", "mine", "hide_name"):
        assert f"'{key}'" in summary, key
        assert f"data['{key}']" in AWARDS, key
    for column in ("month", "kind", "rank", "score", "certificate_no", "score_model", "company_name"):
        assert re.search(rf"\b{column}\b", summary.split("mine = ", 1)[1].split("awards = []", 1)[0]), column
        assert f"award['{column}']" in AWARDS, column
    roll = _server_block("def _roll_for_driver", "def _published")
    for key in ("kind", "rank", "score", "is_me", "name"):
        assert f"'{key}'" in roll, key
        assert f"item['{key}']" in AWARDS, key
    for key in ("month", "score_direction", "items"):
        assert f"'{key}'" in roll, key
        assert f"['{key}']" in AWARDS, key


def test_the_page_never_asks_for_more_than_the_server_is_willing_to_show_a_driver():
    roll = _server_block("def _roll_for_driver", "def _published")
    assert "visible_only=True" in roll, "a revoked award is never sent to a driver"
    assert "'name': None if award['hide_name'] and not mine else award['name']" in roll
    assert "'certificate_no': award['certificate_no'] if mine else None" in roll, "a colleague's certificate number is never sent"
    # no field that identifies a colleague beyond the name, and none that the phone does not show
    for private in ("driver_id", "distance_km", "active_days", "trip_count", "revoke_reason", "company_id"):
        assert f"'{private}':" not in roll, f"{private} must not be a field of the honour roll"
        assert private not in AWARDS, private
    assert "WHERE a.driver_id = :d AND a.revoked_at IS NULL" in _server_block("def mobile_recognition(db", "@app.get('/api/v1/mobile/recognition/{month}'")


def test_the_phone_keeps_nothing_and_logs_nothing():
    for forbidden in ("SharedPreferences", "FlutterSecureStorage", "sqflite", "File(", "writeAsString", "print(", "debugPrint(", "nuqatiLog"):
        assert forbidden not in AWARDS, forbidden
    for local in re.findall(r"^import '([^']+)';", AWARDS, re.M):
        assert local in {"dart:async", "dart:convert", "dart:io", "package:flutter/material.dart", "package:http/http.dart", "nuqati_network.dart"}, local
    assert "main.dart" not in AWARDS, "the page must not depend on the app that opens it"


def test_the_score_model_and_the_wording_agree_with_the_server_and_the_dashboard():
    assert re.search(r"LOWER_IS_BETTER = '([a-z_]+)'", LOGIC).group(1) == re.search(r"awardsLowerIsBetterModel = '([a-z_]+)'", AWARDS).group(1)
    server_direction = re.search(r"def _direction.*?return '(\w+)' if model == logic.LOWER_IS_BETTER else '(\w+)'", SERVER, re.S).groups()
    assert server_direction == ("lower_is_better", "higher_is_better")
    for word in server_direction:
        assert f"'{word}'" in AWARDS
    # the same names as the dashboard for the awards and the months (English and Arabic)
    web_months = re.search(r"en: \[([^\]]+)\]", WEB).group(1).replace("'", "").replace(" ", "").split(",")
    dart_months = re.search(r"_monthsEn = <String>\[(.*?)\];", AWARDS, re.S).group(1).replace("'", "").replace(" ", "").replace("\n", "").strip(",").split(",")
    assert web_months == dart_months
    web_ar = re.search(r"ar: \[([^\]]+)\]", WEB.split("const MONTHS", 1)[1]).group(1).replace("'", "").replace(" ", "").split(",")
    dart_ar = re.search(r"_monthsAr = <String>\[(.*?)\];", AWARDS, re.S).group(1).replace("'", "").replace(" ", "").replace("\n", "").strip(",").split(",")
    assert web_ar == dart_ar
    for name in ("Best Driver", "Second Place Driver", "Third Place Driver", "Most Improved Driver", "أفضل سائق", "السائق الأكثر تحسناً"):
        assert name in AWARDS and name in WEB, name


def test_the_home_screen_has_the_button_in_three_languages_and_it_opens_the_page_online_only():
    assert "import 'driver_awards.dart';" in MAIN
    # Since December 2026 the button is a method (awardsAction) shown inside the pull-down panel (iPhone and Android); choosing it closes the panel.
    assert "Widget awardsAction()=>!featureOn('awards')?const SizedBox.shrink():action(localizedAlert(language,'My awards','جوائزي','میرے اعزازات'),()=>openAndCollapse(openAwards),secondary:true);" in MAIN
    assert MAIN.count("awardsAction()") == 2, "defined once and shown once, in the pull-down panel that both phones have"
    opener = MAIN[MAIN.index("Future<void> openAwards() async {"): MAIN.index("Future<void> openVehicleMaintenance() async {")]
    assert "if(token.isEmpty)return;" in opener
    assert "DriverAwardsPage(" in opener and "HttpDriverAwardsApi(api:api,accessToken:()=>nuqatiValidDriverToken(api))" in opener
    # the title of the page uses the same three words as the button
    assert "'My awards', 'جوائزي', 'میرے اعزازات'" in AWARDS


def test_the_network_wrapper_can_put_and_still_refuses_to_replay_an_arbitrary_post():
    assert "Future<http.Response> nuqatiHttpPut(" in NETWORK
    assert "http.put(target, headers: headers, body: body)" in NETWORK
    assert "final retryAllowed = method != 'POST' || _canRetryPost(uri);" in NETWORK
    assert "return execute(uri)" in NETWORK
    assert "post:" not in NETWORK.replace("method:", ""), "every caller was moved to the method parameter"
    assert "'/api/v1/mobile/recognition/preferences'" not in NETWORK.split("bool _canRetryPost", 1)[1].split("}", 1)[0], "a PUT needs no entry in the POST list"


def test_ci_runs_the_awards_tests_and_every_build_copies_and_analyzes_the_file():
    assert "flutter test --no-pub test/driver_awards_test.dart" in CI
    assert "driver_awards.dart lib/driver_awards.dart" in CI or re.search(r"for f in [^;\n]*driver_awards\.dart [^;\n]*nuqati_home_test\.dart; do", CI)
    assert "lib/driver_awards.dart" in CI
    for name in ("build-android.yml", "build-driver-release.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "cp driver_awards.dart lib/driver_awards.dart" in text, name
        assert "test -s driver_awards.dart" in text, name
        assert "flutter analyze --no-pub --no-fatal-infos --no-fatal-warnings lib/driver_awards.dart" in text, name
    ios = (ROOT / ".github" / "actions" / "ios-project" / "action.yml").read_text(encoding="utf-8")
    assert "driver_inbox.dart driver_awards.dart" in ios
    for needle in ("Size(280, 12000)", "const scales = <double>[0.85, 1.0, 1.35, 2.0];", "const languages = <String>['en', 'ar', 'ur'];"):
        assert needle in TEST, needle


def test_the_tests_cover_what_could_go_wrong_for_a_driver():
    for scenario in (
        "a hidden name stays hidden",
        "a choice made before the switch was removed is still shown on my own line, with no switch",
        "no internet: a clear message, not an empty page",
        "a month that cannot be loaded shows the reason and keeps the honour roll that was there",
        "the certificate number is shown for the awards that have a certificate, and for no other",
        "a flexible score says that lower is better",
        "arabic and urdu pages are right to left",
    ):
        assert scenario in TEST, scenario


# ---- badges and challenges (December 2026) -----------------------------------------------------------------------------------------

def test_badges_and_challenges_come_from_the_route_the_server_has_and_fail_quietly():
    feature = (ROOT / "backend" / "app" / "features" / "recognition_challenges.py").read_text(encoding="utf-8")
    rules = (ROOT / "backend" / "app" / "recognition_challenges_logic.py").read_text(encoding="utf-8")
    assert "@app.get('/api/v1/mobile/recognition-progress'," in feature
    assert "nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/recognition-progress')" in AWARDS
    driver_side = feature.split("# ---- the driver's side")[1]
    for key in ("badges", "safe_km", "safe_km_next", "challenges", "clean_award"):
        assert f"'{key}'" in driver_side, key
        assert f"data['{key}']" in AWARDS, key
    for key in ("top", "me", "ranked", "rule", "state", "reward", "days_left", "least_km", "name", "id"):
        assert f"challenge['{key}']" in AWARDS, key
        assert f"'{key}'" in feature + rules, key
    for badge in ("gold", "silver", "bronze", "most_improved", "challenge_winner", "safe_km", "clean_vehicle"):
        assert f"key == '{badge}'" in AWARDS and f"'{badge}'" in rules, badge
    for rule in ("safest_score", "fewest_speeding", "fewest_harsh", "cleanest_vehicle"):
        assert f"rule == '{rule}'" in AWARDS and f"'{rule}'" in rules, rule
    # an older server, or a failure, leaves the awards page as it was
    assert "extra = await widget.api.progress();\n      } catch (_) {\n        extra = null;" in AWARDS
    assert "if (progress != null) badgesSection(progress!)," in AWARDS and "if (progress != null) challengesSection(progress!)," in AWARDS
    # still only one thing the page writes
    assert AWARDS.count("nuqatiHttpPut(") == 1 and "nuqatiHttpPost(" not in AWARDS
    for name in ("badges and challenges", "never names a hidden driver", "the page is as it was", "fit a small phone with large text"):
        assert name in TEST, name
