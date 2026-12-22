"""What a tracker's record says, whatever make the tracker is (22 December 2026, the owner).

A tracker sends far more than a position: its inputs and outputs, the ignition, the vehicle's voltage, its own battery, the
signal, counters. Every record is stored whole (telematics_points.raw_io); this module reads it:

* `describe`      the parameters of a record, named and grouped, for the table in Vehicles > GPS hardware devices
* `inputs_of`     the digital inputs, numbered as the tracker numbers them (some makes start at 0, some at 1)
* `ignition_of`   whether the engine is on, by the device's setting: the tracker's own ignition signal, a chosen input, the
                  vehicle's voltage, or nothing (then movement makes the trips, app/tracker_trips_logic.py)
* `panic_number`  which input is the panic button
* `detect_ignition`  looks at stored records and says which signal follows the driving, so it can be fixed as the ignition

The owner's defaults: the first input is the ignition and the next one is the panic button (inputs 0 and 1 on a tracker that
counts from 0, inputs 1 and 2 on one that counts from 1). A make with an ignition signal of its own, apart from the inputs
(Teltonika's IO 239, which the tracker works out from DIN1 or the voltage as it is configured), uses that signal while the
setting is "automatic".

Each make has a catalogue here. Adding a make means adding its catalogue and its decoder in the receiver; nothing else in the
system reads a make's own numbers. Pure functions, no database: backend/test_tracker_params.py.
"""
from __future__ import annotations

import json

IGNITION_SOURCES = ('auto', 'tracker', 'power', 'movement')     # and 'input:<n>'
POWER_ON_MV_12V = 13200.0       # a 12 V vehicle charges above this with the engine running
POWER_ON_MV_24V = 26400.0
SYSTEM_24V_ABOVE_MV = 18000.0
MAX_INPUT = 8

