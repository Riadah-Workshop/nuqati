"""The odometer saved on the vehicle page reaches the driver app (the owner, 18 December 2026).

    PYTHONPATH=backend pytest -q backend/test_odometer_update_postgres.py
"""
import os

import pytest

if not os.getenv('DATABASE_URL', '').startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world  # noqa: E402,F401

def test_the_odometer_saved_on_the_vehicle_page_reaches_the_driver_app(world):
    """The owner, 18 December 2026: the odometer saved on the vehicle page showed on Periodic maintenance but not on Home."""
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])          # the vehicle page: super admin or company admin
        lv = driver_login(client, world, 'lv')
        before = client.get('/api/v1/mobile/vehicle-care', headers=lv).json()
        km = (before['odometer_km'] or 0) + 1234.5
        assert client.patch(f"/api/v1/vehicles/{world['veh_lv']}", headers=admin, json={'odometer_km': km}).status_code == 200
        care = client.get('/api/v1/mobile/vehicle-care', headers=lv).json()
        assert care['odometer_km'] == km and care['odometer_set_by_company_at'] is not None
        with SessionLocal() as db:
            source = db.execute(text("SELECT source FROM odometer_readings WHERE vehicle_id = :v ORDER BY id DESC LIMIT 1"),
                                {'v': world['veh_lv']}).scalar()
        assert source == 'ADMIN_UPDATE'
