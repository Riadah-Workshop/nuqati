"""Dashcams, the Video Gallery and Live Video on a real PostgreSQL database and a real folder: the source of the vehicle's record
is its tracker, else its dashcam, else the driver's phone; a dashcam is linked with its cameras; a clip the camera sends appears
under its vehicle and is played by a manager of that company only; a time asked for waits for the camera and becomes a video;
videos are deleted after 15 days; live video starts, is passed on from the growing file, and ends; every viewing is audited.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test PYTHONPATH=backend pytest -q backend/test_dashcam_videos_postgres.py

Skipped when the variable is not set.
"""
import hashlib
import os
import secrets
import struct
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

os.environ['NUQATI_VIDEO_DIR'] = tempfile.mkdtemp(prefix='nuqati-test-videos-')

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import PASSWORD, SessionLocal, app, driver_login, fresh_throttle, staff, world  # noqa: E402,F401
from test_tracker_trips_postgres import a_drive, link, odometer, set_odometer, trips_of  # noqa: E402
from app import dashcam_videos as store  # noqa: E402
from app import dashcam_videos_logic as rules  # noqa: E402
from app import teltonika_receiver  # noqa: E402
from app.features import vehicle_videos  # noqa: E402
from app.models import User  # noqa: E402
from app.auth import hash_password  # noqa: E402


def box(kind: bytes, payload: bytes = b'') -> bytes:
    return struct.pack('>I', 8 + len(payload)) + kind + payload


def mp4_file(folder: Path, payload: bytes = b'picture') -> Path:
    path = folder / f'{secrets.token_hex(4)}.mp4'
    path.write_bytes(box(b'ftyp', b'isom\x00\x00\x02\x00isomiso2avc1mp41') + box(b'moov', b'm' * 64) + box(b'mdat', payload))
    return path


@pytest.fixture(autouse=True)
def clean_videos():
    yield
    store.remove_all_files()


def dashcam(world, client, headers, vehicle_key='veh_lv', cameras=('road', 'cabin'), vendor='jimi'):
    """Link a dashcam through the dashboard's route. Returns (device id, device number)."""
    number = '86' + ''.join(str(secrets.randbelow(10)) for _ in range(13))
    reply = client.post('/api/v1/hardware/devices', headers=headers, json={'vehicle_id': world[vehicle_key], 'kind': 'dashcam', 'vendor': vendor,
                                                                           'model': 'JC400P', 'imei': number, 'cameras': list(cameras)})
    assert reply.status_code == 200, reply.text
    return reply.json()['id'], number


def audits(company_id, action):
    with SessionLocal() as db:
        return [dict(r) for r in db.execute(text('SELECT actor_user_id, target_type, target_id, detail FROM security_audit WHERE company_id = :c AND action = :a ORDER BY id'),
                                            {'c': company_id, 'a': action}).mappings()]


