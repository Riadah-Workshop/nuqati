"""Service reminders by distance or time and service programs: the rules (app/service_reminders_logic.py) and the wiring read
from the source. No database needed; the routes run on a real database in test_service_reminders_postgres.py."""
from datetime import date
from pathlib import Path

from app import service_reminders_logic as r

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
ROUTES = (APP / "features" / "service_reminders.py").read_text(encoding="utf-8")
MAINTENANCE = (APP / "features" / "maintenance.py").read_text(encoding="utf-8")
TODAY = date(2026, 12, 7)


def see(**changes):
    base = dict(interval_km=10000, interval_months=None, last_service_km=50000, last_service_on=None, warning_before_km=500,
                warning_before_days=14, odometer_km=52000, today=TODAY, daily_km=None)
    return r.view(**{**base, **changes})


def test_by_distance_as_before():
    assert see()["status"] == "OK" and see()["remaining_km"] == 8000 and see()["next_due_km"] == 60000
    assert see(odometer_km=59600)["status"] == "DUE_SOON"
    assert see(odometer_km=60000)["status"] == "OVERDUE" and see(odometer_km=61000)["remaining_km"] == -1000
    assert see(odometer_km=None)["status"] == "UNKNOWN"


def test_by_time():
    by_time = dict(interval_km=0, interval_months=6, odometer_km=None)
    ok = see(**by_time, last_service_on=date(2026, 10, 1))
    assert (ok["status"], ok["due_on"], ok["days_left"], ok["remaining_km"], ok["next_due_km"]) == ("OK", date(2027, 4, 1), 115, None, None)
    assert see(**by_time, last_service_on=date(2026, 6, 15))["status"] == "DUE_SOON"       # due 15 December: 8 days left
    assert see(**by_time, last_service_on=date(2026, 6, 7))["status"] == "OVERDUE"        # due today
    assert see(**by_time, last_service_on=None)["status"] == "UNKNOWN", "no last service day and no odometer: nothing to count from"


def test_whichever_comes_first():
    both = dict(interval_months=6, last_service_on=date(2026, 6, 1))      # the time ran out on 1 December
    assert see(**both)["status"] == "OVERDUE", "plenty of km left, but the months are over"
    fresh = dict(interval_months=12, last_service_on=date(2026, 11, 1))
    assert see(**fresh, odometer_km=59900)["status"] == "DUE_SOON", "plenty of time left, but the km are nearly used"
    assert see(**fresh)["status"] == "OK"


def test_the_forecast_day_uses_the_vehicles_own_daily_distance():
    assert see(daily_km=100)["forecast_on"] == date(2027, 2, 25) and see(daily_km=100)["expected_on"] == date(2027, 2, 25)
    assert see(daily_km=0)["forecast_on"] is None and see(daily_km=None)["forecast_on"] is None
    assert see(odometer_km=61000, daily_km=100)["forecast_on"] == TODAY, "already past: not a day in the past"
    both = see(interval_months=1, last_service_on=date(2026, 12, 1), daily_km=100)
    assert both["expected_on"] == date(2027, 1, 1), "the earlier of the time limit and the forecast"


def test_the_bar_shows_the_further_of_the_two():
    assert see()["used"] == 0.2 and see(odometer_km=70000)["used"] == 1.0 and see(odometer_km=None)["used"] is None
    assert see(interval_months=2, last_service_on=date(2026, 11, 7))["used"] > 0.45


def test_months_end_on_a_real_day():
    assert r.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28) and r.add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert r.add_months(date(2026, 11, 15), 3) == date(2027, 2, 15) and r.add_months(date(2026, 12, 7), 12) == date(2027, 12, 7)


