"""Passenger trips and trips the system ends (app/passenger_trips.py): the decisions, without a database, and the wiring by source."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from app import passenger_rules as p

APP = Path(__file__).resolve().parent / "app"
TRIPS = (APP / "features" / "trips.py").read_text(encoding="utf-8")
T0 = datetime(2026, 12, 6, 8, 0, tzinfo=timezone.utc)


def h(hours):
    return T0 + timedelta(hours=hours)


# ---- the odometer ----

def test_marking_a_finished_trip_takes_its_distance_out_and_unmarking_puts_it_back():
    assert p.odometer_change(12.5, True, True, False) == -12.5
    assert p.odometer_change(12.5, False, True, False) == 12.5


def test_a_running_trip_was_never_added_so_nothing_changes():
    assert p.odometer_change(12.5, True, False, False) == 0
    assert p.odometer_change(12.5, False, False, False) == 0


def test_a_reading_typed_after_the_trip_is_the_truth_and_is_not_touched():
    assert p.odometer_change(12.5, True, True, True) == 0
    assert p.odometer_change(None, True, True, False) == 0 and p.odometer_change(-3, True, True, False) == 0


# ---- who may change the mark ----

def test_the_driver_may_change_it_during_the_trip_and_for_ten_minutes_after():
    running = SimpleNamespace(status='active', ended_at=None)
    ended = SimpleNamespace(status='completed', ended_at=h(1))
    assert p.driver_may_change(running, now=h(30))
    assert p.driver_may_change(ended, now=h(1) + timedelta(minutes=9))
    assert not p.driver_may_change(ended, now=h(1) + timedelta(minutes=11))
    assert not p.driver_may_change(SimpleNamespace(status='completed', ended_at=None), now=h(2))


# ---- trips the system ends ----

def test_a_trip_is_stale_after_a_day_with_nothing_received_for_an_hour():
    assert p.is_stale(T0, None, h(25))
    assert not p.is_stale(T0, None, h(23))
    assert not p.is_stale(T0, h(24.5), h(25)), "it began two days ago on the phone but is still uploading"
    assert p.is_stale(T0, h(20), h(25))


def test_it_ends_where_its_record_ends_and_not_after_the_next_trip_began():
    assert p.stale_end_time(T0, device_ended_at=h(1), last_point_at=h(0.9)) == h(1)
    assert p.stale_end_time(T0, last_point_at=h(2)) == h(2)
    assert p.stale_end_time(T0) == T0, "no point at all: it ends when it began"
    assert p.stale_end_time(T0, last_point_at=h(5), next_trip_started_at=h(3)) == h(3)
    assert p.stale_end_time(T0, last_point_at=h(2), next_trip_started_at=h(3)) == h(2)
    assert p.stale_end_time(T0.replace(tzinfo=None), last_point_at=h(2).replace(tzinfo=None)) == h(2), "times stored without a zone are UTC"


# ---- wiring ----

def test_a_passenger_trip_adds_nothing_to_the_odometer_when_it_finishes_or_is_ended():
    assert TRIPS.count("if vehicle.odometer_km is not None and added>0 and not trip.is_passenger:") == 2
    stale = (APP / "passenger_trips.py").read_text(encoding="utf-8")
    assert "if not trip.is_passenger and added > 0:" in stale


def test_every_read_that_scores_reports_or_shows_a_vehicle_leaves_passenger_trips_out():
    expected = {"features/scoring.py": 4, "features/monthly_reports.py": 2, "report_subscriptions.py": 2, "concept_reports.py": 1,
                "features/fleet_overview.py": 1, "features/live_tracking.py": 1, "features/maintenance.py": 1, "features/history_map.py": 2}
    for name, count in expected.items():
        source = (APP / name).read_text(encoding="utf-8")
        assert source.count("REAL_TRIP") - 1 >= count, f"{name}: {source.count('REAL_TRIP') - 1} uses, expected {count}"   # one is the import
    for name in ("features/fleet_overview.py", "features/live_tracking.py"):
        assert "DrivingEvent.trip_id.not_in(select(Trip.id).where(Trip.is_passenger))" in (APP / name).read_text(encoding="utf-8"), name
    assert TRIPS.count("DrivingEvent.trip_id.not_in(select(Trip.id).where(Trip.is_passenger))") == 2, "speeding sessions and the report"
    assert "Trip.is_passenger.is_(False)" in (APP / "vehicle_handover.py").read_text(encoding="utf-8"), "a passenger trip does not hold the car"


def test_the_two_lists_are_never_mixed():
    assert "Trip.is_passenger.is_(passenger))" in TRIPS and "limit:int=500,passenger:bool=False," in TRIPS


def test_the_app_sends_the_mark_with_start_and_finish_and_older_apps_send_nothing():
    assert TRIPS.count("    passenger: bool | None = None\n") == 2
    assert "as_passenger=bool(payload and payload.passenger)" in TRIPS
    assert "if wanted is not None and passenger_trips.driver_may_set(trip,wanted): passenger_trips.set_passenger(db,trip,wanted,'driver')" in TRIPS


def test_the_driver_cannot_overrule_a_manager_and_the_manager_change_is_audited():
    driver = TRIPS[TRIPS.index("def mark_mobile_trip_passenger("):TRIPS.index("def mark_fleet_trip_passenger(")]
    assert "if trip.passenger_set_by=='manager': raise HTTPException(409" in driver and "passenger_trips.driver_may_change(trip)" in driver
    assert "trip.driver_id!=d.id or trip.company_id!=d.company_id" in driver
    manager = TRIPS[TRIPS.index("def mark_fleet_trip_passenger("):TRIPS.index("# The phone says the trip has ended") if "# The phone says the trip has ended" in TRIPS[TRIPS.index("def mark_fleet_trip_passenger("):] else len(TRIPS)]
    manager = manager[:manager.index("return {")]
    assert "allow(user,'super_admin','company_admin','fleet_manager')" in manager and "scope(user,trip.company_id)" in manager
    assert "audit(db,'trip.passenger_mark',actor=user" in manager


def test_the_background_monitor_ends_stale_trips():
    monitor = (APP / "connectivity_alerts.py").read_text(encoding="utf-8")
    assert "close_stale_trips(session)" in monitor and "if rounds % 10 == 1:" in monitor
    assert "trip.last_upload_at=now" in TRIPS


def test_passenger_mode_is_one_way_for_the_driver():
    """December 2026: the driver's app turns it on and never off; a manager puts a mistake right."""
    running = SimpleNamespace(status='active', ended_at=None, is_passenger=False)
    assert p.driver_may_set(running, True) and p.driver_may_set(running, False)
    marked = SimpleNamespace(status='active', ended_at=None, is_passenger=True)
    assert p.driver_may_set(marked, True), 'saying it again changes nothing and is not refused'
    assert not p.driver_may_set(marked, False), 'on stays on'
    just_ended = SimpleNamespace(status='completed', ended_at=h(1), is_passenger=True)
    assert not p.driver_may_set(just_ended, False, now=h(1) + timedelta(minutes=1))
    late = SimpleNamespace(status='completed', ended_at=h(1), is_passenger=False)
    assert not p.driver_may_set(late, True, now=h(1) + timedelta(minutes=11)), 'after the window nothing is taken from the app'
    routes = (Path(__file__).resolve().parent / 'app' / 'features' / 'trips.py').read_text(encoding='utf-8')
    assert routes.count('passenger_trips.driver_may_set(') == 4, 'start retry, finish (both paths) and the button route'
    assert "Passenger mode stays on until this trip is done; a manager can change it" in routes
    assert "passenger_trips.set_passenger(db,trip,payload.passenger,'manager')" in routes, 'the manager can still change it either way'
