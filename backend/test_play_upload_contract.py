"""The wiring of the Google Play upload into the two Android release workflows (.github/workflows/build-{driver,manager}-release*.yml).

These read the files: the upload itself is tested against a fake Google in test_play_upload.py, and a real run needs the Play Console
setup of docs/OPERATIONS.md section 15.
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
RELEASES = {"driver": "build-driver-release.yml", "manager": "build-manager-release-fixed-version.yml"}


def _workflow(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _steps(name):
    return _workflow(name)["jobs"]["android"]["steps"]


def _index(steps, fragment):
    hits = [i for i, step in enumerate(steps) if fragment in str(step.get("name", ""))]
    assert len(hits) == 1, (fragment, hits)
    return hits[0]


def test_both_releases_offer_the_same_track_choice_and_default_to_internal_testing():
    for name in RELEASES.values():
        workflow = _workflow(name)
        inputs = (workflow.get(True) or workflow.get("on"))["workflow_dispatch"]["inputs"]
        track = inputs["play_track"]
        assert track["type"] == "choice" and track["default"] == "internal"
        assert track["options"] == ["internal", "alpha", "beta", "production", "skip"]


def test_the_upload_comes_after_the_bundle_is_saved_and_before_the_keystore_is_removed():
    driver = _steps(RELEASES["driver"])
    assert _index(driver, "Publish signed AAB to draft GitHub Release") < _index(driver, "Upload the signed AAB to Google Play") < _index(driver, "Remove temporary keystore")
    manager = _steps(RELEASES["manager"])
    assert _index(manager, "Save signed Manager AAB to draft GitHub Release") < _index(manager, "Upload the signed Manager AAB to Google Play")


def test_the_secret_reaches_the_script_only_through_the_environment():
    for name in RELEASES.values():
        step = next(s for s in _steps(name) if "to Google Play" in str(s.get("name", "")) and "Upload" in s["name"])
        assert step["env"]["PLAY_SERVICE_ACCOUNT_JSON"] == "${{ secrets.PLAY_SERVICE_ACCOUNT_JSON }}"
        assert "secrets." not in step["run"] and "inputs." not in step["run"], "no expression is pasted into the shell text"
        assert step["if"] == "${{ inputs.play_track != 'skip' }}"
        assert '--track "$PLAY_TRACK"' in step["run"]
        assert "ops/android/play_upload.py" in step["run"]
        assert "--require" not in step["run"], "without the secret the run must still succeed (releases worked before it existed)"


def test_each_release_uploads_its_own_package():
    driver = next(s for s in _steps(RELEASES["driver"]) if str(s.get("name", "")).startswith("Upload the signed AAB"))
    assert driver["env"]["DRIVER_APPLICATION_ID"] == "${{ vars.DRIVER_APPLICATION_ID }}" and '--package "$DRIVER_APPLICATION_ID"' in driver["run"]
    manager = next(s for s in _steps(RELEASES["manager"]) if str(s.get("name", "")).startswith("Upload the signed Manager AAB"))
    assert "--package sa.alriadah.nuqati.manager" in manager["run"]


def test_no_third_party_action_holds_the_store_key():
    for name in RELEASES.values():
        text = (WORKFLOWS / name).read_text(encoding="utf-8")
        assert "upload-google-play" not in text and "r0adkll" not in text and "fastlane" not in text.lower()
        for step in _steps(name):
            assert not str(step.get("uses", "")).startswith(("r0adkll/", "google-github-actions/")), step


def test_the_docs_describe_the_setup():
    docs = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    assert "## 15. Releasing to Google Play without uploading by hand" in docs
    for needle in ("PLAY_SERVICE_ACCOUNT_JSON", "Google Play Android Developer API", "Release apps to testing tracks", "first upload of a new app"):
        assert needle in docs, needle
    assert "PLAY_SERVICE_ACCOUNT_JSON" in (ROOT / "docs" / "compliance" / "SECRET_ROTATION.md").read_text(encoding="utf-8")
