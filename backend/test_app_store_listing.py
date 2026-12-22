"""The App Store listing (ops/ios/app_store_listing.py, ops/ios/store_listing/driver/), run against a stand-in for Apple.

No network and no Apple account needed. The stand-in keeps an app the way App Store Connect holds a new one (one language, one version
being prepared, no review information) and answers the calls the script makes the way Apple documents them. What only Apple can prove
(that it accepts the key, the field names and the texts) is the first real run of the workflow "App Store listing": run "check" first.
"""
import copy
import importlib.util
import json
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "ops" / "ios" / "store_listing" / "driver"

spec = importlib.util.spec_from_file_location("app_store_listing", ROOT / "ops" / "ios" / "app_store_listing.py")
listing_tool = importlib.util.module_from_spec(spec)
sys.modules["app_store_listing"] = listing_tool
spec.loader.exec_module(listing_tool)

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="the openssl program is needed (it is on every GitHub runner)")

BUNDLE = "sa.alriadah.nuqati.driver"
PASSWORD = "Demo-Pass-9x!kept-out-of-logs"
PHONE = "+966500000000"
SECRETS = {"APP_REVIEW_CONTACT": f"Demo Person, {PHONE}, reviewer-contact@example.com",
           "APP_REVIEW_DEMO_USER": "2000000001", "APP_REVIEW_DEMO_PASSWORD": PASSWORD}


@pytest.fixture(scope="module")
def key(tmp_path_factory):
    path = tmp_path_factory.mktemp("key") / "AuthKey_TEST.p8"
    subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(path)], check=True, capture_output=True)
    return str(path)


