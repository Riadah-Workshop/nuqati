"""A tracker's inputs on a real PostgreSQL database: the parameters table, choosing which input is the ignition and which the
panic button, the ignition check over stored records, a panic press raising one SOS alert, the inputs that changed during a trip,
and the change log staying quiet about the receiver's bookkeeping.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test PYTHONPATH=backend pytest -q backend/test_tracker_inputs_postgres.py

Skipped when the variable is not set.
"""
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, fresh_throttle, staff, world  # noqa: E402,F401
from test_tracker_trips_postgres import LAT, LON, link, trips_of  # noqa: E402
from app import teltonika_receiver  # noqa: E402
from app import tracker_protocols as px  # noqa: E402
from test_tracker_protocols import meitrack, ruptela_packet, ruptela_record  # noqa: E402


def rec(when, north_m=0.0, *, speed=0.0, sats=9, **io):
    """A record with the given numbered values, e.g. rec(t, i239=1, i1=0, i66=13900)."""
    fix = sats >= 3
    return dict(recorded_at=when, latitude=LAT + north_m / 111320.0 if fix else 0.0, longitude=LON if fix else 0.0, speed_kmh=speed, heading=0,
                satellites=sats, altitude_m=10, ignition=None,
                raw_io=json.dumps({'event_id': 0, 'priority': 0, 'io': {key[1:]: value for key, value in io.items()}}))


def wired_to_input_1(start, minutes=12):
    """A vehicle whose ignition wire is on input 1 while the tracker's own signal stays off: parked, driven, parked."""
    v = 60 / 3.6
    points = [rec(start - timedelta(minutes=m), i239=0, i1=0, i66=12300) for m in (9, 6, 3)]
    points += [rec(start + timedelta(seconds=t), v * t, speed=60, i239=0, i1=1, i66=14000) for t in range(0, minutes * 60, 20)]
    points += [rec(start + timedelta(seconds=minutes * 60 + 60 * m), v * minutes * 60, i239=0, i1=0, i66=12300) for m in (0, 1, 2)]
    return points


def test_the_parameters_table_shows_everything_the_tracker_sent(world):
    with TestClient(app) as client:
        manager, other = staff(client, world['manager_a']), staff(client, world['admin_b'])
        device_id, imei = link(world)
        empty = client.get(f'/api/v1/hardware/devices/{device_id}/parameters', headers=manager).json()
        assert empty['parameters'] == [] and empty['recorded_at'] is None and empty['settings']['ignition_resolved'] == 'tracker'
        now = datetime.now(timezone.utc)
        assert teltonika_receiver.persist(imei, [
            rec(now - timedelta(minutes=2), i239=1, i1=1, i2=0, i179=0, i66=13850, i67=4012, i113=94, i21=4, i16=1234567, i72=215),
            rec(now - timedelta(minutes=1), 500, speed=42, i239=1, i1=1, i2=0, i179=1, i66=13900, i67=4010, i113=93, i21=5, i16=1235067, i4242=7),
        ]) is True
        shown = client.get(f'/api/v1/hardware/devices/{device_id}/parameters', headers=manager)
        assert shown.status_code == 200, shown.text
        shown = shown.json()
        by_key = {p['key']: p for p in shown['parameters']}
        assert by_key['66']['text'] == '13.9 V' and by_key['66']['group'] == 'power' and by_key['113']['text'] == '93 %'
        assert by_key['speed']['text'] == '42 km/h' and by_key['ignition']['text'] == 'on' and by_key['satellites']['value'] == 9
        assert abs(by_key['latitude']['value'] - (LAT + 500 / 111320.0)) < 1e-9 and by_key['16']['text'] == '1235.067 km'
        assert by_key['72']['text'] == '21.5 °C' and by_key['72']['recorded_at'] < by_key['66']['recorded_at'], 'sent only in the older record'
        assert by_key['4242']['group'] == 'other' and by_key['4242']['name_en'] == 'Parameter 4242'
        groups = [p['group'] for p in shown['parameters']]
        assert groups == sorted(groups, key=['position', 'power', 'io', 'status', 'network', 'counters', 'driving', 'other'].index)
        assert shown['inputs'] == [{'number': 1, 'on': True, 'recorded_at': by_key['1']['recorded_at'], 'role': ''},
                                   {'number': 2, 'on': False, 'recorded_at': by_key['2']['recorded_at'], 'role': 'panic'}]
        assert shown['settings'] == {'ignition_source': 'auto', 'ignition_resolved': 'tracker', 'panic_input': 'auto', 'panic_resolved': 2, 'first_input': 1}
        assert client.get(f'/api/v1/hardware/devices/{device_id}/parameters', headers=other).status_code == 403
        assert client.get('/api/v1/hardware/devices/999999999/parameters', headers=manager).status_code == 404
        listed = {d['id']: d for d in client.get('/api/v1/hardware/devices', headers=manager).json()}[device_id]
        assert listed['ignition_source'] == 'auto' and listed['panic_input'] == 'auto'


