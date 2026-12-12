"""The wallet card's QR code, and what a company shows on its drivers' cards.

* `GET /api/v1/public/wallet/scan/{code}`     no sign-in: someone scanned a driver's card. The scan is recorded, then WhatsApp opens
                                              on the scanner's phone with a message to the workshop's number: the time, the plate, the
                                              company, the vehicle, the odometer and the last services. No number set: a short page.
* `GET /api/v1/workshop/wallet-scans`         the recorded scans (Workshop Requests page, "Wallet card")
* `GET` / `PUT /api/v1/companies/{id}/wallet-card`   what the company's cards show; the company's admin or the Super Admin changes it

A scan is one line in `security_audit` (action `wallet_card.scan`, the vehicle as the target): no new table. The code is the
driver's number and his card's number, signed by this server (app/wallet_card_logic.py, scan_token). Only the newest card
works (each new or refreshed card gets a new number); a driver no longer active gets nothing; one card answers with details at
most SCAN_HOURLY_LIMIT times an hour. It names nothing by itself, and attempts are
throttled like a password. The message never names the driver.
"""
import html
import json
import os
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import wallet_card_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope
from ..auth_limits import enforce_auth_limit
from ..db import get_db
from ..models import AppSetting, Company, Driver, User, Vehicle
from .assistance import assistance_contacts
from .wallet_card import company_card_fields, current_scan_version

SCAN_ACTION = 'wallet_card.scan'   # the name of a scan's line in security_audit (written as a literal where it is recorded)
REPEAT_SECONDS = 120    # the same card scanned again within two minutes is one visit, not two lines


def workshop_whatsapp(db: Session) -> str:
    """The workshop number a scan writes to: the "manager" number of Workshop Requests, else the mechanic's."""
    contacts = assistance_contacts(db)
    return rules.whatsapp_number(contacts.get('manager')) or rules.whatsapp_number(contacts.get('mechanic'))


def _facts(db: Session, driver: Driver, vehicle, company, now: datetime) -> dict:
    services = []
    if vehicle is not None:
        services = [dict(row) for row in db.execute(text("""
            SELECT kind, to_char(serviced_on, 'YYYY-MM-DD') AS serviced_on, odometer_km::float AS odometer_km
              FROM vehicle_service_records
             WHERE vehicle_id = :v AND company_id = :c AND voided_at IS NULL
             ORDER BY serviced_on DESC, id DESC LIMIT 5"""), {'v': vehicle.id, 'c': driver.company_id}).mappings()]
    return {'when': (now + timedelta(hours=3)).strftime('%Y-%m-%d %H:%M') + ' (Riyadh)',
            'plate': vehicle.plate_number if vehicle is not None else '', 'company': company.name if company else '',
            'model': vehicle.make_model if vehicle is not None else '', 'year': vehicle.year if vehicle is not None else None,
            'vehicle_class': vehicle.vehicle_class if vehicle is not None else '',
            'odometer_km': vehicle.odometer_km if vehicle is not None else None, 'services': services}


def _page(title: str, lines: list) -> HTMLResponse:
    body = ''.join(f'<p>{html.escape(str(line))}</p>' for line in lines)
    return HTMLResponse(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                        f'<title>{html.escape(title)}</title><body style="font-family:system-ui;background:#0f1b2d;color:#fff;padding:24px">'
                        f'<h1 style="color:#62df96;font-size:20px">{html.escape(title)}</h1>{body}</body></html>',
                        headers={'Cache-Control': 'no-store'})


