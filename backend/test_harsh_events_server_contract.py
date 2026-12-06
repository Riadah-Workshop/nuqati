"""The server uses app/harsh_events.py for its own harsh events, for a phone's events and for cornering (December 2026). Source checks
(FastAPI is not importable everywhere); the rule itself is tested in test_harsh_events.py."""
from pathlib import Path

APP = Path(__file__).resolve().parent / "app"
TRIPS = (APP / "features" / "trips.py").read_text(encoding="utf-8")
ZONES = (APP / "features" / "geofence_zones.py").read_text(encoding="utf-8")
WEB = (APP.parents[1] / "web" / "src" / "App.tsx").read_text(encoding="utf-8")


def sample():
    return TRIPS[TRIPS.index("def submit_sample("):TRIPS.index("BULK_SAMPLES_MAX = ")]


def phone_event():
    return TRIPS[TRIPS.index("def sync_mobile_safety_event("):TRIPS.index("@app.get('/api/v1/fleet/speeding-sessions')")]


def test_the_servers_own_events_come_from_the_window_not_from_the_phones_number():
    body = sample()
    assert "measured=harsh_events.speed_change_ms2(" in body
    assert "data.acceleration_ms2>=" not in body and "data.acceleration_ms2<=" not in body and "derived" not in body
    assert "measured>=cfg.harsh_accel_ms2" in body and "measured<=-cfg.harsh_brake_ms2" in body
    assert "-measured>=cfg.aggressive_brake_ms2" in body and "measured>=cfg.aggressive_accel_ms2" in body
    # only earlier points of this trip (the last 6 s), oldest first, plus the point being stored
    assert "if p is not row and 0<(captured-utc(p.recorded_at)).total_seconds()<=6" in body
    # no extra read per GPS point: cornering takes its three points from the same read
    assert body.count("order_by(DriverLocation.id.desc()).limit(9)") == 1 and "DriverLocation.recorded_at>=captured-timedelta(seconds=6)" not in body
    assert "phase4_candidates(db,trip,previous,data,captured,newest=newest[:3])" in body
    assert "points=newest if newest is not None else" in ZONES


def test_a_phone_braking_or_acceleration_event_is_checked_against_the_points():
    body = phone_event()
    check = body[body.index("if base in ('harsh_braking','harsh_acceleration'):"):]
    assert "harsh_events.phone_event_stands(" in check
    assert "settings.harsh_brake_ms2 if base=='harsh_braking' else settings.harsh_accel_ms2" in check
    refused = check[check.index("if not stands:"):check.index("# A backend-derived event")]
    # acknowledged (so the phone stops sending it) and not recorded
    assert "INSERT INTO mobile_safety_event_receipts" in refused and "'recorded':False,'reason':'NOT_CONFIRMED_BY_GPS'" in refused
    assert "db.add(DrivingEvent" not in refused
    assert body.index("if base=='speeding' and point.speed_kmh<=settings.speeding_kmh:") < body.index("harsh_events.phone_event_stands(") < body.index("existing=db.scalar(")


def test_one_harsh_incident_per_fifteen_seconds_harsh_and_severe_together():
    body = sample()
    assert "same,wait=(group,'excessive_'+group),harsh_events.REPEAT_S" in body and "same,wait=(kind,),30" in body
    assert "DrivingEvent.event_type.in_(same)" in body and "total_seconds()<wait: continue" in body
    from app import harsh_events
    assert harsh_events.REPEAT_S == 15


def test_cornering_uses_the_shared_rule_and_the_new_defaults():
    block = ZONES[ZONES.index("def phase4_candidates("):]
    assert "harsh_events.corner_ms2(" in block and "_heading_degrees(before" not in block
    assert "cornering_ms2: float = Field(default=4.0,ge=1.5,le=10)" in ZONES
    assert "min_cornering_speed_kmh: float = Field(default=25,ge=5,le=100)" in ZONES
    assert "useState({cornering_ms2:4,min_cornering_speed_kmh:25," in WEB
