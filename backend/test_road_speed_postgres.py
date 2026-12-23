"""Live checks of speeding by the road's own limit on a real PostgreSQL database. Uses the companies of
test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_road_speed_postgres.py

Skipped when the variable is not set."""
import gzip
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.models import DriverLocation, DrivingEvent, Trip  # noqa: E402
from app.road_speed_check import check_trips  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

TOKEN = 'r' * 40
HEAD = {'X-Nuqati-Roads-Token': TOKEN}
# a main road with a 90 sign along latitude 24.21 (two-way), and a highway without a sign along 24.20 (one way, eastwards)
MAIN = '2,90,0,2421000,4550000,2421000,4550800'
HIGHWAY = '3,0,1,2420000,4550000,2420000,4550800'
STREET = '1,0,0,2425000,4550000,2425000,4550800'          # a street inside a neighbourhood along latitude 24.25
FILLER = [f'3,0,1,{2000000 + i},{4000000 + i},{2000000 + i},{4000050 + i}' for i in range(1200)]   # far away, to pass the minimum


@pytest.fixture
def world(class_world, fresh_throttle, monkeypatch):  # noqa: F811
    monkeypatch.setenv('NUQATI_ROADS_TOKEN', TOKEN)

    def clean():
        with SessionLocal() as db:
            db.execute(text('DELETE FROM road_speed_findings WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text('DELETE FROM road_speed_trips WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text('DELETE FROM driving_events WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text('DELETE FROM driver_locations WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text('DELETE FROM trips WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text("DELETE FROM app_settings WHERE key LIKE 'road_data:%' OR key IN (:k, :r)"),
                       {'k': f"phase4_settings:{class_world['company_a']}", 'r': f"road_speed_rules:{class_world['company_a']}"})
            db.execute(text("DELETE FROM security_audit WHERE action IN ('road_speed.rules_update', 'road_speed.mode_update') AND company_id = :c"), {'c': class_world['company_a']})
            db.execute(text('DELETE FROM road_segments'))
            db.commit()
    clean()
    yield class_world
    clean()


def load_roads(client):
    start = client.post('/api/v1/public/road-data/start', headers=HEAD, json={'pieces': 1203, 'built_at': '2026-12-13T00:00:00Z'})
    assert start.status_code == 200, start.text
    version = start.json()['version']
    body = gzip.compress(('\n'.join([MAIN, HIGHWAY, STREET] + FILLER) + '\n').encode())
    part = client.post(f'/api/v1/public/road-data/{version}/part', headers={**HEAD, 'Content-Type': 'application/gzip'}, content=body)
    assert part.status_code == 200 and part.json()['received'] == 1203, part.text
    done = client.post(f'/api/v1/public/road-data/{version}/finish', headers=HEAD)
    assert done.status_code == 200 and done.json()['active'] is True, done.text
    return version


def set_mode(world, mode):
    with SessionLocal() as db:
        db.execute(text("INSERT INTO app_settings (key, value) VALUES (:k, :v) ON CONFLICT (key) DO UPDATE SET value = :v"),
                   {'k': f"phase4_settings:{world['company_a']}", 'v': json.dumps({'road_speed': mode})})
        db.commit()


def drive(world, lat, speeds, phone_event_at=None):
    """A completed trip of the light-vehicle driver eastwards along a latitude, one point a second."""
    now = datetime.now(timezone.utc) - timedelta(minutes=30)
    with SessionLocal() as db:
        trip = Trip(company_id=world['company_a'], driver_id=world['lv']['id'], vehicle_id=world['veh_lv'], started_at=now,
                    ended_at=now + timedelta(seconds=len(speeds)), status='completed', last_upload_at=now)
        db.add(trip)
        db.flush()
        for i, v in enumerate(speeds):
            db.add(DriverLocation(company_id=world['company_a'], driver_id=world['lv']['id'], trip_id=trip.id, latitude=lat,
                                  longitude=45.5005 + i * 0.0004, accuracy_m=8, speed_kmh=v, recorded_at=now + timedelta(seconds=i)))
        if phone_event_at is not None:
            db.add(DrivingEvent(company_id=world['company_a'], driver_id=world['lv']['id'], trip_id=trip.id, event_type='speeding', value=105,
                                latitude=lat, longitude=45.502, recorded_at=now + timedelta(seconds=phone_event_at)))
        db.commit()
        return trip.id


def test_the_road_data_is_loaded_only_with_the_token(world):
    with TestClient(app) as client:
        assert client.post('/api/v1/public/road-data/start', json={'pieces': 2000}).status_code == 404
        assert client.post('/api/v1/public/road-data/start', headers={'X-Nuqati-Roads-Token': 'x' * 40}, json={'pieces': 2000}).status_code == 404
        version = load_roads(client)
        assert client.post(f'/api/v1/public/road-data/{version}/part', headers=HEAD, content=b'not gzip').status_code == 409   # finished already
        again = load_roads(client)
        assert again == version + 1
    with SessionLocal() as db:
        assert db.execute(text('SELECT count(DISTINCT version) FROM road_segments')).scalar() == 1     # the old version is removed


def test_trial_lists_the_finding_and_on_counts_it(world):
    with TestClient(app) as client:
        load_roads(client)
        set_mode(world, 'off')
        drive(world, 24.21, [65] * 3 + [76] * 15 + [65] * 3)          # 76 on the 60 main road (its 90 sign is not used)
        with SessionLocal() as db:
            assert check_trips(db) == 0                                          # off: nothing checked
        set_mode(world, 'trial')
        with SessionLocal() as db:
            assert check_trips(db) == 1 and check_trips(db) == 0                 # once per trip
        manager = staff(client, world['manager_a'])
        body = client.get('/api/v1/fleet/road-speed', headers=manager).json()
        assert body['mode'] == 'trial' and body['road_data']['loaded'] is True and body['trips'] == 1
        f = body['findings'][0]
        assert (f['limit_kmh'], f['source'], f['category'], f['counted'], f['phone_flagged']) == (60, 'road', 'main', False, False)
        assert f['plate_number'].startswith('THR-lv') and f['seconds'] >= 14 and body['km']['road'] > 0.5 and body['km']['sign'] == 0
        assert client.post(f"/api/v1/fleet/road-speed/{f['id']}/review", headers=staff(client, world['admin_b']), json={'review': 'wrong'}).status_code == 403
        assert client.post(f"/api/v1/fleet/road-speed/{f['id']}/review", headers=manager, json={'review': 'maybe'}).status_code == 422
        assert client.post(f"/api/v1/fleet/road-speed/{f['id']}/review", headers=manager, json={'review': 'correct'}).status_code == 200
        assert client.get('/api/v1/fleet/road-speed', headers=manager).json()['reviewed'] == {'correct': 1, 'wrong': 0}
        with SessionLocal() as db:
            assert db.execute(text("SELECT count(*) FROM driving_events WHERE company_id = :c"), {'c': world['company_a']}).scalar() == 0

        # on: a new stretch becomes a speeding event; one the phone already flagged does not
        set_mode(world, 'on')
        counted = drive(world, 24.21, [76] * 15)
        flagged = drive(world, 24.21, [76] * 15, phone_event_at=5)
        on_highway = drive(world, 24.20, [118] * 15)                        # 118 on a 110 highway: within the margin
        with SessionLocal() as db:
            assert check_trips(db) == 3
            events = db.execute(text("SELECT trip_id, event_type, value FROM driving_events WHERE company_id = :c ORDER BY id"), {'c': world['company_a']}).all()
        # the phone's own event on `flagged`, and one new event on `counted`; none on the highway trip
        assert sorted((e[0], e[1]) for e in events) == sorted([(flagged, 'speeding'), (counted, 'speeding')])
        rows = {f['trip_id']: f for f in client.get('/api/v1/fleet/road-speed', headers=manager).json()['findings']}
        assert rows[counted]['counted'] is True and rows[flagged]['counted'] is False and rows[flagged]['phone_flagged'] is True
        assert on_highway not in rows


def test_each_company_sets_its_numbers_and_a_white_street_starts_at_40(world):
    with TestClient(app) as client:
        load_roads(client)
        set_mode(world, 'trial')
        manager, admin = staff(client, world['manager_a']), staff(client, world['admin_a'])
        assert client.get('/api/v1/fleet/road-speed', headers=manager).json()['rules']['lv_street_kmh'] == 30
        drive(world, 24.25, [45] * 15)                                     # 45 in a 30 street
        with SessionLocal() as db:
            assert check_trips(db) == 1
        f = client.get('/api/v1/fleet/road-speed', headers=manager).json()['findings'][0]
        assert (f['limit_kmh'], f['category'], f['source']) == (30, 'street', 'street')
        # the company admin raises it to 30; a manager cannot; nonsense is refused
        assert client.put('/api/v1/fleet/road-speed/rules', headers=manager, json={'rules': {'lv_street_kmh': 50}}).status_code == 403
        assert client.put('/api/v1/fleet/road-speed/rules', headers=admin, json={'rules': {'lv_street_kmh': 5}}).status_code == 422
        saved = client.put('/api/v1/fleet/road-speed/rules', headers=admin, json={'rules': {'lv_street_kmh': 40, 'names': {'street': {'ar': 'شارع داخلي'}}}})
        assert saved.status_code == 200 and saved.json()['rules']['lv_street_kmh'] == 40 and saved.json()['rules']['lv_main_kmh'] == 60
        assert saved.json()['rules']['names']['street'] == {'en': 'Street', 'ar': 'شارع داخلي'}
        assert client.get('/api/v1/fleet/road-speed', headers=staff(client, world['admin_b'])).json()['rules']['lv_street_kmh'] == 30
        drive(world, 24.25, [45] * 15)                                     # 45 in a 40 street: within the 10 km/h margin
        with SessionLocal() as db:
            assert check_trips(db) == 1
        assert len(client.get('/api/v1/fleet/road-speed', headers=manager).json()['findings']) == 1
    with SessionLocal() as db:
        detail = db.execute(text("SELECT detail FROM security_audit WHERE action = 'road_speed.rules_update' AND company_id = :c"), {'c': world['company_a']}).scalar()
    assert json.loads(detail)['changed'] == ['lv_street_kmh', 'names']


def test_the_drivers_app_gets_the_roads_round_him_unless_the_company_has_it_off(world):
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        assert client.get('/api/v1/mobile/road-speed/cells?cells=2421:4550', headers=lv).json() == {'enabled': False}    # no road data, off
        load_roads(client)
        set_mode(world, 'trial')
        trial = client.get('/api/v1/mobile/road-speed/cells?cells=2421:4550', headers=lv).json()
        assert trial['enabled'] is True and trial['mode'] == 'trial'                    # the phone warns on trial too
        set_mode(world, 'off')
        assert client.get('/api/v1/mobile/road-speed/cells?cells=2421:4550', headers=lv).json() == {'enabled': False}
        set_mode(world, 'on')
        with SessionLocal() as db:
            db.execute(text("INSERT INTO app_settings (key, value) VALUES (:k, :v) ON CONFLICT (key) DO UPDATE SET value = :v"),
                       {'k': f"road_speed_rules:{world['company_a']}", 'v': json.dumps({'scheme': 4, 'lv_street_kmh': 25})})
            db.commit()
        body = client.get('/api/v1/mobile/road-speed/cells?cells=2421:4550,2420:4550,2425:4550,9999:1,x', headers=lv).json()
        assert body['enabled'] is True and body['rules']['lv_street_kmh'] == 25 and body['vehicle_class'] == 'LV'
        assert set(body['cells']) == {'2421:4550', '2420:4550', '2425:4550'}                   # nonsense cells are left out
        assert body['cells']['2421:4550'] == [[2, 90, 0, 24.21, 45.5, 24.21, 45.508]]
        assert body['cells']['2425:4550'] == [[1, 0, 0, 24.25, 45.5, 24.25, 45.508]]
        assert client.get('/api/v1/mobile/road-speed/cells', headers=staff(client, world['manager_a'])).status_code == 403


def test_off_trial_on_is_set_on_the_road_speed_page_and_configuration_keeps_it(world):
    with TestClient(app) as client:
        set_mode(world, 'off')
        manager, admin = staff(client, world['manager_a']), staff(client, world['admin_a'])
        body = {'company_id': world['company_a'], 'mode': 'trial'}
        assert client.put('/api/v1/fleet/road-speed/mode', headers=manager, json=body).status_code == 403
        assert client.put('/api/v1/fleet/road-speed/mode', headers=admin, json={**body, 'mode': 'maybe'}).status_code == 422
        assert client.put('/api/v1/fleet/road-speed/mode', headers=admin, json=body).json()['mode'] == 'trial'
        assert client.get('/api/v1/fleet/road-speed', headers=manager).json()['mode'] == 'trial'
        # Configuration saves its other safety settings without the mode: the mode stays as the Road Speed page set it
        saved = client.put(f"/api/v1/fleet/phase4/settings?company_id={world['company_a']}", headers=admin, json={'cornering_ms2': 4.5})
        assert saved.status_code == 200 and saved.json()['settings']['road_speed'] == 'trial' and saved.json()['settings']['cornering_ms2'] == 4.5
        with SessionLocal() as db:
            detail = db.execute(text("SELECT detail FROM security_audit WHERE action = 'road_speed.mode_update' AND company_id = :c ORDER BY id DESC LIMIT 1"), {'c': world['company_a']}).scalar()
        assert json.loads(detail) == {'from': 'off', 'to': 'trial'}
        set_mode(world, 'off')


def test_the_phone_downloads_the_drivers_region_for_offline_maps(world):
    """The owner, 16 December 2026: road speed without internet; the phone keeps the driver's region (downloaded on Wi-Fi)."""
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        load_roads(client)
        set_mode(world, 'off')
        assert client.get('/api/v1/mobile/road-speed/region', headers=lv).json() == {'enabled': False}
        set_mode(world, 'trial')
        drive(world, 24.215, [50] * 5)                                     # he drives in cell 2421:4550
        region = client.get('/api/v1/mobile/road-speed/region', headers=lv).json()
        assert region['enabled'] is True and region['batch'] == 100 and '2421:4550' in region['cells'][:200]   # near his busiest cell first
        assert len(region['cells']) == 27 * 27                              # the other tests drove in the same city
        body = client.post('/api/v1/mobile/road-speed/cells', headers=lv, json={'cells': ['2421:4550'] + region['cells'][:99]}).json()
        assert body['enabled'] is True and len(body['cells']) >= 99 and body['cells']['2421:4550'] == [[2, 90, 0, 24.21, 45.5, 24.21, 45.508]]
        assert client.post('/api/v1/mobile/road-speed/cells', headers=lv, json={'cells': ['1:1'] * 101}).status_code == 422
        assert client.get('/api/v1/mobile/road-speed/region', headers=staff(client, world['manager_a'])).status_code == 403


def test_where_the_roads_limit_is_known_the_general_speed_does_not_apply(world):
    """The owner, 23 December 2026: "if the road is 110 and the limit I set is 100, ignore mine; if the road's speed is not clear,
    the general speed applies." The company's general rule is 100; the phone sends its event at 105."""
    def send(client, headers, trip_id, second, kind='speeding', value=105.0):
        with SessionLocal() as db:
            at = db.get(Trip, trip_id).started_at + timedelta(seconds=second)
        reply = client.post(f'/api/v1/mobile/trips/{trip_id}/safety-event', headers=headers,
                            json={'event_id': f'road-{trip_id}-{kind}-{second}', 'event_type': kind, 'recorded_at': at.isoformat(), 'value': value})
        assert reply.status_code == 200, reply.text
        return reply.json()

    with TestClient(app) as client:
        load_roads(client)
        driver = driver_login(client, world, 'lv')
        set_mode(world, 'on')
        on_highway = drive(world, 24.20, [105] * 20)                    # 105 on the 110 highway
        assert send(client, driver, on_highway, 10) == {'accepted': True, 'recorded': False, 'reason': 'ROAD_LIMIT_APPLIES'}
        assert send(client, driver, on_highway, 18, 'speeding_session', 8.0)['reason'] == 'ROAD_LIMIT_APPLIES'   # it began at second 10
        beside = drive(world, 24.2006, [105] * 20)                      # 66 m beside the highway: the road cannot be told
        assert send(client, driver, beside, 10) == {'accepted': True, 'matched_existing': False}
        fast = drive(world, 24.20, [125] * 20)                          # 125 on the 110 highway: the road's rule finds it itself
        assert send(client, driver, fast, 10, value=125.0)['reason'] == 'ROAD_LIMIT_APPLIES'
        with SessionLocal() as db:
            assert check_trips(db) == 3
            events = db.execute(text("SELECT trip_id, event_type FROM driving_events WHERE company_id = :c ORDER BY id"), {'c': world['company_a']}).all()
        assert sorted(tuple(e) for e in events) == sorted([(beside, 'speeding'), (fast, 'speeding')]), 'none at 105 on the 110 highway'

        set_mode(world, 'trial')                                        # on trial the road's rule counts nothing, so the general one stays
        trial = drive(world, 24.20, [105] * 20)
        assert send(client, driver, trial, 10) == {'accepted': True, 'matched_existing': False}
