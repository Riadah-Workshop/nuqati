"""Driver app, December 2026: the trip state after a trip ends, and the end-of-trip countdown across an app restart.

Reported from a real iPhone: (1) after a trip ends the state should go back to "Waiting for trip" by itself; (4) if the app is closed while
the "Ends in N s" countdown runs and opened again, it must show the same number, not start again from 240.

Cause of (4): the iPhone recorder kept the two moments the countdown runs from (stationarySince, lastMovingAt) only in memory. A closed
app loses them; the recorder then gave the open trip "a whole delay" again. (The Android service already saved stationary_since_ms.)
Swift and Flutter cannot run here; CI compiles both. These tests pin the source.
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


# ---- (4) the countdown survives closing the app ------------------------------------------------------------------------------------------

def test_the_two_countdown_moments_are_written_to_disk_when_they_change():
    assert "private var stationarySince: Date? { didSet { if oldValue != stationarySince { persistStopTimes() } } }" in SWIFT
    assert "private var lastMovingAt: Date? { didSet { if oldValue != lastMovingAt { persistStopTimes() } } }" in SWIFT
    persist = _swift_function("private func persistStopTimes(")
    assert 'forKey: "nuqati_stationary_since_ms"' in persist and 'forKey: "nuqati_last_moving_ms"' in persist
    # no open trip: nothing is kept
    assert "guard activeTrip != 0 else {" in persist and persist.count("removeObject") >= 4
    # the last-moving moment changes every second while driving: written at most every 5 seconds
    assert "abs(ms - persistedMovingMs) >= 5000" in persist


def test_a_restarted_recorder_reads_them_back_for_the_open_trip():
    init = SWIFT[SWIFT.index("private override init() {"): SWIFT.index("private func persistStopTimes(")]
    assert "if activeTrip != 0 {" in init
    assert 'prefs.integer(forKey: "nuqati_stationary_since_ms")' in init and "stationarySince = Date(timeIntervalSince1970:" in init
    assert 'prefs.integer(forKey: "nuqati_last_moving_ms")' in init and "lastMovingAt = Date(timeIntervalSince1970:" in init


def test_the_keys_are_cleared_when_the_trip_ends_so_the_next_trip_never_inherits_them():
    end = _swift_function("private func endTrip(")
    # the trip id is removed first, then the two moments are cleared: persistStopTimes then sees no open trip and removes the keys
    assert end.index('prefs.removeObject(forKey: "nuqati_active_trip_id")') < end.index("stationarySince = nil; lastMovingAt = nil")


def test_an_overdue_trip_ends_at_the_moment_it_should_have_ended():
    check = _swift_function("private func checkTripEnd(")
    assert "endTrip(at: since.addingTimeInterval(endDelay))" in check
    assert "endTrip(at: moving.addingTimeInterval(endDelay))" in check
    assert "endTrip(at: now)" not in check, "reopening the app hours later must not stretch the trip to now"


def test_android_already_keeps_its_countdown_moment():
    assert '.putLong("stationary_since_ms", if (tripId != null) stationarySince else 0L)' in KOTLIN
    assert 'getLong("stationary_since_ms", 0L)' in KOTLIN


# ---- (1) "Ended" for a moment, then "Waiting for trip" -------------------------------------------------------------------------------------

def test_the_trip_state_goes_back_to_waiting_by_itself():
    assert "static const int endedLabelSeconds=10;" in MAIN
    assert "bool get tripJustEnded=>completedTrip&&lastEndedAt!=null&&DateTime.now().toUtc().difference(lastEndedAt!).inSeconds<endedLabelSeconds;" in MAIN
    label = re.search(r"String get tripStateLabel=>.*", MAIN).group(0)
    assert "tripJustEnded?tr('Ended','انتهت')" in label and "tr('Waiting for trip','بانتظار رحلة')" in label
    assert "completedTrip?tr('Ended'" not in MAIN, "the state must not stay on Ended until the next trip"
    # a timer repaints the screen when the 10 seconds are over, started wherever a trip is marked ended, and stopped with the screen
    assert "endedLabelTimer=Timer(const Duration(seconds:endedLabelSeconds),(){if(mounted)setState((){});});" in MAIN
    assert MAIN.count("showEndedThenWaiting();") == 2
    assert "endedLabelTimer?.cancel();powerSaveTimer?.cancel();" in MAIN


def test_the_result_of_the_last_trip_stays_on_the_screen():
    # only the one-word state changes: the points and events of the trip just ended are still shown below it
    assert MAIN.count("if(tripId==null&&completedTrip)") >= 3
