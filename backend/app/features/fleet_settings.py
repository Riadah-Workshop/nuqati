"""Per-company thresholds, severity settings and event policy."""

import json
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, delete, select, text
from sqlalchemy.orm import Session

from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope, limited, tenant, chosen_company
from ..db import get_db
from ..models import AppSetting, Company, CompanyClassThresholds, CompanyDrivingSettings, User, Vehicle
from ..speed_limits import SpeedLimits
from .. import event_rules_logic as rules

from ..vehicle_classes import VEHICLE_CLASSES  # noqa: E402  motorcycle, light vehicle, medium truck, heavy truck, bus

class Thresholds(BaseModel):
    speeding_kmh: float = Field(ge=20,le=200)
    harsh_accel_ms2: float = Field(ge=1,le=10)
    harsh_brake_ms2: float = Field(ge=1,le=10)
    aggressive_brake_ms2: float | None = Field(default=None,ge=1,le=20)
    aggressive_accel_ms2: float | None = Field(default=None,ge=1,le=20)
    # Which vehicles the values are for: every vehicle (the company-wide values, and any class's own values are cleared),
    # or only one class (motorcycle MC, light vehicle LV, medium truck MT, heavy truck HV, bus BU).
    apply_to: Literal['all','MC','LV','MT','HV','BU'] = 'all'

def thresholds(db,cid):
    t=db.get(CompanyDrivingSettings,cid)
    return t or CompanyDrivingSettings(company_id=cid,speeding_kmh=100,harsh_accel_ms2=3,harsh_brake_ms2=3)

def severity_settings(db,cid):
    t=thresholds(db,cid)
    row=db.get(AppSetting,f'severity_policy:{cid}')
    try: saved=json.loads(row.value) if row else {}
    except (ValueError,TypeError):saved={}
    return {'aggressive_brake_ms2':saved.get('aggressive_brake_ms2',t.harsh_brake_ms2*1.5),
            'aggressive_accel_ms2':saved.get('aggressive_accel_ms2',t.harsh_accel_ms2*1.5)}

@dataclass(frozen=True)
class EventValues:
    """The event values that apply to one vehicle: speeding limit, harsh and severe acceleration and braking (m/s2)."""
    speeding_kmh: float
    harsh_accel_ms2: float
    harsh_brake_ms2: float
    aggressive_accel_ms2: float
    aggressive_brake_ms2: float
    own: bool = False  # True when the class has values of its own; False when it follows the company-wide values

def company_event_values(db,cid):
    t=thresholds(db,cid);sev=severity_settings(db,cid)
    return EventValues(t.speeding_kmh,t.harsh_accel_ms2,t.harsh_brake_ms2,sev['aggressive_accel_ms2'],sev['aggressive_brake_ms2'])

def _class_rows(db,cid):
    return {r.vehicle_class:r for r in db.scalars(select(CompanyClassThresholds).where(CompanyClassThresholds.company_id==cid)).all()}

def _values_of(row):
    return EventValues(row.speeding_kmh,row.harsh_accel_ms2,row.harsh_brake_ms2,row.aggressive_accel_ms2,row.aggressive_brake_ms2,own=True)

def event_values(db,cid,vehicle_class=None):
    """Values for a vehicle class; the company-wide values when the class has none of its own (or no class is known)."""
    row=_class_rows(db,cid).get(vehicle_class) if vehicle_class in VEHICLE_CLASSES else None
    return _values_of(row) if row is not None else company_event_values(db,cid)

# One vehicle with the rules that can apply to it: its own exception and the rule of its group (at most two rows).
ONE_VEHICLE_SQL = text('''SELECT v.vehicle_class, o.group_id, o.vehicle_id, o.speeding_kmh, o.harsh_accel_ms2, o.harsh_brake_ms2,
        o.aggressive_accel_ms2, o.aggressive_brake_ms2, o.enabled FROM vehicles v
    LEFT JOIN event_rule_overrides o ON o.company_id = v.company_id AND (o.vehicle_id = v.id OR (o.group_id IS NOT NULL AND o.group_id = v.group_id))
    WHERE v.id = :v AND v.company_id = :c''')
MANY_VEHICLES_SQL = text('''SELECT v.id, v.vehicle_class, o.group_id, o.vehicle_id, o.speeding_kmh, o.harsh_accel_ms2, o.harsh_brake_ms2,
        o.aggressive_accel_ms2, o.aggressive_brake_ms2, o.enabled FROM vehicles v
    LEFT JOIN event_rule_overrides o ON o.company_id = v.company_id AND (o.vehicle_id = v.id OR (o.group_id IS NOT NULL AND o.group_id = v.group_id))
    WHERE v.company_id = :c AND v.id IN :ids''').bindparams(bindparam('ids', expanding=True))

def _rule_values(row):
    return EventValues(row['speeding_kmh'],row['harsh_accel_ms2'],row['harsh_brake_ms2'],row['aggressive_accel_ms2'],row['aggressive_brake_ms2'],own=True)

