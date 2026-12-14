"""A copy of one's own data, "Download my data" (December 2026): the rules, without a database or a web framework.

The route is in app/features/account_export.py. Saudi PDPL gives a person a right of access to their personal data; My account in the
dashboard offers the copy as a JSON file. Accounts in Nuqati are created and managed by the company, so there is no self-service
deletion: erasure requests go to the company (the data controller), see docs/compliance/DATA_SUBJECT_REQUESTS.md.
"""

EXPORT_TRIP_DAYS = 365
EXPORT_SIGN_IN_DAYS = 90


def export_document(*, generated_at: str, account: dict, driver: dict | None, trips: list, sign_ins: list) -> dict:
    """The copy of one's own data, in the order a person reads it. Every value is already plain JSON."""
    return {
        'about': {
            'what': 'A copy of the personal data Nuqati keeps about your account (Saudi Personal Data Protection Law, right of access).',
            'what_ar': 'نسخة من البيانات الشخصية التي يحتفظ بها نقاطي عن حسابك (نظام حماية البيانات الشخصية، حق الوصول).',
            'generated_at': generated_at,
            'trips_period_days': EXPORT_TRIP_DAYS,
            'sign_ins_period_days': EXPORT_SIGN_IN_DAYS,
            'more': 'Your company keeps the full trip records (routes and events). Ask your company administrator for them.',
        },
        'account': account,
        'driver': driver,
        'trips': trips,
        'sign_ins': sign_ins,
    }
