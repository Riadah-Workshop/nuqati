"""The vehicle's own trips from its tracker, on a real PostgreSQL database: the receiver saves a batch and the trip follows the
ignition wire, the kilometres go to the vehicle once, points that arrive newest first give the same trips, a tracker that goes
quiet has its trip ended, the phone trip of the same drive adds no kilometres, Live Tracking shows the vehicle where its tracker
is, and the vehicle's list of trips is the tracker's (the phone's where there is no tracker). Company separation throughout.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test PYTHONPATH=backend pytest -q backend/test_tracker_trips_postgres.py

Skipped when the variable is not set.
"""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world  # noqa: E402,F401
from app import teltonika_receiver, tracker_trips  # noqa: E402
from app import tracker_trips_logic as tl  # noqa: E402

LAT, LON = 26.2172, 50.1971


def link(world, vehicle_key='veh_lv', company_key='company_a', vendor='teltonika', model='FMC920'):
    """A tracker on the vehicle. Returns (device id, imei)."""
    imei = '86' + ''.join(str(secrets.randbelow(10)) for _ in range(13))
    with SessionLocal() as db:
        device_id = db.execute(text('''INSERT INTO telematics_devices (company_id, vehicle_id, vendor, model, imei)
                                       VALUES (:c, :v, :vendor, :model, :i) RETURNING id'''),
                               {'c': world[company_key], 'v': world[vehicle_key], 'i': imei, 'vendor': vendor, 'model': model}).scalar_one()
        db.commit()
    return device_id, imei


def record(when, north_m=0.0, *, speed=0.0, ignition=True, satellites=9, odometer=None, movement=None):
    io = {'239': int(ignition)} if ignition is not None else {}
    if movement is not None:
        io['240'] = int(movement)
    if odometer is not None:
        io['16'] = odometer
    fix = satellites >= 3
    return dict(recorded_at=when, latitude=LAT + north_m / 111320.0 if fix else 0.0, longitude=LON if fix else 0.0, speed_kmh=speed,
                heading=0, satellites=satellites, altitude_m=10, ignition=ignition,
                raw_io=json.dumps({'event_id': 0, 'priority': 0, 'io': io}))


def a_drive(start, minutes, kmh, *, every=30):
    """Ignition on at `start`, steady driving, ignition off at the end. Returns the records and the metres driven."""
    v = kmh / 3.6
    seconds = minutes * 60
    points = [record(start + timedelta(seconds=t), v * t, speed=kmh) for t in range(0, seconds, every)]
    points.append(record(start + timedelta(seconds=seconds), v * seconds, speed=0, ignition=False))
    return points, v * seconds


def trips_of(device_id):
    with SessionLocal() as db:
        return [dict(r) for r in db.execute(text('SELECT * FROM vehicle_trips WHERE device_id = :d ORDER BY started_at'), {'d': device_id}).mappings()]


def odometer(world, key='veh_lv'):
    with SessionLocal() as db:
        return db.execute(text('SELECT odometer_km FROM vehicles WHERE id = :v'), {'v': world[key]}).scalar()


def set_odometer(world, km, key='veh_lv'):
    with SessionLocal() as db:
        db.execute(text('UPDATE vehicles SET odometer_km = :km WHERE id = :v'), {'km': km, 'v': world[key]})
        db.commit()


def test_the_trip_follows_the_ignition_and_its_kilometres_go_to_the_vehicle_once(world):
    device_id, imei = link(world)
    set_odometer(world, 1000.0)
    start = datetime.now(timezone.utc) - timedelta(minutes=40)
    points, driven_m = a_drive(start, 20, 60)
    assert teltonika_receiver.persist(imei, points[:15]) is True
    open_trips = trips_of(device_id)
    assert len(open_trips) == 1 and open_trips[0]['status'] == 'active' and open_trips[0]['ended_at'] is None
    assert open_trips[0]['started_at'] == start and open_trips[0]['start_reason'] == 'ignition'
    assert open_trips[0]['driver_id'] == world['lv']['id'], 'the driver linked to the vehicle when the trip was made'
    assert odometer(world) == 1000.0, 'nothing is added while the trip is open'
    assert teltonika_receiver.persist(imei, points[15:]) is True
    done = trips_of(device_id)
    assert len(done) == 1 and done[0]['id'] == open_trips[0]['id']
    trip = done[0]
    assert trip['status'] == 'completed' and trip['end_reason'] == 'ignition_off' and trip['ended_at'] == start + timedelta(minutes=20)
    assert abs(trip['distance_km'] * 1000 - driven_m) < 60 and trip['max_speed_kmh'] == 60
    assert abs(odometer(world) - 1000.0 - trip['distance_km']) < 1e-9 and trip['odometer_added_km'] == trip['distance_km']
    with SessionLocal() as db:
        reading = db.execute(text("SELECT source, note FROM odometer_readings WHERE vehicle_id = :v ORDER BY id DESC LIMIT 1"), {'v': world['veh_lv']}).one()
    assert reading.source == 'GPS_TRACKER' and reading.note.startswith(f"Tracker trip #{trip['id']}: +")
    # the tracker sends the same records again (no answer reached it): nothing changes
    assert teltonika_receiver.persist(imei, points) is True
    assert trips_of(device_id) == done and abs(odometer(world) - 1000.0 - trip['distance_km']) < 1e-9


