"""Live checks of the Assignment board on a real PostgreSQL database. Uses the companies of test_class_thresholds_postgres.py:
driver `lv` on the LV vehicle, driver `hv` on the HV vehicle, driver `none` without one, and a spare vehicle.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_assignment_board_postgres.py

Skipped when the variable is not set."""
import json
import os

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.models import Trip  # noqa: E402
from app.vehicle_handover import HandoverAssignment  # noqa: E402
from test_app_errors_postgres import super_admin  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

BOARD = '/api/v1/fleet/assignment-board'
LINKS = BOARD + '/links'


@pytest.fixture
def world(class_world, fresh_throttle):  # noqa: F811
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM handover_audit WHERE company_id = :c'), {'c': class_world['company_a']})
        db.commit()


def holders(world) -> dict:
    with SessionLocal() as db:
        rows = db.execute(text('SELECT id, assigned_driver_id FROM vehicles WHERE company_id = :c'), {'c': world['company_a']}).all()
    names = {world['veh_lv']: 'lv', world['veh_hv']: 'hv', world['veh_spare']: 'spare'}
    people = {world['lv']['id']: 'lv', world['hv']['id']: 'hv', world['none']['id']: 'none', None: None}
    return {names[vehicle]: people[driver] for vehicle, driver in rows}


def link(vehicle, driver):
    return {'vehicle_id': vehicle, 'driver_id': driver}


def test_the_board_shows_every_vehicle_with_its_driver_to_the_companys_managers(world):
    with TestClient(app) as client:
        board = client.get(BOARD, headers=staff(client, world['manager_a']))
        assert board.status_code == 200, board.text
        body = board.json()
        assert {v['id']: v['driver_id'] for v in body['vehicles']} == {world['veh_lv']: world['lv']['id'], world['veh_hv']: world['hv']['id'], world['veh_spare']: None}
        assert [v['plate_number'] for v in body['vehicles']] == sorted(v['plate_number'] for v in body['vehicles'])
        assert {d['id']: d['vehicle_id'] for d in body['drivers']} == {world['lv']['id']: world['veh_lv'], world['hv']['id']: world['veh_hv'], world['none']['id']: None}
        assert all(d['on_trip'] is False and d['handover'] is None and d['active'] is True for d in body['drivers']) and body['min_reason'] == 12
        assert 'phone' not in body['drivers'][0]
        # the other company sees its own (empty) board and never this one; a driver and a stranger see nothing
        other = staff(client, world['admin_b'])
        assert client.get(BOARD, headers=other).json()['vehicles'] == []
        assert client.get(f"{BOARD}?company_id={world['company_a']}", headers=other).status_code == 403
        assert client.get(BOARD, headers=driver_login(client, world, 'lv')).status_code == 403
        assert client.get(BOARD).status_code == 401
        root = super_admin(client, world)
        assert client.get(BOARD, headers=root).status_code == 422                      # a Super Admin says which company
        assert len(client.get(f"{BOARD}?company_id={world['company_a']}", headers=root).json()['vehicles']) == 3


