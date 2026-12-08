"""Live checks of service reminders and service programs on a real PostgreSQL database: by distance, by time, the list and its
summary, done, delete, a program applied to a group, roles, and the other company. Uses the companies and vehicles of
test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_service_reminders_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, fresh_throttle, staff, world as class_world  # noqa: E402,F401
from riyadh_today import steady_today  # noqa: E402

BASE = '/api/v1/service-reminders'
PROGRAMS = '/api/v1/service-programs'
TODAY = steady_today()   # waits for midnight first when the day is about to change (riyadh_today.py)


@pytest.fixture
def world(class_world):
    companies = [class_world['company_a'], class_world['company_b']]
    with SessionLocal() as db:
        db.execute(text('UPDATE vehicles SET odometer_km = 50000 WHERE id = :v'), {'v': class_world['veh_hv']})
        db.execute(text('UPDATE vehicles SET odometer_km = 20000 WHERE id = :v'), {'v': class_world['veh_lv']})
        db.commit()
    yield class_world
    # reminders, programs and groups point at vehicles and companies without a cascade: they go before those do
    with SessionLocal() as db:
        db.execute(text('DELETE FROM maintenance_schedules WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM service_programs WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM vehicle_groups WHERE company_id = ANY(:c)'), {'c': companies})
        db.commit()


def listing(client, headers):
    reply = client.get(BASE, headers=headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


def set_by_hand(body):
    """The reminders of a listing without the tyre reminder every vehicle is given when the server starts."""
    return [item for item in body['reminders'] if item['service_type'] != 'TYRES']


def save(client, headers, **body):
    return client.put(BASE, json=body, headers=headers)


def test_a_company_admin_and_a_fleet_manager_set_reminders_by_distance_and_by_time(world):
    with TestClient(app) as client:
        admin, manager = staff(client, world['admin_a']), staff(client, world['manager_a'])
        oil = save(client, admin, vehicle_id=world['veh_hv'], service_type='ENGINE_OIL', interval_km=10000, last_service_km=45000)
        assert oil.status_code == 200, oil.text
        assert (oil.json()['status'], oil.json()['remaining_km'], oil.json()['next_due_km'], oil.json()['name_en']) == ('OK', 5000, 55000, 'Engine oil')
        battery = save(client, manager, vehicle_id=world['veh_hv'], service_type='BATTERY', interval_months=24,
                       last_service_on=(TODAY - timedelta(days=725)).isoformat(), warning_before_days=30)
        assert battery.status_code == 200 and battery.json()['status'] == 'DUE_SOON' and battery.json()['remaining_km'] is None, battery.text
        gear = save(client, admin, vehicle_id=world['veh_hv'], service_type='TRANSMISSION_OIL', interval_km=40000, interval_months=24, last_service_km=9000,
                    last_service_on=(TODAY - timedelta(days=30)).isoformat())
        assert gear.status_code == 200 and gear.json()['status'] == 'OVERDUE', 'the km ran out though the months have not'
        custom = save(client, admin, vehicle_id=world['veh_lv'], service_type='CUSTOM', custom_name='  Fire   extinguisher ', interval_months=12)
        assert custom.status_code == 200 and custom.json()['name_en'] == 'Fire extinguisher' and custom.json()['last_service_on'] == TODAY.isoformat()
        body = listing(client, manager)
        assert [item['status'] for item in set_by_hand(body)] == ['OVERDUE', 'DUE_SOON', 'OK', 'OK'], 'the most urgent first'
        assert body['summary']['overdue'] == 1 and body['summary']['due_soon'] == 1 and body['summary']['vehicles_needing_service'] == 1
        assert body['can_manage'] is True and len(body['services']) >= 20
        # saving the same service again changes that reminder; it does not make a second
        again = save(client, admin, vehicle_id=world['veh_hv'], service_type='ENGINE_OIL', interval_km=5000, last_service_km=45000)
        assert again.json()['id'] == oil.json()['id'] and again.json()['status'] == 'OVERDUE' and len(set_by_hand(listing(client, admin))) == 4


def test_done_starts_the_reminder_again_and_delete_removes_it(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        oil = save(client, admin, vehicle_id=world['veh_hv'], service_type='ENGINE_OIL', interval_km=5000, interval_months=6, last_service_km=40000,
                   last_service_on=(TODAY - timedelta(days=200)).isoformat()).json()
        assert oil['status'] == 'OVERDUE'
        done = client.post(f"{BASE}/{oil['id']}/done", json={}, headers=admin)
        assert done.status_code == 200, done.text
        assert (done.json()['status'], done.json()['last_service_km'], done.json()['last_service_on'], done.json()['remaining_km']) == ('OK', 50000, TODAY.isoformat(), 5000)
        assert client.post(f"{BASE}/{oil['id']}/done", json={'done_on': (TODAY + timedelta(days=1)).isoformat()}, headers=admin).status_code == 422
        earlier = client.post(f"{BASE}/{oil['id']}/done", json={'reading_km': 48000, 'done_on': (TODAY - timedelta(days=10)).isoformat()}, headers=admin)
        assert earlier.json()['last_service_km'] == 48000 and earlier.json()['remaining_km'] == 3000
        assert client.delete(f"{BASE}/{oil['id']}", headers=admin).json() == {'deleted': True}
        tyres = save(client, admin, vehicle_id=world['veh_hv'], service_type='TYRES', interval_km=60000).json()
        assert client.delete(f"{BASE}/{tyres['id']}", headers=admin).status_code == 422, 'every vehicle keeps its tyre reminder'


def test_what_is_refused(world):
    with TestClient(app) as client:
        admin, other, representative = staff(client, world['admin_a']), staff(client, world['admin_b']), None
        assert save(client, admin, vehicle_id=world['veh_hv'], service_type='BATTERY').status_code == 422
        assert save(client, admin, vehicle_id=world['veh_hv'], service_type='ENGINE_OIL', interval_months=6).status_code == 422, 'the app follows engine oil by km'
        assert save(client, admin, vehicle_id=world['veh_hv'], service_type='WARP_CORE', interval_km=5000).status_code == 422
        assert save(client, admin, vehicle_id=world['veh_hv'], service_type='CUSTOM', interval_km=5000).status_code == 422
        assert save(client, admin, vehicle_id=world['veh_hv'], service_type='BATTERY', interval_months=12,
                    last_service_on=(TODAY + timedelta(days=2)).isoformat()).status_code == 422
        mine = save(client, admin, vehicle_id=world['veh_hv'], service_type='COOLANT', interval_months=24).json()
        # the other company can neither add to this vehicle nor touch or see its reminder
        assert save(client, other, vehicle_id=world['veh_hv'], service_type='COOLANT', interval_months=12).status_code in (403, 404)
        assert client.delete(f"{BASE}/{mine['id']}", headers=other).status_code in (403, 404)
        assert client.post(f"{BASE}/{mine['id']}/done", json={}, headers=other).status_code in (403, 404)
        assert set_by_hand(listing(client, other)) == []
        del representative


def test_a_program_puts_its_services_on_every_vehicle_of_a_group(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        group = client.post('/api/v1/fleet/event-rules/groups', json={'name': 'Buses', 'vehicle_ids': [world['veh_hv'], world['veh_spare']]}, headers=admin).json()['id']
        # the bus already has engine oil, serviced at 47,000 km
        own = save(client, admin, vehicle_id=world['veh_hv'], service_type='ENGINE_OIL', interval_km=5000, last_service_km=47000).json()
        items = [{'service_type': 'ENGINE_OIL', 'interval_km': 10000, 'interval_months': 6, 'warning_before_km': 1000},
                 {'service_type': 'TRANSMISSION_OIL', 'interval_km': 40000}, {'service_type': 'AC_SERVICE', 'interval_months': 12}]
        made = client.post(PROGRAMS, json={'name': 'Bus service', 'target_kind': 'group', 'group_id': group, 'items': items}, headers=manager)
        assert made.status_code == 201 and made.json()['vehicles'] == 2 and made.json()['group_name'] == 'Buses' and len(made.json()['items']) == 3, made.text
        program = made.json()['id']
        assert client.post(PROGRAMS, json={'name': 'Bus service', 'target_kind': 'all', 'items': items}, headers=admin).status_code == 409
        assert client.post(PROGRAMS, json={'name': 'Bad', 'target_kind': 'group', 'group_id': 999999999, 'items': items}, headers=admin).status_code == 404
        assert client.post(PROGRAMS, json={'name': 'Bad', 'target_kind': 'all', 'items': [{'service_type': 'BATTERY'}]}, headers=admin).status_code == 422
        assert client.post(PROGRAMS, json={'name': 'Bad', 'target_kind': 'all', 'items': items[:1] * 2}, headers=admin).status_code == 422
        applied = client.post(f'{PROGRAMS}/{program}/apply', headers=admin)
        assert applied.status_code == 200 and applied.json() == {'vehicles': 2, 'added': 5, 'changed': 1}, applied.text
        by_key = {(item['vehicle_id'], item['service_type']): item for item in listing(client, admin)['reminders']}
        oil = by_key[(world['veh_hv'], 'ENGINE_OIL')]
        assert (oil['id'], oil['interval_km'], oil['interval_months'], oil['last_service_km'], oil['warning_before_km'], oil['program_name']) == \
            (own['id'], 10000, 6, 47000, 1000, 'Bus service'), 'the program sets the interval; the vehicle keeps its last service'
        assert by_key[(world['veh_hv'], 'TRANSMISSION_OIL')]['last_service_km'] == 50000, 'a new reminder counts from the odometer'
        assert by_key[(world['veh_spare'], 'AC_SERVICE')]['last_service_on'] == TODAY.isoformat()
        assert (world['veh_lv'], 'ENGINE_OIL') not in by_key, 'a vehicle outside the group is left alone'
        # applying again adds nothing; a reminder changed by hand becomes the vehicle's own
        assert client.post(f'{PROGRAMS}/{program}/apply', headers=admin).json() == {'vehicles': 2, 'added': 0, 'changed': 6}
        hand = save(client, admin, vehicle_id=world['veh_hv'], service_type='ENGINE_OIL', interval_km=7000)
        assert hand.json()['program_name'] is None and hand.json()['last_service_km'] == 47000
        # the other company cannot see, change, apply or delete it
        assert client.get(PROGRAMS, headers=other).json()['programs'] == []
        for call in (client.post(f'{PROGRAMS}/{program}/apply', headers=other), client.delete(f'{PROGRAMS}/{program}', headers=other),
                     client.put(f'{PROGRAMS}/{program}', json={'name': 'Mine', 'target_kind': 'all', 'items': items}, headers=other)):
            assert call.status_code in (403, 404)
        changed = client.put(f'{PROGRAMS}/{program}', json={'name': 'Heavy service', 'target_kind': 'class', 'target_class': 'HV', 'items': items[:2]}, headers=admin)
        assert changed.status_code == 200 and changed.json()['name'] == 'Heavy service' and changed.json()['group_id'] is None and len(changed.json()['items']) == 2
        assert client.delete(f'{PROGRAMS}/{program}', headers=admin).json() == {'deleted': True}
        left = set_by_hand(listing(client, admin))
        assert len(left) == 6 and all(item['program_name'] is None for item in left), 'the reminders it made stay on each vehicle'
    with SessionLocal() as db:
        actions = {row[0] for row in db.execute(text("SELECT action FROM security_audit WHERE company_id=:c AND action LIKE 'service_%'"), {'c': world['company_a']})}
    assert actions == {'service_reminder.save', 'service_program.create', 'service_program.apply', 'service_program.update', 'service_program.delete'}


def test_the_earlier_list_still_answers_with_time_only_reminders_in_it(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        save(client, admin, vehicle_id=world['veh_hv'], service_type='BATTERY', interval_months=24)
        save(client, admin, vehicle_id=world['veh_hv'], service_type='ENGINE_OIL', interval_km=10000, last_service_km=45000)
        old = client.get('/api/v1/maintenance-schedules', headers=admin)
        assert old.status_code == 200, old.text
        rows = {row['service_type']: row for row in old.json() if row['vehicle_id'] == world['veh_hv']}
        assert rows['ENGINE_OIL']['remaining_km'] == 5000 and rows['ENGINE_OIL']['status'] == 'OK'
        assert rows['BATTERY']['remaining_km'] is None and rows['BATTERY']['status'] == 'OK' and rows['BATTERY']['interval_km'] == 0
