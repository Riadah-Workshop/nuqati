"""Event values per vehicle class (LV light, HV heavy): the model, migration 0007, the settings API, every place that judges speed,
and the web screen must agree. No database needed: these read the source. The behaviour on a real database is in
test_class_thresholds_postgres.py.

The guard that matters most is the last-but-one: no code outside fleet_settings may read the single company-wide speeding limit any more,
because a report or a check that did would quietly judge a heavy vehicle by the light vehicle's limit.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"


def read(*parts):
    return (ROOT.joinpath(*parts)).read_text(encoding="utf-8")


MODELS = read("backend", "app", "models.py")
MIGRATION = read("backend", "app", "migrations", "versions", "0007_class_thresholds.py")
SETTINGS = read("backend", "app", "features", "fleet_settings.py")
POLICY = read("backend", "app", "features", "driving_policy.py")
TRIPS = read("backend", "app", "features", "trips.py")
APP_TSX = read("web", "src", "App.tsx")


def test_model_and_migration_describe_the_same_table():
    assert '__tablename__ = "company_class_thresholds"' in MODELS and "CREATE TABLE company_class_thresholds" in MIGRATION
    for column in ("company_id", "vehicle_class", "speeding_kmh", "harsh_accel_ms2", "harsh_brake_ms2", "aggressive_accel_ms2",
                   "aggressive_brake_ms2", "updated_at"):
        assert re.search(rf"\b{column}\b", MODELS.split("class CompanyClassThresholds")[1].split("class CompanyEventCondition")[0]), column
        assert re.search(rf"\b{column}\b", MIGRATION), column
    assert "PRIMARY KEY (company_id, vehicle_class)" in MIGRATION
    assert "ON DELETE CASCADE" in MIGRATION and 'ondelete="CASCADE"' in MODELS
    assert "vehicle_class IN ('LV','HV')" in MIGRATION and "vehicle_class IN ('MC','LV','MT','HV','BU')" in MODELS, "0027 widened the rule"
    assert 'revision = "0007"' in MIGRATION and 'down_revision = "0006"' in MIGRATION


def test_the_settings_api_applies_values_to_all_or_one_class():
    assert "apply_to: Literal['all','MC','LV','MT','HV','BU'] = 'all'" in SETTINGS, "existing clients that send no apply_to keep today's behaviour"
    assert "if data.apply_to=='all':" in SETTINGS
    assert "delete(CompanyClassThresholds).where(CompanyClassThresholds.company_id==cid)" in SETTINGS, "all vehicles: the class values are cleared"
    assert "db.get(CompanyClassThresholds,(cid,data.apply_to))" in SETTINGS, "one class: only its row is written"
    assert "'classes':class_values_view(db,cid)" in SETTINGS
    assert "allow(user,'super_admin','company_admin')" in SETTINGS.split("def save_fleet_settings")[1].split("EVENT_KINDS")[0]
    assert "'apply_to':data.apply_to" in SETTINGS, "the audit row says which vehicles the values were applied to"


def test_the_phone_policy_uses_the_class_of_the_vehicle_the_driver_holds():
    body = POLICY.split("def driver_mobile_policy_payload")[1].split("@app.get('/api/v1/mobile/driving-policy')")[0]
    # since December 2026 the held vehicle decides: its own exception, its group, its class, the company (test_event_rules_logic.py)
    assert "Vehicle.id" in body and "Vehicle.assigned_driver_id==driver.id" in body
    assert "event_values_for_vehicle(db,driver.company_id,held)" in body
    for key in ("speeding_kmh", "harsh_accel_ms2", "harsh_brake_ms2", "aggressive_brake_ms2", "aggressive_accel_ms2"):
        assert f"'{key}'" in body, f"the phone still gets {key}"
    assert "'vehicle_class':classes.get(driver.id)" in POLICY, "the fleet receipt list shows each driver's class"


def test_the_trip_checks_use_the_class_of_the_trips_vehicle():
    assert TRIPS.count("event_values_for_vehicle(db,d.company_id,trip.vehicle_id)") == 2, "sample check and phone safety-event check"
    assert "cfg.aggressive_accel_ms2" in TRIPS and "cfg.aggressive_brake_ms2" in TRIPS
    assert "severity_settings" not in TRIPS, "severe values come from the class values"
    assert "speed_limits_for_trips(db,cid,[t for t in trips if t.status=='completed'])" in TRIPS


def test_every_score_and_report_picks_the_limit_per_trip():
    expectations = {
        ("backend", "app", "features", "scoring.py"): ["speed_limit_of(speed_threshold_kmh,getattr(event,'trip_id',None))",
                                                         "speed_limit_of(speed_threshold_kmh,getattr(ev,'trip_id',None))",
                                                         "limit=speed_limit_of(threshold_kmh,tid)",
                                                         "speed_limits_for_trips(db,d.company_id,trips)",
                                                         "speed_limits_for_trips(db,cid,trips)"],
        ("backend", "app", "features", "monthly_reports.py"): ["speed_limits_for_trips(db,cid,trips)"],
        ("backend", "app", "report_subscriptions.py"): ["speed_limits_for_trips(db,cid,trip_rows)"],
        ("backend", "app", "concept_reports.py"): ["limit=speed_limit_of(speed_limit,tid)", "deps['speed_limits'](db,cid,trips)"],
        ("backend", "app", "main.py"): ["speed_limits=speed_limits_for_trips"],
    }
    for parts, needles in expectations.items():
        source = read(*parts)
        for needle in needles:
            assert needle in source, f"{'/'.join(parts)} lacks: {needle}"


def test_nothing_outside_fleet_settings_reads_the_single_company_speeding_limit():
    offenders = []
    for path in sorted(APP.rglob("*.py")):
        if "migrations" in path.parts or path.name in ("fleet_settings.py", "models.py"):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"thresholds\([^)]*\)\.speeding_kmh", line) and "deps['thresholds']" not in line:
                offenders.append(f"{path.relative_to(ROOT)}:{number}")
    assert offenders == [], f"these still judge speed by the company-wide limit only: {offenders}"


def test_the_web_screen_lets_the_manager_choose_which_vehicles():
    assert "useState<'all'|VehicleClass>('all')" in APP_TSX
    assert "apply_to:thresholdScope" in APP_TSX
    # 20 December 2026: "Company default", then a tile for each of the five classes, named by the shared list (web/src/ClassTiles.tsx)
    assert "<ClassTiles " in APP_TSX and "classes={VEHICLE_CLASSES}" in APP_TSX and "name={cls=>vehicleClassName(cls,lang)}" in APP_TSX
    assert "fillThresholds(settings,thresholdScope)" in APP_TSX and "thresholdSettings?.classes?.[cls]?.own" in APP_TSX
    assert "Company default" in read("web", "src", "ClassTiles.tsx") and ".nq-class-tile{" in read("web", "src", "live-tracking.css")


def test_ci_runs_the_postgres_test_and_allows_the_new_table():
    ci = read(".github", "workflows", "ci.yml")
    # the head revision itself is pinned in CI and checked by the newest revision's own contract test, not here
    assert "backend/test_class_thresholds_postgres.py" in ci
    assert "class_thresholds" in ci, "the added table of 0007 is allowed in the upgrade check"
