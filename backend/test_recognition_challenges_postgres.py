"""Live checks of challenges, the leaderboard, badges and the cleanest vehicle on a real PostgreSQL database.
Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_recognition_challenges_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

RIYADH = timezone(timedelta(hours=3))
BASE = '/api/v1/recognition/challenges'


def today():
    return datetime.now(RIYADH).date()


@pytest.fixture
def world(class_world):
    companies = [class_world['company_a'], class_world['company_b']]
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM recognition_challenges WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM vehicle_cleaning WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM driver_recognition_prefs WHERE driver_id IN (SELECT id FROM drivers WHERE company_id = ANY(:c))'), {'c': companies})
        db.execute(text('DELETE FROM announcement_recipients WHERE announcement_id IN (SELECT id FROM announcements WHERE company_id = ANY(:c))'), {'c': companies})
        db.execute(text('DELETE FROM announcements WHERE company_id = ANY(:c)'), {'c': companies})
        db.commit()


def drive(world, tag, km, speeding=0, harsh=0):
    """One finished trip yesterday at noon (Riyadh), with its events."""
    started = datetime.combine(today() - timedelta(days=1), datetime.min.time(), tzinfo=RIYADH) + timedelta(hours=12)
    with SessionLocal() as db:
        trip = db.execute(text("""INSERT INTO trips (company_id, driver_id, vehicle_id, started_at, ended_at, distance_km, status)
                                  VALUES (:c, :d, :v, :s, :e, :k, 'completed') RETURNING id"""),
                          {'c': world['company_a'], 'd': world[tag]['id'], 'v': world['veh_lv' if tag == 'lv' else 'veh_hv'], 's': started,
                           'e': started + timedelta(hours=3), 'k': km}).scalar_one()
        for kind, count in (('speeding', speeding), ('harsh_braking', harsh)):
            for n in range(count):
                db.execute(text("""INSERT INTO driving_events (company_id, driver_id, trip_id, event_type, value, recorded_at)
                                   VALUES (:c, :d, :t, :k, 1, :at)"""),
                           {'c': world['company_a'], 'd': world[tag]['id'], 't': trip, 'k': kind, 'at': started + timedelta(minutes=10 + n)})
        db.commit()


def new(client, headers, **changes):
    body = {'name': 'Fewest speeding', 'rule': 'fewest_speeding', 'starts_on': (today() - timedelta(days=5)).isoformat(),
            'ends_on': (today() + timedelta(days=5)).isoformat(), 'reward': 'A day off', 'min_distance_km': 100, **changes}
    return client.post(f'{BASE}/create', json=body, headers=headers)


def test_a_challenge_has_a_live_leaderboard_and_drivers_see_only_their_part(world):
    drive(world, 'lv', 1200)
    drive(world, 'hv', 500, speeding=5, harsh=2)
    drive(world, 'none', 50)
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        lv, hv = driver_login(client, world, 'lv'), driver_login(client, world, 'hv')
        made = new(client, manager)
        assert made.status_code == 201, made.text
        challenge = made.json()
        assert challenge['state'] == 'active' and challenge['days_left'] == 6
        assert new(client, admin, ends_on=(today() - timedelta(days=6)).isoformat()).status_code == 422
        assert new(client, admin, rule='fastest').status_code == 422
        assert new(client, lv).status_code in (401, 403)

        board = client.get(f"{BASE}/{challenge['id']}/board", headers=admin).json()
        assert [(e['driver_id'], e['rank'], e['value'], e['reason']) for e in board['entries']] == [
            (world['lv']['id'], 1, 0.0, None), (world['hv']['id'], 2, 1.0, None), (world['none']['id'], None, 0.0, 'distance')]
        assert board['lower_is_better'] is True and board['can_close'] is False
        assert client.get(f"{BASE}/{challenge['id']}/board", headers=other).status_code == 404, "another company's challenge does not exist for them"
        assert client.get(f'{BASE}/list', headers=other).json()['challenges'] == []
        assert [c['id'] for c in client.get(f'{BASE}/list', headers=admin).json()['challenges']] == [challenge['id']]

        mine = client.get('/api/v1/mobile/recognition-progress', headers=hv)
        assert mine.status_code == 200, mine.text
        seen = mine.json()['challenges'][0]
        assert seen['id'] == challenge['id'] and seen['ranked'] == 2 and seen['me']['rank'] == 2 and seen['reward'] == 'A day off'
        assert [(t['rank'], t['is_me'], t['name'] is not None) for t in seen['top']] == [(1, False, True), (2, True, True)]
        assert 'entries' not in seen
        # a driver who hides his name is not named to the others, and still sees himself
        assert client.put('/api/v1/mobile/recognition/preferences', json={'hide_name': True}, headers=hv).status_code == 200
        # the driver's side reads a kept copy of the figures for two minutes; the names are decided on each read
        for_lv = client.get('/api/v1/mobile/recognition-progress', headers=lv).json()
        assert [(t['rank'], t['name'] is None) for t in for_lv['challenges'][0]['top']] == [(1, False), (2, True)]
        assert client.get('/api/v1/mobile/recognition-progress', headers=hv).json()['challenges'][0]['top'][1]['name'] is not None
        # badges: 1200 km since the last driving event
        assert for_lv['safe_km'] == 1200.0 and for_lv['safe_km_level'] == 1000 and for_lv['safe_km_next'] == 5000
        assert {'key': 'safe_km', 'count': 1000} in for_lv['badges']
        assert mine.json()['safe_km'] == 0.0 and mine.json()['badges'] == [], 'events on the last trip: no kilometres since'
        assert client.get('/api/v1/mobile/recognition-progress', headers=admin).status_code in (401, 403, 404)

        # it cannot be closed while it runs; after its last day it is closed once and the result no longer moves
        assert client.post(f"{BASE}/{challenge['id']}/close", json={'announce': False}, headers=admin).status_code == 409
        with SessionLocal() as db:
            db.execute(text('UPDATE recognition_challenges SET ends_on = :e WHERE id = :i'), {'e': today() - timedelta(days=1), 'i': challenge['id']})
            db.commit()
        assert client.get(f"{BASE}/{challenge['id']}/board", headers=admin).json()['can_close'] is True
        closed = client.post(f"{BASE}/{challenge['id']}/close", json={'announce': True}, headers=admin)
        assert closed.status_code == 200, closed.text
        assert closed.json()['state'] == 'closed' and closed.json()['winners'] == 1 and closed.json()['recipients'] >= 1
        assert client.post(f"{BASE}/{challenge['id']}/close", json={'announce': False}, headers=admin).status_code == 409
        assert client.post(f"{BASE}/{challenge['id']}/cancel", headers=admin).status_code == 409
        drive(world, 'lv', 300, speeding=30)
        frozen = client.get(f"{BASE}/{challenge['id']}/board", headers=admin).json()
        assert [(e['driver_id'], e['rank']) for e in frozen['entries']][:2] == [(world['lv']['id'], 1), (world['hv']['id'], 2)]
        after = client.get('/api/v1/mobile/recognition-progress', headers=lv).json()
        assert {'key': 'challenge_winner', 'count': 1} in after['badges'] and after['challenges'][0]['state'] == 'closed'
        with SessionLocal() as db:
            actions = [r[0] for r in db.execute(text("SELECT action FROM security_audit WHERE company_id = :c AND action LIKE 'recognition.challenge_%' ORDER BY id"),
                                                {'c': world['company_a']})]
            sent = db.execute(text("SELECT count(*) FROM announcements WHERE company_id = :c AND category = 'recognition'"), {'c': world['company_a']}).scalar_one()
        assert actions[-2:] == ['recognition.challenge_create', 'recognition.challenge_close'] and sent == 1


def test_a_cancelled_challenge_disappears_for_drivers_and_cleaning_has_its_own_award(world):
    first_of_month = today().replace(day=1)
    last_month_day = first_of_month - timedelta(days=1)
    with SessionLocal() as db:
        for n in range(9):
            db.execute(text('INSERT INTO vehicle_cleaning (company_id, vehicle_id, driver_id, day, photo_count) VALUES (:c, :v, :d, :day, 1)'),
                       {'c': world['company_a'], 'v': world['veh_hv'], 'd': world['hv']['id'], 'day': last_month_day - timedelta(days=n)})
        for n in range(3):
            db.execute(text('INSERT INTO vehicle_cleaning (company_id, vehicle_id, driver_id, day, photo_count) VALUES (:c, :v, :d, :day, 1)'),
                       {'c': world['company_a'], 'v': world['veh_lv'], 'd': world['lv']['id'], 'day': last_month_day - timedelta(days=n)})
        db.commit()
    with TestClient(app) as client:
        admin, other, hv, lv = staff(client, world['admin_a']), staff(client, world['admin_b']), driver_login(client, world, 'hv'), driver_login(client, world, 'lv')
        month = last_month_day.strftime('%Y-%m')
        award = client.get(f'{BASE}/clean-award?month={month}', headers=admin).json()
        assert [(w['driver_id'], w['days'], w['rank']) for w in award['winners']] == [(world['hv']['id'], 9, 1)], 'three days is under the eight needed'
        assert client.get(f'{BASE}/clean-award?month={month}', headers=other).json()['winners'] == []
        assert client.get(f'{BASE}/clean-award?month=2026-13', headers=admin).status_code == 422
        progress = client.get('/api/v1/mobile/recognition-progress', headers=hv).json()
        assert progress['clean_award']['month'] == month and progress['clean_award']['winners'][0]['is_me'] is True
        assert client.get('/api/v1/mobile/recognition-progress', headers=lv).json()['clean_award']['winners'][0]['is_me'] is False

        made = new(client, admin, name='Clean month', rule='cleanest_vehicle', starts_on=(today() - timedelta(days=20)).isoformat())
        assert made.status_code == 201, made.text
        assert client.get('/api/v1/mobile/recognition-progress', headers=hv).json()['challenges'][0]['name'] == 'Clean month'
        cancelled = client.post(f"{BASE}/{made.json()['id']}/cancel", headers=admin)
        assert cancelled.status_code == 200 and cancelled.json()['state'] == 'cancelled'
        assert client.get('/api/v1/mobile/recognition-progress', headers=hv).json()['challenges'] == []
        assert client.get(f'{BASE}/list', headers=admin).json()['challenges'][0]['state'] == 'cancelled', 'the manager still sees it'
