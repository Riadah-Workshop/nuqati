"""Live checks of the wallet card's QR code and of what a company shows on its cards, on a real PostgreSQL database.
Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_wallet_card_scan_postgres.py

Skipped when the variable is not set."""
import io
import json
import os
import zipfile
from urllib.parse import unquote

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import wallet_card_logic as rules  # noqa: E402
from app.features import wallet_card as feature  # noqa: E402
from test_app_errors_postgres import super_admin  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401
from test_wallet_card_postgres import made_up_settings  # noqa: E402

PHONES = 'workshop_assistance_phones'
SCANS = '/api/v1/workshop/wallet-scans'


def _set_phones(value):
    with SessionLocal() as db:
        db.execute(text('DELETE FROM app_settings WHERE key = :k'), {'k': PHONES})
        if value is not None:
            db.execute(text('INSERT INTO app_settings (key, value) VALUES (:k, :v)'), {'k': PHONES, 'v': value})
        db.commit()


@pytest.fixture
def world(class_world, fresh_throttle, monkeypatch):  # noqa: F811
    monkeypatch.setenv('NUQATI_PUBLIC_ORIGIN', 'https://nuqati.example')
    with SessionLocal() as db:
        phones = db.execute(text('SELECT value FROM app_settings WHERE key = :k'), {'k': PHONES}).scalar()
    kept = (feature._loaded, feature._settings)
    with SessionLocal() as db:
        db.execute(text("DELETE FROM app_settings WHERE key LIKE 'wallet_scan_version:%'"))
        db.commit()
    yield class_world
    feature._loaded, feature._settings = kept
    _set_phones(phones)
    with SessionLocal() as db:
        db.execute(text('DELETE FROM vehicle_service_records WHERE company_id = :c'), {'c': class_world['company_a']})
        db.execute(text("DELETE FROM security_audit WHERE action = 'wallet_card.scan' AND company_id = :c"), {'c': class_world['company_a']})
        db.execute(text('DELETE FROM auth_attempt_buckets'))     # the guesses of these tests are not held against the next test
        db.commit()


def _version(world, tag):
    with SessionLocal() as db:
        stored = db.execute(text('SELECT value FROM app_settings WHERE key = :k'), {'k': rules.scan_version_key(world[tag]['id'])}).scalar()
    return rules.read_scan_version(stored)


def _code(world, tag, version=None):
    return rules.scan_token(os.environ['NUQATI_AUTH_SECRET'], world[tag]['id'], version or _version(world, tag))


def _scan_rows(world):
    with SessionLocal() as db:
        return db.execute(text("SELECT target_type, target_id, actor_user_id, detail FROM security_audit WHERE action = 'wallet_card.scan' "
                               "AND company_id = :c ORDER BY id"), {'c': world['company_a']}).mappings().all()


