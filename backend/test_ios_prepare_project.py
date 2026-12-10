"""iOS project preparation (ops/ios/prepare_ios_project.py), run against the real files `flutter create --platforms=ios` generated
(ops/ios/fixtures/flutter_template_driver, taken from a CI run with Flutter 3.50.1).

No Xcode needed. What the script produces is compiled and started on an iOS simulator by .github/workflows/ci-ios.yml; these tests
pin the details a simulator cannot see (the text Apple reviews, the exact project edits) and that the script refuses a template it does
not understand.
"""
import importlib.util
import plistlib
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "ops" / "ios" / "fixtures" / "flutter_template_driver"

spec = importlib.util.spec_from_file_location("prepare_ios_project", ROOT / "ops" / "ios" / "prepare_ios_project.py")
prepare_ios = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare_ios)


@pytest.fixture
def project(tmp_path):
    shutil.copytree(FIXTURE, tmp_path / "ios")
    return tmp_path


def _read(project, relative):
    return (project / "ios" / relative).read_text(encoding="utf-8")


# --- a strict reader for the project file -------------------------------------------------------------------------------------
# Xcode refuses a project.pbxproj with the slightest syntax error ("The project 'Runner' is damaged"), and nothing here runs Xcode.
# So the tests parse it the way Xcode's old-style property list reader does: this is what caught a stray backslash in the first
# version of the privacy-manifest edit, which every text-based check had passed.
_UNQUOTED = re.compile(r"[A-Za-z0-9_$/:.\-]+")


def parse_pbxproj(text):
    pos = 0

    def skip():
        nonlocal pos
        while pos < len(text):
            if text[pos].isspace():
                pos += 1
            elif text.startswith("/*", pos):
                end = text.find("*/", pos + 2)
                if end < 0:
                    raise ValueError(f"unterminated comment at {pos}")
                pos = end + 2
            elif text.startswith("//", pos):
                end = text.find("\n", pos)
                pos = len(text) if end < 0 else end + 1
            else:
                return

    def expect(char):
        nonlocal pos
        skip()
        if text[pos:pos + 1] != char:
            raise ValueError(f"expected {char!r} at offset {pos} (line {text.count(chr(10), 0, pos) + 1}), found {text[pos:pos + 20]!r}")
        pos += 1

    def string():
        nonlocal pos
        skip()
        if text[pos:pos + 1] == '"':
            pos += 1
            out = []
            while pos < len(text) and text[pos] != '"':
                if text[pos] == "\\":
                    pos += 1
                out.append(text[pos])
                pos += 1
            if pos >= len(text):
                raise ValueError("unterminated string")
            pos += 1
            return "".join(out)
        match = _UNQUOTED.match(text, pos)
        if not match:
            raise ValueError(f"unexpected {text[pos:pos + 20]!r} at offset {pos} (line {text.count(chr(10), 0, pos) + 1})")
        pos = match.end()
        return match.group(0)

    def value():
        nonlocal pos
        skip()
        char = text[pos:pos + 1]
        if char == "{":
            pos += 1
            result = {}
            while True:
                skip()
                if text[pos:pos + 1] == "}":
                    pos += 1
                    return result
                key = string()
                expect("=")
                result[key] = value()
                expect(";")
        if char == "(":
            pos += 1
            items = []
            while True:
                skip()
                if text[pos:pos + 1] == ")":
                    pos += 1
                    return items
                items.append(value())
                skip()
                if text[pos:pos + 1] == ",":
                    pos += 1
        return string()

    result = value()
    skip()
    if pos != len(text):
        raise ValueError(f"unexpected content after the project at offset {pos}")
    return result


def _pbxproj(project):
    return parse_pbxproj(_read(project, "Runner.xcodeproj/project.pbxproj"))


def _plist(project):
    with (project / "ios" / "Runner" / "Info.plist").open("rb") as handle:
        return plistlib.load(handle)


def test_fixture_is_the_untouched_flutter_template():
    assert "com.example.nuqatiDriver" in (FIXTURE / "Runner.xcodeproj" / "project.pbxproj").read_text()
    assert "FlutterImplicitEngineDelegate" in (FIXTURE / "Runner" / "AppDelegate.swift").read_text()
    assert "NuqatiIOSNativeTracking" not in (FIXTURE / "Runner" / "AppDelegate.swift").read_text()


