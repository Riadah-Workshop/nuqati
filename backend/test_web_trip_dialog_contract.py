"""Historical tracking: the trips table and the trip dialog (web/src/TripsTable.tsx, TripDialog.tsx, tripDialogUi.ts, trip-dialog.css, App.tsx).

No browser needed: these read the source. They keep the screen wired to routes that exist, keep the dialog's list of event names equal to
what the server can store (an event kind the dialog does not know would show as raw text), keep the dialog from fetching anything on its
own, keep the safeguards on deleting a trip, and make sure the three blocks it replaced (recorded journeys, journey playback, detailed
register) do not come back as separate pieces. The helpers are tested in plain Node (web/tests/trip_dialog.test.ts); the screens run in
real Chrome in the "Web UI in a real browser" workflow (web/scripts/check-trip-dialog.mjs).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "web" / "src"
APP = (SRC / "App.tsx").read_text(encoding="utf-8")
DIALOG = (SRC / "TripDialog.tsx").read_text(encoding="utf-8")
TABLE = (SRC / "TripsTable.tsx").read_text(encoding="utf-8")
LOGIC = (SRC / "tripDialogUi.ts").read_text(encoding="utf-8")
MAP = (SRC / "TripLiveMap.tsx").read_text(encoding="utf-8")
TRIPS = (ROOT / "backend" / "app" / "features" / "trips.py").read_text(encoding="utf-8")
SETTINGS = (ROOT / "backend" / "app" / "features" / "fleet_settings.py").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github" / "workflows" / "web-ui-browser.yml").read_text(encoding="utf-8")
ALL_CSS = {path.name: path.read_text(encoding="utf-8") for path in SRC.glob("*.css")}


def _dialog_event_kinds() -> dict[str, str]:
    block = LOGIC[LOGIC.index("const EVENTS"):LOGIC.index("export function eventLabel")]
    return dict(re.findall(r"^\s{2}([a-z_]+): \{ en: '[^']+', ar: '[^']+', unit: '([a-z]*)' \}", block, flags=re.M))


def _server_event_kinds() -> set[str]:
    settings = re.search(r"EVENT_KINDS = \(([^)]*)\)", SETTINGS)
    assert settings, "EVENT_KINDS not found in fleet_settings.py"
    safety = re.search(r"kinds=\{([^}]*)\}", TRIPS)
    assert safety, "the kinds of sync_mobile_safety_event not found in trips.py"
    return set(re.findall(r"'([a-z_]+)'", settings.group(1))) | set(re.findall(r"'([a-z_]+)'", safety.group(1)))


def test_the_dialog_names_every_event_kind_the_server_can_store_and_nothing_else():
    known = _dialog_event_kinds()
    server = _server_event_kinds()
    assert server <= set(known), f"kinds the server stores that the dialog cannot name: {sorted(server - set(known))}"
    assert set(known) <= server, f"kinds the dialog names that the server never stores: {sorted(set(known) - server)}"


def test_harsh_values_are_read_in_km_per_hour_per_second_like_the_configuration_screen():
    # the server keeps m/s²; the configuration screen shows (and takes) km/h/s = m/s² x 3.6, so the dialog must show the same number
    configuration = re.search(r"'km/h/s',([\d.]+),", APP)
    assert configuration, "the configuration screen no longer shows harsh values in km/h/s"
    assert f"* {configuration.group(1)})" in LOGIC, "the dialog converts harsh values with another factor than the configuration screen"
    kinds = _dialog_event_kinds()
    for kind in ("harsh_acceleration", "excessive_harsh_acceleration", "harsh_braking", "excessive_harsh_braking", "harsh_cornering"):
        assert kinds[kind] == "kmhs", kind
    for kind in ("speeding_session", "excessive_speeding_session"):
        assert kinds[kind] == "sec", f"{kind} stores a length of time in seconds"


def test_the_three_old_blocks_are_gone_and_the_page_uses_one_table_and_one_dialog():
    assert "import TripDialog from './TripDialog'" in APP and "import TripsTable from './TripsTable'" in APP
    assert "<TripsTable" in APP and "<TripDialog" in APP
    assert "TripLiveMap" not in APP, "the map belongs to the dialog; the page must not draw a second one"
    for old in ("nuqati-history-workspace", "nuqati-history-sidebar", "nuqati-history-map-panel", "nuqati-history-playbar", "nuqati-history-register", "nuqati-history-trip-card"):
        assert old not in APP, f"{old} came back in App.tsx"
        for name, css in ALL_CSS.items():
            assert old not in css, f"{old} is still styled in {name}"
    assert "Journey playback" not in APP and "Detailed trip register" not in APP and "Recorded journeys" not in APP


def test_the_dialog_and_the_table_never_fetch_or_store_anything_themselves():
    for name, source in (("TripDialog.tsx", DIALOG), ("TripsTable.tsx", TABLE), ("tripDialogUi.ts", LOGIC)):
        for forbidden in ("fetch(", "request(", "XMLHttpRequest", "localStorage", "sessionStorage", "VITE_API"):
            assert forbidden not in source, f"{name} uses {forbidden}: App.tsx loads the data and passes it in"


def test_the_map_frame_still_runs_scripts_only_inside_its_sandbox():
    assert MAP.count('sandbox="allow-scripts"') == 2 and "allow-same-origin" not in MAP, "the map frame must stay a sandbox without access to the page"


def test_every_call_the_history_screen_makes_is_a_route_that_exists():
    calls = (
        "`/api/v1/fleet/trips/${id}/route`",                          # open a trip / draw a comparison trip
        "`/api/v1/fleet/trips/${selectedTripId}/route`",              # refresh of a trip that is still running
        "`/api/v1/fleet/trips/${tripId}`",                            # delete a trip
        "`/api/v1/fleet/trips/${tripId}/events/${eventId}`",          # delete an event
    )
    for call in calls:
        assert call in APP, f"App.tsx no longer calls {call}"
    for route in (
        "@app.get('/api/v1/fleet/trips/{trip_id}/route')", "@app.delete('/api/v1/fleet/trips/{trip_id}')",
        "@app.delete('/api/v1/fleet/trips/{trip_id}/events/{event_id}')", "@app.get('/api/v1/fleet/trips/search')",
    ):
        assert route in TRIPS, f"the server lost {route}"


def test_deleting_a_trip_keeps_its_safeguards():
    # the typed trip number and the written reason are asked for in App.tsx, and only people who may delete are offered the button
    delete = APP[APP.index("async function deleteTripFromWeb"):APP.index("async function deleteTripEvent")]
    assert "window.prompt" in delete and "confirm_trip_id" in delete and "reason.trim().length<8" in delete
    assert "canDeleteTrip=me?.role==='super_admin'||me?.role==='company_admin'" in APP
    assert "const canDeleteHere = props.canDelete && !running" in DIALOG, "an active trip must not be deletable from the dialog"
    assert "props.onDelete && !running" in TABLE, "an active trip must not be deletable from the table"
    assert "onDelete={canDeleteTrip?" in APP and "canDelete={canDeleteTrip}" in APP, "the permission must come from the signed-in role"


def test_the_dialog_is_a_proper_modal():
    assert 'role="dialog"' in DIALOG and 'aria-modal="true"' in DIALOG and "aria-labelledby" in DIALOG
    assert "'Escape'" in DIALOG and "'Tab'" in DIALOG, "Esc and the Tab loop are part of the dialog"
    assert "setAttribute('inert'" in DIALOG and "removeAttribute('inert'" in DIALOG, "the page behind must be made inert while it is open and released when it closes"
    assert "opener.focus()" in DIALOG, "focus must go back to what opened it"


def test_the_comparison_limit_is_the_same_on_the_page_and_in_the_dialog():
    limit = re.search(r"export const MAX_COMPARE = (\d+)", LOGIC)
    assert limit, "MAX_COMPARE is not exported"
    assert f"Object.keys(historyRoutes).length>={limit.group(1)}" in APP, "App.tsx limits the comparison routes differently from the dialog"


def test_the_browser_check_runs_in_ci():
    assert "node scripts/check-trip-dialog.mjs" in WORKFLOW
    assert (ROOT / "web" / "scripts" / "check-trip-dialog.mjs").exists() and (ROOT / "web" / "scripts" / "trip-dialog-harness.jsx").exists()


def test_the_trip_route_is_coloured_by_speed_with_the_bands_of_the_live_map():
    """December 2026, asked for: the trip window of Historical Tracking shows speed colours like Live Tracking and Passenger Trips."""
    assert "import { SPEED_BANDS, speedRuns } from './speedBands';" in MAP
    assert "runs:speedRuns(route.points.filter(" in MAP
    assert "for(const run of data.runs||[])L.polyline(run.path,{color:run.color,weight:5,opacity:.95,interactive:false}).addTo(map);" in MAP
    assert "L.polyline(coords,{color:'#2563eb',weight:5,opacity:.8})" not in MAP, "the single blue line is gone"
    assert "L.polyline(coords,{color:'#fff',weight:8,opacity:.9,interactive:false}).addTo(map);" in MAP, "a white casing keeps the colours readable on any map"
    # playback: what was driven is a halo under the colours, so they stay visible while it plays
    assert "map.createPane('driven').style.zIndex='350';" in MAP and "{pane:'driven',color:'#a5d84c',weight:13," in MAP
    assert '<div class="bands"' in MAP, "the legend"
    assert "body.has-route .bands{display:flex}" in MAP
    bands = (SRC / "speedBands.ts").read_text(encoding="utf-8")
    assert "import " not in bands, "plain Node runs its tests"
