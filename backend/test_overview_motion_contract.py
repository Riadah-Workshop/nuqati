"""The Overview's Moving count follows Live Tracking's rules (the owner, 17 December 2026: driving 6200, Moving said 0)."""
from pathlib import Path

APP = Path(__file__).resolve().parent / 'app' / 'features'


def test_overview_and_live_tracking_take_the_same_points():
    overview = (APP / 'fleet_overview.py').read_text(encoding='utf-8')
    live = (APP / 'live_tracking.py').read_text(encoding='utf-8')
    assert 'LIVE_ACCURACY_M = 100' in overview and 'DriverLocation.accuracy_m <= LIVE_ACCURACY_M' in overview
    assert '0 <= accuracy <= LIVE_ACCURACY_M' in overview and 'accuracy_m <= 50' not in overview
    assert '0 <= loc.accuracy_m <= 100' in live and 'age <= 300' in live and 'since = now - timedelta(minutes=5)' in overview
    assert "speed >= 5" in overview and "speed >= 5" in live
