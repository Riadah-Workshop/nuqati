"""Firebase preparation of the generated Android project (ops/android/prepare_firebase.py), run on a project shaped like the one
`flutter create --platforms=android` makes. No Gradle needed: the build workflows compile the result (build-android.yml does so for every
pull request that touches the driver app); these tests pin the edits and every way the Firebase file can be wrong."""
import base64
import importlib.util
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("prepare_firebase", ROOT / "ops" / "android" / "prepare_firebase.py")
prep = importlib.util.module_from_spec(spec)
sys.modules["prepare_firebase"] = prep
spec.loader.exec_module(prep)

PACKAGE = "sa.alriadah.nuqati.driver"

GRADLE = '''plugins {
    id("com.android.application")
    id("kotlin-android")
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "com.example.nuqati_driver"
    compileSdk = 36
    defaultConfig {
        applicationId = "%s"
        minSdk = %s
        targetSdk = 36
        versionCode = flutter.versionCode
    }
    buildTypes {
        release {
            signingConfig = signingConfigs.getByName("release")
        }
    }
}

flutter {
    source = "../.."
}

dependencies {
    implementation("com.google.android.gms:play-services-location:21.3.0")
}
'''

MANIFEST = '''<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET"/>
    <application android:label="nuqati_driver" android:name="${applicationName}">
        <activity android:name=".MainActivity" android:exported="true"/>
        <meta-data android:name="flutterEmbedding" android:value="2"/>
    </application>
</manifest>
'''


def _project(tmp_path, min_sdk="flutter.minSdkVersion", package=PACKAGE):
    (tmp_path / "android" / "app" / "src" / "main").mkdir(parents=True)
    (tmp_path / "android" / "app" / "build.gradle.kts").write_text(GRADLE % (package, min_sdk))
    (tmp_path / "android" / "app" / "src" / "main" / "AndroidManifest.xml").write_text(MANIFEST)
    return tmp_path


def _services(package=PACKAGE, **info):
    data = {"project_info": {"project_number": "123456789012", "project_id": "nuqati-test-1a2b3", "storage_bucket": "nuqati-test-1a2b3.firebasestorage.app", **info},
            "client": [{"client_info": {"mobilesdk_app_id": "1:123456789012:android:0123456789abcdef", "android_client_info": {"package_name": package}},
                        "api_key": [{"current_key": "AIzaSyExampleExampleExampleExample12345"}]},
                       {"client_info": {"mobilesdk_app_id": "1:123456789012:android:fedcba9876543210", "android_client_info": {"package_name": "sa.other.app"}},
                        "api_key": [{"current_key": "AIzaSyOtherOtherOtherOtherOther123456"}]}],
            "configuration_version": "1"}
    return json.dumps(data)


def _text(project, relative):
    return (project / relative).read_text()


# --- what is always done -----------------------------------------------------------------------------------------------------------------

def test_without_a_firebase_file_the_app_still_gets_the_library_and_says_it_has_no_push(tmp_path):
    project = _project(tmp_path)
    report = prep.prepare(project, "")
    assert "WITHOUT push" in report
    gradle = _text(project, prep.GRADLE_FILE)
    assert prep.MESSAGING_DEPENDENCY in gradle and "minSdk = maxOf(flutter.minSdkVersion, 23)" in gradle
    manifest = _text(project, prep.MANIFEST_FILE)
    assert f'android:name="{prep.META_ICON}" android:resource="@drawable/ic_bg_service_small"' in manifest
    assert f'android:name="{prep.META_CHANNEL}" android:value="nuqati_messages_v1"' in manifest
    assert not (project / prep.RESOURCE_FILE).exists(), "no configuration, no resources: the library stays idle"
    ET.fromstring(manifest)


def test_running_it_twice_changes_nothing_more(tmp_path):
    project = _project(tmp_path)
    prep.prepare(project, _services())
    first = {p: _text(project, p) for p in (prep.GRADLE_FILE, prep.MANIFEST_FILE, prep.RESOURCE_FILE)}
    prep.prepare(project, _services())
    assert first == {p: _text(project, p) for p in first}
    assert _text(project, prep.GRADLE_FILE).count("firebase-messaging") == 1
    assert _text(project, prep.MANIFEST_FILE).count(prep.META_ICON) == 1


@pytest.mark.parametrize("before, after", [("21", "23"), ("23", "23"), ("24", "24"), ("flutter.minSdkVersion", "maxOf(flutter.minSdkVersion, 23)")])
def test_min_sdk_is_raised_to_what_the_library_needs_and_never_lowered(tmp_path, before, after):
    project = _project(tmp_path, min_sdk=before)
    prep.prepare(project, "")
    assert re.search(rf"^        minSdk = {re.escape(after)}$", _text(project, prep.GRADLE_FILE), re.M)
    assert "targetSdk = 36" in _text(project, prep.GRADLE_FILE), "the neighbouring lines are untouched"


