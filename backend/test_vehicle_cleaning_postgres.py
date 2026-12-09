"""Live checks of the driver's cleaning photos on a real PostgreSQL database, with photos taken earlier and sent late (no internet).
Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_vehicle_cleaning_postgres.py

Skipped when the variable is not set."""
import base64
import io
import os
from datetime import datetime, timedelta, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import fleet_documents_logic as rules  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

PHOTO = '/api/v1/mobile/cleaning/photo'
TODAY = '/api/v1/mobile/cleaning/today'


@pytest.fixture
def world(class_world):
    def clean():
        with SessionLocal() as db:
            db.execute(text('DELETE FROM vehicle_cleaning WHERE company_id = ANY(:c)'), {'c': [class_world['company_a'], class_world['company_b']]})
            db.commit()
    clean()
    yield class_world
    clean()


def picture(shade=120) -> str:
    buffer = io.BytesIO()
    Image.new('RGB', (320, 240), (shade, 160, 200)).save(buffer, format='JPEG')
    return base64.b64encode(buffer.getvalue()).decode()


def send(client, headers, taken_at=None, shade=120):
    body = {'mime_type': 'image/jpeg', 'data_base64': picture(shade)}
    if taken_at is not None:
        body['taken_at'] = taken_at.isoformat()
    return client.post(PHOTO, json=body, headers=headers)


def lines(world):
    with SessionLocal() as db:
        return [(row.day, row.photo_count) for row in db.execute(
            text('SELECT day, photo_count FROM vehicle_cleaning WHERE driver_id = :d ORDER BY day'), {'d': world['lv']['id']})]


def test_a_photo_with_no_moment_counts_for_today_as_before(world):
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        assert client.get(TODAY, headers=lv).json()['done'] is False
        reply = send(client, lv)
        assert reply.status_code == 201 and reply.json()['done'] is True and reply.json()['photos'] == 1, reply.text
    assert lines(world) == [(rules.riyadh_day(datetime.now(timezone.utc)), 1)]


def test_photos_taken_yesterday_with_no_internet_count_for_yesterday(world):
    now = datetime.now(timezone.utc)
    today = rules.riyadh_day(now)
    # noon in Riyadh yesterday
    taken = datetime.combine(today - timedelta(days=1), datetime.min.time(), tzinfo=rules.RIYADH) + timedelta(hours=12)
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        first = send(client, lv, taken)
        assert first.status_code == 201, first.text
        assert first.json()['done'] is False and first.json()['photos'] == 0, 'today is still open: the photo was for yesterday'
        assert send(client, lv, taken + timedelta(seconds=40), shade=30).status_code == 201
        assert lines(world) == [(today - timedelta(days=1), 2)]

        # the phone never heard the answer and sends the first photo again: it is not stored twice
        again = send(client, lv, taken)
        assert again.status_code == 201 and lines(world) == [(today - timedelta(days=1), 2)]

        # today's own photos are a line of their own
        assert send(client, lv, now - timedelta(minutes=1)).json()['done'] is True
        assert lines(world) == [(today - timedelta(days=1), 2), (today, 1)]

        # the manager sees both days, and the late photos are kept 72 hours from when they were taken
        listed = client.get('/api/v1/fleet/cleaning?days=7', headers=staff(client, world['manager_a']))
        assert listed.status_code == 200, listed.text
        mine = {row['day']: row for row in listed.json()['lines'] if row['driver_id'] == world['lv']['id']}
        assert len(mine[(today - timedelta(days=1)).isoformat()]['photo_ids']) == 2 and len(mine[today.isoformat()]['photo_ids']) == 1
    with SessionLocal() as db:
        stamps = db.execute(text('''SELECT p.created_at FROM vehicle_cleaning_photos p JOIN vehicle_cleaning c ON c.id = p.cleaning_id
                                    WHERE c.driver_id = :d AND c.day = :day ORDER BY p.created_at'''),
                            {'d': world['lv']['id'], 'day': today - timedelta(days=1)}).scalars().all()
    assert stamps == [taken, taken + timedelta(seconds=40)]


def test_a_moment_that_cannot_be_believed_counts_as_now_and_the_limit_of_four_is_for_each_day(world):
    now = datetime.now(timezone.utc)
    today = rules.riyadh_day(now)
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        assert send(client, lv, now + timedelta(days=2)).status_code == 201          # the future
        assert send(client, lv, now - timedelta(days=10), shade=30).status_code == 201  # older than photos are kept
        assert lines(world) == [(today, 2)]
        assert client.post(PHOTO, json={'mime_type': 'image/jpeg', 'data_base64': picture(), 'taken_at': 'not a time'}, headers=lv).status_code == 422
        for n in range(2):
            assert send(client, lv, now - timedelta(seconds=30 + n), shade=60 + n).status_code == 201
        full = send(client, lv, now - timedelta(seconds=5), shade=90)
        assert full.status_code == 409 and '4 photos' in full.json()['detail']
        assert lines(world) == [(today, 4)]