def test_driver_info_plist(project):
    prepare_ios.prepare("driver", project)
    info = _plist(project)
    assert info["CFBundleDisplayName"] == "Nuqati Driver"
    assert info["ITSAppUsesNonExemptEncryption"] is False
    assert info["UIBackgroundModes"] == ["location", "fetch"]
    # The background-service plugin registers this identifier; iOS 13+ crashes the app at start if it is not listed.
    assert info["BGTaskSchedulerPermittedIdentifiers"] == ["dev.flutter.background.refresh"]
    for key in ("NSLocationWhenInUseUsageDescription", "NSLocationAlwaysAndWhenInUseUsageDescription", "NSLocationAlwaysUsageDescription",
                "NSCameraUsageDescription", "NSPhotoLibraryUsageDescription"):
        assert len(info[key]) > 30, key
    assert "UIApplicationSceneManifest" in info, "the template's scene manifest must survive"


def test_bundle_identifiers(project):
    prepare_ios.prepare("driver", project)
    text = _read(project, "Runner.xcodeproj/project.pbxproj")
    assert "com.example" not in text
    ids = re.findall(r"PRODUCT_BUNDLE_IDENTIFIER = ([^;]+);", text)
    assert ids.count("sa.alriadah.nuqati.driver") == 3 and ids.count("sa.alriadah.nuqati.driver.RunnerTests") == 3, ids
    prepare_ios.prepare("driver", project, "sa.example.fleet.driver")
    assert "sa.alriadah.nuqati.driver" not in _read(project, "Runner.xcodeproj/project.pbxproj")


def test_driver_is_iphone_only_and_the_manager_keeps_the_iphone_and_ipad_template(project, tmp_path):
    """The driver app is a phone app: no stretched iPad layout, no iPad screenshots to give the App Store. The manager app is untouched."""
    assert _read(project, "Runner.xcodeproj/project.pbxproj").count('TARGETED_DEVICE_FAMILY = "1,2";') == 3
    prepare_ios.prepare("driver", project)
    text = _read(project, "Runner.xcodeproj/project.pbxproj")
    assert text.count("TARGETED_DEVICE_FAMILY = 1;") == 3 and 'TARGETED_DEVICE_FAMILY = "1,2"' not in text
    parse_pbxproj(text)  # still a project file Xcode can read
    other = tmp_path / "manager_project"
    shutil.copytree(FIXTURE, other / "ios")
    prepare_ios.prepare("manager", other)
    assert _read(other, "Runner.xcodeproj/project.pbxproj").count('TARGETED_DEVICE_FAMILY = "1,2";') == 3


def test_a_template_without_the_device_family_is_refused(project):
    path = project / "ios" / "Runner.xcodeproj" / "project.pbxproj"
    path.write_text(path.read_text(encoding="utf-8").replace('TARGETED_DEVICE_FAMILY = "1,2";', 'TARGETED_DEVICE_FAMILY = "1";'), encoding="utf-8")
    with pytest.raises(SystemExit):
        prepare_ios.prepare("driver", project)


def test_bad_bundle_identifier_is_refused(project):
    for bad in ("nodots", "has space.x", "a;b.c", "com..example"):
        with pytest.raises(SystemExit):
            prepare_ios.prepare("driver", project, bad)


def test_podfile_enables_the_permissions_the_driver_asks_for(project):
    prepare_ios.prepare("driver", project)
    podfile = _read(project, "Podfile")
    assert re.search(r"^platform :ios, '15\.0'$", podfile, re.M), "the Podfile platform follows the project's deployment target"
    for macro in ("PERMISSION_LOCATION=1", "PERMISSION_LOCATION_ALWAYS=1", "PERMISSION_NOTIFICATIONS=1"):
        assert macro in podfile
    # The block sits inside post_install, after the Flutter line, and keeps the Flutter line.
    post_install = podfile[podfile.index("post_install do |installer|"):]
    assert post_install.index("flutter_additional_ios_build_settings(target)") < post_install.index("PERMISSION_LOCATION=1")


def test_app_delegate_installs_the_recorder_under_uiscene(project):
    prepare_ios.prepare("driver", project)
    swift = _read(project, "Runner/AppDelegate.swift")
    assert swift.count("final class NuqatiIOSNativeTracking") == 1
    assert swift.count("@main") == 1
    assert "FlutterImplicitEngineDelegate" in swift
    install = swift[swift.index("didInitializeImplicitFlutterEngine"):]
    assert install.index("GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)") < install.index("NuqatiIOSNativeTracking.shared.install(messenger:")
    # The old way, which does nothing under UIScene, must not come back.
    assert "window?.rootViewController" not in swift


