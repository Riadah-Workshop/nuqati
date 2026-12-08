"""Live checks of the apps' error reports on a real PostgreSQL database: a phone reports, the same error counts, support finds it by
its reference and resolves it, nobody else can read it. Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_app_errors_postgres.py

Skipped when the variable is not set."""
import base64
import io
import os
import zipfile

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.models import User  # noqa: E402
from test_class_thresholds_postgres import PASSWORD, SessionLocal, app, driver_login, fresh_throttle, staff, world as class_world  # noqa: E402,F401

SEND = '/api/v1/mobile/app-errors'
LIST = '/api/v1/maintenance/mobile-diagnostics/app-errors'
REPORT = {'app': 'driver', 'kind': 'flutter', 'message': 'RangeError: index 5 for driver 2345678901 sara@example.com',
          'stack': '#0 List.[] (dart:core-patch/growable_array.dart:264:36)\n#1 _HomeState.build (package:nuqati_driver/main.dart:4510:20)',
          'screen': 'home', 'reference': 'E-7KQ2M9', 'platform': 'android', 'app_version': '1.0.0+412', 'os_version': 'Android 15'}


@pytest.fixture
def world(class_world):
    companies = [class_world['company_a'], class_world['company_b']]
    yield class_world
    with SessionLocal() as db:
        db.execute(text('DELETE FROM app_error_reports WHERE account_company = ANY(:c)'), {'c': companies})
        db.commit()


def super_admin(client, world):
    """A Super Admin (support) made for this test; the world removes it with its other accounts."""
    with SessionLocal() as db:
        user = User(company_id=None, role='super_admin', full_name=f'Support {world["suffix"]}', email=f'support-{world["suffix"]}@test.invalid',
                    password_hash=hash_password(PASSWORD), is_active=True)
        db.add(user)
        db.commit()
        world['user_ids'].append(user.id)
        email = user.email
    return staff(client, {'email': email})


def test_a_phone_reports_support_finds_it_by_reference_and_resolves_it(world):
    with TestClient(app) as client:
        lv, admin = driver_login(client, world, 'lv'), staff(client, world['admin_a'])
        support = super_admin(client, world)
        if True:
            assert client.post(SEND, json={'reports': [REPORT]}).status_code in (401, 403), 'a phone that is not signed in reports nothing'
            first = client.post(SEND, json={'reports': [REPORT]}, headers=lv)
            assert first.status_code == 200, first.text
            assert first.json() == {'accepted': 1, 'references': ['E-7KQ2M9']}
            # the same error again, from a line that moved, with its own reference: one line that counts, the first reference is kept
            again = client.post(SEND, json={'reports': [{**REPORT, 'reference': 'E-ABCDEF', 'count': 4, 'stack': REPORT['stack'].replace(':4510:20', ':4600:3')}]}, headers=lv)
            assert again.json() == {'accepted': 1, 'references': ['E-7KQ2M9']}
            # a manager's phone reports too; an empty report is ignored
            mixed = client.post(SEND, json={'reports': [{**REPORT, 'app': 'manager', 'reference': 'E-MMMMMM'}, {**REPORT, 'app': 'web'}]}, headers=admin)
            assert mixed.json()['accepted'] == 1 and mixed.json()['references'][1] is None
            assert client.post(SEND, json={'reports': [REPORT] * 11}, headers=lv).status_code == 422

            for other in (admin, lv, staff(client, world['manager_a'])):
                assert client.get(LIST, headers=other).status_code == 403, "only support reads the reports"
            found = client.get(f'{LIST}?q=e-7kq2m9', headers=support)
            assert found.status_code == 200, found.text
            rows = found.json()['reports']
            assert len(rows) == 1 and rows[0]['occurrences'] == 5 and rows[0]['app'] == 'driver' and rows[0]['user_role'] == 'driver'
            assert '2345678901' not in rows[0]['message'] and 'sara@example.com' not in rows[0]['message'] and '<number>' in rows[0]['message']
            assert {r['app'] for r in client.get(LIST, headers=support).json()['reports'] if r['reference'] in ('E-7KQ2M9', 'E-MMMMMM')} == {'driver', 'manager'}
            assert [r['reference'] for r in client.get(f'{LIST}?app=manager&q=RangeError', headers=support).json()['reports'] if r['reference'] == 'E-MMMMMM'] == ['E-MMMMMM']

            report_id = rows[0]['id']
            assert client.post(f'{LIST}/{report_id}/resolve', json={'note': 'Fixed in 1.0.1'}, headers=admin).status_code == 403
            assert client.post(f'{LIST}/{report_id}/resolve', json={'note': 'Fixed in 1.0.1'}, headers=support).json() == {'id': report_id, 'resolved': True}
            assert client.get(f'{LIST}?q=E-7KQ2M9', headers=support).json()['reports'] == [], 'a resolved report leaves the open list'
            done = client.get(f'{LIST}?state=resolved&q=E-7KQ2M9', headers=support).json()['reports']
            assert done[0]['resolution_note'] == 'Fixed in 1.0.1' and done[0]['resolved_at']
            # the same error after it was resolved is a new line: it came back
            back = client.post(SEND, json={'reports': [{**REPORT, 'reference': 'E-NEWNEW'}]}, headers=lv)
            assert back.json()['references'] == ['E-NEWNEW']
            assert client.post(f'{LIST}/999999999/resolve', json={}, headers=support).status_code == 404
            # reports older than 90 days go when the next one arrives
            with SessionLocal() as db:
                db.execute(text("UPDATE app_error_reports SET last_seen = now() - interval '91 days' WHERE reference = 'E-MMMMMM'"))
                db.commit()
            client.post(SEND, json={'reports': [{**REPORT, 'reference': 'E-NEWNEW'}]}, headers=lv)
            assert client.get(f'{LIST}?state=all&q=E-MMMMMM', headers=support).json()['reports'] == []


def test_a_sheet_that_unpacks_too_large_is_refused(world):
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('xl/sharedStrings.xml', b'A' * 25_000_000)
    assert len(packed.getvalue()) < 100_000, 'small on the wire'
    with TestClient(app) as client:
        reply = client.post('/api/v1/fleet/phase4/zones/import', headers=staff(client, world['admin_a']),
                            json={'filename': 'zones.xlsx', 'content_b64': base64.b64encode(packed.getvalue()).decode()})
        assert reply.status_code == 422 and 'too large when opened' in reply.json()['detail']
