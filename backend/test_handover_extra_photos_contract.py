"""Receipt and return (the owner, 17 December 2026): four more photos the driver may add, the equipment or anything else in the vehicle,
optional, sent as the server's 'other' photos."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / 'driver_app' / 'vehicle_handover.dart').read_text(encoding='utf-8')
SERVER = (ROOT / 'backend' / 'app' / 'vehicle_handover.py').read_text(encoding='utf-8')


def test_four_optional_photos_go_to_the_server_as_other():
    assert "const List<String> handoverExtraPhotos = ['extra_1', 'extra_2', 'extra_3', 'extra_4'];" in APP
    assert "for (final key in handoverExtraPhotos) NuqatiPhotoTile(key: Key('photo-$key')" in APP
    assert "handoverExtraPhotos.contains(e.key) ? 'other' : e.key" in APP
    assert "tr('More photos (optional)', 'صور إضافية (اختياري)', 'مزید تصاویر (اختیاری)')" in APP
    assert "PHOTO_KINDS = REQUIRED_PHOTOS | {'damage', 'engine', 'equipment', 'other'}" in SERVER
    assert 'MAX_PHOTOS = 24' in SERVER and 'other' not in SERVER.split('REQUIRED_PHOTOS = ')[1].split('\n')[0]
