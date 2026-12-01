"""The rules of a driver or vehicle photo (backend/app/photos_logic.py): which bytes are a picture, how big it may be, and what the
person is told when it is refused. No database and no web framework: real pictures are made with PIL and checked against PIL's own
answer for their size. How the photos are stored and who may see them is tested in test_photos_postgres.py.
"""
import base64
import hashlib
import io
import os
import struct
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import photos_logic as rules  # noqa: E402
from app.photos_logic import PhotoError, decode_photo, image_size  # noqa: E402


def picture(size=(640, 480), fmt='JPEG', **options) -> bytes:
    """A picture with some texture (a flat colour would compress to almost nothing)."""
    width, height = size
    noise = os.urandom(width * height * 3) if width * height <= 250_000 else bytes(range(256)) * ((width * height * 3) // 256 + 1)
    image = Image.frombytes('RGB', size, noise[: width * height * 3])
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **options)
    return buffer.getvalue()


def encode(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_the_limits_are_the_documented_ones():
    assert rules.MAX_PHOTO_BYTES == 600_000
    assert (rules.MIN_SIDE_PIXELS, rules.MAX_SIDE_PIXELS) == (32, 4096)
    assert rules.MIME_TYPES == ('image/jpeg', 'image/png')
    # the longest text the API accepts is exactly what 600 000 bytes need, so a request model can refuse early without being too strict
    assert rules.MAX_BASE64_CHARS >= len(encode(b'x' * rules.MAX_PHOTO_BYTES))
    assert rules.MAX_BASE64_CHARS < len(encode(b'x' * rules.MAX_PHOTO_BYTES)) + 8


@pytest.mark.parametrize('size', [(32, 32), (640, 480), (300, 900), (1280, 960), (4096, 40)])
def test_the_size_of_a_real_jpeg_is_read_like_PIL_reads_it(size):
    data = picture(size) if size[0] * size[1] <= 1_300_000 else picture(size, quality=20)
    assert image_size('image/jpeg', data) == size == Image.open(io.BytesIO(data)).size


def test_a_progressive_jpeg_and_one_with_a_gray_or_cmyk_frame_are_read():
    assert image_size('image/jpeg', picture((320, 200), progressive=True)) == (320, 200)
    gray = io.BytesIO()
    Image.frombytes('L', (120, 90), os.urandom(120 * 90)).save(gray, format='JPEG')
    assert image_size('image/jpeg', gray.getvalue()) == (120, 90)
    cmyk = io.BytesIO()
    Image.frombytes('CMYK', (64, 48), os.urandom(64 * 48 * 4)).save(cmyk, format='JPEG')
    assert image_size('image/jpeg', cmyk.getvalue()) == (64, 48)


def test_a_jpeg_with_a_thumbnail_inside_its_exif_block_gives_the_size_of_the_photo_not_of_the_thumbnail():
    main, thumb = picture((800, 600)), picture((40, 30))
    exif = b'Exif\x00\x00' + thumb
    segment = b'\xff\xe1' + struct.pack('>H', len(exif) + 2) + exif
    data = main[:2] + segment + main[2:]
    assert image_size('image/jpeg', data) == (800, 600)
    assert Image.open(io.BytesIO(data)).size == (800, 600)


@pytest.mark.parametrize('size', [(32, 32), (500, 375), (2048, 64)])
def test_the_size_of_a_real_png_is_read(size):
    data = picture(size, fmt='PNG', compress_level=9) if size[0] * size[1] < 200_000 else picture(size, fmt='PNG')
    assert image_size('image/png', data) == size


def test_a_picture_of_the_wrong_kind_or_a_damaged_one_has_no_size():
    jpeg, png = picture((100, 100)), picture((100, 100), fmt='PNG')
    assert image_size('image/png', jpeg) is None and image_size('image/jpeg', png) is None, 'bytes of one type declared as the other'
    assert image_size('image/gif', jpeg) is None and image_size('application/pdf', b'%PDF-1.7 %%EOF') is None
    assert image_size('image/jpeg', jpeg[:-2]) is None, 'a JPEG cut short has no end marker'
    # only the header is read, not every pixel: a picture damaged in the middle is stored as sent and the browser shows what it can
    assert image_size('image/jpeg', jpeg[: len(jpeg) // 2] + b'\xff\xd9') == (100, 100)
    assert image_size('image/png', png[:-5]) is None, 'a PNG cut short has no IEND'
    assert image_size('image/png', b'\x89PNG\r\n\x1a\n' + b'junk' * 10 + rules._PNG_END) is None, 'no IHDR chunk'
    assert image_size('image/jpeg', b'\xff\xd8\xff\xd9') is None, 'no frame header'
    assert image_size('image/jpeg', b'\xff\xd8\xff\xe0\x00\x01' + b'\x00' * 20 + b'\xff\xd9') is None, 'a segment shorter than its own length field'
    assert image_size('image/jpeg', b'') is None and image_size('image/png', b'') is None
    assert image_size('image/jpeg', b'\xff\xd8\xff\xc0\x00\x11\x08\x01') is None, 'a frame header cut off'


def test_a_good_photo_is_accepted_and_nothing_is_changed():
    data = picture((640, 480))
    photo = decode_photo('image/jpeg', encode(data))
    assert (photo.mime_type, photo.width, photo.height, photo.size) == ('image/jpeg', 640, 480, len(data))
    assert photo.data == data and photo.sha256 == hashlib.sha256(data).hexdigest()
    png = picture((200, 100), fmt='PNG')
    assert decode_photo('image/png', encode(png)).data == png


def test_every_refusal_says_what_to_do():
    good = picture((200, 200))
    cases = [
        (('image/gif', encode(good)), 'JPEG or PNG'),
        (('application/pdf', encode(good)), 'JPEG or PNG'),
        (('', encode(good)), 'JPEG or PNG'),
        (('image/jpeg', '!!! not base64 !!!'), 'could not be read'),
        (('image/jpeg', encode(good)[:-1]), 'could not be read'),
        (('image/jpeg', ''), '600 KB'),
        (('image/jpeg', 'A' * (rules.MAX_BASE64_CHARS + 4)), '600 KB'),
        (('image/png', encode(good)), 'does not look like a PNG'),
        (('image/jpeg', encode(picture((200, 200), fmt='PNG'))), 'does not look like a JPEG'),
        (('image/jpeg', encode(b'GIF89a' + b'\x00' * 50)), 'does not look like a JPEG'),
    ]
    for (mime, text), words in cases:
        with pytest.raises(PhotoError, match=words):
            decode_photo(mime, text)


def test_a_file_just_over_the_size_limit_is_refused_and_just_under_is_accepted():
    # a valid JPEG made as big as wanted by padding a comment segment (COM) in front of the picture
    base = picture((64, 64))

    def padded(total: int) -> bytes:
        missing, comments = total - len(base), b''
        while missing > 0:
            body = min(missing - 4, 65_533)          # a COM segment is 4 bytes of framing and at most 65 533 bytes of text
            if 0 < missing - (body + 4) < 4:         # never leave a rest too small to be a segment of its own
                body -= 4
            comments += b'\xff\xfe' + struct.pack('>H', body + 2) + b'\x00' * body
            missing -= body + 4
        assert missing == 0
        return base[:2] + comments + base[2:]
    assert body_ok(padded(rules.MAX_PHOTO_BYTES - 1))
    assert body_ok(padded(rules.MAX_PHOTO_BYTES))
    with pytest.raises(PhotoError, match='600 KB'):
        decode_photo('image/jpeg', encode(padded(rules.MAX_PHOTO_BYTES) + b'\x00' * 3))  # three more bytes, still valid base64


def body_ok(data: bytes) -> bool:
    return len(data) <= rules.MAX_PHOTO_BYTES and decode_photo('image/jpeg', encode(data)).size == len(data)


def test_a_picture_that_is_too_small_or_describes_a_huge_canvas_is_refused():
    with pytest.raises(PhotoError, match='at least 32 pixels'):
        decode_photo('image/jpeg', encode(picture((31, 200))))
    with pytest.raises(PhotoError, match='at least 32 pixels'):
        decode_photo('image/png', encode(picture((200, 8), fmt='PNG')))
    # a few hundred bytes that say "20 000 x 20 000": made from a real PNG by changing the size in its header (the CRC is not needed here)
    tiny = bytearray(picture((64, 64), fmt='PNG'))
    tiny[16:24] = struct.pack('>II', 20_000, 20_000)
    with pytest.raises(PhotoError, match='at most 4096 pixels'):
        decode_photo('image/png', encode(bytes(tiny)))
    assert decode_photo('image/png', encode(bytes(tiny[:16]) + struct.pack('>II', 4096, 4096) + bytes(tiny[24:]))).width == 4096
    huge_jpeg = bytearray(picture((64, 64)))
    at = huge_jpeg.index(b'\xff\xc0') if b'\xff\xc0' in huge_jpeg else huge_jpeg.index(b'\xff\xc2')
    huge_jpeg[at + 5:at + 9] = struct.pack('>HH', 9000, 9000)
    with pytest.raises(PhotoError, match='at most 4096 pixels'):
        decode_photo('image/jpeg', encode(bytes(huge_jpeg)))


def test_the_message_never_contains_what_was_sent():
    secret = 'secret-' + os.urandom(6).hex()
    for mime, text in (('image/jpeg', secret), ('image/gif', secret), ('image/jpeg', encode(secret.encode()))):
        with pytest.raises(PhotoError) as caught:
            decode_photo(mime, text)
        assert secret not in str(caught.value)


def test_the_module_needs_neither_a_database_nor_a_web_framework():
    source = Path(rules.__file__).read_text(encoding='utf-8')
    for forbidden in ('fastapi', 'sqlalchemy', 'pydantic', 'import os', 'open('):
        assert forbidden not in source, forbidden
