#!/usr/bin/env python3
"""Uploads a signed Android App Bundle (.aab) to Google Play and puts it on a track.

    PLAY_SERVICE_ACCOUNT_JSON=... python3 ops/android/play_upload.py --package sa.alriadah.nuqati.driver \
        --aab build/app/outputs/bundle/release/app-release.aab --track internal

Both Android release workflows call this after the signed bundle is built (and after it has been saved to the draft GitHub release, so
the bundle is not lost if Google refuses it).

Two more jobs, run by the "Google Play tracks" workflow, need no bundle:

    --list-tracks               show what is on every track (internal, alpha = closed testing, beta = open testing, production, and any
                                closed track you made yourself), without changing anything
    --promote-from alpha --track production
                                put the live release of one track on another, the same bundle and the same version code, like "Promote
                                release" in Play Console. Production gets a draft you roll out there, unless --status completed.

Track names: internal, alpha (the default CLOSED testing track), beta (open testing), production, or the name of a closed testing track you
created in Play Console. Google answers a name it does not know with a plain error and nothing changes.

Why a small script and not a third-party GitHub action: the service-account key can publish to the store, so the code that holds it is
code we can read in one screen, and it is tested here with a fake Google (backend/test_play_upload.py). It uses only the standard
library; the one thing the standard library cannot do, the RS256 signature of the sign-in token, is done by the `openssl` program that
every GitHub runner has.

The Publishing API works with an "edit": open one, upload the bundle into it, assign the bundle to a track in it, commit it. Nothing
reaches anybody until the commit; on any error the edit is deleted.

Inert until configured: with no PLAY_SERVICE_ACCOUNT_JSON the script says so and exits 0 (the signed bundle stays in the draft GitHub
release, which is how releases worked before). Pass --require to make that an error. The key is never printed, and neither is the
sign-in token.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

API = "https://androidpublisher.googleapis.com"
SCOPE = "https://www.googleapis.com/auth/androidpublisher"
DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"
TRACKS = ("internal", "alpha", "beta", "production")
# The four names above, or the name of a closed testing track made in Play Console (letters, digits, space, dot, dash, underscore).
TRACK_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,59}$")
# Google's own names for the release states of a track. The script only ever asks for these two.
STATUS_COMPLETED = "completed"
STATUS_DRAFT = "draft"


class PlayError(Exception):
    """Anything that stops the upload. The text is safe to print: it never contains the key or a token."""

    def __init__(self, message: str, status: "int | None" = None) -> None:
        super().__init__(message)
        self.status = status  # Google's HTTP status when the error came from an answer of Google, else None


@dataclass(frozen=True)
class Account:
    email: str
    private_key: str
    token_uri: str = DEFAULT_TOKEN_URI


def load_account(raw: str) -> Account:
    """The service-account key file as JSON text, or the same file as one line of base64."""
    text = (raw or "").strip()
    if not text:
        raise PlayError("the service-account key is empty")
    if not text.startswith("{"):
        try:
            text = base64.b64decode(text, validate=False).decode("utf-8").strip()
        except Exception:  # noqa: BLE001 - any decoding problem means "not what we expected"
            raise PlayError("the service-account key is neither JSON nor base64 of the JSON file") from None
    try:
        data = json.loads(text)
    except ValueError:
        raise PlayError("the service-account key is not valid JSON") from None
    if not isinstance(data, dict) or data.get("type") != "service_account":
        raise PlayError('the key file is not a service-account key (its "type" must be "service_account")')
    email, key = data.get("client_email"), data.get("private_key")
    if not isinstance(email, str) or "@" not in email or not isinstance(key, str) or "PRIVATE KEY" not in key:
        raise PlayError("the key file lacks client_email or private_key; download a fresh JSON key from Google Cloud")
    uri = data.get("token_uri")
    return Account(email=email, private_key=key, token_uri=uri if isinstance(uri, str) and uri.startswith("https://") else DEFAULT_TOKEN_URI)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def openssl_sign(private_key_pem: str, data: bytes) -> bytes:
    """RS256 (RSA PKCS#1 v1.5 over SHA-256) with the openssl program. The key goes to a private temporary file for the call only."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "key.pem")
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as handle:
            handle.write(private_key_pem)
        try:
            done = subprocess.run(["openssl", "dgst", "-sha256", "-sign", path], input=data, capture_output=True, check=False, timeout=30)
        except (OSError, subprocess.SubprocessError):
            raise PlayError("the openssl program could not be run") from None
    if done.returncode != 0 or not done.stdout:
        raise PlayError("openssl could not sign with the service-account key; the key in the secret is probably cut off or damaged")
    return done.stdout


def make_assertion(account: Account, now: int, sign: Callable[[str, bytes], bytes] = openssl_sign) -> str:
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = {"iss": account.email, "scope": SCOPE, "aud": account.token_uri, "iat": now, "exp": now + 3600}
    signing_input = header + "." + _b64url(json.dumps(claims, separators=(",", ":")).encode())
    return signing_input + "." + _b64url(sign(account.private_key, signing_input.encode("ascii")))


Transport = Callable[[str, str, dict, "bytes | None"], "tuple[int, bytes]"]


def urllib_transport(method: str, url: str, headers: dict, body: "bytes | None") -> "tuple[int, bytes]":
    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=600) as answer:  # a 40 MB bundle on a slow link needs minutes
            return answer.status, answer.read()
    except urllib.error.HTTPError as problem:
        return problem.code, problem.read()
    except (urllib.error.URLError, OSError, TimeoutError) as problem:
        raise PlayError(f"could not reach Google ({type(problem).__name__})") from None


