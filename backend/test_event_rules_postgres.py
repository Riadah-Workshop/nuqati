"""Live checks of event rules at three levels (company, group of vehicles, one vehicle) on a real PostgreSQL database: which rule
judges a vehicle, what the phone is told, how the server judges a trip, the switches of a rule, roles, the other company, and
what happens when a rule or a group is removed. Uses the companies, drivers and vehicles of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_event_rules_postgres.py

Skipped when the variable is not set."""
import os

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import (SessionLocal, app, driver_login, fresh_throttle, policy, sample, staff, values,  # noqa: E402,F401
                                            world as class_world)

RULE = {'speeding_kmh': 70, 'harsh_accel_ms2': 2.4, 'harsh_brake_ms2': 2.4, 'aggressive_accel_ms2': 3.6, 'aggressive_brake_ms2': 3.6}
BASE = '/api/v1/fleet/event-rules'


@pytest.fixture
def world(class_world):
    yield class_world
    # groups point at the company without a cascade: they go before the companies do (rules and memberships go with them)
    with SessionLocal() as db:
        db.execute(text('DELETE FROM vehicle_groups WHERE company_id = ANY(:c)'), {'c': [class_world['company_a'], class_world['company_b']]})
        db.commit()


def rules(client, headers):
    reply = client.get(BASE, headers=headers)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    return body, {row['id']: row for row in body['vehicles']}


def test_every_vehicle_follows_the_company_until_a_rule_is_made(world):
    with TestClient(app) as client:
        body, vehicles = rules(client, staff(client, world['admin_a']))
        assert body['groups'] == [] and body['company']['speeding_kmh'] == 100
        assert {vehicles[world[k]]['source'] for k in ('veh_lv', 'veh_hv', 'veh_spare')} == {'company'}
        assert all(vehicles[world['veh_lv']]['enabled'].values()) and len(vehicles[world['veh_lv']]['enabled']) == 7


