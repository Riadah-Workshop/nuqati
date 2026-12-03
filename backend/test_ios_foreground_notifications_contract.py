"""iPhone, December 2026: notifications that stayed inside the app, a trip that ended without a word, and an app that was ended unseen.

Reported from a real iPhone (TestFlight), after the Settings and trip-end rounds: with the app open a warning only appeared inside the
app, never as a notification (the driver wants it exactly as with the screen locked); when the app is closed the driver wants it to go
on working; and when a trip has ended the driver wants a notification asking him to open Nuqati to see his score.

What was found, and what these tests pin (Swift and Flutter cannot run here; CI compiles the Swift on a macOS simulator and analyses the Dart):

1. NOTIFICATIONS WITH THE APP OPEN. iOS shows a notification that arrives while its app is in front only if the app's notification-center
   delegate agrees (`willPresent`). The iPhone app had no such delegate that answered for the recorder's notifications, so a warning or a
   geofence alert was posted and then hidden by iOS; the app had to show its own copy through the notification plugin, which needs the
   plugin to be the delegate as well. `NuqatiNotificationPresenter` now answers for every notification (banner, list, sound), remembers the
   delegate that was there and hands the taps on to it, and puts itself back whenever a plugin has taken the centre over (before every post
   and on every status call). The app's duplicate notification is gone (it would show twice); the warning card inside the app stays.
2. TRIP COMPLETED. Android posts "Open Nuqati to review your driving score." when it ends a trip (notifyTripCompleted); the iPhone recorder
   posted nothing. It now does, with the same words, unless the driver has turned alerts off or the trip ended long ago.
3. THE APP ENDED. iOS 26 does not start an app the driver swiped away for a location event (reported on Apple's developer forums; Apple's
   documentation says a terminated app is relaunched, the behaviour of the phone says otherwise), so a recorder that is no longer running
   cannot be made to run. What can be done: while a trip is open the recorder keeps a notification scheduled a few minutes ahead and moves
   it forward every 30 seconds, so iOS itself delivers it once the recorder has stopped moving it: "Nuqati stopped recording your trip.
   Open Nuqati to keep it recording."
4. STARTING AGAIN LIKE ANDROID (asked for next). Everything Apple offers to start an ended app is now used together: significant-change
   updates, two exit circles around the parked phone (150 m and 500 m), the visit service, and on iOS 17+ a background activity session
   with the live-updates stream (iOS 18+: a service session for "Always"), all created again at every start of the app, also a start in
   the background. Apple's engineers state that these services start an app the driver removed from the app switcher (plain continuous
   updates alone do not) and after a restart of the phone once it has been unlocked; one report says iOS 26 no longer does the first.
   The diagnostics show which service woke the app, so the phone answers the question.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
SWIFT = (APP / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
KOTLIN = (APP / "android_native_tracking" / "NuqatiNativeTrackingService.kt").read_text(encoding="utf-8")
MAIN = (APP / "main.dart").read_text(encoding="utf-8")


def _swift_function(signature):
    start = SWIFT.index(signature)
    return SWIFT[start: SWIFT.index("\n    }\n", start)]


def _literals(function_signature):
    return re.findall(r'"([^"\n]+)"', _swift_function(function_signature))


PRESENTER = SWIFT[SWIFT.index("final class NuqatiNotificationPresenter"): SWIFT.index("final class NuqatiIOSNativeTracking")]


# ---- 1. notifications with the app open ----------------------------------------------------------------------------------------------

def test_the_presenter_asks_ios_to_show_every_notification_with_the_app_open():
    will = PRESENTER[PRESENTER.index("func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent"):]
    will = will[: will.index("\n    }\n")]
    assert "completionHandler([.banner, .list, .sound])" in will, "shown as a banner, kept in the list, with its sound"
    assert "completionHandler([.alert, .sound])" in will, "iOS 13 has no banner/list options"
    assert "#available(iOS 14.0, *)" in will


def test_the_presenter_remembers_the_delegate_it_replaces_and_hands_the_taps_on():
    assert "final class NuqatiNotificationPresenter: NSObject, UNUserNotificationCenterDelegate {" in PRESENTER
    install = PRESENTER[PRESENTER.index("func install() {"): PRESENTER.index("func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent")]
    assert "if center.delegate === self { return }" in install, "installing again and again changes nothing"
    assert "previous = center.delegate" in install and "center.delegate = self" in install
    assert install.index("previous = center.delegate") < install.index("center.delegate = self")
    tap = PRESENTER[PRESENTER.index("didReceive response: UNNotificationResponse"):]
    assert 'userInfo["nuqati_native"] != nil { completionHandler(); return }' in tap, "a notification of the recorder: a tap only opens the app"
    assert "previous.responds(to: #selector(UNUserNotificationCenterDelegate.userNotificationCenter(_:didReceive:withCompletionHandler:)))" in tap
    assert "previous.userNotificationCenter?(center, didReceive: response, withCompletionHandler: completionHandler)" in tap
    assert tap.count("completionHandler()") >= 2, "iOS must always be told that the tap was handled"


def test_the_presenter_is_installed_at_launch_at_install_before_every_post_and_on_every_status_call():
    assert "NuqatiNotificationPresenter.shared.install()" in _swift_function("func install(messenger: FlutterBinaryMessenger) {")
    assert "NuqatiNotificationPresenter.shared.install()" in _swift_function("func launched(byLocationEvent: Bool) {")
    assert "NuqatiNotificationPresenter.shared.install()" in _swift_function("private func deliver(")
    status = _swift_function("private func status() -> [String: Any] {")
    assert "NuqatiNotificationPresenter.shared.install()" in status, "a plugin that took the centre over is overruled within 2 seconds"
    assert 'result["presenter"] = NuqatiNotificationPresenter.shared.isInstalled' in status


def test_every_notification_of_the_recorder_goes_through_one_helper_that_marks_it():
    assert SWIFT.count("UNUserNotificationCenter.current().add(") == 1, "a post outside deliver() would bypass the presenter and the mark"
    deliver = _swift_function("private func deliver(")
    assert 'content.userInfo = ["nuqati_native": true]' in deliver
    assert "UNTimeIntervalNotificationTrigger(timeInterval: seconds, repeats: false)" in deliver
    assert "seconds > 0" in deliver, "no delay means shown at once"
    # the five kinds of notification still use it, each with its own identifier
    for call in ('deliver(content, identifier: "nuqati-trip-started")',
                 "deliver(content, identifier: String(1_000_000 + seq))",
                 'deliver(content, identifier: "nuqati-low-power-mode")',
                 "deliver(content, identifier: String(100000 + lastEventId)) { [weak self] error in",
                 'deliver(content, identifier: "nuqati-trip-completed")',
                 "deliver(content, identifier: stoppedNoticeId, after: wait)"):
        assert call in SWIFT, call


def test_the_app_no_longer_posts_a_second_notification_for_what_the_recorder_posted():
    poll = MAIN[MAIN.index(" @override void initState(){"): MAIN.index(" Future<void> checkForAppUpdate() async {")]
    assert "showViolationAlert(warning" not in poll and "showViolationAlert(zoneText" not in poll, "it would show twice now that iOS shows the first one"
    # the card inside the app stays, for a warning and for a crossing
    assert "notifyDriver(warning,severe:true);" in poll
    assert "if(mounted)setState(()=>alert=zoneText);" in poll


def test_the_diagnostics_show_whether_the_presenter_and_the_notices_are_in_place():
    status = _swift_function("private func status() -> [String: Any] {")
    for key in ('result["presenter"]', 'result["stopped_notice"] = stoppedNoticeSetAt != .distantPast', 'result["trip_notices"] = tripNoticeCount'):
        assert key in status, key
    live = MAIN[MAIN.index("IOS_TRIP_LIVE distance_m="): MAIN.index("\n", MAIN.index("IOS_TRIP_LIVE distance_m="))]
    for key in ("presenter=${state['presenter']}", "stopped_notice=${state['stopped_notice']}", "trip_notices=${state['trip_notices']}"):
        assert key in live, key


# ---- 2. trip completed ----------------------------------------------------------------------------------------------------------------

def test_a_trip_that_ends_clears_the_stopped_notice_and_tells_the_driver():
    end = _swift_function("private func endTrip(at time: Date) {")
    assert end.index("clearStoppedNotice()") < end.index("notifyTripCompleted(endedAt: time)")
    notify = _swift_function("private func notifyTripCompleted(endedAt: Date) {")
    assert 'prefs.object(forKey: "nuqati_alerts") as? Bool != false' in notify, "the driver's switch for alerts is honoured"
    assert "Date().timeIntervalSince(endedAt) <= 900" in notify, "a trip that ended hours ago (the app was closed) is not announced"
    assert "content.sound = .default" in notify
    assert 'deliver(content, identifier: "nuqati-trip-completed")' in notify, "a second trip replaces the first notice"


def test_the_trip_completed_words_are_the_android_recorders():
    words = [w for sig in ("static func tripCompletedTitle(language: String) -> String {", "static func tripCompletedText(language: String) -> String {")
             for w in _literals(sig) if w not in ("ar", "ur")]
    assert len(words) == 6
    for word in words:
        assert word in KOTLIN, f"{word!r}: the iPhone and the Android recorder word it differently"
    assert "Open Nuqati to review your driving score." in " ".join(words)


# ---- 3. the app ended ------------------------------------------------------------------------------------------------------------------

def test_while_a_trip_is_open_a_notice_is_kept_scheduled_and_moved_forward():
    refresh = _swift_function("private func refreshStoppedNotice(force: Bool = false) {")
    assert "guard activeTrip != 0, tracking, driverId > 0, !privacy, prefs.object(forKey: \"nuqati_alerts\") as? Bool != false else {" in refresh
    assert "if stoppedNoticeSetAt != .distantPast { clearStoppedNotice() }" in refresh, "nothing is left scheduled when there is no trip"
    assert "force || now.timeIntervalSince(stoppedNoticeSetAt) >= 30" in refresh, "moved forward every 30 seconds, not every 5"
    assert "let wait: TimeInterval = stationarySince == nil ? 180 : endDelay + 90" in refresh
    assert "deliver(content, identifier: stoppedNoticeId, after: wait)" in refresh
    assert "removeDeliveredNotifications(withIdentifiers: [stoppedNoticeId])" in refresh, "an earlier one goes away once the recorder runs again"
    # a phone stopped at a light must not be told off before the trip would have ended by itself (240 s)
    assert re.search(r"private let endDelay: TimeInterval = 240", SWIFT)
    # the 30-second move is far shorter than the wait, so while the recorder runs the notice never appears
    assert 30 < 180


def test_the_notice_is_kept_moving_by_the_clock_and_started_with_the_trip():
    assert "refreshStoppedNotice()" in _swift_function("private func tick() {")
    assert "refreshStoppedNotice(force: true)" in _swift_function("private func beginTrip(at time: Date) {")
    start = _swift_function("private func startTracking() {")
    assert "tracking = true" in start
    stop = _swift_function("private func stopTracking() {")
    assert "tracking = false" in stop and "clearStoppedNotice()" in stop, "signing out or privacy mode must not leave a notice that fires later"


def test_a_restart_without_a_trip_removes_a_notice_left_by_the_earlier_run():
    for signature in ("func install(messenger: FlutterBinaryMessenger) {", "func launched(byLocationEvent: Bool) {"):
        assert "if activeTrip == 0 { clearStoppedNotice() }" in _swift_function(signature), signature


def test_the_stopped_notice_is_worded_in_three_languages_and_asks_to_open_the_app():
    texts = _literals("static func recorderStoppedText(language: String) -> String {")
    words = [t for t in texts if t not in ("ar", "ur")]
    assert len(words) == 3
    assert any(w.startswith("Nuqati stopped recording") and "Open Nuqati" in w for w in words)
    assert any("نقاطي" in w and "افتح" in w for w in words)
    assert any("نقاطی" in w and "کھولیں" in w for w in words)


def test_a_notice_is_removed_when_the_trip_ends_or_the_recorder_stops():
    clear = _swift_function("private func clearStoppedNotice() {")
    assert "removePendingNotificationRequests(withIdentifiers: [stoppedNoticeId])" in clear
    assert "removeDeliveredNotifications(withIdentifiers: [stoppedNoticeId])" in clear
    assert "stoppedNoticeSetAt = .distantPast" in clear


# ---- 4. starting again after the app was ended or the phone restarted ---------------------------------------------------------------------

def test_tracking_holds_every_service_that_can_start_an_ended_app():
    start = _swift_function("private func startTracking() {")
    for call in ("location.startUpdatingLocation()", "location.startMonitoringSignificantLocationChanges()", "location.startMonitoringVisits()", "holdSessions()"):
        assert call in start, call
    hold = SWIFT[SWIFT.index("private func holdSessions() {"): SWIFT.index("private func releaseSessions() {")]
    assert "if #available(iOS 17.0, *) {" in hold and "if #available(iOS 18.0, *) {" in hold, "older iPhones keep the older services only"
    assert "if backgroundSession == nil { backgroundSession = CLBackgroundActivitySession() }" in hold, "never replaced while it is held"
    assert "CLLocationUpdate.liveUpdates(.automotiveNavigation)" in hold
    assert "if serviceSession == nil { serviceSession = CLServiceSession(authorization: .always) }" in hold
    assert "self" not in hold[hold.index("liveTask = Task {"):hold.index("if #available(iOS 18.0, *)")], "the stream's task keeps no reference to the recorder"


def test_the_sessions_are_made_again_at_every_start_also_in_the_background():
    # install() (the screen) and launched() (the app delegate, before any screen) both resume the recorder, which holds the sessions
    for signature in ("func install(messenger: FlutterBinaryMessenger) {", "func launched(byLocationEvent: Bool) {"):
        assert "resumeIfOwned()" in _swift_function(signature), signature
    assert "startTracking()" in _swift_function("private func resumeIfOwned() {")


def test_stopping_the_recorder_releases_everything_that_could_start_the_app():
    stop = _swift_function("private func stopTracking() {")
    for call in ("location.stopUpdatingLocation()", "location.stopMonitoringSignificantLocationChanges()", "location.stopMonitoringVisits()", "releaseSessions()"):
        assert call in stop, call
    assert "region.identifier == wakeRegionId || region.identifier == wideRegionId" in stop
    release = _swift_function("private func releaseSessions() {")
    assert "(backgroundSession as? CLBackgroundActivitySession)?.invalidate()" in release
    assert "(serviceSession as? CLServiceSession)?.invalidate()" in release
    assert "(liveTask as? Task<Void, Never>)?.cancel()" in release
    assert "liveTask = nil; backgroundSession = nil; serviceSession = nil" in release


def test_every_wake_is_named_for_the_diagnostics():
    exit_ = _swift_function("func locationManager(_ manager: CLLocationManager, didExitRegion region: CLRegion) {")
    assert 'noteWake(region.identifier == wideRegionId ? "wide_region_exit" : "region_exit")' in exit_ and "resumeIfOwned()" in exit_
    visit = _swift_function("func locationManager(_ manager: CLLocationManager, didVisit visit: CLVisit) {")
    assert 'noteWake("visit")' in visit and "resumeIfOwned()" in visit
    status = _swift_function("private func status() -> [String: Any] {")
    for key in ('result["bg_session"] = backgroundSession != nil', 'result["service_session"] = serviceSession != nil', 'result["live_update_age_s"]', 'result["live_update_error"]'):
        assert key in status, key
