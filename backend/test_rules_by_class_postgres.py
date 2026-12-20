"""Event rules by vehicle class with a real PostgreSQL (20 December 2026): a class's own event switches and in-vehicle alerts, in the
order vehicle, group, class, company; and each truck class's own ban times.

    PYTHONPATH=backend pytest -q backend/test_rules_by_class_postgres.py
"""
import os

import pytest

if not (os.getenv('NUQATI_TEST_DATABASE_URL') or os.getenv('DATABASE_URL', '')).startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff  # noqa: E402,F401,I001  (first: it points the app at the test database)
from test_class_thresholds_postgres import world as class_world  # noqa: E402,F401
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

BOX = {'kind': 'polygon', 'points': [[24.4, 46.4], [24.4, 47.05], [25.05, 47.05], [25.05, 46.4]]}


@pytest.fixture
def world(class_world):  # noqa: F811
    companies = [class_world['company_a'], class_world['company_b']]
    yield class_world
    with SessionLocal() as db:
        for table in ('company_class_switches', 'in_vehicle_alerts', 'event_rule_overrides', 'truck_ban_opt_outs', 'truck_ban_rules'):
            db.execute(text(f'DELETE FROM {table} WHERE company_id = ANY(:c)'), {'c': companies})
        db.commit()


def policy(client, headers):
    return client.get('/api/v1/mobile/driving-policy', headers=headers).json()


def test_class_switches_sit_between_company_and_vehicle(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        lv, hv = driver_login(client, world, 'lv'), driver_login(client, world, 'hv')
        assert policy(client, hv)['enabled']['harsh_cornering'] is True
        body = {'enabled': {'harsh_cornering': False, 'speeding': True}}
        assert client.put('/api/v1/fleet/event-rules/classes/HV/switches', json=body, headers=manager).status_code == 403
        assert client.put('/api/v1/fleet/event-rules/classes/XX/switches', json=body, headers=admin).status_code == 404
        assert client.put('/api/v1/fleet/event-rules/classes/HV/switches', json={'enabled': {}}, headers=admin).status_code == 422
        assert client.put('/api/v1/fleet/event-rules/classes/HV/switches', json=body, headers=admin).status_code == 200
        assert policy(client, hv)['enabled']['harsh_cornering'] is False, 'the heavy truck follows its class'
        assert policy(client, lv)['enabled']['harsh_cornering'] is True, 'the light vehicle does not'
        view = client.get('/api/v1/fleet/event-rules', headers=manager).json()
        assert view['classes']['HV']['switches'] == {'harsh_cornering': False, 'speeding': True}
        assert view['classes']['HV']['enabled']['harsh_cornering'] is False and view['classes']['LV']['switches'] is None
        assert next(v for v in view['vehicles'] if v['id'] == world['veh_hv'])['enabled']['harsh_cornering'] is False
        # the vehicle's own rule wins over its class
        rule = {'speeding_kmh': 90, 'harsh_accel_ms2': 3, 'harsh_brake_ms2': 3, 'aggressive_accel_ms2': 5, 'aggressive_brake_ms2': 5,
                'enabled': {'harsh_cornering': True}}
        assert client.put(f"/api/v1/fleet/event-rules/vehicles/{world['veh_hv']}/rule", json=rule, headers=admin).status_code == 200
        assert policy(client, hv)['enabled']['harsh_cornering'] is True
        assert client.delete(f"/api/v1/fleet/event-rules/vehicles/{world['veh_hv']}/rule", headers=admin).status_code == 200
        assert client.get('/api/v1/fleet/event-rules', headers=other).json()['classes']['HV']['switches'] is None, 'each company its own'
        assert client.delete('/api/v1/fleet/event-rules/classes/HV/switches', headers=admin).json()['cleared'] is True
        assert policy(client, hv)['enabled']['harsh_cornering'] is True


def test_class_alerts_and_truck_lists(world):
    with TestClient(app) as client:
        admin, manager = staff(client, world['admin_a']), staff(client, world['manager_a'])
        lv, hv = driver_login(client, world, 'lv'), driver_login(client, world, 'hv')
        assert client.put('/api/v1/fleet/in-vehicle-alerts/company', json={'settings': {'speeding': {'mode': 'buzzer'}}}, headers=admin).status_code == 200
        assert client.put('/api/v1/fleet/in-vehicle-alerts/classes/HV', json={'settings': {'phone_use': {'mode': 'voice'}}}, headers=manager).status_code == 403
        assert client.put('/api/v1/fleet/in-vehicle-alerts/classes/HV', json={'settings': {'phone_use': {'mode': 'voice'}}}, headers=admin).status_code == 200
        assert set(policy(client, hv)['in_cab_alerts']) == {'phone_use'}, 'the class list wins over the company'
        assert set(policy(client, lv)['in_cab_alerts']) == {'speeding'}
        view = client.get('/api/v1/fleet/in-vehicle-alerts', headers=manager).json()
        assert view['classes']['HV']['phone_use']['mode'] == 'voice' and view['classes']['LV'] is None
        assert next(v for v in view['vehicles'] if v['vehicle_id'] == world['veh_hv'])['source'] == 'class'
        assert view['company']['speeding']['mode'] == 'buzzer', 'the company row is still its own'
        assert client.delete('/api/v1/fleet/in-vehicle-alerts/classes/HV', headers=admin).status_code == 200
        assert set(policy(client, hv)['in_cab_alerts']) == {'speeding'}

        # each truck class its own ban list
        rule = {'name_en': 'Test MT only', 'name_ar': 'اختبار متوسطة', 'group': 'test-mt', 'area': BOX, 'days': [0, 1, 2, 3, 4, 5, 6],
                'windows': [['00:00', '24:00']], 'audience': 'normal', 'vehicle_class': 'MT'}
        made = client.post('/api/v1/fleet/truck-bans', json={'rule': rule}, headers=admin).json()
        assert made['vehicle_class'] == 'MT'
        ids = {r['id'] for r in policy(client, hv)['truck_bans'].get('rules', [])}
        assert made['id'] not in ids, 'an MT rule is not sent to an HV truck'
        assert client.post('/api/v1/fleet/truck-bans', json={'rule': {**rule, 'vehicle_class': 'LV'}}, headers=admin).status_code == 422
        national = [r for r in client.get('/api/v1/fleet/truck-bans', headers=manager).json()['rules'] if r['national']]
        assert {r['vehicle_class'] for r in national} == {'HV', 'MT'}, 'the national rules were split into one list per class'
