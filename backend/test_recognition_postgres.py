"""Live checks of monthly driver recognition on a real PostgreSQL database, from real trips and events through the official
monthly report: ranking and ties, who is not eligible and why, exclusions, publishing, certificates, revoking, the honour roll
drivers see (and the name opt-out), announcing the best driver, Flexible RAG direction, company separation and audit.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_recognition_postgres.py

Skipped when the variable is not set.

The data (all in January 2026, a month that is over; December 2025 is the month before it). With the default 100-point score
and 500 km, each harsh-braking event costs 0.4 points:
    alpha    0 events          -> 100, penalty 0.0     rank 1
    bravo    1 event           -> 100, penalty 0.4     rank 2  (same shown score as alpha: the exact penalty decides)
    charlie  3 events          ->  99, penalty 1.2     rank 3
    delta   10 events          ->  96, penalty 4.0     rank 4  (December: 40 events, penalty 16.0 -> most improved)
    echo     200 km only                               not eligible: distance
    foxtrot  500 km on 6 days                          not eligible: active_days
    golf     inactive driver                           not eligible: inactive
    hotel    no trips                                  not eligible: no_score
"""
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import pytest

URL = os.getenv('NUQATI_TEST_DATABASE_URL', '')
if not URL:
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)
if not URL.startswith('postgresql+') or 'test' not in urlsplit(URL).path.lower():
    raise RuntimeError('Refusing to run against a URL that is not a PostgreSQL TEST database')

