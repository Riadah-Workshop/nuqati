"""Live checks that phone use while driving takes 2 points each off the 100-point safety score, on a real PostgreSQL database.
Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_phone_use_score_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.features.scoring import PHONE_USE_POINTS, calculate_safety_score, phone_use_in_trips, score_policy  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401


@pytest.fixture
def world(class_world):
    made = {'trips': []}
    class_world['phone_use_made'] = made
    yield class_world
    with SessionLocal() as db:
        db.execute(text("DELETE FROM mobile_safety_observation WHERE event_id LIKE 'pu-score-test-%'"))
        if made['trips']:
            db.execute(text('DELETE FROM trips WHERE id = ANY(:t)'), {'t': made['trips']})
        db.commit()


def drive(world, tag, started, hours=2.95, km=100.0):
    with SessionLocal() as db:
        trip = db.execute(text("""INSERT INTO trips (company_id, driver_id, vehicle_id, started_at, ended_at, distance_km, status)
                                  VALUES (:c, :d, :v, :s, :e, :k, 'completed') RETURNING id"""),
                          {'c': world['company_a'], 'd': world[tag]['id'], 'v': world['veh_lv' if tag == 'lv' else 'veh_hv'], 's': started,
                           'e': started + timedelta(hours=hours), 'k': km}).scalar_one()
        db.commit()
    world['phone_use_made']['trips'].append(trip)
    return trip


def observe(world, tag, kind, at, name):
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO mobile_safety_observation (event_id, company_id, driver_id, event_type, speed_kmh, observed_at)
                           VALUES (:id, :c, :d, :k, 60, :at)"""),
                   {'id': f'pu-score-test-{world["suffix"]}-{name}', 'c': world['company_a'], 'd': world[tag]['id'], 'k': kind, 'at': at})
        db.commit()


def risk_row(client, headers, driver_id):
    reply = client.get('/api/v1/fleet/phase4/risk?period=daily', headers=headers)
    assert reply.status_code == 200, reply.text
    return next(row for row in reply.json()['drivers'] if row['driver_id'] == driver_id)


def test_each_phone_use_during_a_trip_takes_two_points_off_the_hundred(world):
    now = datetime.now(timezone.utc)
    started = now - timedelta(hours=3)
    trip = drive(world, 'lv', started)
    driver = world['lv']['id']
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        before = risk_row(client, admin, driver)
        assert before['score_model'] == 'legacy_100' and before['score'] is not None
        assert before['score_breakdown']['categories']['phone_use'] == 0 and before['score_breakdown']['deductions']['phone_use'] == 0

        observe(world, 'lv', 'phone_call_driving', started + timedelta(minutes=10), 'call')
        observe(world, 'lv', 'phone_text_driving', started + timedelta(minutes=20), 'text')
        observe(world, 'lv', 'possible_camera_use_driving', started + timedelta(minutes=30), 'camera')
        # not counted: outside any trip, another driver's phone, and a kind that is not phone use
        observe(world, 'lv', 'phone_text_driving', started - timedelta(hours=1), 'before-the-trip')
        observe(world, 'hv', 'phone_call_driving', started + timedelta(minutes=10), 'another-driver')
        observe(world, 'lv', 'something_else', started + timedelta(minutes=40), 'another-kind')

        after = risk_row(client, admin, driver)
        assert after['score_breakdown']['categories']['phone_use'] == 3
        assert after['score_breakdown']['deductions']['phone_use'] == 3 * PHONE_USE_POINTS == 6
        assert after['score'] == before['score'] - 6
        # the driving events' own deductions are as they were
        assert {k: v for k, v in after['score_breakdown']['deductions'].items() if k != 'phone_use'} == \
               {k: v for k, v in before['score_breakdown']['deductions'].items() if k != 'phone_use'}

        # the driver sees the same official score for the trip in the app
        recent = client.get('/api/v1/mobile/trips/recent-scores', headers=driver_login(client, world, 'lv'))
        assert recent.status_code == 200, recent.text
        mine = next(row for row in recent.json()['trips'] if row['trip_id'] == trip)
        assert mine['categories']['phone_use'] == 3 and mine['deductions']['phone_use'] == 6 and mine['score'] == 94


def test_the_score_never_goes_below_zero_and_a_short_distance_still_has_no_score(world):
    with SessionLocal() as db:
        policy = score_policy(db, world['company_a'])
    assert calculate_safety_score([], 100, policy, 120, phone_uses=3)['score'] == 94
    assert calculate_safety_score([], 100, policy, 120, phone_uses=60)['score'] == 0
    assert calculate_safety_score([], 100, policy, 120)['deductions']['phone_use'] == 0, 'no database and no trips: nothing counted'
    short = calculate_safety_score([], 1, policy, 120, phone_uses=3)
    assert short['score'] is None and short['categories']['phone_use'] == 3


def test_the_flexible_model_is_not_changed(world):
    flexible = {'enabled': True, 'minimum_distance_km': 20, 'distance_unit_km': 100, 'aggregation': 'weighted_average', 'events': []}
    result = calculate_safety_score([], 1, {}, 120, flexible_policy=flexible, phone_uses=5)
    assert result['score_model'] == 'flexible_rag' and 'phone_use' not in result['categories']


def test_a_phone_use_counts_once_and_only_inside_a_trip_of_the_same_driver():
    start = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
    trips = [SimpleNamespace(driver_id=1, started_at=start, ended_at=start + timedelta(hours=1)),
             SimpleNamespace(driver_id=1, started_at=start + timedelta(minutes=30), ended_at=start + timedelta(hours=2)),   # overlapping
             SimpleNamespace(driver_id=2, started_at=start + timedelta(hours=5), ended_at=None)]
    rows = [(1, start + timedelta(minutes=45)),            # inside both of driver 1's trips: once
            (1, start - timedelta(minutes=1)),             # the phone's clock a minute early: inside the allowance
            (1, start + timedelta(hours=3)),               # after the trips
            (2, start + timedelta(minutes=45)),            # driver 2 was not driving then
            (2, (start + timedelta(hours=5, minutes=5)).replace(tzinfo=None)),   # a time with no zone is read as UTC; the trip is still open
            (3, start + timedelta(minutes=45))]            # a driver with no trips
    assert phone_use_in_trips(rows, trips, now=start + timedelta(hours=6)) == 3
    assert phone_use_in_trips(rows, []) == 0 and phone_use_in_trips([], trips) == 0
