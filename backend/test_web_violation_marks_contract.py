"""Each kind of violation has its own mark (shape and colour) on both maps, in lists and in the legend, and speeding is drawn as the
stretch of road (December 2026). Source checks; the marks and the stretch rule are tested in web/tests/event_marks.test.ts and CI
draws them in the real map frames."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
SRC = WEB / "src"
MARKS = (SRC / "eventMarks.ts").read_text(encoding="utf-8")
MARK = (SRC / "EventMark.tsx").read_text(encoding="utf-8")
LIVE = (SRC / "LiveFleetMap.tsx").read_text(encoding="utf-8")
TRIP = (SRC / "TripLiveMap.tsx").read_text(encoding="utf-8")
APP = (SRC / "App.tsx").read_text(encoding="utf-8")
PANEL = (SRC / "LiveVehiclePanel.tsx").read_text(encoding="utf-8")
DIALOG_UI = (SRC / "tripDialogUi.ts").read_text(encoding="utf-8")
CHECK = (WEB / "scripts" / "check-map-frames.mjs").read_text(encoding="utf-8")


def test_one_file_decides_the_look_and_has_no_imports():
    assert not [line for line in MARKS.splitlines() if line.startswith("import ")]
    for group in ("speeding", "braking", "acceleration", "cornering", "geofence", "phone", "other"):
        assert f"  {group}: {{ color: '#" in MARKS, group


def test_every_event_type_of_the_trip_dialog_has_a_kind():
    import re
    types = re.findall(r"^  ([a-z_]+): \{ en: '", DIALOG_UI[DIALOG_UI.index("const EVENTS"):DIALOG_UI.index("export function eventLabel")], re.M)
    assert len(types) >= 12
    rules = MARKS[MARKS.index("export function markOf"):MARKS.index("export function markSvg")]
    for t in types:
        base = t.replace("excessive_", "")
        assert base.startswith(("speeding", "geofence")) or f"'{base}'" in rules, f"{t} would fall to 'other'"


def test_both_maps_draw_marks_from_that_file_and_nothing_is_a_plain_red_pin():
    assert "import { isSessionEvent, markOf, markTable } from './eventMarks';" in LIVE and "M=${serialize(markTable(24))}" in LIVE
    assert "import { isSessionEvent, markOf, markTable, speedingStretches } from './eventMarks';" in TRIP and "marks:markTable(24)" in TRIP
    assert "pin(e,'#dc2626'" not in TRIP and "pin(event,'#dc2626'" not in TRIP
    assert "fillColor:'#e11d48'" not in LIVE and "var color=e.layer==='active'?'#e65d50':'#64748b'" not in LIVE


def test_speeding_is_road_and_its_pins_are_dropped_only_when_the_road_is_drawn():
    assert "!(stretches.length&&markOf(e.type).group==='speeding')" in LIVE
    assert "marked(route.violations,stretches.length>0)" in TRIP and "marked(r.violations,false)" in TRIP
    assert "stretches:speedingStretches(r.points,r.violations)" in PANEL
    assert "if ((timed[near].speed ?? 0) < v.value * 0.8) continue;" in MARKS


def test_the_legend_is_the_filter_and_session_events_are_never_pinned():
    assert "setLiveHiddenMarks(v=>off?v.filter(x=>x!==g):[...v,g])" in APP and "hiddenMarks={liveHiddenMarks}" in APP
    assert "const shown=(type:string)=>!isSessionEvent(type)&&!hiddenMarks.includes(markOf(type).group);" in LIVE
    assert "const stretches=trail&&!hiddenMarks.includes('speeding')?(trail.stretches||[]):[];" in LIVE


def test_lists_use_the_same_mark_without_injecting_html():
    assert "dangerouslySetInnerHTML" not in MARK and "innerHTML" not in MARK and "data:image/svg+xml;utf8," in MARK
    assert "<EventMark type={e.type} size={20} lang={lang}/>" in APP
    assert PANEL.count("<EventMark type={v.type} size={16} lang={lang}/>") == 2


def test_ci_draws_them():
    for name in ("'live: 2 events are 2 marks (the speeding-session event is not drawn), the reference one faded'",
                 "'live: the excessive event is the larger mark with a ring'", "'live: speeding is road with its top speed, not a pin; the cornering event is a mark'",
                 "'trip: route, travelled line, start, end and vehicle are drawn (5 shapes) and the event is a mark of its kind'"):
        assert name in CHECK, name
