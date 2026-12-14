"""Account notices and the dashboard password rule (December 2026): app/account_notices.py and app/dashboard_password.py.

Both modules import no web framework, so these run anywhere. Where the notices are sent from is checked from the source in
test_account_basics_contract.py; the PostgreSQL behaviour (new sign-in from the audit trail) in CI."""
from datetime import datetime, timezone

import pytest

from app import account_notices as notices
from app import dashboard_password

MOMENT = datetime(2026, 12, 14, 9, 30, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------------------- password rule
@pytest.mark.parametrize('password', ['correct horse battery staple', 'Riyadh-Khobar-2026-blue', 'سيارتي الزرقاء ٢٠٢٦', 'k8#Lq!2mZp7v'])
def test_long_or_mixed_passwords_are_accepted_without_forcing_symbols(password):
    assert dashboard_password.problem(password, 'ahmed@company.sa') == ''


@pytest.mark.parametrize('password', ['short1!', 'x' * 129, None, 12345678901234])
def test_length_is_12_to_128(password):
    assert dashboard_password.problem(password) == dashboard_password.MESSAGE_LENGTH


@pytest.mark.parametrize('password', ['Password2026!', 'Nuqati@123456', 'qwertyuiop12', 'Admin@2026!!', '123456789012', 'aaaaaaaaaaaa',
                                      'abababababab', '!!!!!!!!!!!!1', 'Welcome2026##'])
def test_the_passwords_people_try_first_are_refused(password):
    assert dashboard_password.problem(password) == dashboard_password.MESSAGE_WEAK


def test_the_accounts_own_email_name_is_refused_but_a_short_name_is_not_a_rule():
    assert dashboard_password.problem('mohammed.alharbi-2026', 'mohammed.alharbi@company.sa') == dashboard_password.MESSAGE_WEAK
    assert dashboard_password.problem('MyAliCar-2026-Blue', 'ali@company.sa') == '', 'names under 4 letters would refuse too much'


def test_the_web_mirror_has_the_same_words_and_limits():
    from pathlib import Path
    ui = (Path(__file__).resolve().parent.parent / 'web' / 'src' / 'accountUi.ts').read_text(encoding='utf-8')
    for word in dashboard_password.COMMON_WORDS:
        assert f"'{word}'" in ui, word
    assert 'MIN_LENGTH = 12' in ui and 'MAX_LENGTH = 128' in ui


# ---------------------------------------------------------------------------------------- who gets mail
def test_placeholder_and_deleted_addresses_never_get_mail(monkeypatch):
    sent = []
    monkeypatch.setattr(notices, 'deliver', lambda *a: sent.append(a))
    assert notices.send_quietly('9_1@login.nuqati.invalid', notices.password_changed(MOMENT)) is False
    assert notices.send_quietly('deleted-5@deleted.nuqati.invalid', notices.password_changed(MOMENT)) is False
    assert notices.send_quietly('', notices.password_changed(MOMENT)) is False
    assert notices.send_quietly('owner@company.sa', notices.password_changed(MOMENT)) is True
    assert [a[0] for a in sent] == ['owner@company.sa']


def test_a_notice_that_cannot_be_sent_never_raises(monkeypatch):
    def broken(*_):
        raise notices.DeliveryError('down')
    monkeypatch.setattr(notices, 'deliver', broken)
    assert notices.send_quietly('owner@company.sa', notices.password_changed(MOMENT)) is False

    def worse(*_):
        raise RuntimeError('unexpected')
    monkeypatch.setattr(notices, 'deliver', worse)
    assert notices.send_quietly('owner@company.sa', notices.password_changed(MOMENT)) is False


def test_without_smtp_settings_delivery_says_it_is_not_configured(monkeypatch):
    for name in ('NUQATI_SMTP_HOST', 'NUQATI_SMTP_USER', 'NUQATI_SMTP_PASSWORD'):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(notices.DeliveryError) as raised:
        notices.deliver('owner@company.sa', 's', 'b')
    assert raised.value.configured is False


# ---------------------------------------------------------------------------------------- what the notices say
def test_new_sign_in_only_when_the_account_signed_in_before_and_never_from_here():
    assert notices.is_new_sign_in(earlier_sign_ins=5, earlier_from_here=0) is True
    assert notices.is_new_sign_in(earlier_sign_ins=5, earlier_from_here=2) is False
    assert notices.is_new_sign_in(earlier_sign_ins=0, earlier_from_here=0) is False, 'the first sign-in is not news'


def test_sign_in_alerts_can_be_switched_off(monkeypatch):
    monkeypatch.delenv('NUQATI_SIGN_IN_ALERTS', raising=False)
    assert notices.sign_in_alerts_on() is True
    for off in ('0', 'false', 'OFF'):
        monkeypatch.setenv('NUQATI_SIGN_IN_ALERTS', off)
        assert notices.sign_in_alerts_on() is False


def test_the_new_address_is_masked_in_the_mail_to_the_old_one():
    assert notices.mask_email('ahmed@company.sa') == 'a****@company.sa'
    assert notices.mask_email('x@y.sa') == 'x***@y.sa'
    subject, body = notices.email_changed('ahmed@company.sa', MOMENT)
    assert 'ahmed@' not in body and 'a****@company.sa' in body
    assert '2026-12-14 09:30 UTC' in body and '|' in subject


@pytest.mark.parametrize('agent,expected', [
    ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36', 'Chrome on Windows'),
    ('Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Version/18.1 Mobile/15E148 Safari/604.1', 'Safari on iPhone'),
    ('Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/131.0 Safari/537.36 Edg/131.0', 'Edge on Windows'),
    ('Dart/3.5 (dart:io)', 'Nuqati Manager app'),
    ('', 'Unknown device'),
])
def test_the_device_is_named_in_plain_words(agent, expected):
    assert notices.device_summary(agent) == expected


def test_every_notice_is_in_english_and_arabic_and_links_only_to_the_dashboard(monkeypatch):
    monkeypatch.setenv('NUQATI_PUBLIC_ORIGIN', 'https://nuqati.example.sa/')
    for subject, body in (notices.password_changed(MOMENT), notices.password_changed(MOMENT, by_reset=True),
                          notices.email_changed('n@company.sa', MOMENT), notices.new_sign_in('203.0.113.9', 'Chrome/1 Windows', MOMENT)):
        assert any('؀' <= ch <= 'ۿ' for ch in subject) and any('؀' <= ch <= 'ۿ' for ch in body)
        links = [word for word in body.split() if 'http' in word]
        assert all(link.strip('(),"') .startswith('https://nuqati.example.sa') for link in links), links
    monkeypatch.setenv('NUQATI_PUBLIC_ORIGIN', 'http://plain.example')
    assert 'http' not in notices.password_changed(MOMENT)[1], 'only an https dashboard address is ever written in a mail'
