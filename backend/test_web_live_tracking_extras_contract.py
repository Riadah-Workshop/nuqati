"""Live Tracking: replay of a past trip, map layers, nearest vehicles, the events list and the wall screen (December 2026, proposal
items 7, 8, 9, 11 and 12). Source checks; the arithmetic is tested in web/tests/live_tracking.test.ts and CI opens the frame."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "src" / "App.tsx").read_text(encoding="utf-8")
MAP = (WEB / "src" / "LiveFleetMap.tsx").read_text(encoding="utf-8")
PANEL = (WEB / "src" / "LiveVehiclePanel.tsx").read_text(encoding="utf-8")
CSS = (WEB / "src" / "live-tracking.css").read_text(encoding="utf-8")
CHECK = (WEB / "scripts" / "check-map-frames.mjs").read_text(encoding="utf-8")
CADDY = (WEB / "Caddyfile").read_text(encoding="utf-8")


def test_replay_moves_one_marker_by_small_messages_and_leaves_the_map_alone():
    assert "else if(d&&d.type==='nq-live-replay')replay(d)" in MAP
    assert "useEffect(()=>{if(ready.current)frame.current?.contentWindow?.postMessage(replayMessage(replay),'*');},[replay]);" in MAP
    payload = MAP[MAP.index("export function liveMapPayload("):MAP.index("// The whole frame as one HTML string")]
    assert "replay" not in payload.replace("'replay'", ""), "the replay position is not part of the big payload"
    assert "window.setInterval(()=>setElapsed(v=>Math.min(duration,v+100*rate)),100)" in PANEL
    assert "if(playing&&elapsed>=duration)setPlaying(false);" in PANEL
    assert "useEffect(()=>()=>{replay.current(null);},[]);" in PANEL, "closing the panel removes the replay marker"
    assert "setLiveFollow(false);setLiveTrail(null);setLiveReplay(null);" in APP


def test_history_is_a_day_of_this_vehicle_and_the_day_is_the_saudi_one():
    assert "max={riyadhDate(Date.now())}" in PANEL and "const from=riyadhDateStart(histDate);" in PANEL
    assert "vehicle_id:String(p.vehicle_id)" in PANEL
    assert "if(mode==='history'){trail.current(histRoute?toLiveTrail(histRoute,words):null);return;}" in PANEL
    assert "onClick={()=>{setMode('history');onFollow(false);}}" in PANEL


def test_satellite_exists_only_with_the_providers_key_and_needs_no_new_permission():
    assert "export const liveMapHasSatellite = Boolean(import.meta.env.VITE_MAPTILER_API_KEY);" in MAP
    assert "{liveMapHasSatellite&&<label>" in APP
    assert "var satellite=KEY?L.tileLayer('https://api.maptiler.com/maps/hybrid/256/{z}/{x}/{y}.jpg?key='" in MAP
    assert "if(name!=='satellite'||!satellite)name='streets';" in MAP
    assert "img-src 'self' data: blob: https:" in CADDY, "tiles are images; nothing else is fetched"
    assert "fetch(" not in MAP and "XMLHttpRequest" not in MAP


def test_nearest_is_a_click_on_the_map_and_the_list_is_put_in_order_of_distance():
    assert "map.on('click',function(e){if(picking){" in MAP and "{type:'nq-live-point',latitude:e.latlng.lat,longitude:e.latlng.lng}" in MAP
    assert "typeof d.latitude==='number'&&typeof d.longitude==='number')point.current?.(d.latitude,d.longitude)" in MAP
    assert "onPoint={(latitude,longitude)=>{setLivePin([latitude,longitude]);setLivePicking(false);" in APP
    assert "return [...rows].sort((a,b)=>far(a)-far(b));" in APP and ":Infinity;" in APP, "vehicles without a position go last"
    assert "distanceText(distanceKm(livePin[0],livePin[1],p.latitude,p.longitude),lang)" in APP


def test_the_events_list_is_the_snapshots_events_and_a_click_goes_to_the_place():
    assert "rows.filter(e=>e.layer==='active'||liveShowPassive)" in APP
    assert "setLiveFocus({latitude:e.latitude,longitude:e.longitude,key:`${e.id}:${Date.now()}`});" in APP
    assert "if(d.focus&&d.focus.key!==focusKey&&num(d.focus.latitude)&&num(d.focus.longitude))" in MAP


def test_the_wall_screen_is_the_browsers_full_screen_and_refits_itself():
    assert "liveSection.current?.requestFullscreen?.()" in APP and "document.exitFullscreen()" in APP
    assert "document.addEventListener('fullscreenchange',changed)" in APP
    assert "${liveWall&&displayedLiveVehicleId===null?liveFetchedAt:''}" in APP, "with nothing selected the map fits all vehicles at every refresh"
    assert ".nq-lt:fullscreen .nq-lt-stage{height:calc(100vh - 74px);min-height:0}" in CSS


def test_ci_draws_the_replay_marker_and_the_pin():
    assert "'live: the replayed vehicle is one blue arrow, apart from the 2 vehicles'" in CHECK
    assert "'live: the nearest-point pin is drawn and the map waits for a click'" in CHECK
