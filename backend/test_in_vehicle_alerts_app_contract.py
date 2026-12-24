"""In-vehicle buzzer and voice on the phone (19 December 2026): the native recorders sound them, the app tells them about the road's
limit and phone use, and the iPhone may play with the screen locked."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / 'driver_app'
KOTLIN = (APP / 'android_native_tracking' / 'NuqatiInCabAlerts.kt').read_text(encoding='utf-8')
SERVICE = (APP / 'android_native_tracking' / 'NuqatiNativeTrackingService.kt').read_text(encoding='utf-8')
ACTIVITY = (APP / 'android_camera_activity' / 'MainActivity.kt').read_text(encoding='utf-8')
SWIFT = (APP / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')
MAIN = (APP / 'main.dart').read_text(encoding='utf-8')


def test_android_sounds_like_an_alarm_and_keeps_the_delay_duration_and_repeats():
    assert 'ToneGenerator(AudioManager.STREAM_ALARM, 100)' in KOTLIN and 'AudioAttributes.USAGE_ALARM' in KOTLIN, 'heard on silent, screen locked'
    assert 'if (now - since < s!!.optInt("delay_s", 10) * 1000L) return' in KOTLIN
    assert 'if (playingKind == kind) stop()' in KOTLIN, 'it stops as soon as the event is over'
    assert 'handler.postDelayed(run, s.optInt("delay_s", 0) * 1000L)' in KOTLIN
    assert 'NuqatiInCabAlerts.update(this, lastPolicy, alertLanguage(), "speeding"' in SERVICE
    assert 'NuqatiInCabAlerts.moment(this, lastPolicy, alertLanguage(), kind)' in SERVICE
    assert SERVICE.count('NuqatiInCabAlerts.stopAll()') == 2, 'trip end and stop'
    assert '"inCabAlert" ->' in ACTIVITY
    for workflow in ('build-android.yml', 'build-driver-release.yml'):
        assert 'cp android_native_tracking/NuqatiInCabAlerts.kt' in (ROOT / '.github' / 'workflows' / workflow).read_text(encoding='utf-8')


def test_iphone_plays_through_the_silent_switch_and_with_the_screen_locked():
    assert 'session.setCategory(.playback, mode: .voicePrompt, options: [.duckOthers, .interruptSpokenAudioAndMixWithOthers])' in SWIFT
    assert 'alerts.update(policy: p, language: language, kind: "speeding"' in SWIFT
    assert 'if harsh { NuqatiInCabAlerts.shared.moment(' in SWIFT
    assert 'case "inCabAlert":' in SWIFT and SWIFT.count('NuqatiInCabAlerts.shared.stopAll()') == 2
    prepare = (ROOT / 'ops' / 'ios' / 'prepare_ios_project.py').read_text(encoding='utf-8')
    assert '"UIBackgroundModes": ["location", "fetch", "audio"]' in prepare


def test_the_app_tells_the_recorder_about_the_roads_limit_and_phone_use():
    assert "inCab('road_speeding',limit!=null&&speedKmh>limit+roadLimits.marginKmh,speedKmh);" in MAIN
    assert "inCab('phone_use',calling||texting,speed);" in MAIN
    assert "if(!active&&inCabActive[kind]!=true)return;" in MAIN, '"not going on" is sent once'


def test_urdu_falls_back_to_the_hindi_voice_not_to_english():
    assert 'language == "ur" && usable(engine.setLanguage(Locale("hi", "IN"))) -> "ur_spoken"' in KOTLIN
    assert 'language == "ur" && voice == nil, let hindi = AVSpeechSynthesisVoice(language: "hi-IN"), let spoken = words["ur_spoken"]' in SWIFT


def test_entering_a_slower_road_or_a_turn_is_said_with_the_roads_limit():
    """23 December 2026: the app tells the recorder the new road's limit; the recorder puts it in the company's sentence."""
    adaptive = (APP / 'nuqati_adaptive.dart').read_text(encoding='utf-8')
    assert 'class NuqatiRoadEntryWatch' in adaptive
    assert 'if (before == null || limitKmh >= before || speedKmh <= limitKmh) return null;' in adaptive, 'only a lower limit, only while faster than it'
    assert "final entered=roadEntryWatch.check(limit,roadLimits.lastWasTurn,speedKmh,now);" in MAIN
    assert "{'kind':'road_limit_change','moment':true,'limit_kmh':entered.limitKmh,'turn':entered.turn}" in MAIN
    assert 'call.argument<Int>("limit_kmh"),call.argument<Boolean>("turn") == true)' in ACTIVITY
    assert 'replace("{limit}", limitKmh.toString())' in KOTLIN and 'chosen.optJSONObject("turn_words")' in KOTLIN
    assert 'replacingOccurrences(of: "{limit}", with: String(limit))' in SWIFT and 'one["turn_words"] as? [String: Any]' in SWIFT
    # a sharp turn (24 December 2026): the turn's limit is sharp_turn_max_kmh or less; a policy without the key keeps the turn's words
    assert 'turn && chosen.has("sharp_turn_max_kmh") && limitKmh <= chosen.optInt("sharp_turn_max_kmh", 0)' in KOTLIN
    assert 'chosen.optJSONObject("sharp_turn_words")' in KOTLIN
    assert 'turn && sharpMax != nil && limit <= sharpMax!' in SWIFT and 'one["sharp_turn_words"] as? [String: Any]' in SWIFT
