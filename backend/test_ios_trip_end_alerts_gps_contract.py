"""iPhone, December 2026: a trip that never ended indoors, warnings that did not show, a GPS sign that never turned green.

Reported from a real iPhone (TestFlight): the countdown "Ends in N s" reached 0 and stuck (indoors), no notification for speeding / harsh
braking / harsh acceleration with the app open or closed, the GPS sign always orange, and two Settings buttons to be removed
("Send test notification", "Refresh GPS acquisition").

Causes found in the code, and what these tests pin (Swift and Flutter cannot run here; CI compiles both and runs the Dart tests):

1. TRIP END. The recorder ended a trip only inside process(fix), and only for a fix that passed the filters (accuracy 30 m or better, speed
   known). Inside a building the fixes are inaccurate, all are thrown away before the "stopped for 240 s" rule, so nothing ever ran it again:
   the countdown reached 0 and the trip stayed open. Now a 5-second timer ends the trip by the clock (checkTripEnd) from the last time a fix
   showed movement, and the countdown the app shows follows the same clock (idleSince).
2. WARNINGS. The recorder posts a local notification for a warning, but iOS does not show a notification posted while the app is open (only
   a delegate that asks for it does), so with the app open nothing appeared. The app first showed the warning itself; since the iPhone app got
   a notification presenter (test_ios_foreground_notifications_contract.py) iOS shows the recorder's own notification with the app open, and the
   app only keeps the warning card (a second notification under the same number would show twice). The recorder also words all seven kinds (the "excessive_*" ones fell back to raw text), keeps why a
   notification failed, and reports whether iOS allows notifications (shown in App Diagnostics). "Enable alerts" at the start of a trip asked
   the driver to open Settings without ever asking iOS (a phone that was never asked has nothing to switch on there).
3. GPS SIGN. On the iPhone the recorder owns the GPS; the sign was fed by the app's own position stream, which does not run there (and a
   watchdog on that stream turned it orange again). Now it follows the recorder: green = an accepted fix (accuracy 30 m or better, known speed,
   not older than 12 s) that is itself under 15 s old; a tap on the sign says what is missing.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
SWIFT = (APP / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
ADAPTIVE = (APP / "nuqati_adaptive.dart").read_text(encoding="utf-8")


def _swift_function(signature):
    start = SWIFT.index(signature)
    return SWIFT[start: SWIFT.index("\n    }\n", start)]


# ---- 1. trip end ----------------------------------------------------------------------------------------------------------------------

def test_the_recorder_ends_a_trip_by_the_clock_not_only_when_a_good_fix_arrives():
    check = _swift_function("private func checkTripEnd(")
    assert "guard activeTrip != 0 else { return }" in check
    assert "if lastMovingAt == nil { lastMovingAt = now }" in check, "a trip left open by a restart gets a whole delay"
    # the trip ended endDelay after the vehicle stopped, not at the moment this runs (see test_driver_trip_end_session_contract.py)
    assert "now.timeIntervalSince(since) >= endDelay { endTrip(at: since.addingTimeInterval(endDelay))" in check
    assert "now.timeIntervalSince(moving) >= endDelay { endTrip(at: moving.addingTimeInterval(endDelay))" in check
    install = SWIFT[SWIFT.index("func install(messenger"): SWIFT.index("// Every 5 seconds")]
    assert "Timer(timeInterval: 5, repeats: true)" in install and "RunLoop.main.add(timer, forMode: .common)" in install
    assert "private func tick() {\n        checkTripEnd()" in SWIFT
    assert "checkTripEnd()\n        for fix in locations { process(fix) }" in SWIFT, "a late fix first closes an overdue trip"


def test_moving_evidence_is_kept_and_cleared_with_the_trip():
    assert "} else { stationarySince = nil; lastMovingAt = fix.timestamp }" in SWIFT
    begin = _swift_function("private func beginTrip(")
    assert "lastMovingAt = time" in begin
    end = _swift_function("private func endTrip(")
    assert "lastMovingAt = nil" in end


def test_the_countdown_the_app_shows_follows_the_same_clock():
    idle = _swift_function("private func idleSince(")
    assert "if let since = stationarySince { return since }" in idle
    assert "now.timeIntervalSince(accepted) <= 20 { return nil }" in idle and "return moving" in idle
    assert '"stationary_since_ms":fmt(idleSince())' in SWIFT
    # the app's countdown is still computed from that field and the recorder's own delay
    assert "final endDelay=(state['trip_end_delay_s'] as num?)?.toInt()??240;" in MAIN
    assert "private let endDelay: TimeInterval = 240" in SWIFT


# ---- 3. GPS sign ----------------------------------------------------------------------------------------------------------------------

def test_the_recorder_tells_apart_why_a_fix_is_not_used():
    process = _swift_function("private func process(")
    for state in ("weak_signal", "stale_fix", "no_speed", "speed_spike", "rejected_displacement_spike"):
        assert f'"{state}"' in process, state
    assert "rejected_accuracy_or_spike" not in SWIFT + MAIN
    assert "fix.horizontalAccuracy < 0 || fix.horizontalAccuracy > 30" in process, "30 m or better is what the GPS sign promises"
    assert 'lastGpsState = "valid"' in process


def test_the_gps_sign_follows_the_recorder_and_nothing_turns_it_orange_behind_its_back():
    # iPhone and, since December 2026, Android: the recorder owns the GPS on both (test_driver_android_matches_ios_contract.py)
    assert "setState((){gpsReady=fresh;tripId=" in MAIN
    assert "final fresh=fixMs>0&&DateTime.now().millisecondsSinceEpoch-fixMs<15000;" in MAIN
    watchdog = MAIN[MAIN.index(" void startGpsWatchdog(){"): MAIN.index(" Future<void> refreshInbox()") if " Future<void> refreshInbox()" in MAIN else None]
    assert "if(!mounted||tripId==null||Platform.isIOS||Platform.isAndroid)return;" in watchdog


def test_a_tap_on_the_sign_says_what_the_colour_means_on_the_iphone_and_on_android():
    assert "onGpsTap:showGpsExplanation," in MAIN
    explanation = MAIN[MAIN.index(" void showGpsExplanation(){"): MAIN.index(" void startGpsWatchdog(){")]
    for needle in ("30 m or better", "15 seconds", "Privacy Mode is on", "Location is unavailable", "go outside or near a window"):
        assert needle in explanation, needle
    assert "ScaffoldMessenger.of(context).showSnackBar" in explanation
    assert "final VoidCallback? onGpsTap;" in ADAPTIVE and "key: const ValueKey('nuqati-gps-sign')" in ADAPTIVE


# ---- 2. warnings ----------------------------------------------------------------------------------------------------------------------

KINDS = ["speeding", "excessive_speeding", "harsh_braking", "excessive_harsh_braking", "harsh_acceleration", "excessive_harsh_acceleration", "harsh_cornering"]


def _swift_titles():
    block = SWIFT[SWIFT.index("let titles: [String: [String: String]] = ["): SWIFT.index('let language = prefs.string(forKey:"nuqati_language")')]
    return {kind: dict(re.findall(r'"(en|ar|ur)":"([^"]+)"', line)) for kind, line in re.findall(r'"([a-z_]+)": \[(.*?)\]', block)}


def _dart_titles():
    function = MAIN[MAIN.index("String nuqatiViolationText(String lang,String kind){"): MAIN.index("String nuqatiViolationText(String lang,String kind){") + 2200]
    result = {}
    for kind, en, ar, ur in re.findall(r"case '([a-z_]+)':return localizedAlert\(lang,'([^']+)','([^']+)','([^']+)'\);", function):
        result[kind] = {"en": en, "ar": ar, "ur": ur}
    return result


def test_every_kind_the_recorder_can_emit_has_a_warning_in_three_languages_and_the_app_says_the_same_words():
    emitted = set(re.findall(r'emit\("([a-z_]+)"', SWIFT)) | {"excessive_harsh_braking", "excessive_harsh_acceleration"}
    assert emitted <= set(KINDS), emitted - set(KINDS)
    swift, dart = _swift_titles(), _dart_titles()
    for kind in KINDS:
        assert set(swift[kind]) == {"en", "ar", "ur"}, kind
        assert swift[kind] == dart[kind], f"{kind}: the recorder and the app word it differently"


def test_the_recorders_notification_has_the_number_the_app_uses_and_keeps_what_went_wrong():
    emit = _swift_function("private func emit(")
    assert "lastEventId = Int(sqlite3_last_insert_rowid(database)); lastEventKind = kind; lastEventEmittedAt = Date()" in emit
    assert emit.index("lastEventId = Int(sqlite3_last_insert_rowid(database))") < emit.index('guard prefs.object(forKey:"nuqati_alerts") as? Bool != false else { return }')
    # posted through the recorder's own helper (marks it, and lets iOS show it with the app open)
    assert "deliver(content, identifier: String(100000 + lastEventId)) { [weak self] error in" in emit and "self?.lastAlertError = problem" in emit


def test_the_status_reports_the_notification_setting_the_last_failure_and_the_last_warning():
    status = _swift_function("private func status()")
    for key in ('"notification_auth":notificationAuth', '"last_alert_error":lastAlertError ?? ""', '"last_event_id":lastEventId', '"last_event_kind":lastEventKind', '"last_event_age_s"'):
        assert key in status, key
    refresh = _swift_function("private func refreshNotificationSettings()")
    for name in ("not_asked", "denied", "allowed", "provisional"):
        assert f'"{name}"' in refresh
    assert "getNotificationSettings" in refresh
    assert "refreshNotificationSettings()\n        startWatchdog()" in SWIFT, "looked at once when the recorder is installed, then every minute"


def test_with_the_app_open_the_app_shows_its_warning_card_once_and_only_for_a_fresh_one():
    poll = MAIN[MAIN.index(" @override void initState(){"): MAIN.index(" Future<void> checkForAppUpdate() async {")]
    # every recent warning not yet shown (the first version looked only at the last one, so a braking warning followed a second later by a
    # cornering warning was never shown)
    block = poll[poll.index("final recent=state['recent_events'];"): poll.index("// A geofence crossing:")]
    assert "if(eventId<=lastAlertedNativeEventId)continue;" in block and "lastAlertedNativeEventId=eventId;" in block
    assert "eventAge>=0&&eventAge<=20" in block, "opening the app does not replay old warnings"
    assert "WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed" in block, "in the background the recorder's own notification shows"
    assert "notificationsEnabled" in block
    assert "showViolationAlert(" not in block, "the recorder's notification is shown by iOS itself now: a second one would show twice"
    assert "notifyDriver(warning,severe:true);" in block
    # the app's own notification is shown with the alert and sound flags iOS needs in the foreground
    alert = MAIN[MAIN.index("Future<void> showViolationAlert("): MAIN.index("// Messages from the fleet manager.")]
    assert "DarwinNotificationDetails(presentAlert:true,presentSound:true,interruptionLevel:InterruptionLevel.timeSensitive)" in alert   # through a Focus (16 Dec 2026)


def test_enable_alerts_asks_ios_first_and_opens_settings_only_when_the_answer_was_no():
    dialog = MAIN[MAIN.index(" Future<void> remindNotificationsAtTripStart() async {"):]
    dialog = dialog[:dialog.index(" } finally")] if " } finally" in dialog else dialog[:3000]
    assert "final asked=await ph.Permission.notification.request();if(!asked.isGranted)await Geolocator.openAppSettings();" in dialog


def test_the_app_logs_whether_ios_lets_it_notify_in_its_numbers_only_line():
    line = MAIN[MAIN.index("IOS_TRIP_LIVE distance_m="): MAIN.index("\n", MAIN.index("IOS_TRIP_LIVE distance_m="))]
    assert "notifications=${state['notification_auth']}" in line and "last_alert_error=${state['last_alert_error']}" in line


# ---- the two buttons ------------------------------------------------------------------------------------------------------------------

def test_the_send_test_notification_and_refresh_gps_acquisition_buttons_and_their_code_are_gone():
    for gone in ("sendTestNotification", "Send test notification", "إرسال إشعار تجريبي", "Refresh GPS acquisition", "إعادة تنشيط استقبال GPS",
                 "refreshGpsMonitor", "Future<void> checkGps("):
        assert gone not in MAIN, gone
    settings = MAIN[MAIN.index(" Widget settingsTab(){"):]
    assert "Check tracking permissions" in settings, "the permissions check stays"