class FakeApple:
    """A new app in App Store Connect. `fail` = {(method, path-part): (status, detail)} answers the first matching call with an error."""

    def __init__(self, primary="en-US", version_state="PREPARE_FOR_SUBMISSION", builds=True, fail=None):
        self.app = {"type": "apps", "id": "app1", "attributes": {"bundleId": BUNDLE, "name": "Nuqati Driver", "primaryLocale": primary}}
        self.info = {"type": "appInfos", "id": "info1", "attributes": {"state": "PREPARE_FOR_SUBMISSION"}, "relationships": {}}
        self.info_locs = [{"type": "appInfoLocalizations", "id": "il1",
                           "attributes": {"locale": primary, "name": "Nuqati Driver", "subtitle": None, "privacyPolicyUrl": None}}]
        self.versions = [{"type": "appStoreVersions", "id": "v1",
                          "attributes": {"platform": "IOS", "versionString": "1.0", "appVersionState": version_state,
                                         "copyright": None, "releaseType": "AFTER_APPROVAL"}}]
        self.ver_locs = [{"type": "appStoreVersionLocalizations", "id": "vl1",
                          "attributes": {"locale": primary, "description": None, "keywords": None, "promotionalText": None, "supportUrl": None}}]
        self.review = None
        self.builds = [{"type": "builds", "id": "b77", "attributes": {"version": "77", "processingState": "VALID", "expired": False}}] if builds else []
        self.chosen_build = None
        self.calls = []
        self.fail = dict(fail or {})
        self.counter = 0

    def writes(self):
        return [(m, p) for m, p, _b in self.calls if m != "GET"]

    def _new(self, prefix):
        self.counter += 1
        return f"{prefix}{self.counter}"

    def __call__(self, method, url, headers, body):
        split = urllib.parse.urlsplit(url)
        assert split.netloc == "api.appstoreconnect.apple.com" and split.scheme == "https"
        assert headers["Authorization"].startswith("Bearer ") and headers["Authorization"].count(".") == 2
        path, sent = split.path, (json.loads(body.decode("utf-8")) if body else None)
        self.calls.append((method, path, copy.deepcopy(sent)))
        for (m, part), (status, detail) in list(self.fail.items()):
            if m == method and part in path:
                del self.fail[(m, part)]
                return status, json.dumps({"errors": [{"status": str(status), "title": "Refused", "detail": detail}]}).encode()
        answer = self._answer(method, path, urllib.parse.unquote(split.query), sent)
        if answer is None:
            return 404, json.dumps({"errors": [{"status": "404", "title": "Not found", "detail": path}]}).encode()
        return 200, json.dumps(answer).encode()

    def _answer(self, method, path, query, sent):
        data = (sent or {}).get("data") or {}
        if method == "GET":
            if path == "/v1/apps":
                assert f"filter[bundleId]={BUNDLE}" in query
                return {"data": [self.app]}
            if path == "/v1/apps/app1/appInfos":
                return {"data": [self.info]}
            if path in ("/v1/appInfos/info1/primaryCategory", "/v1/appInfos/info1/secondaryCategory"):
                return {"data": (self.info["relationships"].get(path.rsplit("/", 1)[1]) or {}).get("data")}
            if path == "/v1/appInfos/info1/appInfoLocalizations":
                return {"data": self.info_locs}
            if path == "/v1/builds":
                assert "filter[app]=app1" in query and "filter[processingState]=VALID" in query and "sort=-uploadedDate" in query
                return {"data": self.builds[:1], "included": [{"type": "preReleaseVersions", "id": "p1", "attributes": {"version": "1.0.0"}}] if self.builds else []}
            if path == "/v1/apps/app1/appStoreVersions":
                return {"data": self.versions}
            if path.endswith("/appStoreVersionLocalizations"):
                return {"data": self.ver_locs}
            if path.endswith("/appStoreReviewDetail"):
                return {"data": self.review} if self.review else None
            if path.endswith("/relationships/build"):
                return {"data": {"type": "builds", "id": self.chosen_build} if self.chosen_build else None}
            return None
        if method == "PATCH" and path == "/v1/appInfos/info1":
            assert data["type"] == "appInfos" and data["id"] == "info1"
            self.info["relationships"].update(data["relationships"])
            return {"data": self.info}
        if method == "PATCH" and path.endswith("/relationships/build"):
            assert data["type"] == "builds"
            self.chosen_build = data["id"]
            return {}
        collections = {"appInfoLocalizations": self.info_locs, "appStoreVersionLocalizations": self.ver_locs, "appStoreVersions": self.versions}
        kind = path.split("/")[2]
        if kind == "appStoreReviewDetails":
            if method == "POST":
                assert data["relationships"]["appStoreVersion"]["data"]["id"] in {v["id"] for v in self.versions}
                self.review = {"type": kind, "id": "r1", "attributes": dict(data["attributes"])}
            else:
                assert path == "/v1/appStoreReviewDetails/r1" and data["id"] == "r1"
                self.review["attributes"].update(data["attributes"])
            return {"data": self.review}
        if kind in collections:
            assert data["type"] == kind
            if method == "POST":
                item = {"type": kind, "id": self._new(kind[:4]), "attributes": dict(data["attributes"])}
                if kind == "appStoreVersions":
                    item["attributes"]["appVersionState"] = "PREPARE_FOR_SUBMISSION"
                collections[kind].append(item)
                return {"data": item}
            item = next(x for x in collections[kind] if x["id"] == path.rsplit("/", 1)[1])
            assert data["id"] == item["id"]
            item["attributes"].update(data["attributes"])
            return {"data": item}
        return None


def run(key, apple, action="apply", environ=SECRETS, version="auto"):
    lines = []
    code = listing_tool.main(["app_store_listing.py", key, "KEYID12345", "issuer-0000", "--action", action, "--version", version],
                             environ=dict(environ), transport=apple, out=lines.append)
    return code, "\n".join(lines)


# ------------------------------------------------------------ the listing folder itself

