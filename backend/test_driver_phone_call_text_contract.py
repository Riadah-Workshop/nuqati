"""Driver app: two phone-use events while driving, a phone call and phone text (December 2026).

Source-level checks of how the app, the two native sides and the server fit together. The Dart rules are tested by Flutter in CI
(driver_app/test/driver_help_test.dart); the Kotlin and Swift are compiled there."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
DRIVER = ROOT / "driver_app"
MAIN = (DRIVER / "main.dart").read_text(encoding="utf-8")
HELP = (DRIVER / "nuqati_driver_help.dart").read_text(encoding="utf-8")
KOTLIN = (DRIVER / "android_camera_activity" / "MainActivity.kt").read_text(encoding="utf-8")
SWIFT = (DRIVER / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
AUDIT = (ROOT / "backend" / "app" / "features" / "mobile_audit.py").read_text(encoding="utf-8")
WORKFLOWS = ROOT / ".github" / "workflows"


def test_the_app_sends_the_two_names_the_server_accepts():
    assert "const String nuqatiPhoneCallEvent = 'phone_call_driving';" in HELP and "const String nuqatiPhoneTextEvent = 'phone_text_driving';" in HELP
    assert "PHONE_USE_KINDS=('phone_call_driving','phone_text_driving'," in AUDIT
    send = MAIN[MAIN.index(" Future<void> sendPhoneUseObservation(double speed,String kind) async {"):MAIN.index(" Future<void> refreshUsageAccess() async {")]
    assert "'event_type':kind,'speed_kmh':speed,'observed_at':" in send and "db.insert('camera_observation_queue'" in send
    assert send.index("db.insert(") < send.index("await flushCameraObservations();"), "kept on the phone until the server has it"


def test_it_is_asked_only_during_a_trip_above_the_companys_speed_and_never_in_privacy_mode():
    evaluate = MAIN[MAIN.index(" Future<void> evaluatePhoneUse(double speed) async {"):MAIN.index(" void recordPhoneUse(")]
    assert "if(privacyMode||tripId==null||speed<=cameraWarningSpeedKmh){phoneUseWatch.reset();inCab('phone_use',false,speed);return;}" in evaluate
    assert evaluate.index("speed<=cameraWarningSpeedKmh") < evaluate.index("invokeMethod<Map<dynamic,dynamic>>('phoneUseState')")
    assert "inMilliseconds<1500" in evaluate, "about every two seconds, not on every GPS point"
    assert "double cameraWarningSpeedKmh=20;" in MAIN and "phase4['camera_use_speed_kmh']" in MAIN, "20 km/h unless the company set another speed"
    assert "final calling=nuqatiPhoneCall(state), texting=nuqatiPhoneText(state,ios:Platform.isIOS);" in evaluate and "phoneUseWatch.observe(call:calling,text:texting,now:now)" in evaluate
    assert "unawaited(evaluatePhoneUse(speed));" in MAIN


def test_both_native_sides_answer_the_same_question_and_send_no_app_name():
    for source in (KOTLIN, SWIFT):
        assert '"phoneUseState"' in source
        for key in ('"call"', '"unlocked"'):
            assert key in source, key
    assert '"handled": NuqatiIOSNativeTracking.phoneHandled(tilt, at: now)' in SWIFT
    assert 'return mapOf("call" to call,"unlocked" to unlocked,"usage_access" to access,"app" to app)' in KOTLIN
    state = KOTLIN[KOTLIN.index("private fun phoneUseState()"):]
    state = state[:state.index("\n  }\n") + 5]
    assert "frontPackage" not in state and "packageName" not in state, "only the kind of app leaves the function, never its name"
    for kind in ('"maps"', '"nuqati"', '"home"', '"call"', '"system"', '"other"', '"unknown"'):
        assert kind in KOTLIN, kind
    assert '"com.google.android.apps.maps"' in KOTLIN and '"com.waze"' in KOTLIN
    assert "MODE_IN_CALL" in KOTLIN and "MODE_IN_COMMUNICATION" in KOTLIN, "the phone's own calls and calls inside apps"
    assert "READ_PHONE_STATE" not in KOTLIN and "AccessibilityService" not in KOTLIN, "no call log and no reading of other apps' screens"


def test_iphone_judges_handling_from_tipping_not_from_the_vehicle_turning():
    assert "static func phoneHandled(_ samples: [(t: Double, r: Double)], at: Double) -> Bool {" in SWIFT
    assert "let about = w.x * g.x + w.y * g.y + w.z * g.z" in SWIFT, "the rotation about the vertical (the vehicle turning) is taken out"
    assert "let wanted = asked || Date().timeIntervalSince1970 < phoneUseWantedUntil" in SWIFT
    assert "phoneUseWantedUntil = now + 20" in SWIFT and "phoneUseWantedUntil = 0   // the trip is over" in SWIFT, "the sensors stop by themselves"
    assert "UIApplication.shared.isProtectedDataAvailable" in SWIFT


def test_android_asks_for_usage_access_once_on_home_and_the_build_declares_it():
    assert "Widget usageAccessStrip()=>Platform.isAndroid&&usageAccess==false&&!usageAccessLater" in MAIN
    assert "  usageAccessStrip(),\n" in MAIN
    assert "class NuqatiUsageAccessStrip extends StatelessWidget" in HELP and "never what is in it" in HELP
    assert '"openUsageAccess" -> { startActivity(Intent(android.provider.Settings.ACTION_USAGE_ACCESS_SETTINGS)); result.success(true) }' in KOTLIN
    for name in ("build-android.yml", "build-driver-release.yml"):
        text = (WORKFLOWS / name).read_text(encoding="utf-8")
        assert 'android.permission.PACKAGE_USAGE_STATS" tools:ignore="ProtectedPermissions"' in text, name


def test_the_rules_are_tested():
    tests = (DRIVER / "test" / "driver_help_test.dart").read_text(encoding="utf-8")
    for name in ("a call is a call; phone text is unlocked and not a map", "it must last five seconds, counts once in five minutes",
                 "the two events have different words", "the Usage access strip says why"):
        assert name in tests, name
