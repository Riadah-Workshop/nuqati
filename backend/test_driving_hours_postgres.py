"""Live checks of driving hours on a real PostgreSQL database. Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_driving_hours_postgres.py

Skipped when the variable is not set."""
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import driving_hours_logic as rules  # noqa: E402
from app.models import Trip  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

SETTINGS = '/api/v1/fleet/driving-hours/settings'
REPORT = '/api/v1/fleet/driving-hours'
MOBILE = '/api/v1/mobile/driving-hours'


@pytest.fixture
def world(class_world, fresh_throttle):  # noqa: F811
    def clean():
        with SessionLocal() as db:
            db.execute(text("DELETE FROM app_settings WHERE key IN (:a, :b)"),
                       {'a': rules.setting_key(class_world['company_a']), 'b': rules.setting_key(class_world['company_b'])})
            db.execute(text('DELETE FROM trips WHERE company_id = :c'), {'c': class_world['company_a']})
            db.commit()
    clean()
    yield class_world
    clean()


def add_trip(world, tag, vehicle, started_min_ago, length_min=None, passenger=False):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        started = now - timedelta(minutes=started_min_ago)
        trip = Trip(company_id=world['company_a'], driver_id=world[tag]['id'], vehicle_id=world[vehicle], started_at=started,
                    ended_at=None if length_min is None else started + timedelta(minutes=length_min),
                    status='active' if length_min is None else 'completed', is_passenger=passenger, last_upload_at=now)
        db.add(trip)
        db.commit()


def test_a_company_starts_with_the_tga_values_and_only_its_admin_changes_them(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        read = client.get(SETTINGS, headers=manager)
        assert read.status_code == 200, read.text
        assert read.json()['settings'] == rules.default_settings() and read.json()['tga'] == rules.TGA
        assert client.get(SETTINGS + f"?company_id={world['company_a']}", headers=other).status_code == 403
        change = {'checks': {'fortnight': False}, 'classes': {'HV': {'continuous_min': 240}}}
        assert client.put(SETTINGS, headers=manager, json={'settings': change}).status_code == 403
        assert client.put(SETTINGS, headers=admin, json={'settings': {'classes': {'HV': {'break_min': 5}}}}).status_code == 422
        saved = client.put(SETTINGS, headers=admin, json={'settings': change})
        assert saved.status_code == 200, saved.text
        body = saved.json()['settings']
        assert body['checks']['fortnight'] is False and body['classes']['HV']['continuous_min'] == 240 and body['classes']['LV'] == rules.TGA
        # the other company keeps its own defaults
        assert client.get(SETTINGS, headers=other).json()['settings'] == rules.default_settings()
        driver = client.get(SETTINGS, headers=driver_login(client, world, 'lv'))
        assert driver.status_code == 403
    with SessionLocal() as db:
        row = db.execute(text("SELECT detail FROM security_audit WHERE action = 'driving_hours.settings_update' AND company_id = :c ORDER BY id DESC LIMIT 1"),
                         {'c': world['company_a']}).scalar()
    assert row is not None and set(json.loads(row)['changed']) == {'checks.fortnight', 'HV.continuous_min'}


def test_the_app_and_the_page_show_a_break_overdue_from_the_trips(world):
    add_trip(world, 'lv', 'veh_lv', 330, 120)          # 2 h, then a 30-min stop (not a break)
    add_trip(world, 'lv', 'veh_lv', 180)               # still driving for 3 h: 5 h without a break
    add_trip(world, 'hv', 'veh_hv', 100, 90, passenger=True)
    with TestClient(app) as client:
        mine = client.get(MOBILE, headers=driver_login(client, world, 'lv'))
        assert mine.status_code == 200, mine.text
        body = mine.json()
        assert body['enabled'] is True and body['driving_now'] is True and body['vehicle_class'] == 'LV'
        assert 295 <= body['since_break_min'] <= 305 and body['break_due_in_min'] <= -25 and body['line_en'] == 'Take a break now'
        assert body['warn_before_min'] == [30, 10] and body['continuous_min'] == 270
        page = client.get(REPORT + '?days=7', headers=staff(client, world['manager_a']))
        assert page.status_code == 200, page.text
        rows = {r['driver_id']: r for r in page.json()['drivers']}
        assert [f['check'] for f in rows[world['lv']['id']]['state']['findings']] == ['continuous']
        assert rows[world['hv']['id']]['state']['findings'] == [] and rows[world['hv']['id']]['state']['today_min'] == 0   # a passenger trip
        csv = client.get(REPORT + '?format=csv', headers=staff(client, world['manager_a']))
        assert csv.status_code == 200 and csv.headers['content-type'].startswith('text/csv') and 'Break overdue' in csv.text
        assert client.get(REPORT, headers=staff(client, world['admin_b'])).json()['drivers'] == []
        # the company turns the break check off: nothing is due and nothing is found
        client.put(SETTINGS, headers=staff(client, world['admin_a']), json={'settings': {'checks': {'continuous': False}}})
        off = client.get(MOBILE, headers=driver_login(client, world, 'lv')).json()
        assert off['break_due_in_min'] is None and off['line_en'] is None
        # and turns driving hours off altogether
        client.put(SETTINGS, headers=staff(client, world['admin_a']), json={'settings': {'enabled': False}})
        assert client.get(MOBILE, headers=driver_login(client, world, 'lv')).json() == {'enabled': False}
        assert client.get(REPORT, headers=staff(client, world['manager_a'])).json()['drivers'] == []


def test_a_phone_that_went_quiet_does_not_keep_the_driver_driving(world):
    with SessionLocal() as db:
        started = datetime.now(timezone.utc) - timedelta(hours=8)
        db.add(Trip(company_id=world['company_a'], driver_id=world['lv']['id'], vehicle_id=world['veh_lv'], started_at=started, status='active',
                    last_upload_at=started + timedelta(minutes=60)))
        db.commit()
    with TestClient(app) as client:
        body = client.get(MOBILE, headers=driver_login(client, world, 'lv')).json()
        assert body['driving_now'] is False and body['break_due_in_min'] is None
