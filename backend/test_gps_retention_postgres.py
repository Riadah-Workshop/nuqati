"""Live checks of the GPS clean-up (app/gps_retention.py) on a real PostgreSQL database: off unless set, a dry run counts and deletes
nothing, a real run deletes the points and receipts of old trips and old tracker points and nothing else, and it leaves an audit row
without a place. Uses the companies of test_class_thresholds_postgres.py. Its trips are dated 2020 and the runs are told "now" is
1 December 2020, so nothing else in the test database is old enough to be touched.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_gps_retention_postgres.py

Skipped when the variable is not set."""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from sqlalchemy import text  # noqa: E402

from app.gps_retention import purge_old_gps  # noqa: E402
from app.models import DriverLocation, Trip  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, world as class_world  # noqa: E402,F401

NOW = datetime(2020, 12, 1, 12, 0, tzinfo=timezone.utc)
OLD = datetime(2020, 3, 1, 10, 0, tzinfo=timezone.utc)      # more than 120 days before NOW
RECENT = datetime(2020, 11, 20, 10, 0, tzinfo=timezone.utc)  # less than 120 days before NOW


def _trip(db, world, started, status='completed'):
    trip = Trip(company_id=world['company_a'], driver_id=world['lv']['id'], vehicle_id=world['veh_lv'], status=status,
                started_at=started, ended_at=None if status == 'active' else started + timedelta(minutes=30), distance_km=5.0)
    db.add(trip)
    db.flush()
    for i in range(3):
        at = started + timedelta(seconds=10 * i)
        db.add(DriverLocation(company_id=world['company_a'], driver_id=world['lv']['id'], trip_id=trip.id, latitude=26.28 + i / 1000,
                              longitude=50.20, accuracy_m=5.0, speed_kmh=40.0, recorded_at=at))
        db.execute(text('INSERT INTO mobile_gps_sample_receipts (trip_id, sample_id, captured_at) VALUES (:t, :s, :c)'),
                   {'t': trip.id, 's': f'gps-retention-{trip.id}-{i}', 'c': at})
    return trip.id


@pytest.fixture
def world(class_world):
    """An old finished trip, a recent finished trip and an old trip still marked active, each with three points and three receipts;
    a tracker on the LV vehicle with one old and one recent point."""
    out = dict(class_world)
    with SessionLocal() as db:
        out['old_trip'] = _trip(db, class_world, OLD)
        out['recent_trip'] = _trip(db, class_world, RECENT)
        out['active_trip'] = _trip(db, class_world, OLD, status='active')
        device = db.execute(text('''INSERT INTO telematics_devices (company_id, vehicle_id, vendor, model, imei)
            VALUES (:c, :v, 'teltonika', 'FMC130', :i) RETURNING id'''),
            {'c': class_world['company_a'], 'v': class_world['veh_lv'], 'i': '35' + ''.join(str(secrets.randbelow(10)) for _ in range(13))}).scalar_one()
        for at in (OLD, RECENT):
            db.execute(text('''INSERT INTO telematics_points (device_id, company_id, vehicle_id, recorded_at, latitude, longitude)
                VALUES (:d, :c, :v, :at, 26.3, 50.2)'''), {'d': device, 'c': class_world['company_a'], 'v': class_world['veh_lv'], 'at': at})
        db.commit()
    yield out
    with SessionLocal() as db:
        db.execute(text('DELETE FROM telematics_points WHERE vehicle_id = :v'), {'v': class_world['veh_lv']})
        db.execute(text('DELETE FROM telematics_devices WHERE vehicle_id = :v'), {'v': class_world['veh_lv']})
        db.commit()


def counts(trip_id):
    with SessionLocal() as db:
        points = db.execute(text('SELECT count(*) FROM driver_locations WHERE trip_id = :t'), {'t': trip_id}).scalar_one()
        receipts = db.execute(text('SELECT count(*) FROM mobile_gps_sample_receipts WHERE trip_id = :t'), {'t': trip_id}).scalar_one()
        kept = db.execute(text('SELECT count(*) FROM trips WHERE id = :t'), {'t': trip_id}).scalar_one()
    return points, receipts, kept


