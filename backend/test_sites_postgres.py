"""Countries and sites with a real PostgreSQL (20 December 2026): sites with a country, city and time zone; a driver belongs to the
site of his "Site / Branch"; a renamed site renames it for its drivers; vehicles get a home site; a company is shown the truck bans of
its sites' cities, and a truck's phone gets the rules of the company's countries.

    PYTHONPATH=backend pytest -q backend/test_sites_postgres.py
"""
import os

import pytest

if not (os.getenv('NUQATI_TEST_DATABASE_URL') or os.getenv('DATABASE_URL', '')).startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff  # noqa: E402,F401,I001  (first: it points the app at the test database)
from test_class_thresholds_postgres import world as class_world  # noqa: E402,F401
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

DUBAI = {'kind': 'polygon', 'points': [[25.0, 55.1], [25.0, 55.4], [25.3, 55.4], [25.3, 55.1]]}


@pytest.fixture
def world(class_world):  # noqa: F811
    companies = [class_world['company_a'], class_world['company_b']]
    yield class_world
    with SessionLocal() as db:
        db.execute(text('UPDATE vehicles SET site_id = NULL WHERE company_id = ANY(:c)'), {'c': companies})
        for table in ('company_sites', 'truck_ban_rules'):
            db.execute(text(f'DELETE FROM {table} WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text("DELETE FROM truck_ban_rules WHERE company_id IS NULL AND rule->>'name_en' = 'Test Dubai national'"))
        db.commit()


def test_sites_drivers_vehicles(world):
    with TestClient(app) as client:
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        places = client.get('/api/v1/fleet/places', headers=manager).json()
        assert {'code': 'riyadh', 'country': 'SA', 'en': 'Riyadh', 'ar': 'الرياض'} in places['cities']
        view = client.get('/api/v1/fleet/sites', headers=manager).json()
        assert view['country'] == 'SA' and view['can_edit'] is False and {'name': 'North', 'city': None} in view['site_names_without_site']
        site = {'name': 'North', 'country': 'SA', 'city': 'riyadh'}
        assert client.post('/api/v1/fleet/sites', json={'site': site}, headers=manager).status_code == 403
        assert client.post('/api/v1/fleet/sites', json={'site': {**site, 'city': 'dubai'}}, headers=admin).status_code == 422
        made = client.post('/api/v1/fleet/sites', json={'site': site}, headers=admin)
        assert made.status_code == 201 and made.json()['timezone'] == 'Asia/Riyadh'
        sid = made.json()['id']
        assert client.post('/api/v1/fleet/sites', json={'site': {**site, 'name': 'north'}}, headers=admin).status_code == 409
        view = client.get('/api/v1/fleet/sites', headers=manager).json()
        north = next(s for s in view['sites'] if s['id'] == sid)
        assert north['drivers'] == 3, 'the fixture drivers are all in "North"' and view['site_names_without_site'] == []
        # vehicles get a home site; another company cannot touch the site
        assert client.put(f'/api/v1/fleet/sites/{sid}/vehicles', json={'vehicle_ids': [world['veh_hv'], world['veh_lv']]}, headers=admin).json()['vehicles'] == 2
        assert client.put(f'/api/v1/fleet/sites/{sid}/vehicles', json={'vehicle_ids': []}, headers=other).status_code == 404
        assert next(s for s in client.get('/api/v1/fleet/sites', headers=manager).json()['sites'] if s['id'] == sid)['vehicle_ids'] == sorted([world['veh_hv'], world['veh_lv']])
        # a new name follows to the drivers
        assert client.put(f'/api/v1/fleet/sites/{sid}', json={'site': {**site, 'name': 'Riyadh North'}}, headers=admin).status_code == 200
        with SessionLocal() as db:
            names = {r[0] for r in db.execute(text('SELECT m.site_name FROM driver_metadata m JOIN drivers d ON d.id = m.driver_id WHERE d.company_id = :c'),
                                              {'c': world['company_a']})}
        assert names == {'Riyadh North'}
        assert client.delete(f'/api/v1/fleet/sites/{sid}', headers=admin).status_code == 409, 'drivers are still in it'
        assert client.put('/api/v1/fleet/sites-country', json={'country': 'XX'}, headers=admin).status_code == 422
        assert client.put('/api/v1/fleet/sites-country', json={'country': 'ae'}, headers=admin).json()['country'] == 'AE'
        assert client.get('/api/v1/fleet/sites', headers=other).json()['country'] == 'SA', 'each company its own'
        client.put('/api/v1/fleet/sites-country', json={'country': 'SA'}, headers=admin)


def test_bans_follow_the_sites_and_countries(world):
    with TestClient(app) as client:
        admin, manager = staff(client, world['admin_a']), staff(client, world['manager_a'])
        hv = driver_login(client, world, 'hv')
        client.post('/api/v1/fleet/sites', json={'site': {'name': 'North', 'country': 'SA', 'city': 'jeddah'}}, headers=admin)
        view = client.get('/api/v1/fleet/truck-bans', headers=manager).json()
        assert view['site_cities'] == ['jeddah'] and view['countries'] == ['SA']
        national = [r for r in view['rules'] if r['national']]
        assert all(r.get('country') == 'SA' and r.get('cities') for r in national), 'every national rule names its cities'
        # a UAE rule is not sent to a Saudi company's truck until the company has a site in the UAE
        with SessionLocal() as db:
            db.execute(text('''INSERT INTO truck_ban_rules (company_id, rule) VALUES (NULL, CAST(:r AS jsonb))'''),
                       {'r': '{"name_en":"Test Dubai national","name_ar":"دبي","group":"dubai","area":%s,"days":[0,1,2,3,4,5,6],'
                             '"windows":[["00:00","24:00"]],"audience":"all","enabled":true,"country":"AE","cities":["dubai"]}' % str(DUBAI).replace("'", '"')})
            db.commit()
        names = lambda: {r['name_en'] for r in client.get('/api/v1/mobile/driving-policy', headers=hv).json()['truck_bans'].get('rules', [])}  # noqa: E731
        assert 'Test Dubai national' not in names()
        client.post('/api/v1/fleet/sites', json={'site': {'name': 'Dubai hub', 'country': 'AE', 'city': 'dubai'}}, headers=admin)
        assert 'Test Dubai national' in names()
        assert client.post('/api/v1/fleet/truck-bans', json={'rule': {'name_en': 'Bad', 'name_ar': 'سيء', 'group': 'x1', 'area': DUBAI, 'days': [0],
                                                                       'windows': [['06:00', '07:00']], 'country': 'AE', 'cities': ['riyadh']}},
                           headers=admin).status_code == 422
