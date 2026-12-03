"""Handover photos and invoice pictures are stored smaller (app/image_shrink.py): upright, limited in size, no metadata, and
never refused or damaged by the shrinking itself. The handover intake is also checked in test_vehicle_handover.py."""
import base64
import io
import random

import pytest
from PIL import Image

from app import image_shrink as shrink_module
from app.image_shrink import shrink
from app.service_records_logic import decode_attachment


def noisy(width, height, seed=3):
    rng = random.Random(seed)
    image = Image.new('RGB', (width, height))
    image.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256)) if (i // width) % 7 else (90, 120, 160)
                   for i in range(width * height)])
    return image


def jpeg(image, quality=92, exif=None):
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=quality, **({'exif': exif.tobytes()} if exif is not None else {}))
    return out.getvalue()


def smooth(width, height):
    """A picture that compresses like a photograph: gradients and shapes, a little noise."""
    image = Image.linear_gradient('L').resize((width, height)).convert('RGB')
    rng = random.Random(5)
    for _ in range(40):
        x, y = rng.randrange(width), rng.randrange(height)
        image.paste((rng.randrange(256), rng.randrange(256), rng.randrange(256)), (x, y, min(width, x + 120), min(height, y + 60)))
    return image


def opened(data):
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def test_a_full_size_camera_photo_becomes_small():
    raw = jpeg(noisy(2400, 1800), quality=95)
    out = shrink(raw, 'image/jpeg', max_side=1280, quality=60)
    assert out.changed and out.mime_type == 'image/jpeg'
    assert max(opened(out.data).size) == 1280 and len(out.data) < len(raw) / 3


def test_the_camera_orientation_is_applied_and_every_piece_of_metadata_removed():
    exif = Image.Exif()
    exif[0x0112] = 6                              # "rotate 90°": the phone was held upright
    exif[0x010F] = 'PhoneMaker'
    exif[0x8825] = {2: (24.0, 42.0, 51.0)}        # a GPS position
    raw = jpeg(noisy(400, 300), exif=exif)
    out = shrink(raw, 'image/jpeg', max_side=1280, quality=60)
    picture = opened(out.data)
    assert picture.size == (300, 400), 'stored upright'
    assert not picture.getexif() and 'exif' not in picture.info, 'no camera model, no GPS position'


def test_a_picture_that_is_already_small_and_clean_is_kept_as_it_came():
    raw = jpeg(noisy(640, 480), quality=40)        # re-encoding it at quality 60 would only make it larger
    out = shrink(raw, 'image/jpeg', max_side=1280, quality=60)
    assert not out.changed and out.data == raw


def test_a_transparent_png_becomes_a_jpeg_on_white():
    image = Image.new('RGBA', (1800, 900), (0, 0, 0, 0))
    image.paste(noisy(900, 900).convert('RGBA'), (0, 0))
    raw = io.BytesIO(); image.save(raw, 'PNG')
    out = shrink(raw.getvalue(), 'image/png', max_side=1600, quality=62)
    assert out.mime_type == 'image/jpeg' and opened(out.data).size == (1600, 800)
    assert opened(out.data).convert('RGB').getpixel((1500, 400))[0] > 240, 'the transparent half is white, not black'


def test_unreadable_pictures_and_pdfs_are_kept_as_they_came():
    broken = b'\xff\xd8\xff' + b'not really a jpeg' + b'\xff\xd9'
    assert shrink(broken, 'image/jpeg', max_side=1280, quality=60).data == broken
    pdf = b'%PDF-1.4 something %%EOF'
    assert shrink(pdf, 'application/pdf', max_side=1280, quality=60).data == pdf


def test_a_picture_claiming_a_gigantic_size_is_not_decoded(monkeypatch):
    raw = jpeg(noisy(300, 200))
    monkeypatch.setattr(shrink_module, 'MAX_PIXELS', 300 * 200 - 1)
    assert shrink(raw, 'image/jpeg', max_side=100, quality=60).data == raw


@pytest.mark.parametrize('settings', [(shrink_module.HANDOVER_MAX_SIDE, shrink_module.HANDOVER_QUALITY),
                                      (shrink_module.DOCUMENT_MAX_SIDE, shrink_module.DOCUMENT_QUALITY)])
def test_the_chosen_settings_stay_light(settings):
    side, quality = settings
    assert 1000 <= side <= 1600 and 50 <= quality <= 70


def test_an_invoice_picture_is_stored_smaller_and_its_checksum_matches_what_is_stored():
    raw = jpeg(smooth(2400, 1400), quality=97)           # under the 950 KB limit, larger than it needs to be
    assert len(raw) <= 950_000
    stored = decode_attachment('invoice', 'image/jpeg', base64.b64encode(raw).decode())
    assert stored.size < len(raw) and max(opened(stored.data).size) == 1600
    import hashlib
    assert stored.sha256 == hashlib.sha256(stored.data).hexdigest()


def test_an_invoice_png_screenshot_is_stored_as_the_lighter_jpeg():
    image = noisy(1200, 800)
    raw = io.BytesIO(); image.save(raw, 'PNG')
    if len(raw.getvalue()) > 950_000:
        image = noisy(700, 500); raw = io.BytesIO(); image.save(raw, 'PNG')
    stored = decode_attachment('invoice', 'image/png', base64.b64encode(raw.getvalue()).decode())
    assert stored.mime_type == 'image/jpeg' and stored.size < len(raw.getvalue())


def test_a_pdf_invoice_is_untouched():
    pdf = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF'
    stored = decode_attachment('invoice', 'application/pdf', base64.b64encode(pdf).decode())
    assert stored.data == pdf and stored.mime_type == 'application/pdf'
