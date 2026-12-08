"""Live checks of workshop tickets on a real PostgreSQL database: a driver's request becomes a ticket, a manager works it and
the timeline records it, a manager opens one himself and from a reminder, roles, and the other company. Uses the companies,
drivers and vehicles of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_workshop_tickets_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401
from riyadh_today import steady_today  # noqa: E402

BASE = '/api/v1/workshop/assistance/requests'
TODAY = steady_today()   # waits for midnight first when the day is about to change (riyadh_today.py)


@pytest.fixture
def world(class_world):
    companies = [class_world['company_a'], class_world['company_b']]
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM announcement_recipients WHERE announcement_id IN (SELECT id FROM announcements WHERE company_id = ANY(:c))'), {'c': companies})
        db.execute(text('DELETE FROM announcements WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM workshop_ticket_events WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM workshop_assistance_requests WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM maintenance_schedules WHERE company_id = ANY(:c)'), {'c': companies})
        db.commit()


def listing(client, headers, world):
    reply = client.get(f"{BASE}?company_id={world['company_a']}", headers=headers)
    assert reply.status_code == 200, reply.text
    return {row['id']: row for row in reply.json()}


def events(client, headers, ticket):
    reply = client.get(f'{BASE}/{ticket}/events', headers=headers)
    assert reply.status_code == 200, reply.text
    return [(e['kind'], e['from_value'], e['to_value'], e['note'], e['actor_name']) for e in reply.json()['events']]


def test_a_drivers_request_is_a_ticket_that_a_manager_works_to_the_end(world):
    with TestClient(app) as client:
        driver, admin, manager = driver_login(client, world, 'hv'), staff(client, world['admin_a']), staff(client, world['manager_a'])
        sent = client.post('/api/v1/mobile/assistance/requests', json={'category': 'towing', 'description': 'Flat tyre on the highway'}, headers=driver)
        assert sent.status_code == 200, sent.text
        ticket = sent.json()['id']
        row = listing(client, admin, world)[ticket]
        assert (row['status'], row['priority'], row['source'], row['due_on'], row['assignee']) == ('new', 'high', 'driver', (TODAY + timedelta(days=1)).isoformat(), '')
        assert [e[:3] for e in events(client, admin, ticket)] == [('opened', '', 'new')]
        # the call the page always made (state and note only) still works, and leaves the ticket fields alone
        assert client.patch(f'{BASE}/{ticket}', json={'status': 'in_progress', 'resolution_note': 'Tow truck sent'}, headers=manager).status_code == 200
        assert listing(client, admin, world)[ticket]['priority'] == 'high'
        worked = client.patch(f'{BASE}/{ticket}', json={'status': 'at_workshop', 'resolution_note': 'Tow truck sent', 'priority': 'critical',
                                                         'assignee': '  Khalid   (tyres) ', 'due_on': TODAY.isoformat()}, headers=admin)
        assert worked.status_code == 200, worked.text
        assert client.post(f'{BASE}/{ticket}/notes', json={'note': 'Two tyres needed, not one'}, headers=manager).status_code == 201
        closed = client.patch(f'{BASE}/{ticket}', json={'status': 'resolved', 'resolution_note': 'Two tyres replaced', 'cost': 1250.5}, headers=admin)
        assert closed.status_code == 200
        row = listing(client, admin, world)[ticket]
        assert (row['status'], row['assignee'], row['priority'], float(row['cost']), row['resolution_note']) == ('resolved', 'Khalid (tyres)', 'critical', 1250.5, 'Two tyres replaced')
        assert row['resolved_at'] is not None
        timeline = events(client, manager, ticket)
        assert [(kind, old, new) for kind, old, new, _note, _who in timeline] == [
            ('opened', '', 'new'), ('status', 'new', 'in_progress'), ('status', 'in_progress', 'at_workshop'), ('priority', 'high', 'critical'),
            ('assign', '', 'Khalid (tyres)'), ('due', (TODAY + timedelta(days=1)).isoformat(), TODAY.isoformat()), ('note', '', ''),
            ('status', 'at_workshop', 'resolved'), ('cost', '', '1250.5')]
        assert timeline[1][3] == 'Tow truck sent' and timeline[6][3] == 'Two tyres needed, not one' and timeline[7][3] == 'Two tyres replaced'
        assert timeline[0][4] and timeline[1][4], 'who did it is on every line'
        # reopening clears the resolved time
        assert client.patch(f'{BASE}/{ticket}', json={'status': 'in_progress', 'resolution_note': 'Two tyres replaced'}, headers=admin).status_code == 200
        assert listing(client, admin, world)[ticket]['resolved_at'] is None
        # the driver still reads his request, with its state
        mine = client.get('/api/v1/mobile/assistance/requests', headers=driver).json()
        assert mine[0]['id'] == ticket and mine[0]['status'] == 'in_progress'
    with SessionLocal() as db:
        told = db.execute(text("SELECT count(*) FROM announcements WHERE company_id=:c AND link_kind='workshop_request' AND link_id=:t"),
                          {'c': world['company_a'], 't': ticket}).scalar_one()
    assert told == 4, 'one message to the driver for each new state'


def test_a_manager_opens_a_ticket_himself_and_from_a_reminder(world):
    with TestClient(app) as client:
        admin, manager, driver = staff(client, world['admin_a']), staff(client, world['manager_a']), driver_login(client, world, 'hv')
        opened = client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': '  Strange   noise from the gearbox ', 'priority': 'low', 'assignee': 'Main workshop'}, headers=manager)
        assert opened.status_code == 201 and opened.json()['status'] == 'assigned' and opened.json()['due_on'] == (TODAY + timedelta(days=7)).isoformat(), opened.text
        row = listing(client, admin, world)[opened.json()['id']]
        assert (row['title'], row['source'], row['driver_id'], row['opened_by_name'] != '') == ('Strange noise from the gearbox', 'manager', world['hv']['id'], True)
        assert [t['id'] for t in client.get('/api/v1/mobile/assistance/requests', headers=driver).json()] == [opened.json()['id']], 'the driver of the vehicle sees it'
        # a vehicle without a driver needs one chosen; nothing to say is refused; so is a made-up priority
        assert client.post(BASE, json={'vehicle_id': world['veh_spare'], 'title': 'Check brakes'}, headers=admin).status_code == 422
        assert client.post(BASE, json={'vehicle_id': world['veh_spare'], 'title': 'Check brakes', 'driver_id': world['lv']['id']}, headers=admin).status_code == 201
        assert client.post(BASE, json={'vehicle_id': world['veh_hv']}, headers=admin).status_code == 422
        assert client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': 'x', 'priority': 'urgent'}, headers=admin).status_code == 422
        # from a service reminder: once while it is open
        reminder = client.put('/api/v1/service-reminders', json={'vehicle_id': world['veh_hv'], 'service_type': 'BRAKE_PADS', 'interval_km': 30000}, headers=admin).json()['id']
        first = client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': 'Service due: Brake pads', 'priority': 'high', 'reminder_id': reminder}, headers=admin)
        assert first.status_code == 201 and listing(client, admin, world)[first.json()['id']]['source'] == 'reminder'
        assert client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': 'Again', 'reminder_id': reminder}, headers=admin).status_code == 409
        assert client.post(BASE, json={'vehicle_id': world['veh_lv'], 'title': 'Wrong vehicle', 'reminder_id': reminder}, headers=admin).status_code == 404
        assert client.patch(f"{BASE}/{first.json()['id']}", json={'status': 'resolved', 'resolution_note': 'Done'}, headers=admin).status_code == 200
        assert client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': 'Next time', 'reminder_id': reminder}, headers=admin).status_code == 201


def test_roles_and_the_other_company(world):
    with TestClient(app) as client:
        admin, other, driver = staff(client, world['admin_a']), staff(client, world['admin_b']), driver_login(client, world, 'hv')
        ticket = client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': 'Oil leak'}, headers=admin).json()['id']
        # the other company cannot open one on this vehicle, nor read, change or note this one
        assert client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': 'Mine'}, headers=other).status_code in (403, 404)
        assert client.get(f'{BASE}/{ticket}/events', headers=other).status_code in (403, 404)
        assert client.patch(f'{BASE}/{ticket}', json={'status': 'cancelled'}, headers=other).status_code in (403, 404)
        assert client.post(f'{BASE}/{ticket}/notes', json={'note': 'hello'}, headers=other).status_code in (403, 404)
        assert client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': 'Other driver', 'driver_id': 999999999}, headers=admin).status_code == 404
        # a driver's sign-in is not a manager's
        assert client.post(BASE, json={'vehicle_id': world['veh_hv'], 'title': 'Mine'}, headers=driver).status_code in (401, 403)
        assert client.get(f'{BASE}/{ticket}/events', headers=driver).status_code in (401, 403)
        # bad values
        assert client.patch(f'{BASE}/{ticket}', json={'status': 'lost'}, headers=admin).status_code == 422
        assert client.patch(f'{BASE}/{ticket}', json={'status': 'new', 'priority': 'urgent'}, headers=admin).status_code == 422
        assert client.patch(f'{BASE}/{ticket}', json={'status': 'new', 'cost': -5}, headers=admin).status_code == 422
        assert client.post(f'{BASE}/{ticket}/notes', json={'note': '   '}, headers=admin).status_code == 422
        # clearing the due day and the cost
        assert client.patch(f'{BASE}/{ticket}', json={'status': 'new', 'cost': 80}, headers=admin).status_code == 200
        assert client.patch(f'{BASE}/{ticket}', json={'status': 'new', 'clear_due': True, 'clear_cost': True}, headers=admin).status_code == 200
        row = listing(client, admin, world)[ticket]
        assert row['due_on'] is None and row['cost'] is None
    with SessionLocal() as db:
        actions = {row[0] for row in db.execute(text("SELECT action FROM security_audit WHERE company_id=:c AND action LIKE 'assistance.%'"), {'c': world['company_a']})}
    assert actions == {'assistance.open', 'assistance.update'}