def test_a_scan_is_recorded_and_opens_whatsapp_to_the_workshop(world):
    _set_phones(json.dumps({'manager': '055 123 4567', 'mechanic': '', 'electrician': '', 'towing': ''}))
    with SessionLocal() as db:
        for kind, day, km in (('ENGINE_OIL', '2026-11-02', 900.0), ('TYRES', '2026-08-15', 500.0)):
            db.execute(text("""INSERT INTO vehicle_service_records (company_id, vehicle_id, recorded_by, recorded_by_role, kind, odometer_km, serviced_on, detail)
                               VALUES (:c, :v, :u, 'company_admin', :k, :km, :d, '')"""),
                       {'c': world['company_a'], 'v': world['veh_lv'], 'u': world['admin_a']['id'], 'k': kind, 'km': km, 'd': day})
        db.execute(text("""INSERT INTO vehicle_service_records (company_id, vehicle_id, recorded_by, recorded_by_role, kind, odometer_km, serviced_on, detail, voided_at)
                           VALUES (:c, :v, :u, 'company_admin', 'BATTERY', 950, '2026-12-01', '', now())"""),
                   {'c': world['company_a'], 'v': world['veh_lv'], 'u': world['admin_a']['id']})
        db.commit()
    with TestClient(app) as client:
        reply = client.get('/api/v1/public/wallet/scan/' + _code(world, 'lv'), follow_redirects=False)     # nobody is signed in
        assert reply.status_code == 302, reply.text
        assert reply.headers['cache-control'] == 'no-store'
        link = reply.headers['location']
        assert link.startswith('https://wa.me/966551234567?text=')
        lines = unquote(link.split('?text=', 1)[1]).split('\n')
        assert lines[0] == 'Nuqati wallet card scanned' and lines[1].startswith('Time: 20') and lines[1].endswith('(Riyadh)')
        assert lines[2:] == [f"Plate: THR-lv-{world['suffix']}", f"Company: Thr A {world['suffix']}", 'Vehicle: Test', 'Odometer: 1,000 km',
                             'Last services:', '- Engine oil, 2026-11-02, 900 km', '- Tyres, 2026-08-15, 500 km']   # newest first; the voided one is not there
        assert f"lv {world['suffix']}" not in unquote(link)                                                 # never the driver's name

        rows = _scan_rows(world)
        assert len(rows) == 1 and rows[0]['target_type'] == 'vehicle' and rows[0]['target_id'] == str(world['veh_lv']) and rows[0]['actor_user_id'] is None
        detail = json.loads(rows[0]['detail'])
        assert detail['plate'] == f"THR-lv-{world['suffix']}" and detail['odometer_km'] == 1000.0 and detail['whatsapp'] is True
        assert detail['last_service']['kind'] == 'ENGINE_OIL' and detail['driver_id'] == world['lv']['id']

        # the same card again within two minutes is the same visit: WhatsApp opens, no second line
        assert client.get('/api/v1/public/wallet/scan/' + _code(world, 'lv'), follow_redirects=False).status_code == 302
        assert len(_scan_rows(world)) == 1
        # another vehicle's card is another line; a driver with no vehicle is recorded under the driver
        assert client.get('/api/v1/public/wallet/scan/' + _code(world, 'hv'), follow_redirects=False).status_code == 302
        bare = client.get('/api/v1/public/wallet/scan/' + _code(world, 'none'), follow_redirects=False)
        assert 'Plate: no vehicle linked' in unquote(bare.headers['location']) and 'Last services: none recorded' in unquote(bare.headers['location'])
        assert [row['target_type'] for row in _scan_rows(world)] == ['vehicle', 'vehicle', 'driver']

        # the list on the Workshop Requests page: the company's own people, newest first; never another company's
        seen = client.get(SCANS, headers=staff(client, world['manager_a'])).json()
        assert seen['whatsapp_number_set'] is True and len(seen['scans']) == 3
        first = seen['scans'][-1]
        assert first['plate'] == f"THR-lv-{world['suffix']}" and first['odometer_km'] == 1000.0 and first['whatsapp'] is True
        assert first['last_service'] == {'kind': 'ENGINE_OIL', 'serviced_on': '2026-11-02', 'odometer_km': 900.0}
        assert 'driver_id' not in first and 'ip' not in first
        other = staff(client, world['admin_b'])
        assert client.get(SCANS, headers=other).json()['scans'] == []
        assert client.get(f"{SCANS}?company_id={world['company_a']}", headers=other).status_code == 403
        root = super_admin(client, world)
        assert len(client.get(f"{SCANS}?company_id={world['company_a']}", headers=root).json()['scans']) == 3
        assert client.get(f"{SCANS}?company_id={world['company_b']}", headers=root).json()['scans'] == []
        assert client.get(SCANS).status_code == 401
        assert client.get(SCANS, headers=driver_login(client, world, 'lv')).status_code == 403


def test_a_made_up_code_is_refused_and_without_a_number_the_visit_is_still_recorded(world):
    _set_phones(None)
    with TestClient(app) as client:
        good = _code(world, 'lv')
        for wrong in (f"{world['hv']['id']}-{good.split('-', 1)[1]}", '999999999-AAAAAAAAAAAAAAAAAAAA', 'hello'):
            assert client.get('/api/v1/public/wallet/scan/' + wrong, follow_redirects=False).status_code == 404
        assert _scan_rows(world) == []
        page = client.get('/api/v1/public/wallet/scan/' + good, follow_redirects=False)
        assert page.status_code == 200 and page.headers['content-type'].startswith('text/html')
        assert 'The visit was recorded.' in page.text and f"THR-lv-{world['suffix']}" in page.text and f"lv {world['suffix']}" not in page.text
        rows = _scan_rows(world)
        assert len(rows) == 1 and json.loads(rows[0]['detail'])['whatsapp'] is False
        assert client.get(SCANS, headers=staff(client, world['admin_a'])).json()['whatsapp_number_set'] is False
        # guessing is throttled like a password
        codes = [client.get('/api/v1/public/wallet/scan/guess-guess', follow_redirects=False).status_code for _ in range(14)]
        assert codes[0] == 404 and codes[-1] == 429


