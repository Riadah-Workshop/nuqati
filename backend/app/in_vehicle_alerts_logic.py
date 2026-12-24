"""In-vehicle alerts: a buzzer or a spoken warning on the driver's phone (the owner, 19 December 2026). The rules that need no
database (test_in_vehicle_alerts_logic.py); the routes are in features/in_vehicle_alerts.py.

Optional, chosen on the dashboard for each event, beside it:

* mode         'off' (nothing; the default), 'buzzer' (an alarm tone), 'voice' (a spoken sentence in the driver's language), or
               'both' (the tone, then the sentence)
* delay_s      seconds the event must last before the alert sounds (10 unless changed). An event that lasts (speeding, the
               road's limit, phone use) must still be going on then; a moment's event (harsh braking, acceleration, cornering)
               sounds that many seconds after it.
* duration_s   how long the tone sounds (5 unless changed)
* repeat       an event that lasts sounds again every `repeat_every_s` seconds while it goes on (on unless changed); it stops as
               soon as the event is over (below the limit, the call ended)
* min_speed_kmh  speeding only: sound only from this speed (for example 120), so a small excess stays silent; empty = any excess

Like the event rules, the settings follow the vehicle at three levels: the vehicle's own, else its group's, else the company's.
A level gives the whole list; an event it leaves out is off. The phone receives the list of the vehicle it holds with its driving
policy (features/driving_policy.py, key `in_cab_alerts`) and sounds the alert itself, also with the screen locked and on silent
(Android: the alarm sound; iPhone: the playback sound, which the silent switch does not mute).

'road_limit_change' (the owner, 23 December 2026) is not a violation but a reminder: the driver enters a road with a lower limit
than the one he was on (110 to 80), or a turn (60, 40), still faster than the new limit, and hears "Please slow down. The speed
limit on this road is 80." or "Turn. Please slow down to 60." The phone puts the number in place of {limit}. It sounds at once
(delay 0 unless changed), once per road entered, and needs the company's "Speeding by road limit" on Trial or On, which is what
puts the roads' limits on the phone.

The Arabic words are the owner's own (24 December 2026, spoken): "دخلت شارع 80، خفّف السرعة", "أمامك منعطف، هدّئ السرعة إلى 60" and,
for a sharp turn, "أمامك منعطف خطير، هدّئ السرعة إلى 40". A sharp turn is a turn whose limit is SHARP_TURN_MAX_KMH or less (the
loops, 40); the phone chooses `sharp_turn_words` for it. A phone with an older app does not know them and says the turn's words."""

KINDS = ('speeding', 'excessive_speeding', 'road_speeding', 'road_limit_change', 'phone_use', 'harsh_braking', 'harsh_acceleration', 'harsh_cornering')
LASTING = ('speeding', 'excessive_speeding', 'road_speeding', 'phone_use')   # these last; the others are a moment
SPEED_KINDS = ('speeding', 'excessive_speeding', 'road_speeding')
MODES = ('off', 'buzzer', 'voice', 'both')
LIMITS = {'delay_s': (0, 120), 'duration_s': (1, 30), 'repeat_every_s': (5, 300), 'min_speed_kmh': (20, 250)}
DEFAULT = {'mode': 'off', 'delay_s': 10, 'duration_s': 5, 'repeat': True, 'repeat_every_s': 10, 'min_speed_kmh': None}
KIND_DEFAULT = {'road_limit_change': {'delay_s': 0}}   # a reminder on entering the road: at once, not 10 s later
SCOPES = ('company', 'group', 'vehicle')

# What the voice says (the owner's words, 19 December 2026), in the app's three languages.
WORDS = {
    'speeding': ('You have exceeded the speed limit.', 'لقد تجاوزت السرعة المحددة.', 'آپ نے رفتار کی حد سے تجاوز کیا ہے۔'),
    'excessive_speeding': ('Do not speed. Slow down now.', 'لا تسرع. خفّف السرعة الآن.', 'تیز رفتاری نہ کریں۔ ابھی رفتار کم کریں۔'),
    'road_speeding': ('You have exceeded the speed limit of this road.', 'لقد تجاوزت السرعة المحددة لهذا الطريق.',
                      'آپ نے اس سڑک کی رفتار کی حد سے تجاوز کیا ہے۔'),
    'road_limit_change': ('Please slow down. The speed limit on this road is {limit}.', 'دخلت شارع سرعته {limit}، خفّف السرعة.',
                          'براہ کرم رفتار کم کریں۔ اس سڑک پر رفتار کی حد {limit} ہے۔'),
    'phone_use': ('Do not use the phone while driving.', 'لا تستخدم الجوال أثناء القيادة.', 'گاڑی چلاتے ہوئے فون استعمال نہ کریں۔'),
    'harsh_braking': ('Avoid sudden braking. Keep a safe distance.', 'تجنّب الفرملة المفاجئة وحافظ على مسافة آمنة.',
                      'اچانک بریک سے بچیں اور محفوظ فاصلہ رکھیں۔'),
    'harsh_acceleration': ('Accelerate gently.', 'زِد السرعة بهدوء.', 'رفتار آہستہ بڑھائیں۔'),
    'harsh_cornering': ('Slow down at turns.', 'خفّف السرعة عند المنعطفات.', 'موڑ پر رفتار کم کریں۔'),
}
# Entering a turn (a ramp or a loop of a yellow road), instead of the road's sentence; the same keys as the phone's words.
TURN_WORDS = {'en': 'Turn. Please slow down to {limit}.', 'ar': 'أمامك منعطف، هدّئ السرعة إلى {limit}.',
              'ur': 'موڑ ہے۔ براہ کرم رفتار {limit} تک کم کریں۔', 'ur_spoken': 'मोड़ है। बराहे करम रफ़्तार {limit} तक कम करें।'}
