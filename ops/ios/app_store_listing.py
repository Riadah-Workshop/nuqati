#!/usr/bin/env python3
"""Fills in the App Store listing of a Nuqati app from the files in ops/ios/store_listing/<app>/, through the App Store Connect API.

What it sends (action "apply"):
  * App information: category, and for each language the subtitle and the privacy policy address (the name too, for a language that
    is new on the listing; the name you typed when you made the app record is left alone).
  * The version being prepared: version number, copyright line, "release by hand after approval", and for each language the
    description, keywords, promotional text and support address.
  * App Review information: contact person, demo account and the notes for the reviewer.
  * The newest processed TestFlight build is chosen as the build to review.

What it never does, because Apple offers no API for it or because a person must decide: the App Privacy answers, the age rating
answers, price and countries, screenshots, and pressing "Add for Review". docs/STORE-LISTING.md section 8 lists those steps.

Action "check" (the default) only reads: it prints what is on the listing now and what "apply" would change.

Usage: app_store_listing.py KEY_FILE KEY_ID ISSUER_ID [--app driver] [--action check|apply] [--version auto|1.0.0] [--bundle-id ID]
The contact and the demo account come from the environment, never from the repository (it is public):
  APP_REVIEW_CONTACT        "First Last, +9665XXXXXXXX, name@example.com"
  APP_REVIEW_DEMO_USER      the demo driver's Iqama / ID number
  APP_REVIEW_DEMO_PASSWORD  its password
  APP_STORE_COPYRIGHT, APP_STORE_SUPPORT_URL  optional, replace the values in listing.json
It never prints the demo password or the phone number. Standard library only, plus the `openssl` command to sign the token.

NOT VERIFIED AGAINST APPLE: the calls follow Apple's documentation and are tested against a stand-in (backend/test_app_store_listing.py).
The first real run is the first proof; run "check" first, it changes nothing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from revoke_ci_certificates import token as make_token  # noqa: E402  (the same ES256 token the TestFlight run uses)

API = "https://api.appstoreconnect.apple.com"
LISTINGS = Path(__file__).resolve().parent / "store_listing"
LIMITS = {"name": 30, "subtitle": 30, "keywords": 100, "promotional_text": 170, "description": 4000}
NOTES_LIMIT_BYTES = 4000
# A version in one of these states can still be edited. Anything else is with Apple or already on the store.
EDITABLE = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "INVALID_BINARY"}
RELEASE_TYPES = {"MANUAL", "AFTER_APPROVAL"}

Transport = Callable[[str, str, dict, "bytes | None"], "tuple[int, bytes]"]


class ListingError(Exception):
    """A sentence for the person who runs the workflow."""


def urllib_transport(method: str, url: str, headers: dict, body: "bytes | None") -> "tuple[int, bytes]":
    call = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(call, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def apple_message(body: bytes) -> str:
    """What Apple said, shortened. Apple's errors are {"errors": [{"title", "detail", "source"}]}."""
    try:
        errors = json.loads(body.decode("utf-8")).get("errors") or []
        parts = []
        for item in errors[:4]:
            where = ((item.get("source") or {}).get("pointer") or "").rsplit("/", 1)[-1]
            parts.append(" ".join(x for x in (item.get("title") or "", item.get("detail") or "", f"[{where}]" if where else "") if x))
        if parts:
            return " | ".join(parts)[:600]
    except (ValueError, AttributeError, UnicodeDecodeError):
        pass
    return body.decode("utf-8", "replace")[:300]


def hint(status: int, message: str) -> str:
    low = message.lower()
    if status == 401:
        return "Apple did not accept the API key. Check the secrets APPSTORE_KEY_ID, APPSTORE_ISSUER_ID and APPSTORE_API_KEY_P8."
    if status == 403:
        return ("The API key may not change this. In App Store Connect > Users and Access > Integrations the key needs the role Admin "
                "or App Manager, and the Account Holder must have accepted the newest agreements (the Business page says so).")
    if "name" in low and ("already" in low or "taken" in low or "in use" in low):
        return "That app name is used by another app on the App Store. Change the name in the listing folder, for example 'Nuqati Fleet Driver'."
    if "state" in low or "not editable" in low or "cannot be edited" in low:
        return "The version is with Apple or already released. Wait for the review, or remove it from review, then run again."
    return ""


