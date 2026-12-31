"""Live checks of journey management on a real PostgreSQL database: the company switch, the settings, the gate, the risk and the
approval routes, who may decide, the journey's states, the two companies kept apart. Uses the companies of
test_class_thresholds_postgres.py: driver `lv` on the LV vehicle, driver `hv` on the HV vehicle, driver `none`, a spare HV vehicle.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_journeys_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timedelta

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_app_errors_postgres import super_admin  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401
from app import journey_logic as rules  # noqa: E402  (after the line above: it points the application at the test database)

BASE = '/api/v1/fleet/journeys'
SETTINGS = BASE + '/settings'


@pytest.fixture
def world(class_world, fresh_throttle):  # noqa: F811
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM fleet_documents WHERE company_id = :c'), {'c': class_world['company_a']})
        db.commit()


def at(days: int, hour: int, hours: float = 1.0) -> dict:
    """A plan `days` from today starting at `hour` Riyadh time."""
    start = (datetime.now(rules.RIYADH) + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return {'planned_start': start.isoformat(), 'planned_end': (start + timedelta(hours=hours)).isoformat()}


def plan(world, vehicle='lv', driver='lv', days=2, hour=9, hours=1.0, **more):
    body = {'vehicle_id': world['veh_' + vehicle], 'driver_id': world[driver]['id'], 'origin': 'Dammam depot', 'destination': 'Jubail site',
            **at(days, hour, hours)}
    body.update(more)
    return body


def switch_on(client, world, **settings):
    reply = client.put(SETTINGS, json={'settings': {'enabled': True, **settings}}, headers=staff(client, world['admin_a']))
    assert reply.status_code == 200, reply.text
    return reply.json()


def test_a_company_is_switched_off_until_its_admin_switches_it_on(world):
    with TestClient(app) as client:
        manager, admin = staff(client, world['manager_a']), staff(client, world['admin_a'])
        listed = client.get(BASE, headers=manager)
        assert listed.status_code == 200 and listed.json()['enabled'] is False and listed.json()['journeys'] == []
        assert client.post(BASE, json=plan(world), headers=manager).status_code == 409
        assert client.post(BASE + '/assess', json=plan(world), headers=manager).status_code == 409
        shown = client.get(SETTINGS, headers=manager).json()
        assert shown['settings'] == rules.default_settings() and len(shown['factors']) == len(rules.FACTORS)
        assert [r['id'] for r in shown['routes']] == list(rules.ROUTES)
        # only the company admin changes the settings; a wrong value changes nothing
        assert client.put(SETTINGS, json={'settings': {'enabled': True}}, headers=manager).status_code == 403
        assert client.put(SETTINGS, json={'settings': {'bands': {'high': 5}}}, headers=admin).status_code == 422
        assert client.put(SETTINGS, json={'settings': {'routes': {'low': 'three'}}}, headers=admin).status_code == 422
        after = client.put(SETTINGS, json={'settings': {'enabled': True, 'factors': {'night': {'points': 30}}}}, headers=admin)
        assert after.status_code == 200 and after.json()['settings']['enabled'] is True
        assert after.json()['settings']['factors']['night'] == {'on': True, 'points': 30}
        assert client.get(BASE, headers=manager).json()['enabled'] is True
        with SessionLocal() as db:
            detail = db.execute(text("SELECT detail FROM security_audit WHERE action = 'journey.settings_update' AND company_id = :c"),
                                {'c': world['company_a']}).scalar_one()
        assert 'factors.night' in str(detail) and 'enabled' in str(detail)
        # the other company is still off, and a driver or a stranger reads nothing
        assert client.get(BASE, headers=staff(client, world['admin_b'])).json()['enabled'] is False
        assert client.get(BASE, headers=driver_login(client, world, 'lv')).status_code == 403
        assert client.get(BASE).status_code in (401, 403)


def test_a_low_risk_journey_is_approved_at_once_then_started_and_completed(world):
    with TestClient(app) as client:
        switch_on(client, world)
        manager = staff(client, world['manager_a'])
        preview = client.post(BASE + '/assess', json=plan(world), headers=manager)
        assert preview.status_code == 200, preview.text
        assert preview.json()['level'] == 'low' and preview.json()['route'] == 'auto' and preview.json()['blocks'] == []
        assert client.get(BASE, headers=manager).json()['journeys'] == [], 'a preview saves nothing'
        made = client.post(BASE, json=plan(world, purpose='  Deliver   spare parts '), headers=manager)
        assert made.status_code == 201, made.text
        journey = made.json()
        assert journey['status'] == 'approved' and journey['steps_needed'] == 0 and journey['risk_level'] == 'low' and journey['decided_at']
        assert journey['purpose'] == 'Deliver spare parts' and journey['driver_name'].startswith('lv ') and journey['vehicle_class'] == 'LV'
        assert journey['factors'] == [] and journey['requested_by'] == world['manager_a']['id']
        one = BASE + f"/{journey['id']}"
        assert client.post(one + '/decision', json={'approve': True}, headers=staff(client, world['admin_a'])).status_code == 409
        assert client.post(one + '/complete', json={}, headers=manager).status_code == 409
        started = client.post(one + '/start', json={}, headers=manager)
        assert started.status_code == 200 and started.json()['status'] == 'in_progress' and started.json()['started_at']
        assert client.post(one + '/cancel', json={'note': 'changed plans'}, headers=manager).status_code == 409
        done = client.post(one + '/complete', json={'note': 'Road works near Jubail'}, headers=manager)
        assert done.status_code == 200 and done.json()['status'] == 'completed' and done.json()['closing_note'] == 'Road works near Jubail'
        listed = client.get(BASE, params={'status': 'completed'}, headers=manager).json()
        assert [j['id'] for j in listed['journeys']] == [journey['id']] and listed['waiting'] == 0
        assert client.get(BASE, params={'status': 'flying'}, headers=manager).status_code == 422


def test_a_medium_risk_waits_for_one_manager_who_is_not_the_requester(world):
    with TestClient(app) as client:
        switch_on(client, world)
        manager, admin = staff(client, world['manager_a']), staff(client, world['admin_a'])
        made = client.post(BASE, json=plan(world, hour=21, weather='fog'), headers=manager)             # night 15 + weather 15 + alone? no: paved
        assert made.status_code == 201, made.text
        journey = made.json()
        assert (journey['status'], journey['risk_level'], journey['approval_route'], journey['steps_needed']) == ('requested', 'medium', 'one', 1)
        assert [f['id'] for f in journey['factors']] == ['night', 'bad_weather'] and journey['risk_score'] == 30
        one = BASE + f"/{journey['id']}"
        assert client.get(BASE, headers=admin).json()['waiting'] == 1
        assert client.post(one + '/start', json={}, headers=manager).status_code == 409, 'not approved yet'
        own = client.post(one + '/decision', json={'approve': True}, headers=manager)
        assert own.status_code == 403 and 'Someone else' in own.json()['detail']
        approved = client.post(one + '/decision', json={'approve': True, 'note': 'Take the coast road'}, headers=admin)
        assert approved.status_code == 200, approved.text
        body = approved.json()
        assert body['status'] == 'approved' and body['steps_done'] == 1
        assert [(a['step'], a['decision'], a['user_role'], a['note']) for a in body['approvals']] == [(1, 'approved', 'company_admin', 'Take the coast road')]
        assert client.post(one + '/decision', json={'approve': True}, headers=admin).status_code == 409
        # with self approval allowed, the requester approves his own next request
        switch_on(client, world, self_approval=True)
        second = client.post(BASE, json=plan(world, days=3, hour=21, weather='fog'), headers=manager).json()
        assert client.post(BASE + f"/{second['id']}/decision", json={'approve': True}, headers=manager).json()['status'] == 'approved'


def test_a_high_risk_needs_a_manager_and_then_the_company_admin_two_people(world):
    with TestClient(app) as client:
        switch_on(client, world)
        manager, admin, support = staff(client, world['manager_a']), staff(client, world['admin_a']), super_admin(client, world)
        made = client.post(BASE, json=plan(world, vehicle='hv', driver='hv', hour=21, cargo='hazardous', road='unpaved'), headers=manager)
        assert made.status_code == 201, made.text
        journey = made.json()
        assert (journey['risk_level'], journey['approval_route'], journey['steps_needed']) == ('high', 'two', 2)
        assert {f['id'] for f in journey['factors']} == {'night', 'road_unpaved', 'lone_remote', 'heavy_vehicle', 'cargo_hazardous'}
        one = BASE + f"/{journey['id']}"
        first = client.post(one + '/decision', json={'approve': True}, headers=admin)
        assert first.status_code == 200 and first.json()['status'] == 'requested' and first.json()['steps_done'] == 1 and first.json()['decided_at'] is None
        again = client.post(one + '/decision', json={'approve': True}, headers=admin)
        assert again.status_code == 403 and 'first step' in again.json()['detail']
        assert client.post(one + '/decision', json={'approve': True}, headers=manager).status_code == 403    # the second step is the admin's
        second = client.post(one + '/decision', json={'approve': True}, headers=support)
        assert second.status_code == 200 and second.json()['status'] == 'approved' and second.json()['steps_done'] == 2
        assert [a['step'] for a in second.json()['approvals']] == [1, 2]
        with SessionLocal() as db:
            actions = [r[0] for r in db.execute(text("SELECT action FROM security_audit WHERE target_type = 'journey' AND target_id = :i ORDER BY id"),
                                                {'i': str(journey['id'])})]
        assert actions == ['journey.request', 'journey.decision', 'journey.decision']


def test_a_rejection_and_a_cancellation_need_a_reason(world):
    with TestClient(app) as client:
        switch_on(client, world)
        manager, admin = staff(client, world['manager_a']), staff(client, world['admin_a'])
        journey = client.post(BASE, json=plan(world, hour=21, weather='dust'), headers=manager).json()
        one = BASE + f"/{journey['id']}"
        assert client.post(one + '/decision', json={'approve': False}, headers=admin).status_code == 422
        rejected = client.post(one + '/decision', json={'approve': False, 'note': 'Dust storm warning: go tomorrow'}, headers=admin)
        assert rejected.status_code == 200 and rejected.json()['status'] == 'rejected' and rejected.json()['steps_done'] == 0
        assert rejected.json()['approvals'][0]['decision'] == 'rejected'
        assert client.post(one + '/cancel', json={'note': 'x'}, headers=manager).status_code == 409
        # a rejected journey frees the driver and the vehicle for the same time
        again = client.post(BASE, json=plan(world, hour=21, weather='dust'), headers=manager)
        assert again.status_code == 201, again.text
        other = BASE + f"/{again.json()['id']}"
        assert client.post(other + '/cancel', json={}, headers=manager).status_code == 422
        cancelled = client.post(other + '/cancel', json={'note': 'Customer postponed'}, headers=manager)
        assert cancelled.status_code == 200 and cancelled.json()['status'] == 'cancelled' and cancelled.json()['closing_note'] == 'Customer postponed'


def test_the_gate_blocks_expired_documents_busy_drivers_and_wrong_plans(world):
    with TestClient(app) as client:
        switch_on(client, world)
        manager, admin = staff(client, world['manager_a']), staff(client, world['admin_a'])
        first = client.post(BASE, json=plan(world), headers=manager)
        assert first.status_code == 201, first.text
        # the same driver in another vehicle, and the same vehicle with another driver, at an overlapping time
        busy = client.post(BASE, json=plan(world, vehicle='hv', hours=2), headers=manager)
        assert busy.status_code == 409 and busy.json()['detail'] == 'This journey cannot be asked for: driver_busy'
        busy = client.post(BASE, json=plan(world, driver='none'), headers=manager)
        assert busy.status_code == 409 and busy.json()['detail'].endswith(': vehicle_busy')
        later = client.post(BASE, json=plan(world, hour=10), headers=manager)                           # starts as the first one ends
        assert later.status_code == 201, later.text
        # a driver who does not hold the vehicle is a warning the approver sees, not a block
        loose = client.post(BASE + '/assess', json=plan(world, vehicle='hv', driver='none', days=4), headers=manager).json()
        assert loose['blocks'] == [] and [w['id'] for w in loose['warnings']] == ['not_assigned']
        # a vehicle with no driver is Parked (the database sets it), and only an Active vehicle goes on a journey
        spare = client.post(BASE + '/assess', json=plan(world, vehicle='spare', driver='none', days=4), headers=manager).json()
        assert spare['blocks'] == [{'id': 'vehicle_not_active', 'detail': 'parked'}]
        # an expired document blocks; the company may make it a warning
        with SessionLocal() as db:
            db.execute(text("INSERT INTO fleet_documents (company_id, vehicle_id, kind, expires_on) VALUES (:c, :v, 'insurance', CURRENT_DATE - 3)"),
                       {'c': world['company_a'], 'v': world['veh_hv']})
            db.execute(text("INSERT INTO fleet_documents (company_id, driver_id, kind, expires_on) VALUES (:c, :d, 'licence', CURRENT_DATE + 2)"),
                       {'c': world['company_a'], 'd': world['hv']['id']})
            db.commit()
        blocked = client.post(BASE, json=plan(world, vehicle='hv', driver='hv', days=5), headers=manager)
        assert blocked.status_code == 409 and blocked.json()['detail'].endswith(': documents')
        checked = client.post(BASE + '/assess', json=plan(world, vehicle='hv', driver='hv', days=5), headers=manager).json()
        assert checked['blocks'] == [{'id': 'documents', 'detail': ['insurance']}]
        assert client.put(SETTINGS, json={'settings': {'gates': {'documents': 'warn'}}}, headers=admin).status_code == 200
        allowed = client.post(BASE, json=plan(world, vehicle='hv', driver='hv', days=5), headers=manager)
        assert allowed.status_code == 201, allowed.text
        assert [w['id'] for w in allowed.json()['warnings']] == ['documents']
        assert 'driver_document_expiring' in [f['id'] for f in allowed.json()['factors']]
        # wrong plans
        assert client.post(BASE, json=plan(world, days=6, hours=-1), headers=manager).status_code == 422
        assert client.post(BASE, json=plan(world, days=-1), headers=manager).status_code == 422
        assert client.post(BASE, json=plan(world, days=6, hours=80), headers=manager).status_code == 422
        assert client.post(BASE, json=plan(world, days=6, origin='   '), headers=manager).status_code == 422
        assert client.post(BASE, json=plan(world, days=6, road='river'), headers=manager).status_code == 422
        assert client.post(BASE, json=plan(world, days=6, passengers=-1), headers=manager).status_code == 422
        # a vehicle that is not Active
        with SessionLocal() as db:
            db.execute(text("UPDATE vehicles SET assigned_driver_id = NULL WHERE id = :v"), {'v': world['veh_lv']})
            db.execute(text("UPDATE vehicles SET status = 'in_workshop' WHERE id = :v"), {'v': world['veh_lv']})
            db.commit()
        parked = client.post(BASE, json=plan(world, days=7), headers=manager)
        assert parked.status_code == 409 and 'vehicle_not_active' in parked.json()['detail']
        checked = client.post(BASE + '/assess', json=plan(world, days=7), headers=manager).json()
        assert checked['blocks'][0] == {'id': 'vehicle_not_active', 'detail': 'in_workshop'}


def test_the_two_companies_never_see_each_others_journeys(world):
    with TestClient(app) as client:
        switch_on(client, world)
        manager, other, support = staff(client, world['manager_a']), staff(client, world['admin_b']), super_admin(client, world)
        journey = client.post(BASE, json=plan(world, hour=21, weather='rain'), headers=manager).json()
        one = BASE + f"/{journey['id']}"
        assert client.get(one, headers=manager).status_code == 200
        assert client.get(one, headers=other).status_code == 404
        assert client.post(one + '/decision', json={'approve': True}, headers=other).status_code == 404
        assert client.post(one + '/cancel', json={'note': 'not mine'}, headers=other).status_code == 404
        assert client.get(BASE, headers=other).json()['journeys'] == []
        # company B cannot plan with company A's vehicle or driver, even when it is switched on
        assert client.put(SETTINGS, json={'settings': {'enabled': True}}, headers=other).status_code == 200
        assert client.post(BASE, json=plan(world, days=4), headers=other).status_code == 404
        # support works in a company it names
        assert client.get(BASE, headers=support).status_code == 422
        seen = client.get(BASE, params={'company_id': world['company_a']}, headers=support).json()
        assert [j['id'] for j in seen['journeys']] == [journey['id']] and seen['waiting'] == 1
        assert client.get(one, headers=support).status_code == 200
        with SessionLocal() as db:
            assert db.execute(text('SELECT count(*) FROM journeys WHERE company_id = :c'), {'c': world['company_b']}).scalar_one() == 0
