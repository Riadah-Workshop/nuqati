"""Geofence types, the longest visit, the per-zone report and the import of a sheet (app/geofence_zone_logic.py). No database."""
import pathlib

from app import geofence_zone_logic as z

ROOT = pathlib.Path(__file__).resolve().parent
TITLES = ['Name', 'Latitude', 'Longitude', 'Radius (m)', 'Type', 'Mode', 'Speed limit', 'Longest visit (min)']


def test_a_zone_saved_before_types_existed_gets_one_from_its_mode():
    assert z.zone_kind({'mode': 'restricted'}) == 'restricted' and z.zone_kind({'mode': 'monitor'}) == 'other'
    assert z.zone_kind({'mode': 'restricted', 'kind': 'customer'}) == 'customer'
    assert z.zone_kind({'kind': 'nonsense', 'mode': 'monitor'}) == 'other'


def test_the_longest_visit_is_whole_minutes_in_range_or_nothing():
    assert z.zone_limit({'max_visit_minutes': 45}) == 45 and z.zone_limit({'max_visit_minutes': '60'}) == 60
    for bad in (None, '', 'x', 2, 99999):
        assert z.zone_limit({'max_visit_minutes': bad}) is None
    assert z.too_long(45 * 60 + 1, 45) and not z.too_long(45 * 60, 45) and not z.too_long(10 ** 6, None)


def test_the_report_has_a_line_for_every_zone_and_counts_long_stays():
    zones = [{'id': 'a', 'name': 'Customer A', 'kind': 'customer', 'max_visit_minutes': 30}, {'id': 'b', 'name': 'Depot', 'mode': 'monitor'}]
    visits = [{'zone_id': 'a', 'zone_name': 'Customer A', 'seconds_inside': 600, 'inside_now': False},
              {'zone_id': 'a', 'zone_name': 'Customer A', 'seconds_inside': 3000, 'inside_now': True},
              {'zone_id': 'gone', 'zone_name': 'Old yard', 'seconds_inside': 120, 'inside_now': False}]
    lines = z.summary(visits, zones)
    assert [line['zone_id'] for line in lines] == ['a', 'gone', 'b'], 'a stay that is too long right now comes first, then the busiest'
    a = lines[0]
    assert (a['visits'], a['total_seconds'], a['average_seconds'], a['longest_seconds'], a['inside_now'], a['too_long'], a['too_long_now']) == (2, 3600, 1800, 3000, 1, 1, 1)
    assert a['kind'] == 'customer' and a['limit_minutes'] == 30 and a['exists']
    assert lines[1]['exists'] is False and lines[1]['zone_name'] == 'Old yard'
    assert lines[2]['visits'] == 0 and lines[2]['average_seconds'] == 0 and lines[2]['kind'] == 'other'


def test_a_good_sheet_becomes_zones():
    rows = [TITLES, ['Customer A', 24.7136, '46,6753', 300, 'Customer', 'Monitor', '', 45], ['', '', '', '', '', '', '', ''],
            ['Yard', '24.80', '46.70', '', 'Cold store', '', 40, ''], ['No-go', 24.9, 46.9, 100, 'Restricted', 'Monitor', None, None]]
    result = z.read_rows(rows, ['Existing'], room=10)
    assert result['problems'] == [] and result['rows'] == 3
    first, second, third = result['zones']
    assert first == {'name': 'Customer A', 'latitude': 24.7136, 'longitude': 46.6753, 'radius_m': 300.0, 'mode': 'monitor', 'speed_limit_kmh': None,
                     'vehicle_ids': None, 'shape': 'circle', 'polygon_points': None, 'kind': 'customer', 'kind_label': None, 'max_visit_minutes': 45}
    assert (second['kind'], second['kind_label'], second['radius_m'], second['speed_limit_kmh'], second['mode']) == ('custom', 'Cold store', 200.0, 40.0, 'monitor')
    assert third['mode'] == 'restricted', 'a restricted type is always in restricted mode'


def test_arabic_titles_and_words_are_read():
    rows = [['اسم المنطقة', 'خط العرض', 'خط الطول', 'النوع', 'الوضع'], ['مستودع الرياض', 24.7, 46.7, 'مستودع', 'مراقبة']]
    result = z.read_rows(rows, [], room=5)
    assert result['problems'] == [] and result['zones'][0]['kind'] == 'depot' and result['zones'][0]['mode'] == 'monitor'


