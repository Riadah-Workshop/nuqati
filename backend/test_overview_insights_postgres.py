"""Live checks of the Overview insights on a real PostgreSQL database: the strip counts what is there, the safety picture answers
with and without trips, the target is kept, roles and the other company. Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_overview_insights_postgres.py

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

URL = '/api/v1/fleet/overview/insights'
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
        db.execute(text('DELETE FROM fleet_documents WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM maintenance_schedules WHERE company_id = ANY(:c)'), {'c': companies})
        db.commit()


def test_a_company_with_nothing_yet_answers_calmly(world):
    with TestClient(app) as client:
        reply = client.get(URL, headers=staff(client, world['admin_a']))
        assert reply.status_code == 200, reply.text
        body = reply.json()
        assert body['attention'] == [] and body['today'] == TODAY.isoformat()
        safety = body['safety']
        assert safety['score'] is None and safety['change'] is None and safety['target'] is None and len(safety['trend']) == 8
        assert safety['drivers'] == {'best': [], 'weakest': [], 'scored': 0, 'unscored': 0} and safety['behaviours'] == []


def test_the_strip_counts_tickets_services_and_documents(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        late = (TODAY - timedelta(days=2)).isoformat()
        first = client.post('/api/v1/workshop/assistance/requests', json={'vehicle_id': world['veh_hv'], 'title': 'Oil leak', 'due_on': TODAY.isoformat()}, headers=admin).json()['id']
        client.post('/api/v1/workshop/assistance/requests', json={'vehicle_id': world['veh_hv'], 'title': 'Noise'}, headers=admin)
        with SessionLocal() as db:   # yesterday's due day cannot be asked for through the page, so it is written here
            db.execute(text('UPDATE workshop_assistance_requests SET due_on = :d WHERE id = :i'), {'d': late, 'i': first})
            db.execute(text('UPDATE vehicles SET odometer_km = 50000 WHERE id = :v'), {'v': world['veh_hv']})
            db.commit()
        assert client.put('/api/v1/service-reminders', json={'vehicle_id': world['veh_hv'], 'service_type': 'ENGINE_OIL', 'interval_km': 5000, 'last_service_km': 40000}, headers=admin).status_code == 200
        assert client.put('/api/v1/service-reminders', json={'vehicle_id': world['veh_hv'], 'service_type': 'BATTERY', 'interval_months': 24,
                                                             'last_service_on': (TODAY - timedelta(days=725)).isoformat(), 'warning_before_days': 30}, headers=admin).status_code == 200
        assert client.put(f"/api/v1/fleet/documents/vehicle/{world['veh_hv']}/insurance", json={'expires_on': late}, headers=admin).status_code == 200
        assert client.put(f"/api/v1/fleet/documents/vehicle/{world['veh_hv']}/mvpi", json={'expires_on': (TODAY + timedelta(days=10)).isoformat()}, headers=admin).status_code == 200
        body = client.get(URL, headers=admin).json()
        found = {item['key']: item['count'] for item in body['attention']}
        assert found == {'tickets_overdue': 1, 'services_overdue': 1, 'documents_expired': 1, 'services_due_soon': 1, 'documents_expiring': 1, 'tickets_open': 1}, body['attention']
        assert [item['key'] for item in body['attention']][:3] == ['tickets_overdue', 'services_overdue', 'documents_expired'], 'what is serious first'
        # the other company sees none of it
        assert client.get(URL, headers=staff(client, world['admin_b'])).json()['attention'] == []


def test_the_target_is_kept_and_only_managers_set_it(world):
    with TestClient(app) as client:
        admin, manager, other, driver = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b']), driver_login(client, world, 'hv')
        assert client.put('/api/v1/fleet/overview/safety-target', json={'target': 90}, headers=manager).json() == {'target': 90}
        assert client.get(URL, headers=admin).json()['safety']['target'] == 90
        assert client.get(URL, headers=other).json()['safety']['target'] is None, 'each company has its own'
        for bad in (10, 150):
            assert client.put('/api/v1/fleet/overview/safety-target', json={'target': bad}, headers=admin).status_code == 422
        assert client.put('/api/v1/fleet/overview/safety-target', json={'target': None}, headers=admin).json() == {'target': None}
        assert client.get(URL, headers=admin).json()['safety']['target'] is None
        assert client.put('/api/v1/fleet/overview/safety-target', json={'target': 80}, headers=driver).status_code in (401, 403)
        assert client.get(URL, headers=driver).status_code in (401, 403)
