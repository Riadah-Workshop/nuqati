"""Crash detection (December 2026). The phone's recorder (NuqatiCrashJudge, Android and iPhone) finds a possible crash with three
witnesses: a hard jolt while driving at 20 km/h or more, the vehicle stopping within seconds, the phone lying still for 20 s. What
happens next is the company's choice (Configuration, phase4 setting `crash_detection`):

* `off`    the phone does not watch.
* `trial`  (the default) the phone watches and reports what it found without a word to the driver and without alerting anyone, so a
           company sees on the SOS Alerts page how often it would have asked before switching it on.
* `on`     the app asks "Are you OK?" with a 30-second countdown. "I'm OK" is recorded and nothing else happens. "Call for help", or no
           answer in 30 s, raises an SOS alert marked as a possible crash: the SOS Alerts page and its banner, and an e-mail to the
           company's managers (not the workshop), with the place.

* `POST /api/v1/mobile/crash-checks`   the driver's phone reports one finding and its outcome
* `GET  /api/v1/fleet/crash-checks`    every finding of the company (trial ones included), newest first

Nothing here changes a score. A finding is recorded in the security audit (`crash.check`, without the place: the audit never keeps
positions); the place travels only in the SOS alert, which exists to send someone there.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import User, Vehicle
from ..rate_limits import limit
from .geofence_zones import phase4_settings
from .passenger_accounts import _notify_managers
from .shared import own_driver

ACTION = 'crash.check'
ALERTING = ('help', 'no_answer')


class CrashCheckIn(BaseModel):
    candidate_id: int = Field(ge=1, le=10**15)           # the phone's own number for the finding: a second report of it is the same one
    detected_at_ms: int = Field(ge=10**12, le=10**14)
    peak_g: float = Field(ge=0, le=50)
    speed_before_kmh: float = Field(ge=0, le=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    outcome: Literal['ok', 'help', 'no_answer', 'trial']


def _existing(db: Session, driver_id: int, candidate_id: int):
    for (detail,) in db.execute(text('''SELECT detail FROM security_audit WHERE action = :a AND target_type = 'driver' AND target_id = :d
                                        AND created_at > :since ORDER BY id DESC LIMIT 50'''),
                                {'a': ACTION, 'd': str(driver_id), 'since': datetime.now(timezone.utc) - timedelta(days=2)}).all():
        try:
            found = json.loads(detail or '{}')
        except ValueError:
            continue
        if found.get('candidate_id') == candidate_id:
            return found
    return None


@app.post('/api/v1/mobile/crash-checks', status_code=201, dependencies=[Depends(limit('report'))])
def report_crash_check(payload: CrashCheckIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    driver = own_driver(db, user)
    if driver.kind != 'driver':
        raise HTTPException(403, 'Crash detection is for drivers')
    earlier = _existing(db, driver.id, payload.candidate_id)
    if earlier is not None:
        return {'recorded': True, 'repeated': True, 'sos_alert_id': earlier.get('sos_alert_id')}
    mode = phase4_settings(db, driver.company_id).get('crash_detection', 'trial')
    now = datetime.now(timezone.utc)
    detected = datetime.fromtimestamp(payload.detected_at_ms / 1000, tz=timezone.utc)
    if detected > now + timedelta(minutes=5) or detected < now - timedelta(days=2):
        raise HTTPException(422, 'The time of the finding is not believable')
    vehicle_id = db.scalar(select(Vehicle.id).where(Vehicle.assigned_driver_id == driver.id, Vehicle.company_id == driver.company_id))
    # only a company that switched it on is alerted; a phone with an old setting cannot raise an alarm the company did not ask for
    outcome = payload.outcome if mode == 'on' else 'trial'
    alert_id = None
    if outcome in ALERTING:
        alert_id = db.execute(text('''INSERT INTO sos_alerts (company_id, driver_id, vehicle_id, raised_at, latitude, longitude, accuracy_m)
                                      VALUES (:c, :d, :v, :t, :la, :lo, NULL) RETURNING id'''),
                              {'c': driver.company_id, 'd': driver.id, 'v': vehicle_id, 't': now,
                               'la': payload.latitude, 'lo': payload.longitude}).scalar()
    audit(db, 'crash.check', actor=user, target_type='driver', target_id=driver.id, company_id=driver.company_id, request=request,
          detail={'candidate_id': payload.candidate_id, 'outcome': outcome, 'mode': mode, 'peak_g': round(payload.peak_g, 1),
                  'speed_before_kmh': round(payload.speed_before_kmh), 'detected_at': detected.isoformat(), 'vehicle_id': vehicle_id,
                  **({'sos_alert_id': alert_id} if alert_id else {})})
    db.commit()
    if alert_id:
        plate = db.scalar(select(Vehicle.plate_number).where(Vehicle.id == vehicle_id)) if vehicle_id else ''
        _notify_managers(alert_id, driver.company_id, driver.full_name, plate or '', payload.latitude, payload.longitude, crash=outcome)
    return {'recorded': True, 'repeated': False, 'outcome': outcome, 'sos_alert_id': alert_id}


@app.get('/api/v1/fleet/crash-checks')
def fleet_crash_checks(company_id: int | None = None, days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    allow(user, 'super_admin', 'company_admin', 'fleet_manager', 'representative')
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    rows = db.execute(text('''SELECT a.created_at, a.target_id, a.detail, d.full_name, v.plate_number
                              FROM security_audit a
                              LEFT JOIN drivers d ON d.id::text = a.target_id AND d.company_id = a.company_id
                              LEFT JOIN vehicles v ON v.id = (CASE WHEN a.detail ~ '"vehicle_id":[0-9]+' THEN substring(a.detail from '"vehicle_id":([0-9]+)')::int END)
                                                  AND v.company_id = a.company_id
                              WHERE a.action = :a AND a.company_id = :c AND a.created_at > :since
                              ORDER BY a.id DESC LIMIT 300'''),
                      {'a': ACTION, 'c': cid, 'since': datetime.now(timezone.utc) - timedelta(days=days)}).all()
    out = []
    for created, target, detail, name, plate in rows:
        try:
            d = json.loads(detail or '{}')
        except ValueError:
            d = {}
        out.append({'reported_at': created.isoformat() if created else None, 'detected_at': d.get('detected_at'), 'driver_id': int(target) if str(target).isdigit() else None,
                    'name': name or '', 'plate_number': plate or '', 'outcome': d.get('outcome'), 'mode': d.get('mode'), 'peak_g': d.get('peak_g'),
                    'speed_before_kmh': d.get('speed_before_kmh'), 'sos_alert_id': d.get('sos_alert_id')})
    return {'company_id': cid, 'mode': phase4_settings(db, cid).get('crash_detection', 'trial'), 'days': days, 'checks': out,
            'counts': {k: sum(1 for c in out if c['outcome'] == k) for k in ('trial', 'ok', 'help', 'no_answer')}}