def test_the_driver_listing_passes_apples_limits_and_has_nothing_left_to_fill():
    listing = listing_tool.read_listing("driver")
    assert listing_tool.problems(listing) == []
    assert listing["locales"] == ["en-US", "ar-SA"] and listing["bundle_id"] == BUNDLE
    assert listing["primary_category"] == "BUSINESS" and listing["release_type"] == "MANUAL"
    for locale in listing["locales"]:
        texts = listing["texts"][locale]
        assert len(texts["name"]) <= 30 and len(texts["subtitle"]) <= 30 and len(texts["keywords"].encode()) <= 100
        assert " ," not in texts["keywords"] and ", " not in texts["keywords"], "spaces in the keyword list are wasted characters"


def test_the_listing_says_who_the_app_is_for_and_does_not_name_the_other_platform():
    listing = listing_tool.read_listing("driver")
    english, arabic = listing["texts"]["en-US"]["description"], listing["texts"]["ar-SA"]["description"]
    assert "no sign-up in the app" in english and "account from your company" in english
    assert "حساب من شركتك" in arabic
    assert "including in the background" in english and "في الخلفية" in arabic, "background location is said in the description"
    for text in (english, arabic):
        assert "Google" not in text and "Android" not in text
    notes = listing["review_notes"]
    for phrase in ("no sign-up", "Always", "Background audio", "Account deletion", "demo account"):
        assert phrase in notes, phrase
    assert "password" not in notes.lower(), "the demo login goes in its own fields, from the secrets"


def test_the_checks_catch_a_long_text_another_platform_and_a_placeholder():
    listing = listing_tool.read_listing("driver")
    listing["texts"]["en-US"]["subtitle"] = "x" * 31
    listing["texts"]["ar-SA"]["description"] += "\nGoogle Wallet"
    listing["copyright"] = "2026 [TO FILL: legal name]"
    found = " ".join(listing_tool.problems(listing))
    assert "en-US/subtitle is 31 long" in found and "ar-SA: the texts name another platform" in found and "[TO FILL]" in found


# ------------------------------------------------------------ check and apply

def test_check_reads_only_and_says_what_would_change(key):
    apple = FakeApple()
    code, text = run(key, apple, action="check")
    assert code == 0 and apple.writes() == []
    assert "nothing is changed" in text and "would change: en-US: privacyPolicyUrl, subtitle" in text
    assert "would change: ar-SA: new language" in text and "would be sent with action 'apply'" in text


def test_apply_fills_in_every_page_and_chooses_the_build(key):
    apple = FakeApple()
    code, text = run(key, apple)
    assert code == 0, text
    listing = listing_tool.read_listing("driver")
    assert apple.info["relationships"]["primaryCategory"]["data"] == {"type": "appCategories", "id": "BUSINESS"}
    assert apple.info["relationships"]["secondaryCategory"]["data"]["id"] == "NAVIGATION"
    by_locale = {x["attributes"]["locale"]: x["attributes"] for x in apple.info_locs}
    assert by_locale["en-US"]["subtitle"] == "Safe driving for fleet drivers"
    assert by_locale["en-US"]["privacyPolicyUrl"] == "https://nuqati.al-riadah.sa/privacy-policy/en/"
    assert by_locale["ar-SA"]["name"] == "نقاطي للسائق" and by_locale["ar-SA"]["privacyPolicyUrl"].endswith("/privacy-policy/ar/")
    version = apple.versions[0]["attributes"]
    assert len(apple.versions) == 1 and version["versionString"] == "1.0.0", "the prepared version takes the build's version; no second one is made"
    assert version["releaseType"] == "MANUAL" and version["copyright"] == listing["copyright"]
    texts = {x["attributes"]["locale"]: x["attributes"] for x in apple.ver_locs}
    for locale in ("en-US", "ar-SA"):
        assert texts[locale]["description"] == listing["texts"][locale]["description"]
        assert texts[locale]["keywords"] == listing["texts"][locale]["keywords"]
        assert texts[locale]["supportUrl"] == listing["support_url"][locale]
    review = apple.review["attributes"]
    assert review == {"notes": listing["review_notes"], "contactFirstName": "Demo", "contactLastName": "Person", "contactPhone": PHONE,
                      "contactEmail": "reviewer-contact@example.com", "demoAccountName": "2000000001", "demoAccountPassword": PASSWORD,
                      "demoAccountRequired": True}
    assert apple.chosen_build == "b77" and "build 77 chosen for review" in text
    assert "Still to do by hand" in text and "App Privacy" in text and "Shared Location: Yes" in text
    assert not any("submission" in path.lower() for _m, path in apple.writes()), "nothing is ever submitted for review"


