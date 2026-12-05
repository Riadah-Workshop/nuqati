"""Returning the car or signing out does not wait for trips to upload: finished trips keep uploading afterwards. Source-level
checks of the driver app (no Flutter here; CI compiles it). The server side is tested on PostgreSQL in
test_class_thresholds_postgres.py (old-car trips, the upload pass, the ended marker)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
HANDOVER = (ROOT / 'driver_app' / 'vehicle_handover.dart').read_text(encoding='utf-8')
TRIPS = (ROOT / 'backend' / 'app' / 'features' / 'trips.py').read_text(encoding='utf-8')


def part(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


PREFLIGHT = part(MAIN, ' Future<bool> handoverPreflight() async {', ' Future<void> refreshHandoverIdentity() async {')
LOGOUT = part(MAIN, ' Future<void> logout()async{', 'timer?.cancel();timer=null;inboxTimer')
FLUSH = part(MAIN, ' Future<void> flush() async {', 'syncFailureCount=0;nextSyncAttempt=null;')


def test_only_a_trip_still_being_driven_holds_the_car():
    assert "if(tripId!=null||await locallyActiveTrip()!=null)return false;" in PREFLIGHT
    assert "native['active_trip_id']!=null)return false;" in PREFLIGHT
    assert "pending.isNotEmpty" not in PREFLIGHT, 'queued trips no longer block the handover'
    assert "/api/v1/mobile/trips/${trip['remote_id']}/ended" in PREFLIGHT
    assert "e.statusCode!=404&&e.statusCode!=410" in PREFLIGHT, 'a trip the server has no open copy of does not hold the car'
    assert "End your current trip before changing your vehicle. Finished trips keep uploading on their own." in HANDOVER


def test_signing_out_reports_ended_trips_and_keeps_an_upload_pass_when_trips_are_left():
    assert LOGOUT.index("await unregisterPush();") < LOGOUT.index("/api/v1/auth/driver-logout")
    assert "/api/v1/mobile/trips/${trip['remote_id']}/ended" in LOGOUT
    assert "body:{'keep_uploading':pending>0}" in LOGOUT
    assert "nuqatiSaveUploadPass(owner['driver_id']!,owner['company_id']!,out['upload_token'] as String" in LOGOUT
    assert "unawaited(syncPendingTripsOnce());" in LOGOUT
    assert "await nuqatiLog('LOGOUT_BLOCKED_ACTIVE_TRIP');" in MAIN, 'a trip still being driven still stops the sign-out'


def test_the_uploader_uses_the_session_first_then_each_pass_for_its_own_driver_only():
    assert "if(signedIn!=null)uploaders.add(" in FLUSH and "for(final pass in await nuqatiUploadPasses())" in FLUSH
    assert FLUSH.index("if(signedIn!=null)uploaders.add(") < FLUSH.index("for(final pass in await nuqatiUploadPasses())")
    assert "'Authorization':'Bearer ${uploader['token']}'" in FLUSH
    assert "whereArgs:[owner['driver_id'],owner['company_id']],orderBy:'started_at ASC'" in FLUSH, "a pass sends only its driver's trips"
    assert "if(usingPass&&trips.isEmpty){" in FLUSH and "nuqatiDropUploadPass(" in FLUSH, 'a pass is forgotten once its trips are sent'
    assert "if(usingPass&&r.statusCode==401){" in FLUSH, 'an expired or revoked pass is forgotten; the trips stay on the phone'


def test_trips_recorded_on_a_previous_car_are_no_longer_skipped():
    assert "SYNC_VEHICLE_CHANGED_REQUIRES_REVIEW" not in MAIN
    assert "if(r.statusCode==403||r.statusCode==409){" in FLUSH and "continue;" in FLUSH[FLUSH.index("if(r.statusCode==403||r.statusCode==409){"):][:400], \
        'a trip that needs review is kept and the others go on'
    assert "/api/v1/mobile/trips/$remoteId/ended" in FLUSH, 'an ended trip is reported right after it is started on the server'


def test_the_app_keeps_uploading_while_signed_out_when_a_pass_is_saved():
    assert "if(token.isNotEmpty || (await nuqatiUploadPasses()).isNotEmpty) unawaited(syncPendingTripsOnce());" in MAIN
    passes = part(MAIN, 'Future<List<Map<String,dynamic>>> nuqatiUploadPasses() async {', 'Future<void> nuqatiSaveUploadPass(')
    assert "(x['expires_ms'] as num? ?? 0)>now" in passes, 'expired passes are ignored'
    assert "nuqatiSecureStorage" in passes, 'kept in the secure store, like the session'


def test_every_trip_upload_route_accepts_the_pass_and_checks_it_covers_the_trip():
    for route in ("def start_mobile_trip(", "def submit_sample(", "def submit_samples(", "def sync_mobile_safety_event(",
                  "def finish_mobile_trip(", "def mark_mobile_trip_ended("):
        line = TRIPS[TRIPS.index(route):].split('\n', 1)[0]
        assert 'Depends(trip_upload_user)' in line, route
    assert TRIPS.count('check_pass_covers(user,') >= 6
    for read_route in ("def mobile_trip_sync_state(", "def get_active_mobile_trip("):
        assert 'Depends(current_user)' in TRIPS[TRIPS.index(read_route):].split('\n', 1)[0], 'reading routes need a real session'
