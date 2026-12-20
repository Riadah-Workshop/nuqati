"""Live checks of event values per vehicle class (LV light, HV heavy) on a real PostgreSQL database: applying values to all vehicles,
to LV only or to HV only, bad values, roles, the database rules, the row going with its company, what the driver's phone is
told, how the server judges speed on a trip, and how scores classify excessive speeding for each class.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_class_thresholds_postgres.py

Skipped when the variable is not set.
"""
import json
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
from sqlalchemy.exc import IntegrityError  # noqa: E402
from app import migrate  # noqa: E402
assert migrate.main(['upgrade']) == 0, 'migrations failed on the test database'
from app.main import app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import (Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, DrivingEvent, Trip, User,  # noqa: E402
                        Vehicle)

PASSWORD = 'ClassThresholdTestPassword2026'


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


@pytest.fixture
def world():
    """Company A: a company admin, a fleet manager, driver `lv` holding an LV vehicle, driver `hv` holding an HV vehicle and driver
    `none` with no vehicle. Company B: a company admin. The company-wide values are the defaults (100 km/h, 3 and 3 m/s2)."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': [], 'driver_ids': [], 'vehicles': []}
    with SessionLocal() as db:
        company_a, company_b = Company(name='Thr A ' + suffix), Company(name='Thr B ' + suffix)
        db.add_all([company_a, company_b])
        db.flush()
        out['company_a'], out['company_b'] = company_a.id, company_b.id

        def person(company, role, tag):
            user = User(company_id=company.id, role=role, full_name=f'{tag} {suffix}', email=f'{tag}-{suffix}@test.invalid',
                        password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            out['user_ids'].append(user.id)
            out[tag] = {'id': user.id, 'email': user.email}

        person(company_a, 'company_admin', 'admin_a')
        person(company_a, 'fleet_manager', 'manager_a')
        person(company_b, 'company_admin', 'admin_b')

        def driver(tag):
            row = Driver(company_id=company_a.id, full_name=f'{tag} {suffix}', phone='+9665' + digits(8), status='active')
            db.add(row)
            db.flush()
            out['driver_ids'].append(row.id)
            iqama = '1' + digits(9)
            db.add(DriverMetadata(driver_id=row.id, id_number=iqama, site_name='North'))
            user = User(company_id=company_a.id, role='driver', full_name=row.full_name, email=f'{tag}-{suffix}@test.invalid',
                        password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            db.add(DriverAccount(driver_id=row.id, user_id=user.id))
            out['user_ids'].append(user.id)
            out[tag] = {'id': row.id, 'iqama': iqama}

        for tag in ('lv', 'hv', 'none'):
            driver(tag)

        def vehicle(tag, cls, driver_tag):
            row = Vehicle(company_id=company_a.id, plate_number=f'THR-{tag}-{suffix}', make_model='Test', odometer_km=1000.0,
                          vehicle_class=cls, assigned_driver_id=out[driver_tag]['id'] if driver_tag else None)
            db.add(row)
            db.flush()
            out['vehicles'].append(row.id)
            out['veh_' + tag] = row.id

        vehicle('lv', 'LV', 'lv')
        vehicle('hv', 'HV', 'hv')
        vehicle('spare', 'HV', None)
        db.commit()
    yield out
    with SessionLocal() as db:
        for company_id in (out['company_a'], out['company_b']):
            db.execute(text('DELETE FROM driving_events WHERE company_id=:c'), {'c': company_id})
            db.execute(text('DELETE FROM driver_locations WHERE company_id=:c'), {'c': company_id})
        db.execute(text('DELETE FROM handover_assignments WHERE company_id=:c'), {'c': out['company_a']})
        trip_ids = [row[0] for row in db.execute(text('SELECT id FROM trips WHERE company_id=:c'), {'c': out['company_a']})]
        if trip_ids:
            db.execute(text('DELETE FROM mobile_gps_sample_receipts WHERE trip_id = ANY(:t)'), {'t': trip_ids})
            db.execute(text('DELETE FROM mobile_trip_client_ids WHERE trip_id = ANY(:t)'), {'t': trip_ids})
            db.execute(text('DELETE FROM trips WHERE id = ANY(:t)'), {'t': trip_ids})
        for company_id in (out['company_a'], out['company_b']):
            db.execute(text("DELETE FROM app_settings WHERE key ~ :rx"), {'rx': f':{company_id}(:|$)'})  # these two companies' settings only
            db.execute(text('DELETE FROM company_driving_settings WHERE company_id=:c'), {'c': company_id})  # written when values are applied
            db.execute(text('DELETE FROM company_event_conditions WHERE company_id=:c'), {'c': company_id})
        db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id = ANY(:v)'), {'v': out['vehicles']})  # each new vehicle gets tyre schedules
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
            db.delete(db.get(Company, company_id))  # the LV/HV rows go with the company (ON DELETE CASCADE)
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
                        json={'iqama': world[tag]['iqama'], 'password': PASSWORD, 'device_id': f'thr-test-phone-{tag}-{world["suffix"]}-2026'})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def values(speed, accel=3.0, brake=3.0, aggressive_accel=None, aggressive_brake=None, **extra):
    body = {'speeding_kmh': speed, 'harsh_accel_ms2': accel, 'harsh_brake_ms2': brake}
    if aggressive_accel is not None:
        body['aggressive_accel_ms2'] = aggressive_accel
    if aggressive_brake is not None:
        body['aggressive_brake_ms2'] = aggressive_brake
    body.update(extra)
    return body


def settings(client, headers):
    reply = client.get('/api/v1/fleet/settings', headers=headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


def audit_detail(company_id):
    with SessionLocal() as db:
        raw = db.execute(text("SELECT detail FROM security_audit WHERE action='settings.thresholds_update' AND company_id=:c ORDER BY id DESC LIMIT 1"),
                         {'c': company_id}).scalar_one_or_none()
    return json.loads(raw) if raw else None


def class_rows(company_id):
    with SessionLocal() as db:
        return db.execute(text('SELECT vehicle_class FROM company_class_thresholds WHERE company_id=:c ORDER BY vehicle_class'), {'c': company_id}).scalars().all()


# ---- applying values ---------------------------------------------------------------------------------------------------

def test_both_classes_follow_the_company_values_until_one_is_set(world):
    with TestClient(app) as client:
        data = settings(client, staff(client, world['admin_a']))
        assert (data['speeding_kmh'], data['harsh_accel_ms2'], data['harsh_brake_ms2']) == (100, 3, 3)
        for cls in ('LV', 'HV'):
            assert data['classes'][cls]['speeding_kmh'] == 100 and data['classes'][cls]['own'] is False
    assert class_rows(world['company_a']) == []


def test_values_can_be_applied_to_heavy_vehicles_alone(world):
    with TestClient(app) as client:
        headers = staff(client, world['admin_a'])
        reply = client.put('/api/v1/fleet/settings', json=values(80, 2.5, 2.5, 4, 4, apply_to='HV'), headers=headers)
        assert reply.status_code == 200, reply.text
        data = settings(client, headers)
        assert data['speeding_kmh'] == 100, 'the company-wide values did not change'
        assert data['classes']['HV'] == {'speeding_kmh': 80, 'harsh_accel_ms2': 2.5, 'harsh_brake_ms2': 2.5,
                                         'aggressive_accel_ms2': 4, 'aggressive_brake_ms2': 4, 'own': True}
        assert data['classes']['LV']['speeding_kmh'] == 100 and data['classes']['LV']['own'] is False
        assert audit_detail(world['company_a'])['apply_to'] == 'HV'
    assert class_rows(world['company_a']) == ['HV']


def test_light_and_heavy_are_independent_and_all_resets_both(world):
    with TestClient(app) as client:
        headers = staff(client, world['admin_a'])
        assert client.put('/api/v1/fleet/settings', json=values(90, apply_to='LV'), headers=headers).status_code == 200
        assert client.put('/api/v1/fleet/settings', json=values(70, apply_to='HV'), headers=headers).status_code == 200
        data = settings(client, headers)
        assert (data['classes']['LV']['speeding_kmh'], data['classes']['HV']['speeding_kmh'], data['speeding_kmh']) == (90, 70, 100)
        assert client.put('/api/v1/fleet/settings', json=values(90, apply_to='LV'), headers=headers).status_code == 200
        assert settings(client, headers)['classes']['HV']['speeding_kmh'] == 70, 'changing LV leaves HV alone'
        everything = client.put('/api/v1/fleet/settings', json=values(95, 3.5, 3.5, 6, 6), headers=headers)  # apply_to defaults to all
        assert everything.status_code == 200, everything.text
        data = settings(client, headers)
        assert data['speeding_kmh'] == 95 and data['harsh_accel_ms2'] == 3.5
        for cls in ('LV', 'HV'):
            assert data['classes'][cls]['speeding_kmh'] == 95 and data['classes'][cls]['own'] is False
        assert audit_detail(world['company_a'])['apply_to'] == 'all'
    assert class_rows(world['company_a']) == [], 'applying to all vehicles removes the LV and HV values'


@pytest.mark.parametrize('body', [
    values(80, 3, 3, 2, 5, apply_to='HV'),          # severe acceleration not above harsh
    values(80, 3, 3, 5, 3, apply_to='LV'),          # severe braking not above harsh
    values(10, apply_to='HV'),                       # speed below the allowed range
    values(80, apply_to='XL'),                       # not a class
    values(80, apply_to='hv'),                       # classes are upper case
])
def test_bad_values_are_refused_and_nothing_changes(world, body):
    with TestClient(app) as client:
        headers = staff(client, world['admin_a'])
        reply = client.put('/api/v1/fleet/settings', json=body, headers=headers)
        assert reply.status_code == 422, reply.text
        data = settings(client, headers)
        assert data['speeding_kmh'] == 100 and all(not data['classes'][c]['own'] for c in ('LV', 'HV'))
    assert class_rows(world['company_a']) == []


def test_only_company_admins_may_apply_values(world):
    with TestClient(app) as client:
        reply = client.put('/api/v1/fleet/settings', json=values(80, apply_to='HV'), headers=staff(client, world['manager_a']))
        assert reply.status_code == 403, reply.text
        # a company admin of another company changes only their own company
        assert client.put('/api/v1/fleet/settings', json=values(60, apply_to='HV'), headers=staff(client, world['admin_b'])).status_code == 200
        assert settings(client, staff(client, world['admin_a']))['classes']['HV']['own'] is False
    assert class_rows(world['company_a']) == [] and class_rows(world['company_b']) == ['HV']


# ---- the database itself -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize('sql', [
    "INSERT INTO company_class_thresholds (company_id, vehicle_class, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (:c, 'XL', 80, 3, 3, 5, 5)",
    "INSERT INTO company_class_thresholds (company_id, vehicle_class, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (:c, 'HV', 500, 3, 3, 5, 5)",
    "INSERT INTO company_class_thresholds (company_id, vehicle_class, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (:c, 'HV', 80, 3, 3, 3, 5)",
    "INSERT INTO company_class_thresholds (company_id, vehicle_class, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (:c, 'HV', 80, 3, 3, 5, 25)",
    "INSERT INTO company_class_thresholds (company_id, vehicle_class, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (999999999, 'HV', 80, 3, 3, 5, 5)",
])
def test_the_database_refuses_wrong_rows(world, sql):
    with SessionLocal() as db:
        with pytest.raises(IntegrityError):
            db.execute(text(sql), {'c': world['company_a']})
        db.rollback()


def test_a_second_row_for_the_same_class_is_refused(world):
    row = "INSERT INTO company_class_thresholds (company_id, vehicle_class, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (:c, 'HV', 80, 3, 3, 5, 5)"
    with SessionLocal() as db:
        db.execute(text(row), {'c': world['company_a']})
        db.commit()
        with pytest.raises(IntegrityError):
            db.execute(text(row), {'c': world['company_a']})
        db.rollback()


def test_the_rows_go_with_their_company():
    suffix = secrets.token_hex(5)
    with SessionLocal() as db:
        company = Company(name='Thr gone ' + suffix)
        db.add(company)
        db.flush()
        company_id = company.id
        db.execute(text("INSERT INTO company_class_thresholds (company_id, vehicle_class, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2, aggressive_brake_ms2) VALUES (:c, 'LV', 80, 3, 3, 5, 5), (:c, 'HV', 70, 3, 3, 5, 5)"), {'c': company_id})
        db.commit()
        db.delete(db.get(Company, company_id))
        db.commit()
        assert db.execute(text('SELECT count(*) FROM company_class_thresholds WHERE company_id=:c'), {'c': company_id}).scalar_one() == 0


# ---- what the phone is told ----------------------------------------------------------------------------------------------

def policy(client, headers):
    reply = client.get('/api/v1/mobile/driving-policy', headers=headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


def test_the_phone_gets_the_values_of_the_class_of_the_vehicle_it_holds(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        with SessionLocal() as db:  # a truck also gets the truck ban times (20 December 2026); this test is about class values only
            db.execute(text("UPDATE vehicles SET truck_role = 'exempt' WHERE company_id = :c"), {'c': world['company_a']})
            db.commit()
        lv, hv, none = (driver_login(client, world, tag) for tag in ('lv', 'hv', 'none'))
        before = {tag: policy(client, h) for tag, h in (('lv', lv), ('hv', hv), ('none', none))}
        assert len({p['policy_version'] for p in before.values()}) == 1, 'no class values yet: every driver gets the same policy'
        assert client.put('/api/v1/fleet/settings', json=values(80, 2.5, 2.5, 4, 4, apply_to='HV'), headers=admin).status_code == 200
        after = {tag: policy(client, h) for tag, h in (('lv', lv), ('hv', hv), ('none', none))}
        assert after['lv']['speeding_kmh'] == 100 and after['lv']['policy_version'] == before['lv']['policy_version'], 'LV is untouched'
        assert after['none']['speeding_kmh'] == 100 and after['none']['policy_version'] == before['none']['policy_version']
        assert after['hv']['speeding_kmh'] == 80 and after['hv']['harsh_accel_ms2'] == 2.5 and after['hv']['aggressive_brake_ms2'] == 4
        assert after['hv']['policy_version'] != before['hv']['policy_version'], 'the phone sees a new version and applies it'
        # the fleet list shows each driver's class
        acks = {row['driver_id']: row for row in client.get('/api/v1/fleet/driving-policy/ack', headers=admin).json()['drivers']}
        assert acks[world['lv']['id']]['vehicle_class'] == 'LV' and acks[world['hv']['id']]['vehicle_class'] == 'HV'
        assert acks[world['none']['id']]['vehicle_class'] is None
        # a hand-over: the LV driver now holds the spare HV vehicle (and gives back the LV one)
        with SessionLocal() as db:
            db.execute(text('UPDATE vehicles SET assigned_driver_id=NULL WHERE id=:v'), {'v': world['veh_lv']})
            db.execute(text('UPDATE vehicles SET assigned_driver_id=:d WHERE id=:v'), {'d': world['lv']['id'], 'v': world['veh_spare']})
            db.commit()
        moved = policy(client, lv)
        assert moved['speeding_kmh'] == 80 and moved['policy_version'] == after['hv']['policy_version']


# ---- how the server judges speed on a trip -------------------------------------------------------------------------------------

def sample(client, headers, trip_id, speed, n):
    """Sample number n of a trip, captured (3 - n) * 10 seconds ago: the samples are well apart and in order, so none is skipped as redundant."""
    captured = datetime.now(timezone.utc) - timedelta(seconds=(3 - n) * 10)
    return client.post(f'/api/v1/mobile/trips/{trip_id}/sample', headers=headers,
                       json={'sample_id': f'thr-{secrets.token_hex(6)}-{n}', 'captured_at': captured.isoformat(), 'latitude': 24.7136,
                             'longitude': 46.6753, 'accuracy_m': 5, 'speed_kmh': speed, 'acceleration_ms2': 0, 'gps_age_seconds': 0.5})


def test_the_server_judges_speed_by_the_class_of_the_trips_vehicle(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        assert client.put('/api/v1/fleet/settings', json=values(80, apply_to='HV'), headers=admin).status_code == 200
        lv, hv = driver_login(client, world, 'lv'), driver_login(client, world, 'hv')
        lv_trip = client.post('/api/v1/mobile/trips/start', headers=lv).json()['trip_id']
        hv_trip = client.post('/api/v1/mobile/trips/start', headers=hv).json()['trip_id']
        light = sample(client, lv, lv_trip, 90, 1)
        heavy = sample(client, hv, hv_trip, 90, 1)
        assert light.status_code == 200 and heavy.status_code == 200, (light.text, heavy.text)
        assert light.json()['events'] == [], '90 km/h is under the light limit (100)'
        assert heavy.json()['events'] == ['speeding'], '90 km/h is over the heavy limit (80)'
        assert 'excessive_speeding' in sample(client, hv, hv_trip, 130, 2).json()['events'], 'heavy: 130 is more than 80 + the margin'
        assert 'excessive_speeding' not in sample(client, lv, lv_trip, 110, 2).json()['events'], 'light: 110 is over 100 but within the margin'
    with SessionLocal() as db:
        kinds = {row[0]: row[1] for row in db.execute(text('SELECT trip_id, string_agg(event_type, \',\' ORDER BY id) FROM driving_events WHERE company_id=:c GROUP BY trip_id'),
                                                       {'c': world['company_a']})}
    assert kinds.get(hv_trip) == 'speeding,excessive_speeding' and kinds.get(lv_trip) == 'speeding'


# ---- how the server counts a trip's kilometres (app/trip_distance.py) ----------------------------------------------------------

def test_slow_traffic_counts_toward_the_trip_and_the_odometer_and_a_parked_phone_does_not(world):
    """40 samples 0.75 s apart, 1.5 m each at 7.2 km/h (a phone in a jam): the old rule (5 m from the previous sample) counted
    nothing, the anchor rule counts about 54 m of the 58. Then 30 s parked with small GPS drift: nothing more. A re-sent sample changes nothing.
    Finishing adds the trip to the vehicle's odometer."""
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        trip_id = client.post('/api/v1/mobile/trips/start', headers=lv).json()['trip_id']
        first = datetime.now(timezone.utc) - timedelta(seconds=28)

        def send(n, north_m, east_m, speed, sample_id=None):
            body = {'sample_id': sample_id or f'dist-{world["suffix"]}-{n}', 'captured_at': (first + timedelta(seconds=n * 0.75)).isoformat(),
                    'latitude': 24.7136 + north_m / 111320.0, 'longitude': 46.6753 + east_m / 101170.0, 'accuracy_m': 5,
                    'speed_kmh': speed, 'acceleration_ms2': 0, 'gps_age_seconds': 0.5}
            reply = client.post(f'/api/v1/mobile/trips/{trip_id}/sample', headers=lv, json=body)
            assert reply.status_code == 200, reply.text
            return reply.json()

        for n in range(40):                          # 0.75 s apart (above the 0.7 s floor), 1.5 m each: 7.2 km/h
            send(n, n * 1.5, 0, 7.2)
        with SessionLocal() as db:
            trip = db.get(Trip, trip_id)
            moved = trip.distance_km * 1000
            assert trip.distance_anchor_id is not None
        assert 45 <= moved <= 60, f'about 54 m of the 58 m driven should count, got {moved:.1f} m'
        for n in range(40, 75):                      # parked: drift of up to 3 m, no speed
            send(n, 39 * 1.5 + (n % 3) - 1, (n % 2) * 2 - 1, 0.0)
        assert send(5, 999, 999, 7.2, sample_id=f'dist-{world["suffix"]}-5').get('duplicate') is True
        with SessionLocal() as db:
            assert abs(db.get(Trip, trip_id).distance_km * 1000 - moved) < 0.01, 'parked drift and a re-sent sample add nothing'
            before = db.get(Vehicle, world['veh_lv']).odometer_km
        finished = client.post(f'/api/v1/mobile/trips/{trip_id}/finish', headers=lv)
        assert finished.status_code == 200, finished.text
        with SessionLocal() as db:
            assert abs(db.get(Vehicle, world['veh_lv']).odometer_km - (before + moved / 1000)) < 1e-6