def test_a_second_run_changes_nothing_but_the_password_apple_does_not_send_back(key):
    apple = FakeApple()
    run(key, apple)
    apple.calls.clear()
    code, text = run(key, apple)
    assert code == 0
    assert apple.writes() == [("PATCH", "/v1/appStoreReviewDetails/r1")]
    assert apple.calls[[i for i, c in enumerate(apple.calls) if c[0] == "PATCH"][0]][2]["data"]["attributes"] == {"demoAccountPassword": PASSWORD}
    assert "already as in the listing" in text and "already chosen" in text


def test_the_password_and_the_phone_are_never_printed(key):
    for action in ("check", "apply"):
        _code, text = run(key, FakeApple(), action=action)
        assert PASSWORD not in text and PHONE not in text and "2000000001" not in text and "reviewer-contact" not in text


def test_without_the_review_secrets_everything_else_is_sent_and_the_gap_is_named(key):
    apple = FakeApple()
    code, text = run(key, apple, environ={})
    assert code == 0
    assert apple.review["attributes"] == {"notes": listing_tool.read_listing("driver")["review_notes"]}
    assert "::warning::App Review contact and demo account were NOT sent" in text
    for name in ("APP_REVIEW_CONTACT", "APP_REVIEW_DEMO_USER", "APP_REVIEW_DEMO_PASSWORD"):
        assert name in text
    assert {x["attributes"]["locale"] for x in apple.ver_locs} == {"en-US", "ar-SA"}


@pytest.mark.parametrize("contact, expected", [
    ("Emad, +966500000000, a@b.sa", "first and a last name"),
    ("Demo Person, 0500000000, a@b.sa", "must start with +"),
    ("Demo Person, +966500000000, not-an-address", "does not look like one"),
    ("Demo Person +966500000000", "one line: First Last"),
])
def test_a_badly_written_contact_is_explained(contact, expected):
    attributes, missing = listing_tool.review_contact({**SECRETS, "APP_REVIEW_CONTACT": contact})
    assert attributes is None and expected in " ".join(missing)


def test_a_british_english_listing_is_filled_in_not_doubled(key):
    apple = FakeApple(primary="en-GB")
    code, _text = run(key, apple)
    assert code == 0
    assert sorted(x["attributes"]["locale"] for x in apple.ver_locs) == ["ar-SA", "en-GB"]
    assert sorted(x["attributes"]["locale"] for x in apple.info_locs) == ["ar-SA", "en-GB"]


def test_the_name_typed_in_app_store_connect_is_kept(key):
    apple = FakeApple()
    apple.info_locs[0]["attributes"]["name"] = apple.app["attributes"]["name"] = "Nuqati Fleet Driver"
    code, text = run(key, apple)
    assert code == 0 and apple.info_locs[0]["attributes"]["name"] == "Nuqati Fleet Driver"
    assert 'the name stays "Nuqati Fleet Driver"' in text


def test_a_version_that_is_with_apple_is_not_touched(key):
    apple = FakeApple(version_state="WAITING_FOR_REVIEW")
    apple.versions[0]["attributes"]["versionString"] = "1.0.0"
    code, text = run(key, apple)
    assert code == 1 and "WAITING_FOR_REVIEW" in text and "cannot" in text
    assert not any("appStoreVersion" in path or "ReviewDetail" in path for _m, path in apple.writes())


def test_a_new_version_is_made_when_the_last_one_is_on_the_store(key):
    apple = FakeApple(version_state="READY_FOR_SALE")
    apple.info["attributes"]["state"] = "PREPARE_FOR_SUBMISSION"
    apple.ver_locs = []
    code, _text = run(key, apple, version="1.1.0")
    assert code == 0 and [v["attributes"]["versionString"] for v in apple.versions] == ["1.0", "1.1.0"]
    assert apple.versions[1]["attributes"]["releaseType"] == "MANUAL"