def test_vehicle_beats_group_beats_class_beats_company(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        assert client.put('/api/v1/fleet/settings', json=values(80, apply_to='HV'), headers=admin).status_code == 200
        made = client.post(BASE + '/groups', json={'name': '  School   buses ', 'vehicle_ids': [world['veh_hv'], world['veh_spare']]}, headers=admin)
        assert made.status_code == 201 and made.json()['name'] == 'School buses' and made.json()['vehicles'] == 2, made.text
        group = made.json()['id']
        _, vehicles = rules(client, admin)
        assert vehicles[world['veh_hv']]['source'] == 'class' and vehicles[world['veh_hv']]['values']['speeding_kmh'] == 80, 'a group without a rule changes nothing'
        assert client.put(f'{BASE}/groups/{group}/rule', json=RULE, headers=admin).status_code == 200
        assert client.put(f'{BASE}/vehicles/{world["veh_spare"]}/rule', json={**RULE, 'speeding_kmh': 60}, headers=admin).status_code == 200
        body, vehicles = rules(client, admin)
        assert (vehicles[world['veh_lv']]['source'], vehicles[world['veh_lv']]['values']['speeding_kmh']) == ('company', 100)
        assert (vehicles[world['veh_hv']]['source'], vehicles[world['veh_hv']]['values']['speeding_kmh']) == ('group', 70)
        assert (vehicles[world['veh_spare']]['source'], vehicles[world['veh_spare']]['values']['speeding_kmh']) == ('vehicle', 60)
        assert body['groups'][0]['vehicles'] == 2 and body['groups'][0]['rule']['harsh_accel_ms2'] == 2.4
        # the phone of the driver who holds the grouped vehicle
        assert policy(client, driver_login(client, world, 'hv'))['speeding_kmh'] == 70
        assert policy(client, driver_login(client, world, 'lv'))['speeding_kmh'] == 100
        # taking the exception and then the group's rule away: one level up each time
        assert client.delete(f'{BASE}/vehicles/{world["veh_spare"]}/rule', headers=admin).json() == {'cleared': True}
        assert rules(client, admin)[1][world['veh_spare']]['source'] == 'group'
        assert client.delete(f'{BASE}/groups/{group}/rule', headers=admin).json() == {'cleared': True}
        assert rules(client, admin)[1][world['veh_spare']]['source'] == 'class'


def test_the_server_judges_a_trip_by_its_vehicles_rule_and_switches(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        group = client.post(BASE + '/groups', json={'name': 'Tankers', 'vehicle_ids': [world['veh_hv']]}, headers=admin).json()['id']
        assert client.put(f'{BASE}/groups/{group}/rule', json=RULE, headers=admin).status_code == 200
        lv, hv = driver_login(client, world, 'lv'), driver_login(client, world, 'hv')
        lv_trip = client.post('/api/v1/mobile/trips/start', headers=lv).json()['trip_id']
        hv_trip = client.post('/api/v1/mobile/trips/start', headers=hv).json()['trip_id']
        assert sample(client, lv, lv_trip, 85, 1).json()['events'] == [], '85 is under the company limit (100)'
        assert sample(client, hv, hv_trip, 85, 1).json()['events'] == ['speeding'], '85 is over the group limit (70)'
        # the group switches speeding off for its vehicles; the company's switch stays on
        saved = client.put(f'{BASE}/groups/{group}/rule', json={**RULE, 'enabled': {'speeding': False, 'geofence_entry': False}}, headers=admin)
        assert saved.status_code == 200 and saved.json()['enabled'] == {'speeding': False}, 'only driving events can be switched by a rule'
        assert sample(client, hv, hv_trip, 95, 2).json()['events'] == []
        told = policy(client, hv)
        assert told['enabled']['speeding'] is False and told['enabled']['harsh_braking'] is True
        assert policy(client, lv)['enabled']['speeding'] is True


def test_groups_can_be_renamed_refilled_and_removed(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        first = client.post(BASE + '/groups', json={'name': 'Buses', 'vehicle_ids': [world['veh_hv']]}, headers=admin).json()['id']
        assert client.post(BASE + '/groups', json={'name': 'Buses'}, headers=admin).status_code == 409
        second = client.post(BASE + '/groups', json={'name': 'Pickups', 'vehicle_ids': [world['veh_hv'], world['veh_lv']]}, headers=admin).json()
        assert second['vehicles'] == 2, 'a vehicle is in one group: it moved'
        body, vehicles = rules(client, admin)
        assert vehicles[world['veh_hv']]['group_id'] == second['id'] and {g['name']: g['vehicles'] for g in body['groups']} == {'Buses': 0, 'Pickups': 2}
        changed = client.put(f'{BASE}/groups/{second["id"]}', json={'name': 'Light pickups', 'vehicle_ids': [world['veh_lv']]}, headers=admin)
        assert changed.status_code == 200 and changed.json() == {'id': second['id'], 'name': 'Light pickups', 'vehicles': 1}
        assert rules(client, admin)[1][world['veh_hv']]['group_id'] is None
        assert client.put(f'{BASE}/groups/{second["id"]}/rule', json=RULE, headers=admin).status_code == 200
        assert client.delete(f'{BASE}/groups/{second["id"]}', headers=admin).json() == {'deleted': True}
        after = rules(client, admin)[1][world['veh_lv']]
        assert after['group_id'] is None and after['source'] == 'company', 'the vehicle is back on the company default'
        with SessionLocal() as db:
            assert db.execute(text('SELECT count(*) FROM event_rule_overrides WHERE company_id=:c'), {'c': world['company_a']}).scalar_one() == 0
        assert client.delete(f'{BASE}/groups/{first}', headers=admin).status_code == 200


def test_bad_values_roles_and_the_other_company(world):
    with TestClient(app) as client:
        admin, manager, other = (staff(client, world[k]) for k in ('admin_a', 'manager_a', 'admin_b'))
        group = client.post(BASE + '/groups', json={'name': 'Buses', 'vehicle_ids': [world['veh_hv']]}, headers=admin).json()['id']
        assert client.put(f'{BASE}/groups/{group}/rule', json={**RULE, 'speeding_kmh': 500}, headers=admin).status_code == 422
        assert client.put(f'{BASE}/groups/{group}/rule', json={**RULE, 'aggressive_brake_ms2': 2.0}, headers=admin).status_code == 422
        assert client.post(BASE + '/groups', json={'name': '   '}, headers=admin).status_code == 422
        # a fleet manager reads but does not change
        assert client.get(BASE, headers=manager).status_code == 200
        assert client.post(BASE + '/groups', json={'name': 'Mine'}, headers=manager).status_code == 403
        assert client.put(f'{BASE}/vehicles/{world["veh_hv"]}/rule', json=RULE, headers=manager).status_code == 403
        # the other company's admin cannot touch or see them, and cannot take a vehicle that is not his
        assert client.put(f'{BASE}/groups/{group}/rule', json=RULE, headers=other).status_code in (403, 404)
        assert client.put(f'{BASE}/vehicles/{world["veh_hv"]}/rule', json=RULE, headers=other).status_code in (403, 404)
        assert client.delete(f'{BASE}/groups/{group}', headers=other).status_code in (403, 404)
        theirs = client.post(BASE + '/groups', json={'name': 'Theirs', 'vehicle_ids': [world['veh_hv']]}, headers=other)
        assert theirs.status_code == 201 and theirs.json()['vehicles'] == 0
        body, vehicles = rules(client, other)
        assert vehicles == {} and [g['name'] for g in body['groups']] == ['Theirs']
        assert rules(client, admin)[1][world['veh_hv']]['group_id'] == group
    with SessionLocal() as db:
        actions = [row[0] for row in db.execute(text("SELECT action FROM security_audit WHERE company_id=:c AND action LIKE 'event_rules.%' ORDER BY id"),
                                               {'c': world['company_a']})]
    assert actions == ['event_rules.group_create']


@pytest.mark.parametrize('sql', [
    "INSERT INTO event_rule_overrides (company_id, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (:c, 80, 3, 3, 4, 4)",
    "INSERT INTO event_rule_overrides (company_id, group_id, vehicle_id, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (:c, :g, :v, 80, 3, 3, 4, 4)",
])
def test_the_database_refuses_a_rule_of_nothing_or_of_both(world, sql):
    from sqlalchemy.exc import IntegrityError
    with SessionLocal() as db:
        group = db.execute(text("INSERT INTO vehicle_groups (company_id, name) VALUES (:c, 'G') RETURNING id"), {'c': world['company_a']}).scalar_one()
        db.commit()
        with pytest.raises(IntegrityError):
            db.execute(text(sql), {'c': world['company_a'], 'g': group, 'v': world['veh_hv']} if ':g' in sql else {'c': world['company_a']})
        db.rollback()


def test_each_of_the_five_classes_can_have_its_own_values(world):
    """Motorcycle, light vehicle, medium truck, heavy truck, bus (revision 0027)."""
    spare = world['veh_spare']
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        body, _ = rules(client, admin)
        assert list(body['classes']) == ['MC', 'LV', 'MT', 'HV', 'BU'] and not any(c['own'] for c in body['classes'].values())
        try:
            # one vehicle through the three new classes: saved, listed, and judged by the values of its class
            for cls, speed in (('MC', 60), ('MT', 90), ('BU', 85)):
                changed = client.patch(f'/api/v1/vehicles/{spare}', json={'vehicle_class': cls}, headers=admin)
                assert changed.status_code == 200 and changed.json()['vehicle_class'] == cls, changed.text
                assert rules(client, admin)[1][spare]['source'] == 'company', 'a class without values of its own follows the company'
                saved = client.put('/api/v1/fleet/settings', json=values(speed, apply_to=cls), headers=admin)
                assert saved.status_code == 200 and saved.json()['classes'][cls] == {**saved.json()['classes'][cls], 'speeding_kmh': speed, 'own': True}
                body, vehicles = rules(client, admin)
                assert (vehicles[spare]['vehicle_class'], vehicles[spare]['source'], vehicles[spare]['values']['speeding_kmh']) == (cls, 'class', speed)
                assert body['classes'][cls]['own'] is True
            # the first two classes and the company are as they were
            assert (vehicles[world['veh_lv']]['source'], vehicles[world['veh_hv']]['source'], body['company']['speeding_kmh']) == ('company', 'company', 100)
            assert [c for c, v in body['classes'].items() if v['own']] == ['MC', 'MT', 'BU']
            # "all vehicles" makes every class follow the company again
            assert client.put('/api/v1/fleet/settings', json=values(100), headers=admin).status_code == 200
            assert not any(c['own'] for c in rules(client, admin)[0]['classes'].values())
            # a code that is not a class is refused, by the API and by the database itself
            assert client.patch(f'/api/v1/vehicles/{spare}', json={'vehicle_class': 'TR'}, headers=admin).status_code == 422
            assert client.put('/api/v1/fleet/settings', json=values(80, apply_to='TR'), headers=admin).status_code == 422
        finally:
            with SessionLocal() as db:
                db.execute(text("UPDATE vehicles SET vehicle_class='HV' WHERE id=:v"), {'v': spare})
                db.execute(text('DELETE FROM company_class_thresholds WHERE company_id=:c'), {'c': world['company_a']})
                db.commit()
