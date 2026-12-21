"""Live Tracking: the selected vehicle's panel, its trail on the map and follow (December 2026). Source checks; the arithmetic is tested
in web/tests/live_tracking.test.ts and CI draws a trail in the real map frame."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")
MAP = (WEB / "src" / "LiveFleetMap.tsx").read_text(encoding="utf-8")
PANEL = (WEB / "src" / "LiveVehiclePanel.tsx").read_text(encoding="utf-8")
UI = (WEB / "src" / "liveTrackingUi.ts").read_text(encoding="utf-8")
CHECK = (WEB / "scripts" / "check-map-frames.mjs").read_text(encoding="utf-8")


def test_the_panel_opens_for_the_selected_vehicle_and_only_then():
    assert "{selectedLivePosition&&<LiveVehiclePanel key={selectedLivePosition.vehicle_id}" in APP
    assert APP.index("const displayedLiveVehicleId=") < APP.index("const selectedLivePosition=displayedLiveVehicleId!==null?"), "used after it is defined"
    assert "onClose={()=>setLiveVehicleId(null)}" in APP
    assert "setHistoryVehicleId(String(selectedLivePosition.vehicle_id));setTab('historical-tracking');" in APP


def test_it_uses_the_two_endpoints_the_dashboard_already_had():
    # since 21 December 2026 the panel reads the VEHICLE's own trips (its tracker's when it has one, its driver's phone trips when
    # not: features/vehicle_trips.py), and each trip's route where the server says it is
    assert "`/api/v1/fleet/vehicle-trips/search?${q}`" in PANEL and "`/api/v1/fleet/trips/search?${q}`" not in PANEL
    assert "loader.current(shownTripPath)" in PANEL and "shownTripPath = shownTrip?tripRoutePath(shownTrip):''" in PANEL
    assert "export function tripRoutePath(trip:{id:number;route_path?:string}):string{ return trip.route_path||`/api/v1/fleet/trips/${trip.id}/route`; }" in UI
    assert "if(companyId)q.set('company_id',companyId);" in PANEL
    # today's trips about once a minute; the route at every refresh only while the trip is running
    assert "if(Date.now()-tripsAt.current<55000)return;" in PANEL
    assert "},[shownTripId,shownTripActive?refreshKey:0]);" in PANEL
    assert "trips.find(t=>t.status==='active')||trips[trips.length-1]" in PANEL


def test_the_arithmetic_file_can_be_tested_without_the_screen():
    imports = [line for line in UI.splitlines() if line.startswith("import ")]
    assert imports == ["import type { LiveTrail } from './LiveFleetMap';"], imports


def test_follow_belongs_to_one_vehicle_and_ends_when_the_map_is_moved_by_hand():
    assert "useEffect(()=>{setLiveFollow(false);setLiveTrail(null);setLiveReplay(null);},[displayedLiveVehicleId]);" in APP
    assert "onFollowOff={()=>setLiveFollow(false)}" in APP
    assert "map.on('dragstart',function(){if(following){following=false;" in MAP and "{type:'nq-live-follow-off'}" in MAP
    assert "else if(following)map.panTo(chosen.at," in MAP
    assert "follow:Boolean(follow&&selectedVehicleId)" in MAP and "trail:trail?{tripId" in MAP


def test_the_trail_is_coloured_by_speed_and_redrawn_only_when_it_changes():
    assert "function band(kmh){return !num(kmh)||kmh<40?'#38bdf8':kmh<80?'#22a565':kmh<120?'#f59e0b':'#e11d48'}" in MAP
    assert "if(key===trailKey)return;" in MAP and "document.body.classList.toggle('has-trail',pts.length>1)" in MAP
    assert "useEffect(()=>()=>{trail.current(null);},[]);" in PANEL, "closing the panel removes the trail"
    assert "'live: the trail is a white line, 3 coloured stretches, the start and the speeding stretch (6 shapes)'" in CHECK


def test_the_outside_link_cannot_reach_back_into_the_dashboard():
    link = PANEL[PANEL.index("https://www.google.com/maps?q="):]
    link = link[:link.index("</a>")]
    assert 'target="_blank" rel="noopener noreferrer"' in link
