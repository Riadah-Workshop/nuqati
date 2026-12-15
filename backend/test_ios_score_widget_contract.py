"""The iPhone score widget (the owner, 2026-12-10): the driver sees his score as a number on the Home Screen and the Lock Screen.
Read from the source; the Swift compiles only in the iOS jobs of CI, the Dart helper runs in driver_app/test, the server's
endpoint on a real database in test_mobile_score_summary_postgres.py."""
import plistlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIDGET_DIR = ROOT / "driver_app" / "ios_score_widget"
WIDGET = (WIDGET_DIR / "NuqatiScoreWidget.swift").read_text(encoding="utf-8")
NATIVE = (ROOT / "driver_app" / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
HELP = (ROOT / "driver_app" / "nuqati_driver_help.dart").read_text(encoding="utf-8")
SCRIPT = (ROOT / "ops" / "ios" / "add_score_widget.rb").read_text(encoding="utf-8")
ACTION = (ROOT / ".github" / "actions" / "ios-project" / "action.yml").read_text(encoding="utf-8")
SCORING = (ROOT / "backend" / "app" / "features" / "scoring.py").read_text(encoding="utf-8")


def test_three_sizes_small_wide_and_the_lock_screen_gauge():
    assert ".supportedFamilies([.systemSmall, .systemMedium, .accessoryCircular])" in WIDGET
    assert "@main\nstruct NuqatiScoreWidgetBundle: WidgetBundle" in WIDGET
    assert 'StaticConfiguration(kind: "NuqatiScoreWidget"' in WIDGET
    assert ".containerBackground(.fill.tertiary, for: .widget)" in WIDGET, "required from iOS 17, the widget's minimum"
    assert "DEPLOYMENT_TARGET = '17.0'" in SCRIPT


def test_the_app_and_the_widget_use_the_same_place_key_and_names():
    # the place: one keychain group, "<team>.<the app's bundle id>.widget"
    assert 'kSecAttrAccessGroup as String: prefix + (Bundle.main.bundleIdentifier ?? "") + ".widget"]' in NATIVE
    assert 'let suffix = ".ScoreWidget"' in WIDGET and "SUFFIX = '.ScoreWidget'" in SCRIPT
    assert 'return prefix + (id.hasSuffix(suffix) ? String(id.dropLast(suffix.count)) : id) + ".widget"' in WIDGET
    assert 'shared_group = "$(AppIdentifierPrefix)#{app_id}.widget"' in SCRIPT
    for source in (NATIVE, WIDGET):
        assert 'forInfoDictionaryKey: "NuqatiAppIdentifierPrefix"' in source
    assert "PREFIX_KEY = 'NuqatiAppIdentifierPrefix'" in SCRIPT and "plist[PREFIX_KEY] = '$(AppIdentifierPrefix)'" in SCRIPT
    # the item
    assert 'static let service = "nuqati.score.widget"' in WIDGET and 'static let account = "score"' in WIDGET
    assert 'kSecAttrService as String: "nuqati.score.widget"' in NATIVE and 'kSecAttrAccount as String: "score"' in NATIVE
    # the names: what Dart writes is what Swift decodes
    swift = set(re.findall(r"^    var (\w+): ", WIDGET[WIDGET.index("struct NuqatiScore: Codable {"):WIDGET.index("static let service")], re.M))
    dart = set(re.findall(r"^    '(\w+)': |^    out\['(\w+)'\] = ", HELP[HELP.index("Map<String, dynamic> nuqatiScoreWidgetData("):HELP.index("// ---- Company features")], re.M))
    dart = {a or b for a, b in dart}
    assert swift == dart == {"score", "period", "rag", "higherIsBetter", "trips", "distanceKm", "lastTrip", "language", "updatedAt",
                             "day", "dayReason", "minKm", "bars", "nextRefresh", "pass", "api"}


def test_the_widgets_only_network_is_its_own_score_with_its_own_pass_and_nothing_personal():
    # at 5 AM it asks for yesterday's score: one GET, its 30-day widget pass (not the app's sign-in), https only
    assert WIDGET.count("URLSession.shared.data(for: request)") == 1 and WIDGET.count("URLRequest(") == 1
    assert '"/api/v1/mobile/score-widget"' in WIDGET and '"Bearer " + pass' in WIDGET
    assert 'base.hasPrefix("https://")' in WIDGET
    for word in ("token", "CLLocation", "driver_id", "plate", "httpMethod = \"POST"):
        assert word not in WIDGET, word
    data = HELP[HELP.index("Map<String, dynamic> nuqatiScoreWidgetData("):HELP.index("// ---- Company features")]
    for word in ("name", "plate", "iqama", "phone", "latitude", "trip_id"):
        assert f"'{word}'" not in data, word


def test_the_app_refreshes_the_widget_and_clears_it_at_sign_out():
    refresh = MAIN[MAIN.index(" Future<void> refreshScoreWidget() async {"):MAIN.index(" Future<void> clearScoreWidget() async {")]
    assert "if(!(Platform.isIOS||Platform.isAndroid)||token.isEmpty||isPassenger)return;" in refresh, "both phones have a widget"
    assert "call('/api/v1/mobile/score-summary')" in refresh and "invokeMethod('updateScoreWidget',<String,dynamic>{'json':jsonEncode(nuqatiScoreWidgetData(summary,language,DateTime.now(),pass:pass,api:api))})" in refresh
    assert "call('/api/v1/mobile/score-widget-pass')" in refresh, "the widgets' own pass for the 5 AM refresh"
    assert MAIN.count("unawaited(refreshScoreWidget())") == 3, "when the app opens, every ten minutes, when it comes back"
    assert "refreshScoreWidget));if(mounted)setState(" in MAIN, "and when the language changes"
    clear = MAIN[MAIN.index(" Future<void> clearLocalSession() async {"):]
    assert clear.index("await clearScoreWidget();") < clear.index("timer?.cancel();")
    native = NATIVE[NATIVE.index('case "updateScoreWidget":'):]
    assert native.index("SecItemDelete(item as CFDictionary)") < native.index("SecItemAdd(add as CFDictionary, nil)") < native.index("WidgetCenter.shared.reloadAllTimelines()") < native.index("reply(stored)")
    assert "kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly" in native, "the Lock Screen gauge reads it while the phone is locked"
    assert "import WidgetKit" in NATIVE


def test_the_build_adds_the_widget_to_the_generated_project():
    step = ACTION[ACTION.index("- name: Add the score widget"):ACTION.index("- name: Dependencies and the iOS app icon")]
    assert "if: inputs.app == 'driver'" in step and 'ruby "$GITHUB_WORKSPACE/ops/ios/add_score_widget.rb" ios ios_score_widget' in step
    assert ACTION.index("prepare_ios_project.py") < ACTION.index("add_score_widget.rb"), "after the bundle id is set"
    for needle in ("project.new_target(:app_extension, NAME, :ios, DEPLOYMENT_TARGET, nil, :swift)",
                   "settings['PRODUCT_BUNDLE_IDENTIFIER'] = app_id + SUFFIX",
                   "config.base_configuration_reference = xcconfig",
                   "runner.add_dependency(target)",
                   "embed.symbol_dst_subfolder_spec = :plug_ins",
                   "runner.build_phases.move(embed, thin)",       # before Flutter's Thin Binary: after it Xcode reports a build cycle
                   "existing[GROUPS_KEY] = [own_group, shared_group]"):          # the app's own group stays the default
        assert needle in SCRIPT, needle
    files = re.search(r"FILES = %w\[([^\]]+)\]", SCRIPT).group(1).split()
    assert sorted(files) == sorted(p.name for p in WIDGET_DIR.iterdir()), "every file of the widget is copied"


def test_the_widget_has_the_apps_version_and_its_own_privacy_manifest():
    with (WIDGET_DIR / "Info.plist").open("rb") as handle:
        info = plistlib.load(handle)
    assert info["CFBundleShortVersionString"] == "$(FLUTTER_BUILD_NAME)" and info["CFBundleVersion"] == "$(FLUTTER_BUILD_NUMBER)"
    assert info["NSExtension"] == {"NSExtensionPointIdentifier": "com.apple.widgetkit-extension"}
    assert '#include? "../Flutter/Generated.xcconfig"' in (WIDGET_DIR / "Widget.xcconfig").read_text(encoding="utf-8")
    with (WIDGET_DIR / "PrivacyInfo.xcprivacy").open("rb") as handle:
        privacy = plistlib.load(handle)
    assert privacy["NSPrivacyTracking"] is False and privacy["NSPrivacyCollectedDataTypes"] == []
    assert privacy["NSPrivacyAccessedAPITypes"] == [], "the keychain is not one of Apple's listed APIs"


def test_no_app_group_anywhere_because_automatic_signing_cannot_make_one():
    """The first TestFlight run (10 December 2026) stopped at: the provisioning profile "doesn't match the entitlements file's value
    for the com.apple.security.application-groups entitlement"."""
    assert "GROUPS_KEY = 'keychain-access-groups'" in SCRIPT
    for source in (NATIVE, WIDGET):
        assert "UserDefaults(suiteName:" not in source
    step = ACTION[ACTION.index("- name: Add the score widget"):ACTION.index("- name: Dependencies and the iOS app icon")]
    assert '! grep -rq "com.apple.security.application-groups" ios/Runner/Runner.entitlements ios/NuqatiScoreWidget' in step
    for path in (ROOT / "ops" / "ios" / "Runner.driver.entitlements", ROOT / "ops" / "ios" / "PrivacyInfo.driver.xcprivacy"):
        assert "application-groups" not in path.read_text(encoding="utf-8") and "1C8F.1" not in path.read_text(encoding="utf-8")


def test_three_languages_and_western_digits():
    words = WIDGET[WIDGET.index("struct NuqatiWords {"):WIDGET.index("func nuqatiColor(")]
    assert len(re.findall(r'pick\("[^"]+", "[^"]+", "[^"]+"\)', words)) >= 11
    assert "String(Int(rounded))" in WIDGET and 'String(format: "%.1f", rounded)' in WIDGET


def test_the_servers_summary_is_the_drivers_own_month_by_the_official_function():
    body = SCORING[SCORING.index("@app.get('/api/v1/mobile/score-summary')"):SCORING.index("def driver_day_scores(")]
    assert "d=own_driver(db,user)" in body and "Trip.driver_id==d.id,Trip.company_id==d.company_id" in body
    assert "Trip.started_at>=start" in body and "REAL_TRIP" in body, "the real trips of the window, not passenger trips"
    assert "SCORE_SUMMARY_DAYS = 7" in SCORING and "period=company_score_period(db,d.company_id)" in body, "weekly unless the company is set to monthly"
    for source in (WIDGET, (ROOT / "driver_app" / "android_score_widget" / "NuqatiScoreWidgetProvider.kt").read_text(encoding="utf-8")):
        assert '"Last 7 days", "آخر 7 أيام", "پچھلے 7 دن"' in source and '"This month", "هذا الشهر", "اس مہینے"' in source
    assert "start=month_start_utc(now) if period=='monthly' else now-timedelta(days=SCORE_SUMMARY_DAYS)" in body, "the company's choice"
    assert body.count("calculate_safety_score(") == 2, "the month, and the newest trip"
    assert "rank" not in body, "nothing about other drivers"