# A sharp turn (24 December 2026): a turn whose limit is this or less, which are the loops (40). The phone compares the limit itself.
SHARP_TURN_MAX_KMH = 40
SHARP_TURN_WORDS = {'en': 'Sharp turn. Please slow down to {limit}.', 'ar': 'أمامك منعطف خطير، هدّئ السرعة إلى {limit}.',
                    'ur': 'خطرناک موڑ ہے۔ براہ کرم رفتار {limit} تک کم کریں۔', 'ur_spoken': 'ख़तरनाक मोड़ है। बराहे करम रफ़्तार {limit} तक कम करें।'}


def default_for(kind: str) -> dict:
    return {**DEFAULT, **KIND_DEFAULT.get(kind, {}), 'repeat': kind in LASTING}


class AlertError(ValueError):
    pass


def _number(value, key):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AlertError(f'{key} must be a number')
    low, high = LIMITS[key]
    if not low <= value <= high:
        raise AlertError(f'{key} must be between {low} and {high}')
    return int(round(value))


def clean_one(kind: str, raw) -> dict:
    """One event's settings, checked; what is not given takes the default."""
    if not isinstance(raw, dict):
        raise AlertError(f'{kind}: settings are required')
    out = {**DEFAULT, **KIND_DEFAULT.get(kind, {})}
    mode = raw.get('mode', 'off')
    if mode not in MODES:
        raise AlertError(f'{kind}: mode must be one of {", ".join(MODES)}')
    out['mode'] = mode
    for key in ('delay_s', 'duration_s', 'repeat_every_s'):
        if raw.get(key) is not None:
            out[key] = _number(raw[key], key)
    if raw.get('repeat') is not None:
        if not isinstance(raw['repeat'], bool):
            raise AlertError(f'{kind}: repeat must be true or false')
        out['repeat'] = raw['repeat']
    if kind not in LASTING:
        out['repeat'] = False          # a moment's event sounds once
    if raw.get('min_speed_kmh') not in (None, ''):
        if kind not in SPEED_KINDS:
            raise AlertError(f'{kind}: a speed applies to speeding only')
        out['min_speed_kmh'] = _number(raw['min_speed_kmh'], 'min_speed_kmh')
    if out['repeat'] and out['repeat_every_s'] < out['duration_s']:
        raise AlertError(f'{kind}: repeat every must be at least the duration')
    return out


def clean(raw) -> dict:
    """A whole list as saved: every event the app knows, each checked. An unknown event is refused."""
    if not isinstance(raw, dict):
        raise AlertError('Settings are required')
    unknown = sorted(set(raw) - set(KINDS))
    if unknown:
        raise AlertError(f'Unknown event: {unknown[0]}')
    return {kind: clean_one(kind, raw.get(kind, {'mode': 'off'})) for kind in KINDS}


def all_off() -> dict:
    return {kind: default_for(kind) for kind in KINDS}


def pick(vehicle, group, company, vehicle_class=None):
    """(the list that applies, its source): the vehicle's own, its group's, its class's (20 December 2026), the company's. Each argument
    is a saved list or None."""
    for found, source in ((vehicle, 'vehicle'), (group, 'group'), (vehicle_class, 'class'), (company, 'company')):
        if found is not None:
            return {kind: clean_one(kind, found.get(kind, {'mode': 'off'})) for kind in KINDS}, source
    return all_off(), 'none'


# The Urdu sentences written in Devanagari letters, word for word the same Urdu (19 December 2026, the owner: the Urdu voice
# spoke English). An iPhone has no Urdu voice at all, and on Android it must be downloaded; both have a Hindi voice, and spoken
# Urdu and Hindi sound the same, so a phone without an Urdu voice reads these with the Hindi voice instead of English.
URDU_SPOKEN = {
    'speeding': 'आप ने रफ़्तार की हद से तजावुज़ किया है।',
    'excessive_speeding': 'तेज़ रफ़्तारी न करें। अभी रफ़्तार कम करें।',
    'road_speeding': 'आप ने इस सड़क की रफ़्तार की हद से तजावुज़ किया है।',
    'road_limit_change': 'बराहे करम रफ़्तार कम करें। इस सड़क पर रफ़्तार की हद {limit} है।',
    'phone_use': 'गाड़ी चलाते हुए फ़ोन इस्तेमाल न करें।',
    'harsh_braking': 'अचानक ब्रेक से बचें और महफ़ूज़ फ़ासला रखें।',
    'harsh_acceleration': 'रफ़्तार आहिस्ता बढ़ाएँ।',
    'harsh_cornering': 'मोड़ पर रफ़्तार कम करें।',
}


def for_phone(found: dict) -> dict:
    """What the phone is told: only the events that sound, each with its words in the three languages."""
    out = {}
    for kind in KINDS:
        one = found.get(kind) or {}
        if one.get('mode', 'off') == 'off':
            continue
        out[kind] = {**one, 'lasting': kind in LASTING, 'words': {**dict(zip(('en', 'ar', 'ur'), WORDS[kind])), 'ur_spoken': URDU_SPOKEN[kind]}}
        if kind == 'road_limit_change':
            out[kind]['turn_words'] = dict(TURN_WORDS)
            out[kind]['sharp_turn_words'] = dict(SHARP_TURN_WORDS)
            out[kind]['sharp_turn_max_kmh'] = SHARP_TURN_MAX_KMH
    return out
