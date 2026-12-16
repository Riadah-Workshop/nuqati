"""Driving alerts on the phone (the owner, 16 December 2026): they leave the notifications two hours after they came, and come through
the lock screen and a Focus (the iPhone's Driving Focus)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
SWIFT = (ROOT / 'driver_app' / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')


def test_android_alerts_time_out_after_two_hours_and_show_on_the_lock_screen():
    assert 'const nuqatiAlertLifetimeMs = 2 * 60 * 60 * 1000;' in MAIN
    assert MAIN.count("AndroidNotificationDetails('nuqati_violations_v1','Driving safety warnings',timeoutAfter:nuqatiAlertLifetimeMs,visibility:NotificationVisibility.public,") == \
        MAIN.count("AndroidNotificationDetails('nuqati_violations_v1'") >= 3
    assert MAIN.count("AndroidNotificationDetails('nuqati_trip_updates_v1','Trip updates',timeoutAfter:nuqatiAlertLifetimeMs,") == \
        MAIN.count("AndroidNotificationDetails('nuqati_trip_updates_v1'") >= 3
    assert "AndroidNotificationDetails('nuqati_messages_v1'" in MAIN and 'nuqati_messages_v1\',\'Messages from your company\',timeoutAfter' not in MAIN, 'messages stay'


def test_the_iphone_removes_old_alerts_and_keeps_messages_and_the_stopped_warning():
    assert 'static let alertLifetime: TimeInterval = 2 * 60 * 60' in SWIFT
    assert 'if identifier == "nuqati-recorder-stopped" || identifier == "nuqati-crash-check" { return false }' in SWIFT
    assert '(2300...2499).contains(id) || id == 2700 || (2800...2899).contains(id) || (73429...73431).contains(id)' in SWIFT
    assert 'center.removeDeliveredNotifications(withIdentifiers: old)' in SWIFT and 'n.date < limit' in SWIFT
    assert 'if Date().timeIntervalSince(oldAlertsClearedAt) >= 300 { clearOldAlerts() }' in SWIFT
    assert 'case "clearOldAlerts": clearOldAlerts(); reply(true)' in SWIFT and "nuqatiNative.invokeMethod('clearOldAlerts')" in MAIN
    assert SWIFT.count('content.interruptionLevel = .timeSensitive') == 2
