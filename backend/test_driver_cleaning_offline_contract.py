"""Cleaning photos taken with no internet (the owner, 2026-12-09): the driver takes and submits them, they are saved on the phone and
sent when the internet is back. Read from the source; the pieces run in driver_app/test and on a real database in
test_vehicle_cleaning_postgres.py."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
HELP = (ROOT / "driver_app" / "nuqati_driver_help.dart").read_text(encoding="utf-8")
ADAPTIVE = (ROOT / "driver_app" / "nuqati_adaptive.dart").read_text(encoding="utf-8")
SERVER = (ROOT / "backend" / "app" / "features" / "vehicle_cleaning.py").read_text(encoding="utf-8")


def piece(start, end):
    return MAIN[MAIN.index(start):MAIN.index(end, MAIN.index(start))]


def test_every_photo_is_saved_on_the_phone_before_it_is_sent():
    start = piece(" Future<void> startCleaning() async {", " String cleaningResultText(String problem){")
    assert "takenAt.add(DateTime.now())" in start, "the moment of each photo, not of the sending"
    assert start.index("await nuqatiSaveCleaningPhoto(db,owner,taken[i],takenAt[i]);") < start.rindex("problem=await sendWaitingCleaningPhotos();")
    assert "call('/api/v1/mobile/cleaning/photo'" not in start, "one way to the server: the outbox"
    assert "taken.removeAt(i);takenAt.removeAt(i);" in start, "a removed photo takes its moment with it"


def test_a_photo_leaves_the_phone_only_when_the_server_has_it_or_refuses_it_for_good():
    send = piece(" Future<String> sendWaitingCleaningPhotos() async {", "\n // ---- Passenger accounts (December 2026)")
    posted = send.index("call('/api/v1/mobile/cleaning/photo'")
    assert "'taken_at':row['taken_at']" in send
    assert posted < send.index("await db.delete('cleaning_photo_outbox',where:'photo_id = ?',whereArgs:[id]);"), "removed after the answer"
    assert "if(keep)break;" in send and send.index("if(keep)break;") < send.rindex("await db.delete('cleaning_photo_outbox'")
    assert "nuqatiCleaningKeepAfterFailure(network:nuqatiIsNetworkFailure(e)||e is TimeoutException,status:e is NuqatiApiException?e.statusCode:null)" in send
    assert "if(token.isEmpty||isPassenger||cleaningSending)return '';" in send, "never two sends at once, never for a passenger"
    assert "finally{cleaningSending=false;}" in send
    # the pictures are read one at a time (an Android cursor holds about 2 MB)
    assert "columns:['photo_id','taken_at']" in MAIN and "columns:['data'],where:'photo_id = ?'" in send


def test_the_photos_belong_to_the_driver_who_took_them_and_are_not_kept_longer_than_the_server_would():
    assert "driver_id INTEGER NOT NULL, taken_at TEXT NOT NULL, data BLOB NOT NULL" in MAIN
    waiting = MAIN[MAIN.index("Future<List<Map<String,Object?>>> nuqatiWaitingCleaningPhotos("):MAIN.index("Future<Map<String,int>> nuqatiCountLocalEvents(")]
    assert "where:'driver_id = ?',whereArgs:[driverId]" in waiting, "another driver signing in on this phone never sends them as his"
    assert "subtract(nuqatiCleaningKeepFor)" in waiting and "const Duration nuqatiCleaningKeepFor = Duration(hours: 72);" in HELP
    assert "rules.cleaning_taken_at(payload.taken_at, _now())" in SERVER, "the server side must be deployed first"


def test_they_are_sent_when_the_connection_returns_when_the_app_comes_back_and_every_ten_minutes():
    assert "if(token.isNotEmpty){unawaited(syncPendingTripsOnce());unawaited(sendWaitingCleaningPhotos());}" in piece(" void markOnline(){", "\n }\n")
    assert "unawaited(sendWaitingCleaningPhotos());restorePrivacyState();" in piece(" @override void didChangeAppLifecycleState(", "\n }\n")
    refresh = piece(" Future<void> refreshCleaning() async {", "\n }\n")
    assert refresh.index("await sendWaitingCleaningPhotos();") < refresh.index("call('/api/v1/mobile/cleaning/today')")
    assert "cleaningTimer=Timer.periodic(const Duration(minutes:10),(t){unawaited(refreshCleaning());" in MAIN


def test_the_driver_is_told_and_today_is_not_asked_twice():
    start = piece(" Future<void> startCleaning() async {", " String cleaningResultText(String problem){")
    assert start.index("if(cleaningBusy||cleaningDone)return;") < start.index("if(cleaningWaitingToday){") < start.index("final taken=<Uint8List>[];")
    words = piece(" String cleaningResultText(String problem){", " Future<String> sendWaitingCleaningPhotos() async {")
    assert "Saved on your phone. The photos will be sent when the internet is back." in words
    assert "waiting:cleaningWaitingToday?cleaningWaiting:0," in MAIN
    button = ADAPTIVE[ADAPTIVE.index("class NuqatiCleaningButton"):ADAPTIVE.index("class NuqatiMarkPainter")]
    assert "this.waiting = 0" in button and "Icons.cloud_upload_outlined" in button
    assert "onPressed: done || busy ? null : onPressed," in button, "a press on the waiting button tries again"
