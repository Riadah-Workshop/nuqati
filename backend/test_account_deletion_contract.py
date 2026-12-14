"""Deleting an account and a copy of one's own data (December 2026): app/features/account_lifecycle.py, migration 0030 and the
dashboard (web/src/AccountDeletion.tsx). Source checks; the rules are tested in test_account_deletion_logic.py and
web/tests/accountDeletion.test.ts. Apple (guideline 5.1.1(v)) asks for deletion inside the app, Google Play for it in the app
and on the web."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / 'backend' / 'app'
FEATURE = (APP / 'features' / 'account_lifecycle.py').read_text(encoding='utf-8')
MIGRATION = (APP / 'migrations' / 'versions' / '0030_account_deletion_requests.py').read_text(encoding='utf-8')
MAIN = (APP / 'main.py').read_text(encoding='utf-8')
ACCESS = (APP / 'access_control.py').read_text(encoding='utf-8')
IMPERSONATION = (APP / 'impersonation.py').read_text(encoding='utf-8')
WEB = (ROOT / 'web' / 'src' / 'App.tsx').read_text(encoding='utf-8')
PAGE = (ROOT / 'web' / 'src' / 'AccountDeletion.tsx').read_text(encoding='utf-8')
DOC = (ROOT / 'docs' / 'CHANGE_LOG.md').read_text(encoding='utf-8')


def handler(name):
    start = FEATURE.index(f'def {name}(')
    end = FEATURE.find('\n@app.', start)
    return FEATURE[start:end if end > 0 else len(FEATURE)]


def test_the_routes_are_registered():
    assert "from .features import account_lifecycle" in MAIN
    for route in ("@app.get('/api/v1/account/deletion-request')", "@app.post('/api/v1/account/deletion-request', status_code=201)",
                  "@app.delete('/api/v1/account/deletion-request')", "@app.get('/api/v1/account/export')",
                  "@app.post('/api/v1/public/account-deletion-request', status_code=202)",
                  "@app.get('/api/v1/account-deletion-requests')",
                  "@app.post('/api/v1/account-deletion-requests/{request_id}/complete')",
                  "@app.post('/api/v1/account-deletion-requests/{request_id}/decline')"):
        assert route in FEATURE, route


def test_asking_needs_the_password_and_is_throttled_and_kept_to_one_open_request():
    body = handler('request_account_deletion')
    assert body.index("enforce_auth_limit(db, request, 'account-deletion'") < body.index('verify_password(payload.current_password')
    assert "except IntegrityError" in body and "already_requested" in body
    assert "CREATE UNIQUE INDEX uq_account_deletion_requests_open ON account_deletion_requests (user_id) " in MIGRATION
    assert "WHERE status = 'pending' AND user_id IS NOT NULL" in MIGRATION


def test_the_public_request_tells_nobody_whether_an_account_exists():
    body = handler('public_account_deletion_request')
    assert "enforce_auth_limit(db, request, 'account-deletion-public', payload.contact)" in body
    assert 'select(User' not in body and 'users' not in body.split('db.execute', 1)[1].split('audit(', 1)[0], 'no lookup of the account'
    assert 'return generic' in body


def test_completing_removes_the_person_and_ends_every_session():
    body = FEATURE[FEATURE.index('def anonymise('):FEATURE.index("@app.post('/api/v1/account-deletion-requests/{request_id}/complete')")]
    for piece in ('target.full_name = rules.DELETED_NAME', 'target.email = rules.deleted_email(target.id)', 'target.is_active = False',
                  'hash_password(secrets.token_urlsafe(32))', 'auth_version=auth_version+1', 'DELETE FROM user_mfa WHERE',
                  'DELETE FROM dashboard_account_tokens', 'db.delete(session)', "driver.phone, driver.status = rules.DELETED_DRIVER_NAME, '', 'archived'",
                  "meta.id_number = ''", 'DELETE FROM driver_photos', 'DELETE FROM push_devices'):
        assert piece in body, piece
    assert 'DELETE FROM trips' not in body, 'trips stay with the company, without the name'
    complete = handler('complete_deletion_request')
    assert "contact=''" in complete, 'the contact a public request left is removed once it is handled'
    assert complete.index('_claim(db, user, request_id)') < complete.index('anonymise(db, target)')


def test_only_the_right_administrator_handles_a_request():
    claim = FEATURE[FEATURE.index('def _claim('):FEATURE.index('def anonymise(')]
    assert 'rules.handler_refusal(' in claim and 'root_account.guard(db, user, target)' in claim and 'FOR UPDATE' in claim
    assert "('/api/v1/account-deletion-requests', ('users', 'drivers'), (), False)" in ACCESS
    assert "'/api/v1/account/'" in IMPERSONATION, 'nobody asks or takes a copy in another person\'s name'


def test_the_table_is_left_out_of_the_change_log_with_its_reason():
    assert "EXCLUDED_NOW = EXCLUDED_BEFORE + \"\"\",\n        'account_deletion_requests'\"\"\"" in MIGRATION
    assert '`account_deletion_requests`' in DOC.split('## 4. What is not recorded')[1].split('\n## ')[0]


def test_the_copy_of_ones_data_is_a_throttled_recorded_download():
    body = handler('export_my_data')
    assert "enforce_auth_limit(db, request, 'account-export'" in body and "audit(db, 'account.data_exported'" in body
    assert "'Content-Disposition': f'attachment;" in body and "'Cache-Control': 'no-store'" in body
    assert 'latitude' not in body, 'no coordinates in the copy; the company keeps the routes'


def test_the_dashboard_has_my_data_the_requests_and_the_public_page():
    assert '<MyDataAndDeletion lang={lang} api={API} token={token} request={request}/>' in WEB
    assert "isPublicDeletionPath(window.location.pathname)" in WEB
    assert WEB.index('isPublicDeletionPath(window.location.pathname)') < WEB.index('if(resetToken) return'), 'reachable without signing in'
    assert "<DeletionRequests lang={lang} request={request}" in WEB
    assert "request('/api/v1/account/deletion-request', { method: 'POST'" in PAGE and "source: 'web'" in PAGE
    assert "fetch(`${api}/api/v1/public/account-deletion-request`" in PAGE
    assert 'window.confirm(question)' in PAGE and 'I understand that my account will be deleted and cannot be restored.' in PAGE
