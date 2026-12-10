#!/usr/bin/env python3
"""Adds the Nuqati score widget (driver_app/android_score_widget) to the generated Android project of the driver app.

    python3 ops/android/add_score_widget.py <driver_app/android> <driver_app/android_score_widget>

The Android project is made by `flutter create` in each build, so the widget's code, its layouts and its line in the manifest are
put in here. Used by build-android.yml and build-driver-release.yml, so the two cannot drift apart. A second run changes nothing.
"""
import shutil
import sys
from pathlib import Path

PACKAGE_DIR = "app/src/main/kotlin/com/example/nuqati_driver"
PROVIDER = "NuqatiScoreWidgetProvider"
RESOURCES = ("layout/nuqati_score_widget.xml", "layout/nuqati_score_widget_wide.xml", "xml/nuqati_score_widget_info.xml",
             "drawable/nuqati_widget_background.xml")
# exported: the launcher (another app) sends the update broadcast. It carries no data and the widget shows only what the app saved.
RECEIVER = ('<receiver android:name=".NuqatiScoreWidgetProvider" android:exported="true" android:label="Nuqati score">'
            '<intent-filter><action android:name="android.appwidget.action.APPWIDGET_UPDATE"/></intent-filter>'
            '<meta-data android:name="android.appwidget.provider" android:resource="@xml/nuqati_score_widget_info"/></receiver>')


def add(android_dir: Path, source_dir: Path) -> None:
    manifest = android_dir / "app/src/main/AndroidManifest.xml"
    if not manifest.is_file():
        raise SystemExit(f"{manifest} is missing: run flutter create first")
    code = source_dir / f"{PROVIDER}.kt"
    if not code.is_file() or code.stat().st_size == 0:
        raise SystemExit(f"{code} is missing")
    target = android_dir / PACKAGE_DIR
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(code, target / code.name)
    for name in RESOURCES:
        source = source_dir / "res" / name
        if not source.is_file():
            raise SystemExit(f"{source} is missing")
        destination = android_dir / "app/src/main/res" / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    text = manifest.read_text(encoding="utf-8")
    if PROVIDER not in text:
        if text.count("</application>") != 1:
            raise SystemExit("AndroidManifest.xml has no single </application> to add the widget before")
        text = text.replace("</application>", f"    {RECEIVER}\n    </application>")
        manifest.write_text(text, encoding="utf-8")
    print(f"Added the score widget ({PROVIDER}) with {len(RESOURCES)} resource files")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    add(Path(sys.argv[1]), Path(sys.argv[2]))
