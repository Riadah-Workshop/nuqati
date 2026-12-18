"""Driver app, My points: a sixth tile counts how many times this trip the driver was warned for a call or video call while driving
(December 2026). Source checks; CI compiles the Dart and runs the layout tests with six tiles."""
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "driver_app"
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
LAYOUT = (APP / "test" / "adaptive_layout_test.dart").read_text(encoding="utf-8")


def test_the_tile_sits_after_the_other_five_in_three_languages():
    grid = MAIN[MAIN.index("compactMetric(tr('Speeding','تجاوز السرعة')"):]
    grid = grid[:grid.index("])),")]
    assert grid.count("compactMetric(") == 6
    assert grid.rstrip().endswith("compactMetric(tr('Phone use','استخدام الهاتف'),'$phoneUseCount',Icons.phone_in_talk),")
    assert "'Phone use':'فون کا استعمال'" in MAIN


def test_it_counts_each_warning_once_and_only_those():
    warn = MAIN[MAIN.index(" void evaluateCameraActivity(double speed){"):MAIN.index(" Future<void> sendCameraActivityObservation(double speed)")]
    assert warn.count("phoneUseCount++") == 2, "one increment, written for the mounted and the unmounted case"
    # after every reason not to warn (privacy mode, no trip, slow, shorter than 5 s, warned in the last 5 minutes)
    assert warn.index("inMinutes<5)return;") < warn.index("lastCameraObservation=now;") < warn.index("phoneUseCount++")
    # since December 2026 the two phone-use events (a phone call, phone text) count here too: one more increment, written twice
    assert MAIN.count("phoneUseCount++") == 4
    record = MAIN[MAIN.index(" void recordPhoneUse(String kind,double speed){"):MAIN.index(" Future<void> sendPhoneUseObservation(")]
    assert record.count("phoneUseCount++") == 2 and "unawaited(takePhoneUsePoints(kind));" in record


def test_it_is_kept_with_the_other_counts_and_starts_again_with_each_trip():
    assert "'severe':severeCount,'phone_use':phoneUseCount," in MAIN
    assert "phoneUseCount=(data['phone_use'] as num?)?.toInt()??0;" in MAIN
    assert MAIN.count("corneringCount=0;severeCount=0;") == MAIN.count("corneringCount=0;severeCount=0;phoneUseCount=0;") >= 3


def test_each_phone_use_takes_two_points_off_the_trips_hundred():
    """The owner, 2026-12-08: "the phone use should deduct from the points 100, two points". It was shown only until then."""
    assert "int nuqatiLocalPenalty(String kind)=>kind.endsWith('_session')?0:(kind.startsWith('excessive_')?3:2);" in MAIN
    assert "const String nuqatiPhoneUsePointsKey='phone_use';" in MAIN, "an ordinary kind: 2 points, not 3 and not 0"
    count = MAIN[MAIN.index("Future<Map<String,int>> nuqatiCountLocalEvents(Database db,int tripId) async {"):MAIN.index("int nuqatiPointsFromCounts(")]
    assert "final phone=await nuqatiCountPhoneUse(db,tripId);" in count and "if(phone>0)counts[nuqatiPhoneUsePointsKey]=phone;" in count
    # so the trip's final points count it wherever they are worked out (the app, the background service)
    assert "final counts=await nuqatiCountLocalEvents(db,id);\n final points=nuqatiPointsFromCounts(counts);" in MAIN
    # every kind of phone use: a phone call, phone text, and Android's camera observation
    take = MAIN[MAIN.index(" Future<void> takePhoneUsePoints(String kind) async {"):MAIN.index(" // Android: whether the driver allowed")]
    assert "await nuqatiRecordPhoneUsePoints(db,id,kind,DateTime.now());" in take
    assert "nuqatiPointsFromCounts(await nuqatiCountLocalEvents(db,id))" in take, "the points shown at once are worked out the same way"
    assert MAIN.count("unawaited(takePhoneUsePoints(") == 3, "phone use twice, and speeding by the road's own limit"
    assert "unawaited(takePhoneUsePoints(kind));" in MAIN and "unawaited(takePhoneUsePoints('possible_camera_use_driving'));" in MAIN
    # the live refresh does not put the two points back
    assert "if(phoneUses>0)nuqatiPhoneUsePointsKey:phoneUses,if(road.on>0)nuqatiRoadSpeedingKey:road.on}).toDouble();" in MAIN and "||points!=score){" in MAIN
    # kept apart from the driving events that are uploaded: the server knows phone use by its own route
    record = MAIN[MAIN.index("Future<void> nuqatiRecordPhoneUsePoints("):MAIN.index("Future<int> nuqatiCountPhoneUse(")]
    assert "db.insert('phone_use_events'" in record and "safety_live_events" not in record


def test_the_layout_tests_cover_six_tiles():
    assert "'en': ['Speeding', 'Braking', 'Acceleration', 'Cornering', 'Excessive', 'Phone use']," in LAYOUT
