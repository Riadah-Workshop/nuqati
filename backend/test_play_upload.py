"""Google Play upload (ops/android/play_upload.py), run against a fake Google.

No network and no Play account needed. The fake answers the sign-in and the Publishing API "edits" calls the way Google documents them,
checks the RS256 signature of the sign-in token with the public half of a throw-away key, and can be told to fail. What only Google can
prove (that it accepts our service account and our bundle) is the first real run of the workflow, see docs/OPERATIONS.md section 15.
"""
import base64
import importlib.util
import json
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location("play_upload", ROOT / "ops" / "android" / "play_upload.py")
play_upload = importlib.util.module_from_spec(spec)
sys.modules["play_upload"] = play_upload  # dataclasses look the module up by name
spec.loader.exec_module(play_upload)

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="the openssl program is needed (it is on every GitHub runner)")

PACKAGE = "sa.alriadah.nuqati.driver"
TOKEN = "ya29.fake-access-token"


@pytest.fixture(scope="module")
def keys(tmp_path_factory):
    folder = tmp_path_factory.mktemp("keys")
    private, public = folder / "private.pem", folder / "public.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(private)], check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout", "-out", str(public)], check=True, capture_output=True)
    return private.read_text(), public


def _key_file(keys, **changes):
    data = {"type": "service_account", "client_email": "uploader@nuqati-test.iam.gserviceaccount.com", "private_key": keys[0],
            "token_uri": "https://oauth2.googleapis.com/token"}
    data.update(changes)
    return json.dumps(data)


@pytest.fixture
def aab(tmp_path):
    path = tmp_path / "app-release.aab"
    path.write_bytes(b"PK\x03\x04" + b"bundle-bytes" * 200)
    return path


class FakeGoogle:
    """Remembers every call; fail = {(method, path-suffix): [(status, body), ...]} answers the first calls that match with an error."""

    def __init__(self, keys, fail=None, tracks=None):
        self.public = keys[1]
        self.tracks = {name: [dict(r) for r in releases] for name, releases in (tracks or {}).items()}  # what is on each track now
        self.calls = []
        self.fail = {k: list(v) for k, v in (fail or {}).items()}
        self.edit_counter = 0
        self.deleted = []
        self.committed = []

    def __call__(self, method, url, headers, body):
        path = urllib.parse.urlsplit(url).path + (("?" + urllib.parse.urlsplit(url).query) if urllib.parse.urlsplit(url).query else "")
        self.calls.append((method, path, dict(headers), body))
        if url == "https://oauth2.googleapis.com/token":
            return self._token(body)
        assert headers.get("Authorization") == "Bearer " + TOKEN, "every API call must carry the access token"
        for (m, suffix), answers in self.fail.items():
            if m == method and path.endswith(suffix) and answers:
                status, text = answers.pop(0)
                return status, json.dumps({"error": {"message": text}}).encode()
        if method == "POST" and path.endswith("/edits"):
            self.edit_counter += 1
            return 200, json.dumps({"id": f"edit{self.edit_counter}", "expiryTimeSeconds": "9999999999"}).encode()
        if method == "POST" and "/bundles" in path:
            assert "uploadType=media" in path and headers["Content-Type"] == "application/octet-stream"
            return 200, json.dumps({"versionCode": 57, "sha256": "x"}).encode()
        if method == "GET" and path.endswith("/tracks"):
            return 200, json.dumps({"kind": "androidpublisher#tracksListResponse",
                                    "tracks": [{"track": name, "releases": releases} for name, releases in self.tracks.items()]}).encode()
        if method == "GET" and "/tracks/" in path:
            name = urllib.parse.unquote(path.rsplit("/tracks/", 1)[1])
            if name not in self.tracks:
                return 404, json.dumps({"error": {"message": f"Track not found: {name}"}}).encode()
            return 200, json.dumps({"track": name, "releases": self.tracks[name]}).encode()
        if method == "PUT" and "/tracks/" in path:
            sent = json.loads(body)
            self.tracks[urllib.parse.unquote(path.rsplit("/tracks/", 1)[1])] = sent["releases"]
            return 200, body
        if method == "POST" and path.endswith(":commit"):
            self.committed.append(path)
            return 200, json.dumps({"id": "edit"}).encode()
        if method == "DELETE":
            self.deleted.append(path)
            return 204, b""
        return 404, json.dumps({"error": {"message": "unexpected " + method + " " + path}}).encode()

    def _token(self, body):
        form = urllib.parse.parse_qs(body.decode())
        assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
        head, claims, signature = form["assertion"][0].split(".")
        pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
        assert json.loads(base64.urlsafe_b64decode(pad(head))) == {"alg": "RS256", "typ": "JWT"}
        data = json.loads(base64.urlsafe_b64decode(pad(claims)))
        assert data["scope"] == "https://www.googleapis.com/auth/androidpublisher"
        assert data["aud"] == "https://oauth2.googleapis.com/token"
        assert data["iss"] == "uploader@nuqati-test.iam.gserviceaccount.com"
        assert data["exp"] - data["iat"] == 3600
        sig_file = Path(self.public).with_name("sig.bin")
        sig_file.write_bytes(base64.urlsafe_b64decode(pad(signature)))
        checked = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(self.public), "-signature", str(sig_file)],
                                 input=(head + "." + claims).encode(), capture_output=True)
        assert checked.returncode == 0, "the sign-in token must carry a valid RS256 signature"
        return 200, json.dumps({"access_token": TOKEN, "expires_in": 3600, "token_type": "Bearer"}).encode()