def test_choosing_the_ignition_input_reads_the_stored_records_again_and_makes_the_trips(world):
    with TestClient(app) as client:
        manager, other = staff(client, world['manager_a']), staff(client, world['admin_b'])
        device_id, imei = link(world)
        start = datetime.now(timezone.utc) - timedelta(hours=3)
        assert teltonika_receiver.persist(imei, wired_to_input_1(start)) is True
        by_movement = trips_of(device_id)
        assert len(by_movement) == 1 and by_movement[0]['start_reason'] == 'movement', 'the tracker signal says off: movement made the trip'
        url = f'/api/v1/hardware/devices/{device_id}/inputs'
        for wrong in ({'ignition_source': 'din1', 'panic_input': 'auto'}, {'ignition_source': 'input:9', 'panic_input': 'auto'},
                      {'ignition_source': 'input:1', 'panic_input': '1'}, {'ignition_source': 'auto', 'panic_input': 'x'}):
            assert client.put(url, headers=manager, json=wrong).status_code == 422, wrong
        assert client.put(url, headers=other, json={'ignition_source': 'input:1', 'panic_input': 'auto'}).status_code == 403
        done = client.put(url, headers=manager, json={'ignition_source': 'input:1', 'panic_input': 'auto'})
        assert done.status_code == 200, done.text
        done = done.json()
        assert done['ignition_resolved'] == 'input:1' and done['panic_resolved'] == 2
        assert done['redone']['records_changed'] > 30 and done['redone']['trips_completed'] == 1
        trip = trips_of(device_id)[0]
        assert trip['start_reason'] == 'ignition' and trip['end_reason'] == 'ignition_off' and trip['started_at'] == start
        assert trip['ended_at'] == start + timedelta(minutes=12)
        # the next records are read with the new setting as they arrive
        later = start + timedelta(hours=1)
        assert teltonika_receiver.persist(imei, [rec(later, i239=0, i1=1), rec(later + timedelta(seconds=30), 300, speed=40, i239=0, i1=1)]) is True
        assert trips_of(device_id)[-1]['status'] == 'active' and trips_of(device_id)[-1]['start_reason'] == 'ignition'
        # the same setting again changes nothing and reads nothing again
        assert client.put(url, headers=manager, json={'ignition_source': 'input:1', 'panic_input': 'none'}).json()['redone'] is None


