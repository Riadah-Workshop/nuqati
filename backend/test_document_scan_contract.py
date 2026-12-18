"""Scan a document (18 December 2026): the app reads first, the driver confirms, then the document is saved; the server image reads
Arabic and English."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')


def test_the_app_reads_then_the_driver_confirms_then_it_saves():
    scan = MAIN.split(' Future<void> docScan(NuqatiDocItem item) async {')[1].split(' Future<void> docPickDate(')[0]
    assert "pickImage(source:ImageSource.camera" in scan and "/read',method:'POST',body:onPhone!=null" in scan
    assert "if(verdict=='other'||verdict=='unread')" in scan and scan.index("if(verdict=='other'||verdict=='unread')") < scan.index('await docSave(item,')
    assert "invokeMethod<String>('readText',bytes)" in scan and "<String,dynamic>{'text':onPhone}" in scan
    assert "if(day==null&&mounted)await docPickDate(item);" in scan
    unchecked = scan.split("// 'unchecked'")[1]
    assert unchecked.index("showDialog<bool>") < unchecked.index("await docSave(item,") and "if(ok!=true)return;" in unchecked


def test_the_iphone_reads_the_card_on_the_phone_and_the_server_checks_it_is_his():
    swift = (ROOT / 'driver_app' / 'ios_native_tracking' / 'NuqatiIOSNativeTracking.swift').read_text(encoding='utf-8')
    assert 'case "readText":' in swift and 'VNRecognizeTextRequest' in swift and 'languages = ["ar-SA", "en-US"]' in swift
    route = (ROOT / 'backend' / 'app' / 'features' / 'document_scan.py').read_text(encoding='utf-8')
    assert 'select(DriverMetadata.id_number)' in route and 'Vehicle.assigned_driver_id == driver.id' in route
    assert 'scan.check(text_, kind, today, own_id=own_id, own_plate=own_plate)' in route


def test_the_server_image_has_tesseract_with_arabic():
    docker = (ROOT / 'backend' / 'Dockerfile').read_text(encoding='utf-8')
    assert 'tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng' in docker
    assert 'hijridate==' in (ROOT / 'backend' / 'requirements.txt').read_text(encoding='utf-8')


def test_the_mvpi_sticker_is_scan_and_go():
    """The owner, 18 December 2026: scan the sticker's QR code; the expiry day is read from the SASO page and saved, nothing else."""
    help_ = (ROOT / 'driver_app' / 'nuqati_driver_help.dart').read_text(encoding='utf-8')
    assert "uri.scheme != 'https' || uri.host != 'pti.saso.gov.sa'" in help_
    page = MAIN.split('class _NuqatiMvpiScanPageState')[1].split('/// The camera page that reads the code on a bus')[0]
    assert 'NavigationDecision.prevent' in page and 'nuqatiMvpiReadPage(text)' in page and 'IgnorePointer(child: WebViewWidget' in page
    go = MAIN.split(' Future<void> docScanMvpi(NuqatiDocItem item) async {')[1].split(' Future<void> docPickDate(')[0]
    assert 'showDialog' not in go and "await docSave(item,<String,dynamic>{'expires_on':found['expires_on']" in go
    assert 'webview_flutter:' in (ROOT / 'driver_app' / 'pubspec.yaml').read_text(encoding='utf-8')
