"""In-vehicle alerts: a buzzer or a spoken warning on the driver's phone (the rules: app/in_vehicle_alerts_logic.py).

* `GET    /api/v1/fleet/in-vehicle-alerts`                     the company's list, each group's and each vehicle's, and for every
                                                               vehicle which level applies
* `PUT    /api/v1/fleet/in-vehicle-alerts/company`             the company's list
* `PUT    /api/v1/fleet/in-vehicle-alerts/groups/{group_id}`   a group's own list
* `PUT    /api/v1/fleet/in-vehicle-alerts/vehicles/{vehicle_id}`  a vehicle's own list
* `DELETE /api/v1/fleet/in-vehicle-alerts/groups/{group_id}`   the group follows the company again
* `DELETE /api/v1/fleet/in-vehicle-alerts/vehicles/{vehicle_id}`  the vehicle follows its group or the company again
* `PUT    /api/v1/fleet/in-vehicle-alerts/classes/{vehicle_class}`  a vehicle class's own list (20 December 2026)
* `DELETE /api/v1/fleet/in-vehicle-alerts/classes/{vehicle_class}`  the class follows the company again

The order: the vehicle's own list, its group's, its class's, the company's.

Reading: the roles that read the event rules. Changing: Super Admin and company admin. Changes go to the security audit. The phone
gets the list of the vehicle it holds with its driving policy (`in_cab_alerts`, features/driving_policy.py)."""
import json

from fastapi import Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import in_vehicle_alerts_logic as alerts
from ..api_app import app
from ..audit import audit
from ..auth import current_user
from ..db import get_db
from ..models import User
from .event_rules import READERS, _class, _company, _group, _vehicle
from .fleet_settings import VEHICLE_CLASSES


class AlertsIn(BaseModel):
    settings: dict
    company_id: int | None = None


def _where(group_id=None, vehicle_id=None, vehicle_class=None):
    if vehicle_id is not None:
        return 'vehicle_id = :v', {'v': vehicle_id}
    if group_id is not None:
        return 'group_id = :g', {'g': group_id}
    if vehicle_class is not None:
        return 'vehicle_class = :k', {'k': vehicle_class}
    return 'group_id IS NULL AND vehicle_id IS NULL AND vehicle_class IS NULL', {}


def _row(db: Session, cid: int, *, group_id=None, vehicle_id=None, vehicle_class=None):
    where, args = _where(group_id, vehicle_id, vehicle_class)
    found = db.execute(text(f'SELECT settings FROM in_vehicle_alerts WHERE company_id = :c AND {where}'), {'c': cid, **args}).scalar()
    return found if isinstance(found, dict) else (json.loads(found) if found else None)


def alerts_for_vehicle(db: Session, cid: int, vehicle_id) -> tuple:
    """(the list that applies to this vehicle, its source): its own, else its group's, else its class's, else the company's, else all off."""
    company = _row(db, cid)
    if vehicle_id is None:
        return alerts.pick(None, None, company)
    found = db.execute(text('SELECT group_id, vehicle_class FROM vehicles WHERE id = :v AND company_id = :c'), {'v': vehicle_id, 'c': cid}).first()
    group_id, cls = (found[0], found[1]) if found else (None, None)
    return alerts.pick(_row(db, cid, vehicle_id=vehicle_id), _row(db, cid, group_id=group_id) if group_id else None, company,
                       _row(db, cid, vehicle_class=cls) if cls else None)


def phone_alerts(db: Session, cid: int, vehicle_id) -> dict:
    return alerts.for_phone(alerts_for_vehicle(db, cid, vehicle_id)[0])


def _save(db: Session, user: User, cid: int, raw: dict, *, group_id=None, vehicle_id=None, vehicle_class=None, target=('company', None)):
    try:
        settings = alerts.clean(raw)
    except alerts.AlertError as error:
        raise HTTPException(422, str(error))
    current = _row(db, cid, group_id=group_id, vehicle_id=vehicle_id, vehicle_class=vehicle_class)
    if current is None:
        db.execute(text('''INSERT INTO in_vehicle_alerts (company_id, group_id, vehicle_id, vehicle_class, settings, updated_by)
                           VALUES (:c, :g, :v, :k, CAST(:s AS jsonb), :u)'''),
                   {'c': cid, 'g': group_id, 'v': vehicle_id, 'k': vehicle_class, 's': json.dumps(settings), 'u': user.id})
    else:
        where, args = _where(group_id, vehicle_id, vehicle_class)
        db.execute(text(f'''UPDATE in_vehicle_alerts SET settings = CAST(:s AS jsonb), updated_by = :u, updated_at = now()
                            WHERE company_id = :c AND {where}'''), {'c': cid, 's': json.dumps(settings), 'u': user.id, **args})
    audit(db, 'in_vehicle_alerts.save', actor=user, target_type=target[0], target_id=target[1] or cid, company_id=cid,
          detail={'on': sorted(k for k, v in settings.items() if v['mode'] != 'off')})
    db.commit()
    return settings