def test_a_key_turned_and_back_leaves_no_trip_and_an_unknown_or_disabled_tracker_is_refused(world):
    device_id, imei = link(world)
    start = datetime.now(timezone.utc) - timedelta(minutes=10)
    blip = [record(start), record(start + timedelta(seconds=20)), record(start + timedelta(seconds=40), ignition=False)]
    assert teltonika_receiver.persist(imei, blip[:2]) is True and len(trips_of(device_id)) == 1
    assert teltonika_receiver.persist(imei, blip[2:]) is True and trips_of(device_id) == []
    assert teltonika_receiver.persist('860000000000000', blip) is False
    with SessionLocal() as db:
        db.execute(text('UPDATE telematics_devices SET enabled = FALSE WHERE id = :d'), {'d': device_id})
        db.commit()
    assert teltonika_receiver.persist(imei, blip) is False


def test_records_that_arrive_newest_first_give_the_same_trips_and_the_same_kilometres(world):
    start = datetime.now(timezone.utc) - timedelta(hours=5)
    first, _ = a_drive(start, 15, 50)
    second, _ = a_drive(start + timedelta(hours=1), 25, 80)
    third, _ = a_drive(start + timedelta(hours=3), 10, 40)

    def run(batches):
        device_id, imei = link(world)
        set_odometer(world, 5000.0)
        for batch in batches:
            assert teltonika_receiver.persist(imei, batch) is True
        found = [(t['started_at'], t['ended_at'], t['status'], round(t['distance_km'], 6)) for t in trips_of(device_id)]
        km = odometer(world)
        with SessionLocal() as db:      # the next run starts clean
            readings = db.execute(text("SELECT count(*) FROM odometer_readings WHERE vehicle_id = :v AND source = 'GPS_TRACKER'"), {'v': world['veh_lv']}).scalar()
            db.execute(text('DELETE FROM vehicle_trips WHERE device_id = :d'), {'d': device_id})
            db.execute(text("DELETE FROM odometer_readings WHERE vehicle_id = :v AND source = 'GPS_TRACKER'"), {'v': world['veh_lv']})
            db.execute(text('DELETE FROM telematics_points WHERE device_id = :d'), {'d': device_id})
            db.execute(text('DELETE FROM telematics_devices WHERE id = :d'), {'d': device_id})
            db.commit()
        return found, km, readings

    in_order = run([first, second, third])
    assert len(in_order[0]) == 3 and in_order[2] == 3 and abs(in_order[1] - 5000.0 - sum(t[3] for t in in_order[0])) < 1e-6
    # the stored records are sent newest first, a few at a time, with a trip cut in the middle
    backwards = run([third[10:], third[:10], second[30:], second[:30], first])
    assert backwards[0] == in_order[0] and abs(backwards[1] - in_order[1]) < 1e-6 and backwards[2] == 3


def test_a_tracker_that_goes_quiet_has_its_trip_ended_at_its_last_point(world):
    device_id, imei = link(world)
    set_odometer(world, 200.0)
    start = datetime.now(timezone.utc) - timedelta(hours=2)
    points, _ = a_drive(start, 20, 60)
    assert teltonika_receiver.persist(imei, points[:-1]) is True          # the ignition-off record never comes
    last = points[-2]['recorded_at']
    with SessionLocal() as db:
        assert tracker_trips.close_silent_trips(db, now=last + timedelta(seconds=tl.NO_DATA_END_S - 5)) == 0
        assert tracker_trips.close_silent_trips(db, now=last + timedelta(seconds=tl.NO_DATA_END_S + 5)) == 1
        assert tracker_trips.close_silent_trips(db) == 0
    trip = trips_of(device_id)[0]
    assert trip['status'] == 'completed' and trip['end_reason'] == 'no_data' and trip['ended_at'] == last
    assert abs(odometer(world) - 200.0 - trip['distance_km']) < 1e-9


