"""Live checks of crash detection's routes on a real PostgreSQL database. Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_crash_checks_postgres.py

Skipped when the variable is not set."""
import json
import os
import time

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.features import crash_checks  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

REPORT = '/api/v1/mobile/crash-checks'
LIST = '/api/v1/fleet/crash-checks'


@pytest.fixture
def world(class_world, fresh_throttle, monkeypatch):  # noqa: F811
    sent = []
    monkeypatch.setattr(crash_checks, '_notify_managers', lambda *args, **kwargs: sent.append((args, kwargs)))

    def clean():
        with SessionLocal() as db:
            db.execute(text("DELETE FROM security_audit WHERE action = 'crash.check' AND company_id IN (:a, :b)"),
                       {'a': class_world['company_a'], 'b': class_world['company_b']})
            db.execute(text('DELETE FROM sos_alerts WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text("DELETE FROM app_settings WHERE key = :k"), {'k': f"phase4_settings:{class_world['company_a']}"})
            db.commit()
    clean()
    yield {**class_world, 'sent': sent}
    clean()


def finding(candidate, outcome, **extra):
    return {'candidate_id': candidate, 'detected_at_ms': int(time.time() * 1000) - 40_000, 'peak_g': 5.24, 'speed_before_kmh': 63.6,
            'latitude': 24.7136, 'longitude': 46.6753, 'outcome': outcome, **extra}


def set_mode(mode, world):
    with SessionLocal() as db:
        db.execute(text("INSERT INTO app_settings (key, value) VALUES (:k, :v) ON CONFLICT (key) DO UPDATE SET value = :v"),
                   {'k': f"phase4_settings:{world['company_a']}", 'v': json.dumps({'crash_detection': mode})})
        db.commit()


def test_on_trial_nothing_is_raised_even_when_the_phone_says_no_answer(world):
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        first = client.post(REPORT, headers=lv, json=finding(101, 'no_answer'))
        assert first.status_code == 201, first.text
        assert first.json()['outcome'] == 'trial' and first.json()['sos_alert_id'] is None and world['sent'] == []
        again = client.post(REPORT, headers=lv, json=finding(101, 'no_answer'))
        assert again.json()['repeated'] is True
        listed = client.get(LIST, headers=staff(client, world['manager_a'])).json()
        assert listed['mode'] == 'trial' and len(listed['checks']) == 1 and listed['counts']['trial'] == 1
        check = listed['checks'][0]
        assert check['name'].startswith('lv ') and check['plate_number'].startswith('THR-lv') and check['peak_g'] == 5.2 and check['speed_before_kmh'] == 64
        assert client.get(LIST, headers=staff(client, world['admin_b'])).json()['checks'] == []
        assert client.post(REPORT, headers=lv, json=finding(102, 'ok', detected_at_ms=int(time.time() * 1000) + 3_600_000)).status_code == 422
    with SessionLocal() as db:
        detail = db.execute(text("SELECT detail FROM security_audit WHERE action = 'crash.check' AND company_id = :c"), {'c': world['company_a']}).scalar()
    assert 'latitude' not in detail and '24.71' not in detail          # the audit never keeps the place


def test_when_on_no_answer_raises_a_crash_sos_for_the_managers_and_ok_does_not(world):
    set_mode('on', world)
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        fine = client.post(REPORT, headers=lv, json=finding(201, 'ok'))
        assert fine.json()['outcome'] == 'ok' and fine.json()['sos_alert_id'] is None and world['sent'] == []
        alarm = client.post(REPORT, headers=lv, json=finding(202, 'no_answer'))
        assert alarm.status_code == 201, alarm.text
        alert_id = alarm.json()['sos_alert_id']
        assert alert_id and len(world['sent']) == 1 and world['sent'][0][1] == {'crash': 'no_answer'}
        assert world['sent'][0][0][3].startswith('THR-lv') and world['sent'][0][0][4] == 24.7136
        sos = client.get('/api/v1/fleet/sos-alerts', headers=staff(client, world['manager_a'])).json()['alerts']
        mine = next(a for a in sos if a['id'] == alert_id)
        assert mine['crash'] == 'no_answer' and mine['latitude'] == 24.7136 and mine['acknowledged_at'] is None
        counts = client.get(LIST, headers=staff(client, world['manager_a'])).json()['counts']
        assert counts == {'trial': 0, 'ok': 1, 'help': 0, 'no_answer': 1}
        # only a driver's phone reports one
        assert client.post(REPORT, headers=staff(client, world['manager_a']), json=finding(203, 'help')).status_code in (403, 404)


def test_off_records_without_alerting(world):
    set_mode('off', world)
    with TestClient(app) as client:
        body = client.post(REPORT, headers=driver_login(client, world, 'lv'), json=finding(301, 'help')).json()
        assert body['outcome'] == 'trial' and body['sos_alert_id'] is None and world['sent'] == []