def _google_message(body: bytes) -> str:
    try:
        data = json.loads(body.decode("utf-8", "replace"))
        error = data.get("error")
        if isinstance(error, dict):
            message, code = str(error.get("message") or ""), str(error.get("status") or "")
            return f"{message} ({code})" if message and code and code not in message else (message or code)
        if isinstance(error, str):
            return f"{error}: {data.get('error_description', '')}".strip(": ")
    except (ValueError, AttributeError):
        pass
    return body.decode("utf-8", "replace")[:300]


def hint(status: int, message: str) -> str:
    """One plain sentence on what to fix for the answers people meet most."""
    low = message.lower()
    if "has not been used in project" in low or "is disabled" in low:
        return "Enable the 'Google Play Android Developer API' in the Google Cloud project of the service account."
    if status in (401, 403) or "permission" in low:
        return ("The service account has no right to release this app. In Play Console > Users and permissions, invite the service account's "
                "e-mail address and give it access to this app with the permissions to release to testing tracks (and to production if you use it).")
    if "precondition" in low or "production access" in low:
        return ("Google refuses this release and does not say why. The upload itself is fine (a bundle that is live on closed testing is refused the "
                "same way). On production the usual cause is that this app may not go to production yet: a personal developer account made after "
                "13 November 2023 must first run a closed test with at least 12 testers opted in for 14 days in a row, then press 'Apply for "
                "production access' on the Play Console Dashboard. The other causes are an unfinished app setup (store listing, content "
                "declarations, countries). In Play Console open Release > Production > Create new release: it names exactly what is missing. "
                "Until then release to alpha (closed testing); the signed bundle is also in the draft GitHub release.")
    if "track" in low and ("not found" in low or "does not exist" in low or "invalid" in low or "unknown" in low) and "package" not in low:
        return ("This app has no track with that name. Run the 'Google Play tracks' workflow with action 'show' to see the track names "
                "(the default closed testing track is called alpha; a closed track you made yourself has the name you gave it).")
    if status == 404 or "package not found" in low or "applicationnotfound" in low:
        return ("Google does not know this package name for this account. Check the package name, and make sure one bundle was uploaded by hand "
                "in Play Console first (the API cannot make the first upload of a new app).")
    if "versioncode" in low and ("already" in low or "conflict" in low or "used" in low):
        return "This version code was already uploaded. Run the release again from the Actions page so the number goes up."
    if "signature" in low or "signed with" in low or "certificate" in low:
        return "The bundle is signed with a different key than the one Google Play expects for this app (the upload key)."
    return ""


