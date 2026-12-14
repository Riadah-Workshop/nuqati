"""A copy of one's own data, "Download my data" (December 2026): app/features/account_export.py and the dashboard
(web/src/MyData.tsx). Source checks; the rules are tested in test_account_export_logic.py and web/tests/myData.test.ts.

Accounts in Nuqati are created and managed by the company and drivers' records are company safety and audit records, so there is no
self-service account deletion: this test also checks that none comes back by accident."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / 'backend' / 'app'
FEATURE = (APP / 'features' / 'account_export.py').read_text(encoding='utf-8')
MAIN = (APP / 'main.py').read_text(encoding='utf-8')
IMPERSONATION = (APP / 'impersonation.py').read_text(encoding='utf-8')
WEB = (ROOT / 'web' / 'src' / 'App.tsx').read_text(encoding='utf-8')
PAGE = (ROOT / 'web' / 'src' / 'MyData.tsx').read_text(encoding='utf-8')


def test_the_route_is_registered():
    assert "from .features import account_export" in MAIN
    assert "@app.get('/api/v1/account/export')" in FEATURE
    assert "'/api/v1/account/'" in IMPERSONATION, "nobody takes a copy in another person's name"


def test_the_copy_of_ones_data_is_a_throttled_recorded_download():
    body = FEATURE[FEATURE.index('def export_my_data('):]
    assert "enforce_auth_limit(db, request, 'account-export'" in body and "audit(db, 'account.data_exported'" in body
    assert "'Content-Disposition': f'attachment;" in body and "'Cache-Control': 'no-store'" in body
    assert 'latitude' not in body, 'no coordinates in the copy; the company keeps the routes'


def test_my_account_offers_the_download():
    assert '<MyData lang={lang} api={API} token={token}/>' in WEB
    assert 'fetch(`${api}/api/v1/account/export`' in PAGE


def test_there_is_no_self_service_account_deletion():
    for source in (FEATURE, MAIN, WEB, PAGE):
        assert 'deletion-request' not in source and 'account_deletion' not in source
    assert not (APP / 'features' / 'account_lifecycle.py').exists()
    assert not list((APP / 'migrations' / 'versions').glob('*account_deletion*'))
    assert '/delete-account' not in WEB