def test_the_tracker_odometer_is_the_distance_when_it_is_sent(world):
    device_id, imei = link(world)
    start = datetime.now(timezone.utc) - timedelta(minutes=30)
    points = [record(start, odometer=5_000_000), record(start + timedelta(minutes=5), 2000, speed=50, odometer=5_004_300),
              record(start + timedelta(minutes=10), 4000, speed=50, odometer=5_008_600),
              record(start + timedelta(minutes=11), 4000, ignition=False, odometer=5_008_600)]
    assert teltonika_receiver.persist(imei, points) is True
    assert trips_of(device_id)[0]['distance_km'] == 8.6


def test_the_phone_trip_of_a_drive_the_tracker_recorded_adds_no_kilometres(world):
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        set_odometer(world, 3000.0)

        def phone_trip():
            trip_id = client.post('/api/v1/mobile/trips/start', headers=lv).json()['trip_id']
            first = datetime.now(timezone.utc) - timedelta(seconds=28)
            for n in range(40):
                body = {'sample_id': f'trk-{secrets.token_hex(5)}-{n}', 'captured_at': (first + timedelta(seconds=n * 0.75)).isoformat(),
                        'latitude': 24.7136 + n * 1.5 / 111320.0, 'longitude': 46.6753, 'accuracy_m': 5, 'speed_kmh': 7.2,
                        'acceleration_ms2': 0, 'gps_age_seconds': 0.5}
                assert client.post(f'/api/v1/mobile/trips/{trip_id}/sample', headers=lv, json=body).status_code == 200
            done = client.post(f'/api/v1/mobile/trips/{trip_id}/finish', headers=lv)
            assert done.status_code == 200, done.text
            return done.json()['distance_km']

        km = phone_trip()
        assert km > 0.04 and abs(odometer(world) - 3000.0 - km) < 1e-6, 'no tracker: the phone trip counts, as before'
        device_id, imei = link(world)
        now = datetime.now(timezone.utc)
        assert teltonika_receiver.persist(imei, [record(now - timedelta(hours=30), ignition=False)]) is True
        before = odometer(world)
        km = phone_trip()
        assert abs(odometer(world) - before - km) < 1e-6, 'a tracker silent for more than a day is not the source: the phone trip counts'
        assert teltonika_receiver.persist(imei, [record(now - timedelta(hours=5), ignition=False)]) is True
        before = odometer(world)
        assert phone_trip() > 0.04 and odometer(world) == before, 'the tracker is reporting: the kilometres come from its trips'
        with SessionLocal() as db:
            db.execute(text('UPDATE telematics_devices SET enabled = FALSE WHERE id = :d'), {'d': device_id})
            db.commit()
        km = phone_trip()
        assert abs(odometer(world) - before - km) < 1e-6, 'a tracker that was switched off does not take the kilometres'


def test_live_tracking_shows_the_vehicle_where_its_tracker_is(world):
    with TestClient(app) as client:
        manager, other = staff(client, world['manager_a']), staff(client, world['admin_b'])

        def position(headers=manager):
            snapshot = client.get('/api/v1/fleet/live-snapshot', headers=headers)
            assert snapshot.status_code == 200, snapshot.text
            return {p['vehicle_id']: p for p in snapshot.json()['positions']}

        before = position()[world['veh_lv']]
        assert before['source'] == 'phone' and before['latitude'] is None
        device_id, imei = link(world)
        now = datetime.now(timezone.utc)
        moving = [record(now - timedelta(seconds=90 - t), 20 * t, speed=72) for t in range(0, 61, 30)]
        assert teltonika_receiver.persist(imei, moving + [record(now - timedelta(seconds=10), satellites=0)]) is True
        shown = position()[world['veh_lv']]
        assert shown['source'] == 'tracker' and shown['state'] == 'moving' and shown['trip_active'] is True and shown['ignition'] is True
        assert abs(shown['latitude'] - moving[-1]['latitude']) < 1e-9 and shown['speed_kmh'] == 72, 'the last record WITH a fix, never 0,0'
        assert shown['plate'] and shown['driver_id'] == world['lv']['id'] and shown['accuracy_m'] is None
        assert world['veh_lv'] not in position(other), 'another company never sees it'
        # ignition off: parked where it stopped, and not stale although the tracker now reports only now and then
        assert teltonika_receiver.persist(imei, [record(now - timedelta(seconds=5), 1200, ignition=False)]) is True
        parked = position()[world['veh_lv']]
        assert parked['state'] == 'stationary' and parked['trip_active'] is False and parked['speed_kmh'] == 0 and parked['ignition'] is False
        with SessionLocal() as db:
            db.execute(text('UPDATE telematics_devices SET enabled = FALSE WHERE id = :d'), {'d': device_id})
            db.commit()
        assert position()[world['veh_lv']]['source'] == 'phone', 'a tracker that was switched off is not the source'


