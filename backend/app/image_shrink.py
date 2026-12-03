"""Make a photo smaller before it is stored: handover photos and invoice or warranty pictures.

The phones already take smaller pictures, but whatever arrives (an older app, the dashboard, a PNG screenshot of an invoice) is
re-encoded here so every stored picture is light, whoever sent it:

    - turned upright (the camera's orientation flag is applied, then dropped),
    - at most `max_side` pixels on its longer side,
    - JPEG at `quality`, progressive, with no metadata (no camera model, no GPS position, no thumbnail),
    - a PNG becomes a JPEG (transparency on white) when that is smaller.

The smaller of the two is kept: a picture that is already small and carries no metadata is stored as it came. A picture this
module cannot read is stored as it came too: the callers have already checked its type and size, and refusing it here would only
make a driver retake photos for a server-side detail. PDFs are never touched.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps

# Handover: eight to twenty photos of the car per inspection; damage must stay visible, fine detail is not needed.
HANDOVER_MAX_SIDE, HANDOVER_QUALITY = 1280, 60
# Invoices and warranty cards: the text must stay readable, so a little larger and sharper than a car photo.
DOCUMENT_MAX_SIDE, DOCUMENT_QUALITY = 1600, 62
# Nothing a phone camera makes is bigger than this; a larger picture is not decoded at all (a tiny file can claim a huge size).
MAX_PIXELS = 50_000_000


@dataclass(frozen=True)
class Shrunk:
    mime_type: str
    data: bytes
    changed: bool


def shrink(data: bytes, mime_type: str, *, max_side: int, quality: int) -> Shrunk:
    if mime_type not in ('image/jpeg', 'image/png'):
        return Shrunk(mime_type, data, False)
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > MAX_PIXELS:
                return Shrunk(mime_type, data, False)
            if image.format == 'JPEG':
                image.draft('RGB', (max_side, max_side))       # decode at a reduced size straight away: faster, less memory
            has_metadata = bool(image.info.get('exif') or image.info.get('icc_profile') or image.info.get('xmp')
                                or image.getexif())
            picture = ImageOps.exif_transpose(image)
            if picture.mode in ('RGBA', 'LA') or (picture.mode == 'P' and 'transparency' in picture.info):
                rgba = picture.convert('RGBA')
                flat = Image.new('RGB', rgba.size, (255, 255, 255))
                flat.paste(rgba, mask=rgba.getchannel('A'))
                picture = flat
            elif picture.mode != 'RGB':
                picture = picture.convert('RGB')
            picture.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            picture.save(out, 'JPEG', quality=quality, optimize=True, progressive=True)
            smaller = out.getvalue()
    except Exception:  # noqa: BLE001 - any unreadable picture is kept as it came, see the module note
        return Shrunk(mime_type, data, False)
    if len(smaller) < len(data) or has_metadata:
        return Shrunk('image/jpeg', smaller, True)
    return Shrunk(mime_type, data, False)
