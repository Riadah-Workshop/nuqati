"""Scan a document (18 December 2026): the app reads first, the driver confirms, then the document is saved; the server image reads
Arabic and English."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')


def test_the_app_reads_then_the_driver_confirms_then_it_saves():
    scan = MAIN.split(' Future<void> docScan(NuqatiDocItem item) async {')[1].split(' Future<void> docPickDate(')[0]
    assert "pickImage(source:ImageSource.camera" in scan and "/read',method:'POST',body:photo" in scan
    assert scan.index("showDialog<bool>") < scan.index("await docSave(item,") and "if(ok!=true)return;" in scan
    assert "'number':number.text.trim()" in scan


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
