"""Event rules at three levels: the rules (app/event_rules_logic.py) and the wiring read from the source. No database needed."""
from pathlib import Path

from app import event_rules_logic as r

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
SETTINGS = (APP / "features" / "fleet_settings.py").read_text(encoding="utf-8")
ROUTES = (APP / "features" / "event_rules.py").read_text(encoding="utf-8")
MIGRATION = (APP / "migrations" / "versions" / "0022_event_rules.py").read_text(encoding="utf-8")
GOOD = {'speeding_kmh': 80, 'harsh_accel_ms2': 2.4, 'harsh_brake_ms2': 2.4, 'aggressive_accel_ms2': 3.6, 'aggressive_brake_ms2': 3.6}


def test_the_first_level_that_has_a_rule_wins():
    assert r.pick('V', 'G', 'C') == ('V', 'vehicle')
    assert r.pick(None, 'G', 'C') == ('G', 'group')
    assert r.pick(None, None, 'C') == ('C', 'class')
    assert r.pick(None, None, None) == (None, 'company')


def test_values_are_checked_like_the_companys_own():
    assert r.values_problem(GOOD) == ''
    assert 'speeding_kmh' in r.values_problem({**GOOD, 'speeding_kmh': 10})
    assert 'harsh_brake_ms2' in r.values_problem({**GOOD, 'harsh_brake_ms2': 11})
    assert 'required' in r.values_problem({k: v for k, v in GOOD.items() if k != 'harsh_accel_ms2'})
    assert 'required' in r.values_problem({**GOOD, 'speeding_kmh': True})
    assert r.values_problem({**GOOD, 'aggressive_brake_ms2': 2.4}) == 'Aggressive thresholds must exceed harsh thresholds'


def test_a_rule_carries_switches_for_driving_events_only():
    assert r.clean_enabled(None) is None and r.clean_enabled({}) is None and r.clean_enabled('x') is None
    assert r.clean_enabled({'harsh_braking': False, 'geofence_entry': False, 'speeding': 'no', 'made_up': True}) == {'harsh_braking': False}
    assert 'geofence_entry' not in r.DRIVING_KINDS and len(r.DRIVING_KINDS) == 7


def test_a_rules_switches_lie_over_the_companys():
    company = {'speeding': True, 'harsh_braking': True, 'geofence_entry': False}
    merged = r.merge_enabled(company, {'harsh_braking': False, 'geofence_entry': True})
    assert merged == {'speeding': True, 'harsh_braking': False, 'geofence_entry': False}, "a place's switch stays the company's"
    assert r.merge_enabled(company, None) == company and company['harsh_braking'] is True


def test_names_are_tidied():
    assert r.clean_name('  School   buses ') == 'School buses' and r.clean_name(None) == '' and len(r.clean_name('x' * 200)) == r.NAME_MAX


def test_the_lookup_follows_the_order_and_is_asked_once_a_request():
    assert "rule,source=rules.pick(vehicle_rule,group_rule,class_rows.get(cls))" in SETTINGS
    assert "kept=db.info.setdefault('nuqati_vehicle_rule',{})" in SETTINGS
    assert "o.vehicle_id = v.id OR (o.group_id IS NOT NULL AND o.group_id = v.group_id)" in SETTINGS
    assert "WHERE v.id = :v AND v.company_id = :c" in SETTINGS, "a vehicle of another company never lends its rule"
    limits = SETTINGS.split("def speed_limits_for_trips")[1].split("def class_values_view")[0]
    assert "MANY_VEHICLES_SQL" in limits and "_applied(rows,class_rows)" in limits, "scores and reports judge speed by the same order"


def test_the_trip_and_the_phone_use_the_vehicles_values_and_switches():
    trips = (APP / "features" / "trips.py").read_text(encoding="utf-8")
    assert "policy=event_policy_for_vehicle(db,d.company_id,trip.vehicle_id)" in trips
    policy = (APP / "features" / "driving_policy.py").read_text(encoding="utf-8")
    assert "t=event_values_for_vehicle(db,driver.company_id,held)" in policy and "**event_policy_for_vehicle(db,driver.company_id,held)" in policy


