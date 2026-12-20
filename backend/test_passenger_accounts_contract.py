"""Passenger accounts (December 2026): the wiring, read from the source. The rules themselves are tested in test_rider_rules.py; the
routes need PostgreSQL and run in CI with the rest of the server.

A passenger is a drivers row with kind 'passenger': he signs in to the app, never has a vehicle and never records a trip."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
FEATURE = (APP / "features" / "passenger_accounts.py").read_text(encoding="utf-8")
SHARED = (APP / "features" / "shared.py").read_text(encoding="utf-8")
DIRECTORY = (APP / "features" / "directory.py").read_text(encoding="utf-8")
RECORDS = (APP / "features" / "admin_records.py").read_text(encoding="utf-8")
ACCOUNTS = (APP / "features" / "driver_accounts.py").read_text(encoding="utf-8")
TRIPS = (APP / "features" / "trips.py").read_text(encoding="utf-8")
HANDOVER = (APP / "vehicle_handover.py").read_text(encoding="utf-8")
MIGRATION = (APP / "migrations" / "versions" / "0019_passenger_accounts.py").read_text(encoding="utf-8")
MAIN = (APP / "main.py").read_text(encoding="utf-8")
WEB = ROOT.parent / "web" / "src"
DASHBOARD = (WEB / "App.tsx").read_text(encoding="utf-8")


def handler(name: str, source: str = FEATURE) -> str:
    body = source[source.index(f"def {name}("):]
    following = re.search(r"\n(?:@app\.|def |class |[A-Z_]+ = )", body[10:])
    return body[:following.start() + 10] if following else body


def test_the_revision_adds_the_kind_the_code_and_the_two_tables():
    assert 'revision = "0019"' in MIGRATION and 'down_revision = "0018"' in MIGRATION
    assert "ADD COLUMN kind varchar(16) NOT NULL DEFAULT 'driver'" in MIGRATION, "everyone who exists stays a driver"
    assert "CHECK (kind IN ('driver','passenger'))" in MIGRATION
    assert "CREATE UNIQUE INDEX uq_vehicles_boarding_code ON vehicles (boarding_code) WHERE boarding_code IS NOT NULL" in MIGRATION
    assert "CREATE TABLE passenger_attendance" in MIGRATION and "CREATE TABLE sos_alerts" in MIGRATION
    down = MIGRATION[MIGRATION.index("def downgrade"):]
    assert down.index("DROP TABLE sos_alerts") < down.index("DROP COLUMN kind"), "the tables go before the columns they point at"
    assert "from .features import passenger_accounts" in MAIN


def test_a_passenger_never_gets_a_vehicle_by_any_route():
    # adding
    assert "if kind=='passenger' and data.vehicle_id is not None: raise HTTPException(422,'A passenger has no vehicle')" in DIRECTORY
    assert "status='active',kind=kind,city=clean_city(db,data.company_id,data.city))" in DIRECTORY
    # editing: to passenger unlinks in the same save, and not during a trip
    edit = handler("edit_driver", RECORDS)
    assert "if changes.get('vehicle_id') is not None:raise HTTPException(422,'A passenger has no vehicle')" in edit
    assert "changes['vehicle_id']=None" in edit and "Finish the active trip before changing this driver to a passenger" in edit
    assert edit.index("changes['vehicle_id']=None") < edit.index("if 'vehicle_id' in changes:"), "the unlink goes through the rules of every unlink"
    assert "for key in ('full_name','phone','status','kind'):" in edit
    # the vehicle form, the account link, and the driver's own receipt of a vehicle
    assert DIRECTORY.count("A passenger has no vehicle") == 2 and RECORDS.count("A passenger has no vehicle") == 2
    assert "if data.vehicle_id is not None and d.kind!='driver': raise HTTPException(422,'A passenger has no vehicle')" in ACCOUNTS
    receive = HANDOVER[HANDOVER.index("def receive("):HANDOVER.index("def receive(") + 500]
    assert "if d.kind != 'driver':" in receive and "passenger account" in receive


def test_a_passenger_records_no_trip_and_the_app_is_told_what_he_is():
    assert "def start_mobile_trip(payload:OfflineTripStart | None=None,db:Session=Depends(get_db),user:User=Depends(trip_upload_user)):\n    d=own_driving_driver(db,user)" in TRIPS
    driving = SHARED[SHARED.index("def own_driving_driver"):SHARED.index("def own_passenger")]
    assert "if d.kind!='driver': raise HTTPException(403," in driving
    me = ACCOUNTS[ACCOUNTS.index("def mobile_me("):]
    assert "'kind':d.kind" in me and "if d.kind=='driver' else None" in me, "a passenger is never shown a vehicle"


def test_passengers_are_not_in_the_lists_that_score_drivers_or_watch_their_connection():
    for path, times in (("features/scoring.py", 2), ("features/monthly_reports.py", 1), ("features/trips.py", 1), ("features/driving_policy.py", 1),
                        ("report_subscriptions.py", 1)):
        assert (APP / path).read_text(encoding="utf-8").count("Driver.company_id==cid,Driver.kind=='driver'") == times, path
    assert "JOIN drivers d ON d.id=da.driver_id AND d.kind='driver'" in (APP / "connectivity_alerts.py").read_text(encoding="utf-8"), \
        "a passenger's phone sends no heartbeat: it must not raise a connection alert"


def test_the_app_routes_are_for_a_passenger_and_the_fleet_routes_for_one_company():
    for name in ("passenger_home", "passenger_check_in", "passenger_check_out", "passenger_arrived", "passenger_own_attendance"):
        assert "own_passenger(db, user)" in handler(name), name
    assert "d = own_driver(db, user)" in handler("raise_sos"), "a driver's phone may raise an SOS too"
    for name in ("fleet_attendance", "fleet_sos_alerts"):
        assert "cid = _company(user, company_id)" in handler(name), name
    company = handler("_company")
    assert "allow(user, *ROLES)" in company and "chosen_company(user, company_id)" in company and "scope(user, cid)" in company
    assert "'driver'" not in FEATURE[FEATURE.index("ROLES = "):FEATURE.index("ROLES = ") + 120]
    for name in ("acknowledge_sos", "vehicle_boarding_code"):
        body = handler(name)
        assert "allow(user, 'super_admin', 'company_admin', 'fleet_manager')" in body and "scope(user, " in body, name
    # every statement names the company
    assert FEATURE.count("company_id = :c") + FEATURE.count("company_id == company_id") + FEATURE.count("company_id == d.company_id") >= 6


def test_check_in_takes_only_a_bus_of_the_same_company_and_one_boarding_at_a_time():
    body = handler("passenger_check_in")
    assert "rider_rules.clean_code(payload.code)" in body
    assert "Vehicle.boarding_code == code, Vehicle.company_id == d.company_id" in body
    assert ".with_for_update()" in body
    assert "system_closed = true" in body, "a boarding left open is closed when the next begins"
    assert "if on_board and row['vehicle_id'] == v.id:" in body, "scanning twice does not write twice"


def test_an_sos_is_stored_before_anyone_is_told_and_a_second_press_is_the_same_alert():
    body = handler("raise_sos")
    stored = body.index("INSERT INTO sos_alerts")
    assert stored < body.index("db.commit()", stored) < body.index("_notify_managers(")
    assert "timedelta(minutes=1)" in body and "'repeated': True" in body
    assert "audit(db, 'sos.raise'" in body
    notify = handler("_notify_managers")
    assert "threading.Thread(" in notify and "except Exception" in notify, "e-mail trouble is never the passenger's problem"
    assert "audit(db, 'sos.acknowledge'" in handler("acknowledge_sos")


def test_the_place_is_sent_only_with_a_check_in_a_check_out_and_an_sos():
    takes_place = [name for name in re.findall(r"def (\w+)\(payload: (?:Place|CheckIn)", FEATURE)]
    assert takes_place == ["passenger_check_in", "passenger_check_out", "raise_sos"]


def test_deleting_a_company_removes_the_new_rows_first():
    purge = RECORDS[RECORDS.index("def purge_company_records"):RECORDS.index("@app.delete('/api/v1/drivers/{driver_id}')")]
    assert purge.index("DELETE FROM sos_alerts") < purge.index("delete(Vehicle)") and purge.index("DELETE FROM passenger_attendance") < purge.index("delete(Vehicle)")


def test_the_dashboard_has_the_two_pages_the_strip_and_the_account_type():
    assert "{id:'attendance',emoji:'🚌',label:label('attendance','Attendance Sheet','كشف الحضور')" in DASHBOARD
    assert "{id:'sos-alerts',emoji:'🆘',label:label('sos-alerts','SOS Alerts','نداءات الاستغاثة')" in DASHBOARD
    assert "{tab==='attendance'&&<AttendanceSheet" in DASHBOARD and "{tab==='sos-alerts'&&<SosAlerts" in DASHBOARD
    assert "{openSos.length>0&&tab!=='sos-alerts'&&<section className=\"nq-sos-banner\" role=\"alert\">" in DASHBOARD
    sheet = (WEB / "AttendanceSheet.tsx").read_text(encoding="utf-8")
    assert "/api/v1/fleet/attendance?" in sheet and "/boarding-code`,{method:'POST'}" in sheet and "<QrCode text={sticker.qr_text}" in sheet
    alerts = (WEB / "SosAlerts.tsx").read_text(encoding="utf-8")
    assert "/api/v1/fleet/sos-alerts?" in alerts and "/acknowledge`,{method:'POST'" in alerts and "pin={pin}" in alerts
    for page in (sheet, alerts):
        assert "fetch(" not in page and "localStorage" not in page and "dangerouslySetInnerHTML" not in page
    form = (WEB / "DriverEditPage.tsx").read_text(encoding="utf-8")
    assert 'data-testid="driver-kind"' in form and "{passenger?<section" in form, "the vehicle section gives way to a note for a passenger"
    assert (ROOT.parent / "web" / "tests" / "attendance.test.ts").exists()