def _play(keys, fake):
    return play_upload.Play(play_upload.load_account(_key_file(keys)), transport=fake, clock=lambda: 1_700_000_000, sleep=lambda s: None)


def _paths(fake):
    return [(m, p.split("?")[0]) for m, p, _h, _b in fake.calls]


# --- the key file ----------------------------------------------------------------------------------------------------------------------

def test_the_key_may_be_json_or_one_line_of_base64(keys):
    text = _key_file(keys)
    assert play_upload.load_account(text).email.endswith("@nuqati-test.iam.gserviceaccount.com")
    assert play_upload.load_account(base64.b64encode(text.encode()).decode()).email == play_upload.load_account(text).email


@pytest.mark.parametrize("raw", ["", "   ", "not json and not base64 !!", "{}", '{"type": "authorized_user"}',
                                 '{"type": "service_account", "client_email": "nobody"}'])
def test_a_wrong_key_file_is_refused_with_a_plain_sentence(raw):
    with pytest.raises(play_upload.PlayError):
        play_upload.load_account(raw)


def test_a_cut_off_private_key_is_reported_not_shown(keys, aab):
    broken = json.loads(_key_file(keys))
    broken["private_key"] = broken["private_key"][:60]
    fake = FakeGoogle(keys)
    with pytest.raises(play_upload.PlayError) as problem:
        play_upload.publish(play_upload.Play(play_upload.load_account(json.dumps(broken)), transport=fake), PACKAGE, str(aab), "internal", "completed")
    assert "cut off or damaged" in str(problem.value)
    assert broken["private_key"][:40] not in str(problem.value)


# --- the upload ------------------------------------------------------------------------------------------------------------------------

def test_the_bundle_goes_edit_then_upload_then_track_then_commit(keys, aab):
    fake = FakeGoogle(keys)
    code, status = play_upload.publish(_play(keys, fake), PACKAGE, str(aab), "internal", "completed", name="Nuqati Driver 1.0.0 (run 7)")
    assert (code, status) == (57, "completed")
    base = f"/androidpublisher/v3/applications/{PACKAGE}/edits"
    assert _paths(fake) == [
        ("POST", "/token"),
        ("POST", base),
        ("POST", f"/upload/androidpublisher/v3/applications/{PACKAGE}/edits/edit1/bundles"),
        ("PUT", f"{base}/edit1/tracks/internal"),
        ("POST", f"{base}/edit1:commit"),
    ]
    upload = fake.calls[2]
    assert upload[3] == aab.read_bytes(), "the bundle is sent byte for byte"
    release = json.loads(fake.calls[3][3])
    assert release == {"track": "internal", "releases": [{"versionCodes": ["57"], "status": "completed", "name": "Nuqati Driver 1.0.0 (run 7)"}]}
    assert fake.deleted == []