def test_the_check_finds_the_signal_that_follows_the_driving_and_can_fix_it(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        device_id, imei = link(world)
        url = f'/api/v1/hardware/devices/{device_id}/detect-ignition'
        nothing = client.post(url, headers=manager).json()
        assert nothing['choice'] is None and nothing['applied'] is False and nothing['records'] == 0
        assert teltonika_receiver.persist(imei, wired_to_input_1(datetime.now(timezone.utc) - timedelta(hours=2))) is True
        found = client.post(url, headers=manager)
        assert found.status_code == 200, found.text
        found = found.json()
        assert found['choice'] == 'input:1' and found['current'] == 'auto' and found['applied'] is False
        assert {c['source']: c['qualifies'] for c in found['candidates']} == {'tracker': False, 'input:1': True, 'power': True}
        fixed = client.post(url, headers=manager, params={'apply': True}).json()
        assert fixed['applied'] is True and fixed['redone']['trips_completed'] == 1
        with SessionLocal() as db:
            assert db.execute(text('SELECT ignition_source FROM telematics_devices WHERE id = :d'), {'d': device_id}).scalar() == 'input:1'
        assert client.post(url, headers=manager, params={'apply': True}).json()['applied'] is False, 'already fixed'
        assert client.post(url, headers=manager, params={'days': 0}).status_code == 422


def test_a_press_of_the_panic_button_raises_one_sos_alert(world):
    with TestClient(app) as client:
        manager, other = staff(client, world['manager_a']), staff(client, world['admin_b'])
        device_id, imei = link(world)
        now = datetime.now(timezone.utc)

        def tracker_alerts():
            alerts = client.get('/api/v1/fleet/sos-alerts', headers=manager).json()['alerts']
            return [a for a in alerts if a['source'] == 'tracker']

        # a press two hours ago, found in stored records: no alarm now
        assert teltonika_receiver.persist(imei, [rec(now - timedelta(hours=2, minutes=1), i239=1, i2=0), rec(now - timedelta(hours=2), i239=1, i2=1),
                                                 rec(now - timedelta(hours=1), i239=1, i2=0)]) is True
        assert tracker_alerts() == []
        # the button is pressed (input 2, the default), held, released, pressed again
        assert teltonika_receiver.persist(imei, [rec(now - timedelta(seconds=50), 100, i239=1, i2=1), rec(now - timedelta(seconds=40), 100, i239=1, i2=1)]) is True
        assert teltonika_receiver.persist(imei, [rec(now - timedelta(seconds=30), 100, i239=1, i2=0), rec(now - timedelta(seconds=20), 100, i239=1, i2=1)]) is True
        raised = tracker_alerts()
        assert len(raised) == 1, 'held, and pressed again while the alert is open: still one'
        alert = raised[0]
        assert alert['vehicle_id'] == world['veh_lv'] and alert['driver_id'] == world['lv']['id'] and alert['name'] and alert['plate_number']
        assert abs(alert['latitude'] - (LAT + 100 / 111320.0)) < 1e-9 and alert['acknowledged_at'] is None
        assert [a for a in client.get('/api/v1/fleet/sos-alerts', headers=other).json()['alerts'] if a['source'] == 'tracker'] == []
        # acknowledged; the next press is a new alert
        assert client.post(f"/api/v1/fleet/sos-alerts/{alert['id']}/acknowledge", headers=manager, json={'note': 'called the driver'}).status_code == 200
        assert teltonika_receiver.persist(imei, [rec(now - timedelta(seconds=10), 100, i239=1, i2=0), rec(now - timedelta(seconds=5), sats=0, i239=1, i2=1)]) is True
        raised = tracker_alerts()
        assert len(raised) == 2 and raised[0]['latitude'] is None, 'no fix: an alert without a place, never 0,0'
        # panic switched off for the device: nothing more
        assert client.put(f'/api/v1/hardware/devices/{device_id}/inputs', headers=manager, json={'ignition_source': 'auto', 'panic_input': 'none'}).status_code == 200
        with SessionLocal() as db:
            db.execute(text('UPDATE sos_alerts SET acknowledged_at = CURRENT_TIMESTAMP WHERE vehicle_id = :v'), {'v': world['veh_lv']})
            db.commit()
        assert teltonika_receiver.persist(imei, [rec(now - timedelta(seconds=3), i239=1, i2=0), rec(now - timedelta(seconds=1), i239=1, i2=1)]) is True
        assert len(tracker_alerts()) == 2
        with SessionLocal() as db:      # the world's vehicles are deleted after the test
            db.execute(text('DELETE FROM sos_alerts WHERE vehicle_id = :v'), {'v': world['veh_lv']})
            db.commit()


def test_a_vehicle_with_nobody_linked_still_raises_the_alert(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        with SessionLocal() as db:
            db.execute(text('UPDATE vehicles SET assigned_driver_id = NULL WHERE id = :v'), {'v': world['veh_lv']})
            db.commit()
        try:
            _, imei = link(world)
            now = datetime.now(timezone.utc)
            assert teltonika_receiver.persist(imei, [rec(now - timedelta(seconds=20), i2=0), rec(now - timedelta(seconds=10), i2=1)]) is True
            alert = [a for a in client.get('/api/v1/fleet/sos-alerts', headers=manager).json()['alerts'] if a['source'] == 'tracker'][0]
            assert alert['driver_id'] is None and alert['name'] == '' and alert['vehicle_id'] == world['veh_lv'] and alert['plate_number']
        finally:
            with SessionLocal() as db:
                db.execute(text('DELETE FROM sos_alerts WHERE vehicle_id = :v'), {'v': world['veh_lv']})
                db.execute(text('UPDATE vehicles SET assigned_driver_id = :d WHERE id = :v'), {'d': world['lv']['id'], 'v': world['veh_lv']})
                db.commit()


def test_the_inputs_that_changed_during_a_trip_are_on_its_route(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        device_id, imei = link(world)
        assert client.put(f'/api/v1/hardware/devices/{device_id}/inputs', headers=manager, json={'ignition_source': 'auto', 'panic_input': 'none'}).status_code == 200
        start = datetime.now(timezone.utc) - timedelta(hours=2)
        v = 50 / 3.6

        def at(t, **io):
            return rec(start + timedelta(seconds=t), v * t, speed=50, i239=1, **io)

        points = [at(0, i1=1, i2=0, i179=0), at(30, i1=1, i2=0, i179=0), at(60, i1=1, i2=1, i179=0), at(90, i1=1, i2=1, i179=1),
                  at(120, i1=1, i2=0, i179=1), at(600, i1=1, i2=0, i179=1)]
        points.append(rec(start + timedelta(seconds=630), v * 600, i239=0, i1=0, i2=0, i179=1))
        assert teltonika_receiver.persist(imei, points) is True
        trip_id = trips_of(device_id)[0]['id']
        route = client.get(f'/api/v1/fleet/vehicle-trips/{trip_id}/route', headers=manager).json()
        events = [(e['kind'], e['number'], e['on'], e['role']) for e in route['input_events']]
        assert events == [('input', 2, True, ''), ('output', 1, True, ''), ('input', 2, False, ''), ('input', 1, False, '')]
        first = route['input_events'][0]
        assert datetime.fromisoformat(first['recorded_at']) == start + timedelta(seconds=60) and abs(first['latitude'] - (LAT + v * 60 / 111320.0)) < 1e-9


def test_the_change_log_is_quiet_about_the_receivers_bookkeeping_and_records_a_setting(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        device_id, imei = link(world)

        def logged():
            with SessionLocal() as db:
                return db.execute(text("SELECT count(*) FROM change_log WHERE table_name = 'telematics_devices' AND row_id = :d AND action = 'UPDATE'"),
                                  {'d': str(device_id)}).scalar()

        before = logged()
        now = datetime.now(timezone.utc)
        for n in range(4):
            assert teltonika_receiver.persist(imei, [rec(now - timedelta(minutes=10 - n), 100 * n, speed=30, i239=1, i2=n % 2)]) is True
        assert logged() == before, 'last seen, the trip cursor and the panic state move with every batch: not changes a person made'
        assert client.put(f'/api/v1/hardware/devices/{device_id}/inputs', headers=manager, json={'ignition_source': 'power', 'panic_input': 'none'}).status_code == 200
        assert logged() == before + 1
        with SessionLocal() as db:      # the presses above raised an alert; the world's vehicles are deleted after the test
            db.execute(text('DELETE FROM sos_alerts WHERE vehicle_id = :v'), {'v': world['veh_lv']})
            db.commit()


# ---- the other makes: the same path from the wire to the vehicle's record --------------------------------------------------
def test_a_ruptela_tracker_makes_the_vehicles_trip_from_its_first_input_and_its_own_odometer(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        device_id, imei = link(world, vendor='ruptela', model='Eco5')
        start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=2)
        t0 = int(start.timestamp())
        v = 60 / 3.6
        records = [ruptela_record(t0 - 60, extended=True, lat=LAT, lon=LON, speed=0, io1={2: 0}, io2={29: 12400}, io4={65: 9_000_000})]
        records += [ruptela_record(t0 + t, extended=True, lat=LAT + v * t / 111320.0, lon=LON, speed=60, io1={2: 1, 173: 1}, io2={29: 14100, 30: 4050},
                                   io4={65: 9_000_000 + round(v * t * 1.07)}) for t in range(0, 601, 30)]
        records.append(ruptela_record(t0 + 630, extended=True, lat=LAT + v * 600 / 111320.0, lon=LON, speed=0, io1={2: 0}, io2={29: 12500},
                                      io4={65: 9_000_000 + round(v * 600 * 1.07)}))
        for n in range(0, len(records), 10):
            body, crc = ruptela_packet(68, records[n:n + 10], imei=imei)
            assert teltonika_receiver.persist(imei, px.ruptela_packet(body, crc)['points'], 'ruptela') is True
        trip = trips_of(device_id)[0]
        assert trip['status'] == 'completed' and trip['start_reason'] == 'ignition' and trip['end_reason'] == 'ignition_off'
        assert trip['started_at'] == start and trip['ended_at'] == start + timedelta(seconds=630)
        assert abs(trip['distance_km'] - 10.7) < 0.01, 'the tracker\'s own odometer (IO 65), not the straight line between the records'
        shown = client.get(f'/api/v1/hardware/devices/{device_id}/parameters', headers=manager).json()
        by_key = {p['key']: p for p in shown['parameters']}
        assert by_key['29']['text'] == '12.5 V' and by_key['29']['name_en'] == 'External voltage (vehicle)' and by_key['2']['text'] == 'off'
        assert [i['number'] for i in shown['inputs']] == [1] and shown['settings']['panic_resolved'] == 2
        # a tracker registered as one make is not accepted on another make's port
        assert teltonika_receiver.persist(imei, [], 'teltonika') is False and teltonika_receiver.known_device(imei, 'meitrack') is False
        assert teltonika_receiver.known_device(imei, 'ruptela') is True


def test_a_meitrack_t711l_makes_the_vehicles_trip_from_its_acc_wire(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        device_id, imei = link(world, vendor='meitrack', model='T711L')
        start = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=3)
        v = 50 / 3.6

        def line(seconds, north_m, speed, status, power):
            when = start + timedelta(seconds=seconds)
            return meitrack([imei, 'AAA', '35', f'{LAT + north_m / 111320.0:.6f}', f'{LON:.6f}', when.strftime('%y%m%d%H%M%S'), 'A', '9', '20', str(speed), '0',
                             '1.0', '12', str(4_000_000 + round(north_m)), '100', '420|1|F6E0|3933', status, f'0000|0000||019D|{power:04X}', ''])

        lines = [line(-180, 0, 0, '0000', 1238), line(-60, 0, 0, '0000', 1240)] + [line(t, v * t, 50, '0100', 1390) for t in range(0, 601, 30)] + [line(630, v * 600, 0, '0000', 1245)]
        for text_line in lines:
            assert teltonika_receiver.persist(imei, px.meitrack_line(text_line)['points'], 'meitrack') is True
        trip = trips_of(device_id)[0]
        assert trip['status'] == 'completed' and trip['start_reason'] == 'ignition' and trip['started_at'] == start
        assert trip['ended_at'] == start + timedelta(seconds=630) and abs(trip['distance_km'] - 50 / 6) < 0.05
        shown = client.get(f'/api/v1/hardware/devices/{device_id}/parameters', headers=manager).json()
        by_key = {p['key']: p for p in shown['parameters']}
        assert by_key['25']['text'] == '12.45 V' and by_key['24']['text'] == '4.13 V' and by_key['34']['text'] == 'Time interval'
        assert shown['settings']['ignition_resolved'] == 'input:1' and shown['settings']['panic_resolved'] == 2
        assert shown['inputs'][0] == {'number': 1, 'on': False, 'recorded_at': by_key['1']['recorded_at'], 'role': 'ignition'}
        # the check finds the ACC input and the voltage as following the driving
        found = client.post(f'/api/v1/hardware/devices/{device_id}/detect-ignition', headers=manager).json()
        assert found['choice'] == 'input:1' and {c['source'] for c in found['candidates'] if c['qualifies']} == {'input:1', 'power'}
        # linking by make and IMEI alone
        made = client.post('/api/v1/hardware/devices', headers=manager, json={'vehicle_id': world['veh_spare'], 'vendor': 'meitrack', 'model': 'T711L',
                                                                              'imei': '861234567890123'})
        assert made.status_code == 200, made.text
        assert made.json()['receiver_status'] == 'ready' and made.json()['server_port'] == 5029
        with SessionLocal() as db:
            db.execute(text("DELETE FROM telematics_devices WHERE imei = '861234567890123'"))
            db.commit()
