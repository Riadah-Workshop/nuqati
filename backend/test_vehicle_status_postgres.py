"""Vehicle status with a real PostgreSQL (app/features/vehicle_status_routes.py, app/vehicle_status.py).

    PYTHONPATH=backend pytest -q backend/test_vehicle_status_postgres.py
"""
import json
import os

import pytest

if not os.getenv('DATABASE_URL', '').startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world  # noqa: E402,F401


def status_of(vehicle_id):
    with SessionLocal() as db:
        return db.execute(text('SELECT status, assigned_driver_id FROM vehicles WHERE id = :v'), {'v': vehicle_id}).one()


def test_leaving_active_removes_the_driver_only_after_confirming_and_every_change_is_kept(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        url = f"/api/v1/vehicles/{world['veh_lv']}/status"
        assert client.put(url, headers=other, json={'status': 'in_workshop'}).status_code == 403
        assert client.put(url, headers=manager, json={'status': 'in_workshop'}).status_code == 403, 'only the company admin (20 December 2026)'
        assert client.put(url, headers=admin, json={'status': 'sold'}).status_code == 422
        assert client.put(url, headers=admin, json={'status': 'parked'}).status_code == 422, 'Active and Parked are not chosen'
        assert client.put(url, headers=admin, json={'status': 'inactive'}).status_code == 422, 'Inactive is gone'
        asked = client.put(url, headers=admin, json={'status': 'in_workshop', 'note': 'Brakes'})
        assert asked.status_code == 409 and 'Confirm to remove him' in asked.json()['detail']
        assert tuple(status_of(world['veh_lv'])) == ('active', world['lv']['id']), "nothing changes without the confirmation"
        done = client.put(url, headers=admin, json={'status': 'in_workshop', 'note': 'Brakes', 'confirm_unassign': True})
        assert done.status_code == 200 and done.json()['driver_removed_id'] == world['lv']['id']
        assert tuple(status_of(world['veh_lv'])) == ('in_workshop', None)
        # an accident needs its date and a note
        assert client.put(url, headers=admin, json={'status': 'accident'}).status_code == 422
        assert client.put(url, headers=admin, json={'status': 'accident', 'note': 'Rear hit', 'accident_on': '2026-12-15'}).status_code == 200
        history = client.get(f"/api/v1/vehicles/{world['veh_lv']}/status-history", headers=manager).json()
        assert history['status'] == 'accident' and [e['to'] for e in history['events']] == ['accident', 'in_workshop']
        first = history['events'][1]
        assert first['from'] == 'active' and first['note'] == 'Brakes' and first['driver'].startswith('lv ') and first['by'].startswith('admin_a')
        assert history['events'][0]['accident_on'] == '2026-12-15'
        # back in service: no driver now, so Parked
        assert client.put(url, headers=admin, json={'status': 'in_service'}).json()['status'] == 'parked'
        assert client.put(url, headers=admin, json={'status': 'in_service'}).status_code == 422, 'already in service'
        with SessionLocal() as db:
            detail = db.execute(text("SELECT detail FROM security_audit WHERE action = 'vehicle.status_update' AND target_id = :v ORDER BY id LIMIT 1"),
                                {'v': str(world['veh_lv'])}).scalar()
        assert json.loads(detail) == {'from': 'active', 'to': 'in_workshop', 'driver_removed': True}


def test_active_and_parked_follow_the_driver_link_by_themselves(world):
    with TestClient(app) as client:
        admin, manager = staff(client, world['admin_a']), staff(client, world['manager_a'])
        spare = world['veh_spare']
        assert tuple(status_of(spare)) == ('parked', None), 'a vehicle without a driver is Parked from the start'
        board = {'company_id': world['company_a'], 'links': [{'vehicle_id': spare, 'driver_id': world['none']['id']}]}
        assert client.put('/api/v1/fleet/assignment-board/links', headers=manager, json=board).status_code == 200, 'no "Make it Active?" any more'
        assert tuple(status_of(spare)) == ('active', world['none']['id'])
        history = client.get(f'/api/v1/vehicles/{spare}/status-history', headers=manager).json()['events']
        assert history[0]['from'] == 'parked' and history[0]['to'] == 'active' and history[0]['note'] == 'Automatic: a driver was linked'
        # unlinking makes it Parked again, by any route
        assert client.patch(f'/api/v1/vehicles/{spare}', headers=admin, json={'assigned_driver_id': None}).status_code == 200
        assert tuple(status_of(spare)) == ('parked', None)
        # a vehicle in the workshop gets no driver until it is back in service
        assert client.put(f'/api/v1/vehicles/{spare}/status', headers=admin, json={'status': 'in_workshop'}).status_code == 200
        refused = client.put('/api/v1/fleet/assignment-board/links', headers=manager, json=board)
        assert refused.status_code == 409 and refused.json()['detail'].endswith('is In workshop. Put it back in service to give it a driver.')
        assert client.patch(f'/api/v1/vehicles/{spare}', headers=admin, json={'assigned_driver_id': world['none']['id']}).status_code == 409
        assert client.put(f'/api/v1/vehicles/{spare}/status', headers=admin, json={'status': 'in_service'}).json()['status'] == 'parked'
        assert client.put('/api/v1/fleet/assignment-board/links', headers=manager, json=board).status_code == 200
        assert tuple(status_of(spare)) == ('active', world['none']['id'])


def test_a_trip_in_a_vehicle_that_is_not_active_is_kept_and_noted(world):
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        with SessionLocal() as db:   # set directly: the driver still holds it (as a vehicle marked meanwhile by a direct edit)
            db.execute(text("UPDATE vehicles SET status = 'in_workshop' WHERE id = :v"), {'v': world['veh_lv']})
            db.commit()
        started = client.post('/api/v1/mobile/trips/start', headers=lv)
        assert started.status_code == 201
        with SessionLocal() as db:
            row = db.execute(text("SELECT kind, to_status, driver_id, trip_id FROM vehicle_status_events WHERE vehicle_id = :v"), {'v': world['veh_lv']}).one()
        assert tuple(row) == ('driven', 'in_workshop', world['lv']['id'], started.json()['trip_id'])


def test_the_driver_app_is_told_which_vehicle_was_taken_off_him_and_why(world):
    with TestClient(app) as client:
        manager = staff(client, world['admin_a'])
        lv = driver_login(client, world, 'lv')
        me = client.get('/api/v1/mobile/me', headers=lv).json()
        assert me['vehicle']['status'] == 'active' and me['vehicle_notice'] is None
        url = f"/api/v1/vehicles/{world['veh_lv']}/status"
        assert client.put(url, headers=manager, json={'status': 'in_workshop', 'note': 'Brakes', 'confirm_unassign': True}).status_code == 200
        me = client.get('/api/v1/mobile/me', headers=lv).json()
        assert me['vehicle'] is None
        assert me['vehicle_notice']['status'] == 'in_workshop' and me['vehicle_notice']['plate_number'] and me['vehicle_notice']['at']

