"""Push notifications for the iPhone driver app: the phones a driver has registered, the test button, and sending when a message is sent.

A phone registers the address Apple gave it (`push_devices`, migration 0011). When a manager sends a message
(announcements.create_announcement) the phones of the drivers who were addressed are told that there is a new message, in the language
the app had when it registered. The notification never carries the message: the driver opens the app and reads it there.

Nothing here can block or break sending a message: `notify_drivers` returns at once, sends from a background thread, and swallows every
error (it logs the class of the error, never a token, a key or a text). Nothing is sent until the server has the Apple key
(`NUQATI_APNS_*`, docs/OPERATIONS.md section 14); until then the routes below still work, and the test button says "not set up".
The rules (signing, texts, how Apple's answers are read) are in push_logic.py.
"""
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import push_logic
from ..api_app import app
from ..auth import current_user
from ..db import SessionLocal, get_db
from ..models import User
from ..rate_limits import limit
from .shared import own_driver

log = logging.getLogger('nuqati.push')

SENDERS = 2          # notifications of two messages are sent at the same time at most; the rest wait their turn
PER_MESSAGE = 8      # phones one message is sent to at the same time
FORGET_AFTER_DAYS = 180   # a phone whose app has not registered for this long is forgotten (the app registers at every start)

_lock = threading.Lock()
_state: dict = {}
_pool: ThreadPoolExecutor | None = None


def apns_client():
    """(client, problem). Both None: push is not set up. Only `problem`: it is set up wrongly (the log says how). Read once per process."""
    with _lock:
        if not _state:
            try:
                settings = push_logic.load_settings(os.environ)
            except push_logic.PushConfigError as exc:
                log.warning('push is switched off: %s', exc)
                _state.update(client=None, problem=True)
            else:
                _state.update(client=push_logic.ApnsClient(settings) if settings else None, problem=False)
        return _state['client'], _state['problem']


def server_state() -> str:
    client, problem = apns_client()
    return 'ready' if client else 'misconfigured' if problem else 'not_configured'


def _executor() -> ThreadPoolExecutor:
    global _pool
    with _lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=SENDERS, thread_name_prefix='nuqati-push')
        return _pool


def _send_all(client, devices, kind):
    """[(device row id, Result)] for [(id, token, language)], PER_MESSAGE phones at the same time."""
    with ThreadPoolExecutor(max_workers=max(1, min(PER_MESSAGE, len(devices)))) as pool:
        results = list(pool.map(lambda d: client.send(d[1], d[2], kind), devices))
    return [(device[0], result) for device, result in zip(devices, results)]


def _record(results) -> None:
    """Writes down what Apple answered: a phone Apple no longer knows is forgotten, the others keep the time or the reason."""
    forget = [i for i, r in results if r.forget]
    sent = [i for i, r in results if r.ok]
    failed: dict[str, list[int]] = {}
    for i, r in results:
        if not r.ok and not r.forget:
            failed.setdefault(r.reason, []).append(i)
    with SessionLocal() as db:
        if forget:
            db.execute(text("DELETE FROM push_devices WHERE id = ANY(:ids)"), {'ids': forget})
        if sent:
            db.execute(text("UPDATE push_devices SET last_sent_at = now(), last_error = NULL WHERE id = ANY(:ids)"), {'ids': sent})
        for reason, ids in failed.items():
            db.execute(text("UPDATE push_devices SET last_error = :reason WHERE id = ANY(:ids)"), {'reason': reason[:60], 'ids': ids})
        db.execute(text("DELETE FROM push_devices WHERE updated_at < now() - make_interval(days => :days)"), {'days': FORGET_AFTER_DAYS})
        db.commit()


def _deliver(client, driver_ids: list[int], kind: str) -> None:
    try:
        with SessionLocal() as db:
            devices = [tuple(r) for r in db.execute(text("SELECT id, token, language FROM push_devices WHERE driver_id = ANY(:ids)"),
                                                    {'ids': driver_ids}).all()]
        if devices:
            _record(_send_all(client, devices, kind))
    except Exception as exc:   # the class only: the text of a database or network error can contain a token
        log.warning('push: sending failed (%s)', type(exc).__name__)