def test_production_is_a_draft_a_person_rolls_out_and_testing_tracks_are_live():
    assert play_upload.default_status("production") == "draft"
    for track in ("internal", "alpha", "beta"):
        assert play_upload.default_status(track) == "completed"


def test_a_refusal_deletes_the_edit_and_says_what_to_fix(keys, aab):
    fake = FakeGoogle(keys, fail={("PUT", "/tracks/internal"): [(403, "The caller does not have permission")]})
    with pytest.raises(play_upload.PlayError) as problem:
        play_upload.publish(_play(keys, fake), PACKAGE, str(aab), "internal", "completed")
    text = str(problem.value)
    assert "HTTP 403" in text and "Users and permissions" in text, text
    assert fake.deleted == [f"/androidpublisher/v3/applications/{PACKAGE}/edits/edit1"]
    assert fake.committed == []


def test_an_unknown_app_explains_the_first_manual_upload(keys, aab):
    fake = FakeGoogle(keys, fail={("POST", "/edits"): [(404, "Package not found: sa.alriadah.nuqati.driver")]})
    with pytest.raises(play_upload.PlayError) as problem:
        play_upload.publish(_play(keys, fake), PACKAGE, str(aab), "internal", "completed")
    assert "first upload" in str(problem.value)


def test_an_app_that_is_still_a_draft_gets_a_draft_release(keys, aab, capsys):
    fake = FakeGoogle(keys, fail={("POST", ":commit"): [(400, "Only releases with status draft may be created on draft app.")]})
    code, status = play_upload.publish(_play(keys, fake), PACKAGE, str(aab), "internal", "completed")
    assert (code, status) == (57, "draft")
    assert "still a draft" in capsys.readouterr().out
    assert len(fake.deleted) == 1, "the first, refused edit is deleted"
    puts = [json.loads(b) for m, p, h, b in fake.calls if m == "PUT"]
    assert [p["releases"][0]["status"] for p in puts] == ["completed", "draft"]


def test_a_busy_google_is_asked_once_more(keys, aab):
    fake = FakeGoogle(keys, fail={("POST", "/edits"): [(503, "backend error")]})
    code, _ = play_upload.publish(_play(keys, fake), PACKAGE, str(aab), "internal", "completed")
    assert code == 57
    assert sum(1 for m, p in _paths(fake) if p.endswith("/edits")) == 2


def test_something_that_is_not_a_bundle_is_not_sent(keys, tmp_path):
    fake = FakeGoogle(keys)
    for content in (b"", b"just text, long enough " * 100, b"PK"):
        path = tmp_path / "x.aab"
        path.write_bytes(content)
        with pytest.raises(play_upload.PlayError):
            play_upload.publish(_play(keys, fake), PACKAGE, str(path), "internal", "completed")
    with pytest.raises(play_upload.PlayError):
        play_upload.publish(_play(keys, fake), PACKAGE, str(tmp_path / "missing.aab"), "internal", "completed")
    assert fake.calls == [], "nothing is sent to Google for a file that is not a bundle"


def test_a_track_name_that_could_change_the_address_is_refused(keys, aab):
    for bad in ("", "../production", "alpha/../x", "a?b", "a#b", "x" * 61, " alpha", "-alpha"):
        fake = FakeGoogle(keys)
        with pytest.raises(play_upload.PlayError):
            play_upload.publish(_play(keys, fake), PACKAGE, str(aab), bad, "completed")
        assert fake.calls == [], f"{bad!r}: nothing is sent to Google"


def test_a_closed_testing_track_you_made_yourself_is_allowed_and_quoted_in_the_address(keys, aab):
    fake = FakeGoogle(keys)
    code, _ = play_upload.publish(_play(keys, fake), PACKAGE, str(aab), "Drivers beta 1", "completed")
    assert code == 57
    put = [c for c in fake.calls if c[0] == "PUT"][0]
    assert put[1].endswith("/tracks/Drivers%20beta%201")
    assert json.loads(put[3])["track"] == "Drivers beta 1"


