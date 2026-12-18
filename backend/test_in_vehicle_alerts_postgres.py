"""In-vehicle alerts with a real PostgreSQL (19 December 2026): the three levels, who may change them, and what the phone is told.

    PYTHONPATH=backend pytest -q backend/test_in_vehicle_alerts_postgres.py
"""
import os

import pytest

if not (os.getenv('NUQATI_TEST_DATABASE_URL') or os.getenv('DATABASE_URL', '')).startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff  # noqa: E402,F401
from test_class_thresholds_postgres import world as class_world  # noqa: E402,F401


@pytest.fixture
def world(class_world):  # noqa: F811
    companies = [class_world['company_a'], class_world['company_b']]
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM in_vehicle_alerts WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('UPDATE vehicles SET group_id = NULL WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM vehicle_groups WHERE company_id = ANY(:c)'), {'c': companies})
        db.commit()


def test_company_group_vehicle_and_the_phone(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        lv = driver_login(client, world, 'lv')
        assert client.get('/api/v1/mobile/driving-policy', headers=lv).json()['in_cab_alerts'] == {}, 'off until chosen'
        before = client.get('/api/v1/mobile/driving-policy', headers=lv).json()['policy_version']
        body = {'settings': {'speeding': {'mode': 'buzzer', 'min_speed_kmh': 120}, 'phone_use': {'mode': 'voice'}}}
        assert client.put('/api/v1/fleet/in-vehicle-alerts/company', json=body, headers=manager).status_code == 403
        assert client.put('/api/v1/fleet/in-vehicle-alerts/company', json={'settings': {'speeding': {'mode': 'siren'}}}, headers=admin).status_code == 422
        assert client.put('/api/v1/fleet/in-vehicle-alerts/company', json=body, headers=admin).status_code == 200
        policy = client.get('/api/v1/mobile/driving-policy', headers=lv).json()
        assert policy['policy_version'] != before, 'the phone picks the change up'
        told = policy['in_cab_alerts']
        assert set(told) == {'speeding', 'phone_use'} and told['speeding']['min_speed_kmh'] == 120 and told['speeding']['delay_s'] == 10
        assert told['phone_use']['words']['ar'] == 'لا تستخدم الجوال أثناء القيادة.'
        # a group's list, then the vehicle's own
        group = client.post('/api/v1/fleet/event-rules/groups', json={'name': 'Buses', 'vehicle_ids': [world['veh_lv']]}, headers=admin).json()
        gid = group['group_id'] if 'group_id' in group else group['id']
        assert client.put(f'/api/v1/fleet/in-vehicle-alerts/groups/{gid}', json={'settings': {'harsh_cornering': {'mode': 'both'}}}, headers=admin).status_code == 200
        assert set(client.get('/api/v1/mobile/driving-policy', headers=lv).json()['in_cab_alerts']) == {'harsh_cornering'}
        assert client.put(f"/api/v1/fleet/in-vehicle-alerts/vehicles/{world['veh_lv']}", json={'settings': {'road_speeding': {'mode': 'voice', 'delay_s': 5}}},
                          headers=admin).status_code == 200
        assert set(client.get('/api/v1/mobile/driving-policy', headers=lv).json()['in_cab_alerts']) == {'road_speeding'}
        view = client.get('/api/v1/fleet/in-vehicle-alerts', headers=manager).json()
        assert next(v for v in view['vehicles'] if v['vehicle_id'] == world['veh_lv'])['source'] == 'vehicle'
        assert view['company']['speeding']['mode'] == 'buzzer' and view['groups'][0]['settings']['harsh_cornering']['mode'] == 'both'
        assert client.delete(f"/api/v1/fleet/in-vehicle-alerts/vehicles/{world['veh_lv']}", headers=other).status_code in (403, 404), 'another company'
        assert client.delete(f"/api/v1/fleet/in-vehicle-alerts/vehicles/{world['veh_lv']}", headers=admin).status_code == 200
        assert set(client.get('/api/v1/mobile/driving-policy', headers=lv).json()['in_cab_alerts']) == {'harsh_cornering'}, 'back to its group'
        assert client.delete(f'/api/v1/fleet/in-vehicle-alerts/groups/{gid}', headers=admin).status_code == 200
        assert set(client.get('/api/v1/mobile/driving-policy', headers=lv).json()['in_cab_alerts']) == {'speeding', 'phone_use'}, 'back to the company'
        assert client.get('/api/v1/fleet/in-vehicle-alerts', headers=other).json()['company'] is None, 'each company its own'