class Play:
    def __init__(self, account: Account, transport: Transport = urllib_transport, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep, sign: Callable[[str, bytes], bytes] = openssl_sign) -> None:
        self.account, self.transport, self.clock, self.sleep, self.sign = account, transport, clock, sleep, sign
        self._token: "str | None" = None

    def token(self) -> str:
        if self._token:
            return self._token
        assertion = make_assertion(self.account, int(self.clock()), self.sign)
        form = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}).encode()
        status, body = self.transport("POST", self.account.token_uri, {"Content-Type": "application/x-www-form-urlencoded"}, form)
        if status != 200:
            message = _google_message(body)
            raise PlayError(f"Google refused the service-account sign-in (HTTP {status}): {message}. Check that the secret holds the complete, current JSON key.")
        token = json.loads(body.decode("utf-8")).get("access_token")
        if not isinstance(token, str) or not token:
            raise PlayError("Google's sign-in answer had no access token")
        self._token = token
        return token

    def call(self, method: str, path: str, payload: "dict | None" = None, raw: "bytes | None" = None) -> dict:
        headers = {"Authorization": "Bearer " + self.token(), "Accept": "application/json"}
        if raw is not None:
            headers["Content-Type"] = "application/octet-stream"
            body = raw
        elif payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode()
        else:
            body = b"" if method in ("POST", "PUT") else None
        for attempt in (1, 2):
            status, answer = self.transport(method, API + path, headers, body)
            if status in (429, 500, 502, 503, 504) and attempt == 1:
                self.sleep(5)
                continue
            break
        if status >= 400:
            message = _google_message(answer)
            extra = hint(status, message)
            raise PlayError(f"Google Play answered HTTP {status} to {method} {path.split('?')[0]}: {message}" + (f"\n  -> {extra}" if extra else ""), status=status)
        if not answer:
            return {}
        try:
            return json.loads(answer.decode("utf-8"))
        except ValueError:
            raise PlayError(f"Google Play sent an answer that is not JSON for {method} {path.split('?')[0]}") from None


def check_track(track: str) -> str:
    if not isinstance(track, str) or not TRACK_NAME.match(track):
        raise PlayError(f"{track!r} is not a track name; use internal, alpha (closed testing), beta (open testing), production, "
                        "or the name of a closed testing track you made (letters, digits, spaces, dots, dashes)")
    return track


def _track_argument(value: str) -> str:
    try:
        return check_track(value)
    except PlayError as problem:
        raise argparse.ArgumentTypeError(str(problem)) from None


def _track_path(base: str, track: str) -> str:
    return f"{base}/tracks/{urllib.parse.quote(track, safe='')}"


def _attempt(play: Play, package: str, bundle: bytes, track: str, status: str, name: str) -> int:
    edit = play.call("POST", f"/androidpublisher/v3/applications/{package}/edits", {})
    edit_id = edit.get("id")
    if not edit_id:
        raise PlayError("Google Play opened no edit")
    base = f"/androidpublisher/v3/applications/{package}/edits/{edit_id}"
    try:
        uploaded = play.call("POST", f"/upload/androidpublisher/v3/applications/{package}/edits/{edit_id}/bundles?uploadType=media", raw=bundle)
        code = uploaded.get("versionCode")
        if code is None:
            raise PlayError("Google Play did not report a version code for the uploaded bundle")
        release = {"versionCodes": [str(code)], "status": status}
        if name:
            release["name"] = name
        play.call("PUT", _track_path(base, track), {"track": track, "releases": [release]})
        play.call("POST", f"{base}:commit")
        return int(code)
    except PlayError:
        try:  # an edit nobody commits is harmless, but tidy up so a retry starts clean
            play.call("DELETE", base)
        except PlayError:
            pass
        raise


def publish(play: Play, package: str, aab_path: str, track: str, status: str, name: str = "") -> "tuple[int, str]":
    """Returns (version code, status it was released with). Falls back to a draft when Google says the app itself is still a draft."""
    check_track(track)
    try:
        with open(aab_path, "rb") as handle:
            bundle = handle.read()
    except OSError:
        raise PlayError(f"the bundle {aab_path} cannot be read") from None
    if len(bundle) < 1024 or bundle[:2] != b"PK":
        raise PlayError(f"{aab_path} is not an Android App Bundle (it must be a ZIP file of more than 1 KB)")
    try:
        return _attempt(play, package, bundle, track, status, name), status
    except PlayError as problem:
        if status != STATUS_DRAFT and "draft app" in str(problem).lower():
            print("The app is still a draft in Play Console, so Google only accepts draft releases; uploading it as a draft.")
            return _attempt(play, package, bundle, track, STATUS_DRAFT, name), STATUS_DRAFT
        raise


