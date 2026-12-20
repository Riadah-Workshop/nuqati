"""Keeping the truck ban times up to date, with a real PostgreSQL (20 December 2026): reminders filed once and e-mailed, the watcher
files a proposal from the AI's answer (the HTTP call is replaced), the Super Admin applies it (new national rules for both truck
classes, the replaced ones turned off) or ignores it; nobody else may.

    PYTHONPATH=backend pytest -q backend/test_truck_ban_watch_postgres.py
"""
import json
import os
from datetime import datetime, timezone

import pytest

if not (os.getenv('NUQATI_TEST_DATABASE_URL') or os.getenv('DATABASE_URL', '')).startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from test_class_thresholds_postgres import PASSWORD, SessionLocal, app, fresh_throttle, staff  # noqa: E402,F401,I001  (first: it points the app at the test database)
from test_class_thresholds_postgres import world as class_world  # noqa: E402,F401
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.features import truck_ban_watch as tbw  # noqa: E402
from app.models import User  # noqa: E402

ANSWER = {'found': True, 'source_url': 'https://example.test/muroor', 'source_title': 'Test Muroor', 'published': '2027-01-30',
          'summary_en': 'Test Ramadan times', 'rules': [{'name_en': 'Test Riyadh (Ramadan)', 'name_ar': 'اختبار الرياض رمضان', 'group': 'riyadh',
                                                          'days': [0, 1, 2, 3, 4], 'windows': [['08:15', '01:00']], 'audience': 'normal',
                                                          'seasonal': True, 'valid_from': '2027-02-08', 'valid_to': '2027-02-25'}]}


def fake(answer):
    return lambda payload: {'content': [{'type': 'server_tool_use'}, {'type': 'text', 'text': json.dumps(answer)}]}


@pytest.fixture
def world(class_world):  # noqa: F811
    with SessionLocal() as db:
        before = [r[0] for r in db.execute(text('SELECT id FROM truck_ban_rules WHERE company_id IS NULL'))]
        saved = {r[0]: r[1] for r in db.execute(text('SELECT id, rule FROM truck_ban_rules WHERE company_id IS NULL'))}
        boss = User(company_id=None, role='super_admin', full_name='Watch boss', email=f"watch-boss-{class_world['suffix']}@test.invalid",
                    password_hash=hash_password(PASSWORD), is_active=True)
        db.add(boss)
        db.execute(text("DELETE FROM app_settings WHERE key = 'truck_ban_watch:last_check'"))
        db.commit()
        class_world['boss'] = {'id': boss.id, 'email': boss.email}
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM truck_ban_updates'))
        db.execute(text('DELETE FROM truck_ban_rules WHERE company_id IS NULL AND NOT (id = ANY(:b))'), {'b': before})
        for rule_id, rule in saved.items():
            db.execute(text('UPDATE truck_ban_rules SET rule = CAST(:r AS jsonb) WHERE id = :i'), {'r': json.dumps(rule), 'i': rule_id})
        db.execute(text("DELETE FROM app_settings WHERE key = 'truck_ban_watch:last_check'"))
        db.execute(text('DELETE FROM users WHERE id = :u'), {'u': class_world['boss']['id']})
        db.commit()


def test_reminders_once_and_the_watcher_files_a_proposal(world):
    with SessionLocal() as db:
        db.execute(text('DELETE FROM truck_ban_updates'))
        db.commit()
        noon = datetime(2027, 1, 20, 9, tzinfo=timezone.utc)                    # 12:00 in Riyadh, 19 days before Ramadan 1448
        assert tbw.run_ban_watch(db, noon, post=fake({'found': False})) == 1
        assert tbw.run_ban_watch(db, noon, post=fake({'found': False})) == 0, 'once only'
        kinds = [r[0] for r in db.execute(text('SELECT dedupe_key FROM truck_ban_updates'))]
        assert kinds == ['ramadan-1448']
        # the next day (daily before Ramadan) the watcher finds an announcement
        tbw.run_ban_watch(db, datetime(2027, 1, 21, 9, tzinfo=timezone.utc), post=fake(ANSWER))
        row = db.execute(text("SELECT title, proposed, source_url FROM truck_ban_updates WHERE kind = 'proposal'")).first()
        assert row and 'Test Muroor' in row[0] and row[2] == 'https://example.test/muroor'
        assert [r['name_en'] for r in row[1]['new']] == ['Test Riyadh (Ramadan)']
        # the same announcement again is not filed twice
        assert tbw.check_now(db, datetime(2027, 1, 22, 9, tzinfo=timezone.utc), post=fake(ANSWER)) == 'proposal already filed'


def test_only_the_super_admin_applies_or_ignores(world):
    with SessionLocal() as db:
        tbw.check_now(db, datetime(2027, 1, 21, 9, tzinfo=timezone.utc), post=fake(ANSWER))
        tbw._file(db, 'reminder', 'test-reminder', 'Test reminder', 'check')
        ids = {k: i for i, k in db.execute(text('SELECT id, kind FROM truck_ban_updates'))}
    with TestClient(app) as client:
        admin, boss = staff(client, world['admin_a']), staff(client, world['boss'])
        assert client.get('/api/v1/fleet/truck-ban-updates', headers=admin).status_code == 403
        view = client.get('/api/v1/fleet/truck-ban-updates', headers=boss).json()
        assert {u['kind'] for u in view['updates']} == {'proposal', 'reminder'}
        assert client.post(f"/api/v1/fleet/truck-ban-updates/{ids['proposal']}/apply", headers=admin).status_code == 403
        assert client.post(f"/api/v1/fleet/truck-ban-updates/{ids['reminder']}/apply", headers=boss).status_code == 422
        done = client.post(f"/api/v1/fleet/truck-ban-updates/{ids['proposal']}/apply", headers=boss).json()
        assert done['added'] == 2, 'one copy for heavy and one for medium trucks'
        assert client.post(f"/api/v1/fleet/truck-ban-updates/{ids['proposal']}/apply", headers=boss).status_code == 409
        assert client.post(f"/api/v1/fleet/truck-ban-updates/{ids['reminder']}/ignore", headers=boss).json()['status'] == 'done'
        national = [r for r in client.get('/api/v1/fleet/truck-bans', headers=boss | {'X-Nuqati-Company': str(world['company_a'])}).json()['rules']
                    if r['national'] and r['name_en'] == 'Test Riyadh (Ramadan)']
        assert {r['vehicle_class'] for r in national} == {'HV', 'MT'} and all(r['cities'] == ['riyadh'] for r in national)
        assert client.post('/api/v1/fleet/truck-ban-updates/check', headers=boss).status_code in (202, 409)
