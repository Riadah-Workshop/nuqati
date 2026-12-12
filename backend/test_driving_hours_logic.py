"""Driving hours worked out from trips (app/driving_hours_logic.py)."""
from datetime import datetime, timedelta, timezone

from app import driving_hours_logic as h

ALL = {c: True for c in h.CHECKS}
T0 = datetime(2026, 12, 13, 5, 0, tzinfo=timezone.utc)       # Sunday 08:00 Riyadh


def trip(start_min, length_min, passenger=False, open_=False):
    start = T0 + timedelta(minutes=start_min)
    return (start, None if open_ else start + timedelta(minutes=length_min), passenger)


def run(trips, now_min, values=None, checks=None):
    return h.analyse(trips, values or dict(h.TGA), checks or ALL, T0 + timedelta(minutes=now_min))


def kinds(state):
    return [f['check'] for f in state['findings']]


def test_new_companies_start_with_the_tga_values_for_every_class():
    s = h.default_settings()
    assert s['enabled'] is True and all(s['checks'].values()) and set(s['classes']) == set(h.CLASSES)
    assert all(v == h.TGA for v in s['classes'].values())
    assert h.TGA == {'continuous_min': 270, 'break_min': 45, 'daily_min': 540, 'extended_daily_min': 600, 'extended_days': 2,
                     'rest_min': 660, 'weekly_min': 3360, 'fortnight_min': 5400}
    assert h.setting_key(4) == 'driving_hours:4'


def test_a_stored_value_never_breaks_the_page():
    assert h.normalize(None) == h.default_settings() and h.normalize('x') == h.default_settings()
    s = h.normalize({'enabled': False, 'checks': {'rest': False, 'nope': True, 'daily': 'yes'},
                     'classes': {'BU': {'daily_min': 600, 'break_min': 5, 'x': 1}, 'ZZ': {}}})
    assert s['enabled'] is False and s['checks']['rest'] is False and s['checks']['daily'] is True
    assert s['classes']['BU']['daily_min'] == 600 and s['classes']['BU']['break_min'] == 45 and 'ZZ' not in s['classes']


def test_the_dashboard_cannot_send_nonsense():
    assert h.problem({'checks': {'rest': False}, 'classes': {'HV': {'continuous_min': 240}}}) is None
    for bad in ('x', {'enabled': 'yes'}, {'checks': {'nap': True}}, {'checks': {'rest': 1}}, {'classes': {'XX': {}}},
                {'classes': {'LV': {'speed': 3}}}, {'classes': {'LV': {'break_min': 5}}}, {'classes': {'LV': {'daily_min': 60.5}}},
                {'classes': {'LV': {'daily_min': True}}}, {'classes': {'LV': {'extended_daily_min': 500}}},
                {'classes': {'LV': {'continuous_min': 600, 'daily_min': 500, 'extended_daily_min': 600}}},
                {'classes': {'LV': {'weekly_min': 3000, 'fortnight_min': 2000}}}):
        assert h.problem(bad), bad
    before = h.default_settings()
    after = h.merge(before, {'checks': {'weekly': False}, 'classes': {'BU': {'daily_min': 600}}})
    assert after['checks']['weekly'] is False and after['classes']['BU']['daily_min'] == 600 and after['classes']['LV'] == h.TGA
    assert h.changed(before, after) == ['checks.weekly', 'BU.daily_min']


def test_a_short_stop_does_not_reset_the_clock_but_a_break_does():
    state = run([trip(0, 120), trip(150, 120)], 270)          # a 30-min stop: 4 h counted
    assert state['since_break_min'] == 240 and state['break_due_in_min'] == 30 and state['driving_now']
    state = run([trip(0, 120), trip(165, 120)], 285)          # a 45-min stop: a new count
    assert state['since_break_min'] == 120 and state['break_due_in_min'] == 150
    assert run([trip(0, 120)], 300)['break_due_in_min'] is None     # parked longer than a break: nothing is due


def test_driving_past_the_limit_is_a_break_overdue():
    state = run([trip(0, 200), trip(210, 100)], 310)
    assert kinds(state) == ['continuous'] and state['findings'][0]['over_min'] == 30
    assert state['findings'][0]['at'] == T0 + timedelta(minutes=280) and state['break_due_in_min'] == -30
    assert h.app_line(state) == 'Take a break now' and h.app_line(run([trip(0, 100)], 100)) == 'Break in 2 h 50 min'
    assert h.app_line(run([trip(0, 250)], 250), english=False) == 'استراحة بعد 20 د'
    assert run([trip(0, 300, passenger=True)], 300)['findings'] == []                  # a passenger does not drive
    assert kinds(run([trip(0, 300)], 300, checks={**ALL, 'continuous': False})) == []  # the company turned the check off