# group, English, Arabic, kind ('bool' | 'num' | 'enum'), scale, unit, enum values
_T = {
    239: ('status', 'Ignition (tracker)', 'التشغيل (من الجهاز)', 'bool', 1, '', None),
    240: ('status', 'Movement (accelerometer)', 'الحركة (حساس الحركة)', 'bool', 1, '', None),
    200: ('status', 'Sleep mode', 'وضع السكون', 'enum', 1, '', {0: 'No sleep', 1: 'GPS sleep', 2: 'Deep sleep', 3: 'Online sleep', 4: 'Ultra sleep'}),
    80: ('status', 'Data mode', 'وضع البيانات', 'enum', 1, '', {0: 'Home, on stop', 1: 'Home, moving', 2: 'Roaming, on stop', 3: 'Roaming, moving',
                                                                 4: 'Unknown, on stop', 5: 'Unknown, moving'}),
    69: ('status', 'GNSS status', 'حالة تحديد الموقع', 'enum', 1, '', {0: 'Off', 1: 'On, with fix', 2: 'On, no fix', 3: 'Sleep'}),
    181: ('status', 'GNSS PDOP', 'دقة الموقع PDOP', 'num', 0.1, '', None),
    182: ('status', 'GNSS HDOP', 'دقة الموقع HDOP', 'num', 0.1, '', None),
    24: ('status', 'Speed (tracker)', 'السرعة (من الجهاز)', 'num', 1, 'km/h', None),
    66: ('power', 'External voltage (vehicle)', 'جهد المركبة الخارجي', 'num', 0.001, 'V', None),
    67: ('power', 'Battery voltage (tracker)', 'جهد بطارية الجهاز', 'num', 0.001, 'V', None),
    68: ('power', 'Battery current (tracker)', 'تيار بطارية الجهاز', 'num', 1, 'mA', None),
    113: ('power', 'Battery level (tracker)', 'مستوى بطارية الجهاز', 'num', 1, '%', None),
    381: ('power', 'Ground sense', 'استشعار الأرضي', 'bool', 1, '', None),
    1: ('io', 'Digital input 1', 'المدخل الرقمي 1', 'bool', 1, '', None),
    2: ('io', 'Digital input 2', 'المدخل الرقمي 2', 'bool', 1, '', None),
    3: ('io', 'Digital input 3', 'المدخل الرقمي 3', 'bool', 1, '', None),
    9: ('io', 'Analog input 1', 'المدخل التماثلي 1', 'num', 0.001, 'V', None),
    6: ('io', 'Analog input 2', 'المدخل التماثلي 2', 'num', 0.001, 'V', None),
    179: ('io', 'Digital output 1', 'المخرج الرقمي 1', 'bool', 1, '', None),
    180: ('io', 'Digital output 2', 'المخرج الرقمي 2', 'bool', 1, '', None),
    380: ('io', 'Digital output 3', 'المخرج الرقمي 3', 'bool', 1, '', None),
    21: ('network', 'GSM signal', 'إشارة الشبكة', 'num', 1, '/ 5', None),
    241: ('network', 'GSM operator', 'مشغل الشبكة', 'num', 1, '', None),
    205: ('network', 'GSM cell ID', 'رقم الخلية', 'num', 1, '', None),
    206: ('network', 'GSM area code', 'رمز المنطقة', 'num', 1, '', None),
    237: ('network', 'Network type', 'نوع الشبكة', 'enum', 1, '', {0: '3G', 1: '2G', 2: '4G', 3: 'CAT M1', 4: 'CAT NB1', 99: 'Unknown'}),
    16: ('counters', 'Total odometer', 'عداد المسافة الكلي', 'num', 0.001, 'km', None),
    199: ('counters', 'Trip odometer', 'عداد مسافة الرحلة', 'num', 0.001, 'km', None),
    449: ('counters', 'Ignition-on counter', 'عداد مدة التشغيل', 'num', 1, 's', None),
    12: ('counters', 'Fuel used (GPS)', 'الوقود المستهلك (تقديري)', 'num', 0.001, 'L', None),
    13: ('counters', 'Fuel rate (GPS)', 'معدل استهلاك الوقود (تقديري)', 'num', 0.01, 'L/100 km', None),
    253: ('driving', 'Green driving event', 'حدث قيادة', 'enum', 1, '', {1: 'Harsh acceleration', 2: 'Harsh braking', 3: 'Harsh cornering'}),
    254: ('driving', 'Green driving value', 'شدة حدث القيادة', 'num', 1, '', None),
    255: ('driving', 'Over-speeding', 'تجاوز السرعة', 'num', 1, 'km/h', None),
    251: ('driving', 'Idling', 'تشغيل دون حركة', 'bool', 1, '', None),
    250: ('driving', 'Trip (tracker)', 'رحلة (من الجهاز)', 'bool', 1, '', None),
    246: ('driving', 'Towing', 'سحب المركبة', 'bool', 1, '', None),
    247: ('driving', 'Crash detection', 'رصد حادث', 'enum', 1, '', {1: 'Crash', 2: 'Limited crash trace', 3: 'Limited crash trace, not calibrated',
                                                                   4: 'Full crash trace, not calibrated', 5: 'Full crash trace', 6: 'Crash, not calibrated'}),
    249: ('driving', 'Jamming', 'تشويش على الإشارة', 'bool', 1, '', None),
    252: ('driving', 'Unplug', 'فصل الجهاز', 'bool', 1, '', None),
    236: ('driving', 'Alarm', 'إنذار', 'bool', 1, '', None),
    175: ('driving', 'Auto geofence', 'السياج التلقائي', 'bool', 1, '', None),
    72: ('other', 'Temperature sensor 1', 'حساس الحرارة 1', 'num', 0.1, '°C', None),
    78: ('other', 'iButton', 'مفتاح التعريف iButton', 'num', 1, '', None),
    17: ('other', 'Axis X', 'المحور X', 'num', 1, 'mG', None),
    18: ('other', 'Axis Y', 'المحور Y', 'num', 1, 'mG', None),
    19: ('other', 'Axis Z', 'المحور Z', 'num', 1, 'mG', None),
}

