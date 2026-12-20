"""Company country and driver city with a real PostgreSQL (20 December 2026): only the Super Admin sets the country; the company admin
sees it and sets each driver's city (a city of that country); a company is shown the truck bans of its drivers' cities, and a truck's
phone gets the rules of the company's country.

    PYTHONPATH=backend pytest -q backend/test_places_postgres.py
"""
import os

import pytest

if not (os.getenv('NUQATI_TEST_DATABASE_URL') or os.getenv('DATABASE_URL', '')).startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from test_class_thresholds_postgres import PASSWORD, SessionLocal, app, driver_login, fresh_throttle, staff  # noqa: E402,F401,I001  (first: it points the app at the test database)
from test_class_thresholds_postgres import world as class_world  # noqa: E402,F401
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.models import User  # noqa: E402

DUBAI = '{"kind":"polygon","points":[[25.0,55.1],[25.0,55.4],[25.3,55.4],[25.3,55.1]]}'


@pytest.fixture
def world(class_world):  # noqa: F811
    with SessionLocal() as db:
        boss = User(company_id=None, role='super_admin', full_name='Place boss', email=f"place-boss-{class_world['suffix']}@test.invalid",
                    password_hash=hash_password(PASSWORD), is_active=True)
        db.add(boss)
        db.commit()
        class_world['boss'] = {'id': boss.id, 'email': boss.email}
    yield class_world
    with SessionLocal() as db:
        db.execute(text("DELETE FROM truck_ban_rules WHERE company_id IS NULL AND rule->>'name_en' = 'Test Dubai national'"))
        db.execute(text('DELETE FROM users WHERE id = :u'), {'u': class_world['boss']['id']})
        db.commit()


def test_country_by_the_super_admin_city_by_the_company(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        boss = staff(client, world['boss'])
        hv = driver_login(client, world, 'hv')
        place = client.get('/api/v1/fleet/company-place', headers=admin).json()
        assert place['country'] == 'SA' and place['can_edit_country'] is False and any(c['code'] == 'riyadh' for c in place['cities'])
        assert all(c['country'] == 'SA' for c in place['cities'])
        name = next(c['name'] for c in client.get('/api/v1/companies', headers=admin).json() if c['id'] == world['company_a'])
        assert client.patch(f"/api/v1/companies/{world['company_a']}", json={'name': name, 'country': 'AE'}, headers=admin).status_code == 403
        # the company admin sets a driver's city; it must be a city of the company's country
        did = world['hv']['id']
        assert client.put(f'/api/v1/drivers/{did}/city', json={'city': 'dubai'}, headers=admin).status_code == 422
        assert client.put(f'/api/v1/drivers/{did}/city', json={'city': 'jeddah'}, headers=manager).status_code == 403
        assert client.put(f'/api/v1/drivers/{did}/city', json={'city': 'jeddah'}, headers=other).status_code in (403, 404)
        assert client.put(f'/api/v1/drivers/{did}/city', json={'city': 'jeddah'}, headers=admin).json()['city'] == 'jeddah'
        assert next(d for d in client.get('/api/v1/drivers', headers=admin).json() if d['id'] == did)['city'] == 'jeddah'
        view = client.get('/api/v1/fleet/truck-bans', headers=manager).json()
        assert view['driver_cities'] == ['jeddah'] and view['countries'] == ['SA']
        # a UAE rule reaches the truck only once the Super Admin puts the company in the UAE; the old cities are cleared
        with SessionLocal() as db:
            db.execute(text('INSERT INTO truck_ban_rules (company_id, rule) VALUES (NULL, CAST(:r AS jsonb))'),
                       {'r': '{"name_en":"Test Dubai national","name_ar":"دبي","group":"dubai","area":%s,"days":[0,1,2,3,4,5,6],'
                             '"windows":[["00:00","24:00"]],"audience":"all","enabled":true,"country":"AE","cities":["dubai"]}' % DUBAI})
            db.commit()
        names = lambda: {r['name_en'] for r in client.get('/api/v1/mobile/driving-policy', headers=hv).json()['truck_bans'].get('rules', [])}  # noqa: E731
        assert 'Test Dubai national' not in names()
        assert client.patch(f"/api/v1/companies/{world['company_a']}", json={'name': name, 'country': 'XX'}, headers=boss).status_code == 422
        assert client.patch(f"/api/v1/companies/{world['company_a']}", json={'name': name, 'country': 'AE'}, headers=boss).json()['country'] == 'AE'
        assert 'Test Dubai national' in names()
        assert next(d for d in client.get('/api/v1/drivers', headers=admin).json() if d['id'] == did)['city'] is None
        boss_view = client.get(f"/api/v1/fleet/company-place?company_id={world['company_a']}", headers=boss).json()
        assert boss_view['can_edit_country'] is True and boss_view['country'] == 'AE'
        client.patch(f"/api/v1/companies/{world['company_a']}", json={'name': name, 'country': 'SA'}, headers=boss)
