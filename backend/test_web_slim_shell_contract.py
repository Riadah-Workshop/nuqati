"""Dashboard slim shell (December 2026, item 1 of the dashboard redesign): a side menu that folds to its emoji icons,
and a top bar with only the page title, the company, Refresh and one account menu (my account, tour, language, log out).
Source checks; the TypeScript is compiled by CI and the account menu is driven in Chrome by web/scripts/check-ui-components.mjs."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")
MENU = (WEB / "src" / "AccountMenu.tsx").read_text(encoding="utf-8")
CSS = (WEB / "src" / "nuqati-shell.css").read_text(encoding="utf-8")
MAIN = (WEB / "src" / "main.tsx").read_text(encoding="utf-8")
STEPS = (WEB / "src" / "tourSteps.ts").read_text(encoding="utf-8")
HARNESS = (WEB / "scripts" / "ui-harness.jsx").read_text(encoding="utf-8")

NAV = APP[APP.index("  const nav = [{id:'overview'"):]
NAV = NAV[:NAV.index("] as const;")]
TOPBAR = APP[APP.index('<header className="topbar">'):]
TOPBAR = TOPBAR[:TOPBAR.index("</header>")]
PAGES = ["overview", "admin", "companies", "users", "roles", "vehicles", "drivers", "passengers", "handover", "assignment-board", "messages", "recognition", "live-tracking", "live-video", "video-gallery", "historical-tracking", "passenger-trips", "attendance", "sos-alerts",
         "assistance", "maintenance", "mobile-diagnostics", "safety", "driving-hours", "journeys", "road-speed", "configuration", "privacy-audit", "reports", "settings", "billing", "change-log", "my-account"]


def test_every_page_is_still_in_the_menu_with_its_emoji():
    # the owner asked to keep the emoji icons (6 December 2026)
    assert re.findall(r"\{id:'([a-z-]+)'", NAV) == PAGES, "a page was lost from, added to or moved in the menu"
    assert len(re.findall(r"\{id:'[a-z-]+',emoji:'[^']+',label:", NAV)) == len(PAGES)
    assert '<span className="nq-nav-emoji" aria-hidden="true">{n.emoji}</span>' in APP
    assert '<span className="nq-page-emoji">{nav.find(n=>n.id===tab)?.emoji}</span>' in APP
    assert "content:none" not in CSS, "the emoji in front of panel titles stays"


def test_the_top_bar_holds_only_title_company_refresh_and_the_account_menu():
    assert "Driver Performance Platform" not in APP and "منصة أداء السائقين" not in APP
    assert TOPBAR.count("<button") == 1, "Refresh is the only button of the top bar; the rest is in the account menu"
    assert "onClick={()=>void load()}" in TOPBAR and "aria-label={label('refresh','Refresh','تحديث')}" in TOPBAR
    assert 'data-tour="company"' in TOPBAR and "chooseActiveCompany(e.target.value)" in TOPBAR
    assert 'className="nq-company-identity"' in TOPBAR
    items = re.findall(r"\{id:'([a-z-]+)',label:", TOPBAR)
    assert items == ["my-account", "tour", "language", "appearance", "logout"]
    assert "onSelect:()=>setTab('my-account')" in TOPBAR and "onSelect:()=>setTourOpen(true)" in TOPBAR
    assert "onSelect:()=>switchLang(lang==='en'?'ar':'en')" in TOPBAR and "onSelect:()=>void logout()" in TOPBAR


def test_the_role_is_written_in_words_in_both_languages():
    words = APP[APP.index("const ROLE_WORDS"):]
    words = words[:words.index("};")]
    for role in ("super_admin", "company_admin", "fleet_manager", "representative", "workshop_staff"):
        assert re.search(rf"{role}:\{{en:'[A-Za-z ]+',ar:'[؀-ۿ ]+'\}}", words), role
    assert "ROLE_WORDS[me.role]?.[lang]||me.role" in TOPBAR
    assert "{me.full_name} · {me.role}" not in APP, "the raw role code is no longer shown in the top bar"


def test_the_menu_folds_and_remembers_it():
    assert "localStorage.getItem('nuqati.nav-folded')==='1'" in APP and "localStorage.setItem('nuqati.nav-folded',v?'0':'1')" in APP
    assert "nq-shell${navFolded?' nq-nav-folded':''}" in APP
    assert 'className="nq-nav-fold" aria-pressed={navFolded} onClick={toggleNav}' in APP
    # folded: every page stays reachable, named for a screen reader and on hover, and the tour still finds the six groups
    assert "title={navFolded?n.label:undefined} aria-label={navFolded?n.label:undefined}" in APP
    assert 'className="nuqati-nav-group nq-nav-strip" role="group" aria-label={groupNames[index]} data-tour={TOUR_NAV_GROUPS[index]}' in APP
    assert "sidebar-bottom" not in APP and "'Production'" not in APP
    assert "@media (min-width:761px){" in CSS and ".nq-nav-folded .sidebar{width:64px" in CSS
    assert "@media (max-width:760px){\n  .nq-nav-fold{display:none}" in CSS, "a phone keeps the full menu"


def test_the_account_menu_is_keyboard_friendly_and_stays_in_the_window():
    for piece in ('aria-haspopup="menu"', "aria-expanded={open}", 'role="menu"', 'role="menuitem"', "event.key === 'Escape'", "event.key === 'ArrowDown'",
                  "event.key === 'ArrowUp'", "event.key === 'Home'", "event.key === 'End'", "window.innerWidth - box.width - MARGIN",
                  "getComputedStyle(trigger.current).direction === 'rtl'", "document.addEventListener('mousedown', outside)"):
        assert piece in MENU, piece
    assert "export function accountInitials(" in MENU


def test_the_shell_styles_load_last_and_the_tour_points_at_the_account_menu():
    assert MAIN.index("./nuqati-reference.css") < MAIN.index("./vehicle-editor.css") < MAIN.index("./nuqati-shell.css")
    targets = re.findall(r'target:\s*"([a-z-]+)"', STEPS)
    assert "language" not in targets and "tour-replay" not in targets and targets.count("account") == 3
    assert "account menu" in STEPS and "قائمة حسابك" in STEPS
    assert "const PRESENT = ['sidebar', 'account', 'nav-home'," in HARNESS and "async function runAccount()" in HARNESS
    assert "['account', runAccount]" in HARNESS
