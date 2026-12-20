"""Truck ban times with a real PostgreSQL (20 December 2026): national and company rules, who may change them, what the truck's phone is
told, the entries the server records, and the optional score deduction.

    PYTHONPATH=backend pytest -q backend/test_truck_bans_postgres.py
"""
import os
from datetime import datetime, timedelta, timezone

import pytest

if not (os.getenv('NUQATI_TEST_DATABASE_URL') or os.getenv('DATABASE_URL', '')).startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import PASSWORD, SessionLocal, app, driver_login, fresh_throttle, staff  # noqa: E402,F401,I001  (first: it points the app at the test database)
from test_class_thresholds_postgres import world as class_world  # noqa: E402,F401
from app.auth import hash_password  # noqa: E402
from app.models import User  # noqa: E402

BOX = {'kind': 'polygon', 'points': [[24.4, 46.4], [24.4, 47.05], [25.05, 47.05], [25.05, 46.4]]}


def rule(**over):
    base = dict(name_en='Test city: trucks', name_ar='مدينة اختبار: الشاحنات', group='test-city', area=BOX, days=[0, 1, 2, 3, 4, 5, 6],
                windows=[['00:00', '24:00']], audience='normal')
    base.update(over)
    return base


@pytest.fixture
def world(class_world):  # noqa: F811
    companies = [class_world['company_a'], class_world['company_b']]
    with SessionLocal() as db:
        boss = User(company_id=None, role='super_admin', full_name='Truck boss', email=f"truck-boss-{class_world['suffix']}@test.invalid",
                    password_hash=hash_password(PASSWORD), is_active=True)
        db.add(boss)
        db.commit()
        class_world['boss'] = {'id': boss.id, 'email': boss.email}
        national = [r[0] for r in db.execute(text('SELECT id FROM truck_ban_rules WHERE company_id IS NULL'))]
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM truck_ban_violations WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM truck_ban_opt_outs WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM truck_ban_rules WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM truck_ban_rules WHERE company_id IS NULL AND NOT (id = ANY(:n))'), {'n': national})
        db.execute(text('DELETE FROM users WHERE id = :u'), {'u': class_world['boss']['id']})
        db.commit()


