"""Service reminders (December 2026): the rules that need no database (test_service_reminders_logic.py).

A reminder is one service of one vehicle, due by distance, by time, or by both: whichever comes first. It is kept in
`maintenance_schedules`, the table the four first services always used, so the driver's app and every earlier page keep working.

    interval_km        0 = not by distance          last_service_km    the odometer at the last service
    interval_months    empty = not by time          last_service_on    the day of the last service
    warning_before_km / warning_before_days         how early it becomes "due soon"

State: OVERDUE when either limit is reached; DUE_SOON inside either warning; OK otherwise; UNKNOWN when it is only by distance
and the vehicle has no odometer reading. A forecast day is given from the vehicle's average distance a day over the last 30 days.

The four first services (CORE) are the ones the driver's app knows and confirms; they always keep a distance interval.
A service program is a list of services with their intervals, applied to all vehicles, a class, or a group of vehicles."""
from datetime import date, timedelta

from .vehicle_classes import VEHICLE_CLASSES

CORE = ('ENGINE_OIL', 'SPARK_PLUGS', 'TRANSMISSION_OIL', 'TYRES')
# code: (English, Arabic). The order is the order of the screen's list.
CATALOG = {
    'ENGINE_OIL': ('Engine oil', 'زيت المحرك'),
    'OIL_FILTER': ('Oil filter', 'فلتر الزيت'),
    'TRANSMISSION_OIL': ('Gear / transmission oil', 'زيت القير'),
    'DIFFERENTIAL_OIL': ('Differential oil', 'زيت الدفرنس'),
    'AIR_FILTER': ('Air filter', 'فلتر الهواء'),
    'CABIN_FILTER': ('AC / cabin filter', 'فلتر المكيف'),
    'FUEL_FILTER': ('Fuel filter', 'فلتر الوقود'),
    'SPARK_PLUGS': ('Spark plugs', 'شمعات الإشعال'),
    'BRAKE_PADS': ('Brake pads', 'فحمات الفرامل'),
    'BRAKE_FLUID': ('Brake fluid', 'زيت الفرامل'),
    'COOLANT': ('Coolant', 'سائل التبريد'),
    'POWER_STEERING_FLUID': ('Power steering fluid', 'زيت الدركسون'),
    'BATTERY': ('Battery', 'البطارية'),
    'TYRES': ('Tyres', 'الإطارات'),
    'TYRE_ROTATION': ('Tyre rotation', 'تدوير الإطارات'),
    'WHEEL_ALIGNMENT': ('Wheel alignment & balancing', 'وزن الأذرعة والترصيص'),
    'TIMING_BELT': ('Timing belt', 'سير التايمن'),
    'AC_SERVICE': ('AC service', 'صيانة المكيف'),
    'WIPERS': ('Wiper blades', 'مساحات الزجاج'),
    'GENERAL_INSPECTION': ('General inspection', 'فحص عام'),
    'CUSTOM': ('Other service', 'خدمة أخرى'),
}
NAME_MAX = 60
STATES = ('OVERDUE', 'DUE_SOON', 'OK', 'UNKNOWN')
MANAGERS = ('super_admin', 'company_admin', 'fleet_manager')
TARGETS = ('all', 'class', 'group')


def clean_name(value) -> str:
    return ' '.join(str(value or '').split())[:NAME_MAX]


def service_name(service_type: str, custom_name: str = '') -> tuple:
    """(English, Arabic) name shown for a reminder."""
    if service_type == 'CUSTOM' and custom_name:
        return custom_name, custom_name
    return CATALOG.get(service_type, (service_type, service_type))