def test_driver_gets_the_push_entitlement_on_the_runner_target_only(project):
    prepare_ios.prepare("driver", project)
    pbx = _read(project, "Runner.xcodeproj/project.pbxproj")
    assert pbx.count("CODE_SIGN_ENTITLEMENTS = Runner/Runner.entitlements;") == 3   # Debug, Release, Profile of the Runner target
    # each one sits next to the Info.plist of the app, so the test target (which has none) did not get it
    assert pbx.count("INFOPLIST_FILE = Runner/Info.plist;\n\t\t\t\tCODE_SIGN_ENTITLEMENTS = Runner/Runner.entitlements;") == 3
    with (project / "ios" / "Runner" / "Runner.entitlements").open("rb") as handle:
        assert plistlib.load(handle) == {"aps-environment": "development"}
    objects = _pbxproj(project)["objects"]
    configs = [o for o in objects.values() if o["isa"] == "XCBuildConfiguration" and "CODE_SIGN_ENTITLEMENTS" in o["buildSettings"]]
    assert len(configs) == 3 and all(o["buildSettings"]["INFOPLIST_FILE"] == "Runner/Info.plist" for o in configs)


def test_manager_gets_no_push_entitlement(project):
    prepare_ios.prepare("manager", project)
    assert "CODE_SIGN_ENTITLEMENTS" not in _read(project, "Runner.xcodeproj/project.pbxproj")
    assert not (project / "ios" / "Runner" / "Runner.entitlements").exists()


def test_a_template_where_the_runner_target_lost_its_info_plist_is_refused(project):
    path = project / "ios" / "Runner.xcodeproj" / "project.pbxproj"
    path.write_text(path.read_text(encoding="utf-8").replace("INFOPLIST_FILE = Runner/Info.plist;", "INFOPLIST_FILE = Other/Info.plist;"), encoding="utf-8")
    with pytest.raises(SystemExit, match="Runner/Info.plist"):
        prepare_ios.prepare("driver", project)


def test_app_delegate_asks_for_the_notification_address_and_hands_it_to_the_recorder(project):
    prepare_ios.prepare("driver", project)
    swift = _read(project, "Runner/AppDelegate.swift")
    assert swift.count("registerForRemoteNotifications()") == 2   # the app delegate, and the recorder asking again when it has none
    assert "didRegisterForRemoteNotificationsWithDeviceToken" in swift and "didFailToRegisterForRemoteNotificationsWithError" in swift
    assert "func pushRegistered(_ deviceToken: Data)" in swift


def test_privacy_manifest_is_added_to_the_runner_target(project):
    prepare_ios.prepare("driver", project)
    manifest = project / "ios" / "Runner" / "PrivacyInfo.xcprivacy"
    with manifest.open("rb") as handle:
        data = plistlib.load(handle)
    assert data["NSPrivacyTracking"] is False
    reasons = {item["NSPrivacyAccessedAPIType"]: item["NSPrivacyAccessedAPITypeReasons"] for item in data["NSPrivacyAccessedAPITypes"]}
    # CA92.1: the app's own settings; 1C8F.1: the score shared with the app's widget through the App Group
    assert reasons == {"NSPrivacyAccessedAPICategoryUserDefaults": ["CA92.1", "1C8F.1"]}
    collected = {item["NSPrivacyCollectedDataType"] for item in data["NSPrivacyCollectedDataTypes"]}
    assert "NSPrivacyCollectedDataTypePreciseLocation" in collected

    pbx = _read(project, "Runner.xcodeproj/project.pbxproj")
    assert pbx.count("PrivacyInfo.xcprivacy") == 6  # build file line (2), file reference line (2), group child (1), resources entry (1)
    assert re.search(r"/\* Resources \*/ = \{\n\t\t\tisa = PBXResourcesBuildPhase;[^}]*?Assets\.xcassets in Resources[^}]*?PrivacyInfo\.xcprivacy in Resources", pbx) or \
        re.search(r"PrivacyInfo\.xcprivacy in Resources \*/,[\s\S]*?Assets\.xcassets in Resources", pbx)
    # Braces and parentheses still balance (a broken project file would only show up on a Mac).
    assert pbx.count("{") == pbx.count("}") and pbx.count("(") == pbx.count(")")
    # The test target's (empty) Resources phase must not have received it.
    tests_phase = re.search(r"331C807F294A63A400263BE5 /\* Resources \*/ = \{[\s\S]*?\n\t\t\};", pbx).group(0)
    assert "PrivacyInfo" not in tests_phase


