"""Truck ban times on the phone (20 December 2026): the app reads the policy's rules, warns with buzzer and voice, shows the line on the
Driving page and reports an entry; Android and the iPhone both speak the app's words."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'driver_app'
MAIN = (ROOT / 'main.dart').read_text(encoding='utf-8')
HELP = (ROOT / 'nuqati_driver_help.dart').read_text(encoding='utf-8')
TEST = (ROOT / 'test' / 'driver_help_test.dart').read_text(encoding='utf-8')
KOTLIN = (ROOT / 'android_camera_activity' / 'MainActivity.kt').read_text(encoding='utf-8')
ENGINE = (ROOT / 'android_native_tracking' / 'NuqatiInCabAlerts.kt').read_text(encoding='utf-8')
SWIFT = (ROOT / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')


def test_the_app_reads_the_rules_and_ticks_with_the_recorder():
    assert 'truckBanRules=nuqatiTruckBanRules(policy);' in MAIN
    assert 'tickRoadSpeed(state);tickTruckBans(state);' in MAIN
    assert "if(!mounted||token.isEmpty||privacyMode||isPassenger||truckBanRules.isEmpty)" in MAIN, 'never in privacy mode or for a passenger'
    assert 'truckBanWatch.reset();truckBanTrip=tripId;' in MAIN, 'each trip starts afresh'


def test_alerts_sound_and_an_entry_is_reported():
    assert "nuqatiNative.invokeMethod('inCabSay',{'words':words})" in MAIN
    assert "if(alert.report)unawaited(reportTruckBanEntry(alert.rule,now,la,lo));" in MAIN
    assert "'/api/v1/mobile/truck-bans/entered',method:'POST'" in MAIN
    assert 'NuqatiBreakLine(text:truckBanLine,due:truckBanOn)' in MAIN


def test_the_rules_match_the_server():
    # the same day numbering (0 = Sunday), Riyadh clock, overnight windows and Ramadan pause as backend/app/truck_bans_logic.py
    for piece in ('moment.toUtc().add(const Duration(hours: 3))', 'local.weekday % 7', 'final overnight = end <= start;',
                  "seasonal.contains(r['group'])", "approachMetres = 5000.0, roadAheadMetres = 1000.0",
                  "bool get report => kind == 'entered';", "if (before == 'out') {"):
        assert piece in HELP, piece
    for kind in ('approaching', 'road_ahead', 'starts_30', 'starts_10', 'entered', 'inside_now'):
        assert f"'{kind}'" in TEST


def test_both_phones_speak_the_apps_words():
    assert '"inCabSay" -> {' in KOTLIN and 'NuqatiInCabAlerts.announce(this,language,words)' in KOTLIN
    assert 'fun announce(context: Context, language: String, words: JSONObject): Boolean' in ENGINE
    assert 'case "inCabSay":' in SWIFT and 'func announce(language: String, words: [String: Any]) -> Bool' in SWIFT
    assert 'if prefs.object(forKey: "nuqati_alerts") as? Bool != false {\n                said = NuqatiInCabAlerts.shared.announce' in SWIFT, 'alerts off: silent'