def test_the_vehicle_list_of_trips_is_the_trackers_and_the_phones_where_there_is_no_tracker(world):
    with TestClient(app) as client:
        manager, other, lv = staff(client, world['manager_a']), staff(client, world['admin_b']), driver_login(client, world, 'lv')
        device_id, imei = link(world)
        start = datetime.now(timezone.utc) - timedelta(hours=3)
        # a phone trip made two days before the tracker first reported
        with SessionLocal() as db:
            phone_id = db.execute(text('''INSERT INTO trips (company_id, driver_id, vehicle_id, started_at, ended_at, distance_km, status)
                                          VALUES (:c, :d, :v, :s, :e, 7.25, 'completed') RETURNING id'''),
                                  {'c': world['company_a'], 'd': world['lv']['id'], 'v': world['veh_lv'], 's': start - timedelta(hours=70),
                                   'e': start - timedelta(hours=69)}).scalar_one()
            db.commit()
        points, _ = a_drive(start, 20, 60)
        yesterday, _ = a_drive(start - timedelta(hours=20), 10, 40)
        assert teltonika_receiver.persist(imei, yesterday + [record(start - timedelta(minutes=5), satellites=0, ignition=False)] + points) is True
        old_id, tracker_id = [t['id'] for t in trips_of(device_id)]
        # a phone trip of the same vehicle while the tracker reported: the driver's record, not the vehicle's
        with SessionLocal() as db:
            covered = db.execute(text('''INSERT INTO trips (company_id, driver_id, vehicle_id, started_at, ended_at, distance_km, status)
                                         VALUES (:c, :d, :v, :s, :e, 19.5, 'completed') RETURNING id'''),
                                 {'c': world['company_a'], 'd': world['lv']['id'], 'v': world['veh_lv'], 's': start + timedelta(minutes=1),
                                  'e': start + timedelta(minutes=19)}).scalar_one()
            db.commit()
        window = {'start_at': (start - timedelta(hours=72)).isoformat(), 'end_at': (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()}
        found = client.get('/api/v1/fleet/vehicle-trips/search', headers=manager, params={**window, 'vehicle_id': world['veh_lv']})
        assert found.status_code == 200, found.text
        rows = found.json()['trips']
        assert [(t['id'], t['source']) for t in rows] == [(phone_id, 'phone'), (-old_id, 'tracker'), (-tracker_id, 'tracker')]
        assert rows[0]['route_path'] == f'/api/v1/fleet/trips/{phone_id}/route' and rows[0]['distance_km'] == 7.25
        assert rows[1]['driver_id'] is None and rows[1]['driver_name'] is None, 'made most of a day later: the driver link may have changed since'
        rows = rows[2:]
        assert rows[0]['route_path'] == f'/api/v1/fleet/vehicle-trips/{tracker_id}/route' and rows[0]['status'] == 'completed'
        assert rows[0]['driver_id'] == world['lv']['id'] and rows[0]['driver_name'], 'the driver linked to the vehicle'
        # the driver's record keeps both of his phone trips
        driver_rows = client.get('/api/v1/fleet/trips/search', headers=manager, params={**window, 'driver_id': world['lv']['id']}).json()['trips']
        assert {t['id'] for t in driver_rows} == {phone_id, covered}
        # the whole company: every vehicle, each from its own source
        everyone = client.get('/api/v1/fleet/vehicle-trips/search', headers=manager, params=window).json()['trips']
        assert {t['id'] for t in everyone} >= {-tracker_id, phone_id} and covered not in {t['id'] for t in everyone}

        route = client.get(rows[0]['route_path'], headers=manager)
        assert route.status_code == 200, route.text
        route = route.json()
        assert route['trip_id'] == -tracker_id and route['source'] == 'tracker' and route['violations'] == []
        assert len(route['points']) == len(points) and route['points'][0]['latitude'] != 0, 'only records with a fix, inside the trip'
        assert route['start']['recorded_at'] == rows[0]['started_at'] and route['end']['recorded_at'] == rows[0]['ended_at']
        assert abs(route['distance_km'] - 20) < 0.1 and route['max_speed_kmh'] == 60

        # company separation and who may ask
        assert client.get(rows[0]['route_path'], headers=other).status_code == 403
        assert client.get('/api/v1/fleet/vehicle-trips/search', headers=other, params={**window, 'vehicle_id': world['veh_lv']}).status_code == 404
        assert client.get('/api/v1/fleet/vehicle-trips/search', headers=other, params=window).json()['trips'] == []
        assert client.get('/api/v1/fleet/vehicle-trips/search', headers=lv, params=window).status_code == 403
        assert client.get(rows[0]['route_path'], headers=lv).status_code == 403
        assert client.get('/api/v1/fleet/vehicle-trips/999999999/route', headers=manager).status_code == 404
        assert client.get('/api/v1/fleet/vehicle-trips/search', headers=manager, params={'start_at': '2026-12-01T00:00:00', 'end_at': '2026-12-02T00:00:00'}).status_code == 422


def test_a_manager_can_have_a_trackers_trips_made_again(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        device_id, imei = link(world)
        set_odometer(world, 700.0)
        start = datetime.now(timezone.utc) - timedelta(hours=4)
        points, _ = a_drive(start, 30, 70)
        assert teltonika_receiver.persist(imei, points) is True
        first = trips_of(device_id)
        with SessionLocal() as db:      # as if the trips had been lost, or made by older rules
            db.execute(text('UPDATE vehicle_trips SET distance_km = 1, odometer_added_km = 1 WHERE device_id = :d'), {'d': device_id})
            db.execute(text('UPDATE vehicles SET odometer_km = 701 WHERE id = :v'), {'v': world['veh_lv']})
            db.commit()
        url = f'/api/v1/hardware/devices/{device_id}/rebuild-trips'
        assert client.post(url, headers=other).status_code == 403
        done = client.post(url, headers=manager, params={'days': 2})
        assert done.status_code == 200, done.text
        assert done.json() == {'device_id': device_id, 'days': 2, 'replaced': 1, 'completed': 1, 'open': False}
        again = trips_of(device_id)
        assert len(again) == 1 and abs(again[0]['distance_km'] - first[0]['distance_km']) < 1e-9
        assert abs(odometer(world) - 700.0 - again[0]['distance_km']) < 1e-9, 'the old addition was taken back before the new one'
        assert client.post(url, headers=admin, params={'days': 400}).status_code == 422
        devices = {d['id']: d for d in client.get('/api/v1/hardware/devices', headers=manager).json()}
        assert devices[device_id]['trip_count'] == 1 and devices[device_id]['ignition_seen'] is True


def test_a_tracker_without_the_ignition_wire_makes_its_trips_from_movement(world):
    """The wire is not connected: the tracker reports ignition off for ever. Speed above 5 km/h, or its accelerometer, starts the
    trip; five minutes standing ends it where the vehicle stopped."""
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        device_id, imei = link(world)
        set_odometer(world, 400.0)
        start = datetime.now(timezone.utc) - timedelta(hours=1)
        v = 50 / 3.6
        parked = [record(start - timedelta(minutes=2), ignition=False), record(start - timedelta(minutes=1), ignition=False)]
        leaving = [record(start, ignition=False, satellites=0, movement=True)]                       # under a roof: no fix yet
        driving = [record(start + timedelta(seconds=30 + t), v * t, speed=50, ignition=False, movement=True) for t in range(0, 601, 30)]
        stopped_at = start + timedelta(seconds=660)
        standing = [record(stopped_at + timedelta(seconds=t), v * 600, ignition=False, movement=False) for t in range(0, 331, 30)]
        assert teltonika_receiver.persist(imei, parked + leaving + driving[:10]) is True
        running = trips_of(device_id)
        assert len(running) == 1 and running[0]['status'] == 'active' and running[0]['start_reason'] == 'movement' and running[0]['started_at'] == start
        position = {p['vehicle_id']: p for p in client.get('/api/v1/fleet/live-snapshot', headers=manager).json()['positions']}[world['veh_lv']]
        assert position['source'] == 'tracker' and position['trip_active'] is True
        assert teltonika_receiver.persist(imei, driving[10:] + standing) is True
        trip = trips_of(device_id)[0]
        assert trip['status'] == 'completed' and trip['end_reason'] == 'stopped' and trip['ended_at'] == stopped_at
        assert abs(trip['distance_km'] - 50 / 6) < 0.1 and abs(odometer(world) - 400.0 - trip['distance_km']) < 1e-9
        devices = {d['id']: d for d in client.get('/api/v1/hardware/devices', headers=manager).json()}
        assert devices[device_id]['trip_count'] == 1 and devices[device_id]['ignition_seen'] is False, 'ignition on was never reported'
