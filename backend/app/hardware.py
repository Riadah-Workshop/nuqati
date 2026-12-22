"""Vehicle devices: linking a tracker or a dashcam to a vehicle, its last position and history, and making its trips again.

The vehicle's own trips come from its tracker, else from its dashcam (app/tracker_trips.py); the phone trips of drivers are not
touched here. A dashcam is linked with the cameras it has (road, cabin); its videos are on the Video Gallery and Live Video pages
(app/features/vehicle_videos.py)."""
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session
from .db import get_db
from .auth import current_user, scope, limited, tenant
from .models import User, Vehicle
from . import tracker_trips
from . import tracker_inputs
from . import tracker_params
from . import dashcam_videos_logic as video_rules

router = APIRouter(prefix='/api/v1/hardware', tags=['GPS Hardware'])

# The tables telematics_devices and telematics_points are created by an Alembic revision (backend/app/migrations).

def _can_manage(user):
    if user.role not in ('super_admin','company_admin','fleet_manager'):
        raise HTTPException(403,'Hardware management permission required')

# The makes of tracker whose records the receiver reads (app/teltonika_receiver.py: Teltonika on port 5027, Ruptela on 5028,
# Meitrack on 5029). Linking one needs only its make and IMEI.
TRACKER_VENDORS = ('teltonika', 'ruptela', 'meitrack')
TRACKER_PORTS = {'teltonika': 5027, 'ruptela': 5028, 'meitrack': 5029}
# The dashcam families with a SIM and GPS of their own. 'jt808' is any other camera or recorder that speaks the standard
# JT/T 808 and JT/T 1078 protocols.
DASHCAM_VENDORS = ('jimi', 'howen', 'streamax', 'jt808')

class DeviceLink(BaseModel):
    vehicle_id: int
    kind: str = Field(default='tracker', pattern=r'^(tracker|dashcam)$')
    vendor: str = Field(pattern=r'^(teltonika|ruptela|meitrack|jimi|howen|streamax|jt808)$')
    model: str = Field(min_length=2,max_length=80)
    # a tracker's IMEI (15 digits); a dashcam's device number as the camera sends it (its IMEI, or the terminal number set in it)
    imei: str = Field(pattern=r'^[0-9A-Za-z]{6,20}$')
    cameras: list[str] = Field(default_factory=list, max_length=2)

@router.post('/devices')
def link_device(data: DeviceLink, user:User=Depends(current_user), db:Session=Depends(get_db)):
    _can_manage(user)
    vehicle=db.get(Vehicle,data.vehicle_id)
    if not vehicle:raise HTTPException(404,'Vehicle not found')
    scope(user,vehicle.company_id)
    if data.kind=='tracker':
        if data.vendor not in TRACKER_VENDORS:raise HTTPException(422,'Choose a tracker brand')
        if not (data.imei.isdigit() and len(data.imei)==15):raise HTTPException(422,'A tracker IMEI has 15 digits')
        if data.cameras:raise HTTPException(422,'Cameras are chosen for a dashcam')
        cameras=''
    else:
        if data.vendor not in DASHCAM_VENDORS:raise HTTPException(422,'Choose a dashcam brand')
        try:cameras=video_rules.cameras_text(data.cameras)
        except video_rules.VideoError as problem:raise HTTPException(422,str(problem)) from None
        if not cameras:raise HTTPException(422,'Choose the cameras the dashcam has: road, cabin or both')
        if db.execute(text("SELECT 1 FROM telematics_devices WHERE vehicle_id=:v AND kind='dashcam' AND enabled"),{'v':vehicle.id}).first():
            raise HTTPException(409,'This vehicle already has a dashcam; disable it first')
    if db.execute(text('SELECT 1 FROM telematics_devices WHERE imei=:imei'), {'imei':data.imei}).first():
        raise HTTPException(409,'IMEI already linked; contact administrator for reassignment')
    result=db.execute(text('''INSERT INTO telematics_devices(company_id,vehicle_id,vendor,model,imei,kind,cameras)
        VALUES (:c,:v,:vendor,:model,:imei,:kind,:cameras) RETURNING id'''),
        {'c':vehicle.company_id,'v':vehicle.id,'vendor':data.vendor,'model':data.model,'imei':data.imei,'kind':data.kind,'cameras':cameras})
    device_id=result.scalar_one();db.commit()
    return {'id':device_id,'vehicle_id':vehicle.id,'kind':data.kind,'vendor':data.vendor,'imei':data.imei,'enabled':True,
            'cameras':list(video_rules.cameras_of(cameras)),
            'receiver_status':'ready' if data.vendor in TRACKER_VENDORS else 'pending_protocol_decoder',
            'server_port':TRACKER_PORTS.get(data.vendor)}

