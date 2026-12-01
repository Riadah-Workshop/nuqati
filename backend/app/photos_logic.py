"""Driver photos and vehicle photos: what a picture must be to be kept. No database, no web framework: plain functions.

The dashboard makes a photo smaller before it is sent (a phone photo is several MB), so what arrives here is normally 50 to 300 KB. The
server still checks everything itself, because it never trusts the browser:

    - the type is JPEG or PNG and the bytes really are one (the first bytes, the last bytes and a readable size in pixels),
    - at most 600 KB, and at most 4096 pixels on a side (a tiny file can describe a gigantic picture that would freeze a browser),
    - at least 32 pixels on a side, so a one-pixel file is not a photo.

The picture is never decoded or changed here; it is served back exactly as it was stored, with its type fixed and no sniffing.
"""
import base64
import binascii
import hashlib
import struct
from dataclasses import dataclass

MIME_TYPES = ('image/jpeg', 'image/png')
MAX_PHOTO_BYTES = 600_000
MAX_SIDE_PIXELS = 4096
MIN_SIDE_PIXELS = 32
# base64 is 4 characters for every 3 bytes; the request model refuses anything longer before it is even decoded.
MAX_BASE64_CHARS = (MAX_PHOTO_BYTES // 3 + 1) * 4
EXTENSION = {'image/jpeg': 'jpg', 'image/png': 'png'}

_PNG_START = b'\x89PNG\r\n\x1a\n'
_PNG_END = b'IEND\xaeB`\x82'
# JPEG start-of-frame markers carry the size; C4 (huffman tables), C8 (reserved) and CC (arithmetic conditioning) do not.
_JPEG_FRAMES = frozenset(set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC})


class PhotoError(ValueError):
    """A picture the rules refuse; the message is safe to show to the person."""


@dataclass(frozen=True)
class Photo:
    mime_type: str
    data: bytes
    width: int
    height: int
    sha256: str

    @property
    def size(self) -> int:
        return len(self.data)


def _png_size(data: bytes):
    # the first chunk of every PNG is IHDR: 4 bytes length (13), the letters IHDR, then width and height as 4-byte numbers
    if len(data) < 33 or data[8:16] != b'\x00\x00\x00\rIHDR':
        return None
    return struct.unpack('>II', data[16:24])


def _jpeg_size(data: bytes):
    """(width, height) from the first start-of-frame segment, or None when the file is not a readable JPEG."""
    position, end = 2, len(data)
    while position + 4 <= end:
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker == 0xFF:            # padding byte before a marker
            position += 1
            continue
        if marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:   # markers that have no length
            position += 2
            continue
        if marker == 0xD9 or marker == 0xDA:                   # end of image / start of scan: no frame header before the data
            return None
        length = struct.unpack('>H', data[position + 2:position + 4])[0]
        if length < 2:
            return None
        if marker in _JPEG_FRAMES:
            if position + 9 > end:
                return None
            height, width = struct.unpack('>HH', data[position + 5:position + 9])
            return width, height
        position += 2 + length
    return None


def image_size(mime_type: str, data: bytes):
    """(width, height) of a JPEG or PNG, or None when the bytes are not one."""
    if mime_type == 'image/jpeg':
        if not (data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9')):
            return None
        return _jpeg_size(data)
    if mime_type == 'image/png':
        if not (data.startswith(_PNG_START) and data.endswith(_PNG_END)):
            return None
        return _png_size(data)
    return None


def decode_photo(mime_type: str, data_base64: str) -> Photo:
    if mime_type not in MIME_TYPES:
        raise PhotoError('The photo must be a JPEG or PNG picture')
    if not isinstance(data_base64, str) or len(data_base64) > MAX_BASE64_CHARS:
        raise PhotoError('The photo must be under 600 KB; choose a smaller picture')
    try:
        data = base64.b64decode(data_base64, validate=True)
    except (ValueError, binascii.Error):
        raise PhotoError('The photo could not be read') from None
    if not 0 < len(data) <= MAX_PHOTO_BYTES:
        raise PhotoError('The photo must be under 600 KB; choose a smaller picture')
    size = image_size(mime_type, data)
    if size is None:
        raise PhotoError(f'The file does not look like a {mime_type.split("/")[1].upper()} picture')
    width, height = size
    if min(width, height) < MIN_SIDE_PIXELS:
        raise PhotoError(f'The picture is too small; each side must be at least {MIN_SIDE_PIXELS} pixels')
    if max(width, height) > MAX_SIDE_PIXELS:
        raise PhotoError(f'The picture is too large; each side must be at most {MAX_SIDE_PIXELS} pixels')
    return Photo(mime_type, data, width, height, hashlib.sha256(data).hexdigest())
