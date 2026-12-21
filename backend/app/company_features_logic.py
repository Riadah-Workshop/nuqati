"""Which parts of the driver app a company uses (the owner, 2026-12-09: "control of all features that I want to disable and
enable in the app itself only ... via the super admin when creating companies ... and can be modified later").

Rules only: no database and no web framework, so they are tested directly (backend/test_company_features_logic.py).

- Every feature is ON until the Super Admin turns it off: a company that was never set up, a feature added later, and a stored value
  that cannot be read all mean "on". Nothing disappears from a driver's phone by accident.
- The switches hide things in the driver app only. The dashboard's pages and the server's routes stay as they are, so what was
  recorded before a feature was turned off is still there, and turning it on again brings everything back.
- Driving itself (trips, events, the score, speed warnings) is not a feature that can be turned off here; neither is the passenger's SOS.
"""
import json

# key: (English, Arabic, what the driver no longer sees when it is off)
FEATURES = {
    'passenger_mode': ('Passenger Mode', 'وضع الراكب', 'the Passenger Mode button on Home'),
    'workshop_help': ('Request workshop help', 'طلب مساعدة الورشة', 'the "Request workshop help" button and the workshop phone numbers'),
    'vehicle_cleaning': ('Vehicle cleaning photos', 'صور تنظيف المركبة', 'the daily cleaning photos button'),
    'vehicle_handover': ('Vehicle handover', 'استلام وتسليم المركبة', 'receiving and returning a vehicle from the app (a manager links the vehicle instead)'),
    'maintenance': ('Periodic maintenance', 'الصيانة الدورية', 'service reminders, the oil estimate and the odometer prompts'),
    'documents': ('My digital documents', 'وثائقي الرقمية', 'the driver\'s and vehicle\'s documents and their reminders'),
    'messages': ('Messages', 'الرسائل', 'the Messages button (announcements are still kept for when it is turned on again)'),
    'awards': ('My awards', 'جوائزي', 'awards, challenges and the leaderboard'),
    'driving_coach': ('Driving coach', 'مدرب القيادة', 'the "Your driving coach" card on Home'),
    # the owner, 2026-12-21: the country's emergency numbers for quick access, "optional in the app in case it is not wanted"
    'emergency_numbers': ('Emergency numbers', 'أرقام الطوارئ', 'the emergency numbers button at the top of the app'),
}
FEATURE_KEYS = tuple(FEATURES)

# Which score the driver sees on the phone's home screen widgets and on his wallet card (the owner, 2026-12-10: weekly, and
# changeable "per company"): the last 7 days, or the current month in Riyadh. A company never set up shows the last 7 days.
SCORE_PERIODS = ('weekly', 'monthly')
DEFAULT_SCORE_PERIOD = 'weekly'


def score_period_key(company_id: int) -> str:
    return f'company_score_period:{int(company_id)}'


def clean_score_period(value) -> str:
    """What is stored, as one of the two periods; anything else is the last 7 days."""
    return value if value in SCORE_PERIODS else DEFAULT_SCORE_PERIOD


def score_period_problem(value) -> str:
    return '' if value in SCORE_PERIODS else 'The score period is weekly (the last 7 days) or monthly (this month)'


def setting_key(company_id: int) -> str:
    return f'company_app_features:{int(company_id)}'


def all_on() -> dict:
    return {key: True for key in FEATURE_KEYS}


def normalize(value) -> dict:
    """The full list of switches from whatever was sent or stored. Only a real `False` turns a feature off; unknown keys are dropped."""
    result = all_on()
    if isinstance(value, dict):
        for key in FEATURE_KEYS:
            if value.get(key) is False:
                result[key] = False
    return result


def from_stored(text) -> dict:
    """What is in the settings table. Missing or unreadable: everything on."""
    if not text:
        return all_on()
    try:
        return normalize(json.loads(text))
    except (ValueError, TypeError):
        return all_on()


def to_stored(features: dict) -> str:
    return json.dumps(normalize(features), sort_keys=True)


def problem(value) -> str:
    """Why a set of switches sent by the dashboard is refused; '' when it is fine."""
    if not isinstance(value, dict):
        return 'Send the features as a list of on / off switches'
    unknown = sorted(str(key)[:40] for key in value if key not in FEATURES)
    if unknown:
        return 'Unknown feature: ' + ', '.join(unknown[:5])
    if any(not isinstance(value[key], bool) for key in value):
        return 'Each feature is either on (true) or off (false)'
    return ''


# The owner, 2026-12-21: the company's own admin turns the emergency numbers on or off himself. Every other switch stays with the
# Super Admin, because those decide what the company has been set up with.
COMPANY_ADMIN_KEYS = ('emergency_numbers',)


def company_admin_problem(value, score_period=None) -> str:
    """Why a company admin's change is refused; '' when it touches only what a company admin may change."""
    if score_period is not None:
        return 'Only the Super Admin changes the score period'
    if not isinstance(value, dict) or not value:
        return 'Send the switch to change'
    other = sorted(str(key)[:40] for key in value if key not in COMPANY_ADMIN_KEYS)
    if other:
        return 'A company admin changes only: ' + ', '.join(FEATURES[key][0] for key in COMPANY_ADMIN_KEYS)
    return ''


def changed(before: dict, after: dict) -> dict:
    """For the audit record: which switches moved, and to what."""
    return {key: after[key] for key in FEATURE_KEYS if before.get(key, True) != after[key]}


def catalogue() -> list:
    """The features with their names, for the dashboard's list."""
    return [{'key': key, 'name_en': en, 'name_ar': ar, 'hides': hides} for key, (en, ar, hides) in FEATURES.items()]
