"""Scan a document (18 December 2026): the app sends the card, the server checks it is his and saves it (scan only: nothing typed);
the server image reads Arabic and English."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')


def test_the_app_sends_the_card_and_the_server_saves_his_own():
    scan = MAIN.split(' Future<void> docScan(NuqatiDocItem item) async {')[1].split(' Future<void> docScanMvpi(')[0]
    assert "pickImage(source:source," in scan and "/read',method:'POST',body:<String,dynamic>{...photo,'language':language," in scan
    assert "invokeMethod<String>('readText',bytes)" in scan and "'text':onPhone" in scan, "the iPhone sends what it read with the photo"
    assert "if(verdict!='ok')" in scan and "method:'PUT'" not in scan, "the app never saves a card itself"
    assert "showDialog" not in scan and "showDatePicker" not in scan, "nothing to confirm or type"
    assert "your manager will set it" in scan


def test_the_iphone_reads_the_card_on_the_phone_and_the_server_checks_it_is_his():
    swift = (ROOT / 'driver_app' / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')
    assert 'case "readText":' in swift and 'VNRecognizeTextRequest' in swift and 'languages = ["ar-SA", "en-US"]' in swift
    route = (ROOT / 'backend' / 'app' / 'features' / 'document_scan.py').read_text(encoding='utf-8')
    assert 'select(DriverMetadata.id_number)' in route and 'driver, vehicle = _own(db, user, kind)' in route
    assert "if verdict == 'ok':" in route and 'store_scan(' in route, 'his own card is saved by the server, never by the app'
    assert 'scan.check(text_, kind, today, own_id=own_id, own_plate=own_plate)' in route


def test_the_server_image_has_tesseract_with_arabic():
    docker = (ROOT / 'backend' / 'Dockerfile').read_text(encoding='utf-8')
    assert 'tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng' in docker
    # the most accurate Arabic-script model reads Arabic-Indic digits (a Hijri expiry), pinned and checked (18 December 2026)
    fetch = (ROOT / 'backend' / 'docker' / 'fetch_tessdata_best.py').read_text(encoding='utf-8')
    assert 'RUN python /tmp/fetch_tessdata_best.py' in docker
    assert 'tessdata_best/raw/e12c65a915945e4c28e237a9b52bc4a8f39a0cec/script/Arabic.traineddata' in fetch
    assert "SHA256 = 'a80454f72df35c6f52550551dd69b8521ea6a62d834396d1c7dce4c35493902e'" in fetch and 'def main(attempts: int = 6)' in fetch
    route = (ROOT / 'backend' / 'app' / 'features' / 'document_scan.py').read_text(encoding='utf-8')
    assert "runs.append(['--tessdata-dir', BEST_DIR, '-l', 'script/Arabic', '--psm', '6'])" in route
    assert "if payload.text and photo is not None and (found['verdict'] == 'unread' or (found['verdict'] == 'ok' and not found['expires_on'])):" in route, \
        "the iPhone's reading without an expiry: the photo is read on the server too"
    assert 'hijridate==' in (ROOT / 'backend' / 'requirements.txt').read_text(encoding='utf-8')


def test_the_mvpi_sticker_is_scan_and_go():
    """The owner, 18 December 2026: scan the sticker's QR code; the expiry day is read from the SASO page and saved, nothing else."""
    help_ = (ROOT / 'driver_app' / 'nuqati_driver_help.dart').read_text(encoding='utf-8')
    assert "uri.scheme != 'https' || uri.host != 'pti.saso.gov.sa'" in help_
    page = MAIN.split('class _NuqatiMvpiScanPageState')[1].split('/// The camera page that reads the code on a bus')[0]
    assert 'NavigationDecision.prevent' in page and 'nuqatiMvpiReadPage(text)' in page and 'IgnorePointer(child: WebViewWidget' in page
    go = MAIN.split(' Future<void> docScanMvpi(NuqatiDocItem item) async {')[1].split(' Future<void> refreshCleaning(')[0]
    assert 'showDialog' not in go and "method:'PUT',body:<String,dynamic>{'expires_on':found['expires_on']" in go
    assert 'webview_flutter:' in (ROOT / 'driver_app' / 'pubspec.yaml').read_text(encoding='utf-8')
