"""Live-location sharing was removed (a manager could create a public link to one vehicle's position).

No database needed: these read the source so the feature cannot come back by accident. The web screen keeps "Request position"
(a manager asks the driver's phone for a fresh position); only the share link, its public page and its stored tokens are gone.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_APP = ROOT / "backend" / "app"
WEB_SRC = ROOT / "web" / "src"
SHARE_WORDS = re.compile(r"live[-_ ]?share", re.IGNORECASE)


def _sources(folder, suffixes, skip=()):
    for path in sorted(folder.rglob("*")):
        if path.suffix in suffixes and not any(part in skip for part in path.parts):
            yield path


def test_no_backend_route_or_code_mentions_live_share():
    # migrations are history (a later one deletes the old rows), so they may name the old rows
    hits = [str(p.relative_to(ROOT)) for p in _sources(BACKEND_APP, {".py"}, skip=("migrations", "__pycache__"))
            if SHARE_WORDS.search(p.read_text(encoding="utf-8"))]
    assert hits == [], f"live-share code is back in: {hits}"


def test_live_tracking_keeps_position_requests_only():
    source = (BACKEND_APP / "features" / "live_tracking.py").read_text(encoding="utf-8")
    assert "/api/v1/fleet/live-snapshot" in source
    assert "/api/v1/fleet/live-position-request/{vehicle_id}" in source
    assert "/api/v1/public/" not in source, "live tracking must not expose a public route"


def test_web_has_no_share_link_screen_or_state():
    hits = [str(p.relative_to(ROOT)) for p in _sources(WEB_SRC, {".tsx", ".ts", ".css"})
            if SHARE_WORDS.search(p.read_text(encoding="utf-8")) or "nuqati-public-live" in p.read_text(encoding="utf-8")]
    assert hits == [], f"the share link screen or style is back in: {hits}"


def test_web_keeps_request_position_button():
    app = (WEB_SRC / "App.tsx").read_text(encoding="utf-8")
    assert "requestNewLivePosition(p.vehicle_id)" in app
    assert "Request position" in app
