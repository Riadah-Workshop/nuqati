"""Geofence zones (phase 4 settings) and the geometry helpers that evaluate them."""

import base64
import binascii
import csv
import io
import json
import math
import secrets
from datetime import timezone
from typing import Literal

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope, limited, tenant, chosen_company
from ..db import get_db
from ..rate_limits import limit
from .. import geofence_zone_logic as zone_rules
from .. import harsh_events
from ..models import AppSetting, Company, DriverLocation, User, Vehicle

# Phase 4: circular, rectangular and polygon geofences and risk policies. Stored per company in existing AppSetting.
# All rules are evaluated server-side on uploaded GPS samples, including delayed offline samples.
class GeoZoneIn(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    latitude: float = Field(ge=-90,le=90)
    longitude: float = Field(ge=-180,le=180)
    radius_m: float = Field(ge=50,le=20000)
    mode: str = Field(default='restricted',pattern='^(restricted|monitor)$')
    speed_limit_kmh: float | None = Field(default=None,ge=10,le=200)
    vehicle_ids: list[int] | None = None  # None = all vehicles in this company
    shape: Literal['circle','rectangle','polygon'] = 'circle'
    polygon_points: list[list[float]] | None = None  # [[latitude, longitude], ...]
    # December 2026 (app/geofence_zone_logic.py): what the place is, and the longest a visit should last.
    kind: Literal['customer','depot','workshop','fuel','restricted','other','custom'] | None = None
    kind_label: str | None = Field(default=None,max_length=40)
    max_visit_minutes: int | None = Field(default=None,ge=5,le=43200)

    @model_validator(mode='after')
    def validate_geometry(self):
        if self.kind is None: self.kind='restricted' if self.mode=='restricted' else 'other'
        if self.kind=='restricted': self.mode='restricted'
        self.kind_label=(self.kind_label or '').strip() or None
        if self.kind=='custom' and not self.kind_label: raise ValueError('Name the type')
        if self.kind!='custom': self.kind_label=None
        if self.shape == 'circle':
            if self.polygon_points:
                raise ValueError('Circle cannot have polygon points')
            self.polygon_points = None
            return self
        points = self.polygon_points or []
        if len(points) < (4 if self.shape == 'rectangle' else 3) or len(points) > 60:
            raise ValueError('Provide 3–60 polygon corners, or 4 rectangle corners')
        if self.shape == 'rectangle' and len(points) != 4:
            raise ValueError('Rectangle requires four corners')
        if any(len(p) != 2 or any(not math.isfinite(v) for v in p) or abs(p[0]) > 90 or abs(p[1]) > 180 for p in points):
            raise ValueError('Invalid latitude/longitude vertices')
        if any(points[i] == points[(i + 1) % len(points)] for i in range(len(points))):
            raise ValueError('Duplicate consecutive vertices')
        # Reject zero-area and self-intersecting boundaries before storing policy.
        xy=[(p[1],p[0]) for p in points]
        area=abs(sum(xy[i][0]*xy[(i+1)%len(xy)][1]-xy[(i+1)%len(xy)][0]*xy[i][1] for i in range(len(xy))))
        if area < 1e-10:
            raise ValueError('Geofence polygon is too small or has no area')
        def crosses(a,b,c,d):
            def orient(u,v,w): return (v[0]-u[0])*(w[1]-u[1])-(v[1]-u[1])*(w[0]-u[0])
            return orient(a,b,c)*orient(a,b,d)<0 and orient(c,d,a)*orient(c,d,b)<0
        for i in range(len(xy)):
            for j in range(i+2,len(xy)):
                if i == 0 and j == len(xy)-1: continue
                if crosses(xy[i],xy[(i+1)%len(xy)],xy[j],xy[(j+1)%len(xy)]):
                    raise ValueError('Geofence polygon must not cross itself')
        return self

class ZoneImportIn(BaseModel):
    filename: str = Field(min_length=1,max_length=200)
    content_b64: str = Field(min_length=1,max_length=1_400_000)
    check_only: bool = True

class ZoneVehiclesIn(BaseModel):
    vehicle_ids: list[int] | None = None

class Phase4SettingsIn(BaseModel):
    # Defaults since December 2026 (were 3.5 and 20): an ordinary junction turn at 25 km/h is about 3.6 m/s2. Saved values are untouched.
    cornering_ms2: float = Field(default=4.0,ge=1.5,le=10)
    min_cornering_speed_kmh: float = Field(default=25,ge=5,le=100)
    # The phone's motion sensors as a second witness: a harsh event the GPS shows is dropped by the phone when its accelerometer felt
    # less than half of the limit. Off until a company has tried it on the road.
    motion_sensor_check: bool = False
    # Crash detection (features/crash_checks.py): 'off', 'trial' (the phone watches and reports without a word to anyone, the default)
    # or 'on' (the driver is asked "Are you OK?"; no answer or "Call for help" alerts the company's managers).
    crash_detection: Literal['off', 'trial', 'on'] = 'trial'
    # Speeding by the road's own limit (road_speed_check.py): 'off' (the default), 'trial' (results are listed, nothing changes) or
    # 'on' (a stretch of speeding the phone did not already flag becomes a speeding event, counted in the score).
    road_speed: Literal['off', 'trial', 'on'] = 'off'
    # Another app uses the phone's camera (a video call) above this speed during a trip: recorded and the driver is warned.
    # The speed above which phone use while driving is recorded (calls, typing or using an app, a camera in use). 20 since December
    # 2026 (it was 30); the name is kept because phones and saved settings use it.
    camera_use_speed_kmh: float = Field(default=20,ge=5,le=120)
    risk_medium_below: int = Field(default=85,ge=1,le=100)
    risk_high_below: int = Field(default=70,ge=1,le=99)
    risk_critical_below: int = Field(default=50,ge=0,le=98)

def _setting_json(db,key,default):
    row=db.get(AppSetting,key)
    try: return json.loads(row.value) if row else default
    except (TypeError,ValueError): return default

def phase4_settings(db,cid):
    defaults=Phase4SettingsIn().model_dump()
    values=_setting_json(db,f'phase4_settings:{cid}',{})
    return {**defaults,**{k:v for k,v in values.items() if k in defaults}}

def phase4_zones(db,cid):
    return _setting_json(db,f'phase4_zones:{cid}',[])

def _company_for_policy(db,user,company_id):
    allow(user,'super_admin','company_admin','fleet_manager','representative','workshop_staff')
    cid=chosen_company(user,company_id)
    if cid is None or not db.get(Company,cid): raise HTTPException(422,'Choose a valid company')
    scope(user,cid)
    return cid

@app.get('/api/v1/fleet/phase4')
def get_phase4(company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    cid=_company_for_policy(db,user,company_id)
    return {'company_id':cid,'settings':phase4_settings(db,cid),'zones':phase4_zones(db,cid)}

@app.put('/api/v1/fleet/phase4/settings')
def put_phase4_settings(data:Phase4SettingsIn,company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin')
    cid=_company_for_policy(db,user,company_id)
    if not data.risk_critical_below<data.risk_high_below<data.risk_medium_below:
        raise HTTPException(422,'Risk thresholds must be strictly increasing')
    values=data.model_dump()
    if 'road_speed' not in data.model_fields_set:
        values['road_speed']=phase4_settings(db,cid).get('road_speed','off')   # set on the Road Speed page since December 2026
    key=f'phase4_settings:{cid}';row=db.get(AppSetting,key)
    if row: row.value=json.dumps(values)
    else: db.add(AppSetting(key=key,value=json.dumps(values)))
    audit(db,'geofence.settings_update',actor=user,target_type='company',target_id=cid,company_id=cid)
    db.commit();return {'settings':phase4_settings(db,cid)}

@app.post('/api/v1/fleet/phase4/zones')
def add_phase4_zone(data:GeoZoneIn,company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin')
    cid=_company_for_policy(db,user,company_id)
    zones=phase4_zones(db,cid)
    if len(zones)>=zone_rules.MAX_ZONES: raise HTTPException(422,f'Maximum {zone_rules.MAX_ZONES} geofences per company')
    if data.vehicle_ids is not None:
        selected=set(data.vehicle_ids)
        if len(selected)!=len(data.vehicle_ids) or not selected or db.query(Vehicle.id).filter(Vehicle.company_id==cid,Vehicle.id.in_(selected)).count()!=len(selected):
            raise HTTPException(422,'Select valid company vehicles, or use all vehicles')
    zone={'id':secrets.token_hex(8),**data.model_dump()}
    zones.append(zone);key=f'phase4_zones:{cid}';row=db.get(AppSetting,key)
    if row:row.value=json.dumps(zones)
    else:db.add(AppSetting(key=key,value=json.dumps(zones)))
    audit(db,'geofence.zone_add',actor=user,target_type='geofence',target_id=zone['id'],company_id=cid,detail={'name':data.name})
    db.commit();return zone

def _sheet_rows(filename,raw):
    """The cells of the first sheet of an Excel file, or of a CSV file, as lists."""
    if filename.lower().endswith('.csv'):
        try: text_value=raw.decode('utf-8-sig')
        except UnicodeDecodeError: raise HTTPException(422,'Save the CSV file as UTF-8')
        return [row for row in csv.reader(io.StringIO(text_value))][:zone_rules.MAX_IMPORT_ROWS+50]
    if not filename.lower().endswith('.xlsx'): raise HTTPException(422,'Choose an Excel (.xlsx) or CSV file')
    # An .xlsx is a zip: a small file can unpack to gigabytes. Refuse one that unpacks to more than 20 MB or holds too many parts.
    try:
        import zipfile
        with zipfile.ZipFile(io.BytesIO(raw)) as packed:
            parts=packed.infolist()
            if len(parts)>200 or sum(part.file_size for part in parts)>zone_rules.MAX_IMPORT_UNPACKED_BYTES: raise HTTPException(422,'This Excel file is too large when opened')
    except HTTPException: raise
    except Exception: raise HTTPException(422,'This Excel file could not be read')
    try:
        from openpyxl import load_workbook
        book=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        sheet=book.worksheets[0]
        rows=[list(row)[:30] for row in sheet.iter_rows(max_row=zone_rules.MAX_IMPORT_ROWS+50,max_col=30,values_only=True)]
        book.close()
        return rows
    except HTTPException: raise
    except Exception: raise HTTPException(422,'This Excel file could not be read')

@app.post('/api/v1/fleet/phase4/zones/import',dependencies=[Depends(limit('service_upload'))])
def import_phase4_zones(data:ZoneImportIn,company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """Many circle zones from one sheet. With `check_only` (the default) nothing is saved: the reply says what would be added and
    every row that is wrong. One wrong row and nothing is imported."""
    allow(user,'super_admin','company_admin')
    cid=_company_for_policy(db,user,company_id)
    try: raw=base64.b64decode(data.content_b64,validate=True)
    except (binascii.Error,ValueError): raise HTTPException(422,'The file did not arrive whole')
    if len(raw)>zone_rules.MAX_IMPORT_BYTES: raise HTTPException(422,'The file is larger than 1 MB')
    zones=phase4_zones(db,cid)
    result=zone_rules.read_rows(_sheet_rows(data.filename,raw),[z.get('name') or '' for z in zones],zone_rules.MAX_ZONES-len(zones))
    reply={'rows':result['rows'],'problems':result['problems'],'imported':0,
           'zones':[{'name':z['name'],'kind':z['kind'],'kind_label':z['kind_label'],'radius_m':z['radius_m']} for z in result['zones']]}
    if data.check_only or result['problems'] or not result['zones']: return reply
    added=[{'id':secrets.token_hex(8),**GeoZoneIn(**z).model_dump()} for z in result['zones']]
    zones.extend(added);key=f'phase4_zones:{cid}';row=db.get(AppSetting,key)
    if row:row.value=json.dumps(zones)
    else:db.add(AppSetting(key=key,value=json.dumps(zones)))
    audit(db,'geofence.zone_import',actor=user,target_type='company',target_id=cid,company_id=cid,detail={'zones':len(added),'file':data.filename[:120]})
    db.commit()
    return {**reply,'imported':len(added)}

@app.put('/api/v1/fleet/phase4/zones/{zone_id}')
def update_phase4_zone(zone_id:str,data:GeoZoneIn,company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """Change a geofence in place: name, shape, place, size, mode, speed limit, vehicles. It keeps its id, so the crossings and visits
    already recorded stay with it; from now on the new boundary is the one that counts."""
    allow(user,'super_admin','company_admin')
    cid=_company_for_policy(db,user,company_id)
    if data.vehicle_ids is not None:
        selected=set(data.vehicle_ids)
        if len(selected)!=len(data.vehicle_ids) or not selected or db.query(Vehicle.id).filter(Vehicle.company_id==cid,Vehicle.id.in_(selected)).count()!=len(selected):
            raise HTTPException(422,'Select valid company vehicles, or use all vehicles')
    zones=phase4_zones(db,cid)
    index=next((i for i,z in enumerate(zones) if z['id']==zone_id),None)
    if index is None:raise HTTPException(404,'Geofence not found')
    before=zones[index]
    zones[index]={'id':zone_id,**data.model_dump()}
    db.get(AppSetting,f'phase4_zones:{cid}').value=json.dumps(zones)
    audit(db,'geofence.zone_update',actor=user,target_type='geofence',target_id=zone_id,company_id=cid,
          detail={'name':data.name,'was':before.get('name'),'shape':data.shape,'moved':(before.get('latitude'),before.get('longitude'))!=(data.latitude,data.longitude) or before.get('polygon_points')!=data.polygon_points})
    db.commit()
    return zones[index]

@app.put('/api/v1/fleet/phase4/zones/{zone_id}/vehicles')
def update_phase4_zone_vehicles(zone_id:str,data:ZoneVehiclesIn,company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin')
    cid=_company_for_policy(db,user,company_id)
    selected=data.vehicle_ids
    if selected is not None:
        ids=set(selected)
        if not ids or len(ids)!=len(selected) or db.query(Vehicle.id).filter(Vehicle.company_id==cid,Vehicle.id.in_(ids)).count()!=len(ids):
            raise HTTPException(422,'Invalid vehicle selection')
    zones=phase4_zones(db,cid)
    zone=next((z for z in zones if z['id']==zone_id),None)
    if zone is None:raise HTTPException(404,'Geofence not found')
    zone['vehicle_ids']=selected
    db.get(AppSetting,f'phase4_zones:{cid}').value=json.dumps(zones)
    audit(db,'geofence.zone_vehicles_update',actor=user,target_type='geofence',target_id=zone_id,company_id=cid)
    db.commit()
    return zone

@app.delete('/api/v1/fleet/phase4/zones/{zone_id}')
def delete_phase4_zone(zone_id:str,company_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin')
    cid=_company_for_policy(db,user,company_id);zones=phase4_zones(db,cid)
    remaining=[z for z in zones if z['id']!=zone_id]
    if len(remaining)==len(zones):raise HTTPException(404,'Geofence not found')
    db.get(AppSetting,f'phase4_zones:{cid}').value=json.dumps(remaining)
    audit(db,'geofence.zone_delete',actor=user,target_type='geofence',target_id=zone_id,company_id=cid)
    db.commit();return {'deleted':True}

def _distance_m(lat1,lon1,lat2,lon2):
    a1,a2=math.radians(lat1),math.radians(lat2)
    h=math.sin((a2-a1)/2)**2+math.cos(a1)*math.cos(a2)*math.sin(math.radians(lon2-lon1)/2)**2
    return 12742000*math.asin(min(1.0,math.sqrt(max(0,h))))

def _zone_contains(zone, latitude, longitude):
    if zone.get('shape', 'circle') == 'circle':
        return _distance_m(latitude, longitude, zone['latitude'], zone['longitude']) <= zone['radius_m']
    points=zone.get('polygon_points') or []
    if len(points)<3:return False
    # Even/odd ray casting. Coordinates are (latitude, longitude), not GeoJSON order.
    inside=False
    j=len(points)-1
    for i, point in enumerate(points):
        yi,xi=point;yj,xj=points[j]
        if (yi>latitude)!=(yj>latitude):
            crossing=xi+(latitude-yi)*(xj-xi)/(yj-yi)
            if longitude<crossing:inside=not inside
        j=i
    return inside

def _zone_boundary_distance_m(zone, latitude, longitude):
    if zone.get('shape', 'circle') == 'circle':
        return abs(_distance_m(latitude,longitude,zone['latitude'],zone['longitude'])-zone['radius_m'])
    points=zone.get('polygon_points') or []
    if len(points)<3:return float('inf')
    # Equirectangular local projection is sufficiently accurate at GPS precision.
    scale_lon=111320*math.cos(math.radians(latitude));scale_lat=111195
    best=float('inf')
    for i,(a,b) in enumerate(points):
        c,d=points[(i+1)%len(points)]
        x1=(b-longitude)*scale_lon;y1=(a-latitude)*scale_lat
        x2=(d-longitude)*scale_lon;y2=(c-latitude)*scale_lat
        length=(x2-x1)**2+(y2-y1)**2
        t=max(0,min(1,-(x1*(x2-x1)+y1*(y2-y1))/length)) if length else 0
        best=min(best,math.hypot(x1+t*(x2-x1),y1+t*(y2-y1)))
    return best

def _heading_degrees(lat1,lon1,lat2,lon2):
    lat1,lat2=math.radians(lat1),math.radians(lat2);delta=math.radians(lon2-lon1)
    y=math.sin(delta)*math.cos(lat2)
    x=math.cos(lat1)*math.sin(lat2)-math.sin(lat1)*math.cos(lat2)*math.cos(delta)
    return (math.degrees(math.atan2(y,x))+360)%360

def phase4_candidates(db,trip,previous,data,captured,newest=None):
    events=[];cfg=phase4_settings(db,trip.company_id)
    if data.accuracy_m>25:return events
    # The trip's three newest points, newest first; submit_sample has already read them.
    points=newest if newest is not None else db.scalars(select(DriverLocation).where(DriverLocation.trip_id==trip.id).order_by(DriverLocation.id.desc()).limit(3)).all()
    # The current sample has been added to this Session; use only previous persisted points.
    if previous and len(points)>=3 and data.speed_kmh>=cfg['min_cornering_speed_kmh']:
        before=points[2];middle=previous
        # Two legs long enough to carry a heading, and a turn of 18 degrees a second or more (app/harsh_events.py).
        def point(p):
            at=p.recorded_at.replace(tzinfo=timezone.utc) if p.recorded_at.tzinfo is None else p.recorded_at
            return harsh_events.Point(at.timestamp(),p.speed_kmh or 0.0,p.accuracy_m,p.latitude,p.longitude)
        lateral=harsh_events.corner_ms2(point(before),point(middle),
            harsh_events.Point(captured.timestamp(),data.speed_kmh,data.accuracy_m,data.latitude,data.longitude),cfg['min_cornering_speed_kmh'])
        if lateral is not None and lateral>=cfg['cornering_ms2']:events.append(('harsh_cornering',round(lateral,2)))
    if previous and previous.accuracy_m<=25:
        for zone in phase4_zones(db,trip.company_id):
            if zone.get('vehicle_ids') is not None and trip.vehicle_id not in zone['vehicle_ids']:
                continue
            prior=_zone_contains(zone,previous.latitude,previous.longitude)
            inside=_zone_contains(zone,data.latitude,data.longitude)
            if prior!=inside:events.append(('geofence_entry' if inside else 'geofence_exit',float(zone['radius_m'])))
            if inside and zone['mode']=='restricted':events.append(('geofence_restricted',float(zone['radius_m'])))
            if inside and zone.get('speed_limit_kmh') and data.speed_kmh>zone['speed_limit_kmh']:
                events.append(('speeding',data.speed_kmh))
    return events


# ---- time inside each geofence (app/geofence_visits.py) ------------------------------------------------------------------------

@app.get('/api/v1/fleet/geofence-visits')
def geofence_visit_report(company_id:int|None=None,days:int=Query(7,ge=1,le=92),zone_id:str|None=Query(None,max_length=64),
                          vehicle_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """Stays inside geofences that began in the last `days` days, or are still going on, newest first (at most 1000)."""
    cid=_company_for_policy(db,user,company_id)
    rows=db.execute(text("""
        SELECT g.id, g.zone_id, g.zone_name, g.vehicle_id, v.plate_number, g.driver_id, d.full_name AS driver_name,
               g.entered_at, g.exited_at, g.started_inside,
               EXTRACT(EPOCH FROM (COALESCE(g.exited_at, now()) - g.entered_at))::bigint AS seconds_inside
          FROM geofence_visits g
          JOIN vehicles v ON v.id = g.vehicle_id
          LEFT JOIN drivers d ON d.id = g.driver_id
         WHERE g.company_id = :c AND (g.entered_at >= now() - make_interval(days => :days) OR g.exited_at IS NULL)
           AND (CAST(:zone AS varchar) IS NULL OR g.zone_id = :zone) AND (CAST(:vehicle AS integer) IS NULL OR g.vehicle_id = :vehicle)
         ORDER BY g.entered_at DESC LIMIT 1000"""),{'c':cid,'days':days,'zone':zone_id,'vehicle':vehicle_id}).mappings().all()
    limits={str(z.get('id')):zone_rules.zone_limit(z) for z in phase4_zones(db,cid)}
    return {'company_id':cid,'days':days,'visits':[{**dict(r),'inside_now':r['exited_at'] is None,
            'limit_minutes':limits.get(r['zone_id']),'too_long':zone_rules.too_long(r['seconds_inside'],limits.get(r['zone_id'])),
            'entered_at':r['entered_at'].isoformat(),'exited_at':r['exited_at'].isoformat() if r['exited_at'] else None} for r in rows]}

VISIT_SUMMARY_SQL=text("""
    SELECT g.zone_id, g.zone_name, (g.exited_at IS NULL) AS inside_now,
           EXTRACT(EPOCH FROM (COALESCE(g.exited_at, now()) - g.entered_at))::bigint AS seconds_inside
      FROM geofence_visits g
     WHERE g.company_id = :c AND (g.entered_at >= now() - make_interval(days => :days) OR g.exited_at IS NULL)
     ORDER BY g.entered_at DESC LIMIT 20000""")
OPEN_VISITS_SQL=text("""
    SELECT g.zone_id, EXTRACT(EPOCH FROM (now() - g.entered_at))::bigint AS seconds_inside
      FROM geofence_visits g WHERE g.company_id = :c AND g.exited_at IS NULL""")

def visits_too_long_now(db,cid)->int:
    """Vehicles inside a zone right now for longer than the zone allows (the Overview's "needs attention" strip)."""
    limits={str(z.get('id')):zone_rules.zone_limit(z) for z in phase4_zones(db,cid)}
    if not any(limits.values()): return 0
    return sum(1 for r in db.execute(OPEN_VISITS_SQL,{'c':cid}).mappings() if zone_rules.too_long(r['seconds_inside'],limits.get(r['zone_id'])))

@app.get('/api/v1/fleet/geofence-visits/summary')
def geofence_visit_summary(company_id:int|None=None,days:int=Query(7,ge=1,le=92),db:Session=Depends(get_db),user:User=Depends(current_user)):
    """One line per zone: visits, total, average and longest time inside, who is inside now, and visits longer than the zone allows."""
    cid=_company_for_policy(db,user,company_id)
    rows=[dict(r) for r in db.execute(VISIT_SUMMARY_SQL,{'c':cid,'days':days}).mappings()]
    zones=zone_rules.summary(rows,phase4_zones(db,cid))
    return {'company_id':cid,'days':days,'zones':zones,'too_long_now':sum(z['too_long_now'] for z in zones)}