def test_the_company_admin_chooses_what_the_card_shows(world):
    feature._loaded, feature._settings = True, made_up_settings()
    path = f"/api/v1/companies/{world['company_a']}/wallet-card"
    card_path = '/api/v1/mobile/wallet/card'

    def card(client, headers):
        reply = client.get(card_path, headers=headers)
        assert reply.status_code == 200, reply.text
        return json.loads(zipfile.ZipFile(io.BytesIO(reply.content)).read('pass.json'))

    with TestClient(app) as client:
        admin, manager, lv = staff(client, world['admin_a']), staff(client, world['manager_a']), driver_login(client, world, 'lv')
        start = client.get(path, headers=manager).json()
        assert start['show'] == {key: True for key in rules.CARD_FIELD_KEYS} and [item['key'] for item in start['catalogue']] == list(rules.CARD_FIELD_KEYS)
        full = card(client, lv)
        plate = f"THR-lv-{world['suffix']}"
        assert plate in json.dumps(full)
        assert full['barcodes'][0]['message'] == 'https://nuqati.example/api/v1/public/wallet/scan/' + _code(world, 'lv')   # the QR is the link

        # the fleet manager only looks; another company's admin is refused; a wrong body is refused
        assert client.put(path, headers=manager, json={'show': {'awards': False}}).status_code == 403
        assert client.put(path, headers=staff(client, world['admin_b']), json={'show': {'awards': False}}).status_code == 403
        assert client.get(path, headers=staff(client, world['admin_b'])).status_code == 403
        assert client.put(path, headers=admin, json={'show': {'name': False}}).status_code == 422
        assert client.put(path, headers=admin, json={'show': {'qr': 'no'}}).status_code == 422
        assert client.get(path).status_code == 401

        saved = client.put(path, headers=admin, json={'show': {'vehicle': False, 'qr': False}})
        assert saved.status_code == 200, saved.text
        assert saved.json()['show'] == {'score': True, 'vehicle': False, 'service': True, 'awards': True, 'qr': False}
        hidden = card(client, lv)
        assert plate not in json.dumps(hidden) and 'barcodes' not in hidden and hidden['generic']['headerFields']   # the score stays
        # one switch at a time keeps the others; the Super Admin may choose for any company; each change is in the audit log
        again = client.put(path, headers=super_admin(client, world), json={'show': {'vehicle': True}}).json()['show']
        assert again['vehicle'] is True and again['qr'] is False
        with SessionLocal() as db:
            audits = db.execute(text("SELECT detail FROM security_audit WHERE action = 'wallet_card.fields_update' AND company_id = :c ORDER BY id"),
                                {'c': world['company_a']}).scalars().all()
        assert [json.loads(detail)['changed'] for detail in audits] == [{'vehicle': False, 'qr': False}, {'vehicle': True}]


def test_only_the_newest_card_of_an_active_driver_answers_and_a_card_scanned_again_and_again_is_slowed(world):
    _set_phones(json.dumps({'manager': '0551234567', 'mechanic': '', 'electrician': '', 'towing': ''}))
    feature._loaded, feature._settings = True, made_up_settings()
    with TestClient(app) as client:
        lv = driver_login(client, world, 'lv')
        first = _code(world, 'lv')
        assert client.get('/api/v1/mobile/wallet/card', headers=lv).status_code == 200          # a new card: number 2
        assert _version(world, 'lv') == 2
        old = client.get('/api/v1/public/wallet/scan/' + first, follow_redirects=False)
        assert old.status_code == 200 and 'replaced by a newer one' in old.text and 'THR-' not in old.text and 'wa.me' not in old.text
        assert client.get('/api/v1/public/wallet/scan/' + _code(world, 'lv'), follow_redirects=False).status_code == 302
        # a driver no longer active: nothing
        with SessionLocal() as db:
            db.execute(text("UPDATE drivers SET status = 'inactive' WHERE id = :d"), {'d': world['hv']['id']})
            db.commit()
        try:
            assert client.get('/api/v1/public/wallet/scan/' + _code(world, 'hv'), follow_redirects=False).status_code == 404
        finally:
            with SessionLocal() as db:
                db.execute(text("UPDATE drivers SET status = 'active' WHERE id = :d"), {'d': world['hv']['id']})
                db.commit()
        # at most six recorded scans of one card in an hour; after that a page without the vehicle's details
        with SessionLocal() as db:
            for _ in range(rules.SCAN_HOURLY_LIMIT):
                db.execute(text("""INSERT INTO security_audit (action, outcome, company_id, target_type, target_id, detail)
                                   VALUES ('wallet_card.scan', 'success', :c, 'vehicle', :t, '{}')"""),
                           {'c': world['company_a'], 't': str(world['veh_lv'])})
            db.commit()
        slowed = client.get('/api/v1/public/wallet/scan/' + _code(world, 'lv'), follow_redirects=False)
        assert slowed.status_code == 200 and 'many times' in slowed.text and 'THR-' not in slowed.text
        assert len(_scan_rows(world)) == rules.SCAN_HOURLY_LIMIT + 1