# ---- linking --------------------------------------------------------------------------------------------------------------------------
def test_a_dashcam_is_linked_with_its_cameras_and_a_tracker_is_linked_as_before(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, number = dashcam(world, client, admin)
        listed = {d['id']: d for d in client.get('/api/v1/hardware/devices', headers=admin).json()}
        assert listed[device_id]['kind'] == 'dashcam' and listed[device_id]['cameras'] == ['road', 'cabin'] and listed[device_id]['vendor'] == 'jimi'
        body = {'vehicle_id': world['veh_hv'], 'kind': 'dashcam', 'vendor': 'howen', 'model': 'Hero-ME40', 'imei': 'HW' + number[2:12]}
        assert client.post('/api/v1/hardware/devices', headers=admin, json=body).status_code == 422, 'a dashcam without cameras'
        assert client.post('/api/v1/hardware/devices', headers=admin, json={**body, 'cameras': ['rear']}).status_code == 422
        assert client.post('/api/v1/hardware/devices', headers=admin, json={**body, 'cameras': ['road'], 'vendor': 'teltonika'}).status_code == 422
        assert client.post('/api/v1/hardware/devices', headers=admin, json={**body, 'cameras': ['road'], 'vehicle_id': world['veh_lv']}).status_code == 409, \
            'one dashcam per vehicle'
        assert client.post('/api/v1/hardware/devices', headers=admin, json={**body, 'cameras': ['road']}).status_code == 200
        # a tracker: the body the dashboard sent before this change still works, and the rules for it are the old ones
        imei = '35' + number[2:]
        assert client.post('/api/v1/hardware/devices', headers=admin, json={'vehicle_id': world['veh_lv'], 'vendor': 'teltonika', 'model': 'FMC920', 'imei': imei}).status_code == 200
        tracker = next(d for d in client.get('/api/v1/hardware/devices', headers=admin).json() if d['imei'] == imei)
        assert tracker['kind'] == 'tracker' and tracker['cameras'] == []
        for wrong in ({'imei': 'ABC123456'}, {'vendor': 'jimi'}, {'cameras': ['road']}):
            assert client.post('/api/v1/hardware/devices', headers=admin,
                               json={'vehicle_id': world['veh_hv'], 'vendor': 'teltonika', 'model': 'FMC920', 'imei': '35' + ''.join(str(secrets.randbelow(10)) for _ in range(13)), **wrong}).status_code == 422
        assert client.post('/api/v1/hardware/devices', headers=staff(client, world['admin_b']), json={**body, 'imei': 'OTHER12345', 'cameras': ['road']}).status_code == 403


# ---- the source of the vehicle's record: tracker, else dashcam, else phone ------------------------------------------------------------
def test_a_dashcam_without_a_tracker_makes_the_vehicles_trips_and_kilometres(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, _ = dashcam(world, client, admin)
        set_odometer(world, 2000.0)
        start = datetime.now(timezone.utc) - timedelta(minutes=50)
        points, driven_m = a_drive(start, 20, 60)
        with SessionLocal() as db:
            assert store.store_positions(db, device_id, points, 'jt808') == len(points)
            assert store.store_positions(db, device_id, points, 'jt808') == 0, 'the same positions again are not kept twice'
        trip = trips_of(device_id)
        assert len(trip) == 1 and trip[0]['status'] == 'completed' and trip[0]['start_reason'] == 'ignition'
        assert abs(trip[0]['distance_km'] * 1000 - driven_m) < 60
        assert abs(odometer(world) - 2000.0 - trip[0]['distance_km']) < 1e-9, 'the kilometres go to the vehicle'
        found = client.get('/api/v1/fleet/vehicle-trips/search', headers=admin,
                           params={'start_at': (start - timedelta(hours=1)).isoformat(), 'end_at': datetime.now(timezone.utc).isoformat(), 'vehicle_id': world['veh_lv']}).json()['trips']
        assert [(t['source'], t['id']) for t in found] == [('dashcam', -trip[0]['id'])]
        route = client.get(found[0]['route_path'], headers=admin).json()
        assert route['source'] == 'dashcam' and len(route['points']) == len(points)
        cameras = client.get('/api/v1/fleet/videos/cameras', headers=admin).json()['vehicles']
        assert [(v['vehicle_id'], v['record_source'], v['online']) for v in cameras] == [(world['veh_lv'], 'dashcam', True)]
        live = {p['vehicle_id']: p for p in client.get('/api/v1/fleet/live-snapshot', headers=admin).json()['positions']}
        assert live[world['veh_lv']]['source'] == 'dashcam'


def test_beside_a_tracker_the_dashcam_gives_video_only(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        tracker_id, imei = link(world)
        camera_id, _ = dashcam(world, client, admin)
        set_odometer(world, 3000.0)
        start = datetime.now(timezone.utc) - timedelta(minutes=50)
        points, _ = a_drive(start, 20, 60)
        assert teltonika_receiver.persist(imei, points) is True
        after_tracker = odometer(world)
        # the dashcam saw the same drive, a little to the east so that its positions can be told from the tracker's
        with SessionLocal() as db:
            assert store.store_positions(db, camera_id, [{**p, 'longitude': p['longitude'] + 0.01} for p in points], 'jt808') == len(points)
        assert trips_of(camera_id) == [], 'the tracker is the source: the dashcam makes no trips'
        assert len(trips_of(tracker_id)) == 1 and odometer(world) == after_tracker, 'and adds no kilometres'
        with SessionLocal() as db:      # asked to make its trips again: still none
            from app import tracker_trips
            assert tracker_trips.rebuild(db, camera_id, start - timedelta(hours=1))['completed'] == 0
        assert trips_of(camera_id) == []
        found = client.get('/api/v1/fleet/vehicle-trips/search', headers=admin,
                           params={'start_at': (start - timedelta(hours=1)).isoformat(), 'end_at': datetime.now(timezone.utc).isoformat()}).json()['trips']
        assert [t['source'] for t in found] == ['tracker']
        live = {p['vehicle_id']: p for p in client.get('/api/v1/fleet/live-snapshot', headers=admin).json()['positions']}
        assert live[world['veh_lv']]['source'] == 'tracker' and abs(live[world['veh_lv']]['longitude'] - points[-1]['longitude']) < 1e-9, \
            'the live map shows the vehicle where its tracker is'
        cameras = client.get('/api/v1/fleet/videos/cameras', headers=admin).json()['vehicles']
        assert [(v['vehicle_id'], v['record_source'], v['cameras']) for v in cameras] == [(world['veh_lv'], 'tracker', ['road', 'cabin'])]


def test_the_phone_trip_of_a_drive_the_dashcam_recorded_adds_no_kilometres_and_stays_the_drivers(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, _ = dashcam(world, client, admin)
        set_odometer(world, 4000.0)
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            store.store_positions(db, device_id, a_drive(now - timedelta(minutes=40), 10, 50)[0], 'jt808')
        after_camera = odometer(world)
        phone = driver_login(client, world, 'lv')
        trip_id = client.post('/api/v1/mobile/trips/start', headers=phone).json()['trip_id']
        first = datetime.now(timezone.utc) - timedelta(seconds=28)
        for n in range(40):
            sample = {'sample_id': f'cam-{secrets.token_hex(5)}-{n}', 'captured_at': (first + timedelta(seconds=n * 0.75)).isoformat(),
                      'latitude': 24.7136 + n * 1.5 / 111320.0, 'longitude': 46.6753, 'accuracy_m': 5, 'speed_kmh': 7.2,
                      'acceleration_ms2': 0, 'gps_age_seconds': 0.5}
            assert client.post(f'/api/v1/mobile/trips/{trip_id}/sample', headers=phone, json=sample).status_code == 200
        done = client.post(f'/api/v1/mobile/trips/{trip_id}/finish', headers=phone)
        assert done.status_code == 200 and done.json()['distance_km'] > 0.04, done.text
        assert odometer(world) == after_camera, 'the vehicle takes its kilometres from its dashcam'
        drivers_record = client.get('/api/v1/fleet/trips/search', headers=admin,
                                    params={'start_at': (now - timedelta(hours=2)).isoformat(), 'end_at': datetime.now(timezone.utc).isoformat()}).json()['trips']
        assert [t['id'] for t in drivers_record] == [trip_id], "the driver's own record is untouched"
        vehicles_record = client.get('/api/v1/fleet/vehicle-trips/search', headers=admin,
                                     params={'start_at': (now - timedelta(hours=2)).isoformat(), 'end_at': datetime.now(timezone.utc).isoformat(), 'vehicle_id': world['veh_lv']}).json()['trips']
        assert [t['source'] for t in vehicles_record] == ['dashcam']


# ---- Video Gallery ---------------------------------------------------------------------------------------------------------------------
def test_an_event_clip_appears_under_its_vehicle_and_only_a_manager_of_the_company_plays_it(world, tmp_path):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, _ = dashcam(world, client, admin)
        happened = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=3)
        source = mp4_file(tmp_path, b'harsh braking seen by the road camera')
        with SessionLocal() as db:
            video_id = store.store_clip(db, device_id=device_id, camera='road', started_at=happened, ended_at=happened + timedelta(seconds=20),
                                        source=source, event_type='harsh_braking')
            assert video_id is not None
            assert store.store_clip(db, device_id=device_id, camera='road', started_at=happened, ended_at=happened + timedelta(seconds=20),
                                    source=source, event_type='harsh_braking') is None, 'the camera sent the same clip again'
            assert store.store_clip(db, device_id=device_id, camera='road', started_at=happened + timedelta(minutes=1), ended_at=happened + timedelta(minutes=2),
                                    source=tmp_path / 'missing.mp4') is None
            not_video = tmp_path / 'page.mp4'
            not_video.write_bytes(b'<html>not a video</html>' * 10)
            assert store.store_clip(db, device_id=device_id, camera='road', started_at=happened + timedelta(minutes=1), ended_at=happened + timedelta(minutes=2),
                                    source=not_video) is None
        period = {'start_at': (happened - timedelta(days=1)).isoformat(), 'end_at': datetime.now(timezone.utc).isoformat()}
        listed = client.get('/api/v1/fleet/videos', headers=admin, params=period).json()
        assert listed['keep_days'] == 15 and len(listed['videos']) == 1
        video = listed['videos'][0]
        assert (video['id'], video['vehicle_id'], video['camera'], video['kind'], video['event_type'], video['status'], video['seconds']) == \
            (video_id, world['veh_lv'], 'road', 'event', 'harsh_braking', 'ready', 20)
        kept_until = datetime.fromisoformat(video['delete_after']) - datetime.fromisoformat(video['received_at'])
        assert kept_until == timedelta(days=15)
        assert client.get('/api/v1/fleet/videos', headers=admin, params={**period, 'camera': 'cabin'}).json()['videos'] == []
        assert client.get('/api/v1/fleet/videos', headers=admin, params={**period, 'kind': 'requested'}).json()['videos'] == []
        assert client.get('/api/v1/fleet/videos', headers=admin, params={**period, 'vehicle_id': world['veh_hv']}).json()['videos'] == []
        played = client.get(f'/api/v1/fleet/videos/{video_id}/file', headers=admin)
        assert played.status_code == 200 and played.content == source.read_bytes()
        assert played.headers['content-type'] == 'video/mp4' and played.headers['cache-control'] == 'no-store' and played.headers['x-content-type-options'] == 'nosniff'
        seen = audits(world['company_a'], 'video.view')
        assert len(seen) == 1 and seen[0]['actor_user_id'] == world['admin_a']['id'] and seen[0]['target_id'] == str(video_id)
        assert 'cabin' not in seen[0]['detail'] and '"camera":"road"' in seen[0]['detail']
        assert client.get(f'/api/v1/fleet/videos/{video_id}/file', headers=staff(client, world['manager_a'])).status_code == 200, 'a fleet manager too'
        # the other company, a driver, and the dashboard roles that are not managers
        other = staff(client, world['admin_b'])
        assert client.get(f'/api/v1/fleet/videos/{video_id}/file', headers=other).status_code == 403
        assert client.delete(f'/api/v1/fleet/videos/{video_id}', headers=other).status_code == 403
        assert client.get('/api/v1/fleet/videos', headers=other, params=period).json()['videos'] == []
        assert client.get('/api/v1/fleet/videos/cameras', headers=other).json()['vehicles'] == []
        driver = driver_login(client, world, 'lv')
        assert client.get(f'/api/v1/fleet/videos/{video_id}/file', headers=driver).status_code == 403
        assert client.get('/api/v1/fleet/videos', headers=driver, params=period).status_code == 403
        with SessionLocal() as db:
            for role in ('representative', 'workshop_staff'):
                db.add(User(company_id=world['company_a'], role=role, full_name=f'{role} {world["suffix"]}', email=f'{role}-{world["suffix"]}@test.invalid',
                            password_hash=hash_password(PASSWORD), is_active=True))
            db.commit()
            ids = [u.id for u in db.query(User).filter(User.email.like(f'%-{world["suffix"]}@test.invalid'), User.role.in_(('representative', 'workshop_staff')))]
            world['user_ids'] += ids
        for role in ('representative', 'workshop_staff'):
            limited = staff(client, {'email': f'{role}-{world["suffix"]}@test.invalid'})
            assert client.get(f'/api/v1/fleet/videos/{video_id}/file', headers=limited).status_code == 403, role
            assert client.get('/api/v1/fleet/videos/cameras', headers=limited).status_code == 403, role
            assert client.post('/api/v1/fleet/live-video/sessions', headers=limited, json={'vehicle_id': world['veh_lv'], 'camera': 'road'}).status_code == 403, role
        # deleting: the row and the file go, and it is written down
        path = store.clip_path(next(iter(_keys(video_id))))
        assert path.is_file()
        assert client.delete(f'/api/v1/fleet/videos/{video_id}', headers=admin).json() == {'deleted': True}
        assert not path.exists() and client.get(f'/api/v1/fleet/videos/{video_id}/file', headers=admin).status_code == 404
        assert len(audits(world['company_a'], 'video.delete')) == 1


def _keys(*video_ids):
    with SessionLocal() as db:
        return [k for k in db.execute(text('SELECT storage_key FROM vehicle_videos WHERE id = ANY(:ids)'), {'ids': list(video_ids)}).scalars() if k]


def test_a_time_asked_for_waits_for_the_camera_and_becomes_a_video(world, tmp_path):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, _ = dashcam(world, client, admin)
        wanted = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=5)
        body = {'vehicle_id': world['veh_lv'], 'cameras': ['road', 'cabin'], 'start_at': wanted.isoformat(), 'seconds': 60}
        asked = client.post('/api/v1/fleet/videos/requests', headers=admin, json=body)
        assert asked.status_code == 201, asked.text
        road_id, cabin_id = asked.json()['ids']
        assert client.post('/api/v1/fleet/videos/requests', headers=admin, json=body).json()['ids'] == [road_id, cabin_id], 'asked twice: the same rows'
        asks = audits(world['company_a'], 'video.request')
        assert len(asks) == 2 and asks[0]['target_type'] == 'vehicle' and asks[0]['target_id'] == str(world['veh_lv'])
        period = {'start_at': (wanted - timedelta(hours=1)).isoformat(), 'end_at': datetime.now(timezone.utc).isoformat()}
        waiting = client.get('/api/v1/fleet/videos', headers=admin, params=period).json()['videos']
        assert sorted((v['camera'], v['kind'], v['status']) for v in waiting) == [('cabin', 'requested', 'requested'), ('road', 'requested', 'requested')]
        assert waiting[0]['requested_by_name'].startswith('admin_a')
        assert client.get(f'/api/v1/fleet/videos/{road_id}/file', headers=admin).status_code == 409, 'nothing to play yet'
        # the camera service passes the requests to the camera once, and stores what comes back
        with SessionLocal() as db:
            passed = store.waiting_requests(db, device_id)
            assert [(r['id'], r['camera'], r['started_at'], r['ended_at']) for r in passed] == \
                [(road_id, 'road', wanted, wanted + timedelta(seconds=60)), (cabin_id, 'cabin', wanted, wanted + timedelta(seconds=60))]
            assert store.waiting_requests(db, device_id) == []
            source = mp4_file(tmp_path, b'the road at the time asked for')
            assert store.store_clip(db, device_id=device_id, camera='cabin', started_at=wanted, ended_at=wanted + timedelta(seconds=60),
                                    source=source, request_id=road_id) is None, 'the answer must be for the camera that was asked'
            assert store.store_clip(db, device_id=device_id, camera='road', started_at=wanted, ended_at=wanted + timedelta(seconds=60),
                                    source=source, request_id=road_id) == road_id
            store.fail_request(db, cabin_id, 'not_recorded')
            assert store.store_clip(db, device_id=device_id, camera='cabin', started_at=wanted, ended_at=wanted + timedelta(seconds=60),
                                    source=source, request_id=cabin_id) is None, 'a request that failed is closed'
        after = {v['id']: v for v in client.get('/api/v1/fleet/videos', headers=admin, params=period).json()['videos']}
        assert (after[road_id]['status'], after[road_id]['size_bytes']) == ('ready', source.stat().st_size)
        assert (after[cabin_id]['status'], after[cabin_id]['failure']) == ('failed', 'not_recorded')
        played = client.get(f'/api/v1/fleet/videos/{road_id}/file', headers=admin)
        assert played.status_code == 200 and hashlib.sha256(played.content).hexdigest() == hashlib.sha256(source.read_bytes()).hexdigest()
        # what is refused
        for wrong in ({'seconds': 600}, {'cameras': ['rear']}, {'start_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()},
                      {'start_at': (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()}):
            assert client.post('/api/v1/fleet/videos/requests', headers=admin, json={**body, **wrong}).status_code == 422, wrong
        assert client.post('/api/v1/fleet/videos/requests', headers=admin, json={**body, 'vehicle_id': world['veh_hv']}).status_code == 409, 'no camera on that vehicle'
        assert client.post('/api/v1/fleet/videos/requests', headers=staff(client, world['admin_b']), json=body).status_code == 403


def test_videos_are_deleted_after_15_days_and_unanswered_requests_fail_after_a_day(world, tmp_path):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, _ = dashcam(world, client, admin)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        with SessionLocal() as db:
            old = store.store_clip(db, device_id=device_id, camera='road', started_at=now - timedelta(days=16), ended_at=now - timedelta(days=16) + timedelta(seconds=20),
                                   source=mp4_file(tmp_path), now=now - timedelta(days=15, minutes=1))
            fresh = store.store_clip(db, device_id=device_id, camera='road', started_at=now - timedelta(days=14, hours=23), ended_at=now - timedelta(days=14, hours=22),
                                     source=mp4_file(tmp_path), now=now - timedelta(days=14, hours=23))
        asked = client.post('/api/v1/fleet/videos/requests', headers=admin, json={'vehicle_id': world['veh_lv'], 'cameras': ['road'],
                                                                                 'start_at': (now - timedelta(hours=30)).isoformat(), 'seconds': 30}).json()['ids'][0]
        old_path, fresh_path = (store.clip_path(k) for k in _keys(old, fresh))
        stray = store.video_dir() / 'clips' / 'zz' / ('zz' + secrets.token_hex(19) + '.mp4')
        stray.parent.mkdir(parents=True, exist_ok=True)
        stray.write_bytes(b'left by a crash')
        os.utime(stray, (now.timestamp() - 7200, now.timestamp() - 7200))
        with SessionLocal() as db:
            assert store.housekeeping(db, now) == {'deleted': 1, 'unanswered': 0, 'dropped': 0, 'live_ended': 0, 'orphans': 1}
        assert not old_path.exists() and fresh_path.is_file() and not stray.exists()
        with SessionLocal() as db:
            assert db.execute(text('SELECT id FROM vehicle_videos WHERE id = ANY(:ids) ORDER BY id'), {'ids': [old, fresh, asked]}).scalars().all() == [fresh, asked]
            purge = db.execute(text("SELECT detail FROM security_audit WHERE action = 'retention.video_purge' ORDER BY id DESC LIMIT 1")).scalar()
            assert '"deleted":1' in purge and '"keep_days":15' in purge
            # a day later the camera has still not answered: the request fails; 15 days after it was made it leaves the list
            next_day = store.housekeeping(db, now + timedelta(hours=24, minutes=1))
            assert next_day['unanswered'] == 1 and next_day['deleted'] == 1, 'and the second clip reached its 15 days'
            assert db.execute(text('SELECT status, failure FROM vehicle_videos WHERE id = :id'), {'id': asked}).one() == ('failed', 'no_answer')
            assert store.housekeeping(db, now + timedelta(days=15, minutes=1))['dropped'] == 1
            assert db.execute(text('SELECT count(*) FROM vehicle_videos WHERE vehicle_id = :v'), {'v': world['veh_lv']}).scalar() == 0
        assert not fresh_path.exists()


def test_videos_go_with_their_vehicle(world, tmp_path):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, _ = dashcam(world, client, admin, vehicle_key='veh_spare')
        now = datetime.now(timezone.utc).replace(microsecond=0)
        with SessionLocal() as db:
            video_id = store.store_clip(db, device_id=device_id, camera='cabin', started_at=now - timedelta(hours=2), ended_at=now - timedelta(hours=2) + timedelta(seconds=15),
                                        source=mp4_file(tmp_path))
            db.execute(text('DELETE FROM telematics_devices WHERE id = :d'), {'d': device_id})
            db.commit()
            assert db.execute(text('SELECT device_id FROM vehicle_videos WHERE id = :id'), {'id': video_id}).one() == (None,), 'a removed camera leaves its videos with the vehicle'
            db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id = :v'), {'v': world['veh_spare']})
            db.execute(text('DELETE FROM odometer_readings WHERE vehicle_id = :v'), {'v': world['veh_spare']})
            db.execute(text('DELETE FROM vehicles WHERE id = :v'), {'v': world['veh_spare']})
            db.commit()
            assert db.execute(text('SELECT count(*) FROM vehicle_videos WHERE id = :id'), {'id': video_id}).scalar() == 0


# ---- Live Video ------------------------------------------------------------------------------------------------------------------------
def test_live_video_starts_is_passed_on_from_the_growing_file_and_stops(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, _ = dashcam(world, client, admin)
        started = client.post('/api/v1/fleet/live-video/sessions', headers=admin, json={'vehicle_id': world['veh_lv'], 'camera': 'cabin'})
        assert started.status_code == 201, started.text
        session = started.json()
        assert session['status'] == 'requested' and session['stream_path'] is None and session['answer_seconds'] == 60
        assert client.get(f"/api/v1/fleet/live-video/sessions/{session['id']}/stream", headers=admin).status_code == 409, 'the camera is not sending yet'
        again = client.post('/api/v1/fleet/live-video/sessions', headers=staff(client, world['manager_a']), json={'vehicle_id': world['veh_lv'], 'camera': 'cabin'})
        assert again.json()['id'] == session['id'], 'a second person joins the same picture'
        # the camera service: sees the request, writes the picture, says it started
        opening = box(b'ftyp', b'iso5') + box(b'moov', b'm' * 50)
        fragments = [box(b'moof', bytes([n]) * 16) + box(b'mdat', bytes([n]) * 200) for n in range(1, 5)]
        with SessionLocal() as db:
            wanted = store.live_requests(db, device_id)
            assert [(w['id'], w['camera']) for w in wanted] == [(session['id'], 'cabin')] and store.live_wanted(db, device_id) == {session['id']}
            path = wanted[0]['path']
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(opening + fragments[0] + fragments[1] + fragments[2][:30])
            assert store.live_started(db, session['id'], 'avc1.64001f') is True
        state = client.get(f"/api/v1/fleet/live-video/sessions/{session['id']}", headers=admin).json()
        assert state['status'] == 'live' and state['codecs'] == 'avc1.64001f' and 295 <= state['seconds_left'] <= 300
        assert state['stream_path'] == f"/api/v1/fleet/live-video/sessions/{session['id']}/stream"
        # the reader: the opening part, the newest whole fragment, then each new whole fragment as it is written
        polls = {'n': 0}

        def camera_keeps_writing(_seconds):
            polls['n'] += 1
            with path.open('ab') as file:
                if polls['n'] == 1:
                    file.write(fragments[2][30:])
                elif polls['n'] == 2:
                    file.write(fragments[3])

        got = list(vehicle_videos.live_chunks(path, lambda: polls['n'] < 3, check=0, sleep=camera_keeps_writing))
        assert got[0] == opening, 'first what describes the video'
        assert b''.join(got[1:]) == fragments[1] + fragments[2] + fragments[3], 'then from the newest whole fragment on, nothing twice, nothing missing'
        assert all(rules.whole_boxes(part) and sum(size for _, _, size in rules.whole_boxes(part)) == len(part) for part in got), 'only whole boxes are passed on'
        late = list(vehicle_videos.live_chunks(path, lambda: False, check=0, sleep=lambda _s: None))
        assert late == [opening, fragments[3]], 'a viewer who joins later starts at the newest fragment' 
        # and through the route, for the company's managers only
        assert client.get(state['stream_path'], headers=staff(client, world['admin_b'])).status_code == 403
        assert client.get(f"/api/v1/fleet/live-video/sessions/{session['id']}", headers=staff(client, world['admin_b'])).status_code == 403
        stopped = client.post(f"/api/v1/fleet/live-video/sessions/{session['id']}/stop", headers=admin)
        assert stopped.json() == {'stopped': True} and not path.exists(), 'the live picture is not kept'
        ended = client.get(f"/api/v1/fleet/live-video/sessions/{session['id']}", headers=admin).json()
        assert (ended['status'], ended['end_reason'], ended['stream_path']) == ('ended', 'stopped', None)
        assert client.post(f"/api/v1/fleet/live-video/sessions/{session['id']}/stop", headers=admin).json() == {'stopped': False}
        with SessionLocal() as db:
            assert store.live_wanted(db, device_id) == set()
        starts = audits(world['company_a'], 'live_video.start')
        assert [(a['actor_user_id'], '"joined":true' in a['detail']) for a in starts] == [(world['admin_a']['id'], False), (world['manager_a']['id'], True)]
        assert len(audits(world['company_a'], 'live_video.stop')) == 1


def test_live_video_is_refused_in_privacy_mode_and_ends_when_no_camera_answers_or_nobody_watches(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        device_id, _ = dashcam(world, client, admin, cameras=('road',))
        assert client.post('/api/v1/fleet/live-video/sessions', headers=admin, json={'vehicle_id': world['veh_lv'], 'camera': 'cabin'}).status_code == 409, 'no cabin camera'
        assert client.post('/api/v1/fleet/live-video/sessions', headers=admin, json={'vehicle_id': world['veh_hv'], 'camera': 'road'}).status_code == 409, 'no camera at all'
        assert client.post('/api/v1/fleet/live-video/sessions', headers=admin, json={'vehicle_id': world['veh_lv'], 'camera': 'rear'}).status_code == 422
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            db.execute(text('''INSERT INTO mobile_privacy_audit (event_id, company_id, driver_id, vehicle_id, privacy_enabled, selected_at)
                               VALUES (:e, :c, :d, :v, TRUE, :t)'''), {'e': 'privacy-' + world['suffix'], 'c': world['company_a'], 'd': world['lv']['id'], 'v': world['veh_lv'], 't': now})
            db.commit()
        refused = client.post('/api/v1/fleet/live-video/sessions', headers=admin, json={'vehicle_id': world['veh_lv'], 'camera': 'road'})
        assert refused.status_code == 409 and 'Privacy Mode' in refused.json()['detail']
        assert client.get('/api/v1/fleet/videos/cameras', headers=admin).json()['vehicles'][0]['privacy'] is True
        with SessionLocal() as db:
            db.execute(text('DELETE FROM mobile_privacy_audit WHERE event_id = :e'), {'e': 'privacy-' + world['suffix']})
            db.commit()
        first = client.post('/api/v1/fleet/live-video/sessions', headers=admin, json={'vehicle_id': world['veh_lv'], 'camera': 'road'}).json()
        with SessionLocal() as db:
            assert store.end_stale_live(db, now + timedelta(seconds=20)) == 0
            db.execute(text('UPDATE live_video_sessions SET last_watched_at = :t WHERE id = :id'), {'t': now + timedelta(seconds=70), 'id': first['id']})
            db.commit()
            assert store.end_stale_live(db, now + timedelta(seconds=75)) == 1
            assert db.execute(text('SELECT status, end_reason FROM live_video_sessions WHERE id = :id'), {'id': first['id']}).one() == ('ended', 'no_answer')
        second = client.post('/api/v1/fleet/live-video/sessions', headers=admin, json={'vehicle_id': world['veh_lv'], 'camera': 'road'}).json()
        assert second['id'] != first['id']
        with SessionLocal() as db:
            assert store.live_started(db, second['id'], 'avc1.42e01e') is True
            assert store.live_started(db, first['id'], 'avc1.42e01e') is False, 'an ended session does not come back'
            assert store.end_stale_live(db, datetime.now(timezone.utc) + timedelta(seconds=40)) == 1, 'the page was closed'
            assert db.execute(text('SELECT end_reason FROM live_video_sessions WHERE id = :id'), {'id': second['id']}).scalar() == 'not_watched'


@pytest.mark.parametrize('sql', [
    "UPDATE telematics_devices SET kind = 'camera' WHERE id = :d",
    "UPDATE telematics_devices SET cameras = 'rear' WHERE id = :d",
    "INSERT INTO vehicle_videos (company_id, vehicle_id, device_id, camera, kind, started_at, ended_at, status) SELECT company_id, vehicle_id, id, 'rear', 'event', now() - interval '1 minute', now(), 'requested' FROM telematics_devices WHERE id = :d",
    "INSERT INTO vehicle_videos (company_id, vehicle_id, device_id, camera, kind, started_at, ended_at, status) SELECT company_id, vehicle_id, id, 'road', 'event', now(), now() - interval '1 minute', 'requested' FROM telematics_devices WHERE id = :d",
    "INSERT INTO vehicle_videos (company_id, vehicle_id, device_id, camera, kind, started_at, ended_at, status) SELECT company_id, vehicle_id, id, 'road', 'event', now() - interval '1 minute', now(), 'ready' FROM telematics_devices WHERE id = :d",
    "INSERT INTO live_video_sessions (company_id, vehicle_id, device_id, camera, stream_key, end_reason) SELECT company_id, vehicle_id, id, 'road', 'k' || id, 'bored' FROM telematics_devices WHERE id = :d",
])
def test_the_database_refuses_wrong_rows(world, sql):
    from sqlalchemy.exc import IntegrityError
    with TestClient(app) as client:
        device_id, _ = dashcam(world, client, staff(client, world['admin_a']))
    with SessionLocal() as db:
        with pytest.raises(IntegrityError):
            db.execute(text(sql), {'d': device_id})
