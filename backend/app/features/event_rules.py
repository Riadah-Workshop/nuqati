"""Event rules at three levels (the rules: app/event_rules_logic.py; the lookups: features/fleet_settings.py).

* `GET    /api/v1/fleet/event-rules`                          everything the "Event rules" screen shows: the company's default,
                                                              the five classes, the groups, and for every vehicle which rule judges it
* `POST   /api/v1/fleet/event-rules/groups`                   make a group (a name and its vehicles)
* `PUT    /api/v1/fleet/event-rules/groups/{group_id}`        rename it and set which vehicles are in it
* `DELETE /api/v1/fleet/event-rules/groups/{group_id}`        remove it; its vehicles go back to their class or the company's default
* `PUT    /api/v1/fleet/event-rules/groups/{group_id}/rule`   give the group its own values and switches
* `DELETE /api/v1/fleet/event-rules/groups/{group_id}/rule`   the group follows the level above it again
* `PUT    /api/v1/fleet/event-rules/vehicles/{vehicle_id}/rule`     one vehicle's exception
* `DELETE /api/v1/fleet/event-rules/vehicles/{vehicle_id}/rule`     the vehicle follows its group, class or company again
* `PUT    /api/v1/fleet/event-rules/classes/{vehicle_class}/switches`  a class's own event switches (20 December 2026)
* `DELETE /api/v1/fleet/event-rules/classes/{vehicle_class}/switches`  the class follows the company's switches again

Reading: the roles that read the other settings. Changing: Super Admin and company admin. Changes go to the security audit.
The company's default and the class values keep their own routes (`/api/v1/fleet/settings`, `/api/v1/fleet/event-policy`)."""
import json

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import event_rules_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import Company, User
from .fleet_settings import (VEHICLE_CLASSES, _class_rows, _values_of, class_switches, company_event_values, event_policy, forget_class_switches,
                             forget_vehicle_rules, switches_for)

READERS = ('super_admin', 'company_admin', 'fleet_manager', 'representative', 'workshop_staff')
MAX_GROUPS = 50


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    vehicle_ids: list[int] = Field(default_factory=list, max_length=5000)
    company_id: int | None = None


class RuleIn(BaseModel):
    speeding_kmh: float
    harsh_accel_ms2: float
    harsh_brake_ms2: float
    aggressive_accel_ms2: float
    aggressive_brake_ms2: float
    enabled: dict | None = None


def _company(db: Session, user: User, company_id, *roles) -> int:
    allow(user, *roles)
    cid = chosen_company(user, company_id)
    if cid is None or not db.get(Company, cid):
        raise HTTPException(422, 'Choose a valid company')
    scope(user, cid)
    return cid


