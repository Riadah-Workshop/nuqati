"""Dashboard word diet (December 2026, item 3 of the dashboard redesign): page subtitles, helper sentences, captions under numbers and
the small-caps lines above titles are removed; a note that still matters (how a number is counted, what a status does not mean) is kept
behind an ⓘ (web/src/InfoTip.tsx). Source checks; CI compiles the TypeScript and drives the ⓘ in Chrome."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")
TIP = (WEB / "src" / "InfoTip.tsx").read_text(encoding="utf-8")
HARNESS = (WEB / "scripts" / "ui-harness.jsx").read_text(encoding="utf-8")

GONE = [
    "Manage your login details securely.", "Search by plate, vehicle or driver within the selected company.", "Company details stay hidden until you select one.",
    "Click any account to edit all supported fields together.", "Only the company selected in the top bar is displayed.",
    "View named zones, choose their vehicles, and create new geofences on the map.", "Select an audit area to review one topic at a time",
    "Configure detection thresholds, driver scores, GPS quality and policy delivery from one place.", "Monitor vehicle locations and activity in one workspace",
    "Explore journeys, replay GPS routes and investigate safety events in one workspace.", "Choose a status, driver or vehicle. The list and results update together.",
    "Click a vehicle to open its complete editor.", "Click any driver to open the unified editor.", "Current valid GPS", "Recorded trip distance",
    "Within displayed trips", "Recorded event count", "Among matching trips", "Latest GPS update first", "Dark blue · Lime green", "FLEET JOURNEYS", "FLEET OPERATIONS", "NUQATI /", "★",
]
# Notes that must stay reachable: each is the text of an ⓘ.
KEPT = [
    # (the "Connection lost" banner and its note were removed on the owner's request, 12 December 2026)
    "Coordinates appear only if the driver explicitly shared them.",
    "Tracking continues until the driver receives approval.", "A stale heartbeat means status is unknown, not that tracking has stopped.",
    "Camera busy is not proof of a video call. No camera frames, photos or audio are uploaded.", "Driver privacy selections, without location or route information.",
    "Turning off event detection never stops GPS tracking.", "Locations reflect the last reported GPS fix, not guaranteed current positions.",
    "Custom date searches may be limited to the first 1,000 results", "All daily figures use UTC trip-start dates.",
    "GPS distance is an estimate and does not replace the vehicle odometer.", "It is not a verified service completion.",
    "Excessive speeding is included within speeding totals.", "“Stale” does not mean the driver is parked or tracking has stopped.",
    "Vehicle status uses valid GPS from the last 5 minutes", "These are in-dashboard alerts, not automatic phone notifications.",
]


def test_the_filler_is_gone():
    for text in GONE:
        assert text not in APP, text
    assert "nq-config-eyebrow" not in APP and "nuqati-history-eyebrow" not in APP and "nuqati-live-eyebrow" not in APP
    assert "descriptionEn" not in APP, "the shared section header no longer takes a description"


def test_the_notes_that_matter_are_behind_an_info_tip():
    tips = re.findall(r"<InfoTip lang=\{lang\}(?: caption=\{[^}]*\})? text=\{(lang==='en'\?(?:'[^']*'|`[^`]*`):(?:'[^']*'|`[^`]*`))\}/>", APP)
    assert len(tips) == APP.count("<InfoTip") >= 28, "every ⓘ has an English and an Arabic text"
    joined = "\n".join(tips)
    for text in KEPT:
        assert text in joined, text
    for tip in tips:
        assert re.search(r"[؀-ۿ]", tip), tip[:60]


def test_no_tip_sits_inside_a_button_a_label_or_a_summary():
    # a button inside a button (or a label, or a <summary>) would press both
    for found in re.finditer(r"<InfoTip", APP):
        before = APP[:found.start()]
        for tag in ("button", "summary", "label"):
            opened = max(before.rfind(f"<{tag} "), before.rfind(f"<{tag}>"))
            assert opened < before.rfind(f"</{tag}>") or opened == -1, (tag, APP[found.start():found.start() + 90])


def test_the_tip_is_accessible_and_checked_in_a_browser():
    for piece in ('role="tooltip"', "aria-describedby={id}", "aria-expanded={open}", "event.key === 'Escape'", "onFocus={() => setHover(true)}",
                  "window.innerWidth - box.width - MARGIN", "'More information' : 'معلومات إضافية'"):
        assert piece in TIP, piece
    assert "async function runTips()" in HARNESS and "['tips', runTips]" in HARNESS


def test_the_overview_banner_and_form_hints_are_left_for_their_own_items():
    # item 10 replaces the Overview banner; short form hints stay because they prevent a mistake
    # December 2026: the banner moved to the top of the Overview, in its own file
    assert "Smarter Driving. Safer Behavior. Better Fleet Performance." in (WEB / "src" / "OverviewHero.tsx").read_text(encoding="utf-8")
    assert "Use at least 12 characters for your new password." in APP
