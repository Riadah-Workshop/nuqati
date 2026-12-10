"""Setting up the Apple Wallet card from the dashboard, for a Super Admin without a Mac.

* `GET    /api/v1/admin/wallet-card`               where the setup stands (never a key)
* `POST   /api/v1/admin/wallet-card/request`       the server makes a private key and returns the signing request to upload to Apple
* `PUT    /api/v1/admin/wallet-card/certificate`   Apple's certificate (.cer) comes back; the card is on when it fits the key
* `DELETE /api/v1/admin/wallet-card`               forget the key and the certificate (cards stop being made)

The private key is made here and never leaves the server: it is kept in `app_settings` sealed with NUQATI_AUTH_SECRET
(app/wallet_card_logic.py, seal). The Pass Type ID and the team are read from Apple's certificate itself, so nothing is typed.
A setup in the environment (NUQATI_WALLET_*) wins over this one. Super Admin only, every change audited.
"""
import base64
import binascii
import json
import os

import httpx
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import wallet_card_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user
from ..db import get_db
from ..models import AppSetting, User
from . import wallet_card as card


class CertificateIn(BaseModel):
    certificate_base64: str = Field(min_length=100, max_length=20000)
    # Apple's intermediate certificate; only when the server could not fetch it itself
    intermediate_base64: str = Field(default='', max_length=20000)


def _put(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def _file(text: str, name: str) -> bytes:
    try:
        return base64.b64decode(''.join(text.split()), validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, f'The {name} could not be read. Choose the file again.') from None


def _status(db: Session) -> dict:
    from_env = card._env_settings() is not None
    has_key = db.get(AppSetting, card.KEY_SETTING) is not None
    config_row = db.get(AppSetting, card.CONFIG_SETTING)
    facts, problem = None, ''
    if config_row is not None:
        try:
            config = json.loads(config_row.value)
            facts = {name: config.get(name) for name in ('pass_type_id', 'team_id', 'expires_on')}
            card.stored_settings(db)
        except rules.WalletConfigError as why:
            problem = str(why)
        except (TypeError, ValueError):
            problem = 'The stored wallet setup cannot be read. Upload the certificate again.'
    ready = from_env or (facts is not None and not problem)
    step = 'ready' if ready else ('certificate' if has_key else 'request')
    return {'ready': ready, 'source': 'environment' if from_env else ('dashboard' if ready else None), 'step': step,
            'has_request': has_key, 'certificate': facts, 'problem': problem}


@app.get('/api/v1/admin/wallet-card')
def wallet_card_status(db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    return _status(db)


@app.post('/api/v1/admin/wallet-card/request')
def wallet_card_request(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A new key and its signing request. An earlier key and certificate are replaced: a certificate fits one request only."""
    allow(user, 'super_admin')
    key_pem, request_pem = rules.new_request()
    try:
        sealed = rules.seal(os.environ.get('NUQATI_AUTH_SECRET', ''), key_pem)
    except rules.WalletConfigError as why:
        raise HTTPException(500, str(why)) from None
    _put(db, card.KEY_SETTING, sealed)
    old = db.get(AppSetting, card.CONFIG_SETTING)
    if old is not None:
        db.delete(old)
    audit(db, 'wallet_card.request_create', actor=user, target_type='wallet_card', target_id='global')
    db.commit()
    card.forget_stored_settings()
    return {'filename': rules.REQUEST_FILE, 'request_pem': request_pem.decode('ascii'), **_status(db)}


def _fetch_intermediate(certificate):
    """Apple's intermediate certificate that issued this one, fetched from Apple; None when it cannot be had."""
    for url in rules.WWDR_URLS:
        try:
            reply = httpx.get(url, timeout=8.0, follow_redirects=True)
            if reply.status_code != 200 or len(reply.content) > 20000:
                continue
            candidate = rules.read_certificate(reply.content)
        except (httpx.HTTPError, rules.WalletConfigError):
            continue
        if rules.issued_by(certificate, candidate):
            return candidate
    return None


@app.put('/api/v1/admin/wallet-card/certificate')
def wallet_card_certificate(payload: CertificateIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    key_row = db.get(AppSetting, card.KEY_SETTING)
    if key_row is None:
        raise HTTPException(409, 'Create the signing request first, then upload the certificate Apple makes from it')
    try:
        key_pem = rules.unseal(os.environ.get('NUQATI_AUTH_SECRET', ''), key_row.value)
        certificate = rules.read_certificate(_file(payload.certificate_base64, 'certificate'))
        facts = rules.certificate_facts(certificate)
        if not rules.belongs_to(certificate, key_pem):
            raise rules.WalletConfigError('This certificate was not made from the last signing request created here. In Apple\'s page '
                                          'create the certificate with that request file, or create a new request and start again.')
        if payload.intermediate_base64.strip():
            intermediate = rules.read_certificate(_file(payload.intermediate_base64, 'intermediate certificate'))
            if not rules.issued_by(certificate, intermediate):
                raise rules.WalletConfigError('That intermediate certificate did not issue this Pass Type ID certificate. Use Apple\'s '
                                              '"Worldwide Developer Relations" certificate named as its issuer.')
        else:
            intermediate = _fetch_intermediate(certificate)
            if intermediate is None:
                raise HTTPException(424, 'The server could not fetch Apple\'s intermediate certificate. Download "Worldwide Developer '
                                         'Relations - G4" (.cer) from apple.com/certificateauthority and upload it with the certificate.')
        config = rules.stored_config(certificate, intermediate)
    except rules.WalletConfigError as why:
        raise HTTPException(422, str(why)) from None
    _put(db, card.CONFIG_SETTING, json.dumps(config))
    audit(db, 'wallet_card.certificate_save', actor=user, target_type='wallet_card', target_id='global',
          detail={'pass_type_id': facts['pass_type_id'], 'expires_on': facts['expires_on']})
    db.commit()
    card.forget_stored_settings()
    return _status(db)


@app.delete('/api/v1/admin/wallet-card')
def wallet_card_forget(db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    removed = False
    for key in (card.KEY_SETTING, card.CONFIG_SETTING):
        row = db.get(AppSetting, key)
        if row is not None:
            db.delete(row)
            removed = True
    if removed:
        audit(db, 'wallet_card.setup_delete', actor=user, target_type='wallet_card', target_id='global')
    db.commit()
    card.forget_stored_settings()
    return _status(db)
