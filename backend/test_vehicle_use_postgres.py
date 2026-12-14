"""Live check of Overview vehicle use on a real PostgreSQL database. Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_vehicle_use_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.models import Trip  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

USE = '/api/v1/fleet/overview/vehicle-use'


@pytest.fixture
def world(class_world, fresh_throttle):  # noqa: F811
    def clean():
        with SessionLocal() as db:
            db.execute(text('DELETE FROM trips WHERE company_id = :c'), {'c': class_world['company_a']})
            db.commit()
    clean()
    yield class_world
    clean()


def test_used_idle_and_busiest_for_the_managers_own_company(world):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for days_ago, km in ((1, 120.0), (3, 80.0)):           # the LV vehicle works this week
            start = now - timedelta(days=days_ago)
            db.add(Trip(company_id=world['company_a'], driver_id=world['lv']['id'], vehicle_id=world['veh_lv'], started_at=start,
                        ended_at=start + timedelta(hours=1), status='completed', distance_km=km, last_upload_at=start))
        start = now - timedelta(days=12)                         # the HV vehicle last drove 12 days ago
        db.add(Trip(company_id=world['company_a'], driver_id=world['hv']['id'], vehicle_id=world['veh_hv'], started_at=start,
                    ended_at=start + timedelta(hours=1), status='completed', distance_km=40, last_upload_at=start))
        db.commit()
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        body = client.get(USE, headers=manager).json()
        assert body['idle_days'] == 7 and body['used'] >= 1, body
        idle = {r['vehicle_id']: r for r in body['idle']}
        assert world['veh_hv'] in idle and idle[world['veh_hv']]['days_idle'] == 12 and world['veh_lv'] not in idle
        assert body['busiest'][0]['vehicle_id'] == world['veh_lv'] and body['busiest'][0]['km'] == 200 and body['busiest'][0]['trips'] == 2
        # another company and drivers see nothing of it
        assert client.get(USE, headers=staff(client, world['admin_b']), params={'company_id': world['company_a']}).status_code == 403
        assert client.get(USE, headers=driver_login(client, world, 'lv')).status_code == 403
