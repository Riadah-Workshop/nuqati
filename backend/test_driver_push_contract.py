"""The phone side of push notifications (iPhone and Android), checked without a phone, Xcode or Gradle: what the Swift part asks Apple and hands to Dart, that Dart
gives the server the address at the right moments and takes it back at sign-out, that the names Dart and Swift use for each other and the
paths Dart calls on the server are the same, that every build copies and tests the new library, and that the entitlement and the privacy
answers are in the generated project. (That Apple or Google accepts it is only proven by the real-phone steps: docs/IOS.md section 5 item 13, docs/OPERATIONS.md section 16.)"""
import plistlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
WORKFLOWS = ROOT / ".github" / "workflows"


def read(path) -> str:
    return Path(path).read_text(encoding="utf-8")


MAIN = read(APP / "main.dart")
PUSH = read(APP / "driver_push.dart")
DELEGATE = read(APP / "ios_native_tracking" / "AppDelegate.swift")
RECORDER = read(APP / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift")
ACTIVITY = read(APP / "android_camera_activity" / "MainActivity.kt")
SERVER = read(ROOT / "backend" / "app" / "features" / "push.py")


# ---- Swift ----------------------------------------------------------------------------------------------------------------

def test_the_app_asks_apple_for_the_address_after_it_has_started_and_passes_the_answer_on():
    launch = DELEGATE[DELEGATE.index("didFinishLaunchingWithOptions"):DELEGATE.index("didRegisterForRemoteNotificationsWithDeviceToken")]
    assert launch.index("super.application(application, didFinishLaunchingWithOptions: launchOptions)") < launch.index("application.registerForRemoteNotifications()")
    assert "return launched" in launch
    ok = DELEGATE[DELEGATE.index("didRegisterForRemoteNotificationsWithDeviceToken"):DELEGATE.index("didFailToRegisterForRemoteNotificationsWithError")]
    assert "NuqatiIOSNativeTracking.shared.pushRegistered(deviceToken)" in ok
    assert "super.application(application, didRegisterForRemoteNotificationsWithDeviceToken: deviceToken)" in ok   # plugins listen to it too
    failed = DELEGATE[DELEGATE.index("didFailToRegisterForRemoteNotificationsWithError"):DELEGATE.index("func didInitializeImplicitFlutterEngine")]
    assert "NuqatiIOSNativeTracking.shared.pushFailed(error)" in failed and "super.application(application, didFailToRegisterForRemoteNotificationsWithError: error)" in failed


def test_the_recorder_keeps_the_address_as_lower_case_hex_and_hands_it_to_dart_with_the_reason_it_has_none():
    assert 'deviceToken.map { String(format: "%02x", $0) }.joined()' in RECORDER
    case = RECORDER[RECORDER.index('case "pushToken":'):RECORDER.index('case "openPowerSaveSettings"')]
    assert 'let token: Any = pushToken.map { $0 as Any } ?? NSNull()' in case and 'reply(["token": token, "error": problem])' in case
    assert "registerForRemoteNotifications()" in case and "if pushToken == nil" in case   # a phone that has none asks Apple again
    assert "import UIKit" in RECORDER   # UIApplication


def test_the_address_is_never_written_to_a_log_or_to_disk_by_the_phone():
    for source, name in ((RECORDER, "recorder"), (MAIN, "main.dart"), (PUSH, "driver_push.dart")):
        for line in source.splitlines():
            if "pushToken" in line or "addressOfPhone" in line:
                assert not re.search(r"\b(print|NSLog|debugPrint|os_log)\(", line), f"{name}: {line.strip()[:100]}"
                for logged in re.findall(r"nuqatiLog\(([^)]*)\)", line):   # the log call may share the line, but must not be given the address
                    assert not re.search(r"addressOfPhone|pushToken|\bvalue\b", logged), f"{name}: {line.strip()[:100]}"
                assert "UserDefaults" not in line and "prefs.set" not in line and "_secureStore.write" not in line, f"{name}: {line.strip()[:100]}"


# ---- Dart and its names ---------------------------------------------------------------------------------------------------

def test_dart_gives_the_server_the_address_at_every_inbox_check_on_an_iphone_and_on_android():
    check = MAIN[MAIN.index(" Future<void> refreshInbox() async {"):MAIN.index(" Future<void> unregisterPush() async {")]
    assert "if(Platform.isIOS||Platform.isAndroid)unawaited(pushRegistrar.ensure(language));" in check
    assert check.index("nuqatiCheckInbox(api)") < check.index("pushRegistrar.ensure(language)")
    assert "if(token.isEmpty)return;" in check   # nothing is sent before sign-in
    assert "import 'driver_push.dart';" in MAIN


def test_the_channel_method_and_the_server_paths_are_the_ones_on_the_other_side():
    assert "invokeMapMethod<String,dynamic>('pushToken')" in MAIN and 'case "pushToken":' in RECORDER
    paths = re.findall(r"@app\.post\('(/api/v1/mobile/push/[a-z]+)'", SERVER)
    assert sorted(paths) == ["/api/v1/mobile/push/register", "/api/v1/mobile/push/test", "/api/v1/mobile/push/unregister"]
    for path in paths:
        if path.endswith("/test"):   # the platform travels in the address: older iPhone builds send none and the server reads that as iOS
            assert f"call('{path}?platform=${{Platform.isAndroid?'android':'ios'}}',method:'POST'" in MAIN, path
        else:
            assert f"call('{path}',method:'POST'" in MAIN, path
    # what Dart sends is what the server's models read
    assert "body:{'token':addressOfPhone,'language':lang,'platform':Platform.isAndroid?'android':'ios'}" in MAIN
    assert re.search(r"class PushRegistration\(BaseModel\):\s+token: str.*\s+language: str.*\s+platform: str", SERVER)
    assert "body:{'token':value,'platform':Platform.isAndroid?'android':'ios'}" in MAIN
    assert re.search(r"class PushUnregistration\(BaseModel\):\s+token: str.*\s+platform: str", SERVER)
    assert "platform: str = 'ios'" in SERVER   # the parameter of the test route


def test_signing_out_takes_the_phone_off_the_server_before_the_session_ends_and_a_failure_does_not_block_it():
    logout = MAIN[MAIN.index(" Future<void> logout()async{"):]
    logout = logout[:logout.index("timer?.cancel();timer=null;inboxTimer")]
    assert logout.index("await unregisterPush();") < logout.index("await call('/api/v1/auth/driver-logout',method:'POST');")
    method = MAIN[MAIN.index(" Future<void> unregisterPush() async {"):MAIN.index(" Future<void> sendTestNotification() async {")]
    assert "if(!(Platform.isIOS||Platform.isAndroid))return;" in method and "catch(e){await nuqatiLog('PUSH_UNREGISTER_FAILED',e);}" in method
    assert method.rindex("pushRegistrar.forget();") > method.index("catch(e)")   # forgotten whether or not the server answered


def test_the_test_button_is_in_settings_on_both_phones_and_checks_permission_before_asking_the_server():
    settings = MAIN[MAIN.index(" Widget settingsTab()=>Column("):MAIN.index("Refresh GPS acquisition")]
    assert "if(Platform.isIOS||Platform.isAndroid)action(localizedAlert(language,'Send test notification','إرسال إشعار تجريبي','ٹیسٹ اطلاع بھیجیں'),sendTestNotification,secondary:true)," in settings
    method = MAIN[MAIN.index(" Future<void> sendTestNotification() async {"):MAIN.index(" void startInboxPolling(){")]
    assert method.index("ph.Permission.notification.status") < method.index("pushRegistrar.ensure(language,force:true)") < method.index("call('/api/v1/mobile/push/test?platform=")
    assert "nuqatiPushTestMessage(language,answer,allowed:allowed,android:Platform.isAndroid)" in method
    assert "Geolocator.openAppSettings()" in method and "if(!allowed)" in method   # a way to the iPhone's notification settings
    assert method.count("setState(()=>busy=") == 2 and "if(busy)return;" in method


def test_the_dart_library_never_imports_the_app_or_a_plugin_so_every_build_can_compile_it():
    imports = re.findall(r"^import .*;$", PUSH, re.M)
    assert imports == [], imports   # core Dart only: it is copied beside main.dart and tested without a phone


# ---- every build and CI -------------------------------------------------------------------------------------------------

def test_every_build_copies_and_analyses_the_library_and_ci_tests_it():
    for name in ("build-android.yml", "build-driver-release.yml"):
        text = read(WORKFLOWS / name)
        assert "cp driver_push.dart lib/driver_push.dart" in text and "test -s driver_push.dart" in text, name
        assert "flutter analyze --no-pub --no-fatal-infos --no-fatal-warnings lib/driver_push.dart" in text, name
    assert "nuqati_driver_help.dart driver_push.dart" in read(ROOT / ".github" / "actions" / "ios-project" / "action.yml")
    ci = read(WORKFLOWS / "ci-flutter.yml")
    assert "driver_push.dart nuqati_home_test.dart; do" in ci
    assert "flutter test --no-pub test/driver_push_test.dart" in ci and "lib/driver_push.dart test/driver_push_test.dart" in ci
    assert ci.index("rm -f test/widget_test.dart") < ci.index("flutter test --no-pub test/driver_push_test.dart")
    assert (APP / "test" / "driver_push_test.dart").is_file()


# ---- the project Xcode builds -------------------------------------------------------------------------------------------------

def test_the_entitlement_asks_for_push_and_nothing_else():
    with (ROOT / "ops" / "ios" / "Runner.driver.entitlements").open("rb") as handle:
        assert plistlib.load(handle) == {"aps-environment": "development"}   # Xcode makes it "production" for TestFlight and the App Store


def test_the_privacy_answers_name_the_device_identifier():
    with (ROOT / "ops" / "ios" / "PrivacyInfo.driver.xcprivacy").open("rb") as handle:
        data = plistlib.load(handle)
    device = [item for item in data["NSPrivacyCollectedDataTypes"] if item["NSPrivacyCollectedDataType"] == "NSPrivacyCollectedDataTypeDeviceID"]
    assert len(device) == 1
    assert device[0]["NSPrivacyCollectedDataTypeTracking"] is False and device[0]["NSPrivacyCollectedDataTypePurposes"] == ["NSPrivacyCollectedDataTypePurposeAppFunctionality"]
    assert "Device ID" in read(ROOT / "docs" / "IOS.md")


def test_the_documents_no_longer_say_there_is_no_push_and_say_where_it_is_set_up():
    ios = read(ROOT / "docs" / "IOS.md")
    assert "No remote push notifications" not in ios
    assert "docs/OPERATIONS.md` section 14" in ios and "13. **Notifications with the app closed:**" in ios


# ---- Android --------------------------------------------------------------------------------------------------------------

def test_android_answers_the_same_channel_method_with_the_same_two_keys_dart_reads():
    handler = ACTIVITY[ACTIVITY.index('"pushToken" ->'):ACTIVITY.index('"isPowerSaveMode" ->')]
    assert "com.google.firebase.messaging.FirebaseMessaging.getInstance().token.addOnCompleteListener" in handler
    assert 'result.success(mapOf("token" to address,"error"' in handler and 'result.success(mapOf("token" to null,"error" to "not_configured"))' in handler
    assert "catch(e:IllegalStateException)" in handler, "a build without the Firebase file must answer, not crash"
    assert "invokeMapMethod<String,dynamic>('pushToken')" in MAIN and "final value=answer?['token']" in MAIN
    for line in handler.splitlines():   # the address goes to Dart and nowhere else
        assert not re.search(r"\b(Log\.|println|print\(|putString|edit\(\))", line), line.strip()


def test_the_android_address_is_never_lower_cased_on_the_phone_and_the_notice_is_removed_by_its_tag():
    assert "toLowerCase" not in PUSH.replace("never changed: an Android token is case-sensitive (the server lower-cases iPhone ones)", "")
    assert "nuqatiAlerts.cancel(0,tag:'nuqati-message')" in MAIN
    for callback in ("show:(id,title,body)async{await nuqatiClearGenericMessageNotice();", "showSummary:(count)async{await nuqatiClearGenericMessageNotice();"):
        assert callback in MAIN, callback
    assert "unawaited(nuqatiClearGenericMessageNotice());" in MAIN[MAIN.index(" Future<void> refreshInbox() async {"):MAIN.index(" Future<void> unregisterPush() async {")]
    function = MAIN[MAIN.index("Future<void> nuqatiClearGenericMessageNotice() async {"):MAIN.index("Future<int?> nuqatiCheckInbox(String api) async {")]
    assert "if(!Platform.isAndroid)return;" in function and "catch(_){}" in function, "it can never break the inbox check"


def test_the_channel_the_server_names_is_created_before_the_first_notice_can_arrive():
    init = MAIN[MAIN.index("Future<void> initializeViolationAlerts("):MAIN.index("Future<void> showViolationAlert(")]
    assert "AndroidNotificationChannel('nuqati_messages_v1','Messages from your company'" in init and "importance:Importance.high" in init


def test_the_android_builds_prepare_firebase_after_the_package_is_set_and_before_the_build():
    release = read(WORKFLOWS / "build-driver-release.yml")
    step = "Prepare Firebase for push notifications"
    assert release.index("Configure Android package, SDK and release signing") < release.index(step) < release.index("Build signed Google Play AAB")
    assert "GOOGLE_SERVICES_JSON: ${{ secrets.DRIVER_GOOGLE_SERVICES_JSON }}" in release
    assert '--project-dir .' in release and "--lenient" not in release[release.index(step):release.index("Restore upload keystore")], "a release must fail on a secret that does not fit"
    apk = read(WORKFLOWS / "build-android.yml")
    assert apk.index(step) < apk.index("Build Android APK")
    prepared = apk[apk.index(step):apk.index("Install dependencies", apk.index(step))]
    assert "--lenient" in prepared and "pull_request" in prepared and "com.example.nuqati_driver" in prepared
    assert "if: github.event_name != 'pull_request'" in apk[apk.index("Publish APK to GitHub Releases"):][:200], "a pull request publishes nothing"
    assert "pull_request:" in apk and "ops/android/**" in apk, "a pull request compiles the Android code too"
    for name, text in (("release", release), ("apk", apk)):
        assert "$GITHUB_WORKSPACE/ops/android/prepare_firebase.py" in text, name
        assert text.count("secrets.DRIVER_GOOGLE_SERVICES_JSON") == 1 and "GOOGLE_SERVICES_JSON: ${{ secrets.DRIVER_GOOGLE_SERVICES_JSON }}" in text, name   # only through env