def test_what_can_be_saved():
    ok = lambda *a: r.interval_problem(*a) == ""
    assert ok("OIL_FILTER", "", 10000, None, 500, 14) and ok("BATTERY", "", None, 24, 500, 30) and ok("ENGINE_OIL", "", 5000, 6, 500, 14)
    assert ok("CUSTOM", "Fire extinguisher check", None, 12, 0, 30)
    assert "km, in months" in r.interval_problem("BATTERY", "", None, None, 500, 14) and "km, in months" in r.interval_problem("BATTERY", "", 0, 0, 500, 14)
    assert "name" in r.interval_problem("CUSTOM", "   ", 5000, None, 500, 14)
    assert r.interval_problem("ROCKET_FUEL", "", 5000, None, 500, 14) == "Unsupported service type"
    assert "between 100 and 500000" in r.interval_problem("AIR_FILTER", "", 50, None, 500, 14)
    assert "between 1 and 120" in r.interval_problem("AIR_FILTER", "", None, 500, 500, 14)
    assert "days warning" in r.interval_problem("AIR_FILTER", "", None, 6, 500, 400)
    for core in r.CORE:
        assert "needs an interval in km" in r.interval_problem(core, "", None, 6, 500, 14), "the driver app follows these by distance"


def test_the_catalog_names_every_service_in_both_languages_and_keeps_the_first_four():
    assert set(r.CORE) <= set(r.CATALOG) and len(r.CATALOG) >= 20
    for code, (english, arabic) in r.CATALOG.items():
        assert english and arabic and english != arabic, code
    assert r.service_name("TRANSMISSION_OIL") == ("Gear / transmission oil", "زيت القير")
    assert r.service_name("CUSTOM", "Crane test") == ("Crane test", "Crane test") and r.service_name("CUSTOM", "")[0] == "Other service"


def test_the_list_starts_with_what_is_most_urgent():
    items = [{"status": "OK", "days_left": 100, "remaining_km": None, "plate": "A"}, {"status": "OVERDUE", "days_left": None, "remaining_km": -50, "plate": "B"},
             {"status": "DUE_SOON", "days_left": 3, "remaining_km": None, "plate": "C"}, {"status": "OVERDUE", "days_left": -40, "remaining_km": None, "plate": "D"},
             {"status": "UNKNOWN", "days_left": None, "remaining_km": None, "plate": "E"}]
    assert [item["plate"] for item in sorted(items, key=r.urgency)] == ["D", "B", "C", "A", "E"]
    assert r.summary(item["status"] for item in items) == {"overdue": 2, "due_soon": 1, "ok": 1, "unknown": 1}


def test_a_program_applies_to_all_a_class_or_a_group():
    assert r.target_problem("all", None, None) == "" and r.target_problem("class", "HV", None) == "" and r.target_problem("group", None, 7) == ""
    assert r.target_problem("class", "XL", None) and r.target_problem("group", None, None) and r.target_problem("fleet", None, None)


def test_the_drivers_app_keeps_its_four_services():
    assert 'SERVICE_TYPES = {"ENGINE_OIL", "SPARK_PLUGS", "TRANSMISSION_OIL", "TYRES"}' in MAINTENANCE
    assert MAINTENANCE.count("MaintenanceSchedule.service_type.in_(SERVICE_TYPES)") == 2, "reminders and vehicle care"
    records = (APP / "features" / "service_records.py").read_text(encoding="utf-8")
    assert "MaintenanceSchedule.service_type.in_(SERVICE_TYPES)" in records, "service history"


def test_who_sets_reminders_and_that_it_is_recorded():
    assert r.MANAGERS == ("super_admin", "company_admin", "fleet_manager")
    assert "allow(user,'super_admin','company_admin','fleet_manager')" in MAINTENANCE.split("def upsert_maintenance")[1].split("def ")[0]
    for helper in ("def _own_reminder", "def _own_program"):
        body = ROUTES.split(helper)[1].split("\n\n\n")[0]
        assert "allow(user, *rules.MANAGERS)" in body and "scope(user, row" in body, helper
    for action in ("service_reminder.save", "service_reminder.delete", "service_reminder.done", "service_program.create", "service_program.update",
                   "service_program.delete", "service_program.apply"):
        assert f"audit(db, '{action}'" in ROUTES, action
    access = (APP / "access_control.py").read_text(encoding="utf-8")
    assert "('/api/v1/service-reminders', ('maintenance',), ('vehicles',), False)" in access, "a custom role's Maintenance Alerts level decides"