def test_rules_roles_phone_and_entries(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        boss = {**staff(client, world['boss']), 'X-Nuqati-Company': str(world['company_a'])}
        lv, hv = driver_login(client, world, 'lv'), driver_login(client, world, 'hv')

        view = client.get('/api/v1/fleet/truck-bans', headers=manager).json()
        national = [r for r in view['rules'] if r['national']]
        assert len(national) >= 10 and not view['can_edit'] and not view['can_edit_national'] and view['scores'] is False
        assert {t['vehicle_id'] for t in view['trucks']} >= {world['veh_hv']} and world['veh_lv'] not in {t['vehicle_id'] for t in view['trucks']}

        # only the Super Admin keeps national rules; a company admin turns one off for itself
        first = national[0]['id']
        assert client.put(f'/api/v1/fleet/truck-bans/{first}', json={'rule': rule()}, headers=admin).status_code == 403
        assert client.post('/api/v1/fleet/truck-bans', json={'rule': rule(), 'national': True}, headers=admin).status_code == 403
        assert client.post('/api/v1/fleet/truck-bans', json={'rule': rule()}, headers=manager).status_code == 403
        assert client.post('/api/v1/fleet/truck-bans', json={'rule': rule(windows=[])}, headers=admin).status_code == 422
        made = client.post('/api/v1/fleet/truck-bans', json={'rule': rule(name_en='All day national', group='test-national'), 'national': True},
                           headers=boss)
        assert made.status_code == 200 and made.json()['national']
        assert client.put(f'/api/v1/fleet/truck-bans/{first}/opt-out', json={'opted_out': True}, headers=admin).json()['opted_out']

        # the phone: nothing for a light vehicle; the HV gets its rules, without the one turned off
        assert client.get('/api/v1/mobile/driving-policy', headers=lv).json()['truck_bans'] == {}
        told = client.get('/api/v1/mobile/driving-policy', headers=hv).json()['truck_bans']
        ids = {r['id'] for r in told['rules']}
        assert told['role'] == 'normal' and made.json()['id'] in ids and first not in ids
        assert all(r.get('audience') is None for r in told['rules']), 'only what the phone needs'

        # a company rule; a service truck is not under a normal rule; an exempt truck gets nothing
        own = client.post('/api/v1/fleet/truck-bans', json={'rule': rule()}, headers=admin).json()
        assert client.put(f"/api/v1/fleet/truck-bans-vehicles/{world['veh_hv']}", json={'truck_role': 'pilot'}, headers=admin).status_code == 422
        assert client.put(f"/api/v1/fleet/truck-bans-vehicles/{world['veh_hv']}", json={'truck_role': 'exempt'}, headers=other).status_code in (403, 404)
        assert client.put(f"/api/v1/fleet/truck-bans-vehicles/{world['veh_hv']}", json={'truck_role': 'exempt'}, headers=admin).status_code == 200
        assert client.get('/api/v1/mobile/driving-policy', headers=hv).json()['truck_bans'] == {}
        assert client.put(f"/api/v1/fleet/truck-bans-vehicles/{world['veh_hv']}", json={'truck_role': 'normal'}, headers=admin).status_code == 200

        # an entry: recorded when the server agrees, once in two hours
        now = datetime.now(timezone.utc)
        enter = {'rule_id': own['id'], 'at': now.isoformat(), 'lat': 24.7, 'lon': 46.7}
        assert client.post('/api/v1/mobile/truck-bans/entered', json={**enter, 'lat': 21.5, 'lon': 39.2}, headers=hv).json()['recorded'] is False
        assert client.post('/api/v1/mobile/truck-bans/entered', json={**enter, 'rule_id': first}, headers=hv).json()['recorded'] is False
        assert client.post('/api/v1/mobile/truck-bans/entered', json=enter, headers=lv).json()['recorded'] is False
        assert client.post('/api/v1/mobile/truck-bans/entered', json=enter, headers=hv).json()['recorded'] is True
        assert client.post('/api/v1/mobile/truck-bans/entered', json={**enter, 'at': (now + timedelta(minutes=1)).isoformat()},
                           headers=hv).json().get('already')
        entries = client.get('/api/v1/fleet/truck-bans', headers=manager).json()['entries']
        assert len(entries) == 1 and entries[0]['rule_name'] == 'Test city: trucks'
        assert client.get('/api/v1/fleet/truck-bans', headers=other).json()['entries'] == [], 'each company its own'

        # the other company cannot change or remove this company's rule
        assert client.delete(f"/api/v1/fleet/truck-bans/{own['id']}", headers=other).status_code in (403, 404)
        assert client.put('/api/v1/fleet/truck-bans-settings', json={'scores': True}, headers=manager).status_code == 403
        assert client.put('/api/v1/fleet/truck-bans-settings', json={'scores': True}, headers=admin).json()['scores'] is True
        assert client.delete(f"/api/v1/fleet/truck-bans/{own['id']}", headers=admin).status_code == 200
        assert client.delete(f"/api/v1/fleet/truck-bans/{made.json()['id']}", headers=boss).status_code == 200


def test_entries_count_in_the_score_only_when_turned_on(world):
    from types import SimpleNamespace

    from app.features.truck_bans import count_truck_bans
    now = datetime.now(timezone.utc)
    trip = SimpleNamespace(driver_id=world['hv']['id'], started_at=now - timedelta(hours=1), ended_at=now)
    with SessionLocal() as db:
        db.execute(text('''INSERT INTO truck_ban_violations (company_id, vehicle_id, driver_id, rule_id, rule_name, entered_at, lat, lon)
                           VALUES (:c, :v, :d, 1, 'x', :a, 24.7, 46.7), (:c, :v, :d, 1, 'x', :b, 24.7, 46.7)'''),
                   {'c': world['company_a'], 'v': world['veh_hv'], 'd': world['hv']['id'], 'a': now - timedelta(minutes=30), 'b': now - timedelta(days=1)})
        db.commit()
        assert count_truck_bans(db, [trip]) == 0, 'off by default'
        db.execute(text('UPDATE companies SET truck_ban_scores = true WHERE id = :c'), {'c': world['company_a']})
        db.commit()
        assert count_truck_bans(db, [trip]) == 1, 'only the entry inside the trip'
