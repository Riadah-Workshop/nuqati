"""The driver's Apple Wallet card.

* `GET /api/v1/mobile/wallet/card`   the signed card (.pkpass) of the driver who asks: name, vehicle, score for the last 7 days,
                                      service reminders, awards. `language=ar` for Arabic. 503 until the certificate is set up.
* `GET /api/v1/mobile/me` carries `wallet_card`: whether the server can make cards, so the app shows the button only then.

What is on the card and how it is signed: app/wallet_card_logic.py. The places where the card comes to the lock screen are the
company's Geofence Location zones of type "workshop".
"""
import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Query, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import geofence_zone_logic as zone_rules
from .. import wallet_card_logic as rules
from ..api_app import app
from ..auth import current_user
from ..db import get_db
from ..models import AppSetting, Company, MaintenanceSchedule, User, Vehicle
from ..rate_limits import limit
from .geofence_zones import phase4_zones
from .maintenance import maintenance_view
from .scoring import mobile_score_summary
from .shared import own_driver

log = logging.getLogger('nuqati.wallet')
_lock = threading.Lock()
_loaded = False
_settings = None
_stored = (0.0, None)       # (when read, settings) for a setup made from the dashboard
STORED_TTL_SECONDS = 60     # every worker follows a change made on the dashboard within a minute
KEY_SETTING = 'wallet_card:key'          # the private key, sealed with the server's secret
CONFIG_SETTING = 'wallet_card:config'    # Apple's certificate and what it says; nothing secret


def _env_settings():
    """The setup in the environment, read once. None when there is none, or it is wrong (said once in the log)."""
    global _loaded, _settings
    with _lock:
        if not _loaded:
            try:
                _settings = rules.load_settings(os.environ)
            except rules.WalletConfigError as problem:
                log.error('WALLET_CARD_NOT_AVAILABLE %s', problem)
                _settings = None
            _loaded = True
        return _settings


def stored_settings(db: Session):
    """The setup made from the dashboard (wallet_card_setup.py), or None. Raises WalletConfigError when it is there but unusable."""
    key_row, config_row = db.get(AppSetting, KEY_SETTING), db.get(AppSetting, CONFIG_SETTING)
    if key_row is None or config_row is None:
        return None
    try:
        config = json.loads(config_row.value)
    except (TypeError, ValueError):
        raise rules.WalletConfigError('The stored wallet setup cannot be read. Upload the certificate again.') from None
    return rules.settings_from_stored(config, rules.unseal(os.environ.get('NUQATI_AUTH_SECRET', ''), key_row.value), os.environ)


def forget_stored_settings() -> None:
    global _stored
    _stored = (0.0, None)


def wallet_settings(db: Session | None = None):
    """What cards are signed with: the environment when it is set, else the setup made from the dashboard. None: no cards."""
    global _stored
    from_env = _env_settings()
    if from_env is not None or db is None:
        return from_env
    read_at, settings = _stored
    if time.monotonic() - read_at < STORED_TTL_SECONDS and read_at:
        return settings
    try:
        settings = stored_settings(db)
    except rules.WalletConfigError as problem:
        log.error('WALLET_CARD_NOT_AVAILABLE %s', problem)
        settings = None
    _stored = (time.monotonic(), settings)
    return settings


def wallet_card_available(db: Session | None = None) -> bool:
    return wallet_settings(db) is not None


def company_card_fields(db: Session, company_id: int) -> dict:
    """What this company shows on its drivers' cards (wallet_card_scan.py sets it); everything when it never chose."""
    row = db.get(AppSetting, rules.fields_key(company_id))
    return rules.fields_from_stored(row.value if row else '')


