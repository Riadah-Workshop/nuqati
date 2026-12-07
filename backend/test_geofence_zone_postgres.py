"""Live checks of geofence types, the longest visit, the per-zone report and the import, on a real PostgreSQL database.
Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_geofence_zone_postgres.py

Skipped when the variable is not set."""
import base64
import io
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

ZONES = '/api/v1/fleet/phase4/zones'


@pytest.fixture
def world(class_world):
    companies = [class_world['company_a'], class_world['company_b']]
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM geofence_visits WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM app_settings WHERE key = ANY(:k)'), {'k': [f'phase4_zones:{c}' for c in companies]})
        db.commit()


def csv_file(lines, name='zones.csv', check_only=True):
    return {'filename': name, 'content_b64': base64.b64encode('\n'.join(lines).encode('utf-8')).decode(), 'check_only': check_only}


def test_a_zone_keeps_its_type_and_longest_visit(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        base = {'name': 'Customer A', 'latitude': 24.7136, 'longitude': 46.6753, 'radius_m': 100, 'mode': 'monitor'}
        made = client.post(ZONES, json={**base, 'kind': 'customer', 'max_visit_minutes': 30}, headers=admin)
        assert made.status_code == 200, made.text
        assert (made.json()['kind'], made.json()['max_visit_minutes'], made.json()['kind_label']) == ('customer', 30, None)
        old_style = client.post(ZONES, json={**base, 'name': 'Old style', 'mode': 'restricted'}, headers=admin).json()
        assert old_style['kind'] == 'restricted', 'a request without a type still works'
        forced = client.post(ZONES, json={**base, 'name': 'No-go', 'kind': 'restricted'}, headers=admin).json()
        assert forced['mode'] == 'restricted'
        assert client.post(ZONES, json={**base, 'name': 'Own', 'kind': 'custom'}, headers=admin).status_code == 422, 'an own type needs its name'
        own = client.post(ZONES, json={**base, 'name': 'Own', 'kind': 'custom', 'kind_label': ' Cold store '}, headers=admin).json()
        assert own['kind_label'] == 'Cold store'
        assert client.post(ZONES, json={**base, 'name': 'Short', 'max_visit_minutes': 1}, headers=admin).status_code == 422
        changed = client.put(f"{ZONES}/{made.json()['id']}", json={**base, 'kind': 'depot', 'max_visit_minutes': None}, headers=admin).json()
        assert (changed['kind'], changed['max_visit_minutes']) == ('depot', None)


def test_a_sheet_is_checked_then_imported_whole_or_not_at_all(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        url = f'{ZONES}/import'
        good = ['Name,Latitude,Longitude,Radius (m),Type,Mode,Speed limit,Longest visit (min)', 'Customer A,24.7136,46.6753,300,Customer,Monitor,,45',
                'Yard,24.80,46.70,,Depot,,40,', 'Lab,24.90,46.90,150,Cold store,Restricted,,']
        checked = client.post(url, json=csv_file(good), headers=admin)
        assert checked.status_code == 200, checked.text
        assert checked.json()['imported'] == 0 and checked.json()['problems'] == [] and [z['name'] for z in checked.json()['zones']] == ['Customer A', 'Yard', 'Lab']
        assert client.get('/api/v1/fleet/phase4', headers=admin).json()['zones'] == [], 'checking saves nothing'
        bad = client.post(url, json=csv_file(good + ['Broken,200,46.7,,,,,'], check_only=False), headers=admin).json()
        assert bad['imported'] == 0 and bad['problems'][0]['row'] == 5
        assert client.get('/api/v1/fleet/phase4', headers=admin).json()['zones'] == [], 'one wrong row and nothing is in'
        done = client.post(url, json=csv_file(good, check_only=False), headers=admin).json()
        assert done['imported'] == 3
        zones = client.get('/api/v1/fleet/phase4', headers=admin).json()['zones']
        assert [(z['name'], z['kind'], z['kind_label'], z['mode'], z['max_visit_minutes']) for z in zones] == [
            ('Customer A', 'customer', None, 'monitor', 45), ('Yard', 'depot', None, 'monitor', None), ('Lab', 'custom', 'Cold store', 'restricted', None)]
        assert all(len(z['id']) == 16 and z['shape'] == 'circle' for z in zones)
        again = client.post(url, json=csv_file(good, check_only=False), headers=admin).json()
        assert again['imported'] == 0 and 'already used' in again['problems'][0]['problem'], 'the same sheet twice adds nothing'
        # an Excel file is read the same way
        from openpyxl import Workbook
        book = Workbook(); sheet = book.active
        sheet.append(['Name', 'Latitude', 'Longitude', 'Type']); sheet.append(['From Excel', 24.5, 46.5, 'Fuel'])
        buffer = io.BytesIO(); book.save(buffer)
        excel = client.post(url, json={'filename': 'zones.xlsx', 'content_b64': base64.b64encode(buffer.getvalue()).decode(), 'check_only': False}, headers=admin).json()
        assert excel['imported'] == 1 and excel['zones'][0]['kind'] == 'fuel'
        # what is not a sheet, who may not, and the other company
        assert client.post(url, json={'filename': 'zones.xlsx', 'content_b64': base64.b64encode(b'not a workbook').decode()}, headers=admin).status_code == 422
        assert client.post(url, json={'filename': 'zones.pdf', 'content_b64': 'AAAA'}, headers=admin).status_code == 422
        assert client.post(url, json=csv_file(good), headers=manager).status_code == 403
        assert client.get('/api/v1/fleet/phase4', headers=other).json()['zones'] == []
        with SessionLocal() as db:
            assert db.execute(text("SELECT count(*) FROM security_audit WHERE action = 'geofence.zone_import' AND company_id = :c"), {'c': world['company_a']}).scalar_one() == 2


def test_a_stay_longer_than_the_zone_allows_is_marked_and_reaches_the_overview(world):
    with TestClient(app) as client:
        admin, other = staff(client, world['admin_a']), staff(client, world['admin_b'])
        base = {'latitude': 24.7136, 'longitude': 46.6753, 'radius_m': 100, 'mode': 'monitor'}
        customer = client.post(ZONES, json={**base, 'name': 'Customer A', 'kind': 'customer', 'max_visit_minutes': 5}, headers=admin).json()['id']
        client.post(ZONES, json={**base, 'name': 'Far depot', 'kind': 'depot', 'latitude': 25.5}, headers=admin)
        lv = driver_login(client, world, 'lv')
        began = datetime.now(timezone.utc) - timedelta(minutes=40)
        started = client.post('/api/v1/mobile/trips/start', headers=lv, json={
            'client_trip_id': f'nuqati_zone_{world["suffix"]}', 'started_at': began.isoformat(),
            'recorded_driver_id': world['lv']['id'], 'recorded_company_id': world['company_a'], 'recorded_vehicle_id': world['veh_lv']})
        assert started.status_code == 201, started.text
        # outside, inside for 2 minutes, outside, then inside again from 20 minutes ago and still there
        steps = [(0, 500), (60, 20), (180, 500), (1200, 30), (1260, 20)]
        points = [{'sample_id': f'zone-{world["suffix"]}-{n}', 'captured_at': (began + timedelta(seconds=s)).isoformat(),
                   'latitude': 24.7136 + m / 111320.0, 'longitude': 46.6753, 'accuracy_m': 5, 'speed_kmh': 10, 'acceleration_ms2': 0, 'gps_age_seconds': 0.5}
                  for n, (s, m) in enumerate(steps)]
        sent = client.post(f"/api/v1/mobile/trips/{started.json()['trip_id']}/samples", headers=lv, json={'samples': points})
        assert sent.status_code == 200 and sent.json()['accepted'] == len(points), sent.text

        visits = client.get('/api/v1/fleet/geofence-visits?days=1', headers=admin).json()['visits']
        assert [(v['inside_now'], v['too_long'], v['limit_minutes']) for v in visits] == [(True, True, 5), (False, False, 5)]
        report = client.get('/api/v1/fleet/geofence-visits/summary?days=1', headers=admin).json()
        first, second = report['zones']
        assert (first['zone_id'], first['kind'], first['visits'], first['inside_now'], first['too_long'], first['too_long_now'], first['longest_seconds'] >= 1200) == (customer, 'customer', 2, 1, 1, 1, True)
        assert (second['zone_name'], second['visits'], second['kind']) == ('Far depot', 0, 'depot') and report['too_long_now'] == 1
        strip = {item['key']: item for item in client.get('/api/v1/fleet/overview/insights', headers=admin).json()['attention']}
        assert strip['visits_too_long']['count'] == 1 and strip['visits_too_long']['page'] == 'safety' and strip['visits_too_long']['serious']
        assert client.get('/api/v1/fleet/geofence-visits/summary?days=1', headers=other).json()['zones'] == []
        assert 'visits_too_long' not in {item['key'] for item in client.get('/api/v1/fleet/overview/insights', headers=other).json()['attention']}
        assert client.get('/api/v1/fleet/geofence-visits/summary', headers=lv).status_code in (401, 403)