def test_dropping_a_driver_links_him_at_once_and_a_swap_and_an_undo_work(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        # a free driver on the spare vehicle
        done = client.put(LINKS, headers=manager, json={'links': [link(world['veh_spare'], world['none']['id'])]})
        assert done.status_code == 200, done.text
        assert done.json() == {'changes': [{'vehicle_id': world['veh_spare'], 'from_driver_id': None, 'to_driver_id': world['none']['id']}], 'released': 0}
        assert holders(world) == {'lv': 'lv', 'hv': 'hv', 'spare': 'none'}
        # the driver's own app sees the new vehicle at once
        me = client.get('/api/v1/mobile/me', headers=driver_login(client, world, 'none'))
        assert me.status_code == 200 and f"THR-spare-{world['suffix']}" in me.text
        # the same drop again changes nothing
        assert client.put(LINKS, headers=manager, json={'links': [link(world['veh_spare'], world['none']['id'])]}).json()['changes'] == []

        # a taken vehicle: refused until the manager confirms, then its driver is left without one
        refused = client.put(LINKS, headers=manager, json={'links': [link(world['veh_lv'], world['none']['id'])]})
        assert refused.status_code == 409 and 'Confirm' in refused.json()['detail'] and holders(world)['lv'] == 'lv'
        replaced = client.put(LINKS, headers=manager, json={'links': [link(world['veh_lv'], world['none']['id'])], 'confirm_replace': True})
        assert replaced.status_code == 200 and holders(world) == {'lv': 'none', 'hv': 'hv', 'spare': None}

        # a swap is two links; undoing it is sending what was there
        swap = client.put(LINKS, headers=manager, json={'links': [link(world['veh_hv'], world['none']['id']), link(world['veh_lv'], world['hv']['id'])]})
        assert swap.status_code == 200, swap.text
        assert holders(world) == {'lv': 'hv', 'hv': 'none', 'spare': None}
        undo = [link(change['vehicle_id'], change['from_driver_id']) for change in swap.json()['changes']]
        assert client.put(LINKS, headers=manager, json={'links': undo, 'confirm_replace': True}).status_code == 200
        assert holders(world) == {'lv': 'none', 'hv': 'hv', 'spare': None}

        # taking the driver off
        assert client.put(LINKS, headers=manager, json={'links': [link(world['veh_lv'], None)]}).status_code == 200
        assert holders(world) == {'lv': None, 'hv': 'hv', 'spare': None}

        with SessionLocal() as db:
            audits = db.execute(text("SELECT detail, actor_role FROM security_audit WHERE action = 'vehicle.assignment_board_link' AND company_id = :c ORDER BY id"),
                                {'c': world['company_a']}).all()
        assert len(audits) == 5 and audits[0][1] == 'fleet_manager'
        assert json.loads(audits[0][0])['changes'] == [{'vehicle_id': world['veh_spare'], 'from': None, 'to': world['none']['id']}]


def test_what_the_board_refuses(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        other = staff(client, world['admin_b'])
        # another company's manager cannot reach these vehicles, by his own board or by naming the company
        assert client.put(LINKS, headers=other, json={'links': [link(world['veh_spare'], None)]}).status_code == 404
        assert client.put(LINKS, headers=other, json={'company_id': world['company_a'], 'links': [link(world['veh_spare'], None)]}).status_code == 403
        assert client.put(LINKS, headers=driver_login(client, world, 'lv'), json={'links': [link(world['veh_spare'], world['lv']['id'])]}).status_code == 403
        assert client.put(LINKS, json={'links': [link(world['veh_spare'], None)]}).status_code == 401
        # a driver of nowhere, the same vehicle or driver twice, too many links
        assert client.put(LINKS, headers=admin, json={'links': [link(world['veh_spare'], 999999999)]}).status_code == 422
        assert client.put(LINKS, headers=admin, json={'links': [link(world['veh_spare'], world['none']['id']), link(world['veh_lv'], world['none']['id'])]}).status_code == 422
        assert client.put(LINKS, headers=admin, json={'links': []}).status_code == 422
        # a passenger has no vehicle
        with SessionLocal() as db:
            db.execute(text("UPDATE drivers SET kind = 'passenger' WHERE id = :d"), {'d': world['none']['id']})
            db.commit()
        assert client.put(LINKS, headers=admin, json={'links': [link(world['veh_spare'], world['none']['id'])]}).status_code == 422
        with SessionLocal() as db:
            db.execute(text("UPDATE drivers SET kind = 'driver' WHERE id = :d"), {'d': world['none']['id']})
            # a trip is running for driver lv
            db.add(Trip(company_id=world['company_a'], driver_id=world['lv']['id'], vehicle_id=world['veh_lv'], status='active'))
            db.commit()
        for links in ([link(world['veh_lv'], None)], [link(world['veh_spare'], world['lv']['id'])], [link(world['veh_lv'], world['none']['id'])]):
            stopped = client.put(LINKS, headers=admin, json={'links': links, 'confirm_replace': True})
            assert stopped.status_code == 409 and 'trip running' in stopped.json()['detail'], links
        board = client.get(BOARD, headers=admin).json()
        assert {d['id']: d['on_trip'] for d in board['drivers']}[world['lv']['id']] is True
        assert holders(world) == {'lv': 'lv', 'hv': 'hv', 'spare': None}


def test_a_handover_made_in_the_app_is_overridden_only_with_a_reason(world):
    with SessionLocal() as db:
        db.add(HandoverAssignment(company_id=world['company_a'], vehicle_id=world['veh_hv'], driver_id=world['hv']['id'], status='active'))
        db.commit()
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        board = client.get(BOARD, headers=admin).json()
        assert {v['id']: v['handover'] for v in board['vehicles']}[world['veh_hv']] == 'active'
        for body in ({'links': [link(world['veh_hv'], None)]}, {'links': [link(world['veh_hv'], None)], 'reason': 'too short'},
                     {'links': [link(world['veh_spare'], world['hv']['id'])]}):
            refused = client.put(LINKS, headers=admin, json=body)
            assert refused.status_code == 409 and 'condition report' in refused.json()['detail'], body
        assert holders(world)['hv'] == 'hv'
        done = client.put(LINKS, headers=admin, json={'links': [link(world['veh_spare'], world['hv']['id'])], 'reason': 'Moved to the spare truck for the week'})
        assert done.status_code == 200 and done.json()['released'] == 1
        assert holders(world) == {'lv': 'lv', 'hv': None, 'spare': 'hv'}
        with SessionLocal() as db:
            assert db.execute(text('SELECT status, ended_at IS NOT NULL FROM handover_assignments WHERE company_id = :c'), {'c': world['company_a']}).all() == [('administratively_released', True)]
            trail = db.execute(text('SELECT action, detail FROM handover_audit WHERE company_id = :c'), {'c': world['company_a']}).all()
            assert trail == [('administrative_release', 'Assignment board: Moved to the spare truck for the week')]
            # a handover waiting for review is reviewed first, whatever is written
            db.add(HandoverAssignment(company_id=world['company_a'], vehicle_id=world['veh_lv'], driver_id=world['lv']['id'], status='pending_return'))
            db.commit()
        waiting = client.put(LINKS, headers=admin, json={'links': [link(world['veh_lv'], None)], 'reason': 'Moved to the spare truck for the week'})
        assert waiting.status_code == 409 and 'waiting for review' in waiting.json()['detail'] and holders(world)['lv'] == 'lv'


def test_a_custom_role_needs_manage_on_the_page(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        made = client.post('/api/v1/roles', headers=admin, json={'name': 'Board viewer', 'permissions': {'assignment-board': 'view'}})
        assert made.status_code == 201, made.text
        with SessionLocal() as db:
            db.execute(text('UPDATE users SET custom_role_id = :r WHERE id = :u'), {'r': made.json()['id'], 'u': world['manager_a']['id']})
            db.commit()
        try:
            viewer = staff(client, world['manager_a'])
            assert client.get(BOARD, headers=viewer).status_code == 200
            assert client.put(LINKS, headers=viewer, json={'links': [link(world['veh_spare'], world['none']['id'])]}).status_code == 403
        finally:
            with SessionLocal() as db:
                db.execute(text('UPDATE users SET custom_role_id = NULL WHERE id = :u'), {'u': world['manager_a']['id']})
                db.execute(text('DELETE FROM company_roles WHERE id = :r'), {'r': made.json()['id']})
                db.commit()
        assert holders(world)['spare'] is None
