"""iPhone, December 2026: a closed app that does not start a trip, geofence crossings that never showed, and warnings that were lost.

Reported from a real iPhone (TestFlight), after the warnings were made to show: only harsh cornering notifications arrived (not speeding,
harsh braking or harsh acceleration), a geofence entry or exit was never shown in the iPhone app (the Android recorder shows both), and the
trip must start by itself when the app is closed or the screen is locked.

What was found in the code, and what these tests pin (Swift and Flutter cannot run here; CI compiles both and runs the Dart tests):

1. STARTING BY ITSELF. The recorder was installed from `didInitializeImplicitFlutterEngine`, i.e. when the app's screen is created. When iOS
   starts a closed app in the background for a location event there is no screen, so nothing installed the recorder and nothing resumed the
   location updates. Now the app delegate hands the launch to the recorder at once (`launched(byLocationEvent:)`), and the recorder asks iOS to
   start the app again with two services: significant-change updates and a 150 m fence around where the phone is parked (placed again at every
   stop). A trip begun while the app is closed tells the driver with a notification.
2. GEOFENCES. Crossings were judged only by the Android recorder (and, for a speed advisory, by the app's own position stream, which does not
   run on the iPhone). The iPhone recorder now judges the company's zones (circle and polygon) as the Android recorder does, and the app shows
   a crossing itself while it is open.
3. WARNINGS. The app showed only the last warning the recorder had made: a braking warning followed a second later by a cornering warning
   (braking into a turn) was lost with the app open. The recorder now lists the last few, the app shows each one once. Whether a drive
   reached the limits at all could not be told from outside: the status and the diagnostics line now carry the peak speed, braking and
   acceleration of the trip next to the limits in force.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
SWIFT = (APP / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
DELEGATE = (APP / "ios_native_tracking" / "AppDelegate.swift").read_text(encoding="utf-8")
KOTLIN = (APP / "android_native_tracking" / "NuqatiNativeTrackingService.kt").read_text(encoding="utf-8")
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
PREPARE = (ROOT / "ops" / "ios" / "prepare_ios_project.py").read_text(encoding="utf-8")


def _swift_function(signature):
    start = SWIFT.index(signature)
    return SWIFT[start: SWIFT.index("\n    }\n", start)]


def _dart_function(signature):
    start = MAIN.index(signature)
    return MAIN[start: MAIN.index("\n}\n", start)]


# ---- 1. starting by itself ------------------------------------------------------------------------------------------------------------

def test_the_app_delegate_hands_the_launch_to_the_recorder_before_any_screen_exists():
    launch = DELEGATE[DELEGATE.index("didFinishLaunchingWithOptions"): DELEGATE.index("didRegisterForRemoteNotificationsWithDeviceToken")]
    assert "NuqatiIOSNativeTracking.shared.launched(byLocationEvent: launchOptions?[.location] != nil)" in launch
    assert launch.index("super.application(application, didFinishLaunchingWithOptions: launchOptions)") < launch.index("shared.launched(")
    # the project preparation refuses an app delegate that lost the call (it would build and silently never start a closed app)
    assert '"NuqatiIOSNativeTracking.shared.launched(byLocationEvent:"' in PREPARE
    # install() from the screen stays: it gives the recorder its channel to the app
    assert "NuqatiIOSNativeTracking.shared.install(messenger:" in DELEGATE


def test_a_launch_by_a_location_event_resumes_the_recorder_and_is_counted():
    launched = _swift_function("func launched(byLocationEvent: Bool) {")
    # a start in the background counts with or without the location key (Apple: the key is not present on every such launch)
    assert "let inBackground = UIApplication.shared.applicationState == .background" in launched
    assert "launchedBySystem = inBackground || (byLocationEvent && UIApplication.shared.applicationState != .active)" in launched
    assert 'noteWake(byLocationEvent ? "relaunch" : "relaunch_no_key")' in launched
    assert "resumeIfOwned()" in launched and "startWatchdog()" in launched
    resume = _swift_function("private func resumeIfOwned() {")
    assert "driverId > 0 && companyId > 0 && vehicleId > 0 && !privacy" in resume and "startTracking()" in resume
    note = _swift_function("private func noteWake(_ source: String) {")
    for key in ("nuqati_last_wake_ms", "nuqati_last_wake_source", "nuqati_wake_count"):
        assert key in note, key
    # one timer, whichever of launched() and install() comes first
    assert "guard watchdog == nil else { return }" in _swift_function("private func startWatchdog() {")


def test_tracking_asks_ios_to_start_the_app_again_with_two_services():
    start = _swift_function("private func startTracking() {")
    assert "location.startUpdatingLocation()" in start
    assert "CLLocationManager.significantLocationChangeMonitoringAvailable()" in start and "location.startMonitoringSignificantLocationChanges()" in start
    fence = _swift_function("private func refreshWakeFence(around fix: CLLocation) {")
    assert "locationAuth == .authorizedAlways" in fence, "a fence needs Always access"
    assert "CLLocationManager.isMonitoringAvailable(for: CLCircularRegion.self)" in fence
    # two circles around the same place: 150 m, and 500 m as the backup where small circles are reported late
    assert "for (identifier, radius) in [(wakeRegionId, 150.0), (wideRegionId, 500.0)] {" in fence
    assert "CLCircularRegion(center: fix.coordinate, radius: radius, identifier: identifier)" in fence
    assert "region.notifyOnEntry = false" in fence and "region.notifyOnExit = true" in fence
    assert "location.startMonitoring(for: region)" in fence
    assert "fix.distance(from: center) < 80" in fence, "the fence is not moved for every fix"
    assert "Date().timeIntervalSince(fenceSetAt) >= 30" in fence
    # leaving the fence resumes the recorder and frees the fence for the next stop; a refused fence is kept for the diagnostics
    exit_ = _swift_function("func locationManager(_ manager: CLLocationManager, didExitRegion region: CLRegion) {")
    assert '"wide_region_exit" : "region_exit")' in exit_ and "resumeIfOwned()" in exit_ and "fenceCenter = nil" in exit_
    failed = _swift_function("func locationManager(_ manager: CLLocationManager, monitoringDidFailFor region: CLRegion?, withError error: Error) {")
    assert "fenceError =" in failed


def test_the_fence_is_placed_where_the_vehicle_is_parked_and_only_then():
    process = _swift_function("private func process(_ fix: CLLocation) {")
    idle = process[process.index("if activeTrip == 0 {"): process.index("let tid = activeTrip")]
    assert "} else {\n                resetMovementCandidate()\n                if speed < 5 { refreshWakeFence(around: fix) }" in idle


def test_every_way_of_stopping_tracking_also_removes_what_can_start_the_app():
    stop = _swift_function("private func stopTracking() {")
    assert "location.stopUpdatingLocation()" in stop and "location.stopMonitoringSignificantLocationChanges()" in stop
    assert "location.stopMonitoring(for: region)" in stop and "region.identifier == wakeRegionId" in stop
    # privacy mode, sign-out and "stop" all go through it; nothing else stops the updates on its own
    assert SWIFT.count("location.stopUpdatingLocation()") == 1
    for case in ('case "stop": stopTracking();', 'prefs.set(true, forKey: "nuqati_privacy"); stopTracking();'):
        assert case in SWIFT, case
    assert re.search(r'case "clearRecordingOwner":.*?stopTracking\(\)', SWIFT, re.S)


def test_a_trip_begun_while_the_app_is_closed_tells_the_driver_and_only_then():
    begin = _swift_function("private func beginTrip(at time: Date) {")
    assert "if launchedBySystem && UIApplication.shared.applicationState != .active { notifyTripStarted() }" in begin
    notify = _swift_function("private func notifyTripStarted() {")
    assert 'identifier: "nuqati-trip-started"' in notify and 'prefs.object(forKey: "nuqati_alerts") as? Bool != false' in notify
    words = _swift_function("static func tripStartedText(language: String) -> String {")
    assert all(text in words for text in ("Nuqati started recording your trip.", "بدأ نقاطي تسجيل رحلتك.", "نقاطی نے آپ کا سفر ریکارڈ کرنا شروع کر دیا۔"))


def test_the_background_modes_and_permissions_it_needs_are_declared():
    assert '"UIBackgroundModes": ["location", "fetch", "audio"]' in PREPARE
    assert '"NSLocationAlwaysAndWhenInUseUsageDescription"' in PREPARE


def test_the_status_says_what_decides_a_start_by_itself():
    status = _swift_function("private func status() -> [String: Any] {")
    for key in ("location_auth", "launched_by_system", "wake_count", "last_wake_source", "last_wake_age_s", "fence", "fence_error", "regions"):
        assert f'result["{key}"]' in status, key
    names = _swift_function("private func locationAuthName() -> String {")
    for name in ("always", "when_in_use", "denied", "restricted", "not_asked"):
        assert f'"{name}"' in names


def test_the_app_writes_what_decides_a_start_by_itself_without_a_position():
    idle = MAIN[MAIN.index("IOS_WAKE_STATE location="): MAIN.index("\n", MAIN.index("IOS_WAKE_STATE location="))]
    assert re.findall(r"(\w+)=", idle) == ["location", "fence", "fence_error", "regions", "started_by_ios", "wakes", "last_wake", "last_wake_age_s",
                                             "bg_session", "service_session", "live_update_age_s", "live_update_error"]
    assert "Platform.isIOS&&id==null&&DateTime.now().difference(lastIdleLogAt).inMinutes>=5" in MAIN
    assert "IOS_WOKEN_BY_LOCATION source=${state['last_wake_source']} wakes=$wakeCount" in MAIN
    for forbidden in ("latitude", "longitude", "lat=", "lon="):
        assert forbidden not in idle


# ---- 2. geofences ---------------------------------------------------------------------------------------------------------------------

def test_the_recorder_judges_the_zones_of_the_company_policy_for_every_accepted_fix():
    process = _swift_function("private func process(_ fix: CLLocation) {")
    assert "evaluateZones(fix: fix, speedKmh: speed)" in process
    assert process.index("evaluateZones(") < process.index("if activeTrip == 0 {"), "the starting state is known before the trip begins"
    zones = _swift_function("private func evaluateZones(fix: CLLocation, speedKmh: Double) {")
    assert "fix.horizontalAccuracy > 0, fix.horizontalAccuracy <= 20" in zones, "accurate fixes only, as on Android"
    assert 'policy()["geofence_speed_zones"] as? [[String: Any]]' in zones
    # a crossing needs a known earlier state; the first fix only sets the state. Whether it is announced is decided in crossed()
    # (a recorded trip, or driving: test_driver_geofence_alerts_contract.py)
    assert "if let before = before, before != inside { crossed(zone, inside: inside, speedKmh: speedKmh) }" in zones
    assert "let remaining = zoneInside.filter { known.contains($0.key) }" in zones and "zoneInside = remaining" in zones, "a zone removed from the policy is forgotten"


def test_a_zone_is_a_circle_or_a_polygon_as_on_android_and_the_dashboard():
    contains = _swift_function("private func zoneContains(")
    assert '(zone["shape"] as? String) ?? "circle"' in contains
    assert 'zone["radius_m"]' in contains and "radius > 0" in contains
    assert 'zone["polygon_points"] as? [[Any]], points.count >= 3' in contains
    assert "(y1 > latitude) != (y2 > latitude)" in contains and "longitude < x1 + (latitude - y1) * (x2 - x1) / (y2 - y1)" in contains
    # the Android recorder reads the same fields in the same order: latitude first in a polygon point
    assert "val y1=a.optDouble(0);val x1=a.optDouble(1)" in KOTLIN
    assert "zone.optString(\"shape\", \"circle\") == \"circle\"" in KOTLIN


def test_a_crossing_is_announced_with_a_notification_number_the_app_shares():
    announce = _swift_function("private func announceZone(")
    assert "String(1_000_000 + seq)" in announce and "prefs.set(seq, forKey: \"nuqati_zone_seq\")" in announce
    assert 'prefs.object(forKey: "nuqati_alerts") as? Bool != false' in announce, "the driver's switch for alerts is honoured"
    assert "let over = inside && limit > 0 && speedKmh > limit" in announce, "entering a zone faster than its own limit gives the advice"
    assert "deliver(content, identifier: String(1_000_000 + seq))" in announce, "posted through the recorder's own helper (the presenter shows it with the app open)"


def _swift_literals(function_signature):
    body = _swift_function(function_signature)
    return [m.replace("\\(name)", "$name").replace("\\(limit)", "$limit") for m in re.findall(r'"([^"\n]+)"', body)]


def test_the_geofence_words_are_the_same_in_the_recorder_the_app_and_the_android_recorder():
    swift_words = [w for sig in ("static func zoneTitle(language: String) -> String {", "static func zoneText(language: String, name: String, inside: Bool, limitKmh: Double) -> String {")
                   for w in _swift_literals(sig) if w not in ("ar", "ur")]
    assert len(swift_words) >= 12
    dart = MAIN[MAIN.index("String nuqatiGeofenceTitle("): MAIN.index("Future<bool> trackingPermissionsReady()")]
    for word in swift_words:
        assert word in dart, f"{word!r}: the recorder and the app word it differently"
    # the plain entry and exit words are also the Android recorder's
    for word in ("Entered: ", "Exited: ", "دخول منطقة: ", "خروج من منطقة: ", "علاقے میں داخل: ", "علاقے سے باہر: ", "Nuqati geofence", "نقاطي - المنطقة الجغرافية", "نقاطی - جغرافیائی علاقہ"):
        assert word in KOTLIN and word in dart, word
    # the speed advice is the app's own (it was already given by the app on Android)
    for word in ("Entering $name. Speed limit $limit km/h. Reduce your speed.", "دخول منطقة $name. الحد $limit كم/س. يرجى تخفيف السرعة."):
        assert word in dart and word in MAIN


def test_the_app_shows_a_fresh_crossing_card_once():
    poll = MAIN[MAIN.index(" @override void initState(){"): MAIN.index(" Future<void> checkForAppUpdate() async {")]
    block = poll[poll.index("final zoneSeq="): poll.index("if(!mounted)return;", poll.index("final zoneSeq="))]
    assert "if(Platform.isIOS&&zoneSeq>0&&zoneSeq!=lastShownGeofenceSeq){" in block and "lastShownGeofenceSeq=zoneSeq;" in block
    assert "zoneAge>=0&&zoneAge<=20" in block and "notificationsEnabled" in block
    assert "WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed" in block
    assert "state['geofence_inside']==true" in block and "state['geofence_limit_kmh']" in block
    assert "showViolationAlert" not in block, "the notification is the recorder's; the app only fills its card"
    # a title of its own (the safety-alert title is for driving warnings)
    assert "Future<void> showViolationAlert(String message,int notificationId,{String? title}) async {" in MAIN
    assert "title??localizedAlert(lang,'Nuqati safety alert'" in MAIN


def test_the_status_carries_the_last_crossing():
    status = _swift_function("private func status() -> [String: Any] {")
    for key in ("geofence_seq", "geofence_name", "geofence_inside", "geofence_limit_kmh", "geofence_age_s", "zone_count"):
        assert f'result["{key}"]' in status, key


# ---- 3. warnings ----------------------------------------------------------------------------------------------------------------------

def test_the_recorder_lists_its_last_warnings_and_the_app_shows_each_once():
    emit = _swift_function("private func emit(")
    assert "recentEvents.append((id: lastEventId, kind: kind, at: Date()))" in emit
    assert emit.index("recentEvents.append(") < emit.index('guard prefs.object(forKey:"nuqati_alerts") as? Bool != false else { return }')
    assert "recentEvents.count > 8" in emit
    listed = _swift_function("private func recentEventsForApp() -> [[String: Any]] {")
    assert "<= 30" in listed and all(f'entry["{k}"]' in listed for k in ("id", "kind", "age_s"))
    assert 'result["recent_events"] = recentEventsForApp()' in _swift_function("private func status() -> [String: Any] {")
    poll = MAIN[MAIN.index(" @override void initState(){"): MAIN.index(" Future<void> checkForAppUpdate() async {")]
    assert "final recent=state['recent_events'];" in poll and "for(final raw in recent){" in poll
    # the old single-slot reading is gone
    assert "final eventId=(state['last_event_id']" not in poll


def test_the_recorder_reports_what_the_drive_reached_next_to_the_limits_in_force():
    process = _swift_function("private func process(_ fix: CLLocation) {")
    assert "peakSpeedKmh = max(peakSpeedKmh, speed)" in process
    assert "if measured < 0 { peakBrake = max(peakBrake, -measured) } else { peakAccel = max(peakAccel, measured) }" in process
    assert "peakBrake = 0; peakAccel = 0; peakSpeedKmh = 0" in _swift_function("private func beginTrip(at time: Date) {")
    status = _swift_function("private func status() -> [String: Any] {")
    for key, call in (("limit_kmh", 'threshold("speeding_kmh", 100, from: p)'), ("brake_limit_ms2", 'threshold("harsh_brake_ms2", 3, from: p)'),
                      ("accel_limit_ms2", 'threshold("harsh_accel_ms2", 3, from: p)')):
        assert f'result["{key}"] = {call}' in status, key
    assert 'result["policy_loaded"] = prefs.string(forKey: "nuqati_policy") != nil' in status
    # the limits are the ones the judging uses
    evaluate = _swift_function("private func evaluateEvents(")
    assert 'threshold("speeding_kmh",100,from:p)' in evaluate and 'threshold("harsh_brake_ms2",3,from:p)' in evaluate and 'threshold("harsh_accel_ms2",3,from:p)' in evaluate
