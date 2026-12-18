"""Scan a document: his own card only, scanned once (the owner, 18 December 2026), with a real PostgreSQL. The iPhone sends the
text it read.

    PYTHONPATH=backend pytest -q backend/test_document_scan_postgres.py
"""
import base64
import io
import os
from datetime import date, timedelta

import pytest

if not (os.getenv('NUQATI_TEST_DATABASE_URL') or os.getenv('DATABASE_URL', '')).startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff  # noqa: E402,F401
from test_class_thresholds_postgres import world as class_world  # noqa: E402,F401


@pytest.fixture
def world(class_world):  # noqa: F811
    companies = [class_world['company_a'], class_world['company_b']]
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM announcement_recipients WHERE announcement_id IN (SELECT id FROM announcements WHERE company_id = ANY(:c))'), {'c': companies})
        db.execute(text('DELETE FROM announcements WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM fleet_documents WHERE company_id = ANY(:c)'), {'c': companies})
        db.execute(text('DELETE FROM document_admin_reminders WHERE company_id = ANY(:c)'), {'c': companies})
        db.commit()


def _photo() -> dict:
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGB', (64, 40), (240, 240, 240)).save(out, format='JPEG')
    return {'mime_type': 'image/jpeg', 'data_base64': base64.b64encode(out.getvalue()).decode()}


def _row(world, kind, driver=None, vehicle=None):
    with SessionLocal() as db:
        return db.execute(text('''SELECT expires_on, doc_number, data IS NOT NULL AS kept, rescan_requested FROM fleet_documents
                                  WHERE kind = :k AND (driver_id = :d OR vehicle_id = :v)'''),
                          {'k': kind, 'd': driver, 'v': vehicle}).mappings().first()


def test_his_own_iqama_is_saved_once_another_is_refused_and_a_manager_opens_it_again(world):
    own = world['lv']['iqama']
    late = (date.today() + timedelta(days=400)).strftime('%Y/%m/%d')
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        other = client.post('/api/v1/mobile/documents/licence/read', headers=lv, json={'text': 'EXP 05/11/2032\n2999999999'}).json()
        assert other['verdict'] == 'other' and 'not yours' in other['message'] and other['message_ar'] and other['saved'] is None
        assert _row(world, 'licence', driver=world['lv']['id']) is None, 'another person\'s card is never saved'
        unread = client.post('/api/v1/mobile/documents/iqama/read', headers=lv, json={'text': 'glare'}).json()
        assert unread['verdict'] == 'unread' and 'again' in unread['message']
        mine = client.post('/api/v1/mobile/documents/iqama/read', headers=lv,
                           json={'text': f'رقم الهوية: {own}\nتاريخ الانتهاء: {late}\nتاريخ الميلاد: 1988/07/18', **_photo()}).json()
        assert mine['verdict'] == 'ok' and mine['number'] == own and mine['saved']['status'] == 'valid', mine
        assert mine['saved']['can_scan'] is False
        row = _row(world, 'iqama', driver=world['lv']['id'])
        assert row['doc_number'] == own and row['expires_on'] is not None and row['kept'] is False, 'the photo of a card with a day is not kept'
        again = client.post('/api/v1/mobile/documents/iqama/read', headers=lv, json={'text': f'{own}'})
        assert again.status_code == 409, 'scanned once'
        # the manager asks: it opens once, and the driver is told
        admin = staff(client, world['admin_a'])
        asked = client.post(f"/api/v1/fleet/documents/driver/{world['lv']['id']}/iqama/rescan", headers=admin).json()
        assert asked['can_scan'] is True and asked['told_driver'] is True
        done = client.post('/api/v1/mobile/documents/iqama/read', headers=lv, json={'text': f'رقم الهوية: {own}\nتاريخ الانتهاء: {late}'}).json()
        assert done['verdict'] == 'ok' and done['saved']['can_scan'] is False and _row(world, 'iqama', driver=world['lv']['id'])['rescan_requested'] is False
        assert client.post('/api/v1/mobile/documents/mvpi/read', headers=lv, json={'text': 'x'}).status_code == 404


def test_a_card_without_a_day_keeps_its_photo_until_the_manager_sets_the_day(world):
    own = world['hv']['iqama']
    with TestClient(app) as client:
        hv = driver_login(client, world, 'hv')
        found = client.post('/api/v1/mobile/documents/licence/read', headers=hv, json={'text': f'{own}', **_photo()}).json()
        assert found['verdict'] == 'ok' and found['saved']['status'] == 'no_date' and found['saved']['has_photo'] is True
        assert found['saved']['can_scan'] is False, 'it waits for the manager'
        admin = staff(client, world['admin_a'])
        path = f"/api/v1/fleet/documents/driver/{world['hv']['id']}/licence"
        assert client.get(path + '/photo', headers=admin).status_code == 200
        assert client.put(path, json={'expires_on': (date.today() + timedelta(days=300)).isoformat()}, headers=admin).status_code == 200
        assert _row(world, 'licence', driver=world['hv']['id'])['kept'] is False, 'the day is set: the photo goes'
        refused = client.put(path, json=_photo(), headers=admin)
        assert refused.status_code == 422, 'a manager does not keep photos either'