def _awards(db: Session, driver_id: int) -> list:
    rows = db.execute(text("""
        SELECT to_char(p.month, 'YYYY-MM') AS month, a.kind, a.rank
          FROM recognition_awards a JOIN recognition_periods p ON p.id = a.period_id
         WHERE a.driver_id = :d AND a.revoked_at IS NULL
         ORDER BY p.month DESC, a.kind LIMIT 24"""), {'d': driver_id}).mappings().all()
    return [f"{r['month']}: " + (f"rank {r['rank']}" if r['kind'] == 'rank' and r['rank'] else str(r['kind']).replace('_', ' ')) for r in rows]


def issue_scan_version(db: Session, driver_id: int) -> int:
    """A new card number for the driver: the QR code of every earlier card stops working (wallet_card_logic.scan_version_key)."""
    key = rules.scan_version_key(driver_id)
    row = db.get(AppSetting, key)
    version = (rules.read_scan_version(row.value) if row is not None else 1) + 1     # a driver with no number yet is on card 1
    if version > 999_999:
        version = 1
    if row is None:
        db.add(AppSetting(key=key, value=str(version)))
    else:
        row.value = str(version)
    db.commit()
    return version


def current_scan_version(db: Session, driver_id: int) -> int:
    row = db.get(AppSetting, rules.scan_version_key(driver_id))
    return rules.read_scan_version(row.value) if row is not None else 1


def card_content(db: Session, user: User, driver) -> dict:
    """What a driver's card says, whichever wallet it goes to (Apple here, Google in google_wallet.py). Each call issues a new
    card number, so only the QR code of the newest card works."""
    vehicle = db.scalar(select(Vehicle).where(Vehicle.company_id == driver.company_id, Vehicle.assigned_driver_id == driver.id))
    reminders = []
    if vehicle is not None:
        schedules = db.scalars(select(MaintenanceSchedule).where(MaintenanceSchedule.company_id == vehicle.company_id,
                                                                 MaintenanceSchedule.vehicle_id == vehicle.id)).all()
        reminders = [maintenance_view(row, vehicle) for row in schedules]
    summary = mobile_score_summary(db=db, user=user)   # the same number as the home screen widgets
    company = db.get(Company, driver.company_id)
    zones = [{'kind': zone_rules.zone_kind(zone), 'latitude': zone.get('latitude'), 'longitude': zone.get('longitude')}
             for zone in phase4_zones(db, driver.company_id) if isinstance(zone, dict)]
    return {
        'driver_id': driver.id, 'name': driver.full_name, 'company': company.name if company else '',
        'vehicle': {'plate': vehicle.plate_number, 'model': vehicle.make_model, 'year': vehicle.year} if vehicle is not None else None,
        'score': summary['score'], 'period': summary['period'], 'rag': summary['rag'], 'reminders': reminders, 'awards': _awards(db, driver.id), 'zones': zones,
        'updated': (datetime.now(timezone.utc) + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M'),
        'show': company_card_fields(db, driver.company_id),
        # the QR code: a link that records the scan and opens WhatsApp to the workshop (wallet_card_scan.py)
        'scan_url': rules.scan_url(os.environ.get('NUQATI_PUBLIC_ORIGIN', ''), os.environ.get('NUQATI_AUTH_SECRET', ''), driver.id,
                                   issue_scan_version(db, driver.id)),
    }


@app.get('/api/v1/mobile/wallet/card', dependencies=[Depends(limit('report'))])
def mobile_wallet_card(language: str = Query('en', max_length=5), db: Session = Depends(get_db), user: User = Depends(current_user)):
    driver = own_driver(db, user)
    settings = wallet_settings(db)
    if settings is None:
        raise HTTPException(503, 'The wallet card is not set up on this server yet')
    card = card_content(db, user, driver)
    try:
        content = rules.build(settings, card, rules.clean_language(language))
    except Exception:
        log.exception('WALLET_CARD_BUILD_FAILED driver=%s', driver.id)
        raise HTTPException(500, 'The wallet card could not be made') from None
    return Response(content=content, media_type=rules.MIME,
                    headers={'Content-Disposition': 'attachment; filename="nuqati-driver.pkpass"', 'Cache-Control': 'no-store'})