def _applied(rows,class_rows):
    """(values or None, source, the rule's own switches or None) for one vehicle from its joined rows (app/event_rules_logic.py)."""
    vehicle_rule=next((r for r in rows if r['vehicle_id'] is not None),None)
    group_rule=next((r for r in rows if r['group_id'] is not None),None)
    cls=rows[0]['vehicle_class'] if rows else None
    rule,source=rules.pick(vehicle_rule,group_rule,class_rows.get(cls))
    if source=='class':return _values_of(rule),source,None
    if rule is None:return None,source,None
    return _rule_values(rule),source,rules.clean_enabled(rule['enabled'])

def vehicle_rule(db,cid,vehicle_id):
    """(values, source, own switches) that judge one vehicle: its own exception, else its group's rule, else its class, else the
    company. Asked more than once in a request (values, then switches), so the answer is kept on the session for the request."""
    if vehicle_id is None:return company_event_values(db,cid),'company',None
    kept=db.info.setdefault('nuqati_vehicle_rule',{})
    key=(cid,vehicle_id)
    if key not in kept:
        rows=db.execute(ONE_VEHICLE_SQL,{'v':vehicle_id,'c':cid}).mappings().all()
        values,source,enabled=_applied(rows,_class_rows(db,cid))
        kept[key]=(values or company_event_values(db,cid),source,enabled)
    return kept[key]

def forget_vehicle_rules(db):
    """After a rule, a group or a membership changed in this request."""
    db.info.pop('nuqati_vehicle_rule',None)

def event_values_for_vehicle(db,cid,vehicle_id):
    """Values for the vehicle of a trip (see vehicle_rule)."""
    return vehicle_rule(db,cid,vehicle_id)[0]

def class_switches(db,cid):
    """Each vehicle class's own event switches (20 December 2026): {class: {event: on/off}} for the classes that carry some."""
    kept=db.info.setdefault('nuqati_class_switches',{})
    if cid not in kept:
        rows=db.execute(text('SELECT vehicle_class, enabled FROM company_class_switches WHERE company_id = :c'),{'c':cid}).all()
        kept[cid]={cls:rules.clean_enabled(e if isinstance(e,dict) else json.loads(e)) for cls,e in rows}
        kept[cid]={cls:e for cls,e in kept[cid].items() if e}
    return kept[cid]

def forget_class_switches(db):
    db.info.pop('nuqati_class_switches',None)

def switches_for(company_enabled,class_enabled,own_enabled):
    """The company's switches, then the class's, then the vehicle's own rule (or its group's): the most specific wins."""
    return rules.merge_enabled(rules.merge_enabled(company_enabled,class_enabled),own_enabled)

def event_policy_for_vehicle(db,cid,vehicle_id):
    """The company's event switches with the vehicle's class switches and then its own rule's (or its group's) laid over them."""
    policy=event_policy(db,cid)
    own=vehicle_rule(db,cid,vehicle_id)[2]
    cls=None
    if vehicle_id is not None:
        cls=db.execute(text('SELECT vehicle_class FROM vehicles WHERE id = :v AND company_id = :c'),{'v':vehicle_id,'c':cid}).scalar()
    by_class=class_switches(db,cid).get(cls)
    if not own and not by_class:return policy
    return {**policy,'enabled':switches_for(policy['enabled'],by_class,own)}

def speed_limits_for_trips(db,cid,trips):
    """The speeding limit of every trip in `trips` (one lookup for the whole list), for scoring and reports."""
    base=thresholds(db,cid).speeding_kmh
    trips=list(trips or [])
    vehicle_ids=sorted({t.vehicle_id for t in trips if t.vehicle_id is not None})
    if not vehicle_ids:return SpeedLimits(base)
    class_rows=_class_rows(db,cid)
    by_vehicle={}
    for row in db.execute(MANY_VEHICLES_SQL,{'c':cid,'ids':vehicle_ids}).mappings().all():
        by_vehicle.setdefault(row['id'],[]).append(row)
    limits={}
    for vehicle_id,rows in by_vehicle.items():
        values,_source,_enabled=_applied(rows,class_rows)
        if values is not None:limits[vehicle_id]=values.speeding_kmh
    return SpeedLimits(base,{t.id:limits[t.vehicle_id] for t in trips if t.vehicle_id in limits})

def class_values_view(db,cid):
    """What the settings screen shows: the values in use for each class and whether the class has values of its own."""
    rows=_class_rows(db,cid)
    out={}
    for cls in VEHICLE_CLASSES:
        v=_values_of(rows[cls]) if cls in rows else company_event_values(db,cid)
        out[cls]={'speeding_kmh':v.speeding_kmh,'harsh_accel_ms2':v.harsh_accel_ms2,'harsh_brake_ms2':v.harsh_brake_ms2,
                  'aggressive_accel_ms2':v.aggressive_accel_ms2,'aggressive_brake_ms2':v.aggressive_brake_ms2,'own':v.own}
    return out