@app.get('/api/v1/fleet/in-vehicle-alerts')
def get_in_vehicle_alerts(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, company_id, *READERS)
    rows = db.execute(text('SELECT group_id, vehicle_id, vehicle_class, settings FROM in_vehicle_alerts WHERE company_id = :c'), {'c': cid}).mappings().all()
    load = lambda s: s if isinstance(s, dict) else json.loads(s)  # noqa: E731
    company = next((load(r['settings']) for r in rows if r['group_id'] is None and r['vehicle_id'] is None and r['vehicle_class'] is None), None)
    classes = {r['vehicle_class']: load(r['settings']) for r in rows if r['vehicle_class'] is not None}
    groups = {r['group_id']: load(r['settings']) for r in rows if r['group_id'] is not None}
    own = {r['vehicle_id']: load(r['settings']) for r in rows if r['vehicle_id'] is not None}
    group_rows = db.execute(text('SELECT id, name FROM vehicle_groups WHERE company_id = :c ORDER BY name'), {'c': cid}).mappings().all()
    vehicles = db.execute(text('SELECT id, plate_number, group_id, vehicle_class FROM vehicles WHERE company_id = :c ORDER BY plate_number'),
                          {'c': cid}).mappings().all()
    out_vehicles = []
    for v in vehicles:
        _found, source = alerts.pick(own.get(v['id']), groups.get(v['group_id']), company, classes.get(v['vehicle_class']))
        out_vehicles.append({'vehicle_id': v['id'], 'plate_number': v['plate_number'], 'group_id': v['group_id'],
                             'vehicle_class': v['vehicle_class'], 'settings': own.get(v['id']), 'source': source})
    return {'company_id': cid, 'kinds': list(alerts.KINDS), 'lasting': list(alerts.LASTING), 'speed_kinds': list(alerts.SPEED_KINDS),
            'modes': list(alerts.MODES), 'limits': alerts.LIMITS, 'default': alerts.DEFAULT,
            'words': {k: dict(zip(('en', 'ar', 'ur'), v)) for k, v in alerts.WORDS.items()},
            'company': company, 'classes': {cls: classes.get(cls) for cls in VEHICLE_CLASSES}, 'groups': [{'group_id': g['id'], 'name': g['name'], 'settings': groups.get(g['id'])} for g in group_rows],
            'vehicles': out_vehicles}


@app.put('/api/v1/fleet/in-vehicle-alerts/company')
def put_company_in_vehicle_alerts(payload: AlertsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, payload.company_id, 'super_admin', 'company_admin')
    return {'company_id': cid, 'settings': _save(db, user, cid, payload.settings)}


@app.put('/api/v1/fleet/in-vehicle-alerts/groups/{group_id}')
def put_group_in_vehicle_alerts(group_id: int, payload: AlertsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    group = _group(db, user, group_id)
    return {'group_id': group_id, 'settings': _save(db, user, group['company_id'], payload.settings, group_id=group_id,
                                                    target=('vehicle_group', group_id))}


@app.put('/api/v1/fleet/in-vehicle-alerts/vehicles/{vehicle_id}')
def put_vehicle_in_vehicle_alerts(vehicle_id: int, payload: AlertsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    vehicle = _vehicle(db, user, vehicle_id)
    return {'vehicle_id': vehicle_id, 'settings': _save(db, user, vehicle['company_id'], payload.settings, vehicle_id=vehicle_id,
                                                        target=('vehicle', vehicle_id))}


def _clear(db: Session, user: User, cid: int, where: str, args: dict, target):
    db.execute(text(f'DELETE FROM in_vehicle_alerts WHERE company_id = :c AND {where}'), {'c': cid, **args})
    audit(db, 'in_vehicle_alerts.clear', actor=user, target_type=target[0], target_id=target[1], company_id=cid, detail={})
    db.commit()
    return {'cleared': True}


@app.delete('/api/v1/fleet/in-vehicle-alerts/groups/{group_id}')
def clear_group_in_vehicle_alerts(group_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    group = _group(db, user, group_id)
    return _clear(db, user, group['company_id'], 'group_id = :g', {'g': group_id}, ('vehicle_group', group_id))


@app.delete('/api/v1/fleet/in-vehicle-alerts/vehicles/{vehicle_id}')
def clear_vehicle_in_vehicle_alerts(vehicle_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    vehicle = _vehicle(db, user, vehicle_id)
    return _clear(db, user, vehicle['company_id'], 'vehicle_id = :v', {'v': vehicle_id}, ('vehicle', vehicle_id))


@app.put('/api/v1/fleet/in-vehicle-alerts/classes/{vehicle_class}')
def put_class_in_vehicle_alerts(vehicle_class: str, payload: AlertsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cls = _class(vehicle_class)
    cid = _company(db, user, payload.company_id, 'super_admin', 'company_admin')
    return {'vehicle_class': cls, 'settings': _save(db, user, cid, payload.settings, vehicle_class=cls, target=('company', cid))}


@app.delete('/api/v1/fleet/in-vehicle-alerts/classes/{vehicle_class}')
def clear_class_in_vehicle_alerts(vehicle_class: str, company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cls = _class(vehicle_class)
    cid = _company(db, user, company_id, 'super_admin', 'company_admin')
    return _clear(db, user, cid, 'vehicle_class = :k', {'k': cls}, ('company', cid))
