"""Live checks of the driver photo and the vehicle photo on a real PostgreSQL database: adding, replacing, showing and removing a picture,
who may do each (and who may not), company separation (another company's record is "not found"), every refusal leaving the stored
picture untouched, what reaches the audit trail (the size, never the picture), and the picture going away with its driver or vehicle.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_photos_postgres.py

Skipped when the variable is not set.
"""
import base64
import io
import os
import secrets
import struct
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
from PIL import Image  # noqa: E402
from sqlalchemy import text  # noqa: E402
from app import migrate  # noqa: E402
assert migrate.main(['upgrade']) == 0, 'migrations failed on the test database'
from app.main import app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, User, Vehicle  # noqa: E402

PASSWORD = 'PhotoTestPassword2026'


def picture(size=(640, 480), fmt='JPEG', color=(200, 30, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new('RGB', size, color).save(buffer, format=fmt)
    return buffer.getvalue()


JPEG = picture()
JPEG_2 = picture((800, 600), 'JPEG', (20, 160, 60))
PNG = picture((320, 200), 'PNG', (10, 120, 200))


def padded(data: bytes, total: int) -> bytes:
    """A JPEG made `total` bytes long with comment segments in front of the picture (still a valid JPEG)."""
    missing, comments = total - len(data), b''
    while missing > 0:
        body = min(missing - 4, 65_533)
        if 0 < missing - (body + 4) < 4:
            body -= 4
        comments += b'\xff\xfe' + struct.pack('>H', body + 2) + b'\x00' * body
        missing -= body + 4
    return data[:2] + comments + data[2:]


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


@pytest.fixture
def world():
    """Company A: a company administrator, a fleet manager, a representative, workshop staff, a driver (with a phone login) and a
    vehicle. Company B: a company administrator, a fleet manager, a driver and a vehicle. Plus a super administrator."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': [], 'driver_ids': [], 'vehicle_ids': []}
    with SessionLocal() as db:
        company_a, company_b = Company(name='Photo A ' + suffix), Company(name='Photo B ' + suffix)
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

        person(company_a, 'company_admin', 'admin_a')
        person(company_a, 'fleet_manager', 'manager_a')
        person(company_a, 'representative', 'rep_a')
        person(company_a, 'workshop_staff', 'shop_a')
        person(company_b, 'fleet_manager', 'manager_b')
        person(company_b, 'company_admin', 'admin_b')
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
            out[tag] = {'id': row.id, 'iqama': iqama, 'user_id': user.id}

        driver(company_a, 'd_a')
        driver(company_b, 'd_b')

        def vehicle(company, tag):
            row = Vehicle(company_id=company.id, plate_number=f'PHO-{tag}-{suffix}', make_model='Test car')
            db.add(row)
            db.flush()
            out['vehicle_ids'].append(row.id)
            out['v_' + tag] = row.id

        vehicle(company_a, 'a')
        vehicle(company_b, 'b')
        db.commit()
    yield out
    with SessionLocal() as db:
        db.execute(text('DELETE FROM driver_photos WHERE driver_id = ANY(:d)'), {'d': out['driver_ids']})
        db.execute(text('DELETE FROM vehicle_photos WHERE vehicle_id = ANY(:v)'), {'v': out['vehicle_ids']})
        db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id = ANY(:v)'), {'v': out['vehicle_ids']})
        db.execute(text('DELETE FROM vehicles WHERE id = ANY(:v)'), {'v': out['vehicle_ids']})
        for driver_id in out['driver_ids']:
            db.execute(text('DELETE FROM driver_accounts WHERE driver_id=:d'), {'d': driver_id})
            db.execute(text('DELETE FROM driver_metadata WHERE driver_id=:d'), {'d': driver_id})
        for user_id in out['user_ids']:
            session = db.get(DriverDeviceSession, user_id)
            if session:
                db.delete(session)
        db.flush()
        for user_id in out['user_ids']:
            user = db.get(User, user_id)
            if user:
                db.delete(user)
        db.flush()
        for driver_id in out['driver_ids']:
            row = db.get(Driver, driver_id)
            if row:
                db.delete(row)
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
                        json={'iqama': world[tag]['iqama'], 'password': PASSWORD, 'device_id': f'photo-test-phone-{tag}-{world["suffix"]}-2026'})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def put(client, kind, owner_id, data, headers, mime='image/jpeg'):
    return client.put(f'/api/v1/{kind}/{owner_id}/photo', json={'mime_type': mime, 'data_base64': b64(data)}, headers=headers)


def count(sql, **params):
    with SessionLocal() as db:
        return db.execute(text(sql), params).scalar_one()


KINDS = [
    pytest.param('drivers', 'd_a', 'driver_photos', 'driver_id', 'admin_a', id='driver'),
    pytest.param('vehicles', 'v_a', 'vehicle_photos', 'vehicle_id', 'admin_a', id='vehicle'),
]


def owner_id(world, key):
    return world[key]['id'] if isinstance(world[key], dict) else world[key]


# ---- the whole life of a photo ---------------------------------------------------------------------------------------

@pytest.mark.parametrize('kind, key, table, column, who', KINDS)
def test_a_photo_is_added_shown_replaced_and_removed(world, kind, key, table, column, who):
    owner = owner_id(world, key)
    with TestClient(app) as client:
        headers = staff(client, world[who])
        base = f'/api/v1/{kind}/{owner}/photo'
        assert client.get(base + '/info', headers=headers).json() == {'has_photo': False}
        missing = client.get(base, headers=headers)
        assert missing.status_code == 404 and missing.json()['detail'] == 'No photo'

        added = put(client, kind, owner, JPEG, headers)
        assert added.status_code == 200, added.text
        assert added.json()['has_photo'] is True and added.json()['width'] == 640 and added.json()['height'] == 480
        assert added.json()['size_bytes'] == len(JPEG) and added.json()['mime_type'] == 'image/jpeg'
        shown = client.get(base, headers=headers)
        assert shown.status_code == 200 and shown.content == JPEG, 'the picture comes back exactly as it was sent'
        assert shown.headers['content-type'] == 'image/jpeg'
        assert shown.headers['cache-control'] == 'private, no-store' and shown.headers['x-content-type-options'] == 'nosniff'
        assert shown.headers['content-disposition'] == f'inline; filename="{kind[:-1]}-{owner}.jpg"'
        info = client.get(base + '/info', headers=headers).json()
        assert info['has_photo'] is True and info['size_bytes'] == len(JPEG) and 'data' not in info

        replaced = put(client, kind, owner, PNG, headers, 'image/png')
        assert replaced.status_code == 200 and (replaced.json()['width'], replaced.json()['height']) == (320, 200)
        assert client.get(base, headers=headers).content == PNG
        assert client.get(base, headers=headers).headers['content-type'] == 'image/png'
        assert count(f'SELECT count(*) FROM {table} WHERE {column} = :o', o=owner) == 1, 'one picture each: it is replaced, not added'
        assert count(f'SELECT updated_by FROM {table} WHERE {column} = :o', o=owner) == world[who]['id']

        gone = client.delete(base, headers=headers)
        assert gone.status_code == 200 and gone.json() == {'has_photo': False}
        assert client.get(base + '/info', headers=headers).json() == {'has_photo': False}
        assert client.get(base, headers=headers).status_code == 404
        assert client.delete(base, headers=headers).json() == {'has_photo': False}, 'removing twice is not an error'
        assert count(f'SELECT count(*) FROM {table} WHERE {column} = :o', o=owner) == 0


# ---- who may do what -------------------------------------------------------------------------------------------------

def test_who_may_see_and_change_a_driver_photo(world):
    owner = world['d_a']['id']
    with TestClient(app) as client:
        assert put(client, 'drivers', owner, JPEG, staff(client, world['admin_a'])).status_code == 200
        for tag, can in (('admin_a', True), ('manager_a', True), ('super', True), ('rep_a', False), ('shop_a', False)):
            headers = staff(client, world[tag])
            assert client.get(f'/api/v1/drivers/{owner}/photo', headers=headers).status_code == (200 if can else 403), tag
            assert client.get(f'/api/v1/drivers/{owner}/photo/info', headers=headers).status_code == (200 if can else 403), tag
            changed = put(client, 'drivers', owner, JPEG_2, headers)
            assert changed.status_code == (200 if can else 403), tag
            if not can:
                assert client.delete(f'/api/v1/drivers/{owner}/photo', headers=headers).status_code == 403, tag
        phone = driver_login(client, world, 'd_a')
        assert client.get(f'/api/v1/drivers/{owner}/photo', headers=phone).status_code == 403, 'a driver cannot read it, not even their own'
        assert put(client, 'drivers', owner, JPEG, phone).status_code == 403
        assert client.delete(f'/api/v1/drivers/{owner}/photo', headers=phone).status_code == 403
        assert client.get(f'/api/v1/drivers/{owner}/photo').status_code == 401, 'no login, no picture'


def test_who_may_see_and_change_a_vehicle_photo(world):
    owner = world['v_a']
    with TestClient(app) as client:
        assert put(client, 'vehicles', owner, JPEG, staff(client, world['admin_a'])).status_code == 200
        can_see = ('admin_a', 'manager_a', 'rep_a', 'shop_a', 'super')
        can_change = ('admin_a', 'super')
        for tag in ('admin_a', 'manager_a', 'rep_a', 'shop_a', 'super'):
            headers = staff(client, world[tag])
            assert client.get(f'/api/v1/vehicles/{owner}/photo', headers=headers).status_code == (200 if tag in can_see else 403), tag
            assert put(client, 'vehicles', owner, JPEG_2, headers).status_code == (200 if tag in can_change else 403), tag
            if tag not in can_change:
                assert client.delete(f'/api/v1/vehicles/{owner}/photo', headers=headers).status_code == 403, tag
        phone = driver_login(client, world, 'd_a')
        assert client.get(f'/api/v1/vehicles/{owner}/photo', headers=phone).status_code == 403
        assert put(client, 'vehicles', owner, JPEG, phone).status_code == 403
        assert client.get(f'/api/v1/vehicles/{owner}/photo').status_code == 401


# ---- company separation ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize('kind, key, other_key, mine_tag, intruder_tag', [
    ('drivers', 'd_a', 'd_b', 'manager_a', 'manager_b'),
    ('vehicles', 'v_a', 'v_b', 'admin_a', 'admin_b'),
])
def test_another_companys_record_is_not_found_and_gives_no_hint(world, kind, key, other_key, mine_tag, intruder_tag):
    """The intruder is allowed to do everything with the photos of their OWN company, so every refusal here is about the company."""
    mine, theirs = owner_id(world, key), owner_id(world, other_key)
    nobody = 2_000_000_000
    with TestClient(app) as client:
        a, intruder, sup = staff(client, world[mine_tag]), staff(client, world[intruder_tag]), staff(client, world['super'])
        assert put(client, kind, mine, JPEG, a).status_code == 200
        for suffix in ('', '/info'):
            across = client.get(f'/api/v1/{kind}/{mine}/photo{suffix}', headers=intruder)
            missing = client.get(f'/api/v1/{kind}/{nobody}/photo{suffix}', headers=intruder)
            assert across.status_code == missing.status_code == 404, (kind, suffix)
            assert across.json()['detail'] == missing.json()['detail'], 'the same words for "not yours" and "does not exist"'
        across_put = put(client, kind, mine, JPEG_2, intruder)
        missing_put = put(client, kind, nobody, JPEG_2, intruder)
        assert across_put.status_code == missing_put.status_code == 404 and across_put.json() == missing_put.json()
        across_delete = client.delete(f'/api/v1/{kind}/{mine}/photo', headers=intruder)
        missing_delete = client.delete(f'/api/v1/{kind}/{nobody}/photo', headers=intruder)
        assert across_delete.status_code == missing_delete.status_code == 404 and across_delete.json() == missing_delete.json()
        assert client.get(f'/api/v1/{kind}/{mine}/photo', headers=a).content == JPEG, 'company A still has exactly its picture'
        # the intruder works fine inside their own company, and a super administrator reaches both
        assert put(client, kind, theirs, JPEG_2, intruder).status_code == 200
        assert client.get(f'/api/v1/{kind}/{theirs}/photo', headers=a).status_code == 404, 'and company A cannot see theirs'
        assert client.get(f'/api/v1/{kind}/{theirs}/photo', headers=sup).content == JPEG_2
        assert client.get(f'/api/v1/{kind}/{mine}/photo', headers=sup).content == JPEG


def test_a_driver_who_moves_to_another_company_leaves_no_photo_behind(world):
    owner = world['d_a']['id']
    with TestClient(app) as client:
        a, b = staff(client, world['manager_a']), staff(client, world['manager_b'])
        assert put(client, 'drivers', owner, JPEG, a).status_code == 200
        with SessionLocal() as db:
            db.execute(text('UPDATE drivers SET company_id = :c WHERE id = :d'), {'c': world['company_b'], 'd': owner})
            db.commit()
        assert client.get(f'/api/v1/drivers/{owner}/photo', headers=a).status_code == 404, 'the old company can no longer see it'
        assert client.get(f'/api/v1/drivers/{owner}/photo', headers=b).status_code == 200, 'the photo belongs to the driver, in whichever company'


# ---- every refusal leaves the stored picture as it was ---------------------------------------------------------------

@pytest.mark.parametrize('kind, key, table, column, who', KINDS)
def test_a_refused_picture_changes_nothing_and_says_why(world, kind, key, table, column, who):
    owner = owner_id(world, key)
    huge_canvas = bytearray(picture((64, 64), 'PNG'))
    huge_canvas[16:24] = struct.pack('>II', 20_000, 20_000)
    refusals = [
        (b'GIF89a' + b'\x00' * 40, 'image/jpeg', 'does not look like a JPEG'),
        (PNG, 'image/jpeg', 'does not look like a JPEG'),
        (JPEG, 'image/png', 'does not look like a PNG'),
        (JPEG, 'image/gif', 'JPEG or PNG'),
        (b'%PDF-1.7\n%%EOF\n', 'application/pdf', 'JPEG or PNG'),
        (picture((20, 200)), 'image/jpeg', 'at least 32 pixels'),
        (bytes(huge_canvas), 'image/png', 'at most 4096 pixels'),
        (padded(JPEG, 600_001), 'image/jpeg', '600 KB'),
    ]
    with TestClient(app) as client:
        headers = staff(client, world[who])
        assert put(client, kind, owner, JPEG, headers).status_code == 200
        for data, mime, words in refusals:
            reply = put(client, kind, owner, data, headers, mime)
            assert reply.status_code == 422 and words in reply.json()['detail'], (mime, words, reply.text[:200])
        broken = client.put(f'/api/v1/{kind}/{owner}/photo', json={'mime_type': 'image/jpeg', 'data_base64': '!!not base64!!'}, headers=headers)
        assert broken.status_code == 422 and 'could not be read' in broken.json()['detail']
        assert client.put(f'/api/v1/{kind}/{owner}/photo', json={'mime_type': 'image/jpeg'}, headers=headers).status_code == 422
        too_long = client.put(f'/api/v1/{kind}/{owner}/photo', json={'mime_type': 'image/jpeg', 'data_base64': 'A' * 900_000}, headers=headers)
        assert too_long.status_code == 422
        assert client.get(f'/api/v1/{kind}/{owner}/photo', headers=headers).content == JPEG, 'the picture stored before is untouched'
        assert count(f'SELECT count(*) FROM {table} WHERE {column} = :o', o=owner) == 1
        # the biggest picture that is allowed is accepted
        assert put(client, kind, owner, padded(JPEG, 600_000), headers).status_code == 200


def test_a_photo_for_a_driver_or_vehicle_that_does_not_exist_is_not_found(world):
    with TestClient(app) as client:
        headers = staff(client, world['super'])
        for kind in ('drivers', 'vehicles'):
            assert put(client, kind, 2_000_000_000, JPEG, headers).status_code == 404
            assert client.get(f'/api/v1/{kind}/abc/photo', headers=headers).status_code == 422, 'not even a number'
            assert client.get(f'/api/v1/{kind}/2000000000/photo/info', headers=headers).status_code == 404
            assert client.delete(f'/api/v1/{kind}/2000000000/photo', headers=headers).status_code == 404


# ---- the picture stays in its own place ------------------------------------------------------------------------------

def test_a_photo_is_never_part_of_a_list_or_of_the_record(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        assert put(client, 'drivers', world['d_a']['id'], JPEG, admin).status_code == 200
        assert put(client, 'vehicles', world['v_a'], JPEG, admin).status_code == 200
        for path in ('/api/v1/drivers', '/api/v1/vehicles'):
            reply = client.get(path, headers=admin)
            assert reply.status_code == 200
            assert 'photo' not in reply.text.lower() and b64(JPEG)[:80] not in reply.text, path


def test_the_photo_goes_with_its_driver_or_vehicle(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        assert put(client, 'drivers', world['d_a']['id'], JPEG, admin).status_code == 200
        assert put(client, 'vehicles', world['v_a'], JPEG, admin).status_code == 200
    with SessionLocal() as db:
        db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id = :v'), {'v': world['v_a']})
        db.execute(text('DELETE FROM vehicles WHERE id = :v'), {'v': world['v_a']})
        db.execute(text('DELETE FROM driver_accounts WHERE driver_id = :d'), {'d': world['d_a']['id']})
        db.execute(text('DELETE FROM driver_metadata WHERE driver_id = :d'), {'d': world['d_a']['id']})
        db.execute(text('DELETE FROM drivers WHERE id = :d'), {'d': world['d_a']['id']})
        db.commit()
    assert count('SELECT count(*) FROM vehicle_photos WHERE vehicle_id = :v', v=world['v_a']) == 0
    assert count('SELECT count(*) FROM driver_photos WHERE driver_id = :d', d=world['d_a']['id']) == 0


# ---- the audit trail -------------------------------------------------------------------------------------------------

def test_the_audit_trail_has_who_and_how_big_but_never_the_picture(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        admin = staff(client, world['admin_a'])
        driver_id, vehicle_id = world['d_a']['id'], world['v_a']
        assert put(client, 'drivers', driver_id, JPEG, manager).status_code == 200
        assert put(client, 'drivers', driver_id, JPEG_2, manager).status_code == 200
        assert client.delete(f'/api/v1/drivers/{driver_id}/photo', headers=manager).status_code == 200
        assert client.delete(f'/api/v1/drivers/{driver_id}/photo', headers=manager).status_code == 200  # nothing left: nothing to record
        assert put(client, 'vehicles', vehicle_id, PNG, admin, 'image/png').status_code == 200
        assert client.delete(f'/api/v1/vehicles/{vehicle_id}/photo', headers=admin).status_code == 200
        with SessionLocal() as db:
            rows = db.execute(text("SELECT action, actor_user_id, company_id, target_type, detail FROM security_audit "
                                   "WHERE action LIKE '%.photo_%' AND ((target_type='driver' AND target_id=:d) OR (target_type='vehicle' AND target_id=:v)) "
                                   "ORDER BY id"), {'d': str(driver_id), 'v': str(vehicle_id)}).mappings().all()
            everything = db.execute(text("SELECT coalesce(string_agg(coalesce(detail, ''), ' '), '') FROM security_audit")).scalar_one()
        assert [r['action'] for r in rows] == ['driver.photo_set', 'driver.photo_set', 'driver.photo_remove', 'vehicle.photo_set', 'vehicle.photo_remove']
        assert all(r['company_id'] == world['company_a'] for r in rows)
        assert rows[0]['actor_user_id'] == world['manager_a']['id'] and rows[3]['actor_user_id'] == world['admin_a']['id']
        assert '"replaced":false' in rows[0]['detail'] and '"replaced":true' in rows[1]['detail']
        assert f'"size_bytes":{len(JPEG)}' in rows[0]['detail'] and '"width":640' in rows[0]['detail'] and '"height":480' in rows[0]['detail']
        assert f'"size_bytes":{len(PNG)}' in rows[3]['detail']
        assert b64(JPEG)[:60] not in everything and b64(PNG)[:60] not in everything and 'JFIF' not in everything