class Apple:
    def __init__(self, bearer: str, transport: Transport = urllib_transport) -> None:
        self.bearer, self.transport = bearer, transport

    def call(self, method: str, path: str, body: "dict | None" = None, missing_ok: bool = False) -> "dict | None":
        url = path if path.startswith("https://") else API + path
        headers = {"Authorization": f"Bearer {self.bearer}", "Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        status, answer = self.transport(method, url, headers, data)
        if status == 404 and missing_ok:
            return None
        if status >= 400:
            message = apple_message(answer)
            extra = hint(status, message)
            raise ListingError(f"Apple refused {method} {urllib.parse.urlsplit(url).path} (HTTP {status}): {message}" + (f" {extra}" if extra else ""))
        return json.loads(answer.decode("utf-8")) if answer else {}

    def get(self, path: str, missing_ok: bool = False) -> "dict | None":
        return self.call("GET", path, missing_ok=missing_ok)

    def items(self, path: str) -> list:
        return (self.get(path) or {}).get("data") or []


# ---------------------------------------------------------------- the listing folder

def read_listing(app: str, root: Path = LISTINGS) -> dict:
    folder = root / app
    if not (folder / "listing.json").is_file():
        raise ListingError(f"There is no listing for '{app}' (expected {folder}/listing.json).")
    listing = json.loads((folder / "listing.json").read_text(encoding="utf-8"))
    listing["texts"] = {}
    for locale in listing["locales"]:
        texts = {}
        for field in LIMITS:
            file = folder / locale / f"{field}.txt"
            if not file.is_file():
                raise ListingError(f"The listing misses {file.relative_to(root)}.")
            texts[field] = file.read_text(encoding="utf-8").strip()
        listing["texts"][locale] = texts
    notes = folder / "review_notes.txt"
    listing["review_notes"] = notes.read_text(encoding="utf-8").strip() if notes.is_file() else ""
    return listing


def problems(listing: dict) -> list:
    """Every reason Apple would refuse the texts, found before anything is sent."""
    found = []
    for locale, texts in listing["texts"].items():
        for field, limit in LIMITS.items():
            value = texts[field]
            if not value:
                found.append(f"{locale}/{field} is empty")
            # Apple counts the keywords in bytes, the other fields in characters; bytes is the stricter reading for keywords.
            size = len(value.encode("utf-8")) if field == "keywords" else len(value)
            if size > limit:
                found.append(f"{locale}/{field} is {size} long; Apple allows {limit}")
            if field != "description" and "\n" in value:
                found.append(f"{locale}/{field} must be one line")
        if re.search(r"android|google", texts["description"] + texts["promotional_text"] + texts["keywords"], re.IGNORECASE):
            found.append(f"{locale}: the texts name another platform (Android / Google); App Review refuses that (guideline 2.3.10)")
    for key in ("privacy_policy_url", "support_url"):
        for locale in listing["locales"]:
            if not str((listing.get(key) or {}).get(locale, "")).startswith("https://"):
                found.append(f"listing.json {key} has no https address for {locale}")
    if len(listing["review_notes"].encode("utf-8")) > NOTES_LIMIT_BYTES:
        found.append(f"review_notes.txt is longer than {NOTES_LIMIT_BYTES} bytes")
    if listing.get("release_type") not in RELEASE_TYPES:
        found.append("listing.json release_type must be MANUAL or AFTER_APPROVAL")
    if "[TO FILL" in json.dumps(listing, ensure_ascii=False):
        found.append("a [TO FILL] placeholder is still in the listing")
    return found


def review_contact(environ: dict) -> "tuple[dict | None, list]":
    """The contact and demo account for App Review, from the environment. Returns (attributes or None, what is missing)."""
    missing = []
    contact = (environ.get("APP_REVIEW_CONTACT") or "").strip()
    user = (environ.get("APP_REVIEW_DEMO_USER") or "").strip()
    password = environ.get("APP_REVIEW_DEMO_PASSWORD") or ""
    parts = [p.strip() for p in contact.split(",")]
    first = last = phone = email = ""
    if len(parts) == 3 and all(parts):
        name, phone, email = parts
        first, _, last = name.partition(" ")
        if not last.strip():
            missing.append("APP_REVIEW_CONTACT needs a first and a last name")
        if not re.fullmatch(r"\+[0-9][0-9 ()-]{6,20}", phone):
            missing.append("APP_REVIEW_CONTACT: the phone must start with + and the country code, for example +9665XXXXXXXX")
        if not re.fullmatch(r"[^@\s,]+@[^@\s,]+\.[^@\s,]+", email):
            missing.append("APP_REVIEW_CONTACT: the e-mail address does not look like one")
    else:
        missing.append("the secret APP_REVIEW_CONTACT (one line: First Last, +9665XXXXXXXX, name@example.com)")
    if not user:
        missing.append("the secret APP_REVIEW_DEMO_USER (the demo driver's Iqama / ID number)")
    if not password.strip():
        missing.append("the secret APP_REVIEW_DEMO_PASSWORD (the demo driver's final password, not a temporary one)")
    if missing:
        return None, missing
    return {"contactFirstName": first, "contactLastName": last.strip(), "contactPhone": phone, "contactEmail": email,
            "demoAccountName": user, "demoAccountPassword": password, "demoAccountRequired": True}, []


# ---------------------------------------------------------------- the work

def _state(item: dict) -> str:
    attributes = item.get("attributes") or {}
    return attributes.get("appVersionState") or attributes.get("appStoreState") or attributes.get("state") or ""


def _match_locale(existing: list, locale: str) -> "dict | None":
    """The localization for a listing language: the exact locale, else another of the same language (en-GB for en-US)."""
    language = locale.split("-")[0]
    exact = [x for x in existing if (x.get("attributes") or {}).get("locale") == locale]
    same = [x for x in existing if str((x.get("attributes") or {}).get("locale", "")).split("-")[0] == language]
    return (exact or same or [None])[0]


def _changes(current: dict, wanted: dict) -> dict:
    return {key: value for key, value in wanted.items() if (current.get(key) or "") != value}


class Run:
    def __init__(self, apple: Apple, listing: dict, apply: bool, out: Callable[[str], None] = print) -> None:
        self.apple, self.listing, self.apply, self.out = apple, listing, apply, out
        self.changed = 0
        self.left = []          # what a person still has to do

    def say(self, text: str) -> None:
        self.out(text)

    def write(self, method: str, path: str, body: dict, what: str) -> "dict | None":
        """One change. `what` names the fields only, never their values (the demo password and the phone are among them)."""
        if not self.apply:
            self.say(f"  would change: {what}")
            self.changed += 1
            return None
        answer = self.apple.call(method, path, body)
        self.say(f"  changed: {what}")
        self.changed += 1
        return answer

    # -- app
    def app(self, bundle_id: str) -> dict:
        found = [a for a in self.apple.items("/v1/apps?filter[bundleId]=" + urllib.parse.quote(bundle_id) + "&limit=20")
                 if (a.get("attributes") or {}).get("bundleId") == bundle_id]
        if not found:
            raise ListingError(f"App Store Connect has no app with the bundle id {bundle_id}. Create the app record first "
                               "(docs/IOS.md section 2, step 2), or check that the API key belongs to the same team.")
        attributes = found[0]["attributes"]
        self.say(f"App: {attributes.get('name')} ({bundle_id}), primary language {attributes.get('primaryLocale')}")
        return found[0]

    # -- app information
    def app_info(self, app_id: str) -> None:
        infos = self.apple.items(f"/v1/apps/{app_id}/appInfos?limit=10")
        if not infos:
            raise ListingError("The app has no App Information record yet; open the app once in App Store Connect and run again.")
        editable = [i for i in infos if _state(i) in EDITABLE] or ([infos[0]] if len(infos) == 1 else [])
        if not editable:
            self.left.append("App Information (subtitle, category, privacy address) could not be changed: no version is being prepared.")
            return
        info = editable[0]
        self.say("App information:")
        wanted = {"primaryCategory": self.listing["primary_category"], "secondaryCategory": self.listing.get("secondary_category") or None}
        relationships = {}
        for key, value in wanted.items():
            now = ((self.apple.get(f"/v1/appInfos/{info['id']}/{key}", missing_ok=True) or {}).get("data") or {}).get("id")
            if value and now != value:
                relationships[key] = {"data": {"type": "appCategories", "id": value}}
        if relationships:
            self.write("PATCH", f"/v1/appInfos/{info['id']}", {"data": {"type": "appInfos", "id": info["id"], "relationships": relationships}},
                       "category " + " / ".join(v["data"]["id"] for v in relationships.values()))
        else:
            self.say("  category: already as in the listing")
        existing = self.apple.items(f"/v1/appInfos/{info['id']}/appInfoLocalizations?limit=200")
        for locale in self.listing["locales"]:
            texts = self.listing["texts"][locale]
            wanted = {"subtitle": texts["subtitle"], "privacyPolicyUrl": self.listing["privacy_policy_url"][locale]}
            match = _match_locale(existing, locale)
            if match:
                current = match.get("attributes") or {}
                if not current.get("name"):
                    wanted["name"] = texts["name"]
                elif current["name"] != texts["name"]:
                    self.say(f"  {current.get('locale')}: the name stays \"{current['name']}\" (the listing folder says \"{texts['name']}\"; "
                             "change it in App Store Connect if you want the other)")
                change = _changes(current, wanted)
                if change:
                    self.write("PATCH", f"/v1/appInfoLocalizations/{match['id']}",
                               {"data": {"type": "appInfoLocalizations", "id": match["id"], "attributes": change}},
                               f"{current.get('locale')}: " + ", ".join(sorted(change)))
                else:
                    self.say(f"  {current.get('locale')}: already as in the listing")
            else:
                wanted.update({"locale": locale, "name": texts["name"]})
                self.write("POST", "/v1/appInfoLocalizations",
                           {"data": {"type": "appInfoLocalizations", "attributes": wanted,
                                     "relationships": {"appInfo": {"data": {"type": "appInfos", "id": info["id"]}}}}},
                           f"{locale}: new language (name, subtitle, privacy address)")

    # -- build
    def newest_build(self, app_id: str) -> "tuple[dict | None, str]":
        answer = self.apple.get(f"/v1/builds?filter[app]={app_id}&filter[expired]=false&filter[processingState]=VALID"
                                "&sort=-uploadedDate&limit=1&include=preReleaseVersion") or {}
        builds = answer.get("data") or []
        if not builds:
            return None, ""
        marketing = ""
        for item in answer.get("included") or []:
            if item.get("type") == "preReleaseVersions":
                marketing = (item.get("attributes") or {}).get("version") or ""
        return builds[0], marketing

    # -- version
    def version(self, app_id: str, wanted_version: str, build_version: str) -> "dict | None":
        number = build_version if wanted_version == "auto" else wanted_version
        if not number:
            raise ListingError("No processed TestFlight build was found, so the version number is unknown. Run 'Release Nuqati iOS to "
                               "TestFlight' first, or give the version (for example 1.0.0).")
        versions = self.apple.items(f"/v1/apps/{app_id}/appStoreVersions?filter[platform]=IOS&limit=50")
        same = [v for v in versions if (v.get("attributes") or {}).get("versionString") == number]
        open_ones = [v for v in versions if _state(v) in EDITABLE]
        self.say(f"Version {number}:")
        attributes = {"copyright": self.listing["copyright"], "releaseType": self.listing["release_type"]}
        if same and _state(same[0]) not in EDITABLE:
            raise ListingError(f"Version {number} is in the state {_state(same[0])}: it is with Apple or already on the App Store and cannot "
                               "be changed. For an update, upload a build with a higher version and run again.")
        if same:
            version = same[0]
        elif open_ones:
            version = open_ones[0]
            attributes["versionString"] = number
            self.say(f"  the version being prepared is {(version.get('attributes') or {}).get('versionString')}; it becomes {number}")
        else:
            created = self.write("POST", "/v1/appStoreVersions",
                                 {"data": {"type": "appStoreVersions", "attributes": {"platform": "IOS", "versionString": number, **attributes},
                                           "relationships": {"app": {"data": {"type": "apps", "id": app_id}}}}},
                                 f"new version {number}")
            if created is None:
                self.say("  (the texts, the review information and the build follow once the version exists)")
                return None
            return created["data"]
        change = _changes(version.get("attributes") or {}, attributes)
        if change:
            self.write("PATCH", f"/v1/appStoreVersions/{version['id']}",
                       {"data": {"type": "appStoreVersions", "id": version["id"], "attributes": change}}, ", ".join(sorted(change)))
        return version

    def version_texts(self, version_id: str) -> None:
        existing = self.apple.items(f"/v1/appStoreVersions/{version_id}/appStoreVersionLocalizations?limit=200")
        for locale in self.listing["locales"]:
            texts = self.listing["texts"][locale]
            wanted = {"description": texts["description"], "keywords": texts["keywords"], "promotionalText": texts["promotional_text"],
                      "supportUrl": self.listing["support_url"][locale]}
            if self.listing.get("marketing_url"):
                wanted["marketingUrl"] = self.listing["marketing_url"]
            match = _match_locale(existing, locale)
            if match:
                change = _changes(match.get("attributes") or {}, wanted)
                shown = (match.get("attributes") or {}).get("locale")
                if change:
                    self.write("PATCH", f"/v1/appStoreVersionLocalizations/{match['id']}",
                               {"data": {"type": "appStoreVersionLocalizations", "id": match["id"], "attributes": change}},
                               f"{shown}: " + ", ".join(sorted(change)))
                else:
                    self.say(f"  {shown}: texts already as in the listing")
            else:
                self.write("POST", "/v1/appStoreVersionLocalizations",
                           {"data": {"type": "appStoreVersionLocalizations", "attributes": {"locale": locale, **wanted},
                                     "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": version_id}}}}},
                           f"{locale}: new language (description, keywords, promotional text, support address)")

    def review(self, version_id: str, contact: "dict | None", missing: list) -> None:
        self.say("App Review information:")
        answer = self.apple.get(f"/v1/appStoreVersions/{version_id}/appStoreReviewDetail", missing_ok=True) or {}
        detail = answer.get("data")
        wanted = {"notes": self.listing["review_notes"]}
        if contact:
            wanted.update(contact)
        else:
            self.left.append("App Review contact and demo account were NOT sent. Missing: " + "; ".join(missing) + ".")
            self.say("  contact and demo account: not sent (see the end of this report)")
        if detail:
            current = detail.get("attributes") or {}
            change = _changes(current, wanted)
            if "demoAccountPassword" in wanted:            # Apple does not always send the password back; send it every time
                change["demoAccountPassword"] = wanted["demoAccountPassword"]
            if "demoAccountRequired" in wanted and current.get("demoAccountRequired") is not True:
                change["demoAccountRequired"] = True
            if change:
                self.write("PATCH", f"/v1/appStoreReviewDetails/{detail['id']}",
                           {"data": {"type": "appStoreReviewDetails", "id": detail["id"], "attributes": change}}, ", ".join(sorted(change)))
        else:
            self.write("POST", "/v1/appStoreReviewDetails",
                       {"data": {"type": "appStoreReviewDetails", "attributes": wanted,
                                 "relationships": {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": version_id}}}}},
                       ", ".join(sorted(wanted)))

    def attach(self, version_id: str, build: "dict | None") -> None:
        if not build:
            self.left.append("No processed TestFlight build to choose. Run 'Release Nuqati iOS to TestFlight', wait for Apple to process it, run again.")
            return
        number = (build.get("attributes") or {}).get("version")
        current = (self.apple.get(f"/v1/appStoreVersions/{version_id}/relationships/build", missing_ok=True) or {}).get("data") or {}
        if current.get("id") == build["id"]:
            self.say(f"Build {number}: already chosen")
            return
        self.say("Build:")
        self.write("PATCH", f"/v1/appStoreVersions/{version_id}/relationships/build", {"data": {"type": "builds", "id": build["id"]}},
                   f"build {number} chosen for review")

    def all(self, bundle_id: str, wanted_version: str, environ: dict) -> None:
        app = self.app(bundle_id)
        self.app_info(app["id"])
        build, build_version = self.newest_build(app["id"])
        if build:
            self.say(f"Newest processed build: {build_version} ({(build.get('attributes') or {}).get('version')})")
        version = self.version(app["id"], wanted_version, build_version)
        contact, missing = review_contact(environ)
        if version:
            self.version_texts(version["id"])
            self.review(version["id"], contact, missing)
            self.attach(version["id"], build)
        elif missing:
            self.left.append("App Review contact and demo account are missing: " + "; ".join(missing) + ".")


BY_HAND = [
    "App Privacy: answer as in docs/STORE-LISTING.md section 4.1 and press Publish (Apple has no API for it).",
    "Age rating: answer as in docs/STORE-LISTING.md section 6.1 (Shared Location: Yes; everything else None / No).",
    "Pricing and Availability: price Free; choose the countries.",
    "Screenshots: iPhone 6.9-inch (1320 x 2868) or 6.5-inch, at least one per language, taken with the demo company.",
    "Then press 'Add for Review' and 'Submit to App Review' on the version page.",
]


def main(argv: list, environ: "dict | None" = None, transport: Transport = urllib_transport, out: Callable[[str], None] = print) -> int:
    environ = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(description="Fill in the App Store listing of a Nuqati app.")
    parser.add_argument("key_file")
    parser.add_argument("key_id")
    parser.add_argument("issuer_id")
    parser.add_argument("--app", default="driver")
    parser.add_argument("--action", choices=["check", "apply"], default="check")
    parser.add_argument("--version", default="auto")
    parser.add_argument("--bundle-id", default="")
    options = parser.parse_args(argv[1:])
    try:
        if not re.fullmatch(r"auto|[0-9]+\.[0-9]+(\.[0-9]+)?", options.version):
            raise ListingError("The version must be 'auto' or look like 1.0.0.")
        listing = read_listing(options.app)
        if (environ.get("APP_STORE_COPYRIGHT") or "").strip():
            listing["copyright"] = environ["APP_STORE_COPYRIGHT"].strip()
        if (environ.get("APP_STORE_SUPPORT_URL") or "").strip():
            listing["support_url"] = {locale: environ["APP_STORE_SUPPORT_URL"].strip() for locale in listing["locales"]}
        found = problems(listing)
        if found:
            raise ListingError("The listing folder has problems: " + "; ".join(found))
        bearer = make_token(options.key_file, options.key_id.strip(), options.issuer_id.strip(), int(time.time()))
        run = Run(Apple(bearer, transport), listing, apply=options.action == "apply", out=out)
        out(f"Action: {options.action}" + ("" if run.apply else " (nothing is changed)"))
        run.all((options.bundle_id or "").strip() or listing["bundle_id"], options.version, environ)
        out("")
        out(f"{run.changed} change(s) " + ("sent to Apple." if run.apply else "would be sent with action 'apply'."))
        for line in run.left:
            out(f"::warning::{line}")
        out("")
        out("Still to do by hand in App Store Connect:")
        for index, line in enumerate(BY_HAND, 1):
            out(f"  {index}. {line}")
        return 0
    except ListingError as error:
        out(f"::error::{error}")
        return 1
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        out(f"::error::The listing could not be sent ({type(error).__name__}). Nothing more was changed.")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
