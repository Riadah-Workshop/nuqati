"""The help and support pages (web/public/support/): the support address of the App Store listing. English and Arabic, served like the
privacy policy and the terms, with a way to reach someone, and nothing left to fill in.

No server needed: these read the files."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
EN = (WEB / "public" / "support" / "en" / "index.html").read_text(encoding="utf-8")
AR = (WEB / "public" / "support" / "ar" / "index.html").read_text(encoding="utf-8")
CADDY = (WEB / "Caddyfile").read_text(encoding="utf-8")
LISTING = json.loads((ROOT / "ops" / "ios" / "store_listing" / "driver" / "listing.json").read_text(encoding="utf-8"))


def test_both_languages_exist_and_link_each_other_and_the_privacy_policy():
    assert '<html lang="en" dir="ltr">' in EN and '<html lang="ar" dir="rtl">' in AR
    for page in (EN, AR):
        assert '<a href="/support/en/" lang="en"' in page and '<a href="/support/ar/" lang="ar"' in page
        assert "[TO FILL" not in page and '<meta name="robots" content="index,follow">' in page
    assert 'href="/privacy-policy/en/"' in EN and 'href="/privacy-policy/ar/"' in AR


def test_the_page_gives_a_contact_and_says_there_is_no_sign_up():
    for page in (EN, AR):
        assert 'href="mailto:privacy@al-riadah.sa"' in page, "Apple asks for a support page with a way to reach someone"
        assert "911" in page, "the SOS button is not an emergency service"
    assert "There is no sign-up in the apps" in EN and "fleet administrator" in EN
    assert "لا يوجد تسجيل حساب جديد" in AR and "Never send your password" in EN


def test_the_labels_are_the_ones_the_driver_app_shows():
    app = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
    for english, arabic in (("Check tracking permissions", "فحص صلاحيات التتبع"), ("Driving safety notifications", "إشعارات سلامة القيادة")):
        assert f"tr('{english}','{arabic}')" in app
        assert english in EN and arabic in AR


def test_caddy_serves_both_pages_before_the_dashboard_fallback():
    assert "@supportArabic path /support/ar /support/ar/" in CADDY and "rewrite * /support/ar/index.html" in CADDY
    assert "@supportEnglish path /support /support/ /support/en /support/en/" in CADDY and "rewrite * /support/en/index.html" in CADDY
    assert CADDY.index("@supportEnglish") < CADDY.index("try_files {path} /index.html")


def test_the_app_store_listing_points_at_these_pages_and_the_privacy_policy():
    assert LISTING["support_url"] == {"en-US": "https://nuqati.al-riadah.sa/support/en/", "ar-SA": "https://nuqati.al-riadah.sa/support/ar/"}
    assert LISTING["privacy_policy_url"]["en-US"] == "https://nuqati.al-riadah.sa/privacy-policy/en/"
    for name in ("en", "ar"):
        assert (WEB / "public" / "privacy-policy" / name / "index.html").is_file()