def test_an_unknown_track_name_from_google_points_to_the_show_action(keys, aab):
    fake = FakeGoogle(keys, fail={("PUT", "/tracks/Nope"): [(400, "Track not found: Nope")]})
    with pytest.raises(play_upload.PlayError) as problem:
        play_upload.publish(_play(keys, fake), PACKAGE, str(aab), "Nope", "completed")
    assert "Google Play tracks" in str(problem.value) and "alpha" in str(problem.value)


def test_a_refused_sign_in_asks_for_the_current_key(keys, aab):
    def refuse(method, url, headers, body):
        return 400, json.dumps({"error": "invalid_grant", "error_description": "Invalid JWT Signature."}).encode()
    play = play_upload.Play(play_upload.load_account(_key_file(keys)), transport=refuse, clock=lambda: 1_700_000_000, sleep=lambda s: None)
    with pytest.raises(play_upload.PlayError) as problem:
        play_upload.publish(play, PACKAGE, str(aab), "internal", "completed")
    assert "complete, current JSON key" in str(problem.value)


# --- the command line ------------------------------------------------------------------------------------------------------------------

def _run(args, env, fake=None, keys_=None):
    factory = (lambda account: play_upload.Play(account, transport=fake, clock=lambda: 1_700_000_000, sleep=lambda s: None)) if fake else None
    return play_upload.main(args, env=env, play_factory=factory)


def test_without_the_secret_it_does_nothing_and_succeeds(aab, capsys):
    assert _run(["--package", PACKAGE, "--aab", str(aab)], env={}) == 0
    out = capsys.readouterr().out
    assert "not set up" in out and "draft GitHub release" in out


def test_with_require_a_missing_secret_is_an_error(aab, capsys):
    assert _run(["--package", PACKAGE, "--aab", str(aab), "--require"], env={}) == 1
    assert "::error::" in capsys.readouterr().out


def test_a_good_run_reports_the_version_code_and_writes_the_step_summary(keys, aab, tmp_path, capsys):
    summary = tmp_path / "summary.md"
    fake = FakeGoogle(keys)
    code = _run(["--package", PACKAGE, "--aab", str(aab), "--track", "production"], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys), "GITHUB_STEP_SUMMARY": str(summary)}, fake=fake)
    assert code == 0
    out = capsys.readouterr().out
    assert "version code 57 to the production track as a draft release" in out and "Roll out" in out
    assert "Roll out" in summary.read_text()
    assert json.loads(fake.calls[3][3])["releases"][0]["status"] == "draft"


def test_a_failed_run_exits_1_and_never_prints_the_key_or_the_token(keys, aab, capsys):
    fake = FakeGoogle(keys, fail={("PUT", "/tracks/internal"): [(403, "The caller does not have permission")]})
    env = {"PLAY_SERVICE_ACCOUNT_JSON": base64.b64encode(_key_file(keys).encode()).decode()}
    assert _run(["--package", PACKAGE, "--aab", str(aab), "--track", "internal"], env=env, fake=fake) == 1
    out = capsys.readouterr().out
    assert "::error::Google Play upload failed" in out
    body = keys[0].splitlines()[1]
    assert body not in out and TOKEN not in out and env["PLAY_SERVICE_ACCOUNT_JSON"] not in out


def test_the_default_track_is_closed_testing_not_internal(keys, aab, capsys):
    fake = FakeGoogle(keys)
    assert _run(["--package", PACKAGE, "--aab", str(aab)], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys)}, fake=fake) == 0
    assert "to the alpha track as a completed release" in capsys.readouterr().out
    assert [c for c in fake.calls if c[0] == "PUT"][0][1].endswith("/tracks/alpha")


# --- showing the tracks -----------------------------------------------------------------------------------------------------------------

ON_THE_STORE = {
    "internal": [{"versionCodes": ["18"], "status": "completed", "name": "Nuqati Driver 1.0.0 (run 18)"}],
    "alpha": [{"versionCodes": ["17"], "status": "completed", "name": "Nuqati Driver 1.0.0 (run 17)"}],
    "beta": [],
    "production": [{"versionCodes": ["12"], "status": "inProgress", "userFraction": 0.2, "name": "old"}],
    "Drivers beta 1": [{"versionCodes": ["16"], "status": "completed"}],
}


