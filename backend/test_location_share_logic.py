"""Shared location links, the rules without a database (app/location_share_logic.py; the owner, 17 December 2026)."""
from datetime import datetime, timedelta, timezone

from app import location_share_logic as s

NOW = datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)


def test_secret_expiry_and_checks():
    secret = s.new_secret()
    assert len(secret) == 32 and s.plausible_secret(secret) and s.secret_hash(secret) != secret and len(s.secret_hash(secret)) == 64
    assert not s.plausible_secret('short') and not s.plausible_secret('a' * 30 + '/..')
    assert s.expiry(NOW, 4, False) == NOW + timedelta(hours=4) and s.expiry(NOW, None, True) == NOW + timedelta(hours=24)
    assert s.create_problem(2, False, True) and s.create_problem(None, True, False) and s.create_problem(24, False, False) is None
    assert s.state_of(NOW, NOW + timedelta(hours=1), True, False) == 'stopped'
    assert s.state_of(NOW, NOW + timedelta(hours=1), False, True) == 'ended'
    assert s.state_of(NOW, NOW, False, False) == 'expired' and s.state_of(NOW, NOW + timedelta(seconds=1), False, False) == 'live'


def test_what_the_link_shows():
    point = {'latitude': 24.7136123, 'longitude': 46.6753456, 'accuracy_m': 12.4, 'speed_kmh': 63.0, 'recorded_at': NOW - timedelta(seconds=20)}
    base = dict(plate='6200 RSA', make_model='Hilux', company='Riadah', expires_at=NOW + timedelta(hours=1), now=NOW, driver_name='Ali')
    hidden = s.public_view(point=point, privacy=False, show_driver=False, show_speed=False, **base)
    assert hidden['driver_name'] is None and hidden['position']['speed_kmh'] is None and hidden['motion'] == 'moving'
    assert hidden['position']['latitude'] == 24.713612 and hidden['position']['age_seconds'] == 20
    shown = s.public_view(point=point, privacy=False, show_driver=True, show_speed=True, **base)
    assert shown['driver_name'] == 'Ali' and shown['position']['speed_kmh'] == 63
    private = s.public_view(point=point, privacy=True, show_driver=True, show_speed=True, **base)
    assert private['position'] is None and private['privacy'] is True
    old = s.public_view(point={**point, 'recorded_at': NOW - timedelta(minutes=9)}, privacy=False, show_driver=False, show_speed=False, **base)
    assert old['motion'] == 'stale' and old['position'] is not None
    assert s.motion(1.0, 10) == 'stopped' and s.motion(3.0, 10) == 'unknown' and s.motion(None, None) == 'unknown'
