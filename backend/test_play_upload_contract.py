"""The wiring of the Google Play upload into the two Android release workflows (.github/workflows/build-{driver,manager}-release*.yml)
and of the "Google Play tracks" workflow (show what is on each track, promote closed testing to production).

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


def _inputs(name):
    workflow = _workflow(name)
    return (workflow.get(True) or workflow.get("on"))["workflow_dispatch"]["inputs"]


def test_both_releases_offer_the_same_track_choice_and_default_to_closed_testing():
    for name in RELEASES.values():
        track = _inputs(name)["play_track"]
        # alpha is the name Google Play gives the default CLOSED testing track; internal is no longer the default
        assert track["type"] == "choice" and track["default"] == "alpha"
        assert track["options"] == ["alpha", "internal", "beta", "production", "skip"]
        assert "CLOSED" in track["description"] and "Google Play tracks" in track["description"]
        custom = _inputs(name)["custom_track"]
        assert custom["type"] == "string" and custom["default"] == "" and custom["required"] is False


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
        assert step["env"]["PLAY_TRACK"] == "${{ inputs.custom_track != '' && inputs.custom_track || inputs.play_track }}"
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


# --- the "Google Play tracks" workflow --------------------------------------------------------------------------------------------------

TRACKS_WORKFLOW = "google-play-tracks.yml"


def _tracks_step():
    steps = _workflow(TRACKS_WORKFLOW)["jobs"]["tracks"]["steps"]
    return next(step for step in steps if step.get("name") == "Show or promote")


def test_the_tracks_workflow_shows_by_default_and_never_rolls_out_by_default():
    inputs = _inputs(TRACKS_WORKFLOW)
    assert inputs["action"]["default"] == "show" and inputs["action"]["options"] == ["show", "promote"]
    assert inputs["app"]["options"] == ["driver", "manager"]
    assert inputs["from_track"]["default"] == "alpha", "closed testing is where the tested build is"
    assert inputs["to_track"]["default"] == "production"
    assert inputs["roll_out_now"]["type"] == "boolean" and inputs["roll_out_now"]["default"] is False, "production stays a draft unless a person ticks the box"


def test_the_tracks_workflow_takes_everything_through_the_environment_and_can_only_read_the_repository():
    workflow = _workflow(TRACKS_WORKFLOW)
    assert workflow["permissions"] == {"contents": "read"}
    step = _tracks_step()
    assert step["env"]["PLAY_SERVICE_ACCOUNT_JSON"] == "${{ secrets.PLAY_SERVICE_ACCOUNT_JSON }}"
    assert step["env"]["DRIVER_APPLICATION_ID"] == "${{ vars.DRIVER_APPLICATION_ID }}"
    for name, source in (("APP", "app"), ("ACTION", "action"), ("FROM_TRACK", "from_track"), ("TO_TRACK", "to_track"), ("ROLL_OUT_NOW", "roll_out_now")):
        assert step["env"][name] == "${{ inputs." + source + " }}"
    assert "${{" not in step["run"], "no expression is pasted into the shell text (the track names are typed by a person)"
    assert '--promote-from "$FROM_TRACK"' in step["run"] and '--track "$TO_TRACK"' in step["run"] and "--list-tracks" in step["run"]
    assert "--status completed" in step["run"] and '"$ROLL_OUT_NOW" = "true"' in step["run"]
    assert "sa.alriadah.nuqati.manager" in step["run"] and '"$DRIVER_APPLICATION_ID"' in step["run"]
    assert "--aab" not in step["run"], "promoting needs no build and no bundle"


def test_the_tracks_workflow_does_not_run_two_edits_at_once_and_holds_no_third_party_action():
    workflow = _workflow(TRACKS_WORKFLOW)
    assert workflow["concurrency"]["group"] == "google-play-tracks" and workflow["concurrency"]["cancel-in-progress"] is False
    for step in workflow["jobs"]["tracks"]["steps"]:
        assert not str(step.get("uses", "")).startswith(("r0adkll/", "google-github-actions/")), step


def test_the_docs_describe_closed_testing_and_the_promotion_to_production():
    docs = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    for needle in ("Google Play tracks", "alpha", "closed testing", "roll_out_now", "production access"):
        assert needle in docs, needle