os.environ['DATABASE_URL'] = URL
os.environ.setdefault('NUQATI_AUTH_SECRET', 'security-runtime-test-secret-only-2026-rotate')
for _name in ('NUQATI_MFA_KEY', 'NUQATI_MFA_KEY_PREVIOUS', 'NUQATI_MFA_REQUIRED_ROLES'):
    os.environ.pop(_name, None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from app import migrate  # noqa: E402
assert migrate.main(['upgrade']) == 0, 'migrations failed on the test database'
from app.main import app  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import (Company, Driver, DriverAccount, DriverDeviceSession, DriverMetadata, DrivingEvent, Trip, User,  # noqa: E402
                        Vehicle)

PASSWORD = 'RecognitionTestPassword2026'
MONTH = '2026-01'
CERT = re.compile(r'^NQ-[2-9A-HJKMNP-TV-Z]{4}-[2-9A-HJKMNP-TV-Z]{4}-[2-9A-HJKMNP-TV-Z]{4}$')
UTC = timezone.utc


def digits(count):
    return ''.join(str(secrets.randbelow(10)) for _ in range(count))


@pytest.fixture
def world():
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'user_ids': [], 'driver_ids': []}
    with SessionLocal() as db:
        company_a, company_b = Company(name='Recognition A ' + suffix), Company(name='Recognition B ' + suffix)
        db.add_all([company_a, company_b])
        db.flush()
        out['company_a'], out['company_b'] = company_a.id, company_b.id
        vehicle_a = Vehicle(company_id=company_a.id, plate_number='REC-A-' + suffix, make_model='Test')
        vehicle_b = Vehicle(company_id=company_b.id, plate_number='REC-B-' + suffix, make_model='Test')
        db.add_all([vehicle_a, vehicle_b])
        db.flush()
        out['vehicles'] = [vehicle_a.id, vehicle_b.id]

        def staff(company, role, tag):
            user = User(company_id=company.id, role=role, full_name=f'{tag} {suffix}', email=f'{tag}-{suffix}@test.invalid',
                        password_hash=hash_password(PASSWORD), is_active=True)
            db.add(user)
            db.flush()
            out['user_ids'].append(user.id)
            out[tag] = {'id': user.id, 'email': user.email}

        staff(company_a, 'fleet_manager', 'manager_a')
        staff(company_a, 'representative', 'rep_a')
        staff(company_b, 'fleet_manager', 'manager_b')

        def driver(company, vehicle_id, tag, *, account, status='active', jan=None, dec=None):
            """jan / dec: (trips, km per trip, distinct days, harsh-braking events) or None."""
            row = Driver(company_id=company.id, full_name=f'{tag.capitalize()} {suffix}', phone='+9665' + digits(8), status=status)
            db.add(row)
            db.flush()
            out['driver_ids'].append(row.id)
            iqama = '1' + digits(9)
            db.add(DriverMetadata(driver_id=row.id, id_number=iqama, site_name='North'))
            out[tag] = {'id': row.id, 'iqama': iqama, 'name': row.full_name}
            if account:
                user = User(company_id=company.id, role='driver', full_name=row.full_name, email=f'{tag}-{suffix}@test.invalid',
                            password_hash=hash_password(PASSWORD), is_active=True)
                db.add(user)
                db.flush()
                db.add(DriverAccount(driver_id=row.id, user_id=user.id))
                out['user_ids'].append(user.id)
            for (year, month), spec in (((2026, 1), jan), ((2025, 12), dec)):
                if not spec:
                    continue
                trips, km, days, events = spec
                created = []
                for n in range(trips):
                    start = datetime(year, month, 1 + n % days, 8, 0, tzinfo=UTC) + timedelta(minutes=n)
                    trip = Trip(company_id=company.id, driver_id=row.id, vehicle_id=vehicle_id, started_at=start,
                                ended_at=start + timedelta(minutes=30), distance_km=km, status='completed')
                    db.add(trip)
                    created.append(trip)
                db.flush()
                for n in range(events):
                    trip = created[n % len(created)]
                    db.add(DrivingEvent(company_id=company.id, driver_id=row.id, trip_id=trip.id, event_type='harsh_braking',
                                        value=4.0, recorded_at=trip.started_at + timedelta(minutes=5)))

        driver(company_a, vehicle_a.id, 'alpha', account=True, jan=(10, 50, 10, 0))
        driver(company_a, vehicle_a.id, 'bravo', account=True, jan=(10, 50, 10, 1))
        driver(company_a, vehicle_a.id, 'charlie', account=True, jan=(10, 50, 10, 3), dec=(10, 50, 10, 5))
        driver(company_a, vehicle_a.id, 'delta', account=True, jan=(10, 50, 10, 10), dec=(10, 50, 10, 40))
        driver(company_a, vehicle_a.id, 'echo', account=False, jan=(8, 25, 8, 0))
        driver(company_a, vehicle_a.id, 'foxtrot', account=False, jan=(10, 50, 6, 0))
        driver(company_a, vehicle_a.id, 'golf', account=False, status='inactive', jan=(10, 50, 10, 0))
        driver(company_a, vehicle_a.id, 'hotel', account=False)
        driver(company_b, vehicle_b.id, 'other', account=True, jan=(10, 50, 10, 0))
        db.commit()
    yield out
    with SessionLocal() as db:
        ids = {'a': out['company_a'], 'b': out['company_b']}
        db.execute(text('DELETE FROM app_settings WHERE key IN (:ka, :kb)'),
                   {'ka': f"flexible_rag_policy:{ids['a']}", 'kb': f"flexible_rag_policy:{ids['b']}"})
        db.execute(text('DELETE FROM announcements WHERE company_id IN (:a, :b)'), {'a': ids['a'], 'b': ids['b']})
        db.execute(text('DELETE FROM driving_events WHERE company_id IN (:a, :b)'), {'a': ids['a'], 'b': ids['b']})
        db.execute(text('DELETE FROM trips WHERE company_id IN (:a, :b)'), {'a': ids['a'], 'b': ids['b']})
        # creating a vehicle also creates its default maintenance schedules (and a service may add odometer readings)
        db.execute(text('DELETE FROM maintenance_schedules WHERE vehicle_id = ANY(:v)'), {'v': out['vehicles']})
        db.execute(text('DELETE FROM odometer_readings WHERE vehicle_id = ANY(:v)'), {'v': out['vehicles']})
        db.execute(text('DELETE FROM vehicles WHERE id = ANY(:v)'), {'v': out['vehicles']})
        for driver_id in out['driver_ids']:
            db.execute(text('DELETE FROM driver_accounts WHERE driver_id=:d'), {'d': driver_id})
            db.execute(text('DELETE FROM driver_metadata WHERE driver_id=:d'), {'d': driver_id})
        for user_id in out['user_ids']:
            session = db.get(DriverDeviceSession, user_id)
            if session:
                db.delete(session)
        db.flush()
        for user_id in out['user_ids']:
            db.delete(db.get(User, user_id))
        db.flush()
        for driver_id in out['driver_ids']:
            db.delete(db.get(Driver, driver_id))
        db.flush()
        for company_id in ids.values():
            db.delete(db.get(Company, company_id))
        db.commit()


@pytest.fixture(autouse=True)
def fresh_throttle():
    with SessionLocal() as db:
        db.execute(text('DELETE FROM auth_attempt_buckets'))
        db.commit()