def test_the_routes_are_for_admins_stay_in_the_company_and_are_audited():
    for helper in ("def _group", "def _vehicle"):
        body = ROUTES.split(helper)[1].split("\ndef ")[0]
        assert "allow(user, 'super_admin', 'company_admin')" in body and "scope(user, row['company_id'])" in body, helper
    for action in ("event_rules.group_create", "event_rules.group_update", "event_rules.group_delete", "event_rules.rule_save", "event_rules.rule_clear"):
        assert f"audit(db, '{action}'" in ROUTES, action
    assert "WHERE company_id = :c AND id IN :ids" in ROUTES, "only the company's own vehicles can be put in a group"
    assert ROUTES.count("forget_vehicle_rules(db)") >= 5


def test_the_migration_and_the_purge_agree():
    assert 'revision = "0022"' in MIGRATION and 'down_revision = "0021"' in MIGRATION
    assert "CHECK ((group_id IS NULL) <> (vehicle_id IS NULL))" in MIGRATION, "a rule is of one group or of one vehicle, never both or neither"
    assert "REFERENCES vehicle_groups(id) ON DELETE SET NULL" in MIGRATION and MIGRATION.count("ON DELETE CASCADE") == 2
    purge = (APP / "features" / "admin_records.py").read_text(encoding="utf-8")
    first, second, third = (purge.index(s) for s in ("DELETE FROM event_rule_overrides WHERE company_id", "UPDATE vehicles SET group_id = NULL WHERE company_id",
                                                     "DELETE FROM vehicle_groups WHERE company_id"))
    assert first < second < third


def test_the_dashboard_has_one_tab_for_the_three_levels():
    web = ROOT.parent / "web" / "src"
    app = (web / "App.tsx").read_text(encoding="utf-8")
    assert "['cfg-thresholds','01',lang==='en'?'Event rules':'قواعد الأحداث']" in app and "cfg-detection" not in app
    section = app.split('<section id="cfg-thresholds"')[1].split("{configSection==='cfg-scoring'")[0]
    # December 2026: the switches and the GPS conditions are one table (each event's On / Off and its conditions), before the groups
    order = [section.index(mark) for mark in ("nq-er-level", "nq-threshold-grid", "saveSpeed", "nq-ev-table", "saveEventCondition", "saveEventPolicy", "<EventRules ")]
    assert order == sorted(order), "company default, then each event with its GPS conditions, then groups and vehicles"
    assert "refreshKey={eventRulesRefresh}" in section and app.count("setEventRulesRefresh(n=>n+1)") == 3, "the vehicles table is read again after a company or class save"
    assert "presetValues(type,level)" in section, "ready-made sensitivity for the company and class values"
    page = (web / "EventRules.tsx").read_text(encoding="utf-8")
    for call in ("`/api/v1/fleet/event-rules${query}`", "'/api/v1/fleet/event-rules/groups',{method:'POST',body}", "`/api/v1/fleet/event-rules/groups/${groupDraft.id}`,{method:'PUT',body}",
                 "`/api/v1/fleet/event-rules/groups/${group.id}`,{method:'DELETE'}", "`/api/v1/fleet/event-rules/groups/${rule.target.id}/rule`",
                 "`/api/v1/fleet/event-rules/vehicles/${rule.target.id}/rule`"):
        assert call in page, call
    assert "enabled:rule.ownSwitches?rule.enabled:null" in page, "switches are sent only when the rule has its own"
    assert "sourceText(vehicle.source,lang,groupName(vehicle.group_id),vehicle.vehicle_class)" in page, "every vehicle says which level judges it"
    assert "localStorage" not in page and "dangerouslySetInnerHTML" not in page
    ui = (web / "eventRulesUi.ts").read_text(encoding="utf-8")
    for kind in r.DRIVING_KINDS:
        assert f"'{kind}'" in ui, kind
