"""Account basics, dashboard side (December 2026): security notices, the password rule where a password is set, the name in
My account, and what the sign-in page offers password managers. Source checks; the rules themselves are tested in
test_account_notices_logic.py (Python) and web/tests/account.test.ts (dashboard)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / 'backend' / 'app'
AUTH = (APP / 'features' / 'auth_accounts.py').read_text(encoding='utf-8')
MFA = (APP / 'features' / 'mfa_accounts.py').read_text(encoding='utf-8')
INVITES = (APP / 'features' / 'invitations.py').read_text(encoding='utf-8')
WEB = (ROOT / 'web' / 'src' / 'App.tsx').read_text(encoding='utf-8')
ENV = (ROOT / '.env.example').read_text(encoding='utf-8')


def handler(source, name):
    start = source.index(f'def {name}(')
    end = source.find('\n@app.', start)
    return source[start:end if end > 0 else len(source)]


def test_a_changed_password_is_announced_after_the_commit_by_change_and_by_reset():
    for name, notice in (('change_dashboard_password', 'account_notices.password_changed(now)'),
                         ('confirm_dashboard_password_reset', 'account_notices.password_changed(now,by_reset=True)')):
        body = handler(AUTH, name)
        assert f'background.add_task(account_notices.send_quietly,user.email,{notice})' in body, name
        assert body.index('db.commit()') < body.index('background.add_task('), f'{name}: the notice follows the change, never replaces it'
        assert "UPDATE users SET auth_version=auth_version+1" in body, f'{name}: every other session ends'


def test_the_old_address_hears_of_an_email_change():
    body = handler(AUTH, 'confirm_dashboard_email_change')
    assert 'old_email=user.email' in body and body.index('old_email=user.email') < body.index("user.email=row['new_email']")
    assert "background.add_task(account_notices.send_quietly,old_email,account_notices.email_changed(row['new_email'],now))" in body


def test_a_sign_in_from_a_new_address_is_announced_on_both_sign_in_routes():
    login = handler(AUTH, 'login')
    assert login.index('note_new_sign_in(db,user,request,background)') < login.index("audit_commit(db,'auth.login',actor=user")
    mfa = handler(MFA, 'login_mfa')
    assert mfa.index('note_new_sign_in(db, user, request, background)') < mfa.index('audit(db, "auth.login"')
    note = AUTH[AUTH.index('def note_new_sign_in('):AUTH.index("@app.post('/api/v1/auth/login')")]
    assert 'conn.begin_nested()' in note and 'db.rollback()' not in note, "a failed read must not undo the second step's replay guard"
    assert "action='auth.login' AND outcome='ok'" in note and 'account_notices.sign_in_alerts_on()' in note
    assert 'except Exception' in note, 'a notice never blocks a sign-in'


def test_the_password_rule_applies_wherever_a_dashboard_password_is_set():
    for source, name, call in ((AUTH, 'change_dashboard_password', 'dashboard_password.problem(payload.new_password,user.email)'),
                               (AUTH, 'confirm_dashboard_password_reset', 'dashboard_password.problem(payload.new_password,user.email)'),
                               (INVITES, 'accept_invitation', 'dashboard_password.problem(payload.password,target.email)')):
        body = handler(source, name)
        assert call in body, name
        assert body.index(call) < body.index('hash_password('), f'{name}: checked before it is stored'
    assert "enforce_auth_limit(db,request,'dashboard-password-change'" in handler(AUTH, 'change_dashboard_password')


def test_a_dashboard_account_edits_its_own_name_and_a_driver_does_not():
    body = handler(AUTH, 'update_own_profile')
    assert "@app.patch('/api/v1/account/profile')" in AUTH
    assert body.index('_dashboard_account(user)') < body.index('user.full_name=name')
    assert "audit(db,'account.profile_changed'" in body
    blocked = (APP / 'impersonation.py').read_text(encoding='utf-8')
    assert "'/api/v1/account/'" in blocked, 'a Super Admin signed in as someone cannot rename them'


def test_mail_still_goes_through_one_place():
    assert 'smtplib' not in AUTH and 'account_notices.deliver(to_address,subject,body)' in AUTH
    for name in ('NUQATI_SMTP_HOST', 'NUQATI_SIGN_IN_ALERTS'):
        assert name in ENV, name


def test_the_dashboard_offers_password_managers_and_shows_the_password():
    assert 'autoComplete="username"' in WEB and 'autoComplete="current-password"' in WEB
    assert WEB.count('autoComplete="new-password"') >= 5, 'reset (2), change (2) and the invitation'
    assert "type={showLoginPassword?'text':'password'}" in WEB and 'aria-pressed={showLoginPassword}' in WEB
    assert "request('/api/v1/account/profile',{method:'PATCH'" in WEB and 'autoComplete="name"' in WEB
    for name in ('updateOwnPassword', 'completeRecovery', 'acceptInvite'):
        part = WEB[WEB.index(f'function {name}('):]
        assert 'passwordProblem(' in part[:600], f'{name} checks the rule before sending'
