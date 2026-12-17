"""Sharing a vehicle's live location.

The first version (a public ?live_share= page and /api/v1/public/live-share/{token}, tokens kept in app_settings) was removed in
Phase 8.1 (1 December 2026) and stays removed. On 17 December 2026 the owner asked for it again and confirmed it, knowing it had been
removed: the new version is app/features/location_shares.py (table location_shares). These read the source so the old one cannot
come back and the new one keeps its safeguards.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_APP = ROOT / "backend" / "app"
SHARES = (BACKEND_APP / "features" / "location_shares.py").read_text(encoding="utf-8")
LOGIC = (BACKEND_APP / "location_share_logic.py").read_text(encoding="utf-8")


def _sources(folder, suffixes, skip=()):
    for path in sorted(folder.rglob("*")):
        if path.suffix in suffixes and not any(part in skip for part in path.parts):
            yield path


def test_the_old_share_link_does_not_come_back():
    hits = [str(p.relative_to(ROOT)) for p in _sources(BACKEND_APP, {".py"}, skip=("migrations", "__pycache__"))
            if "live-share" in p.read_text(encoding="utf-8") or "live_share:" in p.read_text(encoding="utf-8")]
    assert hits == [], f"the old live-share code is back in: {hits}"


def test_live_tracking_keeps_position_requests_only():
    source = (BACKEND_APP / "features" / "live_tracking.py").read_text(encoding="utf-8")
    assert "/api/v1/fleet/live-snapshot" in source
    assert "/api/v1/fleet/live-position-request/{vehicle_id}" in source
    assert "/api/v1/public/" not in source, "live tracking must not expose a public route"


def test_the_new_links_keep_their_safeguards():
    assert "secret_hash=rules.secret_hash(secret)" in SHARES and "secret=" not in SHARES.split("LocationShare(")[1].split(")")[0]
    assert "return secrets.token_urlsafe(24)" in LOGIC and "HOURS = (1, 4, 24)" in LOGIC and "UNTIL_TRIP_END_CAP_HOURS = 24" in LOGIC
    assert "'driver_name': driver_name if show_driver and driver_name else None" in LOGIC
    assert "if show_speed and point.get('speed_kmh') is not None else None" in LOGIC
    assert "if privacy or point is None:\n        return view" in LOGIC
    assert "evaluate('location_share_view', -share.id)" in SHARES
    assert "audit(db, 'location_share.create'" in SHARES and "audit(db, 'location_share.stop'" in SHARES