@app.get('/api/v1/fleet/settings')
def fleet_settings(company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager','representative','workshop_staff')
    cid=chosen_company(user,company_id)
    if cid is None: raise HTTPException(422,'Choose a company')
    scope(user,cid)
    t=thresholds(db,cid)
    return {'company_id':cid,'speeding_kmh':t.speeding_kmh,'harsh_accel_ms2':t.harsh_accel_ms2,'harsh_brake_ms2':t.harsh_brake_ms2,**severity_settings(db,cid),
            'classes':class_values_view(db,cid)}

@app.put('/api/v1/fleet/settings')
def save_fleet_settings(data:Thresholds,company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin')
    cid=chosen_company(user,company_id)
    if cid is None or not db.get(Company,cid): raise HTTPException(422,'Choose a valid company')
    scope(user,cid)
    severity={'aggressive_brake_ms2':data.aggressive_brake_ms2 or data.harsh_brake_ms2*1.5,'aggressive_accel_ms2':data.aggressive_accel_ms2 or data.harsh_accel_ms2*1.5}
    if severity['aggressive_brake_ms2']<=data.harsh_brake_ms2 or severity['aggressive_accel_ms2']<=data.harsh_accel_ms2:raise HTTPException(422,'Aggressive thresholds must exceed harsh thresholds')
    if data.apply_to=='all':
        # the company-wide values, and every class follows them again (a class's own row is removed)
        t=db.get(CompanyDrivingSettings,cid)
        if not t: t=CompanyDrivingSettings(company_id=cid);db.add(t)
        for k in ('speeding_kmh','harsh_accel_ms2','harsh_brake_ms2'):setattr(t,k,getattr(data,k))
        row=db.get(AppSetting,f'severity_policy:{cid}')
        if row:row.value=json.dumps(severity)
        else:db.add(AppSetting(key=f'severity_policy:{cid}',value=json.dumps(severity)))
        db.execute(delete(CompanyClassThresholds).where(CompanyClassThresholds.company_id==cid))
    else:
        # only this class gets the values; the company-wide values and the other classes stay as they are
        row=db.get(CompanyClassThresholds,(cid,data.apply_to))
        if row is None:
            row=CompanyClassThresholds(company_id=cid,vehicle_class=data.apply_to);db.add(row)
        row.speeding_kmh=data.speeding_kmh;row.harsh_accel_ms2=data.harsh_accel_ms2;row.harsh_brake_ms2=data.harsh_brake_ms2
        row.aggressive_accel_ms2=severity['aggressive_accel_ms2'];row.aggressive_brake_ms2=severity['aggressive_brake_ms2']
    audit(db,'settings.thresholds_update',actor=user,target_type='company',target_id=cid,company_id=cid,
          detail={'apply_to':data.apply_to,'speeding_kmh':data.speeding_kmh,'harsh_accel_ms2':data.harsh_accel_ms2,'harsh_brake_ms2':data.harsh_brake_ms2})
    db.commit()
    return {'company_id':cid,**data.model_dump(),**severity,'classes':class_values_view(db,cid)}

EVENT_KINDS = ('speeding', 'excessive_speeding', 'harsh_acceleration', 'excessive_harsh_acceleration', 'harsh_braking', 'excessive_harsh_braking', 'harsh_cornering', 'geofence_entry', 'geofence_exit', 'geofence_restricted')

# Company-specific event switches are stored in existing AppSetting records (no migration).
def event_policy(db, cid):
    key=f'driving_event_policy:{cid}'
    setting=db.get(AppSetting,key)
    try: raw=json.loads(setting.value) if setting else {}
    except (ValueError,TypeError): raw={}
    return {'enabled':{kind:raw.get('enabled',{}).get(kind,True) is True for kind in EVENT_KINDS},
            'enforce_gps_conditions':raw.get('enforce_gps_conditions',True) is True}

class EventPolicyIn(BaseModel):
    enabled: dict[str,bool]
    enforce_gps_conditions: bool = True

@app.get('/api/v1/fleet/event-policy')
def get_event_policy(company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager','representative','workshop_staff')
    cid=chosen_company(user,company_id)
    if cid is None or not db.get(Company,cid): raise HTTPException(422,'Choose a valid company')
    scope(user,cid)
    return {'company_id':cid,**event_policy(db,cid)}

@app.put('/api/v1/fleet/event-policy')
def put_event_policy(data:EventPolicyIn,company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin')
    cid=chosen_company(user,company_id)
    if cid is None or not db.get(Company,cid): raise HTTPException(422,'Choose a valid company')
    scope(user,cid)
    if set(data.enabled)!=set(EVENT_KINDS): raise HTTPException(422,'Provide all event switches')
    key=f'driving_event_policy:{cid}'
    setting=db.get(AppSetting,key)
    if setting is None: setting=AppSetting(key=key,value='{}');db.add(setting)
    setting.value=json.dumps(data.model_dump())
    audit(db,'settings.event_policy_update',actor=user,target_type='company',target_id=cid,company_id=cid,detail={'enabled':data.enabled})
    db.commit()
    return {'company_id':cid,**event_policy(db,cid)}