def _open_edit(play: Play, package: str) -> str:
    edit = play.call("POST", f"/androidpublisher/v3/applications/{package}/edits", {})
    edit_id = edit.get("id")
    if not edit_id:
        raise PlayError("Google Play opened no edit")
    return f"/androidpublisher/v3/applications/{package}/edits/{edit_id}"


def _drop_edit(play: Play, base: str) -> None:
    try:  # an edit nobody commits is harmless, but tidy up
        play.call("DELETE", base)
    except PlayError:
        pass


def list_tracks(play: Play, package: str) -> "list[dict]":
    """Every track of the app with its releases. Opens an edit only to read, and deletes it again: nothing changes."""
    base = _open_edit(play, package)
    try:
        answer = play.call("GET", f"{base}/tracks")
    finally:
        _drop_edit(play, base)
    tracks = answer.get("tracks")
    return [t for t in tracks if isinstance(t, dict)] if isinstance(tracks, list) else []


TRACK_MEANING = {"internal": "Internal testing", "alpha": "Closed testing (default track)", "beta": "Open testing", "production": "Production"}


def describe_tracks(tracks: "list[dict]") -> "list[str]":
    """One line per release: 'internal | Internal testing | 18 | completed | name'. A track with no release says so."""
    lines = []
    for track in sorted(tracks, key=lambda t: (list(TRACKS).index(t.get("track")) if t.get("track") in TRACKS else 99, str(t.get("track")))):
        name = str(track.get("track", "?"))
        meaning = TRACK_MEANING.get(name, "Closed testing track (yours)" if ":" not in name else "Other")
        releases = track.get("releases") or []
        if not releases:
            lines.append(f"{name} | {meaning} | - | no release | ")
        for release in releases:
            codes = ", ".join(str(c) for c in release.get("versionCodes", [])) or "-"
            fraction = release.get("userFraction")
            status = str(release.get("status", "?")) + (f" ({round(float(fraction) * 100)}% of users)" if isinstance(fraction, (int, float)) else "")
            lines.append(f"{name} | {meaning} | {codes} | {status} | {release.get('name', '')}")
    return lines


def _live_release(track: dict) -> "dict | None":
    """The newest release of a track that testers or users can already install (completed, or a staged rollout in progress)."""
    live = [r for r in (track.get("releases") or []) if r.get("status") in (STATUS_COMPLETED, "inProgress") and r.get("versionCodes")]
    if not live:
        return None
    return max(live, key=lambda r: max(int(c) for c in r["versionCodes"]))


def promote(play: Play, package: str, source: str, target: str, status: str) -> "tuple[list[int], str, bool]":
    """Puts the live release of `source` on `target` without uploading anything: (version codes, status used, already_there)."""
    check_track(source)
    check_track(target)
    if source == target:
        raise PlayError("the source and the target track are the same")
    base = _open_edit(play, package)
    try:
        origin = play.call("GET", _track_path(base, source))
        release = _live_release(origin)
        if release is None:
            raise PlayError(f"nothing to promote: the {source} track has no live release (a draft there must be rolled out first). "
                            "Run the 'Google Play tracks' workflow with action 'show' to see what is on each track.")
        codes = sorted(int(c) for c in release["versionCodes"])
        try:
            there = play.call("GET", _track_path(base, target))
        except PlayError as problem:
            if problem.status != 404:
                raise
            there = {}
        for existing in there.get("releases") or []:
            if sorted(int(c) for c in existing.get("versionCodes", [])) == codes and existing.get("status") in (STATUS_COMPLETED, "inProgress", STATUS_DRAFT):
                return codes, str(existing.get("status")), True
        promoted = {"versionCodes": [str(c) for c in codes], "status": status}
        for field in ("name", "releaseNotes"):
            if release.get(field):
                promoted[field] = release[field]
        play.call("PUT", _track_path(base, target), {"track": target, "releases": [promoted]})
        play.call("POST", f"{base}:commit")
        return codes, status, False
    except PlayError:
        _drop_edit(play, base)
        raise


def default_status(track: str) -> str:
    # Production reaches every driver: a person presses "Roll out" in Play Console after looking at the release.
    return STATUS_DRAFT if track == "production" else STATUS_COMPLETED