def tracker_points(world):
    with SessionLocal() as db:
        return sorted(row[0] for row in db.execute(text('SELECT recorded_at FROM telematics_points WHERE vehicle_id = :v'),
                                                   {'v': world['veh_lv']}))


def last_audit():
    with SessionLocal() as db:
        row = db.execute(text("SELECT target_id, company_id, detail FROM security_audit WHERE action = 'retention.gps_purge' "
                              "ORDER BY id DESC LIMIT 1")).first()
    return row


def test_unset_empty_or_refused_settings_delete_nothing(world, monkeypatch):
    for value in (None, '', '0', '30', 'twelve months'):
        if value is None:
            monkeypatch.delenv('NUQATI_GPS_RETENTION_DAYS', raising=False)
        else:
            monkeypatch.setenv('NUQATI_GPS_RETENTION_DAYS', value)
        with SessionLocal() as db:
            assert purge_old_gps(db, now=NOW, pause_seconds=0) == {'enabled': False}
    assert counts(world['old_trip']) == (3, 3, 1)
    assert len(tracker_points(world)) == 2


def test_a_period_passed_in_code_is_checked_too(world):
    with SessionLocal() as db, pytest.raises(ValueError):
        purge_old_gps(db, now=NOW, days=30, pause_seconds=0)


def test_a_dry_run_counts_and_deletes_nothing(world):
    with SessionLocal() as db:
        result = purge_old_gps(db, now=NOW, days=120, dry_run=True, pause_seconds=0)
    assert result['enabled'] and result['dry_run'] and result['days'] == 120
    assert result['driver_locations'] >= 3 and result['mobile_gps_sample_receipts'] >= 3 and result['telematics_points'] >= 1
    assert counts(world['old_trip']) == (3, 3, 1)
    assert len(tracker_points(world)) == 2
    target, company, detail = last_audit()
    assert target == 'R1' and company is None and json.loads(detail)['dry_run'] is True


def test_the_setting_from_the_server_deletes_old_points_and_nothing_else(world, monkeypatch):
    monkeypatch.setenv('NUQATI_GPS_RETENTION_DAYS', '120')
    monkeypatch.delenv('NUQATI_GPS_RETENTION_DRY_RUN', raising=False)
    with SessionLocal() as db:
        result = purge_old_gps(db, now=NOW, pause_seconds=0)
    assert result['enabled'] and not result['dry_run'] and result['finished']
    assert result['trips'] >= 1 and result['driver_locations'] >= 3 and result['mobile_gps_sample_receipts'] >= 3
    assert counts(world['old_trip']) == (0, 0, 1), 'the old trip keeps its row, loses its points and receipts'
    assert counts(world['recent_trip']) == (3, 3, 1), 'a trip that ended less than 120 days ago is untouched'
    assert counts(world['active_trip']) == (3, 3, 1), 'a trip still active is never touched, however old'
    assert tracker_points(world) == [RECENT], 'only the tracker point older than 120 days goes'
    target, company, detail = last_audit()
    detail = json.loads(detail)
    assert target == 'R1' and company is None and detail['dry_run'] is False and detail['days'] == 120
    assert detail['before'] == (NOW - timedelta(days=120)).date().isoformat()
    assert not {'lat', 'lng', 'lon', 'latitude', 'longitude'} & set(detail), 'the audit row never holds a place'


def test_a_second_run_finds_nothing_and_writes_no_audit_row(world):
    with SessionLocal() as db:
        purge_old_gps(db, now=NOW, days=120, dry_run=False, pause_seconds=0)
    with SessionLocal() as db:
        before = db.execute(text("SELECT count(*) FROM security_audit WHERE action = 'retention.gps_purge'")).scalar_one()
        again = purge_old_gps(db, now=NOW, days=120, dry_run=False, pause_seconds=0)
        after = db.execute(text("SELECT count(*) FROM security_audit WHERE action = 'retention.gps_purge'")).scalar_one()
    assert again['trips'] == 0 and again['driver_locations'] == 0 and again['telematics_points'] == 0
    assert after == before
