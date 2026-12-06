"""Live Tracking, map first (December 2026): one frame that stays alive, a folding vehicle list with status chips, a Phones tab.
Source checks; CI builds the dashboard and opens the map frame in a real browser (web/scripts/check-map-frames.mjs)."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")
MAP = (WEB / "src" / "LiveFleetMap.tsx").read_text(encoding="utf-8")
CSS = (WEB / "src" / "live-tracking.css").read_text(encoding="utf-8")
MAIN = (WEB / "src" / "main.tsx").read_text(encoding="utf-8")
CHECK = (WEB / "scripts" / "check-map-frames.mjs").read_text(encoding="utf-8")


def page():
    return APP[APP.index("{tab==='live-tracking'&&<section"):APP.index("{tab==='historical-tracking'&&<section")]


def test_the_map_comes_first_and_the_phone_table_is_its_own_view():
    body = page()
    assert body.index("nq-lt-views") < body.index("nq-lt-stage") and "liveView==='phones'&&" in body and "liveView==='map'&&" in body
    phones = body[body.index("liveView==='phones'&&"):body.index("liveView==='map'&&")]
    assert "nq-live-connection-panel" in phones and "nuqati-live-active-settings" in phones
    stage = body[body.index("liveView==='map'&&"):]
    assert "nq-live-connection-panel" not in stage
    # the old rows above the map are gone
    for old in ("nuqati-live-stats", "nuqati-live-filterbar", "Jump to vehicle", "<FleetPositionMap"):
        assert old not in body, old


def test_the_counts_are_the_filters_and_the_list_can_be_sorted_and_folded():
    body = page()
    for chip in ("['all',", "['moving',", "['stationary',", "['offline',"):
        assert chip in body, chip
    assert "type LiveMotionFilter = 'all' | 'moving' | 'stationary' | 'offline';" in APP
    assert "liveMotionFilter==='offline'?group(p)===2" in APP, "offline is every state that is neither moving nor stationary"
    assert 'value="moving"' in body and 'value="recent"' in body and 'value="plate"' in body
    assert "setLiveListFolded(v=>!v)" in body and ".nq-lt-stage.is-folded .nq-lt-list{display:none}" in CSS
    assert "liveAgeText(p.age_seconds,lang)" in body and "liveEventCounts.get(p.driver_id)" in body


def test_the_frame_is_made_once_and_then_only_told_what_changed():
    assert "const html = useMemo(()=>buildLiveMapHtml({lang}),[lang]);" in MAP, "positions are not part of what rebuilds the frame"
    assert "postMessage(payload,'*')" in MAP and "window.addEventListener('message',function(e){if(e.source!==parent)return;" in MAP
    assert "e.source!==frame.current.contentWindow" in MAP, "the page listens to its own map frame only"
    assert 'sandbox="allow-scripts"' in MAP and "allow-same-origin" not in MAP
    assert "${leafletStyleTag}" in MAP and "${leafletScriptTag}" in MAP


def test_markers_show_direction_plates_and_groups_and_they_glide():
    for piece in ("function bearing(a,b)", "if(metres>6)v.heading=bearing(from,to)", "transform:rotate(", "function glide(v,from,to,metres)",
                  "requestAnimationFrame(step)", "grouping=z<13", "document.body.classList.toggle('labels',z>=14)", "className:'cluster'",
                  "v.data.vehicle_id!==selectedId"):
        assert piece in MAP, piece
    # the view is fitted once and when the company or the status filter changes, not at every refresh
    assert "var refit=!fitted||d.fitKey!==fitKey" in MAP and "fitKey={`${reportCompany}|${liveMotionFilter}`}" in APP


def test_it_refreshes_faster_but_not_for_a_hidden_tab_or_blindly_for_a_large_fleet():
    assert "const every=liveVehicleCount>60?20000:10000;" in APP
    assert "if(!document.hidden)void fetchLiveSnapshot();" in APP and "document.addEventListener('visibilitychange',shown)" in APP
    assert "},30000);\n    return ()=>window.clearInterval(tick);\n  },[tab,me?.id,reportCompany]);" not in APP
    assert "liveUpdatedSeconds" in page() and "'Refresh positions'" in page()


def test_the_styles_load_last_and_ci_opens_the_frame():
    assert MAIN.index("import './nuqati-system.css';") < MAIN.index("import './live-tracking.css';")
    assert all(line.startswith((".nq-", "@", "/*", "  ", "[dir", "}")) or not line.strip() or line.startswith("   ") for line in CSS.splitlines())
    assert "live.buildLiveMapHtml(" in CHECK and "'live: zoomed out, two close vehicles are one bubble" in CHECK
