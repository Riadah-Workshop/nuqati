"""Live check of the service messages to drivers on a real PostgreSQL database. Uses the companies of test_class_thresholds_postgres.py.

    NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://.../nuqati_test \
    PYTHONPATH=backend pytest -q backend/test_service_reminder_notices_postgres.py

Skipped when the variable is not set."""
import os
from datetime import datetime, timezone

import pytest

if not os.getenv('NUQATI_TEST_DATABASE_URL', ''):
    pytest.skip('Set NUQATI_TEST_DATABASE_URL to a disposable PostgreSQL test database', allow_module_level=True)

from sqlalchemy import text  # noqa: E402

from app import service_reminders_logic as rules  # noqa: E402
from app.features import service_reminders as feature  # noqa: E402
from app.models import MaintenanceSchedule  # noqa: E402
from test_class_thresholds_postgres import SessionLocal, fresh_throttle, world as class_world  # noqa: E402,F401

MORNING = datetime(2026, 12, 14, 7, 0, tzinfo=timezone.utc)      # 10:00 in Riyadh
NIGHT = datetime(2026, 12, 14, 21, 0, tzinfo=timezone.utc)       # midnight in Riyadh
NEXT_DAY = datetime(2026, 12, 15, 7, 0, tzinfo=timezone.utc)


@pytest.fixture
def world(class_world, fresh_throttle):  # noqa: F811
    def clean():
        with SessionLocal() as db:
            db.execute(text('''DELETE FROM announcement_recipients WHERE announcement_id IN
                               (SELECT id FROM announcements WHERE company_id = :c)'''), {'c': class_world['company_a']})
            db.execute(text('DELETE FROM announcements WHERE company_id = :c'), {'c': class_world['company_a']})
            db.execute(text('DELETE FROM maintenance_schedules WHERE company_id = :c'), {'c': class_world['company_a']})
            db.commit()
    clean()
    yield class_world
    clean()


def messages(driver_id):
    with SessionLocal() as db:
        return [tuple(r) for r in db.execute(text('''SELECT a.title, a.body FROM announcements a
                                                     JOIN announcement_recipients x ON x.announcement_id = a.id
                                                     WHERE a.link_kind = :k AND x.driver_id = :d ORDER BY a.id'''),
                                            {'k': rules.NOTICE_LINK, 'd': driver_id}).all()]


def test_the_holder_is_told_once_and_again_when_a_service_becomes_overdue(world):
    with SessionLocal() as db:   # the LV vehicle (odometer 1000 km) is held by driver lv; the HV vehicle's reminders are all fine
        db.add(MaintenanceSchedule(company_id=world['company_a'], vehicle_id=world['veh_lv'], service_type='ENGINE_OIL',
                                   interval_km=5000, last_service_km=-3700, warning_before_km=500))     # 300 km left: due soon
        db.add(MaintenanceSchedule(company_id=world['company_a'], vehicle_id=world['veh_hv'], service_type='TYRES',
                                   interval_km=40000, last_service_km=0, warning_before_km=500))
        db.commit()
        assert feature.send_service_reminders(db, NIGHT) == 0, 'nobody is woken at night'
        assert feature.send_service_reminders(db, MORNING) == 1
        assert feature.send_service_reminders(db, MORNING) == 0, 'not twice'
    sent = messages(world['lv']['id'])
    assert len(sent) == 1 and sent[0][0] == rules.NOTICE_TITLE_SOON and 'Engine oil, 300 km left.' in sent[0][1]
    assert messages(world['hv']['id']) == []

    with SessionLocal() as db:   # the next day the oil is overdue: told again, sooner than a week
        db.execute(text("UPDATE announcements SET created_at = :t WHERE company_id = :c"), {'t': MORNING, 'c': world['company_a']})
        db.execute(text('UPDATE maintenance_schedules SET last_service_km = -4200 WHERE vehicle_id = :v'), {'v': world['veh_lv']})
        db.commit()
        assert feature.send_service_reminders(db, NEXT_DAY) == 1
    sent = messages(world['lv']['id'])
    assert len(sent) == 2 and sent[1][0] == rules.NOTICE_TITLE_OVERDUE and 'overdue by 200 km' in sent[1][1]