def _group(db: Session, user: User, group_id: int):
    allow(user, 'super_admin', 'company_admin')
    row = db.execute(text('SELECT id, company_id, name FROM vehicle_groups WHERE id = :i'), {'i': group_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Group not found')
    scope(user, row['company_id'])
    return row


def _vehicle(db: Session, user: User, vehicle_id: int):
    allow(user, 'super_admin', 'company_admin')
    row = db.execute(text('SELECT id, company_id, plate_number FROM vehicles WHERE id = :i'), {'i': vehicle_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, row['company_id'])
    return row


def _plain(values) -> dict:
    return {key: getattr(values, key) for key in rules.VALUE_KEYS}


def _rule_view(row):
    return None if row is None else {**{key: row[key] for key in rules.VALUE_KEYS}, 'enabled': rules.clean_enabled(row['enabled'])}


SET_MEMBERS_OUT = text('UPDATE vehicles SET group_id = NULL WHERE company_id = :c AND group_id = :g AND id NOT IN :ids').bindparams(
    bindparam('ids', expanding=True))
SET_MEMBERS_IN = text('UPDATE vehicles SET group_id = :g WHERE company_id = :c AND id IN :ids').bindparams(bindparam('ids', expanding=True))


def _set_members(db: Session, cid: int, group_id: int, vehicle_ids) -> int:
    """The group holds exactly these vehicles of the company. A vehicle that was in another group moves to this one."""
    ids = sorted({int(i) for i in vehicle_ids})
    if ids:
        db.execute(SET_MEMBERS_OUT, {'c': cid, 'g': group_id, 'ids': ids})
        return db.execute(SET_MEMBERS_IN, {'c': cid, 'g': group_id, 'ids': ids}).rowcount
    db.execute(text('UPDATE vehicles SET group_id = NULL WHERE company_id = :c AND group_id = :g'), {'c': cid, 'g': group_id})
    return 0


@app.get('/api/v1/fleet/event-rules')
def event_rules(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, company_id, *READERS)
    company = company_event_values(db, cid)
    policy = event_policy(db, cid)
    class_rows = _class_rows(db, cid)
    by_class = class_switches(db, cid)
    classes = {cls: {**_plain(_values_of(class_rows[cls]) if cls in class_rows else company), 'own': cls in class_rows,
                     'switches': by_class.get(cls), 'enabled': {kind: switches_for(policy['enabled'], by_class.get(cls), None)[kind] for kind in rules.DRIVING_KINDS}}
               for cls in VEHICLE_CLASSES}
    overrides = db.execute(text('''SELECT group_id, vehicle_id, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2, aggressive_accel_ms2,
                                          aggressive_brake_ms2, enabled FROM event_rule_overrides WHERE company_id = :c'''), {'c': cid}).mappings().all()
    group_rules = {row['group_id']: row for row in overrides if row['group_id'] is not None}
    vehicle_rules = {row['vehicle_id']: row for row in overrides if row['vehicle_id'] is not None}
    groups = [{'id': row['id'], 'name': row['name'], 'vehicles': 0, 'rule': _rule_view(group_rules.get(row['id']))}
              for row in db.execute(text('SELECT id, name FROM vehicle_groups WHERE company_id = :c ORDER BY name'), {'c': cid}).mappings().all()]
    by_id = {group['id']: group for group in groups}
    vehicles = []
    for row in db.execute(text('''SELECT id, plate_number, make_model, vehicle_class, group_id FROM vehicles
                                  WHERE company_id = :c ORDER BY plate_number'''), {'c': cid}).mappings().all():
        group = by_id.get(row['group_id'])
        if group is not None:
            group['vehicles'] += 1
        rule, source = rules.pick(vehicle_rules.get(row['id']), group_rules.get(row['group_id']), class_rows.get(row['vehicle_class']))
        values = _plain(_values_of(rule)) if source == 'class' else {key: rule[key] for key in rules.VALUE_KEYS} if rule is not None else _plain(company)
        own_switches = rules.clean_enabled(rule['enabled']) if source in ('vehicle', 'group') else None
        vehicles.append({'id': row['id'], 'plate': row['plate_number'], 'make_model': row['make_model'], 'vehicle_class': row['vehicle_class'],
                         'group_id': row['group_id'], 'source': source, 'values': values,
                         'enabled': {kind: switches_for(policy['enabled'], by_class.get(row['vehicle_class']), own_switches)[kind] for kind in rules.DRIVING_KINDS},
                         'rule': _rule_view(vehicle_rules.get(row['id']))})
    return {'company_id': cid, 'company': {**_plain(company), 'enabled': policy['enabled'], 'enforce_gps_conditions': policy['enforce_gps_conditions']},
            'classes': classes, 'groups': groups, 'vehicles': vehicles, 'driving_kinds': list(rules.DRIVING_KINDS)}


@app.post('/api/v1/fleet/event-rules/groups', status_code=201)
def create_vehicle_group(payload: GroupIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, payload.company_id, 'super_admin', 'company_admin')
    name = rules.clean_name(payload.name)
    if not name:
        raise HTTPException(422, 'Give the group a name')
    if db.execute(text('SELECT count(*) FROM vehicle_groups WHERE company_id = :c'), {'c': cid}).scalar_one() >= MAX_GROUPS:
        raise HTTPException(422, f'A company can have at most {MAX_GROUPS} groups')
    try:
        group_id = db.execute(text('INSERT INTO vehicle_groups (company_id, name, created_by) VALUES (:c, :n, :u) RETURNING id'),
                              {'c': cid, 'n': name, 'u': user.id}).scalar_one()
        members = _set_members(db, cid, group_id, payload.vehicle_ids)
        audit(db, 'event_rules.group_create', actor=user, target_type='vehicle_group', target_id=group_id, company_id=cid,
              detail={'name': name, 'vehicles': members})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'A group with this name exists')
    forget_vehicle_rules(db)
    return {'id': group_id, 'name': name, 'vehicles': members, 'rule': None}


@app.put('/api/v1/fleet/event-rules/groups/{group_id}')
def update_vehicle_group(group_id: int, payload: GroupIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _group(db, user, group_id)
    name = rules.clean_name(payload.name)
    if not name:
        raise HTTPException(422, 'Give the group a name')
    try:
        db.execute(text('UPDATE vehicle_groups SET name = :n WHERE id = :i'), {'n': name, 'i': group_id})
        members = _set_members(db, row['company_id'], group_id, payload.vehicle_ids)
        audit(db, 'event_rules.group_update', actor=user, target_type='vehicle_group', target_id=group_id, company_id=row['company_id'],
              detail={'name': name, 'vehicles': members})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'A group with this name exists')
    forget_vehicle_rules(db)
    return {'id': group_id, 'name': name, 'vehicles': members}


@app.delete('/api/v1/fleet/event-rules/groups/{group_id}')
def delete_vehicle_group(group_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _group(db, user, group_id)
    # the group's rule goes with it and its vehicles lose the group (ON DELETE CASCADE / SET NULL in migration 0022)
    db.execute(text('DELETE FROM vehicle_groups WHERE id = :i'), {'i': group_id})
    audit(db, 'event_rules.group_delete', actor=user, target_type='vehicle_group', target_id=group_id, company_id=row['company_id'],
          detail={'name': row['name']})
    db.commit()
    forget_vehicle_rules(db)
    return {'deleted': True}


def _save_rule(db: Session, user: User, cid: int, payload: RuleIn, group_id, vehicle_id):
    values = {key: getattr(payload, key) for key in rules.VALUE_KEYS}
    problem = rules.values_problem(values)
    if problem:
        raise HTTPException(422, problem)
    enabled = rules.clean_enabled(payload.enabled)
    params = {**values, 'c': cid, 'g': group_id, 'v': vehicle_id, 'e': json.dumps(enabled) if enabled else None, 'u': user.id}
    changed = db.execute(text('''UPDATE event_rule_overrides SET speeding_kmh = :speeding_kmh, harsh_accel_ms2 = :harsh_accel_ms2,
            harsh_brake_ms2 = :harsh_brake_ms2, aggressive_accel_ms2 = :aggressive_accel_ms2, aggressive_brake_ms2 = :aggressive_brake_ms2,
            enabled = CAST(:e AS jsonb), updated_by = :u, updated_at = now()
            WHERE company_id = :c AND group_id IS NOT DISTINCT FROM CAST(:g AS bigint) AND vehicle_id IS NOT DISTINCT FROM CAST(:v AS integer)'''),
                         params).rowcount
    if not changed:
        db.execute(text('''INSERT INTO event_rule_overrides (company_id, group_id, vehicle_id, speeding_kmh, harsh_accel_ms2, harsh_brake_ms2,
                aggressive_accel_ms2, aggressive_brake_ms2, enabled, updated_by)
                VALUES (:c, :g, :v, :speeding_kmh, :harsh_accel_ms2, :harsh_brake_ms2, :aggressive_accel_ms2, :aggressive_brake_ms2,
                        CAST(:e AS jsonb), :u)'''), params)
    audit(db, 'event_rules.rule_save', actor=user, target_type='vehicle_group' if group_id is not None else 'vehicle',
          target_id=group_id if group_id is not None else vehicle_id, company_id=cid,
          detail={**values, 'switches': sorted(kind for kind, on in (enabled or {}).items() if not on)})
    db.commit()
    forget_vehicle_rules(db)
    return {**values, 'enabled': enabled}


def _clear_rule(db: Session, user: User, cid: int, group_id, vehicle_id):
    removed = db.execute(text('''DELETE FROM event_rule_overrides WHERE company_id = :c AND group_id IS NOT DISTINCT FROM CAST(:g AS bigint)
                                 AND vehicle_id IS NOT DISTINCT FROM CAST(:v AS integer)'''), {'c': cid, 'g': group_id, 'v': vehicle_id}).rowcount
    if removed:
        audit(db, 'event_rules.rule_clear', actor=user, target_type='vehicle_group' if group_id is not None else 'vehicle',
              target_id=group_id if group_id is not None else vehicle_id, company_id=cid)
    db.commit()
    forget_vehicle_rules(db)
    return {'cleared': bool(removed)}


@app.put('/api/v1/fleet/event-rules/groups/{group_id}/rule')
def save_group_rule(group_id: int, payload: RuleIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _group(db, user, group_id)
    return _save_rule(db, user, row['company_id'], payload, group_id, None)


@app.delete('/api/v1/fleet/event-rules/groups/{group_id}/rule')
def clear_group_rule(group_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _group(db, user, group_id)
    return _clear_rule(db, user, row['company_id'], group_id, None)


@app.put('/api/v1/fleet/event-rules/vehicles/{vehicle_id}/rule')
def save_vehicle_rule(vehicle_id: int, payload: RuleIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _vehicle(db, user, vehicle_id)
    return _save_rule(db, user, row['company_id'], payload, None, vehicle_id)


@app.delete('/api/v1/fleet/event-rules/vehicles/{vehicle_id}/rule')
def clear_vehicle_rule(vehicle_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _vehicle(db, user, vehicle_id)
    return _clear_rule(db, user, row['company_id'], None, vehicle_id)


class SwitchesIn(BaseModel):
    enabled: dict
    company_id: int | None = None


def _class(vehicle_class: str) -> str:
    if vehicle_class not in VEHICLE_CLASSES:
        raise HTTPException(404, 'Unknown vehicle class')
    return vehicle_class


@app.put('/api/v1/fleet/event-rules/classes/{vehicle_class}/switches')
def save_class_switches(vehicle_class: str, payload: SwitchesIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cls = _class(vehicle_class)
    cid = _company(db, user, payload.company_id, 'super_admin', 'company_admin')
    enabled = rules.clean_enabled(payload.enabled)
    if not enabled:
        raise HTTPException(422, 'Choose at least one driving event, or remove the class switches')
    db.execute(text('''INSERT INTO company_class_switches (company_id, vehicle_class, enabled, updated_by) VALUES (:c, :k, CAST(:e AS jsonb), :u)
                       ON CONFLICT (company_id, vehicle_class) DO UPDATE SET enabled = EXCLUDED.enabled, updated_by = EXCLUDED.updated_by,
                       updated_at = now()'''), {'c': cid, 'k': cls, 'e': json.dumps(enabled), 'u': user.id})
    audit(db, 'event_rules.class_switches_save', actor=user, target_type='company', target_id=cid, company_id=cid,
          detail={'vehicle_class': cls, 'off': sorted(kind for kind, on in enabled.items() if not on)})
    db.commit()
    forget_class_switches(db)
    return {'vehicle_class': cls, 'enabled': enabled}


@app.delete('/api/v1/fleet/event-rules/classes/{vehicle_class}/switches')
def clear_class_switches(vehicle_class: str, company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cls = _class(vehicle_class)
    cid = _company(db, user, company_id, 'super_admin', 'company_admin')
    removed = db.execute(text('DELETE FROM company_class_switches WHERE company_id = :c AND vehicle_class = :k'), {'c': cid, 'k': cls}).rowcount
    if removed:
        audit(db, 'event_rules.class_switches_clear', actor=user, target_type='company', target_id=cid, company_id=cid, detail={'vehicle_class': cls})
    db.commit()
    forget_class_switches(db)
    return {'cleared': bool(removed)}