# Ruptela (Eco5, Eco5 Lite, Plug5, Pro5 ...): the IO ids of its records (commands 1 and 68).
_R = {
    409: ('status', 'Ignition (tracker)', 'التشغيل (من الجهاز)', 'bool', 1, '', None),
    173: ('status', 'Movement (accelerometer)', 'الحركة (حساس الحركة)', 'bool', 1, '', None),
    29: ('power', 'External voltage (vehicle)', 'جهد المركبة الخارجي', 'num', 0.001, 'V', None),
    30: ('power', 'Battery voltage (tracker)', 'جهد بطارية الجهاز', 'num', 0.001, 'V', None),
    2: ('io', 'Digital input 1', 'المدخل الرقمي 1', 'bool', 1, '', None),
    3: ('io', 'Digital input 2', 'المدخل الرقمي 2', 'bool', 1, '', None),
    4: ('io', 'Digital input 3', 'المدخل الرقمي 3', 'bool', 1, '', None),
    5: ('io', 'Digital input 4', 'المدخل الرقمي 4', 'bool', 1, '', None),
    22: ('io', 'Analog input 1', 'المدخل التماثلي 1', 'num', 0.001, 'V', None),
    23: ('io', 'Analog input 2', 'المدخل التماثلي 2', 'num', 0.001, 'V', None),
    111: ('io', 'Digital output 1', 'المخرج الرقمي 1', 'bool', 1, '', None),
    112: ('io', 'Digital output 2', 'المخرج الرقمي 2', 'bool', 1, '', None),
    27: ('network', 'GSM signal', 'إشارة الشبكة', 'num', 1, '', None),
    150: ('network', 'GSM operator', 'مشغل الشبكة', 'num', 1, '', None),
    65: ('counters', 'Virtual odometer', 'عداد المسافة', 'num', 0.001, 'km', None),
    558: ('driving', 'Panic button', 'زر الطوارئ', 'bool', 1, '', None),
    410: ('driving', 'Towing', 'سحب المركبة', 'bool', 1, '', None),
    88: ('driving', 'Jamming', 'تشويش على الإشارة', 'bool', 1, '', None),
    758: ('driving', 'Tamper', 'العبث بالجهاز', 'bool', 1, '', None),
    34: ('other', 'iButton', 'مفتاح التعريف iButton', 'num', 1, '', None),
}

# Meitrack (T711L): its report has named fields; app/tracker_protocols.py stores them under these numbers.
_M = {
    25: ('power', 'External voltage (vehicle)', 'جهد المركبة الخارجي', 'num', 0.01, 'V', None),
    24: ('power', 'Battery voltage (tracker)', 'جهد بطارية الجهاز', 'num', 0.01, 'V', None),
    **{n: ('io', f'Digital input {n}', f'المدخل الرقمي {n}', 'bool', 1, '', None) for n in range(1, 9)},
    **{10 + n: ('io', f'Digital output {n}', f'المخرج الرقمي {n}', 'bool', 1, '', None) for n in range(1, 9)},
    21: ('io', 'Analog input 1', 'المدخل التماثلي 1', 'num', 0.01, 'V', None),
    22: ('io', 'Analog input 2', 'المدخل التماثلي 2', 'num', 0.01, 'V', None),
    23: ('io', 'Analog input 3', 'المدخل التماثلي 3', 'num', 0.01, 'V', None),
    31: ('status', 'GNSS HDOP', 'دقة الموقع HDOP', 'num', 0.1, '', None),
    30: ('network', 'GSM signal', 'إشارة الشبكة', 'num', 1, '/ 31', None),
    32: ('counters', 'Total odometer', 'عداد المسافة الكلي', 'num', 0.001, 'km', None),
    33: ('counters', 'Run time', 'مدة التشغيل', 'num', 1, 's', None),
    34: ('driving', 'Event', 'الحدث', 'enum', 1, '', {
        1: 'Input 1 active (SOS)', 2: 'Input 2 active', 3: 'Input 3 active', 4: 'Input 4 active', 5: 'Input 5 active',
        9: 'Input 1 inactive', 10: 'Input 2 inactive', 11: 'Input 3 inactive', 12: 'Input 4 inactive', 13: 'Input 5 inactive',
        17: 'Low battery', 18: 'Low external power', 19: 'Speeding', 20: 'Entered geo-fence', 21: 'Left geo-fence',
        22: 'External power on', 23: 'External power off', 24: 'GPS signal lost', 25: 'GPS signal back', 26: 'Sleep', 27: 'Wake up',
        28: 'GPS antenna cut', 29: 'Reboot', 31: 'Heartbeat', 32: 'Heading change', 33: 'Distance interval', 34: 'Position reply',
        35: 'Time interval', 36: 'Tow', 40: 'Power off', 41: 'Stopped moving', 42: 'Started moving', 44: 'GSM jamming', 63: 'GSM jamming ended'}),
}

