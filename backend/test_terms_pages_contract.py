"""The terms of use pages (web/public/terms/): English and Arabic, served like the privacy policy, linked from the privacy pages and
the dashboard sign-in, and every fact still to be filled in is highlighted so it cannot be missed.

No server needed: these read the files."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
EN = (WEB / "public" / "terms" / "en" / "index.html").read_text(encoding="utf-8")
AR = (WEB / "public" / "terms" / "ar" / "index.html").read_text(encoding="utf-8")
CADDY = (WEB / "Caddyfile").read_text(encoding="utf-8")
APP = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")


def test_both_languages_exist_link_each_other_and_the_privacy_policy():
    assert '<html lang="en" dir="ltr">' in EN and '<html lang="ar" dir="rtl">' in AR
    for page in (EN, AR):
        assert '<a href="/terms/en/" lang="en"' in page and '<a href="/terms/ar/" lang="ar"' in page
    assert 'href="/privacy-policy/en/"' in EN and 'href="/privacy-policy/ar/"' in AR


def test_every_placeholder_is_highlighted_and_the_draft_is_not_indexed():
    for page in (EN, AR):
        bare = re.sub(r'<mark class="fill">\[TO FILL[^\]]*\]</mark>', "", page)
        assert "[TO FILL" not in bare, "a [TO FILL] placeholder is not inside <mark class=\"fill\">"
        if "[TO FILL" in page:
            assert '<meta name="robots" content="noindex,follow">' in page, "keep the draft out of search engines"
            assert 'class="draft"' in page


def test_the_terms_are_complete_and_name_the_registered_operator():
    # Filled on 22 December 2026 from the commercial registration certificate the owner sent.
    for page in (EN, AR):
        assert "[TO FILL" not in page and 'class="draft"' not in page
        assert '<meta name="robots" content="index,follow">' in page
        assert "7041250908" in page and "privacy@al-riadah.sa" in page
    assert "ورشة حلول الريادة لصيانة السيارات" in AR and "ورشة حلول الريادة لصيانة السيارات" in EN
    assert "أنظمة المملكة العربية السعودية" in AR and "laws of the Kingdom of Saudi Arabia" in EN


def test_the_same_facts_are_open_in_both_languages():
    assert EN.count('<mark class="fill">') == AR.count('<mark class="fill">')


def test_caddy_serves_both_pages():
    assert "@termsArabic path /terms/ar /terms/ar/" in CADDY and "rewrite * /terms/ar/index.html" in CADDY
    assert "@termsEnglish path /terms /terms/ /terms/en /terms/en/" in CADDY and "rewrite * /terms/en/index.html" in CADDY


def test_linked_from_the_privacy_pages_and_the_dashboard_sign_in():
    for name, link in (("en", "/terms/en/"), ("ar", "/terms/ar/")):
        assert f'href="{link}"' in (WEB / "public" / "privacy-policy" / name / "index.html").read_text(encoding="utf-8")
    assert 'href="/terms/en/"' in (WEB / "public" / "privacy-policy" / "index.html").read_text(encoding="utf-8")
    sign_in = APP.split("if(!token || !me) return", 1)[1].split("\n", 1)[0]
    assert "<small className=\"nq-legal-links\">" in sign_in
    assert "'/privacy-policy/en/':'/privacy-policy/ar/'" in sign_in and "'/terms/en/':'/terms/ar/'" in sign_in
