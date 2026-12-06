"""The phone's motion sensors as a second witness for harsh events (December 2026): a company setting, off by default; the sensors can
only drop an event the GPS raised. Source checks; CI compiles the Swift and the Kotlin."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SWIFT = (ROOT / "driver_app" / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
KOTLIN = (ROOT / "driver_app" / "android_native_tracking" / "NuqatiNativeTrackingService.kt").read_text(encoding="utf-8")
ZONES = (ROOT / "backend" / "app" / "features" / "geofence_zones.py").read_text(encoding="utf-8")
WEB = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
PREPARE = (ROOT / "ops" / "ios" / "prepare_ios_project.py").read_text(encoding="utf-8")


def test_the_setting_is_off_by_default_and_reaches_the_phone_with_the_policy():
    assert "motion_sensor_check: bool = False" in ZONES
    assert "motion_sensor_check:false});" in WEB and "motion_sensor_check:e.target.checked" in WEB
    assert '(p["phase4"] as? [String: Any])?["motion_sensor_check"] as? Bool == true' in SWIFT
    assert 'lastPolicy.optJSONObject("phase4")?.optBoolean("motion_sensor_check", false)' in KOTLIN


def test_the_sensors_only_run_when_asked_and_stop_with_the_trip():
    assert SWIFT.count("startDeviceMotionUpdates(") == 1 and "guard motionManager.isDeviceMotionAvailable else { return }" in SWIFT
    assert "resetEventWindow(); setMotionWitness(false)" in SWIFT
    assert KOTLIN.count("manager.registerListener(motionListener") == 2
    assert "resetEventWindow()\n        setMotionWitness(false)" in KOTLIN and "stopLocation()\n        setMotionWitness(false)" in KOTLIN
    assert '"NSMotionUsageDescription"' in PREPARE


def test_they_can_only_drop_an_event_and_say_nothing_when_they_have_nothing():
    ios = SWIFT[SWIFT.index("    private func sensorsAgree("):SWIFT.index("    private func resetEventWindow()")]
    assert "else { return true }" in ios and "else { lastMotionFelt = -1; return true }" in ios
    assert "if felt >= 0.5 * limit { return true }" in ios
    android = KOTLIN[KOTLIN.index("    private fun sensorsAgree("):KOTLIN.index("    private fun resetEventWindow()")]
    assert '!= true) return true' in android and "?: return true" in android and "if (felt >= 0.5 * limit) return true" in android
    # every call sits behind the GPS rule: "... && sensorsAgree(limit)"
    for source in (SWIFT, KOTLIN):
        calls = [line for line in source.splitlines() if "sensorsAgree(" in line and "func sensorsAgree" not in line and "fun sensorsAgree" not in line]
        assert len(calls) == 3 and all("&& sensorsAgree(" in line for line in calls), calls


def test_both_phones_measure_the_same_thing():
    # horizontal part only, one-second averages, the strongest of four, at least two seconds with five samples
    assert "let along = a.x * g.x + a.y * g.y + a.z * g.z" in SWIFT and "* 9.81" in SWIFT
    assert "val along = event.values[0] * ux + event.values[1] * uy + event.values[2] * uz" in KOTLIN
    assert "for bucket in 0..<4 {" in SWIFT and "for (bucket in 0 until 4) {" in KOTLIN
    assert "if inside.count < 5 { continue }" in SWIFT and "if (inside.size < 5) continue" in KOTLIN
    assert "return seconds >= 2 ? best : nil" in SWIFT and "return if (seconds >= 2) best else null" in KOTLIN
