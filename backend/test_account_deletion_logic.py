"""Deleting an account and a copy of one's own data (December 2026): the rules in app/account_deletion_logic.py, without a database.
The routes and the dashboard are checked from the source in test_account_deletion_contract.py."""
import re

import pytest

from app import account_deletion_logic as rules


@pytest.mark.parametrize('value,expected', [
    ('Ahmed@Company.SA', 'ahmed@company.sa'), ('+966 50 123 4567', '+966 50 123 4567'), ('0501234567', '0501234567'),
    ('ahmed', ''), ('12345', ''), ('call me 0501234567', ''), ('a@b', ''), ('', ''), (None, ''),
])
def test_a_public_request_keeps_only_an_email_or_a_phone(value, expected):
    assert rules.clean_contact(value) == expected


def test_free_text_is_one_line_and_bounded():
    assert rules.clean_text('  too \n many\tspaces ', 50) == 'too many spaces'
    assert len(rules.clean_text('x' * 900, rules.REASON_MAX)) == rules.REASON_MAX


def test_a_deleted_account_gets_a_unique_address_that_is_never_a_mailbox():
    first, second = rules.deleted_email(7), rules.deleted_email(7)
    assert first != second and re.fullmatch(r'deleted-7-[0-9a-f]{12}@deleted\.nuqati\.invalid', first)
    assert rules.is_deleted_email(first) and not rules.is_deleted_email('owner@company.sa')
    assert len(first) <= 255


def test_the_root_account_and_someone_signed_in_as_another_cannot_ask():
    assert rules.request_refusal('driver', False, False) == ''
    assert rules.request_refusal('company_admin', False, False) == ''
    assert 'root' in rules.request_refusal('super_admin', True, False)
    assert 'signed in as another user' in rules.request_refusal('company_admin', False, True)


def test_who_may_complete_a_request():
    # (handler role, handler company, handler id, request company, target role, target id) -> refused?
    ok = lambda *a: rules.handler_refusal(*a) == ''  # noqa: E731
    assert ok('super_admin', None, 1, 5, 'driver', 9)
    assert ok('super_admin', None, 1, None, None, None), 'a request from the public page is the workshop\'s'
    assert ok('super_admin', None, 1, None, 'workshop_staff', 9)
    assert ok('company_admin', 5, 2, 5, 'driver', 9)
    assert ok('company_admin', 5, 2, 5, 'fleet_manager', 9)
    assert not ok('company_admin', 5, 2, 6, 'driver', 9), 'another company'
    assert not ok('company_admin', 5, 2, None, None, None), 'the public page names no company'
    assert not ok('company_admin', 5, 2, 5, 'super_admin', 9)
    assert not ok('company_admin', 5, 2, 5, 'company_admin', 2), 'never your own request'
    assert not ok('super_admin', None, 1, None, 'super_admin', 1)
    assert not ok('fleet_manager', 5, 3, 5, 'driver', 9)
    assert rules.handler_refusal('super_admin', None, 1, None, 'super_admin', 9, True) == 'The root account cannot be deleted'


def test_masking_keeps_the_ends():
    assert rules.mask_middle('+966512345678') == '+96*******678'
    assert rules.mask_middle('1234') == '****'


def test_the_copy_of_ones_data_says_what_it_is_in_both_languages():
    doc = rules.export_document(generated_at='2026-12-14T00:00:00+00:00', account={'id': 1}, driver=None, trips=[], sign_ins=[],
                                deletion_requests=[])
    assert list(doc) == ['about', 'account', 'driver', 'trips', 'sign_ins', 'deletion_requests']
    assert 'Personal Data Protection Law' in doc['about']['what'] and any('؀' <= c <= 'ۿ' for c in doc['about']['what_ar'])
    assert doc['about']['trips_period_days'] == 365 and doc['about']['sign_ins_period_days'] == 90


def test_statuses_and_sources_match_the_migration():
    from pathlib import Path
    migration = (Path(__file__).resolve().parent / 'app' / 'migrations' / 'versions' / '0030_account_deletion_requests.py').read_text(encoding='utf-8')
    assert "CHECK (status IN ('pending', 'completed', 'declined', 'cancelled'))" in migration
    assert "CHECK (source IN ('app', 'web', 'public'))" in migration
    assert rules.STATUSES == ('pending', 'completed', 'declined', 'cancelled') and rules.SOURCES == ('app', 'web', 'public')
