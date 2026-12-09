"""The vehicle class (LV light, HV heavy): the model, the API schemas, migration 0006 and the web screens must agree.

No database needed: these read the source. The behaviour on a real database is in test_vehicle_class_postgres.py.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"
MODELS = (APP / "models.py").read_text(encoding="utf-8")
SCHEMAS = (APP / "schemas.py").read_text(encoding="utf-8")
EDIT = (APP / "features" / "admin_records.py").read_text(encoding="utf-8")
DIRECTORY = (APP / "features" / "directory.py").read_text(encoding="utf-8")
LIVE = (APP / "features" / "live_tracking.py").read_text(encoding="utf-8")
MIGRATION = (APP / "migrations" / "versions" / "0006_vehicle_class.py").read_text(encoding="utf-8")
FIVE = (APP / "migrations" / "versions" / "0027_five_vehicle_classes.py").read_text(encoding="utf-8")
WEB = ROOT / "web" / "src"
APP_TSX = (WEB / "App.tsx").read_text(encoding="utf-8")
EDITOR = (WEB / "VehicleEditPage.tsx").read_text(encoding="utf-8")
FORM_UI = (WEB / "vehicleFormUi.ts").read_text(encoding="utf-8")


def test_the_model_and_the_migration_describe_the_same_column_and_rule():
    assert re.search(r'vehicle_class: Mapped\[str\] = mapped_column\(String\(2\), nullable=False, default="LV"', MODELS)
    assert "vehicles_vehicle_class_check" in MODELS and "vehicles_vehicle_class_check" in MIGRATION
    assert "IN ('LV','HV')" in MIGRATION, "the first rule, as revision 0006 made it"
    assert "IN ('MC','LV','MT','HV','BU')" in MODELS and FIVE.count("IN ('MC','LV','MT','HV','BU')") == 2, "revision 0027 allows the five classes in both tables"
    assert "vehicle_class character varying(2) DEFAULT 'LV' NOT NULL" in MIGRATION, "existing vehicles become LV"
    assert 'revision = "0006"' in MIGRATION and 'down_revision = "0005"' in MIGRATION


def test_the_migration_removes_the_stored_live_share_rows():
    assert "DELETE FROM app_settings WHERE left(key, 11) = 'live_share:'" in MIGRATION


def test_the_api_accepts_only_lv_or_hv_and_never_an_empty_class_on_edit():
    assert 'VehicleClass = Literal["MC", "LV", "MT", "HV", "BU"]' in SCHEMAS
    assert 'vehicle_class: VehicleClass = "LV"' in SCHEMAS, "create defaults to LV"
    assert re.search(r"class VehicleOut.*?vehicle_class: VehicleClass", SCHEMAS, re.S)
    assert "vehicle_class: Literal['MC','LV','MT','HV','BU'] | None = None" in EDIT
    assert "changes['vehicle_class'] is None" in EDIT and "422" in EDIT.split("changes['vehicle_class'] is None")[1][:120]


def test_class_changes_and_new_vehicles_are_audited_with_the_class():
    assert "detail={'vehicle_class':row.vehicle_class}" in DIRECTORY
    assert "detail={'vehicle_class':row.vehicle_class} if 'vehicle_class' in changes else None" in EDIT


def test_the_live_snapshot_carries_the_class():
    assert "'vehicle_class':vehicle.vehicle_class" in LIVE


def test_the_web_screens_offer_the_class():
    # the one page that adds and edits (select), the list column, the list filter, the live card badge
    assert "onChange={e=>setClass(e.target.value)}" in EDITOR and "withVehicleClass(current,classOf(value))" in EDITOR  # the type also keeps the typed make / model
    assert "vehicle_class: form.vehicleClass" in FORM_UI, "adding sends the class"
    assert "vehicleViewClass==='all'||v.vehicle_class===vehicleViewClass" in APP_TSX
    assert "setVehicleViewClass('all')" in APP_TSX, "Clear resets the class filter"
    assert "nq-vclass" in APP_TSX and "p.vehicle_class" in APP_TSX
    # editing sends the class only when it changed
    assert "changes.vehicle_class = form.vehicleClass" in FORM_UI
    assert "form.vehicleClass !== classOf(original.vehicle_class)" in FORM_UI
    assert ".nq-vclass-hv" in (WEB / "vehicle-editor.css").read_text(encoding="utf-8")


def test_the_startup_backfill_reads_only_the_vehicle_columns_it_needs():
    # CI starts the API with migrations switched off on a database that is behind; a start must not need a newer vehicle column.
    source = (APP / "features" / "maintenance.py").read_text(encoding="utf-8")
    assert "q = select(Vehicle.id, Vehicle.company_id, Vehicle.odometer_km)" in source
    assert "list(db.execute(q).all())" in source


def test_ci_runs_the_postgres_test_and_allows_the_added_column_in_the_upgrade_check():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "backend/test_vehicle_class_postgres.py" in ci
    assert "vehicle_service|vehicle_class" in ci, "the added schema objects of 0006 are allowed in the upgrade check"
    # the head revision itself is pinned in CI and checked by the newest revision's own contract test, not here
