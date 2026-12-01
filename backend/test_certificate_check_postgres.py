"""Live checks of the public certificate check (the page a certificate's QR code opens) on a real PostgreSQL database:
what the public route says for each kind of award, that it never says who received it, that a revoke shows at once, how a number may be
typed, what an unknown or malformed number gets, that nothing is cached, that no sign-in is needed, and the throttle.
Requires a *dedicated* PostgreSQL test database (same rules as test_auth_runtime_postgres.py):

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_certificate_check_postgres.py

Skipped when the variable is not set.
"""
import json
import os
import secrets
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
from app.db import SessionLocal  # noqa: E402
from app.models import Company, Driver  # noqa: E402
from app.recognition_logic import new_certificate_number  # noqa: E402

PATH = '/api/v1/public/certificates/'
KEYS = {'status', 'kind', 'rank', 'month'}


@pytest.fixture
def world():
    """One company with a published month (2026-01): ranks 1, 2 and 3 and a most-improved award with certificates, a rank 4 on the
    honour roll (no certificate), and one revoked award; a second company's award with its own number."""
    suffix = secrets.token_hex(5)
    out = {'suffix': suffix, 'companies': [], 'drivers': []}
    with SessionLocal() as db:
        mine = Company(name='Certificate Secret Company ' + suffix)
        other = Company(name='Certificate Other ' + suffix)
        db.add_all([mine, other])
        db.flush()
        out['companies'] = [mine.id, other.id]
        names = {}
        for tag in ('first', 'second', 'third', 'improved', 'fourth', 'revoked', 'foreign'):
            company = other if tag == 'foreign' else mine
            driver = Driver(company_id=company.id, full_name=f'Private Driver {tag.capitalize()} {suffix}', phone='+9665' + ''.join(str(secrets.randbelow(10)) for _ in range(8)), status='active')
            db.add(driver)
            db.flush()
            out['drivers'].append(driver.id)
            names[tag] = driver
        out['names'] = {tag: driver.full_name for tag, driver in names.items()}

        def period(company_id, month):
            return db.execute(text("INSERT INTO recognition_periods (company_id, month, score_model) VALUES (:c, :m, 'legacy_100') RETURNING id"),
                              {'c': company_id, 'm': month}).scalar_one()

        def award(period_id, company_id, driver, kind, rank, number, revoked=False):
            db.execute(text("""INSERT INTO recognition_awards (period_id, company_id, driver_id, kind, rank, score, distance_km, active_days, trip_count,
                                  certificate_no, revoked_at, revoke_reason)
                               VALUES (:p, :c, :d, :k, :r, 97.5, 812.5, 14, 40, :n, CASE WHEN :x THEN now() END, CASE WHEN :x THEN 'Private reason: complaint 4471' END)"""),
                       {'p': period_id, 'c': company_id, 'd': driver.id, 'k': kind, 'r': rank, 'n': number, 'x': revoked})

        p1 = period(mine.id, '2026-01-01')
        p2 = period(other.id, '2026-02-01')
        out['numbers'] = {tag: new_certificate_number() for tag in ('first', 'second', 'third', 'improved', 'revoked', 'foreign')}
        award(p1, mine.id, names['first'], 'rank', 1, out['numbers']['first'])
        award(p1, mine.id, names['second'], 'rank', 2, out['numbers']['second'])
        award(p1, mine.id, names['third'], 'rank', 3, out['numbers']['third'])
        award(p1, mine.id, names['improved'], 'most_improved', None, out['numbers']['improved'])
        award(p1, mine.id, names['fourth'], 'rank', 4, None)
        award(p1, mine.id, names['revoked'], 'rank', 3, out['numbers']['revoked'], revoked=True)
        award(p2, other.id, names['foreign'], 'rank', 1, out['numbers']['foreign'])
        db.commit()
    yield out
    with SessionLocal() as db:
        db.execute(text('DELETE FROM drivers WHERE id = ANY(:d)'), {'d': out['drivers']})  # their awards go with them
        db.execute(text('DELETE FROM companies WHERE id = ANY(:c)'), {'c': out['companies']})  # and the periods
        db.commit()