@app.get('/api/v1/public/wallet/scan/{code}')
def wallet_card_scan(code: str, request: Request, db: Session = Depends(get_db)):
    enforce_auth_limit(db, request, 'wallet-scan', code[:40])
    read = rules.read_scan_token(os.environ.get('NUQATI_AUTH_SECRET', ''), code)
    driver = db.get(Driver, read[0]) if read else None
    # a made-up code, a driver no longer active, or a passenger account: nothing is said about the card
    if driver is None or driver.status != 'active' or driver.kind != 'driver':
        raise HTTPException(404, 'This card is not known', headers={'Cache-Control': 'no-store'})
    if read[1] != current_scan_version(db, driver.id):
        # an earlier card (a screenshot, a photo of the phone): the driver has a newer one
        return _page('Nuqati from Al-Riadah Workshop', ['This card has been replaced by a newer one.', 'Ask the driver to open his current card.'])
    now = datetime.now(timezone.utc)
    vehicle = db.scalar(select(Vehicle).where(Vehicle.company_id == driver.company_id, Vehicle.assigned_driver_id == driver.id))
    target = str(vehicle.id if vehicle is not None else driver.id)
    recent = db.execute(text("""SELECT count(*) FROM security_audit WHERE action = :a AND company_id = :c AND target_id = :t AND created_at > :since"""),
                        {'a': SCAN_ACTION, 'c': driver.company_id, 't': target, 'since': now - timedelta(hours=1)}).scalar() or 0
    if recent >= rules.SCAN_HOURLY_LIMIT:
        # the same card scanned again and again: no more details and no more lines in the company's list for an hour
        return _page('Nuqati from Al-Riadah Workshop', ['This card was scanned many times in the last hour.', 'Please try again later.'])
    facts = _facts(db, driver, vehicle, db.get(Company, driver.company_id), now)
    number = workshop_whatsapp(db)
    again = db.execute(text("""SELECT 1 FROM security_audit WHERE action = :a AND company_id = :c AND target_id = :t AND created_at > :since LIMIT 1"""),
                       {'a': SCAN_ACTION, 'c': driver.company_id, 't': target, 'since': now - timedelta(seconds=REPEAT_SECONDS)}).first()
    if again is None:
        audit(db, 'wallet_card.scan', target_type='vehicle' if vehicle is not None else 'driver', target_id=vehicle.id if vehicle is not None else driver.id,
              company_id=driver.company_id, request=request,
              detail={'driver_id': driver.id, 'vehicle_id': vehicle.id if vehicle is not None else None, 'plate': facts['plate'],
                      'vehicle': ' '.join(str(p) for p in (facts['model'], facts['year']) if p), 'odometer_km': facts['odometer_km'],
                      'last_service': facts['services'][0] if facts['services'] else None, 'whatsapp': bool(number)})
    db.commit()
    message = rules.scan_message(facts)
    if number:
        return RedirectResponse(rules.whatsapp_url(number, message), status_code=302, headers={'Cache-Control': 'no-store'})
    return _page('Nuqati from Al-Riadah Workshop', ['The visit was recorded.'] + message.split('\n')[1:])


@app.get('/api/v1/workshop/wallet-scans')
def workshop_wallet_scans(days: int = Query(30, ge=1, le=365), company_id: int | None = None, db: Session = Depends(get_db),
                          user: User = Depends(current_user)):
    """The recorded scans, newest first. A company account sees its own company's; the platform's staff see all or one company."""
    allow(user, 'super_admin', 'workshop_staff', 'company_admin', 'fleet_manager', 'representative')
    if company_id is not None:
        scope(user, company_id)          # a company account may name only its own company
    only = user.company_id if user.company_id is not None else company_id
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.execute(text("""
        SELECT a.id, a.created_at, a.company_id, c.name AS company, a.detail
          FROM security_audit a LEFT JOIN companies c ON c.id = a.company_id
         WHERE a.action = :a AND a.created_at >= :since AND (CAST(:only AS integer) IS NULL OR a.company_id = :only)
         ORDER BY a.id DESC LIMIT 500"""), {'a': SCAN_ACTION, 'since': since, 'only': only}).mappings().all()
    scans = []
    for row in rows:
        try:
            detail = json.loads(row['detail']) if row['detail'] else {}
        except (TypeError, ValueError):
            detail = {}
        scans.append({'id': row['id'], 'scanned_at': row['created_at'].isoformat(), 'company_id': row['company_id'], 'company': row['company'] or '',
                      'plate': detail.get('plate') or '', 'vehicle': detail.get('vehicle') or '', 'odometer_km': detail.get('odometer_km'),
                      'last_service': detail.get('last_service'), 'whatsapp': bool(detail.get('whatsapp'))})
    return {'days': days, 'scans': scans, 'whatsapp_number_set': bool(workshop_whatsapp(db))}


class CardFieldsIn(BaseModel):
    show: dict


@app.get('/api/v1/companies/{company_id}/wallet-card')
def get_company_wallet_card(company_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', 'company_admin', 'fleet_manager', 'representative', 'workshop_staff')
    scope(user, company_id)
    if db.get(Company, company_id) is None:
        raise HTTPException(404, 'Company not found')
    return {'company_id': company_id, 'show': company_card_fields(db, company_id), 'catalogue': rules.fields_catalogue()}


@app.put('/api/v1/companies/{company_id}/wallet-card')
def put_company_wallet_card(company_id: int, payload: CardFieldsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The company's admin chooses for his own company; the Super Admin for any."""
    allow(user, 'super_admin', 'company_admin')
    scope(user, company_id)
    if db.get(Company, company_id) is None:
        raise HTTPException(404, 'Company not found')
    why = rules.fields_problem(payload.show)
    if why:
        raise HTTPException(422, why)
    before = company_card_fields(db, company_id)
    after = rules.clean_fields({**before, **payload.show})
    key = rules.fields_key(company_id)
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=json.dumps(after, sort_keys=True)))
    else:
        row.value = json.dumps(after, sort_keys=True)
    audit(db, 'wallet_card.fields_update', actor=user, target_type='company', target_id=company_id, company_id=company_id,
          detail={'changed': {name: after[name] for name in after if before[name] != after[name]}})
    db.commit()
    return {'company_id': company_id, 'show': after, 'catalogue': rules.fields_catalogue()}