def add_months(day: date, months: int) -> date:
    """The same day `months` later; the last day of the month when that month is shorter (31 January + 1 month = 28/29 February)."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    for last in (31, 30, 29, 28):
        try:
            return date(year, month, min(day.day, last))
        except ValueError:
            continue
    raise ValueError('no such day')


def interval_problem(service_type, custom_name, interval_km, interval_months, warning_before_km, warning_before_days) -> str:
    """Why this reminder (or program item) cannot be saved, or '' when it can."""
    if service_type not in CATALOG:
        return 'Unsupported service type'
    if service_type == 'CUSTOM' and not clean_name(custom_name):
        return 'Give the service a name'
    by_km = interval_km is not None and interval_km > 0
    by_time = interval_months is not None and interval_months > 0
    if not by_km and not by_time:
        return 'Set an interval in km, in months, or both'
    if service_type in CORE and not by_km:
        return 'This service needs an interval in km (the driver app follows it by distance)'
    if by_km and not 100 <= interval_km <= 500000:
        return 'The km interval must be between 100 and 500000'
    if by_time and not 1 <= interval_months <= 120:
        return 'The months interval must be between 1 and 120'
    if warning_before_km is not None and not 0 <= warning_before_km <= 20000:
        return 'The km warning must be between 0 and 20000'
    if warning_before_days is not None and not 0 <= warning_before_days <= 180:
        return 'The days warning must be between 0 and 180'
    return ''


def view(*, interval_km, interval_months, last_service_km, last_service_on, warning_before_km, warning_before_days,
         odometer_km, today: date, daily_km: float | None = None) -> dict:
    """Everything computed about one reminder: where it is due, how much is left, a forecast day, and its state."""
    by_km = bool(interval_km and interval_km > 0)
    by_time = bool(interval_months and interval_months > 0 and last_service_on is not None)
    next_due_km = (last_service_km or 0) + interval_km if by_km else None
    remaining_km = next_due_km - odometer_km if by_km and odometer_km is not None else None
    due_on = add_months(last_service_on, interval_months) if by_time else None
    days_left = (due_on - today).days if due_on is not None else None
    forecast_on = None
    if remaining_km is not None and daily_km and daily_km > 0:
        forecast_on = today + timedelta(days=max(0, min(3650, round(remaining_km / daily_km))))
    expected_on = min([d for d in (due_on, forecast_on) if d is not None], default=None)
    overdue = (remaining_km is not None and remaining_km <= 0) or (days_left is not None and days_left <= 0)
    soon = (remaining_km is not None and remaining_km <= (warning_before_km or 0)) or (days_left is not None and days_left <= (warning_before_days or 0))
    if overdue:
        state = 'OVERDUE'
    elif soon:
        state = 'DUE_SOON'
    elif remaining_km is None and days_left is None:
        state = 'UNKNOWN'
    else:
        state = 'OK'
    # how far through the interval, 0 to 1 (the bar on the screen): the further of the two
    parts = []
    if by_km and remaining_km is not None:
        parts.append(1 - remaining_km / interval_km)
    if by_time:
        total = (due_on - last_service_on).days or 1
        parts.append(1 - days_left / total)
    used = max(0.0, min(1.0, max(parts))) if parts else None
    return {'next_due_km': next_due_km, 'remaining_km': remaining_km, 'due_on': due_on, 'days_left': days_left,
            'forecast_on': forecast_on, 'expected_on': expected_on, 'status': state, 'used': None if used is None else round(used, 3)}


def summary(states) -> dict:
    out = {'overdue': 0, 'due_soon': 0, 'ok': 0, 'unknown': 0}
    for state in states:
        out[state.lower()] += 1
    return out


def urgency(item: dict) -> tuple:
    """Sort key: overdue first, then due soon, each by what is nearest."""
    rank = STATES.index(item['status'])
    days = item['days_left'] if item.get('days_left') is not None else 99999
    km = item['remaining_km'] if item.get('remaining_km') is not None else 9999999
    return rank, min(days, km / 50), item.get('plate') or ''


def target_problem(kind, target_class, group_id) -> str:
    if kind not in TARGETS:
        return 'Choose what the program applies to'
    if kind == 'class' and target_class not in VEHICLE_CLASSES:
        return 'Choose the vehicle class'
    if kind == 'group' and not group_id:
        return 'Choose the vehicle group'
    return ''