def test_showing_the_tracks_changes_nothing_and_says_what_is_where(keys, capsys, tmp_path):
    fake = FakeGoogle(keys, tracks=ON_THE_STORE)
    summary = tmp_path / "s.md"
    code = _run(["--package", PACKAGE, "--list-tracks"], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys), "GITHUB_STEP_SUMMARY": str(summary)}, fake=fake)
    assert code == 0
    out = capsys.readouterr().out
    assert "internal | Internal testing | 18 | completed" in out
    assert "alpha | Closed testing (default track) | 17 | completed" in out
    assert "beta | Open testing | - | no release" in out
    assert "production | Production | 12 | inProgress (20% of users)" in out
    assert "Drivers beta 1 | Closed testing track (yours) | 16 | completed" in out
    assert [m for m, _ in _paths(fake)] == ["POST", "POST", "GET", "DELETE"], "an edit is opened only to read, then deleted; no commit"
    assert fake.committed == [] and fake.tracks == ON_THE_STORE
    assert "| alpha |" in summary.read_text()


def test_showing_the_tracks_without_the_key_is_an_error_not_a_silent_skip(capsys):
    assert _run(["--package", PACKAGE, "--list-tracks"], env={}) == 1
    assert "::error::" in capsys.readouterr().out


def test_tracks_are_listed_in_a_stable_order_with_your_own_after_the_four():
    lines = play_upload.describe_tracks([{"track": "production", "releases": []}, {"track": "Zed", "releases": []},
                                         {"track": "alpha", "releases": []}, {"track": "internal", "releases": []}])
    assert [line.split(" | ")[0] for line in lines] == ["internal", "alpha", "production", "Zed"]


# --- promoting a tested build ---------------------------------------------------------------------------------------------------------

def test_a_closed_testing_build_is_promoted_to_production_as_a_draft_without_uploading(keys, capsys):
    fake = FakeGoogle(keys, tracks=ON_THE_STORE)
    code = _run(["--package", PACKAGE, "--promote-from", "alpha", "--track", "production"], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys)}, fake=fake)
    assert code == 0
    out = capsys.readouterr().out
    assert "Promoted" in out and "version code 17 from alpha to production as a draft release" in out and "Roll out" in out
    assert not any("/bundles" in p for _, p in _paths(fake)), "no bundle is uploaded: the same build moves"
    assert fake.tracks["production"] == [{"versionCodes": ["17"], "status": "draft", "name": "Nuqati Driver 1.0.0 (run 17)"}]
    assert len(fake.committed) == 1 and fake.deleted == []
    assert fake.tracks["alpha"] == ON_THE_STORE["alpha"], "the source track is left as it was"


def test_roll_out_now_makes_the_promoted_release_live(keys, capsys):
    fake = FakeGoogle(keys, tracks=ON_THE_STORE)
    code = _run(["--package", PACKAGE, "--promote-from", "alpha", "--track", "production", "--status", "completed"],
                env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys)}, fake=fake)
    assert code == 0
    assert fake.tracks["production"][0]["status"] == "completed"
    assert "as a completed release" in capsys.readouterr().out


def test_promoting_what_is_already_there_does_nothing(keys, capsys):
    store = dict(ON_THE_STORE, production=[{"versionCodes": ["17"], "status": "draft"}])
    fake = FakeGoogle(keys, tracks=store)
    assert _run(["--package", PACKAGE, "--promote-from", "alpha", "--track", "production"], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys)}, fake=fake) == 0
    assert "already on the production track" in capsys.readouterr().out
    assert fake.committed == [] and not any(m == "PUT" for m, _ in _paths(fake))


def test_promoting_into_an_empty_track_the_api_has_not_listed_works(keys):
    store = {"alpha": ON_THE_STORE["alpha"]}  # production does not exist yet: Google answers 404 for it
    fake = FakeGoogle(keys, tracks=store)
    codes, used, already = play_upload.promote(_play(keys, fake), PACKAGE, "alpha", "production", "draft")
    assert (codes, used, already) == ([17], "draft", False)


