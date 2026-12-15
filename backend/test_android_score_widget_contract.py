"""The Android home screen widget with the driver's score (the owner, 2026-12-10: "build for Android as well"). Read from the
source; the Kotlin and the layouts compile only in the Android build of CI. The install script is run here on a made-up project."""
import importlib.util
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "driver_app" / "android_score_widget"
PROVIDER = (SOURCE / "NuqatiScoreWidgetProvider.kt").read_text(encoding="utf-8")
ACTIVITY = (ROOT / "driver_app" / "android_camera_activity" / "MainActivity.kt").read_text(encoding="utf-8")
HELP = (ROOT / "driver_app" / "nuqati_driver_help.dart").read_text(encoding="utf-8")
IOS = (ROOT / "driver_app" / "ios_score_widget" / "NuqatiScoreWidget.swift").read_text(encoding="utf-8")
ANDROID = "{http://schemas.android.com/apk/res/android}"

spec = importlib.util.spec_from_file_location("add_score_widget", ROOT / "ops" / "android" / "add_score_widget.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def test_the_script_puts_the_code_the_layouts_and_the_manifest_line_in_place_once(tmp_path):
    manifest = tmp_path / "android/app/src/main/AndroidManifest.xml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('<manifest xmlns:android="http://schemas.android.com/apk/res/android"><application android:label="x">\n    </application></manifest>', encoding="utf-8")
    script.add(tmp_path / "android", SOURCE)
    script.add(tmp_path / "android", SOURCE)   # a second run changes nothing
    text = manifest.read_text(encoding="utf-8")
    assert text.count("NuqatiScoreWidgetProvider") == 1
    receiver = ET.fromstring(text).find("application/receiver")
    assert receiver.get(ANDROID + "name") == ".NuqatiScoreWidgetProvider" and receiver.get(ANDROID + "exported") == "true"
    assert receiver.find("intent-filter/action").get(ANDROID + "name") == "android.appwidget.action.APPWIDGET_UPDATE"
    assert receiver.find("meta-data").get(ANDROID + "resource") == "@xml/nuqati_score_widget_info"
    assert (tmp_path / "android" / script.PACKAGE_DIR / "NuqatiScoreWidgetProvider.kt").read_text(encoding="utf-8") == PROVIDER
    copied = sorted(str(p.relative_to(tmp_path / "android/app/src/main/res")) for p in (tmp_path / "android/app/src/main/res").rglob("*.xml"))
    assert copied == sorted(script.RESOURCES) == sorted(str(p.relative_to(SOURCE / "res")) for p in (SOURCE / "res").rglob("*.xml")), "every file is copied"


def test_the_script_refuses_a_project_it_does_not_know(tmp_path):
    with pytest.raises(SystemExit):
        script.add(tmp_path / "android", SOURCE)


def test_both_builds_install_it_the_same_way():
    line = 'python3 "$GITHUB_WORKSPACE/ops/android/add_score_widget.py" android android_score_widget'
    for name in ("build-android.yml", "build-driver-release.yml"):
        workflow = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert workflow.count(line) == 1, name
        assert workflow.index("cp android_camera_activity/MainActivity.kt") < workflow.index(line), "MainActivity.kt calls the provider"


def test_every_view_the_code_fills_exists_in_the_layout_it_is_used_with():
    ids = {}
    for name in ("nuqati_score_widget", "nuqati_score_widget_wide"):
        tree = ET.parse(SOURCE / "res" / "layout" / f"{name}.xml")
        ids[name] = {node.get(ANDROID + "id").split("/")[1] for node in tree.iter() if node.get(ANDROID + "id")}
        assert tree.getroot().get(ANDROID + "id") == "@+id/nuqati_widget_root", "a tap anywhere opens the app"
        assert tree.getroot().get(ANDROID + "background") == "@drawable/nuqati_widget_background"
    used = set(re.findall(r"R\.id\.(\w+)", PROVIDER))
    always = set(re.findall(r"R\.id\.(\w+)", PROVIDER[:PROVIDER.index("if (wide) {")] + PROVIDER[PROVIDER.index("// A tap opens the app."):]))
    assert always <= ids["nuqati_score_widget"] and always <= ids["nuqati_score_widget_wide"], "both layouts have what is always filled"
    assert used == ids["nuqati_score_widget_wide"], "the wide layout has no view that is never filled"
    assert set(re.findall(r"R\.layout\.(\w+)", PROVIDER)) == set(ids)
    info = ET.parse(SOURCE / "res" / "xml" / "nuqati_score_widget_info.xml").getroot()
    assert info.get(ANDROID + "initialLayout") == "@layout/nuqati_score_widget" and info.get(ANDROID + "resizeMode") == "horizontal|vertical"


def test_the_app_hands_it_the_same_numbers_as_the_iphone_widget():
    assert '"updateScoreWidget" -> { NuqatiScoreWidgetProvider.save(applicationContext, call.argument<String>("json")); result.success(true) }' in ACTIVITY
    save = PROVIDER[PROVIDER.index("fun save(context: Context, json: String?) {"):PROVIDER.index("private fun read(")]
    assert "if (json.isNullOrEmpty()) edit.remove(KEY) else edit.putString(KEY, json)" in save, "signed out: forgotten"
    assert "Context.MODE_PRIVATE" in save and "draw(context, manager, id)" in save
    dart = set(re.findall(r"^    '(\w+)': |^    out\['(\w+)'\] = ", HELP[HELP.index("Map<String, dynamic> nuqatiScoreWidgetData("):HELP.index("// ---- Company features")], re.M))
    dart = {a or b for a, b in dart}
    drawn = PROVIDER[:PROVIDER.index("private fun fetch(")] + PROVIDER[PROVIDER.index("private fun bars("):]
    read = set(re.findall(r'(?:number\(data, |optString\(|optBoolean\(|isNull\(|optInt\(|optJSONArray\()"(\w+)"', drawn)) | {"pass", "api"}
    read -= {"s", "r"}   # inside each bar
    assert read <= dart and dart - read == {"day", "minKm"}, read ^ dart   # the date and the minimum are the iPhone's words only


def test_only_its_own_score_with_its_own_pass_nothing_personal_and_a_tap_opens_the_app():
    # at 5 AM (an inexact alarm, no permission) it asks for yesterday's score with its widget pass, https only
    assert PROVIDER.count(".openConnection()") == 1 and 'URL("$base/api/v1/mobile/score-widget")' in PROVIDER
    assert '"Authorization", "Bearer $pass"' in PROVIDER and 'base.startsWith("https://")' in PROVIDER
    assert "alarms.setWindow(AlarmManager.RTC," in PROVIDER and "setExact" not in PROVIDER
    assert "goAsync()" in PROVIDER, "the network is never on the main thread"
    for word in ("okhttp", "token", "Location", "plate", "driver_id", "requestMethod"):
        assert word not in PROVIDER, word
    assert "getLaunchIntentForPackage(context.packageName)" in PROVIDER
    assert "PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE" in PROVIDER, "required from Android 12"


def test_the_same_words_colours_meaning_and_digits_as_the_iphone_widget():
    for words in ('"Excellent", "ممتاز", "بہترین"', '"Good, can improve", "جيد، يمكن التحسين", "اچھا، بہتر ہو سکتا ہے"', '"Needs attention", "يحتاج إلى انتباه", "توجہ درکار ہے"',
                  '"Open Nuqati", "افتح نقاطي", "نقاطی کھولیں"', '"Last 7 days", "آخر 7 أيام", "پچھلے 7 دن"', '"Last trip", "آخر رحلة", "آخری سفر"'):
        assert words in PROVIDER and words in IOS, words
    assert "if (!higherIsBetter) return 1f" in PROVIDER and "if value.higherIsBetter == false { return 1 }" in IOS
    assert 'String.format(Locale.US, "%.1f", rounded)' in PROVIDER and 'SimpleDateFormat("HH:mm", Locale.US)' in PROVIDER
