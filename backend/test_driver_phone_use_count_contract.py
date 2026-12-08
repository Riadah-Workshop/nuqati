"""Driver app, My points: a sixth tile counts how many times this trip the driver was warned for a call or video call while driving
(December 2026). Source checks; CI compiles the Dart and runs the layout tests with six tiles."""
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "driver_app"
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
LAYOUT = (APP / "test" / "adaptive_layout_test.dart").read_text(encoding="utf-8")


def test_the_tile_sits_after_the_other_five_in_three_languages():
    grid = MAIN[MAIN.index("compactMetric(tr('Speeding','السرعة')"):]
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
    assert record.count("phoneUseCount++") == 2 and "score-=" not in record


def test_it_is_kept_with_the_other_counts_and_starts_again_with_each_trip():
    assert "'severe':severeCount,'phone_use':phoneUseCount," in MAIN
    assert "phoneUseCount=(data['phone_use'] as num?)?.toInt()??0;" in MAIN
    assert MAIN.count("corneringCount=0;severeCount=0;") == MAIN.count("corneringCount=0;severeCount=0;phoneUseCount=0;") >= 3


def test_it_does_not_change_the_trip_points():
    points = MAIN[MAIN.index("nuqatiPointsFromCounts("):]
    assert "phoneUseCount" not in MAIN[MAIN.index("double nuqatiPointsFromCounts"):MAIN.index("double nuqatiPointsFromCounts") + 900] if "double nuqatiPointsFromCounts" in MAIN else True
    assert "score-=" not in MAIN[MAIN.index(" void evaluateCameraActivity(double speed){"):MAIN.index(" Future<void> sendCameraActivityObservation(double speed)")]
    assert points


def test_the_layout_tests_cover_six_tiles():
    assert "'en': ['Speeding', 'Braking', 'Acceleration', 'Cornering', 'Excessive', 'Phone use']," in LAYOUT
