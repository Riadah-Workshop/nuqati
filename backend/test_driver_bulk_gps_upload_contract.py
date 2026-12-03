"""The driver app uploads its GPS backlog in batches (POST /api/v1/mobile/trips/{id}/samples) back to back, so an offline trip is
finished, and the odometer moves, soon after the phone reconnects. Source-level checks (no Flutter here; CI compiles the app).
The server side is tested on PostgreSQL in test_class_thresholds_postgres.py."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
NETWORK = (ROOT / "driver_app" / "nuqati_network.dart").read_text(encoding="utf-8")
TRIPS = (ROOT / "backend" / "app" / "features" / "trips.py").read_text(encoding="utf-8")
FLUSH = MAIN[MAIN.index(" Future<void> flush() async {"):]
FLUSH = FLUSH[:FLUSH.index("finally{flushing=false;}")]
HELPER = MAIN[MAIN.index("Future<List<http.Response>?> nuqatiUploadSampleBatch("):]
HELPER = HELPER[:HELPER.index("\n}\n")]


def test_the_batch_size_matches_the_server():
    assert "const int nuqatiBulkSamplesMax=200;" in MAIN and "BULK_SAMPLES_MAX = 200" in TRIPS


def test_the_backlog_goes_batch_after_batch_within_one_sync():
    gps = FLUSH[FLUSH.index("final gpsUntil="):FLUSH.index("final outstandingGps=")]
    assert "const Duration(seconds:120)" in gps and "while(!failed){" in gps
    assert "limit:nuqatiBulkSamplesSupported?nuqatiBulkSamplesMax:100" in gps, "the old 100-sample batch stays for the fallback"
    assert "if(failed||DateTime.now().isAfter(gpsUntil))break;" in gps
    assert "orderBy:'captured_at ASC, sample_id ASC'" in gps, "oldest first: the server refuses older samples after newer ones"


def test_each_batch_result_is_handled_like_a_one_sample_answer():
    gps = FLUSH[FLUSH.index("final gpsUntil="):FLUSH.index("final outstandingGps=")]
    assert "final r=answers!=null?answers[index]:await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/$remoteId/sample')" in gps
    # the existing handling is still there, unchanged: quarantine, 404 mapping repair, accuracy refusal, delete on success
    for kept in ("nuqatiIsValidationRefusal(r.statusCode,r.body)", "GPS sample older than latest accepted sample",
                 "SYNC_TRIP_MAPPING_REPAIRED", "GPS accuracy worse than 50m", "await db.delete('gps_queue',where:'sample_id = ?'"):
        assert kept in gps, kept
    assert "http.Response(jsonEncode((x as Map)['body']),(x['status'] as num).toInt()" in HELPER
    assert "charset=utf-8" in HELPER, 'messages may hold Arabic or Urdu: a Response without a charset would fail on them'


def test_a_server_without_batches_and_odd_answers_fall_back_to_one_sample_per_request():
    assert "r.statusCode==405||(r.statusCode==404&&r.body.contains('\"Not Found\"'))" in HELPER
    assert "nuqatiBulkSamplesSupported=false;" in HELPER
    assert HELPER.count("return null;") == 3, "unsupported, a refused batch and an unreadable answer all go one sample at a time"
    assert "if(results.length!=rows.length)" in HELPER
    assert "return [r];" in HELPER, "a trip-level answer (trip gone, 401, 429, 5xx) is handled as the first sample's"
    assert "timeout:const Duration(seconds:60)" in HELPER


def test_a_lost_answer_may_be_retried_because_every_sample_has_a_receipt():
    assert "path.endsWith('/samples')" in NETWORK.split("bool _canRetryPost", 1)[1].split("}", 1)[0]
    assert "'sample_id required for batch upload'" in TRIPS


def test_the_batch_reuses_the_one_sample_endpoint():
    body = TRIPS[TRIPS.index("def submit_samples("):TRIPS.index("# Stable receipts for locally detected events.")]
    assert "submit_sample(trip_id,sample,db=db,user=user)" in body
    assert "Sample.model_validate(raw)" in body, "validated one by one: one bad sample cannot refuse the rest"
    assert "db.rollback()" in body
