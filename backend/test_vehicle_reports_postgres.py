"""Reports with vehicles and drivers apart, on a real PostgreSQL database (21 December 2026, the owner): the monthly report shows
each vehicle from its own record (its tracker, else its dashcam, else the phone trips driven in it) and each driver from his own
phone; the RAG report is given for the drivers and, separately, for the vehicles.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test PYTHONPATH=backend pytest -q backend/test_vehicle_reports_postgres.py

Skipped when the variable is not set.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, fresh_throttle, staff, world  # noqa: E402,F401
from test_tracker_trips_postgres import a_drive, link  # noqa: E402
from app import teltonika_receiver  # noqa: E402
from app.models import DrivingEvent, Trip  # noqa: E402

NOW = datetime.now(timezone.utc)
# a day that is in the current month and already over, so that the month's report holds it (the 1st has no earlier day: use it)
DAY = (NOW - timedelta(days=1)).replace(hour=6, minute=0, second=0, microsecond=0) if NOW.day > 1 else NOW.replace(hour=0, minute=10, second=0, microsecond=0)


def phone_trip(world, driver_tag, vehicle_key, start, km, *, harsh=0):
    """A completed phone trip of `km` kilometres with `harsh` harsh-braking events. Returns its id."""
    with SessionLocal() as db:
        trip = Trip(company_id=world['company_a'], driver_id=world[driver_tag]['id'], vehicle_id=world[vehicle_key], started_at=start,
                    ended_at=start + timedelta(minutes=30), status='completed', distance_km=km)
        db.add(trip)
        db.flush()
        for n in range(harsh):
            db.add(DrivingEvent(company_id=world['company_a'], trip_id=trip.id, driver_id=world[driver_tag]['id'], event_type='harsh_braking',
                                value=5.0, recorded_at=start + timedelta(minutes=1 + n)))
        db.commit()
        return trip.id


def month_report(client, headers):
    reply = client.get('/api/v1/fleet/monthly-reports', headers=headers, params={'year': DAY.year, 'month': DAY.month})
    assert reply.status_code == 200, reply.text
    data = reply.json()
    return {v['vehicle_id']: v for v in data['vehicles']}, {d['driver_id']: d for d in data['drivers']}, data


def test_the_monthly_report_shows_each_vehicle_from_its_own_record_and_each_driver_from_his_phone(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        # the LV vehicle has a tracker; its driver's phone recorded the same drive, with harsh braking
        device_id, imei = link(world)
        points, driven_m = a_drive(DAY, 40, 60)
        assert teltonika_receiver.persist(imei, points) is True
        phone_trip(world, 'lv', 'veh_lv', DAY, 39.0, harsh=4)
        # the HV vehicle has no device: its record is the phone trips driven in it, by two drivers
        phone_trip(world, 'hv', 'veh_hv', DAY, 60.0, harsh=1)
        phone_trip(world, 'none', 'veh_hv', DAY + timedelta(hours=2), 50.0, harsh=0)
        vehicles, drivers, data = month_report(client, admin)
        lv, hv, spare = vehicles[world['veh_lv']], vehicles[world['veh_hv']], vehicles[world['veh_spare']]
        # the vehicle with a tracker: the tracker's trip only, not scored yet
        assert (lv['source'], lv['trip_count']) == ('tracker', 1) and abs(lv['distance_km'] * 1000 - driven_m) < 100
        assert lv['unscored_km'] == lv['distance_km'] and lv['scored_km'] == 0 and lv['score'] is None and lv['rag'] == 'No data'
        assert lv['total_violations'] == 0, "the phone's events are the driver's, not this vehicle's"
        assert lv['device_max_speed_kmh'] == 60
        # the vehicle without one: both phone trips, scored
        assert (hv['source'], hv['trip_count'], hv['distance_km'], hv['unscored_km']) == ('phone', 2, 110.0, 0)
        assert hv['score'] is not None and hv['rag'] in ('Green', 'Amber', 'Red') and hv['violations']['harsh_braking'] == 1
        assert sorted(hv['monthly_driver_names'].split(', ')) == sorted([f"hv {world['suffix']}", f"none {world['suffix']}"])
        assert (spare['source'], spare['trip_count'], spare['rag']) == ('', 0, 'No data')
        # the drivers: each from his own phone, whatever the vehicle has
        assert (drivers[world['lv']['id']]['trip_count'], drivers[world['lv']['id']]['distance_km']) == (1, 39.0)
        assert drivers[world['lv']['id']]['violations']['harsh_braking'] == 4 and drivers[world['lv']['id']]['score'] is not None
        assert drivers[world['hv']['id']]['distance_km'] == 60.0 and drivers[world['none']['id']]['distance_km'] == 50.0
        assert any('own record' in note for note in data['notes'])
        # the two RAG exports are apart
        for kind, first, name in (('rag', 'Driver', f"lv {world['suffix']}"), ('vehicle_rag', 'Plate', f"THR-hv-{world['suffix']}")):
            export = client.get('/api/v1/fleet/monthly-reports/export', headers=admin, params={'year': DAY.year, 'month': DAY.month, 'format': 'csv', 'kind': kind})
            assert export.status_code == 200, export.text
            lines = export.content.decode('utf-8-sig').lstrip('\ufeff').splitlines()
            assert lines[0].startswith(first) and any(name in line for line in lines[1:]), kind
        vehicle_lines = client.get('/api/v1/fleet/monthly-reports/export', headers=admin,
                                   params={'year': DAY.year, 'month': DAY.month, 'format': 'csv', 'kind': 'vehicle_rag'}).content.decode('utf-8-sig')
        assert 'Not scored km (tracker or dashcam)' in vehicle_lines and f"THR-lv-{world['suffix']},Test,tracker" in vehicle_lines
        assert client.get('/api/v1/fleet/monthly-reports', headers=staff(client, world['admin_b']), params={'year': DAY.year, 'month': DAY.month}).json()['vehicles'] == []


def test_the_rag_report_is_given_for_drivers_and_separately_for_vehicles(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        policy = client.get('/api/v1/fleet/flexible-rag/policy', headers=admin).json()
        body = {key: policy[key] for key in ('events', 'overall_amber_min', 'overall_amber_max', 'distance_unit_km', 'minimum_distance_km', 'aggregation')}
        # these trips have no GPS points, so speeding is counted by occurrence here (by duration a score needs the points)
        body['events'] = [{**event, 'score_on': 'occurrence'} for event in body['events']]
        assert client.put('/api/v1/fleet/flexible-rag/policy', headers=admin, json={**body, 'enabled': True}).status_code == 200
        device_id, imei = link(world)
        points, _ = a_drive(DAY, 40, 60)
        assert teltonika_receiver.persist(imei, points) is True
        phone_trip(world, 'lv', 'veh_lv', DAY, 80.0, harsh=4)
        phone_trip(world, 'hv', 'veh_hv', DAY, 120.0, harsh=1)
        period = {'view': 'summary', 'start_date': (DAY - timedelta(days=2)).date().isoformat(), 'end_date': NOW.date().isoformat()}
        by_driver = client.get('/api/v1/fleet/flexible-rag/reports', headers=admin, params=period).json()
        assert by_driver['subject'] == 'driver'
        rows = {r['driver_id']: r for r in by_driver['rows']}
        assert rows[world['lv']['id']]['distance_km'] == 80.0 and rows[world['lv']['id']]['score'] is not None, 'the driver is scored from his phone'
        by_vehicle = client.get('/api/v1/fleet/flexible-rag/reports', headers=admin, params={**period, 'subject': 'vehicle'}).json()
        assert by_vehicle['subject'] == 'vehicle' and all('driver_id' not in r for r in by_vehicle['rows'])
        cars = {r['vehicle_id']: r for r in by_vehicle['rows']}
        lv, hv, spare = cars[world['veh_lv']], cars[world['veh_hv']], cars[world['veh_spare']]
        assert (lv['source'], lv['trips'], lv['score'], lv['rag'], lv['reason']) == ('tracker', 1, None, None, 'device_events_not_read_yet')
        assert lv['unscored_km'] == lv['distance_km'] > 39 and lv['scored_km'] == 0
        assert (hv['source'], hv['trips'], hv['distance_km'], hv['unscored_km']) == ('phone', 1, 120.0, 0) and hv['score'] is not None and hv['rag'] in ('green', 'amber', 'red')
        assert hv['score'] == rows[world['hv']['id']]['score'], 'one driver, one vehicle, the same drive: the same score'
        assert (spare['trips'], spare['score']) == (0, None)
        daily = client.get('/api/v1/fleet/flexible-rag/reports', headers=admin, params={**period, 'view': 'daily', 'subject': 'vehicle'}).json()['rows']
        assert sorted((r['vehicle_id'], r['period']) for r in daily) == sorted([(world['veh_lv'], DAY.date().isoformat()), (world['veh_hv'], DAY.date().isoformat())])
        assert client.get('/api/v1/fleet/flexible-rag/reports', headers=admin, params={**period, 'subject': 'trailer'}).status_code == 422