def test_the_driver_does_not_type_days_the_insurance_is_the_managers_and_the_reminder_days_are_the_companys(world):
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        soon = (date.today() + timedelta(days=200)).isoformat()
        assert client.put('/api/v1/mobile/documents/insurance', headers=lv, json={'expires_on': soon}).status_code == 403
        assert client.put('/api/v1/mobile/documents/registration', headers=lv, json={'expires_on': soon}).status_code == 403
        assert client.put('/api/v1/mobile/documents/mvpi', headers=lv, json={'expires_on': soon, 'number': 'A123'}).status_code == 200
        assert client.put('/api/v1/mobile/documents/mvpi', headers=lv, json={'expires_on': soon}).status_code == 409, 'scanned once'
        items = {i['kind']: i for i in client.get('/api/v1/mobile/documents', headers=lv).json()['vehicle']['items']}
        assert items['insurance']['driver_scans'] is False and items['mvpi']['can_scan'] is False and items['registration']['can_scan'] is True
        admin, manager, other = staff(client, world['admin_a']), staff(client, world['manager_a']), staff(client, world['admin_b'])
        assert client.put('/api/v1/fleet/document-settings', json={'reminder_days': 0}, headers=admin).status_code == 422
        assert client.put('/api/v1/fleet/document-settings', json={'reminder_days': 210}, headers=manager).status_code == 422
        assert client.put('/api/v1/fleet/document-settings', json={'reminder_days': 30, 'company_id': world['company_a']}, headers=other).json()['company_id'] == world['company_b'], 'another company sets its own'
        assert client.put('/api/v1/fleet/document-settings', json={'reminder_days': 21}, headers=manager).json()['reminder_days'] == 21
        assert client.get(f"/api/v1/fleet/documents?company_id={world['company_a']}", headers=admin).json()['reminder_days'] == 21
        # within the reminder days the driver may scan the renewed one
        with SessionLocal() as db:
            db.execute(text("UPDATE fleet_documents SET expires_on = :d WHERE kind = 'mvpi' AND vehicle_id = :v"),
                       {'d': date.today() + timedelta(days=15), 'v': world['veh_lv']})
            db.commit()
        items = {i['kind']: i for i in client.get('/api/v1/mobile/documents', headers=lv).json()['vehicle']['items']}
        assert items['mvpi']['status'] == 'expiring' and items['mvpi']['can_scan'] is True
        client.put('/api/v1/fleet/document-settings', json={'reminder_days': 10}, headers=admin)


def test_the_driver_is_reminded_of_what_he_scans_and_the_managers_of_everything_once_a_day(world, monkeypatch):
    from datetime import datetime, timezone

    from app import account_notices
    from app.features import fleet_documents as docs
    sent = []
    monkeypatch.setattr(account_notices, 'mail_configured', lambda: True)
    monkeypatch.setattr(account_notices, 'send_quietly', lambda to, notice: sent.append((to, notice)) or True)
    now = datetime.now(timezone.utc).replace(hour=8, minute=0)     # 11:00 in Riyadh
    day = docs.rules.riyadh_day(now) + timedelta(days=10)
    with SessionLocal() as db:
        for kind in ('mvpi', 'insurance'):
            db.execute(text('INSERT INTO fleet_documents (company_id, vehicle_id, kind, expires_on) VALUES (:c, :v, :k, :d)'),
                       {'c': world['company_a'], 'v': world['veh_lv'], 'k': kind, 'd': day})
        db.commit()
        docs.send_document_reminders(db, now)
        body = db.execute(text("SELECT body FROM announcements WHERE company_id = :c AND link_kind = 'document_reminder'"),
                          {'c': world['company_a']}).scalar()
        assert 'Periodic inspection' in body and 'insurance' not in body.lower(), 'the insurance is the managers\''
        mails = [to for to, _ in sent]
        assert sorted(mails) == sorted([f"admin_a-{world['suffix']}@test.invalid", f"manager_a-{world['suffix']}@test.invalid"]), mails
        assert 'insurance' in sent[0][1][1].lower() and 'Periodic inspection' in sent[0][1][1]
        docs.send_document_reminders(db, now)
        assert len(sent) == 2, 'one e-mail a day'
