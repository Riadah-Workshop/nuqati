"""The road's own speed limit in the driver's app: the phone's rule matches the server's, and the Driving page uses it."""
from pathlib import Path

from app import road_speed_logic as rules

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
WIDGETS = (ROOT / 'driver_app' / 'nuqati_adaptive.dart').read_text(encoding='utf-8')
KOTLIN = (ROOT / 'driver_app' / 'android_native_tracking' / 'NuqatiNativeTrackingService.kt').read_text(encoding='utf-8')
ACTIVITY = (ROOT / 'driver_app' / 'android_camera_activity' / 'MainActivity.kt').read_text(encoding='utf-8')
SWIFT = (ROOT / 'driver_app' / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')


def test_the_phone_uses_the_same_numbers_and_defaults_as_the_server():
    phone = WIDGETS[WIDGETS.index('class NuqatiRoadLimits'):WIDGETS.index('class NuqatiMarkPainter')]
    assert 'static const double cellSize = 0.01;' in phone and rules.CELL == 0.01
    assert 'static const int residential = 1, main = 2, highway = 3, street = 4, trunk = 5, divided = 6, intercity = 7, ramp = 8, loop = 9;' in phone
    assert (rules.RESIDENTIAL, rules.MAIN, rules.HIGHWAY, rules.LOCAL, rules.TRUNK, rules.DIVIDED) == (1, 2, 3, 4, 5, 6)
    # the same categories and defaults as the server, and no map signs or ceilings
    assert "String get group => const {'HV': 'hv', 'MT': 'hv', 'BU': 'bu', 'MC': 'mc'}[vehicleClass] ?? 'lv';" in phone
    assert rules.GROUP_OF == {'LV': 'lv', 'HV': 'hv', 'MT': 'hv', 'BU': 'bu', 'MC': 'mc'}
    for g, roads in rules.GROUP_ROADS.items():
        assert f"'{g}': {{" + ", ".join(f"'{c}': {v}" for c, v in roads.items()) + "}," in phone, g
    assert "return _n('${group}_${road}_kmh', groupRoads[group]![road]!);" in phone
    assert "_n('${group}_margin_kmh', 10)" in phone and "_n('${group}_hold_seconds', 10)" in phone
    assert 'sign_min_kmh' not in phone and 'ceiling_' not in phone and 'use_signs' not in phone
    assert "return p[2] == 1 ? d <= 45 : (d <= 45 || d >= 135);" in phone
    assert "return null;   // no road here on the map" in phone and "limitFor(street, 0)" not in phone   # 23 Dec 2026: the general speed there
    assert "static bool yellow(int category) => category == main || category == highway || category == trunk || category == intercity || category == ramp || category == loop;" in phone and rules.YELLOW == (3, 5, 2, 7, 8, 9)
    assert "category == main ? 'main' : category == divided ? 'divided' : oneWay ? 'oneway' : 'street';" in phone and "found.add([far, limitFor(cat, p[1].toInt(), p[2] == 1).toDouble(), cat == ramp || cat == loop ? 1 : 0]);" in phone   # 23 Dec 2026: and whether it is a turn
    assert "found.where((f) => f[0] <= nearest + tieM)" in phone and "tieM = (answer['tie_m'] as num?)?.toDouble() ?? 8;" in phone and rules.TIE_M == 8   # the nearer road
    assert phone.index('class NuqatiRoadLimits') < WIDGETS.index('class NuqatiMarkPainter')


def test_the_driving_page_shows_the_limit_warns_and_counts():
    assert "tickRoadSpeed(state);" in APP and "if(!mounted||token.isEmpty||privacyMode||isPassenger||tripId==null){" in APP
    assert "await call('/api/v1/mobile/road-speed/cells?categories=2&cells=" in APP
    assert "limitKmh:roadSpeedOn&&roadLimitKmh!=null?roadLimitKmh!.toDouble():speedLimit," in APP
    assert "count:speedingCount+roadSpeedingCount" in APP
    assert "if(speedingCount<=roadCountAtOver){setState(()=>roadSpeedingCount+=1);unawaited(takePhoneUsePoints(roadLimits.mode=='on'?nuqatiRoadSpeedingKey:'${nuqatiRoadSpeedingKey}_trial'));}" in APP    # not counted twice with the phone's rule


def test_road_speeding_is_kept_with_the_trip_counted_on_home_and_costs_points_only_when_on():
    count = APP[APP.index("Future<({int on,int trial})> nuqatiCountRoadSpeeding("):APP.index("// Cleaning photos wait here")]
    assert "kind LIKE 'road_speeding%'" in count and "if(r['kind']==nuqatiRoadSpeedingKey){on+=n;}else{trial+=n;}" in count
    assert "kind NOT LIKE 'road_speeding%'" in APP[APP.index("Future<int> nuqatiCountPhoneUse("):APP.index("const String nuqatiRoadSpeedingKey")], "not phone use"
    assert "if(road.on>0)counts[nuqatiRoadSpeedingKey]=road.on;" in APP, "the trip's final points: On only"
    assert "if(road.on>0)nuqatiRoadSpeedingKey:road.on}" in APP and "roadSpeedingCount=road.on+road.trial" in APP, "live points and the count after a restart"
    assert "compactMetric(tr('Speeding','تجاوز السرعة'),'${speedingCount+roadSpeedingCount}',Icons.speed)" in APP, "Home matches the Driving page"
    assert "mode = answer['mode'] == 'on' ? 'on' : 'trial';" in WIDGETS
    assert "showViolationAlert(say('Speed limit $limit km/h here. Please slow down.'" in APP
    assert "now.difference(roadOverSince!).inSeconds>=roadLimits.holdSeconds" in APP and "speedKmh>limit+roadLimits.marginKmh" in APP


def test_both_phones_give_the_last_position_to_the_app():
    assert 'putString("last_position", "${location.latitude},${location.longitude},${location.accuracy}")' in KOTLIN
    assert '"last_position" to (prefs.getString("last_position","") ?: "")' in ACTIVITY
    assert '\\(fix.coordinate.latitude),\\(fix.coordinate.longitude),\\(fix.horizontalAccuracy)", forKey: "nuqati_last_position")' in SWIFT and 'result["last_position"] = prefs.string(forKey: "nuqati_last_position") ?? ""' in SWIFT


def test_offline_maps_keep_the_cells_and_download_the_region_on_wifi_only():
    root = Path(__file__).resolve().parent.parent / 'driver_app'
    main = (root / 'main.dart').read_text(encoding='utf-8')
    store = (root / 'nuqati_road_store.dart').read_text(encoding='utf-8')
    assert "final saved=await roadStore.load(ask);if(saved!=null){roadLimits.apply(saved);roadSpeedOn=true;}" in main, 'the kept cells first'
    assert "unawaited(roadStore.save(r)" in main and "unawaited(syncRoadRegion());" in main
    assert "if (!results.contains(ConnectivityResult.wifi) && !results.contains(ConnectivityResult.ethernet)) return 0;" in store
    assert "'/api/v1/mobile/road-speed/region'" in store and "method: 'POST', body: {'categories': 2, 'cells':" in store
    assert "await db.delete('cells', where: 'version != ?', whereArgs: [version]);" in store
    assert "connectivity_plus: ^6.1.0" in (root / 'pubspec.yaml').read_text(encoding='utf-8')


def test_the_new_app_asks_for_the_new_categories_and_old_phones_get_the_old_ones():
    root = Path(__file__).resolve().parent.parent / 'driver_app'
    assert "call('/api/v1/mobile/road-speed/cells?categories=2&cells=" in (root / 'main.dart').read_text(encoding='utf-8')
    assert [rules.for_app(c, 1) for c in range(1, 10)] == [1, 2, 3, 4, 5, 6, 3, 2, 2]
    assert [rules.for_app(c, 2) for c in range(1, 10)] == list(range(1, 10))


def test_where_the_roads_limit_is_known_the_recorders_general_speed_rule_is_silent():
    """The owner, 23 December 2026: "if the road is 110 and the limit I set is 100, ignore mine; if the road's speed is not clear,
    the general speed applies." The app tells the recorder; the server refuses the general event there too (features/trips.py)."""
    app = ROOT / 'driver_app'
    main = (app / 'main.dart').read_text(encoding='utf-8')
    service = (app / 'android_native_tracking' / 'NuqatiNativeTrackingService.kt').read_text(encoding='utf-8')
    activity = (app / 'android_camera_activity' / 'MainActivity.kt').read_text(encoding='utf-8')
    swift = (app / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')
    assert "tellRoadJudges(limit!=null&&roadLimits.mode=='on');" in main, 'only when the company judges by it: on Trial the general rule stays'
    assert main.count('tellRoadJudges(false)') == 3, 'no trip, no fresh fix, road speed off'
    assert "invokeMethod('roadRule',{'judges':judges})" in main
    assert '"roadRule" -> { NuqatiNativeTrackingService.roadRule(' in activity
    assert 'if (enabled("speeding") && speed > speedLimit && !roadJudges) {' in service
    assert 'else if (speedingStartedMs != null && (roadJudges || speed < speedLimit - 3.0))' in service
    assert 'elapsedRealtime() + 15000L else 0L' in service, 'not told for 15 s: the general rule again'
    assert 'case "roadRule":' in swift and 'if speed > limit && enabled("speeding",from:p) && !roadJudges {' in swift
    assert 'Date().addingTimeInterval(15) : .distantPast' in swift
    trips = (ROOT / 'backend' / 'app' / 'features' / 'trips.py').read_text(encoding='utf-8')
    assert "return {'accepted':True,'recorded':False,'reason':'ROAD_LIMIT_APPLIES'}" in trips
