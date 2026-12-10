"""The driver's Apple Wallet card.

* `GET /api/v1/mobile/wallet/card`   the signed card (.pkpass) of the driver who asks: name, vehicle, score for the last 7 days,
                                      service reminders, awards. `language=ar` for Arabic. 503 until the certificate is set up.
* `GET /api/v1/mobile/me` carries `wallet_card`: whether the server can make cards, so the app shows the button only then.

What is on the card and how it is signed: app/wallet_card_logic.py. The places where the card comes to the lock screen are the
company's Geofence Location zones of type "workshop".
"""
import logging
import os
import threading
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Query, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import geofence_zone_logic as zone_rules
from .. import wallet_card_logic as rules
from ..api_app import app
from ..auth import current_user
from ..db import get_db
from ..models import Company, MaintenanceSchedule, User, Vehicle
from ..rate_limits import limit
from .geofence_zones import phase4_zones
from .maintenance import maintenance_view
from .scoring import mobile_score_summary
from .shared import own_driver

log = logging.getLogger('nuqati.wallet')
_lock = threading.Lock()
_loaded = False
_settings = None


def wallet_settings():
    """The certificate and identifiers, read once. None when the card is not set up, or set up wrongly (said once in the log)."""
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


def wallet_card_available() -> bool:
    return wallet_settings() is not None


def _awards(db: Session, driver_id: int) -> list:
    rows = db.execute(text("""
        SELECT to_char(p.month, 'YYYY-MM') AS month, a.kind, a.rank
          FROM recognition_awards a JOIN recognition_periods p ON p.id = a.period_id
         WHERE a.driver_id = :d AND a.revoked_at IS NULL
         ORDER BY p.month DESC, a.kind LIMIT 24"""), {'d': driver_id}).mappings().all()
    return [f"{r['month']}: " + (f"rank {r['rank']}" if r['kind'] == 'rank' and r['rank'] else str(r['kind']).replace('_', ' ')) for r in rows]


@app.get('/api/v1/mobile/wallet/card', dependencies=[Depends(limit('report'))])
def mobile_wallet_card(language: str = Query('en', max_length=5), db: Session = Depends(get_db), user: User = Depends(current_user)):
    driver = own_driver(db, user)
    settings = wallet_settings()
    if settings is None:
        raise HTTPException(503, 'The wallet card is not set up on this server yet')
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
    card = {
        'driver_id': driver.id, 'name': driver.full_name, 'company': company.name if company else '',
        'vehicle': {'plate': vehicle.plate_number, 'model': vehicle.make_model, 'year': vehicle.year} if vehicle is not None else None,
        'score': summary['score'], 'period': summary['period'], 'rag': summary['rag'], 'reminders': reminders, 'awards': _awards(db, driver.id), 'zones': zones,
        'updated': (datetime.now(timezone.utc) + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M'),
    }
    try:
        content = rules.build(settings, card, rules.clean_language(language))
    except Exception:
        log.exception('WALLET_CARD_BUILD_FAILED driver=%s', driver.id)
        raise HTTPException(500, 'The wallet card could not be made') from None
    return Response(content=content, media_type=rules.MIME,
                    headers={'Content-Disposition': 'attachment; filename="nuqati-driver.pkpass"', 'Cache-Control': 'no-store'})
