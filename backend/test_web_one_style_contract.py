"""Dashboard, one look for every page (December 2026, item 4 of the dashboard redesign): web/src/nuqati-system.css makes the shared
building blocks the same everywhere (cards, section tabs, number tiles, filter bars, tables, empty states), and the page title is no
longer printed a second time inside the page. Source checks; the look itself was checked by running the dashboard with fake data."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")
CSS = (WEB / "src" / "nuqati-system.css").read_text(encoding="utf-8")
MAIN = (WEB / "src" / "main.tsx").read_text(encoding="utf-8")
SCOPE = ".nq-reference-layout.nq-shell"


def test_the_style_layer_loads_last():
    order = [MAIN.index(name) for name in ("./styles.css", "./nuqati-premium.css", "./nuqati-reference.css", "./vehicle-editor.css", "./nuqati-shell.css", "./nuqati-system.css")]
    assert order == sorted(order)


def test_every_rule_is_scoped_to_the_dashboard_shell():
    # the sign-in screen, the public certificate page and printed certificates must not change
    body = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    body = re.sub(r"@media[^{]*\{", "", body)
    selectors = [part.strip() for block in re.findall(r"([^{}]+)\{", body) for part in block.split(",\n") if part.strip()]
    assert len(selectors) >= 30
    for selector in selectors:
        assert selector.startswith(SCOPE), selector
    assert "!important" not in CSS.replace("padding:0!important", ""), "only the page wrappers need it (they carry an older !important)"


def test_the_shared_building_blocks_are_all_covered():
    for block in (".panel", ".nuqati-chart-card", ".nq-selection-toolbar", ".nuqati-history-filters", ".nuqati-live-filterbar", ".nq-config-section",
                  ".nq-privacy-nav", ".nq-config .nq-config-nav", ".nuqati-overview-kpis article", ".nuqati-live-stats article", ".nuqati-history-kpis article",
                  ".stat-card", ".table-wrap th", ".table-wrap td", ".empty", ".nq-selection-empty", "button.primary", "button.refresh"):
        assert block in CSS, block
    # one size for controls, set once
    assert "--nq-s-control:40px" in CSS and CSS.count("min-height:var(--nq-s-control)") >= 2
    # the round Refresh of the top bar keeps its own size
    assert ":is(button.primary,button.refresh):not(.nq-icon-button)" in CSS


def test_the_page_title_is_not_repeated_inside_the_page():
    for title in ("'Historical Tracking':'التتبع التاريخي'", "'Live Tracking':'التتبع المباشر'", "'Privacy & Device Audit'", "'Safety & Event Configuration'"):
        assert f"<h2>{{lang==='en'?{title}" not in APP, title
    assert "<h2>{lang==='en'?titleEn:titleAr}</h2>" not in APP
    # the section tabs keep their accessible name, which still uses the title
    assert "aria-label={lang==='en'?`${titleEn} sections`:`أقسام ${titleAr}`}" in APP
    assert "String(index+1).padStart(2,'0')" not in APP, "tabs are not numbered"


def test_nothing_was_taken_away():
    # every section tab of the tabbed pages is still there
    # December 2026: "Privacy approvals" and "Privacy changes" became one tab, "Privacy Mode" (requests first, then the history)
    assert "lang==='en'?'Privacy Mode · approval requests'" in APP and "lang==='en'?'Privacy Mode · history'" in APP
    for section in ("'Privacy Mode'", "'Device & access events'", "'Tracking heartbeat'", "'Notifications'", "'Phone use while driving'",
                    "'Event rules'", "'Driver scoring'", "'Risk levels'", "'Delivery status'"):
        assert section in APP, section
    # December 2026: "Event thresholds" and "Detection & GPS" became one tab, "Event rules". What they held is still there.
    for kept in ("'Save event thresholds'", "'Save event switches'", "'Events on or off (company default)'", "'Advanced: GPS conditions for recording an event'",
                 "'Save event conditions'", "'Require additional GPS event conditions'"):
        assert kept in APP, kept
    for control in ("'Refresh trips'", "'Refresh positions'", "'Reload settings'", "'Reset filters'"):
        assert control in APP, control
