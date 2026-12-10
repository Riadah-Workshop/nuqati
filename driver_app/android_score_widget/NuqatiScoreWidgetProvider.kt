package com.example.nuqati_driver

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.os.Bundle
import android.widget.RemoteViews
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

// Nuqati Driver: the score on the Android home screen (the owner, 2026-12-10: "build for Android as well"; the iPhone widget is
// driver_app/ios_score_widget). One widget that can be resized: narrow shows the ring, wide adds three facts beside it.
//
// The widget has no network and no sign-in of its own. The app writes what it last heard from the server (the same JSON the iPhone
// widget reads: score, rag, higherIsBetter, trips, distanceKm, lastTrip, language, updatedAt) through MainActivity
// ("updateScoreWidget") into its own private preferences, and this class draws it. Signed out, or nothing written yet: "Open Nuqati".
class NuqatiScoreWidgetProvider : AppWidgetProvider() {
  override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
    for (id in ids) draw(context, manager, id)
  }

  // The driver resized the widget: narrow and wide have different layouts.
  override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, options: Bundle) {
    draw(context, manager, id)
  }

  companion object {
    const val PREFS = "nuqati_score_widget"
    const val KEY = "json"
    private const val WIDE_FROM_DP = 220

    /** Called by the app with the newest numbers, or with null at sign-out. */
    fun save(context: Context, json: String?) {
      val edit = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
      if (json.isNullOrEmpty()) edit.remove(KEY) else edit.putString(KEY, json)
      edit.apply()
      val manager = AppWidgetManager.getInstance(context) ?: return
      for (id in manager.getAppWidgetIds(ComponentName(context, NuqatiScoreWidgetProvider::class.java))) draw(context, manager, id)
    }

    private fun read(context: Context): JSONObject? {
      val text = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, null) ?: return null
      return try { JSONObject(text) } catch (e: Exception) { null }
    }

    private fun number(data: JSONObject?, key: String): Double? =
      if (data == null || data.isNull(key)) null else data.optDouble(key).takeIf { !it.isNaN() && !it.isInfinite() }

    /** "92" for a whole number, "91.5" otherwise. Always Western digits, as in the app. */
    fun numberText(value: Double?): String {
      if (value == null) return "—"
      val rounded = Math.round(value * 10) / 10.0
      return if (rounded == Math.floor(rounded)) rounded.toLong().toString() else String.format(Locale.US, "%.1f", rounded)
    }

    fun ragColor(rag: String?): Int = when (rag) {
      "green" -> Color.rgb(98, 223, 150)
      "amber" -> Color.rgb(255, 196, 91)
      "red" -> Color.rgb(255, 102, 117)
      else -> Color.argb(140, 255, 255, 255)
    }

    /** How much of the ring is filled: the score out of 100; full when the model is "lower is better" (the colour says the level). */
    fun ringFill(score: Double?, higherIsBetter: Boolean): Float {
      if (score == null) return 0f
      if (!higherIsBetter) return 1f
      return (score / 100.0).coerceIn(0.0, 1.0).toFloat()
    }

    private fun pick(language: String, en: String, ar: String, ur: String) = when (language) { "ar" -> ar; "ur" -> ur; else -> en }

    private fun level(language: String, rag: String?) = when (rag) {
      "green" -> pick(language, "Excellent", "ممتاز", "بہترین")
      "amber" -> pick(language, "Good, can improve", "جيد، يمكن التحسين", "اچھا، بہتر ہو سکتا ہے")
      "red" -> pick(language, "Needs attention", "يحتاج إلى انتباه", "توجہ درکار ہے")
      else -> ""
    }

    /** The ring with the number inside, as a picture (a home screen widget cannot draw by itself). */
    private fun ring(context: Context, score: Double?, rag: String?, higherIsBetter: Boolean): Bitmap {
      val size = (112 * context.resources.displayMetrics.density).toInt().coerceIn(120, 420)
      val bitmap = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888)
      val canvas = Canvas(bitmap)
      val stroke = size * 0.10f
      val box = RectF(stroke / 2 + 1, stroke / 2 + 1, size - stroke / 2 - 1, size - stroke / 2 - 1)
      val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = stroke; strokeCap = Paint.Cap.ROUND }
      paint.color = Color.argb(46, 255, 255, 255)
      canvas.drawArc(box, 0f, 360f, false, paint)
      val fill = ringFill(score, higherIsBetter)
      if (fill > 0f) { paint.color = ragColor(rag); canvas.drawArc(box, -90f, 360f * fill, false, paint) }
      val label = numberText(score)
      val text = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE; textAlign = Paint.Align.CENTER; typeface = Typeface.DEFAULT_BOLD
        textSize = size * (if (label.length >= 4) 0.26f else 0.34f)
      }
      canvas.drawText(label, size / 2f, size / 2f - (text.descent() + text.ascent()) / 2f, text)
      return bitmap
    }

    fun draw(context: Context, manager: AppWidgetManager, id: Int) {
      val data = read(context)
      val language = data?.optString("language", "en") ?: Locale.getDefault().language.let { if (it == "ar" || it == "ur") it else "en" }
      val width = manager.getAppWidgetOptions(id)?.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, 0) ?: 0
      val wide = width >= WIDE_FROM_DP
      val views = RemoteViews(context.packageName, if (wide) R.layout.nuqati_score_widget_wide else R.layout.nuqati_score_widget)

      val score = number(data, "score")
      val rag = data?.optString("rag", "")?.takeIf { it == "green" || it == "amber" || it == "red" }
      val higher = data?.optBoolean("higherIsBetter", true) ?: true
      views.setImageViewBitmap(R.id.nuqati_widget_ring, ring(context, score, rag, higher))
      // "weekly" (the last 7 days) or "monthly" (this month): the company's choice on the dashboard
      val period = if (data?.optString("period", "weekly") == "monthly") pick(language, "This month", "هذا الشهر", "اس مہینے")
                   else pick(language, "Last 7 days", "آخر 7 أيام", "پچھلے 7 دن")
      views.setTextViewText(R.id.nuqati_widget_title, "Nuqati · $period")
      val line = when {
        data == null -> pick(language, "Open Nuqati", "افتح نقاطي", "نقاطی کھولیں")
        score == null -> pick(language, "Drive more to get a score", "قُد أكثر لتحصل على درجة", "اسکور کے لیے مزید ڈرائیو کریں")
        else -> level(language, rag)
      }
      views.setTextViewText(R.id.nuqati_widget_level, line)
      views.setTextColor(R.id.nuqati_widget_level, if (data != null && score != null) ragColor(rag) else Color.argb(190, 255, 255, 255))

      if (wide) {
        val trips = if (data == null || data.isNull("trips")) "—" else data.optInt("trips").toString()
        val distance = number(data, "distanceKm")?.let { Math.round(it).toString() + " " + pick(language, "km", "كم", "کلومیٹر") } ?: "—"
        views.setTextViewText(R.id.nuqati_widget_last_label, pick(language, "Last trip", "آخر رحلة", "آخری سفر"))
        views.setTextViewText(R.id.nuqati_widget_last, numberText(number(data, "lastTrip")))
        views.setTextViewText(R.id.nuqati_widget_trips_label, pick(language, "Trips", "الرحلات", "سفر"))
        views.setTextViewText(R.id.nuqati_widget_trips, trips)
        views.setTextViewText(R.id.nuqati_widget_distance_label, pick(language, "Distance", "المسافة", "فاصلہ"))
        views.setTextViewText(R.id.nuqati_widget_distance, distance)
        val stamp = number(data, "updatedAt")
        val updated = if (stamp == null) "" else pick(language, "Updated", "حُدّث", "تازہ") + " " +
          SimpleDateFormat("HH:mm", Locale.US).format(Date((stamp * 1000).toLong()))
        views.setTextViewText(R.id.nuqati_widget_updated, updated)
      }

      // A tap opens the app.
      context.packageManager.getLaunchIntentForPackage(context.packageName)?.let { open ->
        val pending = PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        views.setOnClickPendingIntent(R.id.nuqati_widget_root, pending)
      }
      manager.updateAppWidget(id, views)
    }
  }
}
