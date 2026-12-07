"""iPhone, December 2026: the home page said "Waiting for trip" while sign-out said "Trip in progress".

Sign-out (and privacy mode, and app updates) also look at the phone's own trip table. On iPhone the native recorder owns trips, so a
row still open there while the recorder has no trip is a leftover; it blocked sign-out for good. Such a row is now closed (never
deleted) when records are copied from the recorder and again just before sign-out decides. Read from the source: this needs an iPhone
to run."""
from pathlib import Path

MAIN = (Path(__file__).resolve().parent.parent / "driver_app" / "main.dart").read_text(encoding="utf-8")


def piece(start: str, end: str) -> str:
    return MAIN[MAIN.index(start):MAIN.index(end, MAIN.index(start) + len(start))]


def test_a_leftover_is_closed_only_on_iphone_and_only_when_the_recorder_has_no_trip():
    fix = piece("Future<int> nuqatiCloseLeftoverIOSTrips() async {", "\nFuture<int?> locallyActiveTrip() async {")
    assert fix.index("if(!Platform.isIOS)return 0;") < fix.index("openTrackingDatabase()"), "Android records in Dart: an open row there can be a real trip"
    assert "where:'ended_at IS NULL'" in fix
    assert fix.index("db.query('local_trips'") < fix.index("invokeMapMethod<dynamic,dynamic>('status')"), \
        "the recorder is asked after the rows are read, so a trip that starts now is seen"
    assert "if(native==null||native['active_trip_id']!=null)return 0;" in fix


def test_a_leftover_is_closed_not_deleted_and_it_is_written_to_the_diagnostics():
    fix = piece("Future<int> nuqatiCloseLeftoverIOSTrips() async {", "\nFuture<int?> locallyActiveTrip() async {")
    assert "delete(" not in fix and "DELETE" not in fix
    assert "SELECT MAX(captured_at) AS t FROM gps_queue WHERE trip_id=?" in fix, "it ends at its last recorded position"
    assert "where:'local_id=? AND ended_at IS NULL'" in fix, "a row that has an end keeps it"
    assert "IOS_LEFTOVER_TRIP_CLOSED" in fix and "IOS_LEFTOVER_TRIP_CHECK_FAILED" in fix


def test_it_runs_with_every_copy_from_the_recorder_and_before_sign_out_decides():
    assert "if(Platform.isIOS){await nuqatiImportIOSRecords();await nuqatiCloseLeftoverIOSTrips();return;}" in MAIN
    logout = piece(" Future<void> logout()async{", "// Online server release must succeed")
    assert "if(Platform.isIOS&&tripId==null&&native?['active_trip_id']==null){" in logout
    assert logout.index("await nuqatiImportIOSRecords();") < logout.index("await nuqatiCloseLeftoverIOSTrips();") < logout.index("final localOpen=await locallyActiveTrip();")


def test_a_trip_really_in_progress_still_stops_sign_out_and_the_reason_is_logged():
    logout = piece(" Future<void> logout()async{", "// Online server release must succeed")
    assert "if(tripId!=null || localOpen!=null || native?['active_trip_id']!=null){" in logout
    assert "LOGOUT_BLOCKED_BY ui_trip=${tripId!=null} phone_table=${localOpen!=null} recorder=${native?['active_trip_id']!=null}" in logout
    assert logout.index("LOGOUT_BLOCKED_BY") < logout.index("return;")
