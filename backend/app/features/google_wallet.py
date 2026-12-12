"""The driver's card in Google Wallet (Android), and its setup on the dashboard.

* `GET /api/v1/mobile/wallet/google-card`        the link that saves the driver's own card: `{save_url, refreshed}`. `language=ar`
                                                 for Arabic. 503 until the setup is done.
* `GET /api/v1/public/wallet/logo.png`           the card's logo; Google fetches it, so it needs no sign-in (a drawn icon, no data)
* `GET /api/v1/admin/wallet-card/google`         where the setup stands (never a key)
* `PUT /api/v1/admin/wallet-card/google`         the Issuer ID and the service account's key file; kept sealed with the server's secret
* `DELETE /api/v1/admin/wallet-card/google`      forget them (cards stop being made)
* `GET /api/v1/mobile/me` carries `google_wallet_card`: whether this server can make the card, so the app shows the button only then.

A card that is already in the driver's wallet is refreshed when he presses the button again: after the link has been returned,
the server sends the new numbers to Google (short calls, 4 s each at most). If Google cannot be reached the card in his wallet
keeps its old numbers until the next press. The card's content is the Apple card's (wallet_card.py, card_content). Rules: app/google_wallet_logic.py.
"""
import json
import logging
import os
import time

import httpx
from fastapi import BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import google_wallet_logic as rules
from .. import wallet_card_logic as apple
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user
from ..db import get_db
from ..models import AppSetting, User
from ..rate_limits import limit
from .shared import own_driver
from .wallet_card import card_content

log = logging.getLogger('nuqati.wallet')
KEY_SETTING = 'google_wallet:key'          # the service account's key file, sealed with the server's secret
CONFIG_SETTING = 'google_wallet:config'    # the Issuer ID and the service account's email; nothing secret
STORED_TTL_SECONDS = 60
_stored = (0.0, None)
_logo = None


def stored_settings(db: Session):
    key_row, config_row = db.get(AppSetting, KEY_SETTING), db.get(AppSetting, CONFIG_SETTING)
    if key_row is None or config_row is None:
        return None
    try:
        config = json.loads(config_row.value)
        key_file = json.loads(apple.unseal(os.environ.get('NUQATI_AUTH_SECRET', ''), key_row.value))
    except apple.WalletConfigError:
        raise rules.GoogleWalletConfigError('The stored key cannot be opened (the server secret changed). Upload the key file again.') from None
    except (TypeError, ValueError):
        raise rules.GoogleWalletConfigError('The stored Google Wallet setup cannot be read. Upload the key file again.') from None
    return rules.settings_from_stored(config, key_file)


def forget_stored_settings() -> None:
    global _stored
    _stored = (0.0, None)


def google_wallet_settings(db: Session):
    """What cards are signed with, or None. Every worker follows a change made on the dashboard within a minute."""
    global _stored
    read_at, settings = _stored
    if read_at and time.monotonic() - read_at < STORED_TTL_SECONDS:
        return settings
    try:
        settings = stored_settings(db)
    except rules.GoogleWalletConfigError as problem:
        log.error('GOOGLE_WALLET_NOT_AVAILABLE %s', problem)
        settings = None
    _stored = (time.monotonic(), settings)
    return settings


def google_wallet_available(db: Session) -> bool:
    return google_wallet_settings(db) is not None


def refresh_saved_card(settings, wallet_class: dict, wallet_object: dict, transport=None) -> bool:
    """Send the new numbers to Google for a card that may already be in the driver's wallet. True when Google took them.
    A card never saved (404) is not an error: the link creates it. Nothing here is allowed to stop the driver getting his link."""
    try:
        with httpx.Client(timeout=4.0, transport=transport) as client:
            token = client.post(rules.TOKEN_URL, data=rules.token_request(settings, int(time.time())))
            if token.status_code != 200:
                log.warning('GOOGLE_WALLET_TOKEN_REFUSED status=%s', token.status_code)
                return False
            headers = {'Authorization': 'Bearer ' + str(token.json().get('access_token') or '')}
            layout = client.put(f"{rules.API}/genericClass/{wallet_class['id']}", json=wallet_class, headers=headers)
            if layout.status_code == 404:
                client.post(f'{rules.API}/genericClass', json=wallet_class, headers=headers)
            saved = client.put(f"{rules.API}/genericObject/{wallet_object['id']}", json=wallet_object, headers=headers)
            if saved.status_code not in (200, 404):
                log.warning('GOOGLE_WALLET_REFRESH_REFUSED status=%s', saved.status_code)
            return saved.status_code == 200
    except (httpx.HTTPError, ValueError):
        log.warning('GOOGLE_WALLET_NOT_REACHED')
        return False