def test_a_draft_only_source_cannot_be_promoted(keys, capsys):
    store = {"alpha": [{"versionCodes": ["19"], "status": "draft"}], "production": []}
    fake = FakeGoogle(keys, tracks=store)
    assert _run(["--package", PACKAGE, "--promote-from", "alpha", "--track", "production"], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys)}, fake=fake) == 1
    assert "nothing to promote" in capsys.readouterr().out
    assert fake.committed == [] and len(fake.deleted) == 1 and store["production"] == []


def test_the_newest_live_release_is_the_one_promoted(keys):
    store = {"alpha": [{"versionCodes": ["15"], "status": "completed"}, {"versionCodes": ["17"], "status": "completed"},
                       {"versionCodes": ["20"], "status": "draft"}]}
    codes, _, _ = play_upload.promote(_play(keys, FakeGoogle(keys, tracks=store)), PACKAGE, "alpha", "production", "draft")
    assert codes == [17], "a draft is not live, and the higher live version code wins"


def test_a_refused_promotion_to_production_explains_the_plain_precondition_error(keys, capsys):
    # This is what Google really answered on 2026-12-03 for both a new upload and a promotion of a build that is live on closed testing.
    fake = FakeGoogle(keys, tracks=ON_THE_STORE, fail={("PUT", "/tracks/production"): [(400, "Precondition check failed.")]})
    assert _run(["--package", PACKAGE, "--promote-from", "alpha", "--track", "production"], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys)}, fake=fake) == 1
    out = capsys.readouterr().out
    assert "::error::Google Play promotion failed" in out and "Precondition check failed." in out
    assert "production access" in out and "12 testers" in out and "Create new release" in out and "alpha" in out
    assert fake.committed == [] and len(fake.deleted) == 1


def test_a_new_upload_that_production_refuses_says_the_same_and_where_the_bundle_is(keys, aab, capsys):
    fake = FakeGoogle(keys, fail={("PUT", "/tracks/production"): [(400, "Precondition check failed.")]})
    code = _run(["--package", PACKAGE, "--aab", str(aab), "--track", "production"], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys)}, fake=fake)
    assert code == 1
    out = capsys.readouterr().out
    assert "::error::Google Play upload failed" in out and "HTTP 400" in out
    assert "Apply for production access" in out and "draft GitHub release" in out
    assert fake.committed == [] and len(fake.deleted) == 1, "the edit is deleted: nothing changed in Play"


def test_the_status_word_google_adds_is_kept_next_to_its_message():
    body = json.dumps({"error": {"code": 400, "message": "Precondition check failed.", "status": "FAILED_PRECONDITION"}}).encode()
    assert play_upload._google_message(body) == "Precondition check failed. (FAILED_PRECONDITION)"
    assert play_upload._google_message(json.dumps({"error": {"status": "NOT_FOUND"}}).encode()) == "NOT_FOUND"
    assert play_upload._google_message(json.dumps({"error": {"message": "Track not found (NOT_FOUND)", "status": "NOT_FOUND"}}).encode()) == "Track not found (NOT_FOUND)"


def test_promoting_a_track_to_itself_or_without_a_bundle_flag_is_a_usage_error(keys, aab):
    fake = FakeGoogle(keys, tracks=ON_THE_STORE)
    with pytest.raises(play_upload.PlayError):
        play_upload.promote(_play(keys, fake), PACKAGE, "alpha", "alpha", "draft")
    with pytest.raises(SystemExit):
        _run(["--package", PACKAGE], env={"PLAY_SERVICE_ACCOUNT_JSON": _key_file(keys)}, fake=fake)  # no --aab, nothing to do
    with pytest.raises(SystemExit):
        _run(["--package", PACKAGE, "--list-tracks", "--promote-from", "alpha"], env={}, fake=fake)
    with pytest.raises(SystemExit):
        _run(["--package", PACKAGE, "--aab", str(aab), "--track", "../production"], env={}, fake=fake)
    assert fake.calls == []