def _summary(env: dict, text: str) -> None:
    path = env.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text)


ROLL_OUT = "It is a draft: open Play Console > Release > Production, check it and press **Roll out**."


def main(argv: "list[str] | None" = None, env: "dict | None" = None, play_factory: "Callable[[Account], Play] | None" = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--package", required=True, help="the application id, for example sa.alriadah.nuqati.driver")
    parser.add_argument("--aab", help="the signed bundle (needed to upload; not needed for --list-tracks or --promote-from)")
    parser.add_argument("--track", default="alpha", type=_track_argument,
                        help="the track to upload to or promote to: internal, alpha (closed testing, the default), beta (open testing), "
                             "production, or the name of a closed testing track you made")
    parser.add_argument("--status", choices=(STATUS_COMPLETED, STATUS_DRAFT), help="default: draft for production, completed for the others")
    parser.add_argument("--name", default="", help="the release name shown in Play Console")
    parser.add_argument("--list-tracks", action="store_true", help="only show what is on every track; changes nothing")
    parser.add_argument("--promote-from", metavar="TRACK", type=_track_argument,
                        help="put the live release of this track on --track instead of uploading a bundle, for example --promote-from alpha --track production")
    parser.add_argument("--require", action="store_true", help="fail, instead of skipping, when no service-account key is set")
    args = parser.parse_args(argv)
    env = os.environ if env is None else env
    if args.list_tracks and args.promote_from:
        parser.error("use either --list-tracks or --promote-from, not both")
    if not args.list_tracks and not args.promote_from and not args.aab:
        parser.error("--aab is required to upload a bundle")

    raw = env.get("PLAY_SERVICE_ACCOUNT_JSON", "")
    if not raw.strip():
        message = ("Google Play upload is not set up (no PLAY_SERVICE_ACCOUNT_JSON secret): the signed bundle stays in the draft GitHub release. "
                   "See docs/OPERATIONS.md section 15.")
        if args.require or args.list_tracks or args.promote_from:  # reading or promoting is useless without the key, so say so loudly
            print(f"::error::{message}")
            return 1
        print(f"::notice::{message}")
        return 0
    try:
        account = load_account(raw)
        play = play_factory(account) if play_factory else Play(account)
        if args.list_tracks:
            lines = describe_tracks(list_tracks(play, args.package))
            print(f"Tracks of {args.package}:")
            print("\n".join(lines) if lines else "(Google Play lists no track yet)")
            _summary(env, f"### Google Play tracks of {args.package}\n\n| Track | Kind | Version code | Status | Release name |\n|---|---|---|---|---|\n"
                     + "".join("| " + " | ".join(part.strip() or " " for part in line.split(" | ")) + " |\n" for line in lines))
            return 0
        if args.promote_from:
            status = args.status or default_status(args.track)
            codes, used, already = promote(play, args.package, args.promote_from, args.track, status)
            versions = ", ".join(str(c) for c in codes)
            if already:
                line = f"Version code {versions} is already on the {args.track} track ({used}); nothing to do."
            else:
                line = f"Promoted {args.package} version code {versions} from {args.promote_from} to {args.track} as a {used} release."
            print(line)
            if used == STATUS_DRAFT and not already:
                print(ROLL_OUT.replace("**", "") if args.track == "production" else "It is a draft: open Play Console, check it and press Roll out.")
            _summary(env, f"### Google Play\n{line}\n" + (ROLL_OUT + "\n" if used == STATUS_DRAFT and not already and args.track == "production" else ""))
            return 0
        status = args.status or default_status(args.track)
        code, used = publish(play, args.package, args.aab, args.track, status, args.name)
    except PlayError as problem:
        what = "listing the tracks" if args.list_tracks else "promotion" if args.promote_from else "upload"
        print(f"::error::Google Play {what} failed: {problem}")
        return 1
    line = f"Uploaded {args.package} version code {code} to the {args.track} track as a {used} release."
    print(line)
    if used == STATUS_DRAFT:
        print("It is a draft: open Play Console > Release > this track, check it and press Roll out.")
    _summary(env, f"### Google Play\n{line}\n" + ("It is a draft: open Play Console, check the release and press **Roll out**.\n" if used == STATUS_DRAFT else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