def staff(client, who):
    reply = client.post('/api/v1/auth/login', json={'email': who['email'], 'password': PASSWORD})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def driver_login(client, world, tag):
    reply = client.post('/api/v1/auth/driver-iqama-login',
                        json={'iqama': world[tag]['iqama'], 'password': PASSWORD, 'device_id': f'recognition-test-phone-{tag}-{world["suffix"]}-2026'})
    assert reply.status_code == 200, reply.text
    return {'Authorization': 'Bearer ' + reply.json()['access_token']}


def preview(client, headers, month=MONTH):
    reply = client.get('/api/v1/recognition/preview', params={'month': month}, headers=headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


def by_tag(world, data):
    names = {world[t]['id']: t for t in ('alpha', 'bravo', 'charlie', 'delta', 'echo', 'foxtrot', 'golf', 'hotel')}
    return {names[e['driver_id']]: e for e in data['entries'] if e['driver_id'] in names}


def publish(client, headers, month=MONTH, fingerprint=None):
    fingerprint = fingerprint or preview(client, headers, month)['fingerprint']
    return client.post(f'/api/v1/recognition/{month}/publish', json={'fingerprint': fingerprint}, headers=headers)


def awards_in_db(world):
    with SessionLocal() as db:
        return db.execute(text("""SELECT a.driver_id, a.kind, a.rank, a.certificate_no, a.revoked_at FROM recognition_awards a
                                    JOIN recognition_periods p ON p.id = a.period_id
                                   WHERE p.company_id = :c ORDER BY a.kind, a.rank, a.driver_id"""), {'c': world['company_a']}).mappings().all()


def inbox(client, headers):
    reply = client.get('/api/v1/mobile/inbox', headers=headers)
    assert reply.status_code == 200, reply.text
    return reply.json()


# ---- the ranking ----------------------------------------------------------------------------------------------------

def test_the_ranking_uses_the_report_figures_and_separates_equal_scores_by_the_exact_penalty(world):
    with TestClient(app) as client:
        data = preview(client, staff(client, world['manager_a']))
        entries = by_tag(world, data)
        assert data['score_model'] == 'legacy_100' and data['score_direction'] == 'higher_is_better'
        assert entries['alpha']['score'] == entries['bravo']['score'] == 100, 'rounded scores are equal'
        assert [entries[t]['rank'] for t in ('alpha', 'bravo', 'charlie', 'delta')] == [1, 2, 3, 4]
        assert entries['charlie']['score'] == 99 and entries['delta']['score'] == 96
        assert data['rules']['min_distance_km'] == 300 and data['rules']['min_active_days'] == 8
        assert data['published'] is False and data['can_publish'] is True and re.fullmatch(r'[0-9a-f]{32}', data['fingerprint'])


def test_drivers_who_do_not_qualify_are_listed_with_the_reason(world):
    with TestClient(app) as client:
        entries = by_tag(world, preview(client, staff(client, world['manager_a'])))
        assert {t: (entries[t]['eligible'], entries[t]['reason'], entries[t]['rank']) for t in ('echo', 'foxtrot', 'golf', 'hotel')} == {
            'echo': (False, 'distance', None), 'foxtrot': (False, 'active_days', None),
            'golf': (False, 'inactive', None), 'hotel': (False, 'no_score', None)}
        assert [e['name'] for e in preview(client, staff(client, world['manager_a']))['entries']][:4] == [world[t]['name'] for t in ('alpha', 'bravo', 'charlie', 'delta')]


def test_the_most_improved_driver_is_found_against_their_own_previous_month(world):
    with TestClient(app) as client:
        data = preview(client, staff(client, world['manager_a']))
        assert [e['driver_id'] for e in data['most_improved']] == [world['delta']['id']]


def test_another_company_never_appears_and_cannot_peek(world):
    with TestClient(app) as client:
        data = preview(client, staff(client, world['manager_a']))
        assert world['other']['id'] not in {e['driver_id'] for e in data['entries']}
        theirs = preview(client, staff(client, world['manager_b']))
        assert [e['driver_id'] for e in theirs['entries']] == [world['other']['id']] and theirs['entries'][0]['rank'] == 1


def test_only_company_managers_can_review_and_nobody_without_a_login(world):
    with TestClient(app) as client:
        for headers in (staff(client, world['rep_a']), driver_login(client, world, 'alpha')):
            assert client.get('/api/v1/recognition/preview', params={'month': MONTH}, headers=headers).status_code == 403
            assert client.get('/api/v1/recognition/periods', headers=headers).status_code == 403
        assert client.get('/api/v1/recognition/preview', params={'month': MONTH}).status_code == 401
        assert client.get('/api/v1/recognition/preview', params={'month': '2026-13'}, headers=staff(client, world['manager_a'])).status_code == 422


def test_flexible_rag_ranks_the_lowest_score_first(world):
    policy = {'enabled': True, 'events': [{'kind': 'harsh_braking', 'score_on': 'occurrence', 'weight': 1.0, 'amber_min': 2, 'amber_max': 5}],
              'overall_amber_min': 2, 'overall_amber_max': 5, 'distance_unit_km': 100, 'minimum_distance_km': 20, 'aggregation': 'sum'}
    with SessionLocal() as db:
        db.execute(text('INSERT INTO app_settings (key, value) VALUES (:k, :v)'),
                   {'k': f"flexible_rag_policy:{world['company_a']}", 'v': json.dumps(policy)})
        db.commit()
    with TestClient(app) as client:
        data = preview(client, staff(client, world['manager_a']))
        entries = by_tag(world, data)
        assert data['score_model'] == 'flexible_rag' and data['score_direction'] == 'lower_is_better'
        assert (entries['alpha']['score'], entries['bravo']['score'], entries['delta']['score']) == (0.0, 0.2, 2.0)
        assert [entries[t]['rank'] for t in ('alpha', 'bravo', 'charlie', 'delta')] == [1, 2, 3, 4]
        assert [e['driver_id'] for e in data['most_improved']] == [world['delta']['id']]


# ---- exclusions -----------------------------------------------------------------------------------------------------

def test_excluding_a_driver_needs_a_reason_and_moves_the_others_up(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        url = f'/api/v1/recognition/{MONTH}/exclude'
        assert client.post(url, json={'driver_id': world['alpha']['id'], 'reason': '   '}, headers=headers).status_code == 422
        assert client.post(url, json={'driver_id': world['other']['id'], 'reason': 'x'}, headers=headers).status_code == 404
        assert client.post(url, json={'driver_id': 999999999, 'reason': 'x'}, headers=headers).status_code == 404
        before = preview(client, headers)['fingerprint']
        assert client.post(url, json={'driver_id': world['alpha']['id'], 'reason': 'Under investigation'}, headers=headers).status_code == 200
        data = preview(client, headers)
        entries = by_tag(world, data)
        assert (entries['alpha']['eligible'], entries['alpha']['reason'], entries['alpha']['exclusion_reason']) == (False, 'excluded', 'Under investigation')
        assert entries['bravo']['rank'] == 1 and data['fingerprint'] != before
        assert client.post(f'/api/v1/recognition/{MONTH}/include', json={'driver_id': world['alpha']['id']}, headers=headers).status_code == 200
        again = preview(client, headers)
        assert by_tag(world, again)['alpha']['rank'] == 1 and again['fingerprint'] == before


def test_another_company_cannot_exclude_my_driver(world):
    with TestClient(app) as client:
        reply = client.post(f'/api/v1/recognition/{MONTH}/exclude', json={'driver_id': world['alpha']['id'], 'reason': 'x'},
                            headers=staff(client, world['manager_b']))
        assert reply.status_code == 404
        assert by_tag(world, preview(client, staff(client, world['manager_a'])))['alpha']['rank'] == 1


# ---- publishing -----------------------------------------------------------------------------------------------------

def test_publishing_freezes_the_result_and_gives_certificates_to_the_first_three_and_the_most_improved(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        reply = publish(client, headers)
        assert reply.status_code == 200 and reply.json()['awards'] == 5, reply.text
        rows = awards_in_db(world)
        ranked = [r for r in rows if r['kind'] == 'rank']
        assert [(r['driver_id'], r['rank'], bool(r['certificate_no'])) for r in ranked] == [
            (world['alpha']['id'], 1, True), (world['bravo']['id'], 2, True), (world['charlie']['id'], 3, True), (world['delta']['id'], 4, False)]
        improved = [r for r in rows if r['kind'] == 'most_improved']
        assert [r['driver_id'] for r in improved] == [world['delta']['id']] and improved[0]['certificate_no']
        numbers = [r['certificate_no'] for r in rows if r['certificate_no']]
        assert len(numbers) == len(set(numbers)) == 4 and all(CERT.match(n) for n in numbers)
        assert preview(client, headers)['published'] is True and preview(client, headers)['can_publish'] is False


def test_the_months_figures_do_not_change_after_publishing(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        publish(client, headers)
        with SessionLocal() as db:
            db.execute(text('DELETE FROM driving_events WHERE driver_id = :d'), {'d': world['delta']['id']})
            db.commit()
        detail = client.get(f'/api/v1/recognition/{MONTH}', headers=headers).json()
        delta = next(a for a in detail['awards'] if a['driver_id'] == world['delta']['id'] and a['kind'] == 'rank')
        assert delta['rank'] == 4 and delta['score'] == 96.0, 'the published result is a snapshot'
        assert detail['rules']['min_distance_km'] == 300 and detail['score_direction'] == 'higher_is_better'


def test_publishing_is_refused_when_the_figures_changed_since_the_review(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        reviewed = preview(client, headers)['fingerprint']
        with SessionLocal() as db:
            trip_id = db.execute(text('SELECT id FROM trips WHERE driver_id = :d ORDER BY id LIMIT 1'), {'d': world['alpha']['id']}).scalar_one()
            db.execute(text("INSERT INTO driving_events (company_id, driver_id, trip_id, event_type, value, recorded_at) "
                            "VALUES (:c, :d, :t, 'harsh_braking', 4, :at)"),
                       {'c': world['company_a'], 'd': world['alpha']['id'], 't': trip_id, 'at': datetime(2026, 1, 2, 8, 10, tzinfo=UTC)})
            db.commit()
        reply = publish(client, headers, fingerprint=reviewed)
        assert reply.status_code == 409 and 'changed' in reply.json()['detail']
        assert awards_in_db(world) == []
        assert publish(client, headers).status_code == 200, 'reviewing again gives a fresh fingerprint'


def test_a_month_is_published_once_and_exclusions_are_then_locked(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        assert publish(client, headers).status_code == 200
        assert publish(client, headers).status_code == 409
        assert client.post(f'/api/v1/recognition/{MONTH}/exclude', json={'driver_id': world['bravo']['id'], 'reason': 'late'}, headers=headers).status_code == 409
        assert client.post(f'/api/v1/recognition/{MONTH}/include', json={'driver_id': world['bravo']['id']}, headers=headers).status_code == 409


def test_a_month_that_is_not_over_cannot_be_published(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        data = preview(client, headers, '2099-01')
        assert data['can_publish'] is False and data['entries'][0]['eligible'] is False
        reply = client.post('/api/v1/recognition/2099-01/publish', json={'fingerprint': data['fingerprint']}, headers=headers)
        assert reply.status_code == 422 and 'can be published from' in reply.json()['detail']


def test_a_month_with_nobody_eligible_cannot_be_published(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        data = preview(client, headers, '2025-11')
        reply = client.post('/api/v1/recognition/2025-11/publish', json={'fingerprint': data['fingerprint']}, headers=headers)
        assert reply.status_code == 422 and 'nothing to publish' in reply.json()['detail']


def test_only_a_manager_of_the_company_can_publish(world):
    with TestClient(app) as client:
        fingerprint = preview(client, staff(client, world['manager_a']))['fingerprint']
        for headers in (staff(client, world['rep_a']), driver_login(client, world, 'alpha')):
            assert client.post(f'/api/v1/recognition/{MONTH}/publish', json={'fingerprint': fingerprint}, headers=headers).status_code == 403
        theirs = client.post(f'/api/v1/recognition/{MONTH}/publish', json={'fingerprint': fingerprint}, headers=staff(client, world['manager_b']))
        assert theirs.status_code in (409, 422), 'company B reviews and publishes only its own month'
        assert awards_in_db(world) == []


def test_the_published_month_and_the_list_for_managers(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        assert client.get(f'/api/v1/recognition/{MONTH}', headers=headers).status_code == 404
        publish(client, headers)
        detail = client.get(f'/api/v1/recognition/{MONTH}', headers=headers).json()
        first = detail['awards'][0]
        assert (first['name'], first['rank'], first['medal'], first['hide_name']) == (world['alpha']['name'], 1, 'gold', False)
        assert CERT.match(first['certificate_no']) and [a['medal'] for a in detail['awards'][:4]] == ['gold', 'silver', 'bronze', None]
        listed = client.get('/api/v1/recognition/periods', headers=headers).json()['items']
        assert [(p['month'], p['winners']) for p in listed] == [(MONTH, world['alpha']['name'])]
        assert client.get(f'/api/v1/recognition/{MONTH}', headers=staff(client, world['manager_b'])).status_code == 404


def test_the_audit_trail_records_the_steps_but_not_names_or_reasons(world):
    secret = 'REASON-' + secrets.token_hex(6)
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        client.post(f'/api/v1/recognition/{MONTH}/exclude', json={'driver_id': world['golf']['id'], 'reason': secret}, headers=headers)
        client.post(f'/api/v1/recognition/{MONTH}/include', json={'driver_id': world['golf']['id']}, headers=headers)
        publish(client, headers)
        with SessionLocal() as db:
            rows = db.execute(text("SELECT action, actor_user_id, company_id, target_id, detail FROM security_audit WHERE action LIKE 'recognition.%' "
                                   "AND company_id = :c ORDER BY id"), {'c': world['company_a']}).mappings().all()
            everything = db.execute(text("SELECT coalesce(string_agg(coalesce(detail, ''), ' '), '') FROM security_audit")).scalar_one()
        assert [r['action'] for r in rows] == ['recognition.exclude', 'recognition.include', 'recognition.publish']
        assert all(r['actor_user_id'] == world['manager_a']['id'] and r['target_id'] == MONTH for r in rows)
        assert '"ranked":4' in rows[2]['detail'] and '"most_improved":1' in rows[2]['detail']
        assert secret not in everything and world['alpha']['name'] not in everything


# ---- revoking -------------------------------------------------------------------------------------------------------

def test_revoking_needs_a_reason_hides_the_award_from_drivers_and_keeps_the_record(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        publish(client, headers)
        award = next(a for a in client.get(f'/api/v1/recognition/{MONTH}', headers=headers).json()['awards'] if a['rank'] == 3)
        url = f"/api/v1/recognition/awards/{award['id']}/revoke"
        assert client.post(url, json={'reason': ' '}, headers=headers).status_code == 422
        assert client.post(url, json={'reason': 'Awarded by mistake'}, headers=headers).json()['status'] == 'revoked'
        assert client.post(url, json={'reason': 'again'}, headers=headers).status_code == 200
        charlie = driver_login(client, world, 'charlie')
        mine = client.get('/api/v1/mobile/recognition', headers=charlie).json()
        assert mine['mine'] == [] and [i['rank'] for i in mine['latest']['items'] if i['kind'] == 'rank'] == [1, 2, 4]
        stored = client.get(f'/api/v1/recognition/{MONTH}', headers=headers).json()['awards']
        revoked = next(a for a in stored if a['id'] == award['id'])
        assert revoked['revoked_at'] and revoked['revoke_reason'] == 'Awarded by mistake'
        assert client.post(url, json={'reason': 'x'}, headers=staff(client, world['manager_b'])).status_code in (403, 404)
        assert client.post('/api/v1/recognition/awards/999999999/revoke', json={'reason': 'x'}, headers=headers).status_code == 404


# ---- what drivers see -----------------------------------------------------------------------------------------------

def test_a_driver_sees_the_honour_roll_and_only_their_own_certificate_number(world):
    with TestClient(app) as client:
        publish(client, staff(client, world['manager_a']))
        data = client.get('/api/v1/mobile/recognition', headers=driver_login(client, world, 'bravo')).json()
        assert data['months'] == [MONTH] and data['latest']['month'] == MONTH and data['latest']['score_direction'] == 'higher_is_better'
        roll = [i for i in data['latest']['items'] if i['kind'] == 'rank']
        assert [(i['rank'], i['medal'], i['is_me']) for i in roll] == [(1, 'gold', False), (2, 'silver', True), (3, 'bronze', False), (4, None, False)]
        assert [i['name'] for i in roll] == [world[t]['name'] for t in ('alpha', 'bravo', 'charlie', 'delta')]
        assert [bool(i['certificate_no']) for i in roll] == [False, True, False, False], 'a certificate number is private to its owner'
        assert [(a['month'], a['rank'], a['medal'], a['has_certificate']) for a in data['mine']] == [(MONTH, 2, 'silver', True)]
        assert CERT.match(data['mine'][0]['certificate_no'])


def test_a_driver_with_two_awards_sees_both(world):
    with TestClient(app) as client:
        publish(client, staff(client, world['manager_a']))
        mine = client.get('/api/v1/mobile/recognition', headers=driver_login(client, world, 'delta')).json()['mine']
        assert sorted((a['kind'], a['has_certificate']) for a in mine) == [('most_improved', True), ('rank', False)]


def test_a_driver_can_hide_their_name_from_the_other_drivers_but_not_from_themselves_or_the_managers(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        publish(client, manager)
        bravo, alpha = driver_login(client, world, 'bravo'), driver_login(client, world, 'alpha')
        assert client.get('/api/v1/mobile/recognition/preferences', headers=bravo).json() == {'hide_name': False}
        assert client.put('/api/v1/mobile/recognition/preferences', json={'hide_name': True}, headers=bravo).json() == {'hide_name': True}
        seen_by_alpha = client.get(f'/api/v1/mobile/recognition/{MONTH}', headers=alpha).json()['items']
        assert [(i['rank'], i['name'], i['name_hidden']) for i in seen_by_alpha if i['kind'] == 'rank'][:3] == [
            (1, world['alpha']['name'], False), (2, None, True), (3, world['charlie']['name'], False)]
        seen_by_bravo = client.get(f'/api/v1/mobile/recognition/{MONTH}', headers=bravo).json()['items']
        assert next(i for i in seen_by_bravo if i['rank'] == 2)['name'] == world['bravo']['name']
        detail = client.get(f'/api/v1/recognition/{MONTH}', headers=manager).json()['awards']
        assert next(a for a in detail if a['rank'] == 2)['name'] == world['bravo']['name']
        assert client.put('/api/v1/mobile/recognition/preferences', json={'hide_name': False}, headers=bravo).json() == {'hide_name': False}
        assert next(i for i in client.get(f'/api/v1/mobile/recognition/{MONTH}', headers=alpha).json()['items'] if i['rank'] == 2)['name'] == world['bravo']['name']
        with SessionLocal() as db:
            logged = db.execute(text("SELECT detail FROM security_audit WHERE action = 'recognition.name_preference' AND company_id = :c ORDER BY id"),
                                {'c': world['company_a']}).scalars().all()
        assert logged == ['{"hide_name":true}', '{"hide_name":false}']


def test_nothing_is_visible_to_drivers_before_publishing_or_from_another_company(world):
    with TestClient(app) as client:
        alpha = driver_login(client, world, 'alpha')
        assert client.get('/api/v1/mobile/recognition', headers=alpha).json()['latest'] is None
        assert client.get(f'/api/v1/mobile/recognition/{MONTH}', headers=alpha).status_code == 404
        publish(client, staff(client, world['manager_a']))
        other = driver_login(client, world, 'other')
        data = client.get('/api/v1/mobile/recognition', headers=other).json()
        assert data['latest'] is None and data['months'] == [] and data['mine'] == []
        assert client.get(f'/api/v1/mobile/recognition/{MONTH}', headers=other).status_code == 404
        assert client.get('/api/v1/mobile/recognition/2026-13', headers=alpha).status_code == 422


def test_staff_cannot_use_the_driver_recognition_endpoints(world):
    with TestClient(app) as client:
        headers = staff(client, world['manager_a'])
        assert client.get('/api/v1/mobile/recognition', headers=headers).status_code == 403
        assert client.put('/api/v1/mobile/recognition/preferences', json={'hide_name': True}, headers=headers).status_code == 403


# ---- announcing the best driver -------------------------------------------------------------------------------------

def test_the_manager_can_announce_the_best_driver_to_everyone_whenever_wanted(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        assert client.post(f'/api/v1/recognition/{MONTH}/announce', json={}, headers=manager).status_code == 404
        publish(client, manager)
        draft = client.get(f'/api/v1/recognition/{MONTH}/announce-draft', headers=manager).json()
        assert world['alpha']['name'] in draft['body'] and 'January 2026' in draft['title'] and not draft['names_hidden']
        first = client.post(f'/api/v1/recognition/{MONTH}/announce', json={'audience': 'all'}, headers=manager)
        assert first.status_code == 200 and first.json()['recipients'] == 4, 'alpha, bravo, charlie and delta have app accounts'
        assert client.post(f'/api/v1/recognition/{MONTH}/announce', json={'audience': 'all'}, headers=manager).status_code == 200
        for tag in ('alpha', 'delta'):
            items = inbox(client, driver_login(client, world, tag))['items']
            assert len(items) == 2 and items[0]['category'] == 'recognition' and world['alpha']['name'] in items[0]['body']
            assert items[0]['link_kind'] == 'recognition'
        assert inbox(client, driver_login(client, world, 'other'))['items'] == []
        listed = client.get('/api/v1/recognition/periods', headers=manager).json()['items'][0]
        assert listed['announced_at']


def test_a_winner_who_asked_not_to_be_named_is_not_named_to_everyone_but_is_told_privately(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        publish(client, manager)
        alpha = driver_login(client, world, 'alpha')
        client.put('/api/v1/mobile/recognition/preferences', json={'hide_name': True}, headers=alpha)
        assert client.get(f'/api/v1/recognition/{MONTH}/announce-draft', headers=manager).json()['names_hidden'] is True
        assert client.post(f'/api/v1/recognition/{MONTH}/announce', json={'audience': 'all'}, headers=manager).status_code == 200
        bravo_items = inbox(client, driver_login(client, world, 'bravo'))['items']
        assert len(bravo_items) == 1 and world['alpha']['name'] not in bravo_items[0]['body'] and 'January 2026' in bravo_items[0]['title']
        alpha_items = inbox(client, alpha)['items']
        assert len(alpha_items) == 2 and any(world['alpha']['name'] in item['body'] for item in alpha_items), 'the winner is told in person'


def test_custom_text_is_checked_against_the_name_preference_and_must_be_complete(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        publish(client, manager)
        client.put('/api/v1/mobile/recognition/preferences', json={'hide_name': True}, headers=driver_login(client, world, 'alpha'))
        url = f'/api/v1/recognition/{MONTH}/announce'
        naming = client.post(url, json={'audience': 'all', 'title': 'Well done', 'body': 'Great job ' + world['alpha']['name'].upper()}, headers=manager)
        assert naming.status_code == 422 and 'asked not to be named' in naming.json()['detail']
        assert client.post(url, json={'audience': 'all', 'title': 'Only a title'}, headers=manager).status_code == 422
        assert client.post(url, json={'audience': 'winners', 'title': 'x', 'body': 'y'}, headers=manager).status_code == 422
        ok = client.post(url, json={'audience': 'all', 'title': 'Safe driving', 'body': 'Thank you everybody for a safe January.'}, headers=manager)
        assert ok.status_code == 200
        assert inbox(client, driver_login(client, world, 'bravo'))['items'][0]['title'] == 'Safe driving'


def test_announcing_to_the_winners_only(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        publish(client, manager)
        reply = client.post(f'/api/v1/recognition/{MONTH}/announce', json={'audience': 'winners'}, headers=manager)
        assert reply.status_code == 200 and reply.json()['recipients'] == 1
        assert len(inbox(client, driver_login(client, world, 'alpha'))['items']) == 1
        for tag in ('bravo', 'charlie', 'delta'):
            assert inbox(client, driver_login(client, world, tag))['items'] == []


def test_nobody_to_announce_after_every_best_driver_award_was_revoked_and_others_cannot_announce(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        publish(client, manager)
        first = next(a for a in client.get(f'/api/v1/recognition/{MONTH}', headers=manager).json()['awards'] if a['rank'] == 1)
        for headers in (staff(client, world['rep_a']), driver_login(client, world, 'alpha')):
            assert client.post(f'/api/v1/recognition/{MONTH}/announce', json={}, headers=headers).status_code == 403
        client.post(f"/api/v1/recognition/awards/{first['id']}/revoke", json={'reason': 'Mistake'}, headers=manager)
        reply = client.post(f'/api/v1/recognition/{MONTH}/announce', json={}, headers=manager)
        assert reply.status_code == 409 and 'revoked' in reply.json()['detail']
        assert inbox(client, driver_login(client, world, 'bravo'))['items'] == []


def test_the_announcement_is_audited_without_its_text(world):
    with TestClient(app) as client:
        manager = staff(client, world['manager_a'])
        publish(client, manager)
        client.post(f'/api/v1/recognition/{MONTH}/announce', json={'audience': 'all', 'title': 'Hello', 'body': 'Secret body ' + world['suffix']}, headers=manager)
        with SessionLocal() as db:
            rows = db.execute(text("SELECT action, detail FROM security_audit WHERE company_id = :c AND action IN ('recognition.announce', 'announcement.send') "
                                   "ORDER BY id"), {'c': world['company_a']}).mappings().all()
            everything = db.execute(text("SELECT coalesce(string_agg(coalesce(detail, ''), ' '), '') FROM security_audit")).scalar_one()
        assert [r['action'] for r in rows] == ['announcement.send', 'recognition.announce']
        assert '"audience":"all"' in rows[1]['detail'] and '"winners":1' in rows[1]['detail']
        assert 'Secret body' not in everything