def test_one_wrong_row_and_nothing_is_imported_and_every_problem_is_named():
    rows = [TITLES, ['A', 24.7, 46.7, 300, '', '', '', ''], ['a', 95, 'x', 10, '', 'Sometimes', 500, 2.5], ['', 24.7, 46.7, '', '', '', '', '']]
    result = z.read_rows(rows, ['Existing'], room=10)
    assert result['zones'] == []
    found = {(p['row'], p['problem'].split(' must')[0].split(' is')[0]) for p in result['problems']}
    assert found == {(3, 'The name "a"'), (3, 'The latitude'), (3, 'The longitude'), (3, 'The radius'), (3, 'The mode'), (3, 'The speed limit'),
                     (3, 'The longest visit'), (4, 'The name')}, result['problems']
    assert z.read_rows([TITLES, ['Existing', 24.7, 46.7, '', '', '', '', '']], ['existing '], room=10)['problems'][0]['problem'] == 'The name "Existing" is already used'


def test_titles_room_and_size_are_checked_first():
    assert z.read_rows([], [], 10)['problems'][0]['problem'] == 'The sheet is empty'
    assert 'missing: latitude, longitude' in z.read_rows([['Name', 'Where']], [], 10)['problems'][0]['problem']
    assert z.read_rows([TITLES], [], 10)['problems'][0]['problem'] == 'There are no zones under the titles'
    two = [TITLES, ['A', 24.7, 46.7], ['B', 24.8, 46.8]]
    assert 'room for 1 more' in z.read_rows(two, [], room=1)['problems'][0]['problem'] and z.read_rows(two, [], room=1)['zones'] == []
    many = [TITLES] + [[f'Z{i}', 24.7, 46.7] for i in range(z.MAX_IMPORT_ROWS + 1)]
    assert 'At most 300' in z.read_rows(many, [], room=1000)['problems'][0]['problem']


def test_the_server_uses_these_rules():
    feature = (ROOT / 'app' / 'features' / 'geofence_zones.py').read_text(encoding='utf-8')
    assert "@app.post('/api/v1/fleet/phase4/zones/import',dependencies=[Depends(limit('service_upload'))])" in feature
    assert "if data.check_only or result['problems'] or not result['zones']: return reply" in feature, 'nothing is saved while checking or with a wrong row'
    assert "allow(user,'super_admin','company_admin')\n    cid=_company_for_policy(db,user,company_id)\n    try: raw=base64.b64decode" in feature
    assert "len(raw)>zone_rules.MAX_IMPORT_BYTES" in feature and "read_only=True,data_only=True" in feature
    assert "GeoZoneIn(**z).model_dump()" in feature, 'an imported zone passes the same checks as one made by hand'
    assert "@app.get('/api/v1/fleet/geofence-visits/summary')" in feature
    visits = (ROOT / 'app' / 'geofence_visits.py').read_text(encoding='utf-8')
    assert visits.count('SELECT id, zone_id FROM geofence_visits WHERE vehicle_id=:v AND exited_at IS NULL') == 1, 'one read of open visits for each GPS point'
    assert 'zone_id=:z AND exited_at IS NULL' not in visits, 'not one read for each zone'
    overview = (ROOT / 'app' / 'features' / 'overview_insights.py').read_text(encoding='utf-8')
    assert "'visits_too_long': visits_too_long_now(db, cid)," in overview


def test_the_dashboard_offers_types_the_longest_visit_the_report_and_the_import():
    web = ROOT.parent / "web" / "src"
    app = (web / "App.tsx").read_text(encoding="utf-8")
    ui = (web / "geofenceZonesUi.ts").read_text(encoding="utf-8")
    for kind in z.KINDS:
        assert f"  {kind}:['" in ui, kind
    assert ui.count("'Name','Latitude','Longitude','Radius (m)','Type','Mode','Speed limit','Longest visit (min)'") == 1
    for title in ('name', 'latitude', 'longitude', 'radius (m)', 'type', 'mode', 'speed limit', 'longest visit (min)'):
        assert any(title in names for names in z.COLUMNS.values()), f"the server reads the template's title {title!r}"
    assert "kind:zoneForm.kind,kind_label:zoneForm.kind==='custom'?zoneForm.kind_label.trim():null,max_visit_minutes:" in app
    assert "zones={filterZones(phase4Zones,zoneKindFilter)}" in app, "the map shows the chosen type only"
    assert "(me.role==='super_admin'||me.role==='company_admin')&&<GeofenceImport" in app, "only those who may add zones see the import"
    panel = (web / "GeofenceImport.tsx").read_text(encoding="utf-8")
    assert "await send(chosen,true);" in panel and "file&&void send(file,false)" in panel, "checked first, added on a second press"
    assert "dangerouslySetInnerHTML" not in panel and "localStorage" not in panel
    visits = (web / "GeofenceVisits.tsx").read_text(encoding="utf-8")
    assert "/api/v1/fleet/geofence-visits/summary?company_id=${companyId}&days=${days}" in visits and 'role="alert" className="nq-gz-alert"' in visits
    assert "import {zoneColour} from './geofenceZonesUi';" in (web / "GeofenceLocationsMap.tsx").read_text(encoding="utf-8")