# ---- many GPS samples in one request (POST /mobile/trips/{id}/samples) --------------------------------------------------------

def test_a_batch_gives_each_sample_the_answer_it_would_get_alone_and_a_retry_changes_nothing(world):
    with TestClient(app) as client:
        lv, hv = driver_login(client, world, 'lv'), driver_login(client, world, 'hv')
        trip_id = client.post('/api/v1/mobile/trips/start', headers=lv).json()['trip_id']
        first = datetime.now(timezone.utc) - timedelta(seconds=25)

        def point(n, north_m, speed=36.0, **extra):
            body = {'sample_id': f'bulk-{world["suffix"]}-{n}', 'captured_at': (first + timedelta(seconds=n)).isoformat(),
                    'latitude': 24.7136 + north_m / 111320.0, 'longitude': 46.6753, 'accuracy_m': 5, 'speed_kmh': speed,
                    'acceleration_ms2': 0, 'gps_age_seconds': 0.5}
            body.update(extra)
            return body

        good = [point(n, n * 10.0) for n in range(10)]                          # 10 m a second: 90 m in all
        batch = good[:5] + [point(50, 45.0, speed=999)] + [dict(point(51, 46.0), sample_id=None)] + good[5:] \
            + [point(2, 20.0, sample_id=f'bulk-{world["suffix"]}-late')]         # older than the newest: refused, the rest goes on
        reply = client.post(f'/api/v1/mobile/trips/{trip_id}/samples', headers=lv, json={'samples': batch})
        assert reply.status_code == 200, reply.text
        results = reply.json()['results']
        assert [r['status'] for r in results] == [200] * 5 + [422, 422] + [200] * 5 + [422]
        assert '"loc"' in json.dumps(results[5]['body']) and '"msg"' in json.dumps(results[5]['body']), 'shaped like the one-sample 422, so the phone sets it aside'
        assert 'sample_id required' in results[6]['body']['detail']
        assert 'older than latest accepted sample' in results[12]['body']['detail']
        assert all(r['body']['accepted'] is True for r in results if r['status'] == 200)
        with SessionLocal() as db:
            counted = db.get(Trip, trip_id).distance_km
        assert abs(counted * 1000 - 90) < 1.5, counted
        again = client.post(f'/api/v1/mobile/trips/{trip_id}/samples', headers=lv, json={'samples': good}).json()['results']
        assert all(r['status'] == 200 and r['body'].get('duplicate') is True for r in again), 'a retried batch stores nothing twice'
        with SessionLocal() as db:
            assert db.get(Trip, trip_id).distance_km == counted
        # whole-request refusals: someone else's trip, an empty or oversized batch
        assert client.post(f'/api/v1/mobile/trips/{trip_id}/samples', headers=hv, json={'samples': good}).status_code == 404
        assert client.post(f'/api/v1/mobile/trips/{trip_id}/samples', headers=lv, json={'samples': []}).status_code == 422
        assert client.post(f'/api/v1/mobile/trips/{trip_id}/samples', headers=lv, json={'samples': [good[0]] * 201}).status_code == 422
        # a finished trip: points inside it are kept as history, distance and odometer stay as they were
        assert client.post(f'/api/v1/mobile/trips/{trip_id}/finish', headers=lv).status_code == 200
        late = client.post(f'/api/v1/mobile/trips/{trip_id}/samples', headers=lv,
                           json={'samples': [point(11, 9.5, sample_id=f'bulk-{world["suffix"]}-hist')]}).json()['results']
        assert late[0]['status'] in (200, 422)
        with SessionLocal() as db:
            assert db.get(Trip, trip_id).distance_km == counted