def notify_drivers(driver_ids, kind: str = 'message') -> None:
    """Tells the phones of these drivers that there is a new message. Returns at once and never raises."""
    try:
        client, _ = apns_client()
        ids = sorted({int(i) for i in driver_ids})
        if client is not None and ids:
            _executor().submit(_deliver, client, ids, kind)
    except Exception as exc:
        log.warning('push: could not start (%s)', type(exc).__name__)


# ---- the routes of the driver app -----------------------------------------------------------------------------------

class PushRegistration(BaseModel):
    token: str = Field(max_length=200)
    language: str = Field(default='en', max_length=10)


class PushUnregistration(BaseModel):
    token: str = Field(max_length=200)


@app.post('/api/v1/mobile/push/register', dependencies=[Depends(limit('report'))])
def push_register(payload: PushRegistration, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The app tells the server the address Apple gave this phone. Called at every start and every sign-in, so it is cheap and repeatable."""
    driver = own_driver(db, user)
    try:
        token = push_logic.clean_token(payload.token)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    db.execute(text("""
        INSERT INTO push_devices (driver_id, platform, token, language) VALUES (:d, 'ios', :t, :l)
        ON CONFLICT (token) DO UPDATE SET driver_id = EXCLUDED.driver_id, language = EXCLUDED.language,
                                          updated_at = now(), last_error = NULL"""),
               {'d': driver.id, 't': token, 'l': push_logic.clean_language(payload.language)})
    db.execute(text("""
        DELETE FROM push_devices WHERE driver_id = :d
           AND id NOT IN (SELECT id FROM push_devices WHERE driver_id = :d ORDER BY updated_at DESC, id DESC LIMIT :n)"""),
               {'d': driver.id, 'n': push_logic.MAX_DEVICES_PER_DRIVER})
    db.commit()
    return {'status': 'ok', 'push': server_state()}


@app.post('/api/v1/mobile/push/unregister')
def push_unregister(payload: PushUnregistration, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The driver signed out: this phone stops receiving this driver's notifications."""
    driver = own_driver(db, user)
    try:
        token = push_logic.clean_token(payload.token)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    db.execute(text("DELETE FROM push_devices WHERE token = :t AND driver_id = :d"), {'t': token, 'd': driver.id})
    db.commit()
    return {'status': 'ok'}


@app.post('/api/v1/mobile/push/test', dependencies=[Depends(limit('push_test'))])
def push_test(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Sends a test notification to the phones of this driver, and says what happened (the button in the app's settings).

    state: sent (`sent` phones got it), no_device (no phone has registered: notifications are not allowed or the app has not
    reached Apple), failed (Apple refused: `reasons` has Apple's words), not_configured / misconfigured (the server has no usable key).
    """
    driver = own_driver(db, user)
    devices = [tuple(r) for r in db.execute(text("""
        SELECT id, token, language FROM push_devices WHERE driver_id = :d ORDER BY updated_at DESC, id DESC LIMIT :n"""),
                                            {'d': driver.id, 'n': push_logic.MAX_DEVICES_PER_DRIVER}).all()]
    db.close()   # the connection goes back to the pool before the wait for Apple
    client, problem = apns_client()
    answer = {'devices': len(devices), 'sent': 0, 'reasons': []}
    if client is None:
        return {**answer, 'state': 'misconfigured' if problem else 'not_configured'}
    if not devices:
        return {**answer, 'state': 'no_device'}
    results = _send_all(client, devices, 'test')
    try:
        _record(results)
    except Exception as exc:
        log.warning('push: could not write down the test (%s)', type(exc).__name__)
    sent = sum(1 for _, r in results if r.ok)
    return {'devices': len(devices), 'sent': sent, 'state': 'sent' if sent else 'failed',
            'reasons': sorted({r.reason for _, r in results if not r.ok})}
