"""The odometer saved on the vehicle page reaches the driver app (the owner, 18 December 2026).

    PYTHONPATH=backend pytest -q backend/test_odometer_update_postgres.py
"""
import os

import pytest

if not os.getenv('DATABASE_URL', '').startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.models import User  # noqa: E402
from app.auth import hash_password  # noqa: E402
from test_class_thresholds_postgres import PASSWORD, SessionLocal, app, driver_login, fresh_throttle, staff, world  # noqa: E402,F401

def test_the_odometer_saved_on_the_vehicle_page_reaches_the_driver_app(world):
    """The owner, 18 December 2026: the odometer saved on the vehicle page (a Super Admin correction, lower than before) showed on
    Periodic maintenance but not on Home."""
    with SessionLocal() as db:
        boss = User(company_id=None, role='super_admin', full_name='Odo boss ' + world['suffix'], email=f"odo-{world['suffix']}@test.invalid",
                    password_hash=hash_password(PASSWORD), is_active=True)
        db.add(boss)
        db.commit()
        boss_id, boss_email = boss.id, boss.email
    try:
        with TestClient(app) as client:
            admin = staff(client, {'id': boss_id, 'email': boss_email})
            lv = driver_login(client, world, 'lv')
            before = client.get('/api/v1/mobile/vehicle-care', headers=lv).json()
            assert before['odometer_set_by_company_at'] is None
            km = max(0.0, (before['odometer_km'] or 0) - 100.0)
            saved = client.patch(f"/api/v1/vehicles/{world['veh_lv']}", headers=admin,
                                 json={'odometer_correction_km': km, 'odometer_correction_reason': 'Reading from the dashboard'})
            assert saved.status_code == 200, saved.text
            care = client.get('/api/v1/mobile/vehicle-care', headers=lv).json()
            assert care['odometer_km'] == km and care['odometer_set_by_company_at'] is not None
    finally:
        with SessionLocal() as db:
            db.execute(text('DELETE FROM security_audit WHERE actor_user_id = :u'), {'u': boss_id})
            db.execute(text('DELETE FROM users WHERE id = :u'), {'u': boss_id})
            db.commit()