def test_the_project_file_is_still_valid_after_preparation(project):
    """Fixture first (proves the reader accepts what Flutter wrote), then the prepared file, then a deliberate break."""
    original = parse_pbxproj((FIXTURE / "Runner.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8"))
    assert original["rootObject"] in original["objects"]
    prepare_ios.prepare("driver", project)
    objects = _pbxproj(project)["objects"]
    refs = {key: obj for key, obj in objects.items() if obj["isa"] == "PBXFileReference"}
    privacy = [key for key, obj in refs.items() if obj["path"] == "PrivacyInfo.xcprivacy"]
    assert len(privacy) == 1
    assert refs[privacy[0]]["sourceTree"] == "<group>"
    # Every reference points at an object that exists: the file in a group, and the file in the Resources phase.
    for obj in objects.values():
        if obj["isa"] == "PBXBuildFile" and "fileRef" in obj:
            assert obj["fileRef"] in objects
        if obj["isa"] in ("PBXGroup", "PBXResourcesBuildPhase", "PBXNativeTarget"):
            for key in obj.get("children", []) + obj.get("files", []) + obj.get("buildPhases", []):
                assert key in objects, key
    groups = [obj for obj in objects.values() if obj["isa"] == "PBXGroup" and privacy[0] in obj["children"]]
    assert len(groups) == 1 and groups[0].get("path") == "Runner"
    phases = [obj for obj in objects.values() if obj["isa"] == "PBXResourcesBuildPhase"
              and any(objects[f].get("fileRef") == privacy[0] for f in obj["files"])]
    assert len(phases) == 1
    assert any(objects[objects[f]["fileRef"]].get("path") == "Assets.xcassets" for f in phases[0]["files"] if "fileRef" in objects[f]), "must be the Runner target's phase"


def test_the_project_reader_rejects_what_xcode_rejects():
    good = '// !$*UTF8*$!\n{ a = { b = "<group>"; c = (x, y,); }; }\n'
    assert parse_pbxproj(good)["a"]["c"] == ["x", "y"]
    for broken in (good.replace('"<group>"', '\\"<group>\\"'),   # the stray backslashes the first version wrote
                   good.replace("b = ", "b "),                     # missing =
                   good.replace('";', '"'),                        # missing ;
                   good.replace("}; }", "} }")):
        with pytest.raises(ValueError):
            parse_pbxproj(broken)


def test_running_twice_changes_nothing(project):
    prepare_ios.prepare("driver", project)
    first = {p.relative_to(project): p.read_bytes() for p in (project / "ios").rglob("*") if p.is_file()}
    prepare_ios.prepare("driver", project)
    second = {p.relative_to(project): p.read_bytes() for p in (project / "ios").rglob("*") if p.is_file()}
    assert first == second


def test_manager_gets_name_bundle_id_and_nothing_driver_specific(project):
    prepare_ios.prepare("manager", project)
    info = _plist(project)
    assert info["CFBundleDisplayName"] == "Nuqati Manager"
    assert info["ITSAppUsesNonExemptEncryption"] is False
    assert "UIBackgroundModes" not in info and "NSLocationAlwaysUsageDescription" not in info and "BGTaskSchedulerPermittedIdentifiers" not in info
    assert "sa.alriadah.nuqati.manager" in _read(project, "Runner.xcodeproj/project.pbxproj")
    assert "NuqatiIOSNativeTracking" not in _read(project, "Runner/AppDelegate.swift")
    assert not (project / "ios" / "Runner" / "PrivacyInfo.xcprivacy").exists()
    assert "PERMISSION_" not in _read(project, "Podfile")


def test_old_template_without_uiscene_is_refused(project):
    path = project / "ios" / "Runner" / "Info.plist"
    with path.open("rb") as handle:
        data = plistlib.load(handle)
    del data["UIApplicationSceneManifest"]
    with path.open("wb") as handle:
        plistlib.dump(data, handle)
    with pytest.raises(SystemExit, match="UIScene"):
        prepare_ios.prepare("driver", project)


def test_template_changes_fail_loudly(project):
    delegate = project / "ios" / "Runner" / "AppDelegate.swift"
    delegate.write_text(delegate.read_text().replace("FlutterImplicitEngineDelegate", "FlutterPluginRegistrant"))
    with pytest.raises(SystemExit, match="FlutterImplicitEngineDelegate"):
        prepare_ios.prepare("driver", project)


def test_podfile_without_post_install_anchor_is_refused(project):
    podfile = project / "ios" / "Podfile"
    podfile.write_text(podfile.read_text().replace("flutter_additional_ios_build_settings(target)", "# removed"))
    with pytest.raises(SystemExit, match="post_install"):
        prepare_ios.prepare("driver", project)


def test_project_without_a_runner_resources_phase_is_refused(project):
    pbx = project / "ios" / "Runner.xcodeproj" / "project.pbxproj"
    pbx.write_text(pbx.read_text().replace("Assets.xcassets in Resources", "Something in Resources"))
    with pytest.raises(SystemExit, match="Resources phase"):
        prepare_ios.prepare("driver", project)


def test_missing_project_is_explained(tmp_path):
    with pytest.raises(SystemExit, match="flutter create"):
        prepare_ios.prepare("driver", tmp_path)
