"""An iPhone sends one GPS point every two seconds to the server (like Android) instead of about one a second, keeping every point
with notable acceleration or braking and the point just before it. Source-level checks (CI compiles the app)."""
from pathlib import Path

MAIN = (Path(__file__).resolve().parent.parent / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
IMPORT = MAIN[MAIN.index('Future<void> nuqatiImportIOSRecords() async {'):MAIN.index('Future<void> nuqatiImportNativeRecords() async {')]
FIXES = IMPORT[IMPORT.index("for(final item in (response['fixes']"):IMPORT.index("for(final item in (response['events']")]


def test_one_point_every_two_seconds_like_android():
    assert 'const int nuqatiIOSKeepEveryMs=1900;' in MAIN
    assert "final keep=lastKept==null||atMs-lastKept>=nuqatiIOSKeepEveryMs||notable||atMs<lastKept;" in FIXES


def test_notable_points_and_the_point_before_them_always_go_up():
    assert 'const double nuqatiIOSNotableAccelMs2=1.0;' in MAIN, 'the lowest harsh threshold a company can set is 1 m/s2'
    assert "abs()>=nuqatiIOSNotableAccelMs2" in FIXES
    assert "final held=keep&&notable?nuqatiIOSHeldFix.remove(tripId):null;" in FIXES
    assert FIXES.index("if(held!=null)await txn.insert('gps_queue'") < FIXES.index("await txn.insert('gps_queue',{'sample_id':sampleId")
    assert "else{nuqatiIOSHeldFix[tripId]={'sample_id':sampleId" in FIXES


def test_skipped_points_still_move_the_cursor_and_events_are_untouched():
    cursor = "await txn.insert('native_import_cursor',{'name':'ios_fixes','last_id':nativeId}"
    assert cursor in FIXES and FIXES.index(cursor) > FIXES.index("if(keep){"), 'a skipped point is not imported again'
    assert FIXES[FIXES.index("if(keep){"):FIXES.index(cursor)].count('}') >= 1, 'the cursor moves outside the keep branch'
    events = IMPORT[IMPORT.index("for(final item in (response['events']"):]
    assert 'nuqatiIOSKeepEveryMs' not in events, "the phone's own safety events all go up as before"


def test_android_is_unchanged():
    android = MAIN[MAIN.index('Future<void> nuqatiImportNativeRecords() async {'):]
    android = android[:android.index('\n}\n')]
    assert 'nuqatiIOSKeepEveryMs' not in android
