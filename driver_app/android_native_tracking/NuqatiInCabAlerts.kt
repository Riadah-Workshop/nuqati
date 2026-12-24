package com.example.nuqati_driver

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.speech.tts.TextToSpeech
import org.json.JSONObject
import java.util.Locale

/**
 * In-vehicle alerts (the owner, 19 December 2026): a buzzer like the phone's alarm, or a spoken warning, chosen on the dashboard
 * per event (backend/app/in_vehicle_alerts_logic.py). The driving policy carries them under "in_cab_alerts", only the events
 * that sound, each with: mode (buzzer / voice / both), delay_s (10), duration_s (5), repeat, repeat_every_s (10), min_speed_kmh
 * (speeding only) and the words in en / ar / ur.
 *
 * An event that lasts (speeding, the road's limit, phone use) is told with update(): the alert sounds once it has lasted delay_s,
 * again every repeat_every_s while it goes on, and stops at once when it is over. A moment's event (harsh braking, acceleration,
 * cornering) is told with moment(): it sounds delay_s later. One alert at a time.
 *
 * The sound uses the alarm stream (USAGE_ALARM), so it is heard with the screen locked and with the ringer on silent, like an
 * alarm clock. The driver's switch "Alerts" in Settings (alerts_enabled) silences it too.
 */
object NuqatiInCabAlerts {
    private val handler = Handler(Looper.getMainLooper())
    private val activeSince = HashMap<String, Long>()
    private val lastPlayed = HashMap<String, Long>()
    private val pending = HashMap<String, Runnable>()
    private var playingKind: String? = null
    private var playingUntil = 0L
    private var tone: ToneGenerator? = null
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var ttsLanguage = ""

    private fun settings(policy: JSONObject, kind: String): JSONObject? =
        policy.optJSONObject("in_cab_alerts")?.optJSONObject(kind)?.takeIf { it.optString("mode", "off") != "off" }

    /** Does this event sound at all (for one speeding alert, not two: the severe one wins while it lasts). */
    fun sounds(policy: JSONObject, kind: String): Boolean = settings(policy, kind) != null

    private fun allowed(context: Context): Boolean =
        context.getSharedPreferences(NuqatiNativeTrackingService.PREFS, Context.MODE_PRIVATE).getBoolean("alerts_enabled", true)

    /** A lasting event: active or not at this moment, with the speed now (for a speeding alert's minimum speed). */
    @Synchronized
    fun update(context: Context, policy: JSONObject, language: String, kind: String, active: Boolean, speedKmh: Double = 0.0) {
        val s = settings(policy, kind)
        val now = SystemClock.elapsedRealtime()
        val minSpeed = s?.optDouble("min_speed_kmh", Double.NaN) ?: Double.NaN
        val on = s != null && active && (minSpeed.isNaN() || speedKmh >= minSpeed)
        if (!on) {
            activeSince.remove(kind)
            lastPlayed.remove(kind)
            if (playingKind == kind) stop()
            return
        }
        val since = activeSince.getOrPut(kind) { now }
        if (now - since < s!!.optInt("delay_s", 10) * 1000L) return
        val last = lastPlayed[kind]
        val every = s.optInt("repeat_every_s", 10) * 1000L
        if (last != null && (!s.optBoolean("repeat", true) || now - last < every)) return
        if (play(context, kind, s, language)) lastPlayed[kind] = now
    }

    /** A moment's event: it sounds delay_s later (once). Entering a slower road or a turn (road_limit_change, 23 December 2026)
     *  comes with the road's limit, which takes the place of {limit} in the words; a turn has its own words (turn_words), and a
     *  sharp turn (24 December 2026: its limit is sharp_turn_max_kmh or less) has sharp_turn_words. */
    @Synchronized
    fun moment(context: Context, policy: JSONObject, language: String, kind: String, limitKmh: Int? = null, turn: Boolean = false) {
        val chosen = settings(policy, kind.removePrefix("excessive_")) ?: return
        val s = if (limitKmh == null) chosen else withLimit(chosen, limitKmh, turn)
        val app = context.applicationContext
        pending.remove(kind)?.let { handler.removeCallbacks(it) }
        val run = Runnable { synchronized(this) { pending.remove(kind); play(app, kind.removePrefix("excessive_"), s, language) } }
        pending[kind] = run
        handler.postDelayed(run, s.optInt("delay_s", 0) * 1000L)
    }

