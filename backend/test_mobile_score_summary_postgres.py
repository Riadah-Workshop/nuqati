"""Live checks of the driver's own weekly score (the iPhone widget's source) on a real PostgreSQL database.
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

from app.features.scoring import SCORE_SUMMARY_DAYS  # noqa: E402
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


def test_the_driver_sees_his_own_last_seven_days_and_newest_trip(world):
    now = datetime.now(timezone.utc)
    assert SCORE_SUMMARY_DAYS == 7
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        before = client.get(SUMMARY, headers=lv)
        assert before.status_code == 200, before.text
        base_trips, base_km = before.json()['trips'], before.json()['distance_km']

        # two trips in the last 7 days (the second is the newest), one from 8 days ago, and another driver's trip
        drive(world, 'lv', now - timedelta(days=6, hours=20), km=80)
        newest = drive(world, 'lv', now - timedelta(hours=2), km=120)
        drive(world, 'lv', now - timedelta(days=8), km=500)
        drive(world, 'hv', now - timedelta(hours=3), km=70)
        with SessionLocal() as db:   # one phone use during the newest trip: 2 points off that trip and off the week
            db.execute(text("""INSERT INTO mobile_safety_observation (event_id, company_id, driver_id, event_type, speed_kmh, observed_at)
                               VALUES (:id, :c, :d, 'phone_text_driving', 60, :at)"""),
                       {'id': f'summary-test-{world["suffix"]}', 'c': world['company_a'], 'd': world['lv']['id'], 'at': now - timedelta(hours=1, minutes=30)})
            db.commit()

        reply = client.get(SUMMARY, headers=lv)
        assert reply.status_code == 200, reply.text
        got = reply.json()
        assert got['period'] == 'weekly' and got['days'] == 7
        assert got['trips'] == base_trips + 2 and got['distance_km'] == round(base_km + 200, 1), 'the trip of 8 days ago and the other driver are not counted'
        assert got['score_model'] == 'legacy_100' and got['score_direction'] == 'higher_is_better'
        assert got['last_trip']['trip_id'] == newest and got['last_trip']['score'] == 98 and got['last_trip']['rag'] == 'green'
        assert got['score'] is not None and got['score'] <= 98 and got['rag'] in ('green', 'amber', 'red')
        assert set(got) == {'period', 'days', 'score', 'rag', 'score_model', 'score_direction', 'trips', 'distance_km', 'last_trip',
                        'yesterday', 'daily', 'next_refresh_at', 'minimum_distance_km'}

        # only a driver's phone: a manager has no score of his own, and nobody reads without signing in
        assert client.get(SUMMARY, headers=staff(client, world['manager_a'])).status_code in (403, 404)
        assert client.get(SUMMARY).status_code == 401


def test_yesterday_runs_from_5_am_to_5_am_and_the_widget_pass_reads_it(world):
    from app import daily_score_logic as day
    now = datetime.now(timezone.utc)
    start, end, label = day.windows(now)[-1]
    drive(world, 'lv', start + timedelta(hours=1), km=60)          # both in yesterday's 5 AM to 5 AM
    drive(world, 'lv', end - timedelta(hours=1), km=40)
    drive(world, 'lv', start - timedelta(hours=2), km=500)         # the day before
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        body = client.get(SUMMARY, headers=lv).json()
        assert body['yesterday']['date'] == label and len(body['daily']) == 7
        assert body['yesterday']['trips'] >= 2 and body['yesterday']['distance_km'] >= 100 and body['yesterday']['score'] is not None
        each = body['yesterday']['trip_scores']                     # option 2: each trip's own score, the day averaged by distance
        assert len(each) == body['yesterday']['trips'] and all(t['score'] is not None for t in each if t['distance_km'] > 0)
        assert body['daily'][-2]['distance_km'] >= 500 and body['next_refresh_at'] == day.next_refresh(now).isoformat()
        # the widgets' own pass: reads the same answer, nothing else, and stops at sign-out
        widget_pass = client.get('/api/v1/mobile/score-widget-pass', headers=lv).json()['pass']
        w = {'Authorization': 'Bearer ' + widget_pass}
        assert client.get('/api/v1/mobile/score-widget', headers=w).json()['yesterday'] == body['yesterday']
        assert client.get(SUMMARY, headers=w).status_code == 401, 'not a session'
        assert client.get('/api/v1/mobile/me', headers=w).status_code == 401
        assert client.get('/api/v1/mobile/score-widget-pass', headers=staff(client, world['manager_a'])).status_code == 403
        with SessionLocal() as db:                                 # the phone's session ends (sign-out, another phone, released)
            db.execute(text('DELETE FROM driver_device_sessions WHERE user_id = (SELECT user_id FROM driver_accounts WHERE driver_id = :d)'),
                       {'d': world['lv']['id']})
            db.commit()
        assert client.get('/api/v1/mobile/score-widget', headers=w).status_code == 401
