"""Event rules at three levels (December 2026): the rules that need no database (test_event_rules_logic.py).

Which values judge a vehicle is decided in this order, the first that exists wins:

    1. the vehicle's own exception
    2. the rule of the group the vehicle is in (a group the company made: "Buses", "Tankers")
    3. the values of the vehicle's class (motorcycle, light vehicle, medium truck, heavy truck or bus), when the class has its own
    4. the company's default

The rule goes with the vehicle, not with the driver: a driver is judged by the vehicle he is driving on that trip.

An exception or a group rule carries all five values, and may also carry its own switches for the seven driving events
(speeding, harsh and aggressive acceleration and braking, cornering). A switch it does not carry follows the company's switch.
Geofence events are a matter of places, not of vehicles: they keep the company's switch only.

The routes are in features/event_rules.py; the lookups in features/fleet_settings.py."""

VALUE_KEYS = ('speeding_kmh', 'harsh_accel_ms2', 'harsh_brake_ms2', 'aggressive_accel_ms2', 'aggressive_brake_ms2')
DRIVING_KINDS = ('speeding', 'excessive_speeding', 'harsh_acceleration', 'excessive_harsh_acceleration', 'harsh_braking',
                 'excessive_harsh_braking', 'harsh_cornering')
SOURCES = ('vehicle', 'group', 'class', 'company')
NAME_MAX = 60
LIMITS = {'speeding_kmh': (20, 200), 'harsh_accel_ms2': (1, 10), 'harsh_brake_ms2': (1, 10),
          'aggressive_accel_ms2': (1, 20), 'aggressive_brake_ms2': (1, 20)}


def clean_name(value):
    """A group's name: trimmed, single spaces, at most NAME_MAX characters. '' when nothing is left."""
    return ' '.join(str(value or '').split())[:NAME_MAX]


def values_problem(values):
    """Why these five values cannot be saved, or '' when they can."""
    for key in VALUE_KEYS:
        value = values.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f'{key} is required'
        low, high = LIMITS[key]
        if not low <= value <= high:
            return f'{key} must be between {low} and {high}'
    if values['aggressive_accel_ms2'] <= values['harsh_accel_ms2'] or values['aggressive_brake_ms2'] <= values['harsh_brake_ms2']:
        return 'Aggressive thresholds must exceed harsh thresholds'
    return ''


def clean_enabled(raw):
    """The switches a rule carries: only the seven driving events, only true or false. None when it carries none (follows the company)."""
    if not isinstance(raw, dict):
        return None
    out = {kind: raw[kind] for kind in DRIVING_KINDS if isinstance(raw.get(kind), bool)}
    return out or None


def pick(vehicle_rule, group_rule, class_rule):
    """(the rule that applies, its source). Each argument is a rule or None; the company's default is ('company') when all are None."""
    if vehicle_rule is not None:
        return vehicle_rule, 'vehicle'
    if group_rule is not None:
        return group_rule, 'group'
    if class_rule is not None:
        return class_rule, 'class'
    return None, 'company'


def merge_enabled(company_enabled, rule_enabled):
    """The company's switches with the rule's own switches for driving events laid over them."""
    out = dict(company_enabled)
    for kind, value in (clean_enabled(rule_enabled) or {}).items():
        out[kind] = value
    return out
