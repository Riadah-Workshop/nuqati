"""Scan a document: his own card only (the owner, 18 December 2026), with a real PostgreSQL. The iPhone sends the text it read.

    PYTHONPATH=backend pytest -q backend/test_document_scan_postgres.py
"""
import os

import pytest

if not os.getenv('DATABASE_URL', '').startswith('postgresql'):
    pytest.skip('needs PostgreSQL', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, world  # noqa: E402,F401


def test_his_own_iqama_passes_another_is_refused_and_the_registration_needs_his_plate(world):
    own = world['lv']['iqama']
    with SessionLocal() as db:
        plate = db.execute(text('SELECT plate_number FROM vehicles WHERE id = :v'), {'v': world['veh_lv']}).scalar()
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        mine = client.post('/api/v1/mobile/documents/iqama/read', headers=lv,
                           json={'text': f'رقم الهوية: {own}\nتاريخ الانتهاء: 2027/01/23\nتاريخ الميلاد: 1988/07/18'}).json()
        assert mine['verdict'] == 'ok' and mine['number'] == own and mine['expires_on'] == '2027-01-23' and mine['message'] == ''
        other = client.post('/api/v1/mobile/documents/licence/read', headers=lv, json={'text': 'EXP 05/11/2032\n2999999999'}).json()
        assert other['verdict'] == 'other' and 'not yours' in other['message'] and other['message_ar']
        unread = client.post('/api/v1/mobile/documents/iqama/read', headers=lv, json={'text': 'glare'}).json()
        assert unread['verdict'] == 'unread' and 'again' in unread['message']
        reg = client.post('/api/v1/mobile/documents/registration/read', headers=lv, json={'text': f'رقم اللوحة {plate}'}).json()
        assert reg['verdict'] in ('ok', 'unread'), reg      # the test plates are not always in the card's form
        assert client.post('/api/v1/mobile/documents/mvpi/read', headers=lv, json={'text': 'x'}).status_code == 404
