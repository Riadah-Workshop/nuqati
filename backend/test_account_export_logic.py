"""A copy of one's own data, "Download my data" (December 2026): the rules in app/account_export_logic.py, without a database.
The route and the dashboard are checked from the source in test_account_export_contract.py."""
from app import account_export_logic as rules


def test_the_copy_of_ones_data_says_what_it_is_in_both_languages():
    doc = rules.export_document(generated_at='2026-12-14T00:00:00+00:00', account={'id': 1}, driver=None, trips=[], sign_ins=[])
    assert list(doc) == ['about', 'account', 'driver', 'trips', 'sign_ins']
    assert 'Personal Data Protection Law' in doc['about']['what'] and any('؀' <= c <= 'ۿ' for c in doc['about']['what_ar'])
    assert doc['about']['trips_period_days'] == 365 and doc['about']['sign_ins_period_days'] == 90
