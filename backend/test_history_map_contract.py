"""Historical Tracking on a map (December 2026): the two server reads and the dashboard's Map view. Source checks; the arithmetic is
tested in test_area_search.py and web/tests/live_tracking.test.ts, and CI draws the frame."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = (ROOT / "backend" / "app" / "features" / "history_map.py").read_text(encoding="utf-8")
MAIN = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
APP = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
VIEW = (ROOT / "web" / "src" / "HistoryExplorer.tsx").read_text(encoding="utf-8")
MAP = (ROOT / "web" / "src" / "LiveFleetMap.tsx").read_text(encoding="utf-8")
CHECK = (ROOT / "web" / "scripts" / "check-map-frames.mjs").read_text(encoding="utf-8")


def test_both_reads_are_registered_rate_limited_and_closed_to_drivers():
    assert "from .features import history_map" in MAIN
    assert API.count("dependencies=[Depends(rate_limit('report'))]") == 2
    assert "ROLES = ('super_admin', 'company_admin', 'fleet_manager', 'representative')" in API and "'driver'" not in API


def test_one_company_only_chosen_as_every_list_is():
    helper = API[API.index("def _company("):API.index("@app.get('/api/v1/fleet/events-map'")]
    assert "allow(user, *ROLES)" in helper and "cid = chosen_company(user, company_id)" in helper and "scope(user, cid)" in helper
    assert API.count("cid = _company(user, company_id)") == 2
    assert "user.role" not in API, "no role test by hand"
    events = API[API.index("def fleet_events_map("):API.index("@app.get('/api/v1/fleet/passed-through'")]
    assert "DrivingEvent.company_id == cid, Trip.company_id == cid" in events
    area = API[API.index("def fleet_passed_through("):]
    assert "select(Trip.id).where(Trip.company_id == cid," in area and "DriverLocation.trip_id.in_(trips)" in area
    assert "Trip.id.in_({v['trip_id'] for v in found}), Trip.company_id == cid" in area


def test_the_reads_are_bounded():
    assert "EVENTS_MAX_DAYS, EVENTS_MAX = 92, 5000" in API and "AREA_MAX_DAYS, AREA_MAX_POINTS = 7, 200000" in API
    assert ".limit(EVENTS_MAX + 1)" in API and ".limit(AREA_MAX_POINTS + 1)" in API
    assert "not 50 <= radius_m <= 5000" in API and "'Timezone offsets required'" in API
    assert "DrivingEvent.event_type.not_like('%\\\\_session', escape='\\\\')" in API


def test_the_trips_view_is_untouched_and_the_map_view_waits_for_a_company():
    page = APP[APP.index("{tab==='historical-tracking'&&<section"):APP.index("{tab==='overview' && <>")]
    assert "{historyView==='trips'&&<>" in page and "<TripsTable " in page and "<TripDialog " in page
    assert "{historyView==='map'&&((me.role!=='super_admin'||Boolean(reportCompany))" in page
    assert "<HistoryExplorer key={reportCompany}" in page, "another company starts the view again"
    assert "String(v.company_id)===reportCompany" in page[page.index("<HistoryExplorer"):page.index("{historyView==='trips'&&<>")]


def test_the_view_uses_the_live_map_frame_and_the_shared_marks():
    assert "<LiveFleetMap lang={lang} positions={[]}" in VIEW and "import EventMark from './EventMark';" in VIEW
    # the day is the VEHICLE's own trips since 21 December 2026 (its tracker's when it has one): features/vehicle_trips.py
    assert "await loader.current(tripRoutePath(t)) as Route" in VIEW
    for path in ("`/api/v1/fleet/vehicle-trips/search?${q}`", "`/api/v1/fleet/events-map?${q}`", "`/api/v1/fleet/passed-through?${q}`"):
        assert path in VIEW, path
    assert "if(companyId)q.set('company_id',companyId);" in VIEW
    assert "dangerouslySetInnerHTML" not in VIEW and "innerHTML" not in VIEW


def test_the_frame_fits_a_page_without_vehicles_and_draws_stops_and_the_area():
    assert "trail:trail?{tripId" in MAP, "a route is drawn whenever one is given"
    for piece in ("function drawStops(stops){", "function drawArea(area){", "if(!pts.length){pts=lastTrail.slice();",
                  "document.body.classList.toggle('no-vehicles',!(d.positions||[]).length)"):
        assert piece in MAP, piece
    assert "'history: 2 numbered stops, the idle one marked'" in CHECK
