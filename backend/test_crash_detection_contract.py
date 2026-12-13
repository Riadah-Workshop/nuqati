"""Crash detection (December 2026): the two phone recorders use the same rule, the app asks and reports, the server alerts only when
the company switched it on. The routes are tested live in test_crash_checks_postgres.py."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KOTLIN = (ROOT / 'driver_app' / 'android_native_tracking' / 'NuqatiNativeTrackingService.kt').read_text(encoding='utf-8')
SWIFT = (ROOT / 'driver_app' / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')
ACTIVITY = (ROOT / 'driver_app' / 'android_camera_activity' / 'MainActivity.kt').read_text(encoding='utf-8')
APP = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
WIDGETS = (ROOT / 'driver_app' / 'nuqati_adaptive.dart').read_text(encoding='utf-8')
ZONES = (ROOT / 'backend' / 'app' / 'features' / 'geofence_zones.py').read_text(encoding='utf-8')
CHECKS = (ROOT / 'backend' / 'app' / 'features' / 'crash_checks.py').read_text(encoding='utf-8')


def kotlin_constants() -> dict:
    found = dict(re.findall(r'const val ([A-Z_]+) = ([0-9.]+)[fL]?', KOTLIN[KOTLIN.index('class NuqatiCrashJudge'):]))
    ms = {k: float(v) / 1000 for k, v in found.items() if k.endswith('_MS')}
    return {**{k: float(v) for k, v in found.items() if not k.endswith('_MS')}, **ms}


def swift_constants() -> dict:
    judge = SWIFT[SWIFT.index('final class NuqatiCrashJudge'):]
    return {k: float(v) for k, v in re.findall(r'(\w+) = ([0-9.]+)', judge[:judge.index('private var samples')])}


def test_both_phones_judge_a_crash_with_the_same_numbers():
    k, s = kotlin_constants(), swift_constants()
    pairs = {'HIGH_G': 'highG', 'PEAK_G': 'peakLimitG', 'FREE_FALL_G': 'freeFallG', 'MIN_KMH': 'minKmh', 'STOPPED_KMH': 'stoppedKmh',
             'RESUME_KMH': 'resumeKmh', 'STOP_WITHIN_MS': 'stopWithin', 'NO_GPS_MS': 'noGps', 'STILL_MS': 'stillFor', 'STILL_G': 'stillG'}
    assert {a: k[a] for a in pairs} == {a: s[b] for a, b in pairs.items()}
    assert k['HIGH_G'] == 2.5 and k['PEAK_G'] == 4 and k['MIN_KMH'] == 20 and k['STILL_MS'] == 20
    # the same three witnesses, in the same order
    for code in (KOTLIN, SWIFT):
        judge = code[code.index('NuqatiCrashJudge {'):]
        judge = judge[judge.index('func accel(at' if code is SWIFT else 'fun accel(atMs'):]
        assert judge.index('< 3') < judge.index('FREE_FALL_G' if code is KOTLIN else 'freeFallG') < judge.index('MIN_KMH' if code is KOTLIN else 'minKmh')
    assert 'if (kmh > RESUME_KMH && atMs - impactAtMs > 3000L) reset()' in KOTLIN
    assert 'if kmh > NuqatiCrashJudge.resumeKmh && t - impactAt > 3 { reset() }' in SWIFT
    assert 'after.size >= 100 && moving * 10 <= after.size' in KOTLIN and 'after.count >= 100 && moving * 10 <= after.count' in SWIFT


def test_the_phones_watch_only_during_a_trip_and_never_when_the_company_turned_it_off():
    assert 'setCrashWatch(tripId != null && crashMode() != "off")' in KOTLIN
    assert 'setCrashWatch(activeTrip != 0 && crashMode() != "off")' in SWIFT
    assert 'manager.registerListener(crashListener, accel, 20000)' in KOTLIN and 'motionManager.accelerometerUpdateInterval = 0.02' in SWIFT
    assert 'setCrashWatch(false)' in KOTLIN[KOTLIN.index('override fun onDestroy'):] and 'setCrashWatch(false)' in SWIFT[SWIFT.index('private func stopTracking'):]
    # a notification only when it is on; on trial nobody is told
    assert KOTLIN.index('if (crashMode() != "on") return') < KOTLIN.index('notifications.notify(2790')
    assert SWIFT.index('guard mode == "on" else { return }') < SWIFT.index('deliver(content, identifier: "nuqati-crash-check")')
    assert '"crashSeen" -> { prefs.edit().remove("crash_candidate").commit(); result.success(true) }' in ACTIVITY
    assert '"crash_candidate" to (prefs.getString("crash_candidate","") ?: "")' in ACTIVITY
    assert 'case "crashSeen": prefs.removeObject(forKey: "nuqati_crash_candidate"); reply(true)' in SWIFT
    assert "crash_detection: Literal['off', 'trial', 'on'] = 'trial'" in ZONES


def test_the_app_asks_only_when_on_and_reports_until_the_server_has_it():
    assert "unawaited(handleCrashCandidate(state['crash_candidate']));" in APP
    assert "if(found['mode']=='on'){" in APP and "outcome=age>=30000?'no_answer':await askAreYouOk(30-(age~/1000));" in APP
    flush = APP[APP.index('Future<void> flushCrashCheck()'):APP.index('Future<String> askAreYouOk(')]
    assert flush.index("await call('/api/v1/mobile/crash-checks'") < flush.index('crashPending=null;') < flush.index("invokeMethod('crashSeen')")
    assert 'class NuqatiAreYouOk extends StatefulWidget' in WIDGETS and "Navigator.of(context).pop('no_answer');" in WIDGETS
    assert WIDGETS.index('class NuqatiAreYouOk') < WIDGETS.index('class NuqatiMarkPainter')   # the logo painter stays last


def test_the_server_alerts_only_a_company_that_switched_it_on():
    assert "outcome = payload.outcome if mode == 'on' else 'trial'" in CHECKS
    assert CHECKS.index("if outcome in ALERTING:") < CHECKS.index('INSERT INTO sos_alerts')
    assert "crash=outcome" in CHECKS and "'latitude'" not in CHECKS[CHECKS.index("audit(db, 'crash.check'"):CHECKS.index('db.commit()')]
