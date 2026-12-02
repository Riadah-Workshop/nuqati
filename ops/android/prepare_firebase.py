#!/usr/bin/env python3
"""Prepares the generated Android project of the driver app for notifications from the server (Firebase Cloud Messaging, "push").

    GOOGLE_SERVICES_JSON=... python3 ops/android/prepare_firebase.py --project-dir driver_app [--lenient]

Run by the Android build workflows after `flutter create --platforms=android` and the patches that make the Nuqati project, before
`flutter build`. It does three things, and why:

  1. Always: adds the Firebase Messaging library to android/app/build.gradle.kts, raises minSdk to 23 (the library's minimum; Flutter's
     own default may be lower on an older Flutter), and tells the library which notification icon and channel to use (the same channel the
     app creates itself, `nuqati_messages_v1`). The Kotlin code (MainActivity.kt) refers to the library, so it is always part of the app;
     without a configuration it simply reports "not configured" and the app behaves as before.
  2. When GOOGLE_SERVICES_JSON holds the google-services.json file of the Firebase project (the file or one line of base64): writes
     android/app/src/main/res/values/nuqati_firebase.xml with the five values the Firebase library reads at start (what the
     google-services Gradle plugin would generate from the same file). Written here instead of using that plugin: one small file we can
     read and test, no dependency on the plugin's version matching the Android Gradle plugin of whatever Flutter generated that day.
  3. The file must contain an Android app with the same package name as this build (read from build.gradle.kts, so it cannot differ from
     the one the build uses). If it does not, the message lists the package names the file does have.

Without the file the script says so and succeeds: the app is built without push, as before. A file that is present but unusable fails
the build (so a release is never made believing it has push when it has not); with --lenient it only says so (the test APK, whose package
name is not the one registered in Firebase).

Nothing secret is printed. The file is configuration, not a password, but it carries the project's API key, which is only restricted by
package name and signing key in Firebase: it is kept in a GitHub secret all the same.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

MESSAGING_DEPENDENCY = 'implementation("com.google.firebase:firebase-messaging:25.0.2")'
MIN_SDK = 23
# Must be the id of the channel main.dart creates and backend/app/fcm_logic.py names in every notification (tests pin all three).
CHANNEL_ID = "nuqati_messages_v1"
NOTIFICATION_ICON = "ic_bg_service_small"   # created by the build workflows ("Provide explicit foreground service notification icon")

META_ICON = "com.google.firebase.messaging.default_notification_icon"
META_CHANNEL = "com.google.firebase.messaging.default_notification_channel_id"
RESOURCE_FILE = Path("android/app/src/main/res/values/nuqati_firebase.xml")
GRADLE_FILE = Path("android/app/build.gradle.kts")
MANIFEST_FILE = Path("android/app/src/main/AndroidManifest.xml")


class PrepareError(Exception):
    """The message is safe to print."""


# ---- the project -------------------------------------------------------------------------------------------------------

def add_dependency(gradle: str) -> str:
    if "com.google.firebase:firebase-messaging:" in gradle:
        return gradle
    return gradle.rstrip("\n") + f"\n\ndependencies {{\n    {MESSAGING_DEPENDENCY}\n}}\n"


def raise_min_sdk(gradle: str) -> str:
    match = re.search(r"^(?P<indent>[ \t]*)minSdk[ \t]*=[ \t]*(?P<value>[^\n]*?)[ \t]*$", gradle, re.M)
    if not match:
        raise PrepareError("android/app/build.gradle.kts has no 'minSdk = ...' line; the Flutter template changed, so this script must be updated.")
    value = match["value"]
    if value.isdigit():
        wanted = str(max(int(value), MIN_SDK))
    elif "flutter.minSdkVersion" in value and "maxOf" not in value:
        wanted = f"maxOf(flutter.minSdkVersion, {MIN_SDK})"
    else:
        return gradle   # already raised (a second run), or set by hand to something this script does not understand: left alone
    return gradle[:match.start()] + f"{match['indent']}minSdk = {wanted}" + gradle[match.end():]


def application_id(gradle: str) -> str:
    match = re.search(r'applicationId\s*=\s*"([^"]+)"', gradle)
    if not match:
        raise PrepareError("android/app/build.gradle.kts has no applicationId; the Flutter template changed, so this script must be updated.")
    return match.group(1)


def add_manifest_defaults(manifest: str) -> str:
    additions = []
    if META_ICON not in manifest:
        additions.append(f'<meta-data android:name="{META_ICON}" android:resource="@drawable/{NOTIFICATION_ICON}"/>')
    if META_CHANNEL not in manifest:
        additions.append(f'<meta-data android:name="{META_CHANNEL}" android:value="{CHANNEL_ID}"/>')
    if not additions:
        return manifest
    if manifest.count("</application>") != 1:
        raise PrepareError("AndroidManifest.xml does not have exactly one </application>; the Flutter template changed, so this script must be updated.")
    return manifest.replace("</application>", "    " + "\n    ".join(additions) + "\n    </application>", 1)


# ---- google-services.json ----------------------------------------------------------------------------------------------

PATTERNS = {
    "project_number": re.compile(r"^\d{6,20}$"),
    "project_id": re.compile(r"^[a-z0-9][a-z0-9\-:.]{2,98}$"),
    "mobilesdk_app_id": re.compile(r"^\d+:\d+:android:[0-9a-f]{10,64}$"),
    "current_key": re.compile(r"^[A-Za-z0-9_\-]{20,80}$"),
    "storage_bucket": re.compile(r"^[a-z0-9][a-z0-9.\-_]{2,200}$"),
}


def read_services(raw: str, package: str) -> dict:
    """The five values for the package, or PrepareError saying what is wrong with the file (never quoting its values)."""
    text = (raw or "").strip().lstrip("﻿")
    if not text.startswith("{"):
        try:
            text = base64.b64decode(text + "=" * (-len(text) % 4)).decode("utf-8").strip()
        except Exception:  # noqa: BLE001
            raise PrepareError("the Firebase file is neither the JSON of google-services.json nor its base64 form.") from None
    try:
        data = json.loads(text)
    except ValueError:
        raise PrepareError("the Firebase file is not valid JSON; paste the whole google-services.json.") from None
    info = data.get("project_info") if isinstance(data, dict) else None
    clients = data.get("client") if isinstance(data, dict) else None
    if not isinstance(info, dict) or not isinstance(clients, list):
        raise PrepareError("the Firebase file is not a google-services.json (it lacks project_info or client).")
    packages, chosen = [], None
    for client in clients:
        try:
            name = client["client_info"]["android_client_info"]["package_name"]
        except (KeyError, TypeError):
            continue
        packages.append(str(name))
        if name == package:
            chosen = client
    if chosen is None:
        listed = ", ".join(repr(p) for p in packages) or "none"
        raise PrepareError(f"the Firebase file has no Android app with the package name '{package}' (it has: {listed}). In Firebase console > "
                           "Project settings > Add app > Android, register that package name and download google-services.json again.")
    try:
        values = {"project_number": str(info["project_number"]), "project_id": str(info["project_id"]),
                  "mobilesdk_app_id": str(chosen["client_info"]["mobilesdk_app_id"]), "current_key": str(chosen["api_key"][0]["current_key"])}
    except (KeyError, IndexError, TypeError):
        raise PrepareError("the Firebase file lacks project_number, project_id, mobilesdk_app_id or an api_key for this app; "
                           "download google-services.json again.") from None
    bucket = info.get("storage_bucket")
    if isinstance(bucket, str) and bucket:
        values["storage_bucket"] = bucket
    for name, value in values.items():
        if not PATTERNS[name].match(value):
            raise PrepareError(f"the value of {name} in the Firebase file has an unexpected form; download google-services.json again.")
    return values


def resource_xml(values: dict) -> str:
    rows = [("google_app_id", values["mobilesdk_app_id"]), ("gcm_defaultSenderId", values["project_number"]),
            ("google_api_key", values["current_key"]), ("project_id", values["project_id"])]
    if "storage_bucket" in values:
        rows.append(("google_storage_bucket", values["storage_bucket"]))
    body = "\n".join(f'    <string name="{name}" translatable="false">{escape(value)}</string>' for name, value in rows)
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!-- Written by ops/android/prepare_firebase.py from the Firebase file; not part of the repository. -->\n'
            f"<resources>\n{body}\n</resources>\n")


# ---- the run -----------------------------------------------------------------------------------------------------------

def prepare(project: Path, raw: str, *, lenient: bool = False) -> str:
    """Edits the project; returns a one-line report of what push the app will have."""
    gradle_path, manifest_path = project / GRADLE_FILE, project / MANIFEST_FILE
    for path in (gradle_path, manifest_path):
        if not path.is_file():
            raise PrepareError(f"{path} does not exist; run flutter create --platforms=android first.")
    gradle = raise_min_sdk(add_dependency(gradle_path.read_text(encoding="utf-8")))
    gradle_path.write_text(gradle, encoding="utf-8")
    manifest_path.write_text(add_manifest_defaults(manifest_path.read_text(encoding="utf-8")), encoding="utf-8")

    target = project / RESOURCE_FILE
    if not (raw or "").strip():
        target.unlink(missing_ok=True)
        return "no Firebase file given (secret DRIVER_GOOGLE_SERVICES_JSON): this app is built WITHOUT push notifications; messages arrive as before."
    try:
        values = read_services(raw, application_id(gradle))
    except PrepareError as problem:
        if not lenient:
            raise
        target.unlink(missing_ok=True)
        return f"push notifications are NOT built into this app: {problem}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(resource_xml(values), encoding="utf-8")
    return f"push notifications are built into this app (Firebase project {values['project_id']}, package {application_id(gradle)})."


def main(argv: "list[str] | None" = None, env: "dict | None" = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--project-dir", required=True, help="the Flutter project (the folder that holds android/)")
    parser.add_argument("--lenient", action="store_true", help="a Firebase file that does not fit this build only produces a notice")
    args = parser.parse_args(argv)
    env = os.environ if env is None else env
    try:
        print(prepare(Path(args.project_dir), env.get("GOOGLE_SERVICES_JSON", ""), lenient=args.lenient))
    except PrepareError as problem:
        print(f"::error::Firebase preparation failed: {problem}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