    private fun withLimit(chosen: JSONObject, limitKmh: Int, turn: Boolean): JSONObject {
        val sharp = turn && chosen.has("sharp_turn_max_kmh") && limitKmh <= chosen.optInt("sharp_turn_max_kmh", 0)
        val from = (if (sharp) chosen.optJSONObject("sharp_turn_words") else null)
            ?: (if (turn) chosen.optJSONObject("turn_words") else null) ?: chosen.optJSONObject("words") ?: JSONObject()
        val words = JSONObject()
        from.keys().forEach { key -> words.put(key, from.optString(key).replace("{limit}", limitKmh.toString())) }
        return JSONObject(chosen.toString()).put("words", words)
    }

    /** Words the app chose itself (truck ban times, 20 December 2026): a short buzzer, then the words spoken. Not the company's
     *  per-event settings: these warnings always sound, unless the driver turned alerts off. */
    @Synchronized
    fun announce(context: Context, language: String, words: JSONObject): Boolean =
        play(context, "announce", JSONObject().put("mode", "both").put("duration_s", 2).put("words", words), language)

    /** The trip ended, privacy mode, sign-out: nothing sounds any more. */
    @Synchronized
    fun stopAll() {
        activeSince.clear(); lastPlayed.clear()
        pending.values.forEach { handler.removeCallbacks(it) }; pending.clear()
        stop()
    }

    private fun stop() {
        runCatching { tone?.stopTone() }
        runCatching { tts?.stop() }
        playingKind = null
        playingUntil = 0L
    }

    private fun play(context: Context, kind: String, s: JSONObject, language: String): Boolean {
        if (!allowed(context)) return false
        val now = SystemClock.elapsedRealtime()
        if (playingKind != null && now < playingUntil) return false   // one alert at a time
        val mode = s.optString("mode", "off")
        val durationMs = s.optInt("duration_s", 5).coerceIn(1, 30) * 1000
        val words = s.optJSONObject("words") ?: JSONObject()
        playingKind = kind
        playingUntil = now + (if (mode == "voice") 4000L else durationMs.toLong())
        if (mode == "buzzer" || mode == "both") buzz(durationMs)
        if (mode == "voice") speak(context, words, language)
        if (mode == "both") handler.postDelayed({ speak(context, words, language) }, durationMs.toLong() + 300L)
        if (mode == "both") playingUntil += 4000L
        return true
    }

    private fun buzz(durationMs: Int) {
        runCatching {
            if (tone == null) tone = ToneGenerator(AudioManager.STREAM_ALARM, 100)
            // a repeating high beep, like an alarm clock, for the chosen seconds
            tone?.startTone(ToneGenerator.TONE_CDMA_EMERGENCY_RINGBACK, durationMs)
        }
    }

    private fun locale(language: String): Locale = when (language) {
        "ar" -> Locale("ar", "SA")
        "ur" -> Locale("ur", "PK")
        else -> Locale.US
    }

    private fun speak(context: Context, words: JSONObject, language: String) {
        val ready = tts
        if (ready != null && ttsReady) {
            say(ready, words, language)
            return
        }
        tts = TextToSpeech(context.applicationContext) { status ->
            ttsReady = status == TextToSpeech.SUCCESS
            tts?.let { if (ttsReady) say(it, words, language) }
        }
    }

    private var spokenKey = "en"

    private fun usable(result: Int) = result != TextToSpeech.LANG_MISSING_DATA && result != TextToSpeech.LANG_NOT_SUPPORTED

    private fun say(engine: TextToSpeech, words: JSONObject, language: String) {
        runCatching {
            if (ttsLanguage != language) {
                // Urdu (19 December 2026, the owner: it spoke English): the Urdu voice when the phone has it; else the Hindi voice
                // reading the same Urdu written in Devanagari (spoken Urdu and Hindi sound the same); English only when neither.
                spokenKey = when {
                    usable(engine.setLanguage(locale(language))) -> language
                    language == "ur" && usable(engine.setLanguage(Locale("ur", "IN"))) -> "ur"
                    language == "ur" && usable(engine.setLanguage(Locale("hi", "IN"))) -> "ur_spoken"
                    else -> { engine.setLanguage(Locale.US); "en" }
                }
                ttsLanguage = language
            }
            val text = words.optString(spokenKey).takeIf { it.isNotBlank() } ?: words.optString("en")
            if (text.isBlank()) return
            engine.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            val params = Bundle().apply { putInt(TextToSpeech.Engine.KEY_PARAM_STREAM, AudioManager.STREAM_ALARM) }
            engine.speak(text, TextToSpeech.QUEUE_FLUSH, params, "nuqati-in-cab")
        }
    }
}
