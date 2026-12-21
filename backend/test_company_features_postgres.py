"""Live checks of the company features of the driver app on a real PostgreSQL database.
Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_company_features_postgres.py

Skipped when the variable is not set."""
import os

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import company_features_logic as rules  # noqa: E402
from test_app_errors_postgres import super_admin  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401


@pytest.fixture
def world(class_world):
    def clean():
        with SessionLocal() as db:
            db.execute(text("DELETE FROM app_settings WHERE key = ANY(:k)"),
                       {'k': [rules.setting_key(class_world['company_a']), rules.setting_key(class_world['company_b']),
                              rules.score_period_key(class_world['company_a']), rules.score_period_key(class_world['company_b'])]})
            db.commit()
    clean()
    yield class_world
    clean()


def path(world, company='company_a'):
    return f'/api/v1/companies/{world[company]}/app-features'


def test_everything_is_on_until_the_super_admin_turns_something_off_and_the_app_follows(world):
    with TestClient(app) as client:
        root = super_admin(client, world)
        lv = driver_login(client, world, 'lv')
        start = client.get(path(world), headers=root)
        assert start.status_code == 200 and start.json()['features'] == rules.all_on(), start.text
        assert [item['key'] for item in start.json()['catalogue']] == list(rules.FEATURE_KEYS)
        assert client.get('/api/v1/mobile/me', headers=lv).json()['features'] == rules.all_on()

        saved = client.put(path(world), json={'features': {'vehicle_cleaning': False, 'passenger_mode': False}}, headers=root)
        assert saved.status_code == 200, saved.text
        off = {**rules.all_on(), 'vehicle_cleaning': False, 'passenger_mode': False}
        assert saved.json()['features'] == off
        assert client.get('/api/v1/mobile/me', headers=lv).json()['features'] == off, 'the phone reads it the next time it asks'

        # a switch that is not sent keeps its value; one can be turned on again
        again = client.put(path(world), json={'features': {'workshop_help': False, 'passenger_mode': True}}, headers=root)
        assert again.json()['features'] == {**rules.all_on(), 'vehicle_cleaning': False, 'workshop_help': False}

        # the other company is not touched
        assert client.get(path(world, 'company_b'), headers=root).json()['features'] == rules.all_on()
    with SessionLocal() as db:
        actions = db.execute(text("""SELECT detail FROM security_audit WHERE action = 'company.app_features_update' AND company_id = :c
                                     ORDER BY id DESC LIMIT 2"""), {'c': world['company_a']}).scalars().all()
    assert len(actions) == 2 and 'workshop_help' in str(actions[0]) and 'vehicle_cleaning' in str(actions[1])


def test_a_company_admin_turns_the_emergency_numbers_off_for_his_own_company_and_nothing_else(world):
    """The owner, 2026-12-21: the company's admin controls the emergency numbers himself."""
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        manager = staff(client, world['manager_a'])
        lv = driver_login(client, world, 'lv')
        assert client.get(path(world), headers=admin).json()['company_admin_keys'] == ['emergency_numbers']
        off = client.put(path(world), json={'features': {'emergency_numbers': False}}, headers=admin)
        assert off.status_code == 200, off.text
        assert off.json()['features'] == {**rules.all_on(), 'emergency_numbers': False}
        # the driver's phone is told, with the company's country
        me = client.get('/api/v1/mobile/me', headers=lv).json()
        assert me['features']['emergency_numbers'] is False and me['features']['messages'] is True
        assert isinstance(me['country'], str) and len(me['country']) == 2
        # nothing else is his: another switch, his switch together with another, the score period, another company
        for body in ({'features': {'messages': False}}, {'features': {'emergency_numbers': True, 'messages': False}},
                     {'features': {'emergency_numbers': True}, 'score_period': 'monthly'}, {'features': {}}):
            assert client.put(path(world), json=body, headers=admin).status_code == 403, body
        assert client.put(path(world, 'company_b'), json={'features': {'emergency_numbers': False}}, headers=admin).status_code == 403
        assert client.put(path(world), json={'features': {'emergency_numbers': True}}, headers=manager).status_code == 403
        assert client.get(path(world), headers=admin).json()['features'] == {**rules.all_on(), 'emergency_numbers': False}, "a refused change changes nothing"
        assert client.put(path(world), json={'features': {'emergency_numbers': True}}, headers=admin).json()['features'] == rules.all_on()
    with SessionLocal() as db:
        last = db.execute(text("""SELECT detail FROM security_audit WHERE action = 'company.app_features_update' AND company_id = :c
                                  ORDER BY id DESC LIMIT 2"""), {'c': world['company_a']}).scalars().all()
    assert len(last) == 2 and all('emergency_numbers' in str(detail) for detail in last), "written down with who did it"


