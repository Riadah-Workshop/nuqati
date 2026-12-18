"""Scan a document to fill its number and expiry day (the owner, 18 December 2026; rules: app/document_scan_logic.py).

* `POST /api/v1/mobile/documents/{kind}/read`   the driver's photo of his licence, Iqama / ID or the vehicle's registration: the
  number and the expiry day read from it. Nothing is stored here: the app shows what was read, the driver checks it and saves
  the document as before (PUT /api/v1/mobile/documents/{kind}, with the photo, the day and the number).

The text is read on the server with Tesseract (Arabic and English; installed in the API image), so the reading can be improved
without a new app release. When Tesseract is missing or cannot read the photo, the answer is empty and the driver types the values.
"""
from __future__ import annotations

import io
import logging
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import document_scan_logic as scan
from .. import fleet_documents_logic as rules
from ..api_app import app
from ..auth import current_user
from ..db import get_db
from ..models import User
from ..rate_limits import limit
from ..service_records_logic import RecordError, decode_attachment
from .shared import own_driver

log = logging.getLogger(__name__)
TIMEOUT_SECONDS = 25


class ReadIn(BaseModel):
    mime_type: str = Field(max_length=24)
    data_base64: str = Field(max_length=1_300_000)


def _prepared(data: bytes) -> bytes:
    """A grey, large enough, upright copy of the photo: what Tesseract reads best."""
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(data)) as raw:
        image = ImageOps.exif_transpose(raw).convert('L')
        if image.width < 1600:
            scale = 1600 / image.width
            image = image.resize((1600, int(image.height * scale)))
        out = io.BytesIO()
        image.save(out, format='PNG')
        return out.getvalue()


def read_text(data: bytes) -> str:
    binary = shutil.which('tesseract')
    if not binary:
        return ''
    with tempfile.NamedTemporaryFile(suffix='.png') as handle:
        handle.write(_prepared(data))
        handle.flush()
        texts = []
        for mode in ('6', '11'):          # a block of text, then scattered text: cards are laid out both ways
            try:
                done = subprocess.run([binary, handle.name, '-', '-l', 'ara+eng', '--psm', mode], capture_output=True, text=True,
                                      timeout=TIMEOUT_SECONDS)
                texts.append(done.stdout)
            except (subprocess.TimeoutExpired, OSError) as error:
                log.warning('document scan: tesseract failed: %s', type(error).__name__)
        return '\n'.join(texts)


@app.post('/api/v1/mobile/documents/{kind}/read', dependencies=[Depends(limit('service_upload'))])
def driver_read_document(kind: str, payload: ReadIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    own_driver(db, user)
    if kind not in scan.KINDS:
        raise HTTPException(404, 'This document cannot be scanned')
    try:
        photo = decode_attachment('invoice', payload.mime_type, payload.data_base64)
    except RecordError as error:
        raise HTTPException(422, str(error))
    if photo.mime_type == 'application/pdf':
        raise HTTPException(422, 'Take a photo of the card')
    today = rules.riyadh_day(datetime.now(timezone.utc))
    try:
        text_ = read_text(photo.data)
    except Exception as error:  # a broken picture must not become a server error: the driver types the values
        log.warning('document scan: could not read the picture: %s', type(error).__name__)
        text_ = ''
    found = scan.read(text_, kind, today)
    return {**found, 'read': bool(text_.strip())}