@app.get('/api/v1/mobile/wallet/google-card', dependencies=[Depends(limit('report'))])
def mobile_google_wallet_card(background: BackgroundTasks, language: str = Query('en', max_length=5), db: Session = Depends(get_db),
                              user: User = Depends(current_user)):
    driver = own_driver(db, user)
    settings = google_wallet_settings(db)
    if settings is None:
        raise HTTPException(503, 'The Google Wallet card is not set up on this server yet')
    card = card_content(db, user, driver)
    origin = os.environ.get('NUQATI_PUBLIC_ORIGIN', '')
    try:
        wallet_object = rules.pass_object(settings, card, language, origin)
        url = rules.save_url(settings, card, language, origin, int(time.time()))
    except Exception:
        log.exception('GOOGLE_WALLET_CARD_BUILD_FAILED driver=%s', driver.id)
        raise HTTPException(500, 'The wallet card could not be made') from None
    # the saved card is refreshed at Google after the answer has gone: the driver never waits for Google
    background.add_task(refresh_saved_card, settings, rules.pass_class(settings), wallet_object)
    return Response(content=json.dumps({'save_url': url, 'refresh': 'queued'}), media_type='application/json', headers={'Cache-Control': 'no-store'})


@app.get('/api/v1/public/wallet/logo.png')
def wallet_card_logo():
    """The logo on the Google card: the drawn green ring. The same for everyone and says nothing, so anyone may fetch it."""
    global _logo
    if _logo is None:
        _logo = apple.icon_png(660)
    return Response(content=_logo, media_type='image/png', headers={'Cache-Control': 'public, max-age=86400'})


# ---- setup (Super Admin) ----------------------------------------------------------------------------------------------------

class GoogleSetupIn(BaseModel):
    issuer_id: str = Field(min_length=6, max_length=40)
    key_file: str = Field(min_length=100, max_length=20000)      # the text of the service account's .json key file


def _put(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def _status(db: Session) -> dict:
    config_row = db.get(AppSetting, CONFIG_SETTING)
    facts, problem = None, ''
    if config_row is not None:
        try:
            config = json.loads(config_row.value)
            facts = {'issuer_id': config.get('issuer_id'), 'client_email': config.get('client_email')}
            if stored_settings(db) is None:
                problem = 'The key is missing. Upload the key file again.'
        except rules.GoogleWalletConfigError as why:
            problem = str(why)
        except (TypeError, ValueError):
            problem = 'The stored Google Wallet setup cannot be read. Upload the key file again.'
    origin = os.environ.get('NUQATI_PUBLIC_ORIGIN', '')
    return {'ready': facts is not None and not problem, 'setup': facts, 'problem': problem, 'logo': origin.startswith('https://')}


@app.get('/api/v1/admin/wallet-card/google')
def google_wallet_status(db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    return _status(db)


@app.put('/api/v1/admin/wallet-card/google')
def google_wallet_save(payload: GoogleSetupIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    secret = os.environ.get('NUQATI_AUTH_SECRET', '')
    if len(secret) < 32:
        raise HTTPException(503, 'The server secret is not set, so a key cannot be kept safely')
    try:
        issuer_id = rules.clean_issuer_id(payload.issuer_id)
        key_file = rules.read_key_file(payload.key_file)
    except rules.GoogleWalletConfigError as why:
        raise HTTPException(422, str(why)) from None
    _put(db, KEY_SETTING, apple.seal(secret, json.dumps(key_file).encode('utf-8')))
    _put(db, CONFIG_SETTING, json.dumps({'issuer_id': issuer_id, 'client_email': key_file['client_email']}, sort_keys=True))
    audit(db, 'wallet_card.google_setup_save', actor=user, target_type='wallet_card', target_id='google', detail={'issuer_id': issuer_id})
    db.commit()
    forget_stored_settings()
    return _status(db)


@app.delete('/api/v1/admin/wallet-card/google')
def google_wallet_forget(db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    removed = False
    for key in (KEY_SETTING, CONFIG_SETTING):
        row = db.get(AppSetting, key)
        if row is not None:
            db.delete(row)
            removed = True
    if removed:
        audit(db, 'wallet_card.google_setup_delete', actor=user, target_type='wallet_card', target_id='google')
    db.commit()
    forget_stored_settings()
    return _status(db)