def test_only_the_super_admin_changes_the_other_switches(world):
    with TestClient(app) as client:
        admin = staff(client, world['admin_a'])
        manager = staff(client, world['manager_a'])
        lv = driver_login(client, world, 'lv')
        body = {'features': {'messages': False}}
        assert client.put(path(world), json=body, headers=admin).status_code == 403
        assert client.put(path(world), json=body, headers=manager).status_code == 403
        assert client.put(path(world), json=body, headers=lv).status_code == 403
        assert client.put(path(world), json=body).status_code == 401
        # the company's staff read their own switches, never another company's; a driver's phone uses /mobile/me
        mine = client.get(path(world), headers=admin)
        assert mine.status_code == 200 and mine.json()['features'] == rules.all_on()
        assert client.get(path(world, 'company_b'), headers=admin).status_code == 403
        assert client.get(path(world), headers=lv).status_code == 403


def test_what_is_refused(world):
    with TestClient(app) as client:
        root = super_admin(client, world)
        assert client.put(path(world), json={'features': {'gps': False}}, headers=root).status_code == 422
        assert client.put(path(world), json={'features': {'messages': 'off'}}, headers=root).status_code == 422
        assert client.put(path(world), json={'features': ['messages']}, headers=root).status_code == 422
        assert client.put('/api/v1/companies/999999999/app-features', json={'features': {}}, headers=root).status_code == 404
        assert client.get(path(world), headers=root).json()['features'] == rules.all_on(), 'a refused request changes nothing'


def test_the_score_period_is_per_company_and_the_drivers_summary_follows(world):
    """Weekly (the last 7 days) until the Super Admin chooses monthly for the company."""
    with TestClient(app) as client:
        root = super_admin(client, world)
        lv = driver_login(client, world, 'lv')
        assert client.get(path(world), headers=root).json()['score_period'] == 'weekly'
        week = client.get('/api/v1/mobile/score-summary', headers=lv).json()
        assert (week['period'], week['days']) == ('weekly', 7)

        saved = client.put(path(world), json={'score_period': 'monthly'}, headers=root)
        assert saved.status_code == 200 and saved.json()['score_period'] == 'monthly', saved.text
        assert saved.json()['features'] == rules.all_on(), 'the switches are not touched when only the period is sent'
        month = client.get('/api/v1/mobile/score-summary', headers=lv).json()
        assert (month['period'], month['days']) == ('monthly', None)

        # the other company keeps the last 7 days; switches sent alone leave the period as it is
        assert client.get(path(world, 'company_b'), headers=root).json()['score_period'] == 'weekly'
        assert client.put(path(world), json={'features': {'messages': False}}, headers=root).json()['score_period'] == 'monthly'
        # refused: an unknown period, and anyone but the Super Admin
        assert client.put(path(world), json={'score_period': 'daily'}, headers=root).status_code == 422
        assert client.put(path(world), json={'score_period': 'weekly'}, headers=staff(client, world['admin_a'])).status_code == 403
        assert client.get(path(world), headers=staff(client, world['admin_a'])).json()['score_period'] == 'monthly'
        back = client.put(path(world), json={'score_period': 'weekly'}, headers=root)
        assert back.json()['score_period'] == 'weekly' and client.get('/api/v1/mobile/score-summary', headers=lv).json()['period'] == 'weekly'
