"""Harsh braking, acceleration and cornering on the phones (December 2026): judged over about two seconds of good fixes, only while
really driving, with one wait of 15 s. Source checks; CI compiles the Swift and the Kotlin."""
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "driver_app"
SWIFT = (APP / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
KOTLIN = (APP / "android_native_tracking" / "NuqatiNativeTrackingService.kt").read_text(encoding="utf-8")


def swift_events():
    return SWIFT[SWIFT.index("    private func evaluateEvents("):SWIFT.index("    private func evaluateZones(")]


def kotlin_safety():
    return KOTLIN[KOTLIN.index("    private fun evaluateSafety("):KOTLIN.index("    private fun event(id: Long, kind: String")]


def test_both_phones_use_the_same_window():
    assert "minSeconds: Double = 1.8, maxSeconds: Double = 4.5" in SWIFT
    assert "end.atMs - it.atMs >= 1800L" in KOTLIN and "if (seconds > 4.5) return null" in KOTLIN
    # one jump is not braking: the same two refusals on both
    assert "if abs(step) > 0.8 * abs(total) { return nil }" in SWIFT
    assert "if (abs(step) > 0.8 * abs(total)) return null" in KOTLIN
    assert "if step * total < 0 && abs(step) > slack { return nil }" in SWIFT
    assert "if (step * total < 0 && abs(step) > 0.5) return null" in KOTLIN


def test_an_event_is_no_longer_judged_from_one_pair():
    ios, android = swift_events(), kotlin_safety()
    assert "let acceleration = window.change / window.seconds" in ios
    assert "if let acceleration = acceleration {" not in ios
    assert "accelerationMs2 <= -brakeLimit" not in android and "accelerationMs2 >= accelLimit" not in android
    assert "windowMs2 <= -brakeLimit" in android and "windowMs2 >= accelLimit" in android


def test_the_iphone_asks_for_the_quality_android_asks_for():
    ios = swift_events()
    assert "let good = fix.horizontalAccuracy <= 15 && fix.speedAccuracy <= 2.5" in ios
    assert "fix.courseAccuracy <= 20" in ios
    assert "fix.accuracy > 15f" in kotlin_safety()
    # the trip is still recorded from fixes up to 30 m
    assert 'if fix.horizontalAccuracy < 0 || fix.horizontalAccuracy > 30 { lastGpsState = "weak_signal"; return }' in SWIFT


def test_only_while_really_driving_and_not_crawling():
    ios, android = swift_events(), kotlin_safety()
    assert "timeIntervalSince($0) >= 10" in ios and "timeIntervalSince(slow) > 20" in ios
    assert "atMs - drivingSinceMs >= 10000L" in android and "atMs - slowSinceMs > 20000L" in android
    assert "max(fix.speed, fix.speed - window.change) * 3.6 >= 15" in ios
    assert "max(fix.speed.toDouble(), fix.speed - window.first) * 3.6 >= 15.0" in android
    assert "if good && driving, let window" in ios and "if good && driving && speed >= minSpeed" in ios
    assert "val window = if (driving && accelerationMs2 != null) speedWindow() else null" in android
    assert 'if (driving && enabled("harsh_cornering")' in android


def test_cornering_on_the_iphone_uses_the_window():
    ios = swift_events()
    assert "angular: true" in ios and "previous.course" not in ios
    assert "degreesPerSecond >= 18 && lateral >= corner" in ios


def test_a_new_trip_starts_with_an_empty_window():
    assert SWIFT.count("aggressiveStarted = false; resetEventWindow()") == 2
    assert KOTLIN.count("lastAlert.clear()\n        resetEventWindow()") + KOTLIN.count("lastAlert.clear()\n                    resetEventWindow()") == 2


def test_one_wait_of_fifteen_seconds_per_incident():
    assert "at.timeIntervalSince(last) < (harsh ? 15 : 8)" in SWIFT
    assert 'kind.replacingOccurrences(of: "excessive_", with: "")' in SWIFT
    assert "if (now - (lastAlert[group] ?: 0L) < 15000) return" in KOTLIN


def test_the_point_that_is_uploaded_is_unchanged():
    assert "val accelerationMs2 = validatedAcceleration(location, previousEvent)" in KOTLIN
    assert "db.saveFix(id, location, accelerationMs2)" in KOTLIN
    assert "let measured = (fix.speed - previous.speed) / dt" in SWIFT
