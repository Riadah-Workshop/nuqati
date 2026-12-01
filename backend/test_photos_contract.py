"""Driver and vehicle photos: the database, the API, the web pages and the workflows must agree.

No database needed: these read the source. The behaviour on a real database is in test_photos_postgres.py, the picture rules
(real JPEG and PNG files) in test_photos_logic.py, and the pages in real Chrome in web/scripts/check-photo-field.mjs.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"
WEB = ROOT / "web" / "src"
MIGRATION = (APP / "migrations" / "versions" / "0009_driver_vehicle_photos.py").read_text(encoding="utf-8")
ROUTES = (APP / "features" / "photos.py").read_text(encoding="utf-8")
LOGIC = (APP / "photos_logic.py").read_text(encoding="utf-8")
MAIN = (APP / "main.py").read_text(encoding="utf-8")
SCHEMAS = (APP / "schemas.py").read_text(encoding="utf-8")
RULES = (APP / "rate_limits.py").read_text(encoding="utf-8")
PHOTO_UI = (WEB / "photoUi.ts").read_text(encoding="utf-8")
PHOTO_API = (WEB / "photoApi.ts").read_text(encoding="utf-8")
FIELD = (WEB / "ProfilePhoto.tsx").read_text(encoding="utf-8")
DRIVER_PAGE = (WEB / "DriverEditPage.tsx").read_text(encoding="utf-8")
VEHICLE_PAGE = (WEB / "VehicleEditPage.tsx").read_text(encoding="utf-8")
APP_TSX = (WEB / "App.tsx").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
BROWSER = (ROOT / ".github" / "workflows" / "web-ui-browser.yml").read_text(encoding="utf-8")


def test_the_migration_adds_the_two_tables_after_0008_and_nothing_else():
    assert 'revision = "0009"' in MIGRATION and 'down_revision = "0008"' in MIGRATION
    assert MIGRATION.count("CREATE TABLE ") == 2
    for table, owner, parent in (("driver_photos", "driver_id", "drivers"), ("vehicle_photos", "vehicle_id", "vehicles")):
        assert f"CREATE TABLE {table} (" in MIGRATION
        assert f"CONSTRAINT {table}_pkey PRIMARY KEY ({owner})" in MIGRATION, "one picture per driver or vehicle"
        assert f"FOREIGN KEY ({owner}) REFERENCES {parent} (id) ON DELETE CASCADE" in MIGRATION, "a picture goes with its owner"
        assert "FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL" in MIGRATION
        assert f"CONSTRAINT {table}_mime_type_check CHECK (mime_type IN ('image/jpeg', 'image/png'))" in MIGRATION
        assert f"DROP TABLE {table}" in MIGRATION.split("def downgrade")[1]
    assert "company_id" not in MIGRATION.split("def upgrade")[1], "the company is always the owner's own (no copy to go stale)"
    assert "ALTER TABLE" not in MIGRATION, "no existing table is changed"


def test_the_eight_routes_exist_with_the_roles_and_the_limits_of_the_design():
    for noun in ("drivers/{driver_id}", "vehicles/{vehicle_id}"):
        for method, part, scope in (("get", "/photo/info", "report"), ("get", "/photo", "report"),
                                    ("put", "/photo", "photo_upload"), ("delete", "/photo", "photo_upload")):
            assert f"@app.{method}('/api/v1/{noun}{part}', dependencies=[Depends(limit('{scope}'))])" in ROUTES, (method, noun, part)
    assert "DRIVER_ROLES = ('super_admin', 'company_admin', 'fleet_manager')" in ROUTES
    assert "VEHICLE_WRITE_ROLES = ('super_admin', 'company_admin')" in ROUTES
    assert "VEHICLE_READ_ROLES = ('super_admin', 'company_admin', 'fleet_manager', 'representative', 'workshop_staff')" in ROUTES
    assert "'driver'" not in re.search(r"DRIVER_ROLES = \((.*?)\)", ROUTES).group(1), "a driver never reads or sets photos here"
    assert re.search(r"'photo_upload': Rule\(capacity=20, refill_per_second=0\.1, group='reports'\)", RULES)
    assert "from .features import photos  # noqa: F401" in MAIN, "the routes are loaded when the application starts"


def test_every_handler_checks_the_role_then_the_owner_and_other_companies_get_the_missing_answer():
    body = ROUTES.split("# ---------------------------------------------------------------- drivers")[1]
    handlers = re.findall(r"\n@app\.[a-z]+\([^\n]*\n(def \w+\(.*?)(?=\n@app\.|\n# -----|\Z)", body, re.S)
    assert len(handlers) == 8, len(handlers)
    for handler in handlers:
        assert handler.index("allow(user, ") < handler.index("_owner(db, user"), handler[:60]
    owner = ROUTES.split("def _owner(")[1].split("\ndef ")[0]
    assert "404" in owner and "company_id" in owner and "super_admin" in owner


def test_the_picture_is_served_privately_and_never_in_any_other_answer():
    image = ROUTES.split("def _image(")[1].split("\n\n\n")[0]
    assert "'Cache-Control': 'private, no-store'" in image and "'X-Content-Type-Options': 'nosniff'" in image
    assert "Content-Disposition': f'inline;" in image
    for schema in ("DriverOut", "VehicleOut"):
        block = re.search(rf"class {schema}\(.*?(?=\nclass )", SCHEMAS, re.S).group(0)
        assert "photo" not in block.lower(), f"{schema} must not carry picture data"
    assert "data_base64" not in SCHEMAS


def test_what_is_audited_never_holds_the_picture_or_a_word_the_guard_refuses():
    for action in ("driver.photo_set", "driver.photo_remove", "vehicle.photo_set", "vehicle.photo_remove"):
        assert f"'{action}'" in ROUTES
    details = re.findall(r"detail=(\{[^}]*\})", ROUTES)
    assert len(details) == 2
    for detail in details:
        assert set(re.findall(r"'(\w+)'\s*:", detail)) == {"size_bytes", "width", "height", "replaced"}, detail


def test_the_server_decides_what_a_picture_is_and_the_browser_uses_the_same_limits():
    assert "MAX_PHOTO_BYTES = 600_000" in LOGIC and "MAX_PHOTO_BYTES = 600_000" in PHOTO_UI
    assert "MAX_SIDE_PIXELS = 4096" in LOGIC and "MAX_SIDE_PIXELS = 4096" in PHOTO_UI
    assert "MIN_SIDE_PIXELS = 32" in LOGIC and "MIN_SIDE_PIXELS = 32" in PHOTO_UI
    assert "ACCEPT = 'image/jpeg,image/png'" in PHOTO_UI
    assert "MAX_BASE64_CHARS" in ROUTES.split("class PhotoIn")[1][:200], "an oversized body is stopped before it is decoded"
    for forbidden in ("import os", "open(", "fastapi", "sqlalchemy", "pydantic"):
        assert forbidden not in LOGIC, f"photos_logic.py stays pure: {forbidden}"


def test_the_browser_keeps_the_picture_only_in_its_own_memory_and_sends_the_token_in_a_header():
    for name, source in (("photoApi.ts", PHOTO_API), ("ProfilePhoto.tsx", FIELD), ("photoUi.ts", PHOTO_UI)):
        for forbidden in ("localStorage", "sessionStorage", "indexedDB", "caches.", "access_token", "?token=", "&token="):
            assert forbidden not in source, f"{name} must not use {forbidden}"
    assert FIELD.count("Authorization: `Bearer ${token}`") == 2, "the picture and the removal send the sign-in in a header"
    assert "Authorization: `Bearer ${token}`" in PHOTO_API
    assert "createObjectURL" in FIELD and "revokeObjectURL" in FIELD, "every address made is given back"
    assert "toBlob" in FIELD and "image/jpeg" in FIELD, "re-drawn as a new JPEG, which drops the hidden data (place, camera)"


def test_the_driver_page_and_the_vehicle_page_carry_the_block_and_hand_a_new_photo_up():
    for page, section, owner in ((DRIVER_PAGE, "nq-driver-photo", "driver"), (VEHICLE_PAGE, "nq-vehicle-photo", "vehicle")):
        assert f'id="{section}"' in page and "<ProfilePhoto" in page
        assert "photo?:{api:string;token:string}" in page.replace(" ", "")
        assert "const [pendingPhoto,setPendingPhoto]=useState<Blob|null>(null)" in page
        assert re.search(r"await onCreate\(createBody\([^)]*\),pendingPhoto\)", page), "adding sends the record, and the page sends the photo after"
        assert f'kind="{owner}s"' in page
    assert "canEdit={editable}" in VEHICLE_PAGE, "only who may edit a vehicle sees the buttons"
    assert DRIVER_PAGE.index('id="nq-driver-photo"') < DRIVER_PAGE.index('id="nq-driver-signin"')
    assert VEHICLE_PAGE.index('id="nq-vehicle-photo"') < VEHICLE_PAGE.index('id="nq-vehicle-odometer"')


def test_the_dashboard_sends_a_new_photo_only_after_the_record_exists_and_never_adds_the_record_twice():
    assert APP_TSX.count("photo={token?{api:API,token}:undefined}") == 4, "the add and edit page of drivers and of vehicles"
    assert "async function sendNewPhoto(" in APP_TSX
    assert "created?.driver_id" in APP_TSX and "created?.id" in APP_TSX
    assert "The photo was NOT saved" in APP_TSX and "لم تُحفظ الصورة" in APP_TSX
    driver = APP_TSX.split("async function createDriverFromEditor")[1].split("async function ")[0]
    assert driver.index("/api/v1/drivers/onboard") < driver.index("sendNewPhoto("), "the driver first, then the photo"
    vehicle = APP_TSX.split("async function createVehicleFromEditor")[1].split("async function ")[0]
    assert vehicle.index("'/api/v1/vehicles'") < vehicle.index("sendNewPhoto(")


def test_the_driver_and_manager_apps_do_not_touch_photos_this_phase():
    for app in ("driver_app", "manager_app"):
        for path in (ROOT / app / "lib").rglob("*.dart"):
            assert "/photo" not in path.read_text(encoding="utf-8"), f"{path.name}: photos are added on the dashboard only"


def test_the_workflows_run_the_new_tests():
    assert "--ignore=backend/test_photos_postgres.py" in CI
    assert CI.count("backend/test_photos_postgres.py") >= 2, "ignored in the SQLite run and listed in the PostgreSQL step"
    assert "node scripts/check-photo-field.mjs" in BROWSER
