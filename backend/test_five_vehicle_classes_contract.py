"""Five vehicle classes (the owner, 2026-12-09: motorcycle, light vehicle, medium truck, heavy truck, bus): the server's list, the
dashboard's list, the database rule and every place that used to name only LV and HV agree. No database needed."""
import re
from pathlib import Path

from app import service_reminders_logic as reminders
from app import vehicle_classes as classes

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"
WEB = ROOT / "web" / "src"
FIVE = ('MC', 'LV', 'MT', 'HV', 'BU')


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def test_the_five_classes_and_light_stays_the_default():
    assert classes.VEHICLE_CLASSES == FIVE and classes.DEFAULT_VEHICLE_CLASS == 'LV'
    assert set(classes.CLASS_NAMES) == set(FIVE) and classes.CLASS_NAMES['HV'] == 'Heavy truck'
    assert classes.is_vehicle_class('MC') and not classes.is_vehicle_class('mc') and not classes.is_vehicle_class(None)
    assert all(len(code) == 2 for code in FIVE), "the column is two characters"


def test_the_dashboard_has_the_same_list_in_the_same_order():
    web = read("web", "src", "vehicleClasses.ts")
    assert "export const VEHICLE_CLASSES = ['MC', 'LV', 'MT', 'HV', 'BU'] as const;" in web
    for code in FIVE:
        assert re.search(rf"^  {code}: \['[^']+', '[^']+', '[^']+', '[^']+'\],$", web, re.M), code


def test_the_database_allows_the_five_and_no_row_is_changed():
    migration = read("backend", "app", "migrations", "versions", "0027_five_vehicle_classes.py")
    assert 'revision = "0027"' in migration and 'down_revision = "0026"' in migration
    allowed = "CHECK (vehicle_class IN ('MC','LV','MT','HV','BU'))"
    up = migration[migration.index("def upgrade"):migration.index("def downgrade")]
    assert up.count(allowed) == 2 and "vehicles_vehicle_class_check" in up and "company_class_thresholds_class_check" in up
    assert "UPDATE" not in migration and "DELETE" not in migration, "every vehicle keeps its class"
    models = read("backend", "app", "models.py")
    assert models.count("vehicle_class IN ('MC','LV','MT','HV','BU')") == 2
    # no table is added, so the change log's list of tables is as it was
    assert "CREATE TABLE" not in migration


def test_every_api_that_takes_a_class_takes_the_five():
    assert 'VehicleClass = Literal["MC", "LV", "MT", "HV", "BU"]' in read("backend", "app", "schemas.py")
    assert "vehicle_class: Literal['MC','LV','MT','HV','BU'] | None = None" in read("backend", "app", "features", "admin_records.py")
    settings = read("backend", "app", "features", "fleet_settings.py")
    assert "apply_to: Literal['all','MC','LV','MT','HV','BU'] = 'all'" in settings
    assert "from ..vehicle_classes import VEHICLE_CLASSES" in settings and "VEHICLE_CLASSES = (" not in settings, "one list"
    for code in FIVE:
        assert reminders.target_problem('class', code, None) == ''
    assert reminders.target_problem('class', 'XL', None) == 'Choose the vehicle class'


def test_no_screen_or_route_still_knows_only_two_classes():
    offenders = []
    for path in [*WEB.glob("*.ts"), *WEB.glob("*.tsx"), *APP.glob("*.py"), *(APP / "features").glob("*.py")]:
        source = path.read_text(encoding="utf-8")
        if re.search(r"'LV' *\| *'HV'|\"LV\" *\| *\"HV\"|\('LV', *'HV'\)|\['LV', *'HV'\]|=== *'HV' *\?", source):
            offenders.append(path.name)
    assert offenders == [], offenders


def test_the_screens_list_the_classes_from_the_one_list():
    app = read("web", "src", "App.tsx")
    assert "{VEHICLE_CLASSES.map(cls=><option key={cls} value={cls}>{classLabel(cls,lang)}</option>)}" in app, "the vehicle list's filter"
    assert "VEHICLE_CLASSES.filter(cls=>thresholdSettings.classes[cls]).map(" in app, "a server not yet updated sends two classes"
    assert "{VEHICLE_CLASSES.map(cls=><option key={cls} value={cls}>" in read("web", "src", "VehicleEditPage.tsx")
    assert "{VEHICLE_CLASSES.map(cls=><option key={cls} value={'class:'+cls}>" in read("web", "src", "ServiceReminders.tsx")
    assert "{VEHICLE_TYPES.map(type=><button" in read("web", "src", "EventRules.tsx")
    css = read("web", "src", "vehicle-editor.css")
    for code in ('hv', 'mt', 'mc', 'bu'):
        assert f".nq-vclass-{code}{{" in css


def test_a_preset_for_each_class_and_heavier_is_gentler():
    ui = read("web", "src", "eventRulesUi.ts")
    assert "export type VehicleType = 'motorcycle'|'light'|'medium'|'heavy'|'bus';" in ui
    assert "({MC:'motorcycle',LV:'light',MT:'medium',HV:'heavy',BU:'bus'}" in ui
    normal = {kind: float(value) for kind, value in re.findall(r"(\w+):\{low:[\d.]+,normal:([\d.]+),high:[\d.]+\}", ui)}
    assert normal['light'] == 3.0 and normal['heavy'] == 2.4, "the two first presets are as they were"
    assert normal['motorcycle'] > normal['light'] > normal['medium'] > normal['heavy'] > normal['bus']
