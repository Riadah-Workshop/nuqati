"""Shared location links with a real PostgreSQL (app/features/location_shares.py; the owner, 17 December 2026).

    PYTHONPATH=backend pytest -q backend/test_location_shares_postgres.py
"""
import os

import pytest

if not os.getenv('DATABASE_URL', '').startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world  # noqa: E402,F401


def test_a_manager_shares_a_vehicle_anyone_opens_it_and_the_manager_stops_it(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        made = client.post('/api/v1/fleet/location-shares', headers=manager,
                           json={'vehicle_id': world['veh_lv'], 'hours': 4, 'note': 'Customer'})
        assert made.status_code == 201, made.text
        share = made.json()
        assert share['state'] == 'live' and share['path'] == '/share/' + share['secret'] and len(share['secret']) == 32
        with SessionLocal() as db:
            kept = db.execute(text('SELECT secret_hash FROM location_shares WHERE id = :i'), {'i': share['id']}).scalar()
        assert kept != share['secret'] and len(kept) == 64, 'only the hash is kept'

        public = client.get(f"/api/v1/public/location-shares/{share['secret']}?first=1")     # no sign-in
        assert public.status_code == 200, public.text
        view = public.json()
        assert view['plate'] and view['driver_name'] is None and view['poll_seconds'] == 15
        assert view['position'] is None or view['position']['speed_kmh'] is None, 'no speed unless chosen'

        listed = client.get(f"/api/v1/fleet/location-shares?vehicle_id={world['veh_lv']}", headers=manager).json()['shares']
        mine = next(s for s in listed if s['id'] == share['id'])
        assert mine['opens'] == 1 and mine['note'] == 'Customer' and 'secret' not in mine

        lv = driver_login(client, world, 'lv')
        assert client.get('/api/v1/mobile/me', headers=lv).json()['location_shared_until'] is not None, 'the driver is told'

        assert client.post(f"/api/v1/fleet/location-shares/{share['id']}/stop", headers=manager).json()['state'] == 'stopped'
        gone = client.get(f"/api/v1/public/location-shares/{share['secret']}")
        assert gone.status_code == 410 and 'stopped' in gone.text


def test_links_are_checked(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        url = '/api/v1/fleet/location-shares'
        assert client.post(url, headers=manager, json={'vehicle_id': world['veh_lv'], 'hours': 5}).status_code == 422
        assert client.post(url, headers=manager, json={'vehicle_id': world['veh_lv'], 'until_trip_end': True}).status_code == 422, 'no trip running'
        other = staff(client, world['admin_b'])
        assert client.post(url, headers=other, json={'vehicle_id': world['veh_lv'], 'hours': 1}).status_code in (403, 404)
        assert client.get('/api/v1/public/location-shares/not-a-real-link-at-all-123456').status_code == 404
        assert client.get('/api/v1/public/location-shares/x').status_code == 404
        lv = driver_login(client, world, 'lv')
        assert client.post(url, headers=lv, json={'vehicle_id': world['veh_lv'], 'hours': 1}).status_code == 403
