"""Camera use by another app (a video call) while driving: always on (no switch), at the company's speed, recorded on the server
even when the phone was offline, and the driver warned. Privacy Mode moved from My points to Settings. App source checks."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
ZONES = (ROOT / 'backend' / 'app' / 'features' / 'geofence_zones.py').read_text(encoding='utf-8')
AUDIT = (ROOT / 'backend' / 'app' / 'features' / 'mobile_audit.py').read_text(encoding='utf-8')
WEB = (ROOT / 'web' / 'src' / 'App.tsx').read_text(encoding='utf-8')


def part(start, end):
    i = MAIN.index(start)
    return MAIN[i:MAIN.index(end, i)]


def test_there_is_no_switch_and_an_old_opt_out_is_ignored():
    assert 'setCameraActivityMonitoring' not in MAIN
    restore = part(' Future<void> restoreCameraActivityMonitoring() async {', ' void startCameraActivityObservation(){')
    assert "await _secureStore.delete(key:'nuqati_camera_activity_monitoring');" in restore and 'startCameraActivityObservation();' in restore


def test_the_speed_is_the_company_setting():
    assert 'camera_use_speed_kmh: float = Field(default=20,ge=5,le=120)' in ZONES, '20 km/h since December 2026 (it was 30)'
    assert "phase4['camera_use_speed_kmh']" in MAIN and 'cameraWarningSpeedKmh=cameraSpeed.toDouble();' in MAIN
    assert 'speed<=cameraWarningSpeedKmh)return;' in MAIN and 'speed<=30' not in MAIN
    assert 'not 5<=payload.speed_kmh<=250' in AUDIT
    assert "'camera_use_speed_kmh'" in WEB and 'Phone use while driving (call, typing, apps) counts above (km/h)' in WEB


def test_the_driver_is_told_not_to_use_video_calls():
    evaluate = part(' void evaluateCameraActivity(double speed){', ' Future<void> sendCameraActivityObservation(')
    assert 'Do not use video calls while driving. It is dangerous.' in evaluate
    assert 'لا تستخدم مكالمات الفيديو أثناء القيادة' in evaluate and 'ویڈیو کال نہ کریں' in evaluate
    assert 'notificationsEnabled' not in evaluate, 'shown even when coaching notifications are muted'


def test_an_observation_waits_on_the_phone_until_the_server_has_it():
    send = part(' Future<void> sendCameraActivityObservation(double speed) async {', ' Future<void> flushCameraObservations() async {')
    assert "db.insert('camera_observation_queue'" in send and send.index('db.insert(') < send.index('await flushCameraObservations();')
    flush = part(' Future<void> flushCameraObservations() async {', ' void notifyDriver(')
    assert "if(e.statusCode!=409&&e.statusCode!=422)return;" in flush and "db.delete('camera_observation_queue'" in flush
    assert 'unawaited(flushCameraObservations());   // every minute' in MAIN


def test_privacy_mode_is_in_settings_and_not_on_my_points():
    settings = part(' Widget settingsTab(){', '\n }\n')
    assert "value:privacyMode,onChanged:(_)=>unawaited(privacySwitchTapped())" in settings
    assert "tr(privacyMode?'Privacy Mode ON':'Privacy Mode OFF'" not in MAIN, 'the panel on My points is gone'
    tapped = part(' Future<void> privacySwitchTapped() async {', ' Future<void> togglePrivacy() async {')
    assert 'Trip in progress' in tapped and 'await togglePrivacy();' in tapped


SWIFT = (ROOT / 'driver_app' / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')


def test_the_check_runs_during_native_trips_on_both_phones():
    # startLocalMonitoring() returns at once on Android and iPhone (the native recorder owns GPS), so the check must run from the
    # 2-second native status poll, or it never runs on a phone (it did not before December 2026).
    assert ';});evaluateCameraActivity(fresh?nativeSpeed:0.0);' in MAIN


def test_iphone_reports_an_active_call_on_the_same_channel():
    assert 'import CallKit' in SWIFT
    assert 'FlutterEventChannel(name: "nuqati/camera_activity", binaryMessenger: messenger).setStreamHandler(NuqatiCallObserver.shared)' in SWIFT
    assert 'observer.calls.contains { $0.hasConnected && !$0.hasEnded }' in SWIFT
    assert "Platform.isIOS?'call_active_driving':'possible_camera_use_driving'" in MAIN
    assert "PHONE_USE_KINDS=('phone_call_driving','phone_text_driving','possible_camera_use_driving','call_active_driving')" in AUDIT
    assert "if payload.event_type not in PHONE_USE_KINDS:" in AUDIT, 'two events since December 2026; the older names stay for phones that have not updated'
    assert 'Do not use calls or video calls while driving. It is dangerous.' in MAIN
    assert '<td>{phoneUseText(r.event_type,lang)}</td>' in WEB
    ui = (ROOT / 'web' / 'src' / 'phoneUseUi.ts').read_text(encoding='utf-8')
    assert "'Phone call while driving'" in ui and "'Phone text while driving (typing or using an app)'" in ui