def test_no_build_yet_is_said_and_the_version_must_be_given(key):
    code, text = run(key, FakeApple(builds=False))
    assert code == 1 and "No processed TestFlight build" in text
    apple = FakeApple(builds=False)
    code, text = run(key, apple, version="1.0.0")
    assert code == 0 and apple.chosen_build is None and "::warning::No processed TestFlight build to choose" in text


def test_an_unknown_bundle_id_and_apples_refusals_are_explained(key):
    apple = FakeApple()
    apple.app["attributes"]["bundleId"] = "sa.alriadah.other"
    code, text = run(key, apple)
    assert code == 1 and "has no app with the bundle id" in text and apple.writes() == []
    code, text = run(key, FakeApple(fail={("PATCH", "/v1/appInfos/"): (403, "This request is forbidden for security reasons")}))
    assert code == 1 and "HTTP 403" in text and "Admin" in text and "forbidden for security reasons" in text
    code, text = run(key, FakeApple(fail={("GET", "/v1/apps"): (401, "Authentication credentials are missing or invalid")}))
    assert code == 1 and "APPSTORE_API_KEY_P8" in text


def test_a_wrong_version_is_refused_before_apple_is_asked(key):
    apple = FakeApple()
    code, text = run(key, apple, version="one")
    assert code == 1 and "must be 'auto' or look like 1.0.0" in text and apple.calls == []


def test_the_copyright_and_support_address_can_come_from_repository_variables(key):
    apple = FakeApple()
    run(key, apple, environ={**SECRETS, "APP_STORE_COPYRIGHT": "2026 Example Legal Name", "APP_STORE_SUPPORT_URL": "https://example.sa/help"})
    assert apple.versions[0]["attributes"]["copyright"] == "2026 Example Legal Name"
    assert {x["attributes"]["supportUrl"] for x in apple.ver_locs} == {"https://example.sa/help"}


# ------------------------------------------------------------ the workflow

def _workflow():
    return yaml.safe_load((ROOT / ".github" / "workflows" / "app-store-listing.yml").read_text(encoding="utf-8"))


def test_the_workflow_checks_by_default_and_can_only_read_the_repository():
    workflow = _workflow()
    inputs = (workflow.get(True) or workflow.get("on"))["workflow_dispatch"]["inputs"]
    assert inputs["action"]["default"] == "check" and inputs["action"]["options"] == ["check", "apply"]
    assert inputs["version"]["default"] == "auto"
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["cancel-in-progress"] is False


def test_secrets_and_inputs_reach_the_script_only_through_the_environment():
    step = next(s for s in _workflow()["jobs"]["listing"]["steps"] if "run" in s)
    assert "secrets." not in step["run"] and "inputs." not in step["run"] and "vars." not in step["run"]
    env = step["env"]
    for name in ("APP_REVIEW_CONTACT", "APP_REVIEW_DEMO_USER", "APP_REVIEW_DEMO_PASSWORD"):
        assert env[name] == "${{ secrets." + name + " }}"
    assert env["API_KEY_P8"] == "${{ secrets.APPSTORE_API_KEY_P8 }}"
    assert 'python3 ops/ios/store_api_key.py "$key"' in step["run"] and "trap 'rm -f \"$key\"' EXIT" in step["run"]
    assert step["run"].index("trap") < step["run"].index("store_api_key.py") < step["run"].index("app_store_listing.py")
    assert '--action "$ACTION" --version "$VERSION"' in step["run"]


def test_no_contact_or_demo_login_is_kept_in_the_public_repository():
    for file in FOLDER.rglob("*"):
        if file.is_file():
            text = file.read_text(encoding="utf-8")
            assert "+966" not in text and "password:" not in text.lower() and "@" not in text.replace("@al-riadah", ""), file
