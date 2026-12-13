"""Shorter pages (December 2026): Geofence Location, Driver Recognition, Configuration and Messages keep every function in a
shorter layout. These checks keep the layouts from drifting back to long single pages."""
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web" / "src"
APP = (WEB / "App.tsx").read_text(encoding="utf-8")


def test_geofence_location_has_zones_and_time_inside_tabs():
    assert "useState<'zones'|'time'>('zones')" in APP, "Zones opens first"
    assert "nuqati-geo-form is-side" in APP, "the create/edit form sits beside the map"
    assert "(zoneFormOpen||editingZoneId)" in APP, "the form opens on Add zone or Edit, and closes again"
    visits = (WEB / "GeofenceVisits.tsx").read_text(encoding="utf-8")
    assert "useState<'zones' | 'stays'>('zones')" in visits, "one line per zone first, stays on demand"
    assert "setOnlyLong(true); setZoneId(''); setView('stays');" in visits, "Show them opens the stays"


def test_configuration_opens_on_a_section_and_folds_the_long_parts():
    assert "Choose a configuration category above" not in APP, "no empty box: a section is open from the start"
    assert "const cfgOpen=configSection||" in APP
    assert "nq-config-header" not in APP, "Reload sits on the company line, not on a bar of its own"
    assert "nq-threshold-grid nq-threshold-row" in APP
    assert "'Safety features'" in APP and "nq-cfg-features" in APP
    rules = (WEB / "EventRules.tsx").read_text(encoding="utf-8")
    assert rules.count('<details className="nq-er-fold"') == 2, "groups and the vehicles table open when needed"


def test_messages_compose_and_sent_side_by_side():
    view = (WEB / "Messages.tsx").read_text(encoding="utf-8")
    assert 'className="nq-msg-grid"' in view and 'className="nq-msg-compose"' in view and 'className="nq-msg-sent"' in view
    assert "Number.isFinite(counted) ? counted : 0" in view, "never shows 'undefined driver(s)'"
