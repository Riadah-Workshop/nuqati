"""The odometer saved on the vehicle page reaches the driver (the owner, 18 December 2026)."""
from pathlib import Path

from app import fcm_logic, push_logic

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
EDIT = (ROOT / 'backend' / 'app' / 'features' / 'admin_records.py').read_text(encoding='utf-8')


def test_the_company_s_reading_is_recorded_and_the_driver_is_told():
    assert "notify_drivers([vehicle.assigned_driver_id],'odometer')" in EDIT and EDIT.count('_tell_driver_odometer(') == 3
    assert set(push_logic.TEXT['odometer']) == {'en', 'ar', 'ur'} and fcm_logic.TAGS['odometer'] == 'nuqati-odometer'
    care = (ROOT / 'backend' / 'app' / 'features' / 'maintenance.py').read_text(encoding='utf-8')
    assert "OdometerReading.source.in_(('ADMIN_CORRECTION', 'MANUAL'))" in care and "'odometer_set_by_company_at'" in care


def test_the_app_drops_its_estimate_for_the_company_s_reading():
    assert MAIN.count('dropOdometerEstimateIfDone(') == 3, 'defined, and used for the cached and the fresh vehicle care'
    assert "companySetAt:care['odometer_set_by_company_at'] as String?" in MAIN
    assert "_secureStore.write(key:'nuqati_pending_odometer_floor_at'" in MAIN and "'nuqati_pending_odometer_floor_at'," in MAIN
