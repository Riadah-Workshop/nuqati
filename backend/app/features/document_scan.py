"""Scan a document: the driver's own card is checked and its expiry day saved (the owner, 18 December 2026; rules:
app/document_scan_logic.py and app/fleet_documents_logic.py).

* `POST /api/v1/mobile/documents/{kind}/read`   a photo of his licence, Iqama / ID or the vehicle's registration (taken now or chosen
  from his photos), or the text the iPhone read from it. The card must be his: his ID number on the licence and the Iqama (the name
  is not looked at), his vehicle's plate on the registration. Then its number and expiry day are saved. The photo is not kept,
  except of a card that shows no expiry day: a manager sets the day from it, and it is removed then.

He scans each document once: again only when it is about to expire or has expired, or when a manager asks him (409 otherwise).
The text is read on the server with Tesseract (Arabic and English; installed in the API image) when the phone did not read it.
"""
from __future__ import annotations

import io
import logging
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import document_scan_logic as scan
from .. import fleet_documents_logic as rules
from ..api_app import app
from ..auth import current_user
from ..db import get_db
from ..models import DriverMetadata, User
from ..rate_limits import limit
from ..service_records_logic import RecordError, decode_attachment
from .fleet_documents import LOCKED, _own, scan_allowed, store_scan

log = logging.getLogger(__name__)
TIMEOUT_SECONDS = 25
# Tesseract's most accurate model of the Arabic script (tessdata_best, script/Arabic; the API image downloads it, backend/Dockerfile).
# The packaged Arabic model misreads Arabic-Indic digits (١٤٤٩ as 1869 or VEEQ), which hid a Hijri expiry printed in them (the
# owner's registration, 18 December 2026); this one reads them.
BEST_DIR = os.environ.get('NUQATI_TESSDATA_BEST', '/opt/tessdata-best')


class ReadIn(BaseModel):
    # the photo (Android: read here), or the text the iPhone read itself (Apple's Vision, Arabic and English) without the photo
    mime_type: str | None = Field(default=None, max_length=24)
    data_base64: str | None = Field(default=None, max_length=1_300_000)
    text: str | None = Field(default=None, max_length=20_000)
    language: str | None = Field(default=None, max_length=4)

MESSAGES = {
    ('licence', 'other'): ('This licence is not yours: its ID number is not the one you sign in with.',
                           'هذه الرخصة ليست لك: رقم الهوية فيها ليس الرقم الذي تسجّل به الدخول.'),
    ('iqama', 'other'): ('This is not your Iqama / ID: its number is not the one you sign in with.',
                         'هذه ليست هويتك / إقامتك: رقمها ليس الرقم الذي تسجّل به الدخول.'),
    ('registration', 'other'): ("This registration is for another vehicle: its plate is not your vehicle's.",
                                'هذه الاستمارة لمركبة أخرى: لوحتها ليست لوحة مركبتك.'),
    'unchecked': ('Your ID number is not on your profile yet, so the card cannot be checked. Ask your manager to add it.',
                  'رقم هويتك غير مسجل في ملفك بعد، فلا يمكن التحقق من البطاقة. اطلب من مديرك إضافته.'),
    'unread': ('The card could not be read clearly. Take the photo again: the whole card, close, flat and without glare.',
               'تعذرت قراءة البطاقة بوضوح. التقط الصورة مرة أخرى: البطاقة كاملة، قريبة، مستوية وبلا انعكاس.'),
}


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
        runs = [['-l', 'ara+eng', '--psm', '6'], ['-l', 'ara+eng', '--psm', '11']]   # a block of text, then scattered text
        if os.path.isfile(os.path.join(BEST_DIR, 'script', 'Arabic.traineddata')):
            runs.append(['--tessdata-dir', BEST_DIR, '-l', 'script/Arabic', '--psm', '6'])   # Arabic-Indic digits: Hijri dates
        for run in runs:
            try:
                done = subprocess.run([binary, handle.name, '-', *run], capture_output=True, text=True, timeout=TIMEOUT_SECONDS)
                texts.append(done.stdout)
            except (subprocess.TimeoutExpired, OSError) as error:
                log.warning('document scan: tesseract failed: %s', type(error).__name__)
        return '\n'.join(texts)


@app.post('/api/v1/mobile/documents/{kind}/read', dependencies=[Depends(limit('service_upload'))])
def driver_read_document(kind: str, payload: ReadIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Checks a scanned card is his own and saves its number and expiry day. verdict 'ok' (saved: `saved` is the document),
    'other' (another person's ID / another vehicle's plate: not saved), 'unread' (take it again) or 'unchecked' (his profile has no
    ID number: not saved, his manager adds it first)."""
    if kind not in scan.KINDS:
        raise HTTPException(404, 'This document cannot be scanned')
    driver, vehicle = _own(db, user, kind)
    where = {'vehicle_id': vehicle.id} if vehicle else {'driver_id': driver.id}
    if not scan_allowed(db, company_id=driver.company_id, kind=kind, **where):
        raise HTTPException(409, LOCKED[1] if (payload.language or '') == 'ar' else LOCKED[0])
    photo = None
    if payload.data_base64:
        try:
            photo = decode_attachment('invoice', payload.mime_type or '', payload.data_base64)
        except RecordError as error:
            raise HTTPException(422, str(error))
        if photo.mime_type == 'application/pdf':
            raise HTTPException(422, 'Take a photo of the card')
    def server_read() -> str:
        try:
            return read_text(photo.data)
        except Exception as error:  # a broken picture must not become a server error: the driver takes it again
            log.warning('document scan: could not read the picture: %s', type(error).__name__)
            return ''

    today = rules.riyadh_day(datetime.now(timezone.utc))
    own_id = db.scalar(select(DriverMetadata.id_number).where(DriverMetadata.driver_id == driver.id)) or ''
    own_plate = (vehicle.plate_number or '') if vehicle else ''
    text_ = (payload.text or '').strip()
    if not text_ and photo is not None:
        text_ = server_read()
    found = scan.check(text_, kind, today, own_id=own_id, own_plate=own_plate)
    # the iPhone's own reading found no expiry (or could not tell the card): the photo it sent is read here too, and both are used
    if payload.text and photo is not None and (found['verdict'] == 'unread' or (found['verdict'] == 'ok' and not found['expires_on'])):
        more = server_read()
        if more.strip():
            text_ = text_ + '\n' + more
            found = scan.check(text_, kind, today, own_id=own_id, own_plate=own_plate)
    verdict = found['verdict']
    saved = None
    if verdict == 'ok':
        number = found.get('number')
        try:
            number = rules.clean_number(number) if number else None
        except rules.DocumentError:
            number = None
        try:
            day = rules.clean_expiry(found.get('expires_on'), today)
        except rules.DocumentError:   # a day that cannot be right: a manager sets it from the photo
            day = None
        saved = store_scan(db, company_id=driver.company_id, kind=kind, user=user, number=number, expires_on=day, photo=photo, **where)
    words = MESSAGES.get((kind, verdict)) or MESSAGES.get(verdict)
    return {**found, 'read': bool(text_), 'saved': saved, 'message': words[0] if words else '', 'message_ar': words[1] if words else ''}