# ---- trips keep uploading after the car is handed back or the driver signs out ------------------------------------------------

def start_trip(client, headers, world, *, vehicle, minutes_ago, tag):
    return client.post('/api/v1/mobile/trips/start', headers=headers, json={
        'client_trip_id': f'nuqati_{tag}_{world["suffix"]}', 'started_at': (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat(),
        'recorded_driver_id': world['lv']['id'], 'recorded_company_id': world['company_a'], 'recorded_vehicle_id': vehicle})


def test_a_trip_on_a_car_handed_back_uploads_for_that_car_when_the_handover_records_show_it(world):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        db.execute(text("INSERT INTO handover_assignments (company_id, vehicle_id, driver_id, status, started_at, ended_at) "
                        "VALUES (:c, :v, :d, 'closed', :s, :e)"),
                   {'c': world['company_a'], 'v': world['veh_spare'], 'd': world['lv']['id'], 's': now - timedelta(hours=3), 'e': now - timedelta(hours=1)})
        db.commit()
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        held = start_trip(client, lv, world, vehicle=world['veh_spare'], minutes_ago=120, tag='held')
        assert held.status_code == 201, held.text
        with SessionLocal() as db:
            assert db.get(Trip, held.json()['trip_id']).vehicle_id == world['veh_spare'], 'the km go to the car it was driven in'
        assert start_trip(client, lv, world, vehicle=world['veh_hv'], minutes_ago=120, tag='never').status_code == 409, 'never held: manual review'
        assert start_trip(client, lv, world, vehicle=world['veh_spare'], minutes_ago=30, tag='after').status_code == 409, 'after it was handed back'
        assert start_trip(client, lv, world, vehicle=world['veh_lv'], minutes_ago=30, tag='current').status_code == 201, 'the current car as before'


def test_signing_out_keeps_an_upload_pass_that_finishes_earlier_trips_and_nothing_else(world):
    from app.vehicle_handover import pending_trip
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        started = start_trip(client, lv, world, vehicle=world['veh_lv'], minutes_ago=20, tag='pass')
        assert started.status_code == 201, started.text
        trip_id = started.json()['trip_id']
        with SessionLocal() as db:
            assert pending_trip(db, world['lv']['id']), 'an open trip holds the car'
        ended_at = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
        ended = client.post(f'/api/v1/mobile/trips/{trip_id}/ended', headers=lv, json={'ended_at': ended_at})
        assert ended.status_code == 200 and ended.json()['status'] == 'uploading', ended.text
        with SessionLocal() as db:
            assert not pending_trip(db, world['lv']['id']), 'ended on the phone: the car can be handed back'
            assert db.get(Trip, trip_id).status == 'active', 'still open: its points are still coming'

        out = client.post('/api/v1/auth/driver-logout', headers=lv, json={'keep_uploading': True})
        assert out.status_code == 200, out.text
        upload = {'Authorization': 'Bearer ' + out.json()['upload_token']}
        assert out.json()['upload_token_expires_in'] == 14 * 24 * 3600
        assert client.get('/api/v1/mobile/me', headers=lv).status_code == 401, 'signed out'
        assert client.get('/api/v1/mobile/me', headers=upload).status_code == 401, 'a pass is not a session'
        assert client.get('/api/v1/mobile/trips/sync-state', headers=upload).status_code == 401

        first = datetime.now(timezone.utc) - timedelta(minutes=19)
        points = [{'sample_id': f'pass-{world["suffix"]}-{n}', 'captured_at': (first + timedelta(seconds=n)).isoformat(),
                   'latitude': 24.7136 + n * 10 / 111320.0, 'longitude': 46.6753, 'accuracy_m': 5, 'speed_kmh': 36,
                   'acceleration_ms2': 0, 'gps_age_seconds': 0.5} for n in range(6)]
        sent = client.post(f'/api/v1/mobile/trips/{trip_id}/samples', headers=upload, json={'samples': points})
        assert sent.status_code == 200 and sent.json()['accepted'] == 6, sent.text
        with SessionLocal() as db:
            before = db.get(Vehicle, world['veh_lv']).odometer_km
        done = client.post(f'/api/v1/mobile/trips/{trip_id}/finish', headers=upload, json={'ended_at': ended_at})
        assert done.status_code == 200, done.text
        with SessionLocal() as db:
            trip = db.get(Trip, trip_id)
            assert trip.status == 'completed' and abs(db.get(Vehicle, world['veh_lv']).odometer_km - before - trip.distance_km) < 1e-9

        later = client.post('/api/v1/mobile/trips/start', headers=upload, json={
            'client_trip_id': f'nuqati_later_{world["suffix"]}', 'started_at': (datetime.now(timezone.utc) + timedelta(minutes=4)).isoformat(),
            'recorded_driver_id': world['lv']['id'], 'recorded_company_id': world['company_a'], 'recorded_vehicle_id': world['veh_lv']})
        assert later.status_code == 403, 'a pass only covers trips recorded before signing out'

        with SessionLocal() as db:                    # an administrator resets the driver's sign-in: the pass stops at once
            db.execute(text('UPDATE users SET auth_version = auth_version + 1 WHERE id = (SELECT user_id FROM driver_accounts WHERE driver_id=:d)'),
                       {'d': world['lv']['id']})
            db.commit()
        assert client.post(f'/api/v1/mobile/trips/{trip_id}/finish', headers=upload).status_code == 401


def test_signing_out_without_trips_to_upload_gives_no_pass(world):
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        out = client.post('/api/v1/auth/driver-logout', headers=lv)
        assert out.status_code == 200 and 'upload_token' not in out.json()


# ---- the root account above the Super Admins (app/root_account.py) ------------------------------------------------------------

@pytest.fixture
def platform(world):
    """Three Super Admins (root-to-be, a, b) and the world's company users. The root mark is removed afterwards."""
    out = {}
    with SessionLocal() as db:
        db.execute(text('UPDATE users SET is_root=false WHERE is_root'))
        for tag in ('root', 'sa_a', 'sa_b'):
            user = User(company_id=None, role='super_admin', full_name=f'{tag} {world["suffix"]}', email=f'{tag}-{world["suffix"]}@test.invalid',
                        password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            world['user_ids'].append(user.id)
            out[tag] = {'id': user.id, 'email': user.email}
        db.commit()
    yield out
    with SessionLocal() as db:
        db.execute(text('UPDATE users SET is_root=false WHERE is_root'))
        db.commit()


def test_without_a_root_super_admins_keep_their_powers_and_see_each_other(world, platform):
    with TestClient(app) as client:
        a = staff(client, platform['sa_a'])
        listed = {u['id']: u for u in client.get('/api/v1/users', headers=a).json()}
        assert platform['sa_b']['id'] in listed and listed[platform['sa_b']['id']]['company_id'] is None, 'Super Admins are in the list'
        assert listed[platform['sa_b']['id']]['is_root'] is False
        promote = client.patch(f'/api/v1/users/{world["manager_a"]["id"]}', headers=a, json={'role': 'super_admin', 'company_id': None})
        assert promote.status_code == 200, promote.text


def test_with_a_root_only_the_root_manages_super_admins_and_nobody_changes_the_root(world, platform):
    from app.make_root import make_root
    with SessionLocal() as db:
        assert 'is now the root account' in make_root(db, platform['root']['email'])
        with pytest.raises(SystemExit):
            make_root(db, world['admin_a']['email'])            # not a Super Admin
    with TestClient(app) as client:
        a, root = staff(client, platform['sa_a']), staff(client, platform['root'])
        me = client.get('/api/v1/auth/me', headers=root).json()
        assert me['is_root'] is True
        b, manager = platform['sa_b']['id'], world['manager_a']['id']
        # a Super Admin can no longer promote, change, deactivate or reset another Super Admin, nor touch the root
        assert client.patch(f'/api/v1/users/{manager}', headers=a, json={'role': 'super_admin', 'company_id': None}).status_code == 403
        assert client.patch(f'/api/v1/users/{b}', headers=a, json={'full_name': 'Renamed by a'}).status_code == 403
        assert client.patch(f'/api/v1/users/{b}/deactivate', headers=a).status_code == 403
        assert client.post(f'/api/v1/users/{b}/mfa/reset', headers=a).status_code == 403
        assert client.post('/api/v1/users', headers=a, json={'email': f'new-sa-{world["suffix"]}@test.invalid', 'full_name': 'New SA',
                                                             'password': PASSWORD, 'role': 'super_admin'}).status_code == 403
        for attempt in (client.patch(f'/api/v1/users/{platform["root"]["id"]}', headers=a, json={'full_name': 'Not yours'}),
                        client.patch(f'/api/v1/users/{platform["root"]["id"]}/deactivate', headers=a),
                        client.post(f'/api/v1/users/{platform["root"]["id"]}/mfa/reset', headers=a)):
            assert attempt.status_code == 403, attempt.text
        assert client.delete(f'/api/v1/users/{platform["root"]["id"]}', headers=a).status_code == 409
        # a Super Admin still manages company users
        assert client.patch(f'/api/v1/users/{manager}', headers=a, json={'full_name': 'Manager renamed'}).status_code == 200
        # the root does all of it
        assert client.patch(f'/api/v1/users/{manager}', headers=root, json={'role': 'super_admin', 'company_id': None}).status_code == 200
        assert client.patch(f'/api/v1/users/{manager}', headers=root, json={'role': 'fleet_manager', 'company_id': world['company_a']}).status_code == 200
        assert client.patch(f'/api/v1/users/{b}/deactivate', headers=root).status_code == 200
        assert client.patch(f'/api/v1/users/{platform["root"]["id"]}', headers=root, json={'full_name': 'The Owner'}).status_code == 200
        assert client.patch(f'/api/v1/users/{platform["root"]["id"]}', headers=root, json={'role': 'company_admin'}).status_code == 409
        assert client.delete(f'/api/v1/users/{b}', headers=root).status_code == 200, 'the root may delete a Super Admin'
        world['user_ids'].remove(b)
    with SessionLocal() as db:                                   # moving the root leaves exactly one
        make_root(db, platform['sa_a']['email'])
        assert db.execute(text('SELECT count(*) FROM users WHERE is_root')).scalar_one() == 1
        with pytest.raises(IntegrityError):
            db.execute(text('UPDATE users SET is_root=true WHERE id=:r'), {'r': platform['root']['id']})
            db.flush()
        db.rollback()
# ---- dashboard "keep me signed in" (auth.set_keep_cookie, POST /api/v1/auth/web/refresh) --------------------------------------

def keep_cookie(reply):
    header = [v for k, v in reply.headers.multi_items() if k.lower() == 'set-cookie' and v.startswith('nuqati_keep=')]
    assert header, f'no keep cookie in {reply.headers}'
    return header[0]


def refresh(client, cookie_value, *, marked=True):
    headers = {'Cookie': f'nuqati_keep={cookie_value}'}
    if marked:
        headers['X-Nuqati-Web'] = '1'
    return client.post('/api/v1/auth/web/refresh', headers=headers)


def test_keep_me_signed_in_opens_the_dashboard_without_a_password_until_sign_out(world):
    with TestClient(app) as client:
        login = client.post('/api/v1/auth/login', json={'email': world['admin_a']['email'], 'password': PASSWORD, 'remember': True})
        assert login.status_code == 200, login.text
        header = keep_cookie(login)
        lowered = header.lower()
        assert 'httponly' in lowered and 'secure' in lowered and 'samesite=strict' in lowered and 'path=/api/v1/auth/web' in lowered
        assert 'max-age=604800' in lowered, 'the cookie lasts 7 days from its last use'
        value = header.split(';', 1)[0].split('=', 1)[1]

        assert refresh(client, value, marked=False).status_code == 403, 'only the dashboard itself may use it'
        opened = refresh(client, value)
        assert opened.status_code == 200 and opened.json()['user']['id'] == world['admin_a']['id'], opened.text
        fresh = {'Authorization': 'Bearer ' + opened.json()['access_token']}
        assert client.get('/api/v1/auth/me', headers=fresh).status_code == 200
        renewed = keep_cookie(opened).split(';', 1)[0].split('=', 1)[1]

        assert client.post('/api/v1/auth/logout', headers=fresh).status_code == 200
        ended = refresh(client, renewed)
        assert ended.status_code == 401, 'signing out ends it everywhere'
        assert 'max-age=0' in keep_cookie(ended).lower() or 'expires=thu, 01 jan 1970' in keep_cookie(ended).lower()


def test_without_keep_me_signed_in_there_is_no_cookie_and_old_ones_are_removed(world):
    with TestClient(app) as client:
        login = client.post('/api/v1/auth/login', json={'email': world['admin_a']['email'], 'password': PASSWORD})
        assert login.status_code == 200
        assert 'max-age=0' in keep_cookie(login).lower() or '1970' in keep_cookie(login), 'an older cookie is cleared'
        assert refresh(client, 'not-a-token').status_code == 401


def test_a_kept_sign_in_ends_after_its_thirty_days_and_after_a_password_change(world):
    from app.auth import encode_keep
    with SessionLocal() as db:
        user = db.get(User, world['admin_a']['id'])
        past, _ = encode_keep(user, until=int(datetime.now(timezone.utc).timestamp()) - 1)
        current, _ = encode_keep(user)
        db.execute(text('UPDATE users SET auth_version = auth_version + 1 WHERE id=:id'), {'id': user.id})
        db.commit()
    with TestClient(app) as client:
        assert refresh(client, past).status_code == 401
        assert refresh(client, current).status_code == 401, 'a password change or reset (auth_version) ends it'


# ---- time inside geofences (app/geofence_visits.py) ---------------------------------------------------------------------------

def test_a_stay_inside_a_geofence_is_one_visit_from_entering_to_leaving_even_across_trips(world):
    with SessionLocal() as db:
        db.execute(text("INSERT INTO app_settings (key, value) VALUES (:k, :v)"),
                   {'k': f'phase4_zones:{world["company_a"]}', 'v': json.dumps([{'id': 'depot', 'name': 'Depot', 'shape': 'circle',
                    'latitude': 24.7136, 'longitude': 46.6753, 'radius_m': 100, 'mode': 'normal', 'vehicle_ids': None}])})
        db.commit()
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')

        def trip(tag, metres_north, minutes_ago):
            started = client.post('/api/v1/mobile/trips/start', headers=lv, json={
                'client_trip_id': f'nuqati_geo_{tag}_{world["suffix"]}', 'started_at': (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat(),
                'recorded_driver_id': world['lv']['id'], 'recorded_company_id': world['company_a'], 'recorded_vehicle_id': world['veh_lv']})
            assert started.status_code == 201, started.text
            trip_id = started.json()['trip_id']
            first = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago) + timedelta(seconds=5)
            points = [{'sample_id': f'geo-{tag}-{world["suffix"]}-{n}', 'captured_at': (first + timedelta(seconds=n * 20)).isoformat(),
                       'latitude': 24.7136 + m / 111320.0, 'longitude': 46.6753, 'accuracy_m': 5, 'speed_kmh': 10,
                       'acceleration_ms2': 0, 'gps_age_seconds': 0.5} for n, m in enumerate(metres_north)]
            sent = client.post(f'/api/v1/mobile/trips/{trip_id}/samples', headers=lv, json={'samples': points})
            assert sent.status_code == 200 and sent.json()['accepted'] == len(points), sent.text
            return first

        # outside, in at the 2nd point, a wobble out and back within 2 minutes, out for good at the 7th point
        first = trip('one', [500, 50, 40, 150, 90, 60, 300], minutes_ago=30)
        trip('two', [30, 20, 10], minutes_ago=10)                          # parked inside: begins inside, stays inside

        with SessionLocal() as db:
            rows = db.execute(text("SELECT entered_at, exited_at, started_inside FROM geofence_visits WHERE vehicle_id=:v ORDER BY entered_at"),
                              {'v': world['veh_lv']}).all()
        assert len(rows) == 2, rows
        assert rows[0].entered_at == first + timedelta(seconds=20) and rows[0].exited_at == first + timedelta(seconds=120), 'one stay, the wobble included'
        assert rows[0].started_inside is False
        assert rows[1].exited_at is None and rows[1].started_inside is True, 'still inside; may have been inside before the trip'

        report = client.get(f'/api/v1/fleet/geofence-visits?company_id={world["company_a"]}&days=1', headers=staff(client, world['admin_a']))
        assert report.status_code == 200, report.text
        visits = report.json()['visits']
        assert [v['inside_now'] for v in visits] == [True, False] and visits[1]['seconds_inside'] == 100
        assert visits[0]['zone_name'] == 'Depot' and visits[0]['plate_number'].startswith('THR-lv-')
        other = client.get('/api/v1/fleet/geofence-visits?days=1', headers=staff(client, world['admin_b'])).json()
        assert other['visits'] == [], "another company's administrator sees none of them"


# ---- how scores classify excessive speeding ------------------------------------------------------------------------------------

def test_scores_use_the_limit_of_each_trips_vehicle(world):
    """The same 105 km/h speeding event is 'excessive' for a heavy vehicle (limit 80 + margin 20 = 100) and not for a light one
    (limit 100 + 20 = 120)."""
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for tag in ('lv', 'hv'):
            trip = Trip(company_id=world['company_a'], driver_id=world[tag]['id'], vehicle_id=world['veh_' + tag], status='completed',
                        started_at=now - timedelta(hours=2), ended_at=now - timedelta(hours=1), distance_km=40)
            db.add(trip)
            db.flush()
            db.add(DrivingEvent(company_id=world['company_a'], driver_id=world[tag]['id'], trip_id=trip.id, event_type='speeding',
                                value=105, recorded_at=now - timedelta(minutes=90)))
        db.commit()
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])

        def excessive():
            reply = client.get('/api/v1/fleet/phase4/risk?period=daily', headers=admin)
            assert reply.status_code == 200, reply.text
            return {row['driver_id']: row['score_breakdown']['categories']['excessive_speeding'] for row in reply.json()['drivers']}

        before = excessive()
        assert before[world['lv']['id']] == 0 and before[world['hv']['id']] == 0, 'one company-wide limit: 105 < 120 for both'
        assert client.put('/api/v1/fleet/settings', json=values(80, apply_to='HV'), headers=admin).status_code == 200
        after = excessive()
        assert after[world['lv']['id']] == 0, 'the light vehicle still has limit 100'
        assert after[world['hv']['id']] == 1, 'the heavy vehicle now has limit 80, so 105 is excessive'
