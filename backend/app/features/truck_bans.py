"""Truck ban times (the rules: app/truck_bans_logic.py).

Dashboard:
* `GET    /api/v1/fleet/truck-bans`                        the national rules (and which this company turned off), the company's
                                                           own, its trucks with their role, the score switch, recent entries
* `POST   /api/v1/fleet/truck-bans`                        a new rule: the company's own, or national (Super Admin, national=true)
* `PUT    /api/v1/fleet/truck-bans/{rule_id}`              change a rule (national ones: Super Admin only)
* `DELETE /api/v1/fleet/truck-bans/{rule_id}`              remove a rule
* `PUT    /api/v1/fleet/truck-bans/{rule_id}/opt-out`      a company turns a national rule off (or on again) for itself
* `PUT    /api/v1/fleet/truck-bans-settings`               whether an entry during a ban counts in the driver's score
* `PUT    /api/v1/fleet/truck-bans-vehicles/{vehicle_id}`  a truck's role: normal / service / exempt

Phone:
* the driving policy carries `truck_bans` for the truck the driver holds (features/driving_policy.py)
* `POST   /api/v1/mobile/truck-bans/entered`               the truck went into a banned area during its ban; the server checks
                                                           the rule, the time and the place before it records it

Reading: the roles that read the event rules. Changing: Super Admin and company admin; national rules: Super Admin only."""
import json
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from .. import truck_bans_logic as bans
from ..api_app import app
from ..audit import audit
from ..auth import current_user
from ..db import get_db
from ..models import User, Vehicle
from ..rate_limits import limit
from .event_rules import READERS, _company, _vehicle
from .shared import own_driver
from .sites import company_countries, site_cities


def _keeps_national(user: User) -> bool:
    """National rules (for every company) are changed by the Super Admin only; this is not about which company's rows are listed."""
    return user.role in ('super_admin',)


def _load(value):
    return value if isinstance(value, dict) else json.loads(value)


def rules_for_company(db: Session, cid: int) -> list:
    """Every rule that applies to the company: the national ones it has not turned off, and its own. Each with its id and origin."""
    rows = db.execute(text('''SELECT r.id, r.company_id, r.rule FROM truck_ban_rules r
                              WHERE (r.company_id IS NULL AND NOT EXISTS (SELECT 1 FROM truck_ban_opt_outs o WHERE o.company_id = :c AND o.rule_id = r.id))
                                 OR r.company_id = :c ORDER BY r.id'''), {'c': cid}).mappings().all()
    return [{**_load(r['rule']), 'id': r['id'], 'national': r['company_id'] is None} for r in rows]


def phone_truck_bans(db: Session, cid: int, vehicle_id) -> dict:
    """What the phone of the driver holding this vehicle is told: nothing unless it is a truck that is not exempt; then its role and
    the rules that apply to it, not yet expired (the phone works out which are on, and pauses ordinary rules during Ramadan's)."""
    if vehicle_id is None:
        return {}
    row = db.execute(text('SELECT vehicle_class, truck_role FROM vehicles WHERE id = :v AND company_id = :c'), {'v': vehicle_id, 'c': cid}).first()
    if row is None or not bans.is_truck(row[0]) or row[1] == 'exempt':
        return {}
    today = datetime.now(bans.RIYADH).date().isoformat()
    countries = company_countries(db, cid)   # the phone picks the rules near the truck from those of the company's countries
    keep = ('id', 'name_en', 'name_ar', 'group', 'area', 'days', 'windows', 'valid_from', 'valid_to', 'seasonal')
    rules = [{k: r.get(k) for k in keep} for r in rules_for_company(db, cid)
             if r.get('enabled', True) and r.get('country', 'SA') in countries and bans.applies(r, row[1], row[0]) and (not r.get('valid_to') or r['valid_to'] >= today)]
    return {'role': row[1], 'rules': rules} if rules else {}


_VIOLATION_ROWS = text('''SELECT driver_id, entered_at FROM truck_ban_violations v JOIN companies c ON c.id = v.company_id
                          WHERE c.truck_ban_scores AND v.driver_id IN :drivers AND v.entered_at >= :start AND v.entered_at <= :finish''').bindparams(
    bindparam('drivers', expanding=True))


def count_truck_bans(db, trips) -> int:
    """Entries during a ban inside the given trips, counted only for companies that turned scoring on (features/scoring.py)."""
    from .scoring import phone_use_in_trips, _aware
    trips = [t for t in (trips or ()) if t.started_at is not None and t.driver_id is not None]
    if db is None or not trips:
        return 0
    now = datetime.now(timezone.utc)
    rows = db.execute(_VIOLATION_ROWS, {'drivers': sorted({t.driver_id for t in trips}),
                                        'start': min(_aware(t.started_at) for t in trips) - timedelta(minutes=2),
                                        'finish': max(_aware(t.ended_at or now) for t in trips) + timedelta(minutes=2)}).all()
    return phone_use_in_trips(rows, trips, now)


class RuleIn(BaseModel):
    rule: dict
    company_id: int | None = None
    national: bool = False


