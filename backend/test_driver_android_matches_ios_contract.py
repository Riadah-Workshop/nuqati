"""Driver app, December 2026: the designs that only the iPhone had are on Android too.

The two phones share one Flutter code base, so most screens were always the same. Three designs had been written for the iPhone only,
each behind `Platform.isIOS`: the pull-down shortcuts of the home screen (Messages, My awards, My vehicle), the GPS sign that can be
tapped and follows the recorder, and the orange banner while the phone's power saving is on (Low Power Mode there, Battery Saver on
Android). This test reads the sources (Flutter is not available to it); what the code does is proven in CI by
driver_app/test/driver_help_test.dart (job "Driver app analyze" in ci-flutter.yml) and by the Android build.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
HELP = (APP / "nuqati_driver_help.dart").read_text(encoding="utf-8")
TEST = (APP / "test" / "driver_help_test.dart").read_text(encoding="utf-8")
KOTLIN = (APP / "android_camera_activity" / "MainActivity.kt").read_text(encoding="utf-8")


def _line(source, start):
    i = source.index(start)
    return source[source.rfind("\n", 0, i) + 1:source.find("\n", i)]


def _between(source, start, end):
    i = source.index(start)
    return source[i:source.index(end, i)]


# ---- the screens: no layout decision is left to the platform ---------------------------------------------------------------------------

def test_no_page_of_the_driver_app_decides_its_layout_by_platform():
    home = _between(MAIN, " Widget homeTab()", " Future<void> getAssistanceContacts()")
    settings = _between(MAIN, " Widget settingsTab()", " Widget navItem(")
    build = MAIN[MAIN.index(" @override Widget build(BuildContext context)=>Scaffold("):]
    for name, text in (("home", home), ("settings", settings), ("build", build)):
        assert "Platform.isIOS" not in text, f"the {name} page must look the same on Android"
        assert "Platform.isAndroid" not in text, f"the {name} page must look the same on iPhone"


def test_the_home_pull_down_panel_is_on_both_phones():
    home = _between(MAIN, " Widget homeTab()", " Future<void> getAssistanceContacts()")
    assert "NuqatiShortcutsPanel(open:shortcutsOpen,language:language,unread:inboxUnread," in home
    assert "children:[messagesAction(),awardsAction(),vehicleActions()]" in home
    body = _line(MAIN, "NuqatiPullRevealHost(reveal:pullReveal")
    assert "enabled:token.isNotEmpty&&!isPassenger&&(tab==0||tab==2)," in body, "a pull on the home list opens it on Android as well"
    # the rules the panel follows must handle a list that does not bounce (Android) as well as one that does (iPhone)
    assert "notification is OverscrollNotification" in HELP and "notification is ScrollUpdateNotification" in HELP
    assert "clamping list" in TEST and "bouncing list" in TEST


# ---- the GPS sign ---------------------------------------------------------------------------------------------------------------------

def test_the_gps_sign_can_be_tapped_and_follows_the_recorder_on_both_phones():
    home = _between(MAIN, " Widget homeTab()", " Future<void> getAssistanceContacts()")
    assert "onGpsTap:showGpsExplanation," in home
    assert "onGpsTap:Platform.isIOS" not in MAIN
    # the recorder's status (every 2 seconds) says whether a fresh accepted fix exists; Android's status has the same fields
    assert "setState((){gpsReady=fresh;tripId=" in MAIN
    assert "if(Platform.isIOS)gpsReady=fresh" not in MAIN
    for field in ("last_accepted_fix_ms", "gps_state", "last_gps_callback_ms"):
        assert f'"{field}"' in KOTLIN, f"Android's native status must report {field}"


def test_the_app_own_gps_watchdog_does_not_run_where_the_recorder_owns_the_gps():
    # On Android the Dart position stream is not running either (startLocalMonitoring returns), so the watchdog would turn the sign
    # orange and write "GPS signal lost" 20 seconds into every trip that was started from the app.
    watchdog = _between(MAIN, " void startGpsWatchdog()", " void startLocalMonitoring()")
    assert "if(!mounted||tripId==null||Platform.isIOS||Platform.isAndroid)return;" in watchdog
    assert "if(Platform.isAndroid || Platform.isIOS)return;" in _between(MAIN, " void startLocalMonitoring()", " int? tripId;")


def test_the_gps_explanation_speaks_android_where_it_names_a_setting():
    text = _between(MAIN, " void showGpsExplanation()", " void startGpsWatchdog()")
    assert "Platform.isAndroid?localizedAlert(language,'Location is unavailable. Check that Location is on" in text
    assert "Nuqati is set to Always in Settings" in text, "the iPhone wording is still there"
    # the Android wording exists in the three languages (localizedAlert takes English, Arabic and Urdu)
    android = text[text.index("Platform.isAndroid?localizedAlert("):]
    android = android[:android.index(":localizedAlert(")]
    assert "طوال الوقت" in android and "ہر وقت" in android


# ---- the power saving banner -----------------------------------------------------------------------------------------------------------

def test_the_power_saving_banner_is_watched_on_both_phones_in_each_phones_words():
    assert "startPowerSaveWatch();if(!Platform.isIOS){await checkBatterySaverWarning();}" in MAIN
    assert "NuqatiPowerSaveBanner(language:language,android:Platform.isAndroid," in MAIN
    assert "if(token.isNotEmpty&&powerSaveOn)powerSaveBanner()" in MAIN, "on top of every screen once signed in, as on the iPhone"
    assert "NuqatiPowerSaveWords nuqatiPowerSaveWords(String language, {bool android = false})" in HELP
    assert "final bool android;" in HELP and "android: android" in HELP
    assert "Battery Saver is on" in HELP and "Settings > Battery > Battery Saver" in HELP
    for needed in ("وضع توفير الطاقة مفعّل", "بیٹری سیور آن ہے"):
        assert needed in HELP, needed
    # the iPhone words are untouched
    assert "Low Power Mode is on" in HELP and "Settings > Battery > Low Power Mode" in HELP


def test_android_opens_its_own_battery_saver_settings_and_is_not_asked_again_every_ten_minutes():
    opener = _between(MAIN, " Future<void> openPowerSaveSettings()", " Widget powerSaveBanner()")
    assert "if(Platform.isAndroid){await nuqatiNative.invokeMethod('openPowerSaveSettings');}else{await Geolocator.openAppSettings();}" in opener
    assert '"openPowerSaveSettings" ->' in KOTLIN and "ACTION_BATTERY_SAVER_SETTINGS" in KOTLIN
    assert '"isPowerSaveMode" ->' in KOTLIN, "the same question the iPhone recorder answers"
    refresh = _between(MAIN, " Future<void> refreshPowerSave()", " Future<void> openPowerSaveSettings()")
    assert "showPowerSavePrompt" not in refresh, "no repeating prompt on either phone (24 December 2026: the iPhone's was removed); Android has its one-time dialog"
    assert "Future<void> checkBatterySaverWarning()" in MAIN


# ---- the tests that prove it in CI ------------------------------------------------------------------------------------------------------

def test_ci_runs_the_android_widget_tests():
    assert "group('every Android screen'" in TEST and "group('Android: Battery Saver banner and prompt'" in TEST
    assert "android: true" in TEST
    ci = (ROOT / ".github" / "workflows" / "ci-flutter.yml").read_text(encoding="utf-8")
    assert "flutter test --no-pub test/driver_help_test.dart" in ci