# power_scale and battery_scale: what turns the stored value into millivolts
CATALOGUES = {
    'teltonika': {'params': _T, 'inputs': {1: 1, 2: 2, 3: 3}, 'outputs': {179: 1, 180: 2, 380: 3}, 'ignition': 239, 'power_mv': 66,
                  'power_scale': 1, 'battery_mv': 67, 'first_input': 1, 'movement': 240, 'odometer_m': 16},
    'ruptela': {'params': _R, 'inputs': {2: 1, 3: 2, 4: 3, 5: 4}, 'outputs': {111: 1, 112: 2}, 'ignition': 409, 'power_mv': 29,
                'power_scale': 1, 'battery_mv': 30, 'first_input': 1, 'movement': 173, 'odometer_m': 65},
    'meitrack': {'params': _M, 'inputs': {n: n for n in range(1, 9)}, 'outputs': {10 + n: n for n in range(1, 9)}, 'ignition': None,
                 'power_mv': 25, 'power_scale': 10, 'battery_mv': 24, 'first_input': 1, 'movement': None, 'odometer_m': 32},
}
GROUPS = ('position', 'power', 'io', 'status', 'network', 'counters', 'driving', 'other')


def io_of(raw_io: str | dict | None) -> dict[int, int]:
    """The numbered values of a stored record ({"io": {"239": 1, ...}}), keys as numbers. Anything unreadable is nothing."""
    try:
        raw = json.loads(raw_io) if isinstance(raw_io, str) else (raw_io or {})
        io = raw.get('io', {}) if isinstance(raw, dict) else {}
        return {int(k): v for k, v in io.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    except (ValueError, TypeError, AttributeError):
        return {}


def _catalogue(vendor: str) -> dict:
    return CATALOGUES.get((vendor or '').lower(), {'params': {}, 'inputs': {}, 'outputs': {}, 'ignition': None, 'power_mv': None,
                                                   'power_scale': 1, 'battery_mv': None, 'first_input': 1, 'movement': None,
                                                   'odometer_m': None})


def movement_key(vendor: str) -> int | None:
    """The number under which the make's accelerometer says "moving", if it has one."""
    return _catalogue(vendor)['movement']


def odometer_key(vendor: str) -> int | None:
    """The number under which the make sends its own odometer in metres, if it has one."""
    return _catalogue(vendor)['odometer_m']


def first_input(vendor: str) -> int:
    """The number of the tracker's first digital input: 0 or 1, as the make counts."""
    return _catalogue(vendor)['first_input']


def inputs_of(vendor: str, io: dict[int, int]) -> dict[int, bool]:
    return {number: bool(io[key]) for key, number in _catalogue(vendor)['inputs'].items() if key in io}


def outputs_of(vendor: str, io: dict[int, int]) -> dict[int, bool]:
    return {number: bool(io[key]) for key, number in _catalogue(vendor)['outputs'].items() if key in io}


def tracker_ignition(vendor: str, io: dict[int, int]) -> bool | None:
    key = _catalogue(vendor)['ignition']
    return bool(io[key]) if key is not None and key in io else None


def power_mv(vendor: str, io: dict[int, int]) -> float | None:
    key = _catalogue(vendor)['power_mv']
    return float(io[key]) * _catalogue(vendor)['power_scale'] if key is not None and key in io else None


def power_says_on(millivolts: float | None) -> bool | None:
    """Engine running by the vehicle's voltage: the alternator lifts it above the resting battery (12 V or 24 V system)."""
    if millivolts is None or millivolts <= 0:
        return None
    return millivolts >= (POWER_ON_MV_24V if millivolts > SYSTEM_24V_ABOVE_MV else POWER_ON_MV_12V)


def valid_source(source: str) -> bool:
    if source in IGNITION_SOURCES:
        return True
    return source.startswith('input:') and source[6:].isdigit() and 0 <= int(source[6:]) <= MAX_INPUT


def resolved_source(vendor: str, source: str) -> str:
    """'auto' made definite: the tracker's own ignition signal when the make has one, otherwise its first input."""
    if source != 'auto':
        return source
    return 'tracker' if _catalogue(vendor)['ignition'] is not None else f'input:{first_input(vendor)}'


def ignition_of(vendor: str, io: dict[int, int], source: str) -> bool | None:
    """Is the engine on, by the device's setting? None: this record does not say (movement then decides the trips)."""
    if source == 'auto':
        # the tracker's own signal when this record carries it (a Ruptela sends it only when engine detection is configured),
        # otherwise the first input
        own = tracker_ignition(vendor, io)
        return own if own is not None else inputs_of(vendor, io).get(first_input(vendor))
    if source == 'tracker':
        return tracker_ignition(vendor, io)
    if source == 'power':
        return power_says_on(power_mv(vendor, io))
    if source.startswith('input:'):
        return inputs_of(vendor, io).get(int(source[6:]))
    return None


def valid_panic(setting: str) -> bool:
    return setting in ('auto', 'none') or (setting.isdigit() and 0 <= int(setting) <= MAX_INPUT)


def panic_number(vendor: str, setting: str, source: str) -> int | None:
    """Which input is the panic button. 'auto': the input after the ignition's (the second input when the ignition is not an
    input). Never the ignition's own input."""
    if setting == 'none':
        return None
    source = resolved_source(vendor, source)
    ignition_input = int(source[6:]) if source.startswith('input:') else None
    number = int(setting) if setting.isdigit() else (ignition_input if ignition_input is not None else first_input(vendor)) + 1
    return None if number == ignition_input else number


def _text(kind: str, value, scale, unit: str, names) -> tuple[object, str]:
    if kind == 'bool':
        return bool(value), 'on' if value else 'off'
    if kind == 'enum':
        return value, (names or {}).get(int(value), str(value))
    scaled = value * scale
    shown = f'{scaled:.3f}'.rstrip('0').rstrip('.') if scale != 1 else str(value)
    return (round(scaled, 3) if scale != 1 else value), f'{shown} {unit}'.strip()


def describe(vendor: str, io: dict[int, int]) -> list[dict]:
    """The record's parameters: [{key, group, name_en, name_ar, kind, value, text}], known ones first in catalogue order."""
    params = _catalogue(vendor)['params']
    out = []
    for key, (group, en, ar, kind, scale, unit, names) in params.items():
        if key in io:
            value, text = _text(kind, io[key], scale, unit, names)
            out.append({'key': str(key), 'group': group, 'name_en': en, 'name_ar': ar, 'kind': kind, 'value': value, 'text': text})
    for key in sorted(k for k in io if k not in params):
        out.append({'key': str(key), 'group': 'other', 'name_en': f'Parameter {key}', 'name_ar': f'المعامل {key}', 'kind': 'num',
                    'value': io[key], 'text': str(io[key])})
    return out


# ---- which signal is the ignition? -------------------------------------------------------------------------------------------
MIN_MOVING_RECORDS = 20         # fewer records of driving than this: not enough to judge
MOVING_KMH = 5.0
STANDING_KMH = 1.0
ON_WHILE_MOVING = 0.95          # an ignition signal is on in nearly every record of driving ...
MIN_OFF_RECORDS = 3             # ... and is also seen off (a signal that is always on says nothing)


def detect_ignition(vendor: str, records: list[dict]) -> dict:
    """Which signal follows the driving? `records`: [{'io': {...}, 'speed_kmh': float, 'fix': bool}], any order.

    Candidates: the tracker's own ignition signal, every digital input seen, and the vehicle's voltage. A candidate qualifies
    when it is on in at least 95 % of the records taken while driving and was also seen off. The first that qualifies, in that
    order, is the choice; none qualifying means 'movement'; too little driving means no choice yet (None).
    """
    moving = [r for r in records if r.get('fix') and (r.get('speed_kmh') or 0) > MOVING_KMH]
    seen_inputs = sorted({n for r in records for n in inputs_of(vendor, r['io'])})
    readers = []
    if _catalogue(vendor)['ignition'] is not None:
        readers.append(('tracker', lambda io: tracker_ignition(vendor, io)))
    readers += [(f'input:{n}', (lambda n: lambda io: inputs_of(vendor, io).get(n))(n)) for n in seen_inputs]
    if _catalogue(vendor)['power_mv'] is not None:
        readers.append(('power', lambda io: power_says_on(power_mv(vendor, io))))
    candidates = []
    for source, read in readers:
        while_moving = [v for v in (read(r['io']) for r in moving) if v is not None]
        everything = [v for v in (read(r['io']) for r in records) if v is not None]
        on_share = sum(while_moving) / len(while_moving) if while_moving else None
        off_seen = sum(1 for v in everything if not v)
        ok = bool(while_moving) and len(while_moving) >= MIN_MOVING_RECORDS and on_share >= ON_WHILE_MOVING and off_seen >= MIN_OFF_RECORDS
        candidates.append({'source': source, 'records': len(everything), 'moving_records': len(while_moving),
                           'on_while_moving_pct': None if on_share is None else round(on_share * 100, 1), 'off_records': off_seen,
                           'qualifies': ok})
    if len(moving) < MIN_MOVING_RECORDS:
        choice = None
    else:
        choice = next((c['source'] for c in candidates if c['qualifies']), 'movement')
    return {'choice': choice, 'records': len(records), 'moving_records': len(moving), 'candidates': candidates}
