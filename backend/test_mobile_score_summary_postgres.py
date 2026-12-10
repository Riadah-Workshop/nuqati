"""Live checks of the driver's own monthly score (the iPhone widget's source) on a real PostgreSQL database.
Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_mobile_score_summary_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.features.scoring import month_start_utc  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

SUMMARY = '/api/v1/mobile/score-summary'


@pytest.fixture
def world(class_world):
    made = []
    class_world['summary_trips'] = made

    def clean():
        with SessionLocal() as db:
            db.execute(text("DELETE FROM mobile_safety_observation WHERE event_id LIKE 'summary-test-%'"))
            if made:
                db.execute(text('DELETE FROM trips WHERE id = ANY(:t)'), {'t': made})
            db.commit()
    yield class_world
    clean()


def drive(world, tag, started, km=100.0, minutes=60):
    with SessionLocal() as db:
        trip = db.execute(text("""INSERT INTO trips (company_id, driver_id, vehicle_id, started_at, ended_at, distance_km, status)
                                  VALUES (:c, :d, :v, :s, :e, :k, 'completed') RETURNING id"""),
                          {'c': world['company_a'], 'd': world[tag]['id'], 'v': world['veh_lv' if tag == 'lv' else 'veh_hv'], 's': started,
                           'e': started + timedelta(minutes=minutes), 'k': km}).scalar_one()
        db.commit()
    world['summary_trips'].append(trip)
    return trip


def test_the_first_moment_of_the_month_is_midnight_in_riyadh():
    assert month_start_utc(datetime(2026, 12, 10, 5, 0, tzinfo=timezone.utc)) == datetime(2026, 11, 30, 21, 0, tzinfo=timezone.utc)
    # 22:00 UTC on the last day of November is already December in Riyadh
    assert month_start_utc(datetime(2026, 11, 30, 22, 0, tzinfo=timezone.utc)) == datetime(2026, 11, 30, 21, 0, tzinfo=timezone.utc)
    assert month_start_utc(datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)) == datetime(2026, 10, 31, 21, 0, tzinfo=timezone.utc)


def test_the_driver_sees_his_own_month_and_newest_trip(world):
    now = datetime.now(timezone.utc)
    start = month_start_utc(now)
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        before = client.get(SUMMARY, headers=lv)
        assert before.status_code == 200, before.text
        base_trips, base_km = before.json()['trips'], before.json()['distance_km']

        # two trips this month (the second is the newest), one last month, and another driver's trip
        older = max(start + timedelta(minutes=1), now - timedelta(hours=6))
        drive(world, 'lv', older, km=80)
        newest = drive(world, 'lv', now - timedelta(hours=2), km=120)
        drive(world, 'lv', start - timedelta(days=2), km=500)
        drive(world, 'hv', now - timedelta(hours=3), km=70)
        with SessionLocal() as db:   # one phone use during the newest trip: 2 points off that trip and off the month
            db.execute(text("""INSERT INTO mobile_safety_observation (event_id, company_id, driver_id, event_type, speed_kmh, observed_at)
                               VALUES (:id, :c, :d, 'phone_text_driving', 60, :at)"""),
                       {'id': f'summary-test-{world["suffix"]}', 'c': world['company_a'], 'd': world['lv']['id'], 'at': now - timedelta(hours=1, minutes=30)})
            db.commit()

        reply = client.get(SUMMARY, headers=lv)
        assert reply.status_code == 200, reply.text
        got = reply.json()
        local = now + timedelta(hours=3)
        assert got['month'] == f'{local.year:04d}-{local.month:02d}'
        assert got['trips'] == base_trips + 2 and got['distance_km'] == round(base_km + 200, 1), 'last month and the other driver are not counted'
        assert got['score_model'] == 'legacy_100' and got['score_direction'] == 'higher_is_better'
        assert got['last_trip']['trip_id'] == newest and got['last_trip']['score'] == 98 and got['last_trip']['rag'] == 'green'
        assert got['score'] is not None and got['score'] <= 98 and got['rag'] in ('green', 'amber', 'red')
        assert set(got) == {'month', 'score', 'rag', 'score_model', 'score_direction', 'trips', 'distance_km', 'last_trip'}

        # only a driver's phone: a manager has no score of his own, and nobody reads without signing in
        assert client.get(SUMMARY, headers=staff(client, world['manager_a'])).status_code in (403, 404)
        assert client.get(SUMMARY).status_code == 401
