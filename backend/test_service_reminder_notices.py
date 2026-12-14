"""Telling the driver about services of his vehicle that are due soon or overdue (December 2026): the rules, and that the job is wired."""
from datetime import date
from pathlib import Path

from app import service_reminders_logic as r

APP = Path(__file__).resolve().parent / "app"
TODAY = date(2026, 12, 14)


def item(status, km=None, days=None, en='Engine oil', ar='زيت المحرك', plate='ABC 1200'):
    return {'status': status, 'remaining_km': km, 'days_left': days, 'name_en': en, 'name_ar': ar, 'plate': plate}


def test_each_line_names_the_plate_the_service_and_how_far_it_is():
    assert r.notice_line(item('OVERDUE', km=-320))[0] == 'ABC 1200: Engine oil, overdue by 320 km.'
    assert r.notice_line(item('OVERDUE', km=900, days=-5))[0] == 'ABC 1200: Engine oil, overdue by 5 days.'
    assert r.notice_line(item('OVERDUE', days=0))[0] == 'ABC 1200: Engine oil, due today.'
    assert r.notice_line(item('DUE_SOON', km=1450, days=12))[0] == 'ABC 1200: Engine oil, 1,450 km left, 12 days left.'
    assert r.notice_line(item('DUE_SOON', km=300))[1] == 'ABC 1200: زيت المحرك، باقي 300 كم.'


def test_the_message_puts_overdue_first_then_english_then_arabic():
    body = r.notice_body([item('DUE_SOON', km=400, en='Tyres', ar='الإطارات'), item('OVERDUE', km=-50)])
    assert body.index('Engine oil') < body.index('Tyres') < body.index('Your company will arrange') < body.index('زيت المحرك') < body.index('شركتك')
    assert r.notice_title([item('DUE_SOON', km=400)]) == r.NOTICE_TITLE_SOON
    assert r.notice_title([item('DUE_SOON', km=400), item('OVERDUE', km=-1)]) == r.NOTICE_TITLE_OVERDUE
    assert len(r.NOTICE_TITLE_OVERDUE) <= 160 and len(r.NOTICE_TITLE_SOON) <= 160


def test_once_a_week_and_sooner_only_when_something_became_overdue():
    soon, late = [item('DUE_SOON', km=400)], [item('OVERDUE', km=-10)]
    assert not r.notice_due([], None, None, TODAY), 'nothing due, nothing sent'
    assert r.notice_due(soon, None, None, TODAY), 'first time'
    assert not r.notice_due(soon, r.NOTICE_TITLE_SOON, date(2026, 12, 10), TODAY), 'a week has not passed'
    assert r.notice_due(soon, r.NOTICE_TITLE_SOON, date(2026, 12, 7), TODAY), 'a week later, again'
    assert r.notice_due(late, r.NOTICE_TITLE_SOON, date(2026, 12, 13), TODAY), 'it became overdue since the last message'
    assert not r.notice_due(late, r.NOTICE_TITLE_SOON, TODAY, TODAY), 'not twice on one day'
    assert not r.notice_due(late, r.NOTICE_TITLE_OVERDUE, date(2026, 12, 10), TODAY), 'already told it is overdue this week'


def test_the_job_runs_in_the_daytime_monitor_and_tells_only_drivers_who_can_read_it():
    job = (APP / "features" / "service_reminders.py").read_text(encoding="utf-8").split("def send_service_reminders")[1]
    assert "if not day_rules.reminder_hours(now):" in job, "daytime in Riyadh only"
    assert "Vehicle.assigned_driver_id.is_not(None)" in job, "the driver who holds the vehicle"
    assert "pg_advisory_xact_lock(815002)" in job and "link_kind = :k AND link_id = :d" in job
    assert "if driver_id not in reachable[company_id]:" in job
    assert "notify_drivers(told)" in job
    monitor = (APP / "connectivity_alerts.py").read_text(encoding="utf-8")
    assert "send_service_reminders(session)" in monitor and "NUQATI_SERVICE_REMINDERS_FAILED" in monitor