class OptOutIn(BaseModel):
    company_id: int | None = None
    opted_out: bool


class SettingsIn(BaseModel):
    company_id: int | None = None
    scores: bool


class RoleIn(BaseModel):
    truck_role: str


class EnteredIn(BaseModel):
    rule_id: int
    at: datetime
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


@app.get('/api/v1/fleet/truck-bans')
def get_truck_bans(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, company_id, *READERS)
    opted = {r[0] for r in db.execute(text('SELECT rule_id FROM truck_ban_opt_outs WHERE company_id = :c'), {'c': cid}).all()}
    rows = db.execute(text('SELECT id, company_id, rule, updated_at FROM truck_ban_rules WHERE company_id IS NULL OR company_id = :c ORDER BY id'),
                      {'c': cid}).mappings().all()
    rules = [{**_load(r['rule']), 'id': r['id'], 'national': r['company_id'] is None, 'opted_out': r['id'] in opted,
              'updated_at': r['updated_at'].isoformat() if r['updated_at'] else None} for r in rows]
    trucks = db.execute(text('''SELECT id AS vehicle_id, plate_number, vehicle_class, truck_role FROM vehicles
                                WHERE company_id = :c AND vehicle_class IN ('HV','MT') ORDER BY plate_number'''), {'c': cid}).mappings().all()
    since = datetime.now(timezone.utc) - timedelta(days=30)
    entries = db.execute(text('''SELECT v.id, v.entered_at, v.lat, v.lon, v.rule_name, ve.plate_number, d.full_name
                                 FROM truck_ban_violations v LEFT JOIN vehicles ve ON ve.id = v.vehicle_id LEFT JOIN drivers d ON d.id = v.driver_id
                                 WHERE v.company_id = :c AND v.entered_at >= :s ORDER BY v.entered_at DESC LIMIT 200'''), {'c': cid, 's': since}).mappings().all()
    scores = db.execute(text('SELECT truck_ban_scores FROM companies WHERE id = :c'), {'c': cid}).scalar()
    return {'company_id': cid, 'rules': rules, 'site_cities': site_cities(db, cid), 'countries': sorted(company_countries(db, cid)), 'can_edit': user.role in ('super_admin', 'company_admin'),
            'can_edit_national': _keeps_national(user), 'scores': bool(scores), 'points': bans.TRUCK_BAN_POINTS,
            'trucks': [dict(t) for t in trucks],
            'entries': [{**dict(e), 'entered_at': e['entered_at'].isoformat()} for e in entries]}


