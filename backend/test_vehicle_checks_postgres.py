"""Live checks of the vehicle checks on a real PostgreSQL database. Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_vehicle_checks_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.models import DriverLocation, Trip  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

CHECKS = '/api/v1/fleet/vehicle-checks'


@pytest.fixture
def world(class_world, fresh_throttle):  # noqa: F811
    def clean():
        with SessionLocal() as db:
            db.execute(text('DELETE FROM driver_locations WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text('DELETE FROM trips WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text("DELETE FROM security_audit WHERE action = 'vehicle_check.review' AND company_id = :c"), {'c': class_world['company_a']})
            db.commit()
    clean()
    yield class_world
    clean()


def add(world, tag, start_min_ago, length_min, first, last):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        start = now - timedelta(minutes=start_min_ago)
        trip = Trip(company_id=world['company_a'], driver_id=world[tag]['id'], vehicle_id=world['veh_lv'], started_at=start,
                    ended_at=start + timedelta(minutes=length_min), status='completed', last_upload_at=now)
        db.add(trip)
        db.flush()
        for at, (lat, lon) in ((start + timedelta(seconds=30), first), (start + timedelta(minutes=length_min - 1), last)):
            db.add(DriverLocation(company_id=world['company_a'], driver_id=world[tag]['id'], trip_id=trip.id, latitude=lat, longitude=lon,
                                  accuracy_m=8, speed_kmh=30, recorded_at=at))
        db.commit()
        return trip.id


def test_a_trip_started_far_from_the_vehicle_and_two_phones_on_one_vehicle_are_listed_and_reviewed(world):
    yard, far = (24.7136, 46.6753), (24.7400, 46.7000)
    add(world, 'hv', 300, 60, far, yard)                     # parked in the yard
    second = add(world, 'lv', 180, 90, far, far)             # started almost 4 km away
    add(world, 'hv', 150, 30, far, far)                      # and another phone drove it at the same time
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        body = client.get(CHECKS, headers=manager).json()
        kinds = sorted((c['kind'], c['trip_id'] == second) for c in body['checks'])
        assert ('far_start', True) in kinds and any(k == 'two_phones' for k, _ in kinds), body
        far_start = next(c for c in body['checks'] if c['kind'] == 'far_start' and c['trip_id'] == second)
        assert far_start['plate_number'].startswith('THR-lv') and far_start['driver'].startswith('lv ') and far_start['other_driver'].startswith('hv ')
        assert 3600 < far_start['distance_m'] < 4000 and far_start['review'] is None and body['open'] == len(body['checks'])
        # reviewed by a manager; a bad state or a driver is refused; another company sees nothing
        assert client.post(f'{CHECKS}/{second}/review', headers=manager, json={'state': 'maybe'}).status_code == 422
        assert client.post(f'{CHECKS}/{second}/review', headers=driver_login(client, world, 'lv'), json={'state': 'fine'}).status_code == 403
        assert client.post(f'{CHECKS}/{second}/review', headers=staff(client, world['admin_b']), json={'state': 'fine'}).status_code == 403
        done = client.post(f'{CHECKS}/{second}/review', headers=manager, json={'state': 'fine', 'note': 'Took the car from the workshop'})
        assert done.status_code == 200, done.text
        after = next(c for c in client.get(CHECKS, headers=manager).json()['checks'] if c['kind'] == 'far_start' and c['trip_id'] == second)
        assert after['review']['state'] == 'fine' and after['review']['note'] == 'Took the car from the workshop'
        assert client.get(CHECKS, headers=staff(client, world['admin_b'])).json()['checks'] == []