@router.get('/devices')
def list_devices(vehicle_id:int|None=None,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role=='driver':raise HTTPException(403,'Dashboard account required')
    # trip_count: the vehicle's own trips made from this tracker; ignition_seen: whether the tracker has ever reported ignition ON
    # (a wire that is not connected reports off for ever; trips then start and end by movement)
    q='''SELECT d.id,d.company_id,d.vehicle_id,d.kind,d.cameras,d.vendor,d.model,d.imei,d.enabled,d.last_seen_at,d.ignition_source,d.panic_input,
        (SELECT count(*) FROM vehicle_trips t WHERE t.device_id=d.id) AS trip_count,
        EXISTS(SELECT 1 FROM telematics_points p WHERE p.device_id=d.id AND p.ignition IS TRUE) AS ignition_seen
        FROM telematics_devices d WHERE 1=1'''
    args={}
    if limited(user):q+=' AND d.company_id=:c';args['c']=tenant(user)
    if vehicle_id is not None:q+=' AND d.vehicle_id=:v';args['v']=vehicle_id
    q+=' ORDER BY d.id DESC'
    return [{**dict(r),'cameras':list(video_rules.cameras_of(r['cameras']))} for r in db.execute(text(q),args).mappings()]

@router.post('/devices/{device_id}/rebuild-trips')
def rebuild_device_trips(device_id:int, days:int=7, user:User=Depends(current_user), db:Session=Depends(get_db)):
    """Make the vehicle's trips again from the tracker's stored records of the last `days` days (after the ignition wire was
    connected, or when records arrived that were not turned into trips). The kilometres already added for those trips are taken
    back first, so nothing is counted twice."""
    _can_manage(user)
    if not 1<=days<=90:raise HTTPException(422,'days must be between 1 and 90')
    r=db.execute(text('SELECT company_id FROM telematics_devices WHERE id=:id'),{'id':device_id}).first()
    if not r:raise HTTPException(404,'Device not found')
    scope(user,r[0])
    result=tracker_trips.rebuild(db,device_id,datetime.now(timezone.utc)-timedelta(days=days))
    return {'device_id':device_id,'days':days,'replaced':result['replaced'],'completed':result['completed'],'open':result['open']}

def _tracker(db, user, device_id:int, manage:bool):
    """The device row, for someone of its company (and, to change it, with the right to manage hardware)."""
    if manage:_can_manage(user)
    elif user.role=='driver':raise HTTPException(403,'Dashboard account required')
    device=db.execute(text('''SELECT id,company_id,vehicle_id,kind,vendor,model,imei,enabled,ignition_source,panic_input,panic_on
        FROM telematics_devices WHERE id=:id'''),{'id':device_id}).mappings().first()
    if not device:raise HTTPException(404,'Device not found')
    scope(user,device['company_id'])
    return device

@router.get('/devices/{device_id}/parameters')
def device_parameters(device_id:int, user:User=Depends(current_user), db:Session=Depends(get_db)):
    """Everything the tracker sent in its last records, named and grouped (position, power, inputs and outputs, status, network,
    counters, driving, other), each with when it was last sent, and how the inputs are read (ignition, panic button)."""
    return tracker_inputs.parameters(db,_tracker(db,user,device_id,False))

class InputSettings(BaseModel):
    ignition_source: str = Field(max_length=20)
    panic_input: str = Field(max_length=10)

@router.put('/devices/{device_id}/inputs')
def set_device_inputs(device_id:int, data:InputSettings, user:User=Depends(current_user), db:Session=Depends(get_db)):
    """Which signal is the ignition and which input is the panic button. The stored records of the last 30 days are read again
    with the new setting and the vehicle's trips are made again from them."""
    device=_tracker(db,user,device_id,True)
    if not tracker_params.valid_source(data.ignition_source):raise HTTPException(422,'Choose automatic, the tracker signal, an input, the vehicle voltage, or movement')
    if not tracker_params.valid_panic(data.panic_input):raise HTTPException(422,'Choose automatic, none, or an input for the panic button')
    resolved=tracker_params.resolved_source(device['vendor'],data.ignition_source)
    if data.panic_input.isdigit() and resolved==f'input:{data.panic_input}':raise HTTPException(422,'The ignition and the panic button cannot be the same input')
    changed=data.ignition_source!=device['ignition_source']
    db.execute(text('UPDATE telematics_devices SET ignition_source=:s, panic_input=:p, panic_on=FALSE WHERE id=:id'),
               {'s':data.ignition_source,'p':data.panic_input,'id':device_id});db.commit()
    device={**device,'ignition_source':data.ignition_source,'panic_input':data.panic_input}
    redone=tracker_inputs.reapply(db,device,30) if changed else None
    return {'id':device_id,'ignition_source':data.ignition_source,'ignition_resolved':resolved,'panic_input':data.panic_input,
            'panic_resolved':tracker_params.panic_number(device['vendor'],data.panic_input,data.ignition_source),'redone':redone}

@router.post('/devices/{device_id}/detect-ignition')
def detect_device_ignition(device_id:int, days:int=14, apply:bool=False, user:User=Depends(current_user), db:Session=Depends(get_db)):
    """Look at the tracker's stored records and say which signal follows the driving: the tracker's own ignition signal, one of
    its inputs, or the vehicle's voltage. With apply=true the choice is fixed as the device's ignition (and the trips of the last
    30 days are made again)."""
    device=_tracker(db,user,device_id,apply)
    if not 1<=days<=90:raise HTTPException(422,'days must be between 1 and 90')
    found=tracker_inputs.detect(db,device,days)
    applied=False;redone=None
    if apply and found['choice'] and found['choice']!=device['ignition_source']:
        db.execute(text('UPDATE telematics_devices SET ignition_source=:s, panic_on=FALSE WHERE id=:id'),{'s':found['choice'],'id':device_id});db.commit()
        redone=tracker_inputs.reapply(db,{**device,'ignition_source':found['choice']},30);applied=True
    return {'device_id':device_id,'days':days,'current':device['ignition_source'],**found,'applied':applied,'redone':redone}

@router.patch('/devices/{device_id}/enabled')
def set_device_status(device_id:int, enabled:bool,user:User=Depends(current_user),db:Session=Depends(get_db)):
    _can_manage(user)
    r=db.execute(text('SELECT company_id FROM telematics_devices WHERE id=:id'),{'id':device_id}).first()
    if not r:raise HTTPException(404,'Device not found')
    scope(user,r[0]);db.execute(text('UPDATE telematics_devices SET enabled=:enabled WHERE id=:id'),{'enabled':enabled,'id':device_id});db.commit()
    return {'id':device_id,'enabled':enabled}

@router.get('/vehicles/{vehicle_id}/latest')
def latest_point(vehicle_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role=='driver':raise HTTPException(403,'Dashboard account required')
    vehicle=db.get(Vehicle,vehicle_id)
    if not vehicle:raise HTTPException(404,'Vehicle not found')
    scope(user,vehicle.company_id)
    row=db.execute(text('''SELECT recorded_at,latitude,longitude,speed_kmh,heading,satellites,ignition,
            vendor,model,imei FROM telematics_points p JOIN telematics_devices d ON d.id=p.device_id
            WHERE p.vehicle_id=:v ORDER BY recorded_at DESC,p.id DESC LIMIT 1'''),{'v':vehicle_id}).mappings().first()
    return {'vehicle_id':vehicle_id,'latest':dict(row) if row else None}

@router.get('/vehicles/{vehicle_id}/history')
def history(vehicle_id:int,limit:int=1000,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if user.role=='driver':raise HTTPException(403,'Dashboard account required')
    vehicle=db.get(Vehicle,vehicle_id)
    if not vehicle:raise HTTPException(404,'Vehicle not found')
    scope(user,vehicle.company_id)
    limit=max(1,min(limit,2000))
    rows=db.execute(text('''SELECT p.recorded_at,p.latitude,p.longitude,p.speed_kmh,p.heading,p.satellites,p.ignition,d.vendor
        FROM telematics_points p JOIN telematics_devices d ON p.device_id=d.id
        WHERE p.vehicle_id=:v ORDER BY p.recorded_at DESC,p.id DESC LIMIT :lim'''),{'v':vehicle_id,'lim':limit}).mappings()
    return {'vehicle_id':vehicle_id,'points':[dict(r) for r in rows]}
