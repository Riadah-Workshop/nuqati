"""iPhone, December 2026: a geofence entry or exit was still not announced.

Reported again from the real iPhone after the zone alerts of the previous release. The cause cannot be proven from here (no phone), so the
recorder is changed where the code could lose a crossing, and made to say what it did, so the next report can be explained from the
phone's App Diagnostics instead of guessed:

1. A crossing was announced only while a trip was recorded (activeTrip != 0). A trip begins only after about 10 s of steady movement, so
   leaving a yard or a gate (the first thing a driver does) happened before the trip and was dropped. Now a crossing is announced when a
   trip is recorded OR the vehicle moved at 10 km/h or more in the last 120 s.
2. The inside/outside state lived in memory only: a recorder restarted by iOS (the app was closed) took its first fix as a new starting state
   and lost the crossing that happened meanwhile. Now the state is kept on disk and used if it is under 10 minutes old.
3. Nothing said why a crossing did not show. Now the recorder counts crossings, keeps the last result (announced / not_driving / alerts_off),
   counts fixes skipped for accuracy (over 20 m) and the time of the last check, and the app writes IOS_GEOFENCE_CROSSING and (once a minute)
   IOS_GEOFENCE_STATE to App Diagnostics.

Swift and Flutter cannot run here; CI compiles both. These tests pin the source.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
SWIFT = (APP / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
MAIN = (APP / "main.dart").read_text(encoding="utf-8")


def _swift_function(signature):
    start = SWIFT.index(signature)
    return SWIFT[start: SWIFT.index("\n    }\n", start)]


def test_a_crossing_is_announced_while_driving_even_before_the_trip_is_recorded():
    process = _swift_function("private func process(_ fix: CLLocation) {")
    assert "if speed >= 10 { lastDrivingAt = Date() }" in process
    assert process.index("lastDrivingAt = Date()") < process.index("evaluateZones(")
    crossed = _swift_function("private func crossed(")
    assert "let driving = activeTrip != 0 || (lastDrivingAt.map { Date().timeIntervalSince($0) <= 120 } ?? false)" in crossed
    assert "if driving { announceZone(zone, inside: inside, speedKmh: speedKmh) } else { lastZoneNote = \"not_driving\" }" in crossed


def test_the_inside_outside_state_survives_a_restart_of_the_recorder_for_ten_minutes():
    zones = _swift_function("private func evaluateZones(")
    assert "if !zoneStateLoaded { loadZoneState() }" in zones
    assert "saveZoneState()" in zones and "Date().timeIntervalSince(zoneStateSavedAt) >= 30" in zones, "the time is refreshed while nothing changes"
    save = _swift_function("private func saveZoneState(")
    assert '"nuqati_zone_state"' in save and '"at"' in save and '"inside"' in save
    load = _swift_function("private func loadZoneState(")
    assert "Date().timeIntervalSince1970 - at / 1000 <= 600" in load, "an old state is ignored: the vehicle may have moved far since"
    # no zones in the policy: nothing is kept
    assert 'prefs.removeObject(forKey: "nuqati_zone_state")' in zones


def test_every_crossing_is_counted_and_its_result_kept():
    assert "zoneCrossings += 1" in _swift_function("private func crossed(")
    announce = _swift_function("private func announceZone(")
    assert 'lastZoneNote = "alerts_off"' in announce and 'lastZoneNote = "announced"' in announce
    assert "zoneSkippedAccuracy += 1" in _swift_function("private func evaluateZones(")
    status = SWIFT[SWIFT.index('result["geofence_seq"]'): SWIFT.index('result["location_auth"]')]
    for key in ("geofence_crossings", "geofence_note", "geofence_crossing_name", "geofence_crossing_inside", "zones_inside", "zone_checked_age_s", "zone_skipped_accuracy"):
        assert f'result["{key}"]' in status, key


def test_the_app_writes_what_the_recorder_did_to_app_diagnostics():
    assert "IOS_GEOFENCE_CROSSING n=$crossings name=${state['geofence_crossing_name']} inside=${state['geofence_crossing_inside']} result=${state['geofence_note']}" in MAIN
    assert "if(crossings>lastLoggedZoneCrossings){" in MAIN, "each crossing is logged once"
    state_line = MAIN[MAIN.index("IOS_GEOFENCE_STATE zones="): MAIN.index("\n", MAIN.index("IOS_GEOFENCE_STATE zones="))]
    for key in ("zones=${state['zone_count']}", "inside=${state['zones_inside']}", "checked_age_s=${state['zone_checked_age_s']}", "skipped_accuracy=${state['zone_skipped_accuracy']}", "policy=${state['policy_loaded']}"):
        assert key in state_line, key
    assert "lastGeofenceLogAt).inSeconds>=60" in MAIN, "once a minute, not every poll"


def test_the_app_still_shows_a_fresh_crossing_card_while_it_is_open():
    # the notification is the recorder's and iOS shows it with the app open (NuqatiNotificationPresenter); the app only fills its own card
    assert "unawaited(showViolationAlert(zoneText" not in MAIN, "a second notification under the same number would show twice"
    assert "if(mounted)setState(()=>alert=zoneText);" in MAIN
    assert "zoneAge>=0&&zoneAge<=20&&notificationsEnabled&&WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed" in MAIN