def _rule_row(db: Session, user: User, rule_id: int):
    row = db.execute(text('SELECT id, company_id, rule FROM truck_ban_rules WHERE id = :i'), {'i': rule_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Rule not found')
    if row['company_id'] is None:
        if not _keeps_national(user):
            raise HTTPException(403, 'National rules are kept by the Super Admin; turn it off for your company instead')
    elif _company(db, user, row['company_id'], 'super_admin', 'company_admin') != row['company_id']:
        raise HTTPException(404, 'Rule not found')  # another company's rule (a company account always works in its own company)
    return row


def _clean(raw):
    try:
        return bans.clean_rule(raw)
    except bans.BanError as error:
        raise HTTPException(422, str(error))


@app.post('/api/v1/fleet/truck-bans', dependencies=[Depends(limit('service_upload'))])
def create_truck_ban(payload: RuleIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    rule = _clean(payload.rule)
    if payload.national:
        if not _keeps_national(user):
            raise HTTPException(403, 'National rules are kept by the Super Admin')
        cid = None
    else:
        cid = _company(db, user, payload.company_id, 'super_admin', 'company_admin')
    rule_id = db.execute(text('INSERT INTO truck_ban_rules (company_id, rule, updated_by) VALUES (:c, CAST(:r AS jsonb), :u) RETURNING id'),
                         {'c': cid, 'r': json.dumps(rule, ensure_ascii=False), 'u': user.id}).scalar_one()
    audit(db, 'truck_ban.create', actor=user, target_type='truck_ban_rule', target_id=rule_id, company_id=cid,
          detail={'name': rule['name_en'], 'national': cid is None})
    db.commit()
    return {**rule, 'id': rule_id, 'national': cid is None}


@app.put('/api/v1/fleet/truck-bans/{rule_id}', dependencies=[Depends(limit('service_upload'))])
def update_truck_ban(rule_id: int, payload: RuleIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _rule_row(db, user, rule_id)
    rule = _clean(payload.rule)
    db.execute(text('UPDATE truck_ban_rules SET rule = CAST(:r AS jsonb), updated_by = :u, updated_at = now() WHERE id = :i'),
               {'r': json.dumps(rule, ensure_ascii=False), 'u': user.id, 'i': rule_id})
    audit(db, 'truck_ban.update', actor=user, target_type='truck_ban_rule', target_id=rule_id, company_id=row['company_id'],
          detail={'name': rule['name_en'], 'enabled': rule['enabled']})
    db.commit()
    return {**rule, 'id': rule_id, 'national': row['company_id'] is None}


@app.delete('/api/v1/fleet/truck-bans/{rule_id}', dependencies=[Depends(limit('service_upload'))])
def delete_truck_ban(rule_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _rule_row(db, user, rule_id)
    db.execute(text('DELETE FROM truck_ban_rules WHERE id = :i'), {'i': rule_id})
    audit(db, 'truck_ban.delete', actor=user, target_type='truck_ban_rule', target_id=rule_id, company_id=row['company_id'],
          detail={'name': _load(row['rule']).get('name_en')})
    db.commit()
    return {'deleted': True}


@app.put('/api/v1/fleet/truck-bans/{rule_id}/opt-out', dependencies=[Depends(limit('service_upload'))])
def opt_out_truck_ban(rule_id: int, payload: OptOutIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, payload.company_id, 'super_admin', 'company_admin')
    found = db.execute(text('SELECT 1 FROM truck_ban_rules WHERE id = :i AND company_id IS NULL'), {'i': rule_id}).first()
    if found is None:
        raise HTTPException(404, 'National rule not found')
    if payload.opted_out:
        db.execute(text('INSERT INTO truck_ban_opt_outs (company_id, rule_id) VALUES (:c, :i) ON CONFLICT DO NOTHING'), {'c': cid, 'i': rule_id})
    else:
        db.execute(text('DELETE FROM truck_ban_opt_outs WHERE company_id = :c AND rule_id = :i'), {'c': cid, 'i': rule_id})
    audit(db, 'truck_ban.opt_out', actor=user, target_type='truck_ban_rule', target_id=rule_id, company_id=cid,
          detail={'opted_out': payload.opted_out})
    db.commit()
    return {'rule_id': rule_id, 'opted_out': payload.opted_out}


@app.put('/api/v1/fleet/truck-bans-settings', dependencies=[Depends(limit('service_upload'))])
def truck_ban_settings(payload: SettingsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, payload.company_id, 'super_admin', 'company_admin')
    db.execute(text('UPDATE companies SET truck_ban_scores = :s WHERE id = :c'), {'s': payload.scores, 'c': cid})
    audit(db, 'truck_ban.settings', actor=user, target_type='company', target_id=cid, company_id=cid, detail={'scores': payload.scores})
    db.commit()
    return {'company_id': cid, 'scores': payload.scores}


@app.put('/api/v1/fleet/truck-bans-vehicles/{vehicle_id}', dependencies=[Depends(limit('service_upload'))])
def truck_ban_vehicle_role(vehicle_id: int, payload: RoleIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    vehicle = _vehicle(db, user, vehicle_id)
    if payload.truck_role not in bans.ROLES:
        raise HTTPException(422, f"truck_role must be one of {', '.join(bans.ROLES)}")
    db.execute(text('UPDATE vehicles SET truck_role = :r WHERE id = :v'), {'r': payload.truck_role, 'v': vehicle_id})
    audit(db, 'truck_ban.vehicle_role', actor=user, target_type='vehicle', target_id=vehicle_id, company_id=vehicle['company_id'],
          detail={'truck_role': payload.truck_role})
    db.commit()
    return {'vehicle_id': vehicle_id, 'truck_role': payload.truck_role}


@app.post('/api/v1/mobile/truck-bans/entered', dependencies=[Depends(limit('safety_event'))])
def truck_ban_entered(payload: EnteredIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The phone saw its truck go into a banned area during the ban. Recorded once per rule and truck in two hours, and only when
    the server agrees: the rule applies to this truck, the ban was on at that time, and the point is in the area."""
    driver = own_driver(db, user)
    vehicle = db.query(Vehicle).filter(Vehicle.assigned_driver_id == driver.id, Vehicle.company_id == driver.company_id).first()
    if vehicle is None:
        raise HTTPException(409, 'No vehicle is linked to you')
    told = phone_truck_bans(db, driver.company_id, vehicle.id).get('rules', [])
    rule = next((r for r in told if r['id'] == payload.rule_id), None)
    at = payload.at if payload.at.tzinfo else payload.at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    ok = (rule is not None and now - timedelta(days=2) <= at <= now + timedelta(minutes=5)
          and rule in bans.active_rules(told, at.astimezone(bans.RIYADH).date())
          and bans.banned_at(rule, at) and bans.inside(payload.lat, payload.lon, rule['area']))
    if not ok:
        return {'recorded': False}
    recent = db.execute(text('''SELECT 1 FROM truck_ban_violations WHERE rule_id = :r AND vehicle_id = :v AND entered_at > :s'''),
                        {'r': payload.rule_id, 'v': vehicle.id, 's': at - timedelta(hours=2)}).first()
    if recent:
        return {'recorded': False, 'already': True}
    db.execute(text('''INSERT INTO truck_ban_violations (company_id, vehicle_id, driver_id, rule_id, rule_name, entered_at, lat, lon)
                       VALUES (:c, :v, :d, :r, :n, :a, :la, :lo)'''),
               {'c': driver.company_id, 'v': vehicle.id, 'd': driver.id, 'r': payload.rule_id, 'n': rule['name_en'], 'a': at,
                'la': payload.lat, 'lo': payload.lon})
    db.commit()
    return {'recorded': True}