def test_a_trip_still_running_counts_until_now():
    state = run([trip(0, 0, open_=True)], 280)
    assert state['since_break_min'] == 280 and kinds(state) == ['continuous']


def test_the_day_allows_two_longer_days_a_week():
    # three days of 9 h 40: the first two are the week's longer days, the third is over by 40 min
    trips = []
    for d in range(3):
        base = d * 1440
        trips += [trip(base, 270), trip(base + 315, 270), trip(base + 630, 40)]
    state = run(trips, 3 * 1440, checks={**ALL, 'continuous': False})
    assert kinds(state) == ['daily'] and state['findings'][0]['over_min'] == 40 and state['findings'][0]['day'] == '2026-12-15'


def test_too_little_rest_between_two_days():
    # 08:00-12:00 and 20:00-23:00 then 05:00 next day after only 6 h: one stretch of 21 h with no 11-hour rest
    state = run([trip(0, 240), trip(720, 180), trip(1260, 60)], 1320, checks={**ALL, 'continuous': False, 'daily': False})
    assert kinds(state) == ['rest'] and state['findings'][0]['at'] == T0 + timedelta(hours=13)
    assert run([trip(0, 240), trip(240 + 660 + 60, 60)], 1100)['findings'] == []       # 12 h apart: rested


def test_the_week_and_two_weeks():
    trips = [trip(d * 1440, 540) for d in range(7)]                                   # 63 h in one week
    state = run(trips, 7 * 1440, checks={**ALL, 'continuous': False, 'daily': False, 'rest': False})
    assert kinds(state) == ['weekly'] and state['findings'][0]['over_min'] == 63 * 60 - 3360
    two = [trip(d * 1440, 400) for d in range(14)]                                    # 46 h 40 a week, 93 h 20 in two
    state = run(two, 14 * 1440, checks={**ALL, 'continuous': False, 'daily': False, 'rest': False})
    assert kinds(state) == ['fortnight'] and state['findings'][0]['over_min'] == 14 * 400 - 5400


def test_a_trip_over_midnight_is_split_between_the_days():
    days = h.per_day(h.intervals([(datetime(2026, 12, 13, 20, 0, tzinfo=timezone.utc), datetime(2026, 12, 13, 22, 0, tzinfo=timezone.utc), False)],
                                 T0 + timedelta(days=2)))
    assert {d.isoformat(): m for d, m in days.items()} == {'2026-12-13': 60.0, '2026-12-14': 60.0}     # 23:00-01:00 Riyadh


def test_the_export_has_one_line_per_finding():
    state = run([trip(0, 300)], 300)
    rows = h.report_rows([{'name': 'Ali', 'vehicle_class': 'HV', 'state': state}])
    assert rows[0] == ['Driver', 'Vehicle class', 'Check', 'When (Riyadh)', 'Minutes over']
    assert rows[1] == ['Ali', 'HV', 'Break overdue', '2026-12-13 12:30', '30']


def test_the_app_counts_down_to_the_break_and_warns_with_sound():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    app = (root / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
    assert "await call('/api/v1/mobile/driving-hours')" in app and 'if(!mounted||token.isEmpty||privacyMode||isPassenger)return;' in app
    assert 'drivingHoursTimer=Timer.periodic(const Duration(minutes:5)' in app and 'drivingHoursTick=Timer.periodic(const Duration(seconds:30)' in app
    assert 'drivingHoursTimer?.cancel();drivingHoursTick?.cancel();' in app
    assert "breakWarned.add('$key/$w')" in app and "breakWarned.add('$key/0')" in app       # each warning once per break
    assert app.count("title:tr('Driving hours','ساعات القيادة')") == 2 and 'showViolationAlert(' in app
    assert 'if(drivingHoursLine.isNotEmpty)Padding(padding:EdgeInsets.only(bottom:screen.fit(8)),child:NuqatiBreakLine(' in app
    assert 'class NuqatiBreakLine extends StatelessWidget' in (root / 'driver_app' / 'nuqati_adaptive.dart').read_text(encoding='utf-8')
