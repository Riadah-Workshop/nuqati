"""Live checks of vehicle service records on a real PostgreSQL database: the driver's battery and tyre records with invoice and
warranty, a manager recording a service done without the driver, attaching an invoice later, voiding, who can see which file,
company separation, the schedule moving, the odometer rules, deletion guards and what reaches the audit trail.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_service_records_postgres.py

Skipped when the variable is not set.
"""
import base64
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import pytest

URL = os.getenv('NUQATI_TEST_DATABASE_URL', '')
if not URL:
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)
if not URL.startswith('postgresql+') or 'test' not in urlsplit(URL).path.lower():
    raise RuntimeError('Refusing to run against a URL that is not a PostgreSQL TEST database')

os.environ['DATABASE_URL'] = URL
os.environ.setdefault('NUQATI_AUTH_SECRET', 'security-runtime-test-secret-only-2026-rotate')
for _name in ('NUQATI_MFA_KEY', 'NUQATI_MFA_KEY_PREVIOUS', 'NUQATI_MFA_REQUIRED_ROLES'):
    os.environ.pop(_name, None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from app import migrate  # noqa: E402
assert migrate.main(['upgrade']) == 0, 'migrations failed on the test database'
from app.main import app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import (Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, MaintenanceSchedule, User,  # noqa: E402
                        Vehicle)

PASSWORD = 'ServiceRecordTestPassword2026'
SECRET_DETAIL = 'confidential-detail-' + secrets.token_hex(6)
JPEG = b'\xff\xd8\xff\xe0' + b'invoice-' + secrets.token_bytes(40) + b'\xff\xd9'
PNG = b'\x89PNG\r\n\x1a\n' + b'warranty-' + secrets.token_bytes(40)
PDF = b'%PDF-1.7\n' + b'tax-invoice-' + secrets.token_hex(20).encode() + b'\n%%EOF\n'


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


def today():
    return datetime.now(timezone.utc).date()


def file_of(data, mime, category='invoice'):
    return {'category': category, 'mime_type': mime, 'data_base64': base64.b64encode(data).decode()}


@pytest.fixture
def world():
    """Company A: a fleet manager, a representative, drivers d1 (vehicle veh1, 90 000 km, oil schedule), d2 (vehicle veh2) and
    free (no vehicle), a vehicle `clean` without any schedule. Company B: a manager and a vehicle. Plus a super admin."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': [], 'driver_ids': [], 'vehicles': []}
    with SessionLocal() as db:
        company_a, company_b = Company(name='Service A ' + suffix), Company(name='Service B ' + suffix)
        db.add_all([company_a, company_b])
        db.flush()
        out['company_a'], out['company_b'] = company_a.id, company_b.id

        def person(company, role, tag):
            user = User(company_id=company.id if company else None, role=role, full_name=f'{tag} {suffix}',
                        email=f'{tag}-{suffix}@test.invalid', password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            out['user_ids'].append(user.id)
            out[tag] = {'id': user.id, 'email': user.email}

        person(company_a, 'fleet_manager', 'manager_a')
        person(company_a, 'representative', 'rep_a')
        person(company_b, 'fleet_manager', 'manager_b')
        person(None, 'super_admin', 'super')

        def driver(company, tag):
            row = Driver(company_id=company.id, full_name=f'{tag} {suffix}', phone='+9665' + digits(8), status='active')
            db.add(row)
            db.flush()
            out['driver_ids'].append(row.id)
            iqama = '1' + digits(9)
            db.add(DriverMetadata(driver_id=row.id, id_number=iqama, site_name='North'))
            user = User(company_id=company.id, role='driver', full_name=row.full_name, email=f'{tag}-{suffix}@test.invalid',
                        password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            db.add(DriverAccount(driver_id=row.id, user_id=user.id))
            out['user_ids'].append(user.id)
            out[tag] = {'id': row.id, 'iqama': iqama, 'user_id': user.id, 'email': user.email}

        for tag in ('d1', 'd2', 'free'):
            driver(company_a, tag)

        def vehicle(company, tag, driver_tag=None, km=90000.0):
            row = Vehicle(company_id=company.id, plate_number=f'SRV-{tag}-{suffix}', make_model='Test car', odometer_km=km,
                          assigned_driver_id=out[driver_tag]['id'] if driver_tag else None)
            db.add(row)
            db.flush()
            out['vehicles'].append(row.id)
            out['veh_' + tag] = row.id

        vehicle(company_a, '1', 'd1')
        vehicle(company_a, '2', 'd2')
        vehicle(company_a, 'clean')
        vehicle(company_b, 'b')
        db.add(MaintenanceSchedule(company_id=company_a.id, vehicle_id=out['veh_1'], service_type='ENGINE_OIL', interval_km=10000,
                                   last_service_km=85000, warning_before_km=500))
        db.commit()
    yield out
    with SessionLocal() as db:
        db.execute(text('DELETE FROM vehicle_service_records WHERE company_id IN (:a, :b)'), {'a': out['company_a'], 'b': out['company_b']})
        db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id = ANY(:v)'), {'v': out['vehicles']})
        db.execute(text('DELETE FROM odometer_readings WHERE vehicle_id = ANY(:v)'), {'v': out['vehicles']})
        db.execute(text('DELETE FROM vehicles WHERE id = ANY(:v)'), {'v': out['vehicles']})
        for driver_id in out['driver_ids']:
            db.execute(text('DELETE FROM driver_accounts WHERE driver_id=:d'), {'d': driver_id})
            db.execute(text('DELETE FROM driver_metadata WHERE driver_id=:d'), {'d': driver_id})
        for user_id in out['user_ids']:
            session = db.get(DriverDeviceSession, user_id)
            if session:
                db.delete(session)
        db.flush()
        for user_id in out['user_ids']:
            db.delete(db.get(User, user_id))
        db.flush()
        for driver_id in out['driver_ids']:
            db.delete(db.get(Driver, driver_id))
        db.flush()
        for company_id in (out['company_a'], out['company_b']):
            db.delete(db.get(Company, company_id))
        db.commit()


@pytest.fixture(autouse=True)
def fresh_throttle():
    with SessionLocal() as db:
        db.execute(text('DELETE FROM auth_attempt_buckets'))
        db.commit()


def staff(client, who):
    reply = client.post('/api/v1/auth/login', json={'email': who['email'], 'password': PASSWORD})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def driver_login(client, world, tag):
    reply = client.post('/api/v1/auth/driver-iqama-login',
                        json={'iqama': world[tag]['iqama'], 'password': PASSWORD, 'device_id': f'service-test-phone-{tag}-{world["suffix"]}-2026'})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def battery(**extra):
    body = {'kind': 'BATTERY', 'odometer_km': 90500, 'serviced_on': today().isoformat(), 'warranty_months': 24,
            'detail': 'Bosch S4 70Ah ' + SECRET_DETAIL, 'attachments': [file_of(JPEG, 'image/jpeg'), file_of(PNG, 'image/png', 'warranty')]}
    body.update(extra)
    return body


def history(client, headers):
    reply = client.get('/api/v1/mobile/service-history', headers=headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


def db_value(sql, **params):
    with SessionLocal() as db:
        return db.execute(text(sql), params).scalar_one_or_none()


def db_execute(sql, **params):
    with SessionLocal() as db:
        db.execute(text(sql), params)
        db.commit()


# ---- the driver ------------------------------------------------------------------------------------------------------

def test_driver_adds_a_battery_with_invoice_and_warranty_and_the_odometer_moves(world):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'd1')
        reply = client.post('/api/v1/mobile/service-records', json=battery(), headers=headers)
        assert reply.status_code == 200, reply.text
        assert reply.json()['kind'] == 'BATTERY' and reply.json()['schedule_updated'] is False, 'a battery has no kilometre schedule'
        assert reply.json()['warranty_until'] is not None

        data = history(client, headers)
        assert data['vehicle']['plate_number'] == f'SRV-1-{world["suffix"]}' and data['vehicle']['odometer_km'] == 90500
        assert data['can_add'] == ['BATTERY', 'TYRES']
        record = data['records'][0]
        assert (record['kind'], record['odometer_km'], record['files'], record['invoices']) == ('BATTERY', 90500.0, 2, 1)
        assert record['needs_invoice'] is False and record['mine'] is True and record['recorded_by_role'] == 'driver'
        assert record['warranty_months'] == 24 and record['warranty_status'] == 'active'
        assert [w['kind'] for w in data['warranties']] == ['BATTERY']
        assert 'driver_id' not in record and 'driver_name' not in record, 'a driver sees no names'
    assert db_value('SELECT odometer_km FROM vehicles WHERE id=:v', v=world['veh_1']) == 90500
    assert db_value("SELECT count(*) FROM odometer_readings WHERE vehicle_id=:v AND source='SERVICE_RECORD'", v=world['veh_1']) == 1


def test_new_tyres_restart_the_tyre_schedule(world):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'd1')
        reply = client.post('/api/v1/mobile/service-records',
                            json={'kind': 'TYRES', 'odometer_km': 91000, 'serviced_on': today().isoformat(), 'warranty_months': 12,
                                  'detail': 'all four', 'attachments': [file_of(JPEG, 'image/jpeg')]}, headers=headers)
        assert reply.status_code == 200, reply.text
        assert reply.json()['schedule_updated'] is True
        tyres = [s for s in history(client, headers)['schedules'] if s['service_type'] == 'TYRES'][0]
        assert tyres['last_service_km'] == 91000 and tyres['next_due_km'] == 151000
    assert db_value("SELECT last_service_km FROM maintenance_schedules WHERE vehicle_id=:v AND service_type='TYRES'", v=world['veh_1']) == 91000


def test_a_record_without_an_invoice_is_flagged_and_the_driver_can_add_it_later(world):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'd1')
        made = client.post('/api/v1/mobile/service-records', json=battery(attachments=[], warranty_months=None), headers=headers)
        assert made.status_code == 200, made.text
        record_id = made.json()['id']
        first = history(client, headers)['records'][0]
        assert first['needs_invoice'] is True and first['files'] == 0 and first['warranty_status'] == 'none'

        added = client.post(f'/api/v1/mobile/service-records/{record_id}/attachments',
                            json={'attachments': [file_of(JPEG, 'image/jpeg')]}, headers=headers)
        assert added.status_code == 200 and added.json()['files'] == 1, added.text
        assert history(client, headers)['records'][0]['needs_invoice'] is False

        listing = client.get(f'/api/v1/mobile/service-records/{record_id}/attachments', headers=headers).json()
        assert [(f['category'], f['mime_type']) for f in listing['items']] == [('invoice', 'image/jpeg')]
        download = client.get(f'/api/v1/mobile/service-records/{record_id}/attachments/{listing["items"][0]["id"]}', headers=headers)
        assert download.status_code == 200 and download.content == JPEG and download.headers['content-type'] == 'image/jpeg'
        assert download.headers['cache-control'] == 'private, no-store' and download.headers['x-content-type-options'] == 'nosniff'


def test_the_driver_cannot_enter_a_lower_odometer_a_future_date_another_kind_or_a_fake_file(world):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'd1')
        post = lambda body: client.post('/api/v1/mobile/service-records', json=body, headers=headers)  # noqa: E731
        assert post(battery(odometer_km=89000)).status_code == 422, 'lower than the recorded 90 000 km'
        assert post(battery(serviced_on=(today() + timedelta(days=5)).isoformat())).status_code == 422
        assert post(battery(kind='ENGINE_OIL')).status_code == 422, 'the driver adds only battery and tyres here'
        assert post(battery(kind='BRAKES')).status_code == 422
        assert post(battery(warranty_months=121)).status_code == 422
        assert post(battery(attachments=[file_of(PNG, 'image/jpeg')])).status_code == 422, 'bytes do not match the type'
        assert post(battery(attachments=[file_of(b'<html>x</html>', 'text/html')])).status_code == 422
        assert post(battery(attachments=[file_of(JPEG, 'image/jpeg')] * 4)).status_code == 422, 'at most three files at a time'
        assert history(client, headers)['records'] == []
    assert db_value('SELECT count(*) FROM vehicle_service_records WHERE vehicle_id=:v', v=world['veh_1']) == 0
    assert db_value('SELECT odometer_km FROM vehicles WHERE id=:v', v=world['veh_1']) == 90000, 'a refused record changes nothing'


def test_a_driver_sees_only_his_own_vehicle_and_cannot_touch_the_files_of_another_vehicle(world):
    with TestClient(app) as client:
        h1, h2 = driver_login(client, world, 'd1'), driver_login(client, world, 'd2')
        made = client.post('/api/v1/mobile/service-records', json=battery(), headers=h1).json()
        record_id = made['id']
        file_id = client.get(f'/api/v1/mobile/service-records/{record_id}/attachments', headers=h1).json()['items'][0]['id']
        assert history(client, h2)['records'] == [], "d2's vehicle has no records of d1's vehicle"
        assert client.get(f'/api/v1/mobile/service-records/{record_id}/attachments', headers=h2).status_code == 404
        assert client.get(f'/api/v1/mobile/service-records/{record_id}/attachments/{file_id}', headers=h2).status_code == 404
        assert client.post(f'/api/v1/mobile/service-records/{record_id}/attachments',
                           json={'attachments': [file_of(JPEG, 'image/jpeg')]}, headers=h2).status_code == 404
        # a driver with no vehicle linked has nothing to show or add
        free = driver_login(client, world, 'free')
        assert client.get('/api/v1/mobile/service-history', headers=free).status_code == 404
        assert client.post('/api/v1/mobile/service-records', json=battery(), headers=free).status_code == 404


def test_the_papers_stay_with_the_vehicle_when_the_next_driver_receives_it(world):
    """The user's rule: whatever a driver recorded (battery, tyres, oil) belongs to the VEHICLE. When he returns the car and somebody
    else receives it, the new driver sees every record and opens every invoice and warranty card; the earlier driver sees nothing."""
    with TestClient(app) as client:
        first, manager = driver_login(client, world, 'd1'), staff(client, world['manager_a'])
        mine = client.post('/api/v1/mobile/service-records', json=battery(), headers=first).json()['id']
        by_manager = client.post('/api/v1/service-records', headers=manager, json={
            'vehicle_id': world['veh_1'], 'kind': 'TYRES', 'odometer_km': 88000, 'serviced_on': (today() - timedelta(days=90)).isoformat(),
            'warranty_months': 36, 'detail': 'workshop', 'attachments': [file_of(PDF, 'application/pdf')]}).json()['id']

        # d1 returns the vehicle and `free` receives it: what the hand-over does is change who the vehicle is assigned to
        db_execute('UPDATE vehicles SET assigned_driver_id = :d WHERE id = :v', d=world['free']['id'], v=world['veh_1'])
        second = driver_login(client, world, 'free')

        shown = history(client, second)
        assert shown['vehicle']['id'] == world['veh_1'] and shown['vehicle']['odometer_km'] == 90500
        assert {r['id'] for r in shown['records']} == {mine, by_manager}, 'every record of the vehicle'
        assert not any(r['mine'] for r in shown['records']), 'none was made by the new driver'
        assert all('driver_name' not in r and 'driver_id' not in r for r in shown['records']), 'the earlier driver is not named'
        assert {w['kind'] for w in shown['warranties']} == {'BATTERY', 'TYRES'}
        assert any(s['service_type'] == 'ENGINE_OIL' for s in shown['schedules']), 'the reminders belong to the vehicle too'

        # he opens the earlier driver's invoice and the manager's PDF
        listing = client.get(f'/api/v1/mobile/service-records/{mine}/attachments', headers=second)
        assert listing.status_code == 200 and [f['category'] for f in listing.json()['items']] == ['invoice', 'warranty']
        invoice = client.get(f'/api/v1/mobile/service-records/{mine}/attachments/{listing.json()["items"][0]["id"]}', headers=second)
        assert invoice.status_code == 200 and invoice.content == JPEG
        pdf_list = client.get(f'/api/v1/mobile/service-records/{by_manager}/attachments', headers=second).json()['items']
        pdf = client.get(f'/api/v1/mobile/service-records/{by_manager}/attachments/{pdf_list[0]["id"]}', headers=second)
        assert pdf.status_code == 200 and pdf.content == PDF and pdf.headers['content-type'] == 'application/pdf'

        # reading is open, writing is not: he cannot attach to a record that is not his
        assert client.post(f'/api/v1/mobile/service-records/{mine}/attachments',
                           json={'attachments': [file_of(JPEG, 'image/jpeg')]}, headers=second).status_code == 404
        # and what he adds from now on is his, on the same vehicle
        own = client.post('/api/v1/mobile/service-records', json=battery(odometer_km=91000, attachments=[]), headers=second).json()['id']
        assert [r['id'] for r in history(client, second)['records'] if r['mine']] == [own]

        # the earlier driver is no longer linked to anything: no history, no files
        assert client.get('/api/v1/mobile/service-history', headers=first).status_code == 404
        assert client.get(f'/api/v1/mobile/service-records/{mine}/attachments', headers=first).status_code == 404

        # a manager voids a wrong record: it leaves the new driver's history and its files close
        assert client.post(f'/api/v1/service-records/{by_manager}/void', json={'reason': 'entered on the wrong vehicle'},
                           headers=manager).status_code == 200
        assert by_manager not in {r['id'] for r in history(client, second)['records']}
        assert client.get(f'/api/v1/mobile/service-records/{by_manager}/attachments', headers=second).status_code == 404
        # a driver of another vehicle still has no way in (the same answer as "does not exist")
        third = driver_login(client, world, 'd2')
        assert client.get(f'/api/v1/mobile/service-records/{mine}/attachments', headers=third).status_code == 404
    assert db_value('SELECT count(*) FROM vehicle_service_records WHERE vehicle_id=:v', v=world['veh_1']) == 3, 'nothing was deleted'


def test_the_existing_confirm_service_flow_adds_to_the_history(world):
    with TestClient(app) as client:
        headers = driver_login(client, world, 'd1')
        schedule = [s for s in history(client, headers)['schedules'] if s['service_type'] == 'ENGINE_OIL'][0]
        done = client.post(f'/api/v1/mobile/vehicle-care/maintenance/{schedule["id"]}/complete',
                           json={'confirmed': True, 'reading_km': 90200}, headers=headers)
        assert done.status_code == 200, done.text
        record = history(client, headers)['records'][0]
        assert (record['kind'], record['odometer_km'], record['mine']) == ('ENGINE_OIL', 90200.0, True)
        assert db_value("SELECT last_service_km FROM maintenance_schedules WHERE vehicle_id=:v AND service_type='ENGINE_OIL'",
                        v=world['veh_1']) == 90200


# ---- the manager ------------------------------------------------------------------------------------------------------

def test_a_manager_records_a_service_done_without_the_driver(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        served_on, warranty_until = (today() - timedelta(days=60)).isoformat(), (today() + timedelta(days=400)).isoformat()
        body = {'vehicle_id': world['veh_1'], 'kind': 'BATTERY', 'odometer_km': 88000, 'serviced_on': served_on,
                'warranty_until': warranty_until, 'detail': 'changed at the workshop', 'attachments': [file_of(PDF, 'application/pdf')]}
        reply = client.post('/api/v1/service-records', json=body, headers=headers)
        assert reply.status_code == 200, reply.text
        items = client.get('/api/v1/service-records', params={'vehicle_id': world['veh_1']}, headers=headers).json()['items']
        assert len(items) == 1
        record = items[0]
        assert (record['recorded_by_role'], record['driver_id'], record['odometer_km']) == ('manager', None, 88000.0)
        assert record['warranty_until'] == warranty_until and record['invoices'] == 1 and record['needs_invoice'] is False
        assert record['serviced_on'] == served_on
        # the past reading does not rewrite the vehicle's odometer
        assert db_value('SELECT odometer_km FROM vehicles WHERE id=:v', v=world['veh_1']) == 90000
        assert db_value("SELECT count(*) FROM odometer_readings WHERE vehicle_id=:v AND source='SERVICE_RECORD'", v=world['veh_1']) == 0
        # a reading higher than the vehicle's recorded odometer means the vehicle's odometer is stale
        assert client.post('/api/v1/service-records', json={**body, 'odometer_km': 95000}, headers=headers).status_code == 422
        # any kind may be recorded by a manager, and a schedule moves up only
        oil = client.post('/api/v1/service-records', json={**body, 'kind': 'ENGINE_OIL', 'odometer_km': 89000, 'attachments': []}, headers=headers)
        assert oil.status_code == 200 and oil.json()['schedule_updated'] is True
        older = client.post('/api/v1/service-records', json={**body, 'kind': 'ENGINE_OIL', 'odometer_km': 80000, 'attachments': []}, headers=headers)
        assert older.json()['schedule_updated'] is False
    assert db_value("SELECT last_service_km FROM maintenance_schedules WHERE vehicle_id=:v AND service_type='ENGINE_OIL'", v=world['veh_1']) == 89000


def test_a_manager_attaches_an_invoice_to_a_drivers_record_and_downloads_it(world):
    with TestClient(app) as client:
        driver = driver_login(client, world, 'd1')
        record_id = client.post('/api/v1/mobile/service-records', json=battery(attachments=[]), headers=driver).json()['id']
        manager = staff(client, world['manager_a'])
        added = client.post(f'/api/v1/service-records/{record_id}/attachments',
                            json={'attachments': [file_of(PDF, 'application/pdf'), file_of(PNG, 'image/png', 'warranty')]}, headers=manager)
        assert added.status_code == 200 and added.json()['files'] == 2, added.text
        listing = client.get(f'/api/v1/service-records/{record_id}/attachments', headers=manager).json()['items']
        assert [(f['category'], f['mime_type']) for f in listing] == [('invoice', 'application/pdf'), ('warranty', 'image/png')]
        pdf = client.get(f'/api/v1/service-records/{record_id}/attachments/{listing[0]["id"]}', headers=manager)
        assert pdf.status_code == 200 and pdf.content == PDF and pdf.headers['content-type'] == 'application/pdf'
        assert 'service-' in pdf.headers['content-disposition'] and pdf.headers['content-disposition'].endswith('.pdf"')
        item = client.get('/api/v1/service-records', params={'vehicle_id': world['veh_1']}, headers=manager).json()['items'][0]
        assert item['invoices'] == 1 and item['needs_invoice'] is False and item['driver_name'].startswith('d1 ')
        # a record holds at most six files: two plus three is five, then three more is too many
        more = client.post(f'/api/v1/service-records/{record_id}/attachments', json={'attachments': [file_of(JPEG, 'image/jpeg')] * 3}, headers=manager)
        assert more.status_code == 200 and more.json()['files'] == 5, more.text
        assert client.post(f'/api/v1/service-records/{record_id}/attachments', json={'attachments': [file_of(JPEG, 'image/jpeg')] * 3},
                           headers=manager).status_code == 422


def test_voiding_needs_a_reason_keeps_the_record_and_hides_it_from_the_driver(world):
    with TestClient(app) as client:
        driver = driver_login(client, world, 'd1')
        record_id = client.post('/api/v1/mobile/service-records', json=battery(), headers=driver).json()['id']
        manager = staff(client, world['manager_a'])
        assert client.post(f'/api/v1/service-records/{record_id}/void', json={'reason': '   '}, headers=manager).status_code == 422
        done = client.post(f'/api/v1/service-records/{record_id}/void', json={'reason': 'Wrong vehicle'}, headers=manager)
        assert done.status_code == 200 and done.json()['schedule_unchanged'] is True
        assert client.post(f'/api/v1/service-records/{record_id}/void', json={'reason': 'again'}, headers=manager).status_code == 409
        assert history(client, driver)['records'] == []
        item = client.get('/api/v1/service-records', params={'vehicle_id': world['veh_1']}, headers=manager).json()['items'][0]
        assert item['voided'] is True and item['void_reason'] == 'Wrong vehicle' and item['needs_invoice'] is False
        assert client.post(f'/api/v1/service-records/{record_id}/attachments', json={'attachments': [file_of(JPEG, 'image/jpeg')]},
                           headers=manager).status_code == 409
    assert db_value('SELECT count(*) FROM vehicle_service_records WHERE id=:r', r=record_id) == 1, 'voided, not deleted'


def test_roles_and_companies_are_kept_apart(world):
    with TestClient(app) as client:
        driver = driver_login(client, world, 'd1')
        record_id = client.post('/api/v1/mobile/service-records', json=battery(), headers=driver).json()['id']
        file_id = client.get(f'/api/v1/mobile/service-records/{record_id}/attachments', headers=driver).json()['items'][0]['id']
        other = staff(client, world['manager_b'])
        assert client.get('/api/v1/service-records', params={'vehicle_id': world['veh_1']}, headers=other).status_code == 403
        assert client.post('/api/v1/service-records', json={'vehicle_id': world['veh_1'], 'kind': 'BATTERY', 'odometer_km': 1000,
                                                            'serviced_on': today().isoformat()}, headers=other).status_code == 403
        assert client.get(f'/api/v1/service-records/{record_id}/attachments/{file_id}', headers=other).status_code == 403
        assert client.post(f'/api/v1/service-records/{record_id}/void', json={'reason': 'x' * 5}, headers=other).status_code == 403
        assert client.get('/api/v1/service-records', headers=other).json()['items'] == [], 'its own company has none'
        rep = staff(client, world['rep_a'])
        assert client.get('/api/v1/service-records', params={'vehicle_id': world['veh_1']}, headers=rep).status_code == 403
        assert client.get('/api/v1/service-records', params={'vehicle_id': world['veh_1']}, headers=driver).status_code == 403
        assert client.get('/api/v1/service-records', params={'vehicle_id': world['veh_1']}).status_code == 401
        assert client.get('/api/v1/mobile/service-history').status_code == 401
        # a manager cannot name a driver of another company
        assert client.post('/api/v1/service-records', json={'vehicle_id': world['veh_1'], 'kind': 'BATTERY', 'odometer_km': 1000,
                                                            'serviced_on': today().isoformat(), 'driver_id': 999999999},
                           headers=staff(client, world['manager_a'])).status_code == 422


def test_a_vehicle_with_records_cannot_be_deleted_and_the_company_preview_counts_them(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        made = client.post('/api/v1/service-records', json={'vehicle_id': world['veh_clean'], 'kind': 'BATTERY', 'odometer_km': 90000,
                                                            'serviced_on': today().isoformat(), 'attachments': [file_of(JPEG, 'image/jpeg')]}, headers=manager)
        assert made.status_code == 200, made.text
        admin = staff(client, world['super'])
        # as the vehicle stands (it also has its tyre schedule) the older history guard answers first: either way it is kept
        refused = client.delete(f'/api/v1/vehicles/{world["veh_clean"]}', headers=admin)
        assert refused.status_code == 409, refused.text
        # the new guard on its own: take the older history away and the records still hold the vehicle
        with SessionLocal() as db:
            db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id=:v'), {'v': world['veh_clean']})
            db.execute(text('DELETE FROM odometer_readings WHERE vehicle_id=:v'), {'v': world['veh_clean']})
            db.commit()
        refused = client.delete(f'/api/v1/vehicles/{world["veh_clean"]}', headers=admin)
        assert refused.status_code == 409 and 'service records' in refused.json()['detail'], refused.text
        with SessionLocal() as db:
            assert db.execute(text('SELECT count(*) FROM vehicles WHERE id=:v'), {'v': world['veh_clean']}).scalar_one() == 1
        preview = client.get(f'/api/v1/companies/{world["company_a"]}/deletion-preview', headers=admin).json()['counts']
        assert preview['vehicle_service_records'] == 1 and preview['vehicle_service_attachments'] == 1


def test_the_audit_trail_has_the_kind_and_counts_but_never_the_files_or_the_text(world):
    with TestClient(app) as client:
        driver = driver_login(client, world, 'd1')
        record_id = client.post('/api/v1/mobile/service-records', json=battery(), headers=driver).json()['id']
        manager = staff(client, world['manager_a'])
        client.post(f'/api/v1/service-records/{record_id}/attachments', json={'attachments': [file_of(PDF, 'application/pdf')]}, headers=manager)
        client.post(f'/api/v1/service-records/{record_id}/void', json={'reason': 'Reason ' + SECRET_DETAIL}, headers=manager)
        with SessionLocal() as db:
            rows = db.execute(text("SELECT action, actor_user_id, company_id, detail FROM security_audit "
                                   "WHERE action LIKE 'service_record.%' AND target_id=:t ORDER BY id"), {'t': str(record_id)}).mappings().all()
            everything = db.execute(text("SELECT coalesce(string_agg(coalesce(detail, ''), ' '), '') FROM security_audit")).scalar_one()
        assert [r['action'] for r in rows] == ['service_record.create', 'service_record.attach', 'service_record.void']
        assert rows[0]['actor_user_id'] == world['d1']['user_id'] and rows[0]['company_id'] == world['company_a']
        assert '"kind":"BATTERY"' in rows[0]['detail'] and '"files":2' in rows[0]['detail'] and '"odometer_km":90500' in rows[0]['detail']
        assert '"files_added":1' in rows[1]['detail'] and rows[2]['actor_user_id'] == world['manager_a']['id']
        assert SECRET_DETAIL not in everything and 'Bosch' not in everything
