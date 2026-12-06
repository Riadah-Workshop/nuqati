"""The iPhone's upload queue (December 2026): why 4217 GPS points and 4 trips stayed on a phone, and what keeps it from happening again.

What was wrong. The iPhone recorder numbers its points "ios_1", "ios_2" ... The server wanted a point id of at least 8 characters, so "ios_1"
to "ios_999" were answered with 422 (request check). The phone did not treat that answer as final, so it sent the very first point again at
every attempt and never reached the second one: nothing was uploaded, no trip could finish (a trip is finished only after its last point is
accepted), so the dashboard had no distance, no odometer change and no violations. Android's "native_1" is 8 characters, so it never showed there.

Neither Flutter nor Swift can run here. These tests read the sources, and port the two small rules to Python so that they are checked
against the server's real limits (read from app/features/trips.py). The Dart and the Swift are compiled in CI (jobs "Driver app analyze" and
"iOS driver (simulator)").
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DART = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
SWIFT = (ROOT / "driver_app" / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
TRIPS = (ROOT / "backend" / "app" / "features" / "trips.py").read_text(encoding="utf-8")


def server_limits(field):
    """(min_length, max_length) the server really applies to `sample_id` / `event_id`."""
    found = re.search(field + r": str(?: \| None)? = Field\((?:default=None, ?)?min_length=(\d+), ?max_length=(\d+)", TRIPS)
    assert found, field
    return int(found.group(1)), int(found.group(2))


def ios_record_id(native_id):
    """Port of nuqatiIOSRecordId in main.dart."""
    return f"ios_{str(native_id).rjust(4, '0')}"


def legacy_id(native_id):
    """What the first TestFlight build sent."""
    return f"ios_{native_id}"


def is_validation_refusal(status, body):
    """Port of nuqatiIsValidationRefusal in main.dart."""
    return status == 422 and '"loc"' in body and '"msg"' in body


# ---- the ids against the server's real limits ---------------------------------------------------------------------------------------

def test_the_old_ids_were_below_the_old_minimum_and_that_is_the_whole_bug():
    # The server's minimum used to be 8: "ios_1" .. "ios_999" are 5 to 7 characters, "ios_1000" is 8.
    assert [len(legacy_id(n)) for n in (1, 9, 10, 99, 100, 999, 1000)] == [5, 5, 6, 6, 7, 7, 8]


def test_every_id_the_phone_now_creates_fits_what_the_server_accepts_for_points_and_events():
    for field in ("sample_id", "event_id"):
        low, high = server_limits(field)
        assert low <= 5, f"{field}: the build already on iPhones sends ios_1 (5 characters); the server must accept it"
        for n in range(1, 200_001):
            assert low <= len(ios_record_id(n)) <= high, (field, n)


def test_the_new_ids_are_unique_and_never_change_an_id_the_server_may_already_hold():
    ids = [ios_record_id(n) for n in range(1, 50_001)]
    assert len(set(ids)) == len(ids)
    for n in range(1000, 50_001):
        assert ios_record_id(n) == legacy_id(n), n   # a changed id would store the same point twice
    for n in range(1, 1000):   # the renamed ones cannot collide with any other number's old or new id
        assert ios_record_id(n) not in {legacy_id(m) for m in range(1, 50_001)}


def test_the_server_keeps_ids_unique_where_it_matters_and_still_has_a_floor():
    low, _ = server_limits("sample_id")
    assert low >= 4, "a floor stays: one-letter ids would collide"
    assert "mobile_gps_sample_receipts" in TRIPS and "mobile_safety_event_receipts" in TRIPS


# ---- Dart: the import, the rename of what is already queued, and the refusal that must never block the queue -----------------------------

def _function(source, signature_start):
    start = source.index(signature_start)
    end = source.index("\n}\n", start)
    return source[start:end]


def test_dart_builds_every_iphone_id_through_the_one_function():
    assert "String nuqatiIOSRecordId(int nativeId)=>'ios_${nativeId.toString().padLeft(4,'0')}';" in DART
    assert "'ios_$nativeId'" not in DART and '"ios_$nativeId"' not in DART, "an id built by hand would bring the fault back"
    body = _function(DART, "Future<void> nuqatiImportIOSRecords()")
    assert "final sampleId=nuqatiIOSRecordId(nativeId);" in body
    assert "jsonEncode({'sample_id':sampleId," in body and "txn.insert('gps_queue',{'sample_id':sampleId," in body
    assert "txn.insert('safety_live_events',{'event_id':nuqatiIOSRecordId(nativeId)," in body


def test_what_an_earlier_build_already_queued_is_renamed_before_anything_is_imported_or_sent():
    body = _function(DART, "Future<void> nuqatiImportIOSRecords()")
    assert body.index("await nuqatiRepairShortIOSIds(db);") < body.index("invokeMapMethod<String,dynamic>('getRecords'")
    repair = _function(DART, "Future<void> nuqatiRepairShortIOSIds(Database db)")
    assert "substr(sample_id,1,4)='ios_' AND length(sample_id)<8" in repair, "only the short ones: longer ids may already be on the server"
    assert "substr(event_id,1,4)='ios_' AND length(event_id)<8" in repair
    assert "payload['sample_id']=fresh;" in repair, "the id inside the JSON body is what the server reads"
    for table in ("safety_live_events", "safety_event_receipts", "safety_event_sync_errors", "safety_event_gps_replay_attempts"):
        assert f"'{table}'" in repair, table
    assert "nuqatiIOSRecordId(number)" in repair
    assert "catch(e){await nuqatiLog('IOS_SHORT_IDS_REPAIR_FAILED',e);}" in repair, "it must never stop the import"
    assert "if(_nuqatiShortIOSIdsRepaired||!Platform.isIOS)return;" in repair


def test_a_point_the_server_can_never_accept_is_set_aside_and_does_not_stop_the_points_behind_it():
    assert "bool nuqatiIsValidationRefusal(int status,String body)=>status==422&&body.contains('\"loc\"')&&body.contains('\"msg\"');" in DART
    flush = DART[DART.index(" Future<void> flush() async {"):]
    decision = flush[flush.index("final knownNonRetryableGpsSample ="):flush.index("if(knownNonRetryableGpsSample){")]
    assert "nuqatiIsValidationRefusal(r.statusCode,r.body)" in decision
    # the body FastAPI sends for the exact fault above is recognised; the server's own wordings for business refusals are not mistaken for it
    fastapi = '{"detail":[{"type":"string_too_short","loc":["body","sample_id"],"msg":"String should have at least 8 characters","input":"ios_1"}]}'
    assert is_validation_refusal(422, fastapi)
    assert not is_validation_refusal(422, '{"detail":"GPS capture time outside accepted range"}')
    assert not is_validation_refusal(500, fastapi) and not is_validation_refusal(409, '{"detail":"Trip is not eligible for GPS samples"}')
    quarantine = flush[flush.index("if(knownNonRetryableGpsSample){"):][:900]
    assert "gps_sample_sync_errors" in quarantine and "txn.delete('gps_queue'" in quarantine, "kept on the phone for audit, out of the queue"


# ---- Swift: distance and violations were behind a rule that could discard nearly every pair of fixes ------------------------------------

def test_the_iphone_recorder_no_longer_needs_a_full_second_between_fixes_to_count_distance_or_detect_violations():
    assert "dt >= 1 && dt <= 15" not in SWIFT
    block = SWIFT[SWIFT.index("if let previous = lastValid {\n                let dt = fix.timestamp.timeIntervalSince(previous.timestamp)"):]
    block = block[:block.index("accelerationValid = acceleration != nil")]
    assert "if dt > 0 && dt <= 15 {" in block
    assert block.index("acceptedMeters = meters") < block.index("if dt >= 0.5 {") < block.index("evaluateEvents(trip: tid")
    assert "measured = (fix.speed - previous.speed) / dt" in block, "the acceleration is still divided by the real step"
    # cornering (and since December 2026 braking and acceleration) are judged over a window of about two seconds: any fix rate has one
    assert "minSeconds: Double = 1.8, maxSeconds: Double = 4.5" in SWIFT and "angular: true" in SWIFT


def test_the_recorder_reports_the_step_and_the_app_writes_a_numbers_only_line_once_a_minute_during_a_trip():
    assert '"last_step_s":lastStepSeconds' in SWIFT and "lastStepSeconds = dt" in SWIFT
    line = DART[DART.index("if(Platform.isIOS&&id!=null&&DateTime.now().difference(lastNativeLiveLogAt)"):]
    line = line[:line.index("\n")]
    assert "inSeconds>=60" in line and "IOS_TRIP_LIVE distance_m=" in line and "step_s=" in line
    message = re.search(r"nuqatiLog\('(IOS_TRIP_LIVE.*?)'\)\);", line).group(1)
    # numbers and words only, never a place; the last two say whether iOS lets the app show notifications and why the last warning failed
    # ... and what the drive reached against the limits in force (the first thing to look at when a warning was expected and none came)
    assert re.findall(r"(\w+)=", message) == ["distance_m", "step_s", "speed_kmh", "gps", "fresh", "notifications", "last_alert_error",
                                              "presenter", "stopped_notice", "trip_notices", "limit_kmh", "peak_kmh", "brake_limit", "peak_brake", "accel_limit", "peak_accel", "policy", "zones"]