def test_applying_a_program_keeps_each_vehicles_last_service():
    apply = ROUTES.split("def apply_service_program")[1]
    assert "last_service_km=vehicle.odometer_km or 0" in apply, "a new reminder counts from where the vehicle is"
    assert "row.last_service_km =" not in apply, "an existing reminder keeps its last service reading"
    assert "row.program_id = program_id" in apply
    assert "row.program_id = None   # set by hand" in ROUTES.split("def save_service_reminder")[1].split("def _own_reminder")[0]


def test_the_migration_keeps_every_reminder_that_exists():
    migration = (APP / "migrations" / "versions" / "0023_service_reminders.py").read_text(encoding="utf-8")
    assert 'revision = "0023"' in migration and 'down_revision = "0022"' in migration
    assert "ADD COLUMN warning_before_days integer NOT NULL DEFAULT 14" in migration and "ADD COLUMN custom_name varchar(60) NOT NULL DEFAULT ''" in migration
    assert "ADD COLUMN interval_months integer\")" in migration and "REFERENCES service_programs(id) ON DELETE SET NULL" in migration
    assert "ALTER COLUMN" not in migration, "nothing that exists is changed"
    purge = (APP / "features" / "admin_records.py").read_text(encoding="utf-8")
    assert purge.index("UPDATE maintenance_schedules SET program_id = NULL WHERE company_id") < purge.index("DELETE FROM service_programs WHERE company_id")


def test_the_dashboard_has_four_tabs_and_the_reminders_screen():
    web = ROOT.parent / "web" / "src"
    app = (web / "App.tsx").read_text(encoding="utf-8")
    header = app.split('titleEn="Maintenance Alerts"')[1].split("{odometerSection==='record'")[0]
    for tab in ("{id:'reminders',en:'Reminders'", "{id:'odometers',en:'Odometers'", "{id:'records',en:'Service history'", "{id:'oil',en:'Oil-life estimator'"):
        assert tab in header, tab
    assert header.count("{id:'") == 4, "eight tabs became four"
    # what were tabs are still pages, chosen in a second row: nothing was taken away
    for page in ("'odometer-current','Current odometers'", "'odometer-history','Odometer history'", "'odometer-record','Record a reading'",
                 "'service-records','Invoices and warranty'", "'history','Driver service history'"):
        assert page in header, page
    assert "{maintenanceSection==='reminders'&&<ServiceReminders key={activeCompanyId}" in header
    assert "useState<'reminders'|'alerts'|" in app and ">('reminders');" in app, "the page opens on Reminders"
    page = (web / "ServiceReminders.tsx").read_text(encoding="utf-8")
    for call in ("`/api/v1/service-reminders${query}`", "'/api/v1/service-reminders',{method:'PUT'", "`/api/v1/service-reminders/${item.id}`,{method:'DELETE'}",
                 "`/api/v1/service-reminders/${done.item.id}/done`,{method:'POST'", "'/api/v1/service-programs',{method:'POST',body}",
                 "`/api/v1/service-programs/${programDraft.id}`,{method:'PUT',body}", "`/api/v1/service-programs/${program.id}/apply`,{method:'POST'}",
                 "`/api/v1/service-programs/${program.id}`,{method:'DELETE'}"):
        assert call in page, call
    assert "const can=data.can_manage;" in page and "{can&&<td className=\"nq-sr-row-actions\">" in page, "someone who only reads sees no buttons"
    assert "...(item.service_type!=='TYRES'?[{id:'delete'" in page, "the tyre reminder has no Delete"
    assert page.count("window.confirm(") == 4, "delete a reminder, open a ticket, apply a program, delete a program are asked first"
    assert "localStorage" not in page and "dangerouslySetInnerHTML" not in page
    ui = (web / "serviceRemindersUi.ts").read_text(encoding="utf-8")
    for code in r.CATALOG:
        assert f"{code}:[" in ui, f"{code} has a suggested interval"