@pytest.fixture(autouse=True)
def fresh_throttle():
    with SessionLocal() as db:
        db.execute(text('DELETE FROM auth_attempt_buckets'))
        db.commit()


def ask(client, number):
    return client.get(PATH + number)


def test_each_kind_of_award_is_reported_with_only_four_fields(world):
    with TestClient(app) as client:
        expected = {'first': ('rank', 1), 'second': ('rank', 2), 'third': ('rank', 3), 'improved': ('most_improved', None)}
        for tag, (kind, rank) in expected.items():
            reply = ask(client, world['numbers'][tag])
            assert reply.status_code == 200, (tag, reply.text)
            assert reply.json() == {'status': 'valid', 'kind': kind, 'rank': rank, 'month': '2026-01'}, tag
            assert reply.headers['cache-control'] == 'no-store'


def test_the_answer_never_names_the_driver_the_company_or_the_score(world):
    with TestClient(app) as client:
        everything = ''
        for number in world['numbers'].values():
            reply = ask(client, number)
            everything += reply.text + json.dumps(dict(reply.headers))
        for secret in [*world['names'].values(), 'Certificate Secret Company', 'Certificate Other', '97.5', '812', 'complaint 4471', 'Private reason']:
            assert secret not in everything, secret
        for number in world['numbers'].values():
            assert set(ask(client, number).json()) <= KEYS


def test_a_revoked_certificate_says_so_without_the_reason_and_at_once(world):
    with TestClient(app) as client:
        reply = ask(client, world['numbers']['revoked'])
        assert reply.status_code == 200
        assert reply.json() == {'status': 'revoked', 'kind': 'rank', 'rank': 3, 'month': '2026-01'}
        # revoking a valid one is seen on the very next request (nothing is cached)
        with SessionLocal() as db:
            db.execute(text("UPDATE recognition_awards SET revoked_at = now(), revoke_reason = 'test' WHERE certificate_no = :n"), {'n': world['numbers']['first']})
            db.commit()
        assert ask(client, world['numbers']['first']).json()['status'] == 'revoked'


def test_the_number_may_be_typed_loosely(world):
    number = world['numbers']['second']
    body = number[3:].replace('-', '')
    with TestClient(app) as client:
        for typed in (number, number.lower(), body, body.lower(), 'nq-' + body[:4] + ' ' + body[4:8] + ' ' + body[8:], '  ' + number + '  '):
            reply = client.get(PATH + typed.replace(' ', '%20'))
            assert reply.status_code == 200, (typed, reply.text)
            assert reply.json()['rank'] == 2, typed


def test_an_unknown_or_malformed_number_gets_one_plain_answer(world):
    with TestClient(app) as client:
        unknown = new_certificate_number()
        answers = []
        for number in (unknown, 'NQ-0000-0000-0000', 'NQ-AAAA', 'x', 'NQ-7KQ2-M9XD-R4TNN', "NQ-7KQ2-M9XD-R4T'", '%3Cscript%3E'):
            reply = ask(client, number)
            assert reply.status_code == 404, (number, reply.text)
            assert reply.headers['cache-control'] == 'no-store'
            answers.append(reply.json())
        assert all(answer == answers[0] for answer in answers), 'a wrong number and a made-up one look the same'
        # a number of the honour roll without a certificate cannot be found either: it has none
        assert ask(client, 'NQ-2222-2222-2222').status_code == 404


def test_no_sign_in_is_needed_and_a_stray_token_does_not_matter(world):
    with TestClient(app) as client:
        assert ask(client, world['numbers']['third']).status_code == 200
        reply = client.get(PATH + world['numbers']['third'], headers={'Authorization': 'Bearer not-a-real-token'})
        assert reply.status_code == 200, 'the public route ignores credentials'


def test_asking_over_and_over_is_throttled_and_stays_throttled_for_everybody_on_that_connection(world):
    with TestClient(app) as client:
        statuses = [ask(client, new_certificate_number()).status_code for _ in range(75)]
        assert statuses[0] == 404 and 429 in statuses, statuses
        blocked = ask(client, world['numbers']['first'])
        assert blocked.status_code == 429
        assert int(blocked.headers['retry-after']) > 0