def test_a_template_the_script_does_not_understand_stops_the_build(tmp_path):
    project = _project(tmp_path)
    gradle = project / prep.GRADLE_FILE
    gradle.write_text(gradle.read_text().replace("minSdk = flutter.minSdkVersion", ""))
    with pytest.raises(prep.PrepareError, match="minSdk"):
        prep.prepare(project, "")
    project = _project(tmp_path / "second")
    manifest = project / prep.MANIFEST_FILE
    manifest.write_text(manifest.read_text().replace("</application>", ""))
    with pytest.raises(prep.PrepareError, match="</application>"):
        prep.prepare(project, "")


# --- the Firebase file --------------------------------------------------------------------------------------------------------------------

def test_the_five_values_become_the_resources_the_firebase_library_reads(tmp_path):
    project = _project(tmp_path)
    report = prep.prepare(project, _services())
    assert "built into this app" in report and PACKAGE in report and "AIza" not in report
    root = ET.fromstring(_text(project, prep.RESOURCE_FILE))
    values = {e.get("name"): e.text for e in root.iter("string")}
    assert values == {"google_app_id": "1:123456789012:android:0123456789abcdef", "gcm_defaultSenderId": "123456789012",
                      "google_api_key": "AIzaSyExampleExampleExampleExample12345", "project_id": "nuqati-test-1a2b3",
                      "google_storage_bucket": "nuqati-test-1a2b3.firebasestorage.app"}
    assert all(e.get("translatable") == "false" for e in root.iter("string"))


def test_the_file_may_be_given_as_base64_and_the_bucket_is_optional(tmp_path):
    project = _project(tmp_path)
    data = json.loads(_services())
    del data["project_info"]["storage_bucket"]
    prep.prepare(project, base64.b64encode(json.dumps(data).encode()).decode())
    assert "google_storage_bucket" not in _text(project, prep.RESOURCE_FILE)


def test_the_app_with_this_package_name_is_the_one_used_even_when_it_is_not_first(tmp_path):
    project = _project(tmp_path, package="sa.other.app")
    prep.prepare(project, _services())
    assert "fedcba9876543210" in _text(project, prep.RESOURCE_FILE) and "AIzaSyOther" in _text(project, prep.RESOURCE_FILE)


def test_a_file_for_another_package_fails_a_release_and_only_warns_the_test_build(tmp_path):
    project = _project(tmp_path, package="com.example.nuqati_driver")
    with pytest.raises(prep.PrepareError) as problem:
        prep.prepare(project, _services())
    text = str(problem.value)
    assert "'com.example.nuqati_driver'" in text and "'sa.alriadah.nuqati.driver'" in text and "'sa.other.app'" in text
    assert "AIza" not in text
    report = prep.prepare(_project(tmp_path / "lenient", package="com.example.nuqati_driver"), _services(), lenient=True)
    assert "NOT built into this app" in report
    assert not (tmp_path / "lenient" / prep.RESOURCE_FILE).exists()


@pytest.mark.parametrize("raw", ["not json !!", "[]", "{}", json.dumps({"project_info": {}, "client": "x"}),
                                 json.dumps({"project_info": {"project_number": "1"}, "client": [{"client_info": {"android_client_info": {"package_name": PACKAGE}}}]})])
def test_a_damaged_file_stops_the_build_with_a_sentence_and_prints_no_value(tmp_path, raw):
    with pytest.raises(prep.PrepareError) as problem:
        prep.prepare(_project(tmp_path), raw)
    assert "Firebase file" in str(problem.value) or "google-services" in str(problem.value)


def test_a_value_with_an_odd_form_is_refused_so_nothing_odd_reaches_the_resource_file(tmp_path):
    data = json.loads(_services())
    data["client"][0]["api_key"][0]["current_key"] = "</string><evil/>"
    with pytest.raises(prep.PrepareError, match="current_key"):
        prep.prepare(_project(tmp_path), json.dumps(data))
    assert not (tmp_path / prep.RESOURCE_FILE).exists()


def test_a_stale_resource_file_is_removed_when_the_secret_goes_away(tmp_path):
    project = _project(tmp_path)
    prep.prepare(project, _services())
    assert (project / prep.RESOURCE_FILE).exists()
    prep.prepare(project, "")
    assert not (project / prep.RESOURCE_FILE).exists()


def test_the_command_line_prints_a_report_and_fails_with_an_annotation(tmp_path, capsys):
    project = _project(tmp_path)
    assert prep.main(["--project-dir", str(project)], env={"GOOGLE_SERVICES_JSON": _services()}) == 0
    assert "built into this app" in capsys.readouterr().out
    assert prep.main(["--project-dir", str(project)], env={"GOOGLE_SERVICES_JSON": "{}"}) == 1
    assert "::error::Firebase preparation failed" in capsys.readouterr().out
    assert prep.main(["--project-dir", str(project / "nowhere")], env={}) == 1


# --- the three places that must agree -----------------------------------------------------------------------------------------------------

def test_the_channel_in_the_manifest_the_server_and_the_app_is_one_name():
    server = re.search(r"CHANNEL_ID = '([^']+)'", (ROOT / "backend" / "app" / "fcm_logic.py").read_text()).group(1)
    assert prep.CHANNEL_ID == server
    assert f"'{server}'" in (ROOT / "driver_app" / "main.dart").read_text()
