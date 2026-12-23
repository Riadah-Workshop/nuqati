"""Trip lifecycle and ingestion: start, GPS samples, safety events, finish, force-end, delete, search, route, fleet report."""

import math
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope, trip_upload_user, limited, tenant, chosen_company
from ..db import engine, get_db
from ..models import Driver, DriverLocation, DrivingEvent, OdometerReading, Trip, User, Vehicle
from ..rate_limits import limit
from .. import geofence_visits, harsh_events, passenger_trips, tracker_trips, trip_distance
from .driving_policy import event_condition_view, gps_compare
from .fleet_settings import event_policy, event_policy_for_vehicle, event_values_for_vehicle, speed_limits_for_trips
from .geofence_zones import _zone_contains as zone_contains, phase4_candidates, phase4_settings, phase4_zones
from .scoring import calculate_safety_score, flexible_rag_policy, score_policy
from .shared import own_driver, own_driving_driver

# Driver/company-scoped human-facing trip numbers are separate from the global,
# PostgreSQL-assigned trips.id. Backfill existing trips once in a transaction.
# Existing trip numbers are stable; deleted testing trips can be reset normally.

def trip_number_for(db: Session, trip: Trip) -> int:
    '''Must be called with the owner's Driver row locked for allocation.'''
    number=db.scalar(text('SELECT trip_number FROM mobile_trip_numbers WHERE trip_id=:id'), {'id':trip.id})
    if number is not None: return int(number)
    number=db.scalar(text('''SELECT COALESCE(MAX(trip_number),0)+1
        FROM mobile_trip_numbers WHERE company_id=:c AND driver_id=:d'''),
        {'c':trip.company_id,'d':trip.driver_id})
    db.execute(text('''INSERT INTO mobile_trip_numbers
        (trip_id,company_id,driver_id,trip_number) VALUES (:id,:c,:d,:n)'''),
        {'id':trip.id,'c':trip.company_id,'d':trip.driver_id,'n':number})
    return int(number)

@app.get('/api/v1/mobile/trips/sync-state')
def mobile_trip_sync_state(db:Session=Depends(get_db),user:User=Depends(current_user)):
    """Authoritative driver-scoped trip state. IDs are allocated only by PostgreSQL."""
    d=own_driver(db,user)
    latest=db.scalar(select(Trip).where(Trip.driver_id==d.id,Trip.company_id==d.company_id).order_by(Trip.id.desc()).limit(1))
    active=db.scalar(select(Trip).where(Trip.driver_id==d.id,Trip.company_id==d.company_id,Trip.status=='active').order_by(Trip.id.desc()).limit(1))
    last_number=db.scalar(text('''SELECT MAX(trip_number) FROM mobile_trip_numbers
        WHERE company_id=:c AND driver_id=:d'''),{'c':d.company_id,'d':d.id}) or 0
    return {'driver_id':d.id,'company_id':d.company_id,
            'latest_trip_id':latest.id if latest else None,
            'latest_trip_number':int(last_number) if last_number else None,
            'next_trip_number':int(last_number)+1,
            'latest_trip_status':latest.status if latest else None,
            'active_trip_id':active.id if active else None,
            'server_assigns_trip_ids':True}

@app.get('/api/v1/mobile/trips/active')
def get_active_mobile_trip(db:Session=Depends(get_db),user:User=Depends(current_user)):
    d=own_driver(db,user)
    trip=db.scalar(select(Trip).where(Trip.driver_id==d.id,Trip.company_id==d.company_id,Trip.status=='active').order_by(Trip.id.desc()).limit(1))
    if not trip:
        return {'active':False,'trip_id':None}
    number=db.scalar(text('SELECT trip_number FROM mobile_trip_numbers WHERE trip_id=:id'),{'id':trip.id})
    return {'active':True,'trip_id':trip.id,'trip_number':int(number) if number is not None else None,
            'started_at':trip.started_at.isoformat() if trip.started_at else None}

# Stable device trip IDs make retries idempotent and preserve offline trip boundaries.

class OfflineTripStart(BaseModel):
    client_trip_id: str | None = Field(default=None, min_length=8, max_length=90, pattern=r'^[a-zA-Z0-9_-]+$')
    started_at: datetime | None = None
    recorded_driver_id: int | None = None
    recorded_company_id: int | None = None
    recorded_vehicle_id: int | None = None
    # the driver pressed "Passenger" in the app: riding in someone else's car (app/passenger_trips.py). Older apps do not send it.
    passenger: bool | None = None

# ---- trips that keep uploading after the car is handed back or the driver signs out ------------------------------------------

# A trip may be uploaded for a vehicle the driver no longer has, when the handover records show the driver had it when the trip
# began (15 minutes either side). Assignments made only by an administrator leave no history: those still need manual review.
HANDOVER_MARGIN = timedelta(minutes=15)
HELD_STATUSES = ('active', 'pending_return', 'closed', 'administratively_released')

def driver_had_vehicle(db, d, vehicle_id, at) -> bool:
    return db.execute(text("""SELECT 1 FROM handover_assignments a JOIN vehicles v ON v.id=a.vehicle_id AND v.company_id=a.company_id
        WHERE a.driver_id=:d AND a.company_id=:c AND a.vehicle_id=:v AND a.status IN ('active','pending_return','closed','administratively_released')
          AND a.started_at<=:late AND COALESCE(a.ended_at,:now)>=:early LIMIT 1"""),
        {'d':d.id,'c':d.company_id,'v':vehicle_id,'late':at+HANDOVER_MARGIN,'early':at-HANDOVER_MARGIN,'now':datetime.now(timezone.utc)}).first() is not None

# With an upload pass (auth.trip_upload_user) only trips that began before the pass was issued: two minutes of clock tolerance.
PASS_TOLERANCE = timedelta(minutes=2)

def pass_cutoff(user):
    issued = getattr(user, 'upload_pass_issued_at', None)
    return None if issued is None else datetime.fromtimestamp(issued, timezone.utc) + PASS_TOLERANCE

def check_pass_covers(user, started_at):
    cutoff = pass_cutoff(user)
    if cutoff is None: return
    started = started_at if started_at.tzinfo else started_at.replace(tzinfo=timezone.utc)
    if started > cutoff: raise HTTPException(403, 'An upload pass only covers trips recorded before signing out')

class OfflineTripFinish(BaseModel):
    ended_at: datetime | None = None
    # how the trip ended up in the app: passenger or driving (the driver may change it during the trip). Older apps do not send it.
    passenger: bool | None = None

def _safe_device_time(value:datetime | None):
    if value is None: return datetime.now(timezone.utc)
    if value.tzinfo is None: value=value.replace(tzinfo=timezone.utc)
    value=value.astimezone(timezone.utc)
    if value>datetime.now(timezone.utc)+timedelta(minutes=5) or value<datetime.now(timezone.utc)-timedelta(days=90):
        raise HTTPException(422,'Invalid device trip timestamp')
    return value

@app.post('/api/v1/mobile/trips/start', status_code=201)
def start_mobile_trip(payload:OfflineTripStart | None=None,db:Session=Depends(get_db),user:User=Depends(trip_upload_user)):
    d=own_driving_driver(db,user)
    # Serialize starts for this driver so concurrent retries cannot allocate two trips.
    db.scalar(select(Driver).where(Driver.id==d.id).with_for_update())
    client_id=payload.client_trip_id if payload else None
    # Offline uploads must carry the immutable identity recorded when the trip began.
    if client_id:
        if not payload or payload.recorded_driver_id!=d.id or payload.recorded_company_id!=d.company_id or not payload.recorded_vehicle_id:
            raise HTTPException(403,'Recorded trip owner does not match authenticated driver and company')
        # Client IDs are global across drivers; never accept another driver's mapping.
        collision=db.execute(text('SELECT driver_id FROM mobile_trip_client_ids WHERE client_trip_id=:c AND driver_id<>:d LIMIT 1'),{'c':client_id,'d':d.id}).first()
        if collision: raise HTTPException(409,'Client trip ID belongs to a different driver')
    started=_safe_device_time(payload.started_at if payload else None)
    if pass_cutoff(user) is not None:
        if not client_id: raise HTTPException(403,'An upload pass only covers trips recorded before signing out')
        check_pass_covers(user,started)
    if client_id:
        deleted=db.execute(text('SELECT 1 FROM deleted_mobile_trip_clients WHERE driver_id=:d AND client_trip_id=:c'),{'d':d.id,'c':client_id}).first()
        if deleted:raise HTTPException(410,'This trip was permanently deleted by an administrator')
        mapping=db.execute(text('SELECT trip_id FROM mobile_trip_client_ids WHERE driver_id=:d AND client_trip_id=:c'),{'d':d.id,'c':client_id}).first()
        if mapping:
            existing=db.get(Trip,mapping[0])
            if not existing: raise HTTPException(409,'Mapped trip missing')
            if existing.driver_id!=d.id or existing.company_id!=d.company_id or existing.vehicle_id!=payload.recorded_vehicle_id:
                raise HTTPException(403,'Recorded trip identity does not match original trip')
            trip_number=trip_number_for(db,existing)
            if payload.passenger is not None and passenger_trips.driver_may_set(existing,payload.passenger):
                passenger_trips.set_passenger(db,existing,payload.passenger,'driver')
            db.commit()
            return {'trip_id':existing.id,'trip_number':trip_number,'started_at':existing.started_at.isoformat(),'resumed':True,'passenger':existing.is_passenger}
    v=db.scalar(select(Vehicle).where(Vehicle.assigned_driver_id==d.id,Vehicle.company_id==d.company_id))
    vehicle_id=v.id if v else None
    if client_id and vehicle_id!=payload.recorded_vehicle_id:
        # Recorded on a car the driver has since handed back: accepted when the handover records show the driver had it then.
        if not driver_had_vehicle(db,d,payload.recorded_vehicle_id,started):
            if not v: raise HTTPException(409,'Assign a vehicle to this driver first')
            raise HTTPException(409,'Recorded vehicle differs from currently assigned vehicle; manual review required')
        vehicle_id=payload.recorded_vehicle_id
    if vehicle_id is None: raise HTTPException(409,'Assign a vehicle to this driver first')
    if not client_id:
        # Preserve the legacy start/resume contract for callers without device IDs.
        existing=db.scalar(select(Trip).where(Trip.driver_id==d.id,Trip.company_id==d.company_id,
                                            Trip.status=='active').order_by(Trip.id.desc()).limit(1))
        if existing:
            trip_number=trip_number_for(db,existing)
            db.commit()
            return {'trip_id':existing.id,'trip_number':trip_number,'started_at':existing.started_at.isoformat(),'resumed':True}
    # A different client ID is a different locally recorded journey. An older active
    # record must not block offline replay or absorb this journey's GPS/events.
    # Leave it intact: only its own finish request may finalize it and its mileage.
    as_passenger=bool(payload and payload.passenger)
    trip=Trip(company_id=d.company_id,driver_id=d.id,vehicle_id=vehicle_id,status='active',started_at=started,last_upload_at=datetime.now(timezone.utc),
              is_passenger=as_passenger,passenger_set_by='driver' if as_passenger else None,passenger_set_at=datetime.now(timezone.utc) if as_passenger else None)
    db.add(trip);db.flush()
    driven=db.get(Vehicle,vehicle_id)
    if driven is not None and (driven.status or 'active')!='active':
        # still recorded (safety first), and noted for the managers: the vehicle page's history and the Overview (December 2026)
        from ..vehicle_status import record as record_status
        record_status(db,driven,'driven',driven.status,driver_id=d.id,trip_id=trip.id)
    trip_number=trip_number_for(db,trip)
    if client_id:
        db.execute(text('INSERT INTO mobile_trip_client_ids (driver_id,client_trip_id,trip_id) VALUES (:d,:c,:t)'),
                   {'d':d.id,'c':client_id,'t':trip.id})
    db.commit();db.refresh(trip)
    return {'trip_id':trip.id,'trip_number':trip_number,'started_at':trip.started_at.isoformat(),'passenger':trip.is_passenger}

# Phase 1B: persist client sample IDs so reconnect retries cannot duplicate GPS points.
# This additive table does not modify existing trip/location schemas.

class Sample(BaseModel):
    # An id may be as short as 4 characters. iPhone builds before December 2026 numbered their points "ios_1", "ios_2" ... and the first 999
    # were refused with 422 under the old minimum of 8, which stopped the whole upload queue of the phone: nothing ever reached the server.
    # Ids stay unique per trip (receipts are keyed by trip and id), so a shorter minimum loses nothing.
    sample_id: str | None = Field(default=None, min_length=4, max_length=80)
    captured_at: datetime | None = None
    latitude: float = Field(ge=-90,le=90)
    longitude: float = Field(ge=-180,le=180)
    accuracy_m: float = Field(ge=0,le=10000)
    speed_kmh: float = Field(ge=0,le=350)
    acceleration_ms2: float = Field(ge=-30,le=30,default=0)
    gps_age_seconds: float | None = Field(default=None,ge=0,le=3600)
    gps_hdop: float | None = Field(default=None,ge=0,le=100)
    gps_satellites: int | None = Field(default=None,ge=0,le=100)

def _mobile_replay_days(db, trip, stable_id):
    if stable_id and db.execute(text('SELECT 1 FROM mobile_trip_client_ids WHERE trip_id=:t AND driver_id=:d'),
                               {'t':trip.id,'d':trip.driver_id}).first():
        return 90  # Same maximum age as offline trip creation.
    return 14

@app.post('/api/v1/mobile/trips/{trip_id}/sample',dependencies=[Depends(limit('gps_sample',uploads=True))])
def submit_sample(trip_id:int,data:Sample,db:Session=Depends(get_db),user:User=Depends(trip_upload_user)):
    d=own_driver(db,user);trip=db.get(Trip,trip_id)
    if not trip or trip.driver_id!=d.id or trip.company_id!=d.company_id: raise HTTPException(404,'Trip not found')
    check_pass_covers(user,trip.started_at)
    if trip.status not in ('active','completed'): raise HTTPException(409,'Trip is not eligible for GPS samples')
    if data.accuracy_m>50: return {'accepted':False,'reason':'GPS accuracy worse than 50m'}
    now=datetime.now(timezone.utc)
    trip.last_upload_at=now   # something is still arriving for this trip: the system does not end it (passenger_trips.close_stale_trips)
    captured=data.captured_at or now
    if captured.tzinfo is None: captured=captured.replace(tzinfo=timezone.utc)
    captured=captured.astimezone(timezone.utc)
    if captured>now+timedelta(seconds=30) or (captured<now-timedelta(days=14) and captured<now-timedelta(days=_mobile_replay_days(db,trip,data.sample_id))):
        raise HTTPException(422,'GPS capture time outside accepted range')
    if captured < (trip.started_at.replace(tzinfo=timezone.utc) if trip.started_at.tzinfo is None else trip.started_at.astimezone(timezone.utc))-timedelta(seconds=30):
        raise HTTPException(422,'GPS capture time outside accepted range')
    if data.sample_id:
        seen=db.execute(text('SELECT 1 FROM mobile_gps_sample_receipts WHERE trip_id=:t AND sample_id=:s'),{'t':trip.id,'s':data.sample_id}).first()
        if seen: return {'accepted':True,'duplicate':True,'events':[],'rejected_events':{}}

    if trip.status=='completed':
        # Historical uploads must belong to this completed journey, not a newer trip.
        # Keep the trip, score, distance and already-posted odometer unchanged.
        def as_utc(value):
            return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        if not trip.ended_at or captured<as_utc(trip.started_at)-timedelta(seconds=30) or captured>as_utc(trip.ended_at)+timedelta(seconds=30):
            raise HTTPException(422,'GPS capture time outside completed trip interval')
        # Legacy samples without IDs cannot be reliably deduplicated on retry.
        # Require stable IDs for completed-trip uploads to avoid duplicate history.
        if not data.sample_id:
            raise HTTPException(422,'sample_id required for completed trip replay')
        db.add(DriverLocation(company_id=d.company_id,driver_id=d.id,trip_id=trip.id,
            latitude=data.latitude,longitude=data.longitude,accuracy_m=data.accuracy_m,
            speed_kmh=data.speed_kmh,recorded_at=captured))
        db.execute(text('INSERT INTO mobile_gps_sample_receipts (trip_id,sample_id,captured_at) VALUES (:t,:s,:c)'),
            {'t':trip.id,'s':data.sample_id,'c':captured})
        db.commit()
        return {'accepted':True,'historical':True,'events':[],'rejected_events':{}}

    previous=db.scalar(select(DriverLocation).where(DriverLocation.trip_id==trip.id).order_by(DriverLocation.id.desc()).limit(1))
    if previous:
        previous_at = previous.recorded_at.replace(tzinfo=timezone.utc) if previous.recorded_at.tzinfo is None else previous.recorded_at.astimezone(timezone.utc)
        elapsed_since_previous = (captured - previous_at).total_seconds()
        if elapsed_since_previous < 0:
            raise HTTPException(422, 'GPS sample older than latest accepted sample; upload oldest first')
        if elapsed_since_previous < 0.7:
            # A sub-700ms sample is a redundant GPS fix, not a transient HTTP rate limit.
            # Acknowledge its stable ID without double-counting distance or events.
            if data.sample_id:
                db.execute(text('INSERT INTO mobile_gps_sample_receipts (trip_id,sample_id,captured_at) VALUES (:t,:s,:c) ON CONFLICT (trip_id,sample_id) DO NOTHING'),
                           {'t':trip.id,'s':data.sample_id,'c':captured})
                db.commit()
            return {'accepted':True,'duplicate':True,'filtered_short_interval':True,'events':[],'rejected_events':{}}
    row=DriverLocation(company_id=d.company_id,driver_id=d.id,trip_id=trip.id,latitude=data.latitude,longitude=data.longitude,accuracy_m=data.accuracy_m,speed_kmh=data.speed_kmh,recorded_at=captured)
    db.add(row)
    # Distance: measured from the last counted point (the anchor), so slow traffic adds up the same at any sampling rate,
    # while parked GPS drift, jumps and gaps do not count (app/trip_distance.py). A trip with no anchor yet (or one running
    # when this rule was deployed) starts from its latest good sample.
    anchor=db.get(DriverLocation,trip.distance_anchor_id) if trip.distance_anchor_id else None
    if anchor is None or anchor.trip_id!=trip.id:
        anchor=previous
    if anchor is not None and (anchor.accuracy_m is None or anchor.accuracy_m>trip_distance.GOOD_ACCURACY_M):
        anchor=None
    def utc(value):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    here=trip_distance.Point(data.latitude,data.longitude,data.accuracy_m,data.speed_kmh,captured.timestamp())
    counted=trip_distance.step(None if anchor is None else trip_distance.Point(anchor.latitude,anchor.longitude,anchor.accuracy_m,
                               anchor.speed_kmh or 0.0,utc(anchor.recorded_at).timestamp()),here)
    if counted.counted_m>0:
        trip.distance_km=(trip.distance_km or 0.0)+counted.counted_m/1000
    if counted.new_anchor:
        db.flush()
        trip.distance_anchor_id=row.id
    # the rule of this trip's vehicle: its own exception, else its group's, else its class (motorcycle, light, medium truck, heavy truck, bus), else the company's
    cfg=event_values_for_vehicle(db,d.company_id,trip.vehicle_id); policy=event_policy_for_vehicle(db,d.company_id,trip.vehicle_id); kinds=[]
    if policy['enabled']['speeding'] and data.speed_kmh>cfg.speeding_kmh:
        severe_speed=cfg.speeding_kmh+score_policy(db,d.company_id)['excessive_speed_margin_kmh']
        speed_kind='excessive_speeding' if data.speed_kmh>severe_speed and policy['enabled'].get('excessive_speeding',True) else 'speeding'
        kinds.append((speed_kind,data.speed_kmh))
    # Harsh acceleration and braking: the speed change over about two seconds of this trip's own points (app/harsh_events.py), the rule
    # the phones use. The "acceleration" a phone sends with a point is the change between two readings; it is no longer what decides.
    # One read serves this and cornering: the trip's newest points, newest first (points arrive oldest first, so that is by id). The
    # point being stored is among them (the Session writes it before reading).
    newest=db.scalars(select(DriverLocation).where(DriverLocation.trip_id==trip.id).order_by(DriverLocation.id.desc()).limit(9)).all()
    recent=sorted((p for p in newest if p is not row and 0<(captured-utc(p.recorded_at)).total_seconds()<=6),key=lambda p:p.recorded_at)
    measured=harsh_events.speed_change_ms2([harsh_events.Point(utc(p.recorded_at).timestamp(),p.speed_kmh or 0.0,p.accuracy_m) for p in recent]
        +[harsh_events.Point(captured.timestamp(),data.speed_kmh,data.accuracy_m)])
    if measured is not None and policy['enabled']['harsh_acceleration'] and measured>=cfg.harsh_accel_ms2:
        kind='excessive_harsh_acceleration' if measured>=cfg.aggressive_accel_ms2 and policy['enabled'].get('excessive_harsh_acceleration',True) else 'harsh_acceleration'
        kinds.append((kind,round(measured,2)))
    if measured is not None and policy['enabled']['harsh_braking'] and measured<=-cfg.harsh_brake_ms2:
        kind='excessive_harsh_braking' if -measured>=cfg.aggressive_brake_ms2 and policy['enabled'].get('excessive_harsh_braking',True) else 'harsh_braking'
        kinds.append((kind,round(-measured,2)))
    kinds.extend((kind,value) for kind,value in phase4_candidates(db,trip,previous,data,captured,newest=newest[:3]) if policy['enabled'].get(kind,False))
    # Time inside each geofence (app/geofence_visits.py), whether or not the entry and exit events are switched on.
    geofence_visits.record(db,trip,data,captured,first_point=previous is None,zones=phase4_zones(db,trip.company_id),contains=zone_contains)
    # Fail closed for missing or stale GPS metadata when a condition is enabled.
    # Location history can still be stored; only qualified samples create violations.
    qualified=[];rejected={}
    for kind,value in kinds:
        cond=event_condition_view(db,d.company_id,kind)
        if not policy['enforce_gps_conditions']:
            qualified.append((kind,value))
            continue
        reason=None
        if not gps_compare(data.accuracy_m,cond['accuracy_operator'],cond['max_accuracy_m']): reason='gps_accuracy'
        elif data.gps_age_seconds is None or not gps_compare(data.gps_age_seconds,cond['gps_age_operator'],cond['max_gps_age_seconds']): reason='gps_age_missing_or_stale'
        elif cond['max_hdop'] is not None and (data.gps_hdop is None or not gps_compare(data.gps_hdop,cond['hdop_operator'],cond['max_hdop'])): reason='gps_hdop_missing_or_high'
        elif cond['min_satellites'] is not None and (data.gps_satellites is None or not gps_compare(data.gps_satellites,cond['satellites_operator'],cond['min_satellites'])): reason='gps_satellites_missing_or_low'
        if reason: rejected[kind]=reason
        else: qualified.append((kind,value))
    # One event per category per 30 seconds, to avoid counting every sample as a separate violation. A harsh incident (braking,
    # acceleration, cornering) waits 15 s and counts harsh and severe together, as the phones do.
    for kind,value in qualified:
        group=kind.removeprefix('excessive_')
        if group in ('harsh_braking','harsh_acceleration','harsh_cornering'):
            same,wait=(group,'excessive_'+group),harsh_events.REPEAT_S
        else:
            same,wait=(kind,),30
        latest=db.scalar(select(DrivingEvent).where(DrivingEvent.trip_id==trip.id,DrivingEvent.event_type.in_(same)).order_by(DrivingEvent.id.desc()).limit(1))
        if latest and (captured-latest.recorded_at.replace(tzinfo=timezone.utc)).total_seconds()<wait: continue
        db.add(DrivingEvent(company_id=d.company_id,driver_id=d.id,trip_id=trip.id,event_type=kind,value=value,latitude=data.latitude,longitude=data.longitude,recorded_at=captured))
    if data.sample_id:
        db.execute(text('INSERT INTO mobile_gps_sample_receipts (trip_id,sample_id,captured_at) VALUES (:t,:s,:c)'),
                   {'t':trip.id,'s':data.sample_id,'c':captured})
    db.commit();return {'accepted':True,'events': [x[0] for x in qualified], 'rejected_events': rejected}

# Many GPS samples in one request: a phone that was offline uploads its backlog in seconds instead of one sample per request
# (100 per sync, every 30-60 s), so the trip is finished and the odometer moves soon after it reconnects. Each sample goes
# through submit_sample above, unchanged: the same checks, receipts, distance and events, one commit each, oldest first.
# The answer has one result per sample with the status and body the single-sample endpoint would have given, so the phone
# handles each exactly as before.
BULK_SAMPLES_MAX = 200

class SampleBatch(BaseModel):
    samples: list[dict] = Field(min_length=1, max_length=BULK_SAMPLES_MAX)   # validated one by one, so one bad sample cannot refuse the rest

@app.post('/api/v1/mobile/trips/{trip_id}/samples',dependencies=[Depends(limit('gps_samples_bulk',uploads=True))])
def submit_samples(trip_id:int,batch:SampleBatch,db:Session=Depends(get_db),user:User=Depends(trip_upload_user)):
    d=own_driver(db,user);trip=db.get(Trip,trip_id)
    if not trip or trip.driver_id!=d.id or trip.company_id!=d.company_id: raise HTTPException(404,'Trip not found')
    check_pass_covers(user,trip.started_at)
    if trip.status not in ('active','completed'): raise HTTPException(409,'Trip is not eligible for GPS samples')
    results=[]
    stopped=None
    for raw in batch.samples:
        if stopped is not None:
            # A trip-level refusal (the trip was deleted or closed meanwhile): the rest is not processed and stays on the phone.
            results.append({'status':409,'body':{'detail':'Not processed: an earlier sample in this batch was refused with '+str(stopped)}})
            continue
        try:
            sample=Sample.model_validate(raw)
        except ValidationError as error:
            results.append({'status':422,'body':{'detail':jsonable_encoder(error.errors(include_url=False,include_context=False))}})
            continue
        if not sample.sample_id:
            # Retrying a batch after a lost answer must not store a point twice: only samples with a stable id.
            results.append({'status':422,'body':{'detail':'sample_id required for batch upload'}})
            continue
        try:
            body=submit_sample(trip_id,sample,db=db,user=user)
            results.append({'status':200,'body':body})
        except HTTPException as error:
            db.rollback()
            results.append({'status':error.status_code,'body':{'detail':error.detail}})
            if error.status_code!=422:
                stopped=error.status_code
    accepted=sum(1 for r in results if r['status']==200)
    return {'results':results,'accepted':accepted,'refused':len(results)-accepted}

# Stable receipts for locally detected events. Each receipt is scoped to the authenticated driver.

class LocalSafetyEvent(BaseModel):
    event_id: str = Field(min_length=4,max_length=160)   # 4, like Sample.sample_id: the same iPhone ids ("ios_7") must be accepted
    event_type: str
    recorded_at: datetime
    value: float | None = None

@app.post('/api/v1/mobile/trips/{trip_id}/safety-event',dependencies=[Depends(limit('safety_event',uploads=True))])
def sync_mobile_safety_event(trip_id:int,data:LocalSafetyEvent,db:Session=Depends(get_db),user:User=Depends(trip_upload_user)):
    d=own_driver(db,user);trip=db.get(Trip,trip_id)
    if not trip or trip.driver_id!=d.id or trip.company_id!=d.company_id:
        raise HTTPException(404,'Trip not found')
    check_pass_covers(user,trip.started_at)
    kinds={'speeding','excessive_speeding','harsh_braking','excessive_harsh_braking',
           'harsh_acceleration','excessive_harsh_acceleration','harsh_cornering',
           'speeding_session','excessive_speeding_session'}
    if data.event_type not in kinds:raise HTTPException(422,'Unsupported safety event')
    captured=data.recorded_at
    if captured.tzinfo is None:captured=captured.replace(tzinfo=timezone.utc)
    captured=captured.astimezone(timezone.utc)
    if captured>datetime.now(timezone.utc)+timedelta(seconds=30) or (captured<datetime.now(timezone.utc)-timedelta(days=14) and captured<datetime.now(timezone.utc)-timedelta(days=_mobile_replay_days(db,trip,data.event_id))):
        raise HTTPException(422,'Event timestamp outside sync window')
    if captured<trip.started_at.replace(tzinfo=timezone.utc)-timedelta(seconds=30):
        raise HTTPException(422,'Event before trip')
    if trip.ended_at and captured>(trip.ended_at.replace(tzinfo=timezone.utc) if trip.ended_at.tzinfo is None else trip.ended_at.astimezone(timezone.utc))+timedelta(seconds=30):
        raise HTTPException(422,'Event after trip')
    receipt=db.execute(text('SELECT 1 FROM mobile_safety_event_receipts WHERE driver_id=:d AND event_id=:e'),{'d':d.id,'e':data.event_id}).first()
    if receipt:return {'accepted':True,'duplicate':True}
    # Only accept events anchored to actual GPS data already uploaded by this driver.
    # GPS anchors arrive chronologically. Select the *closest* fix to the event,
    # not the last fix in a 10s window (which could have a much lower speed).
    point=db.scalar(select(DriverLocation).where(DriverLocation.trip_id==trip.id,
        DriverLocation.recorded_at>=captured-timedelta(seconds=5),
        DriverLocation.recorded_at<=captured+timedelta(seconds=5))
        .order_by(func.abs(func.extract('epoch',DriverLocation.recorded_at-captured)),DriverLocation.id.desc()).limit(1))
    if point is None:raise HTTPException(422,{'code':'GPS_ANCHOR_MISSING','message':'No matching GPS sample within 5 seconds','event_id':data.event_id})
    base=data.event_type.removeprefix('excessive_')
    settings=event_values_for_vehicle(db,d.company_id,trip.vehicle_id)
    if base=='speeding' and point.speed_kmh<=settings.speeding_kmh:
        # Acknowledge the mobile observation without adding an invalid backend violation.
        # Prevents a permanently unmatchable speed event from blocking all later uploads.
        db.execute(text('INSERT INTO mobile_safety_event_receipts(driver_id,event_id,trip_id) VALUES (:d,:e,:t)'),
                   {'d':d.id,'e':data.event_id,'t':trip.id})
        db.commit()
        return {'accepted':True,'recorded':False,'reason':'SPEED_BELOW_SERVER_THRESHOLD'}
    if base in ('speeding','speeding_session'):
        # The owner, 23 December 2026: where the road's own limit is known and the company judges by it ("Speeding by road limit" On),
        # the general speed does not apply: over 100 on a 110 road is no violation. The event is acknowledged and not recorded; the
        # road's rule judges that stretch when the trip is checked (road_speed_check.py). A session is judged where it began.
        from ..road_speed_check import road_limit_at
        began=captured
        if data.event_type.endswith('_session') and data.value is not None and math.isfinite(data.value) and 0<=data.value<=86400:
            began=captured-timedelta(seconds=data.value)
        if road_limit_at(db,trip,began) is not None:
            db.execute(text('INSERT INTO mobile_safety_event_receipts(driver_id,event_id,trip_id) VALUES (:d,:e,:t)'),
                       {'d':d.id,'e':data.event_id,'t':trip.id})
            db.commit()
            return {'accepted':True,'recorded':False,'reason':'ROAD_LIMIT_APPLIES'}
    if data.event_type in ('speeding_session','excessive_speeding_session'):
        # A completed native session reports elapsed seconds at its end timestamp.
        # Store it as a distinct event, preserving existing score categories and schemas.
        if data.value is None or not math.isfinite(data.value) or data.value < 0 or data.value > 86400:
            raise HTTPException(422,'Invalid speeding duration')
        db.add(DrivingEvent(company_id=d.company_id,driver_id=d.id,trip_id=trip.id,
            event_type=data.event_type,value=data.value,latitude=point.latitude,
            longitude=point.longitude,recorded_at=captured))
        db.execute(text('INSERT INTO mobile_safety_event_receipts(driver_id,event_id,trip_id) VALUES (:d,:e,:t)'),
                   {'d':d.id,'e':data.event_id,'t':trip.id})
        db.commit()
        return {'accepted':True,'recorded':True,'duration_seconds':data.value}
    if base=='harsh_cornering' and point.speed_kmh<phase4_settings(db,d.company_id)['min_cornering_speed_kmh']:
        raise HTTPException(422,'Cornering below minimum speed')
    if data.value is not None and (not math.isfinite(data.value) or data.value<0 or data.value>350):
        raise HTTPException(422,'Invalid event value')
    if base in ('harsh_braking','harsh_acceleration'):
        # The phone's event must show in the trip's own GPS points (they are uploaded before the events). One that does not is
        # acknowledged, so the phone stops sending it, and not recorded: the same answer as a speeding event below the limit.
        around=db.scalars(select(DriverLocation).where(DriverLocation.trip_id==trip.id,
            DriverLocation.recorded_at>=captured-timedelta(seconds=8),DriverLocation.recorded_at<=captured+timedelta(seconds=2))
            .order_by(DriverLocation.recorded_at)).all()
        stands,measured=harsh_events.phone_event_stands(
            [harsh_events.Point((p.recorded_at.replace(tzinfo=timezone.utc) if p.recorded_at.tzinfo is None else p.recorded_at).timestamp(),p.speed_kmh or 0.0,p.accuracy_m) for p in around],
            captured.timestamp(),base,settings.harsh_brake_ms2 if base=='harsh_braking' else settings.harsh_accel_ms2)
        if not stands:
            db.execute(text('INSERT INTO mobile_safety_event_receipts(driver_id,event_id,trip_id) VALUES (:d,:e,:t)'),
                       {'d':d.id,'e':data.event_id,'t':trip.id})
            db.commit()
            return {'accepted':True,'recorded':False,'reason':'NOT_CONFIRMED_BY_GPS','measured_ms2':measured}
    # A backend-derived event in the same 30-second window is the same incident.
    existing=db.scalar(select(DrivingEvent).where(DrivingEvent.trip_id==trip.id,
        DrivingEvent.event_type.in_((base,'excessive_'+base)),
        DrivingEvent.recorded_at>=captured-timedelta(seconds=15),
        DrivingEvent.recorded_at<=captured+timedelta(seconds=15)).order_by(DrivingEvent.id.desc()).limit(1))
    if not existing:
        db.add(DrivingEvent(company_id=d.company_id,driver_id=d.id,trip_id=trip.id,
            event_type=data.event_type,value=data.value or 0.0,latitude=point.latitude,
            longitude=point.longitude,recorded_at=captured))
    db.execute(text('INSERT INTO mobile_safety_event_receipts(driver_id,event_id,trip_id) VALUES (:d,:e,:t)'),
               {'d':d.id,'e':data.event_id,'t':trip.id})
    db.commit()
    return {'accepted':True,'matched_existing':bool(existing)}

@app.get('/api/v1/fleet/speeding-sessions')
def fleet_speeding_sessions(company_id:int|None=None,driver_id:int|None=None,limit:int=200,
                           db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager','representative','workshop_staff')
    cid=chosen_company(user,company_id)
    if cid is None:raise HTTPException(422,'Choose a company')
    scope(user,cid)
    query=select(DrivingEvent).where(DrivingEvent.company_id==cid,
        DrivingEvent.event_type.in_(('speeding_session','excessive_speeding_session')),
        DrivingEvent.trip_id.not_in(select(Trip.id).where(Trip.is_passenger)))
    if driver_id is not None:query=query.where(DrivingEvent.driver_id==driver_id)
    events=db.scalars(query.order_by(DrivingEvent.recorded_at.desc()).limit(max(1,min(limit,1000)))).all()
    return {'company_id':cid,'sessions':[{'trip_id':e.trip_id,'driver_id':e.driver_id,
        'severity':'aggressive' if e.event_type=='excessive_speeding_session' else 'normal',
        'duration_seconds':e.value,'ended_at':e.recorded_at.isoformat(),
        'started_at':(e.recorded_at-timedelta(seconds=e.value)).isoformat()}
        for e in events]}

# Administrative recovery: does not fabricate GPS data or restart the driver's device.
class AdminTripEnd(BaseModel):
    reason: str = Field(min_length=8,max_length=500)

@app.post('/api/v1/fleet/trips/{trip_id}/force-end')
def force_end_fleet_trip(trip_id:int,payload:AdminTripEnd,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager')
    trip=db.scalar(select(Trip).where(Trip.id==trip_id).with_for_update())
    if not trip:raise HTTPException(404,'Trip not found')
    if user.role!='super_admin' and trip.company_id!=user.company_id:
        raise HTTPException(403,'Trip belongs to another company')
    if trip.status!='active':raise HTTPException(409,'Only active trips may be force-ended')
    vehicle=db.scalar(select(Vehicle).where(Vehicle.id==trip.vehicle_id).with_for_update())
    if not vehicle:raise HTTPException(404,'Vehicle not found')
    now=datetime.now(timezone.utc)
    trip.ended_at=max(now,trip.started_at.replace(tzinfo=timezone.utc))
    trip.status='completed'
    added=max(0.0,trip.distance_km or 0.0)
    if vehicle.odometer_km is not None and added>0 and not trip.is_passenger:
      # a vehicle whose tracker is its source takes its kilometres from the tracker's trips (app/tracker_trips.py)
      if not tracker_trips.tracker_covers(db,vehicle.id,trip.started_at,trip.ended_at):
        vehicle.odometer_km+=added
        db.add(OdometerReading(company_id=vehicle.company_id,vehicle_id=vehicle.id,reading_km=vehicle.odometer_km,source='GPS_TRIP',note=f'Admin-ended trip #{trip.id}: +{added:.3f} km'))
    db.execute(text('INSERT INTO admin_trip_end_audit(trip_id,company_id,performed_by,reason) VALUES (:t,:c,:u,:r)'),
      {'t':trip.id,'c':trip.company_id,'u':user.id,'r':payload.reason.strip()})
    db.commit()
    return {'trip_id':trip.id,'status':'completed','ended_by_admin':True,'distance_km':added,
            'warning':'This does not remotely stop the Android GPS service. The driver must reconcile server trip state.'}

# Explicit administrative removal; GPS receipt and client-trip mappings must not
# survive a deleted trip. A small tombstone prevents delayed offline replay from
# recreating it (the driver app must discard 410 Gone before trying again).

class AdminTripDelete(BaseModel):
    confirm_trip_id: int
    reason: str = Field(min_length=8,max_length=500)

def _admin_editable_trip(trip_id:int,db:Session,user:User):
    allow(user,'super_admin','company_admin')
    trip=db.scalar(select(Trip).where(Trip.id==trip_id).with_for_update())
    if trip is None:raise HTTPException(404,'Trip not found')
    scope(user,trip.company_id)
    if trip.status=='active':raise HTTPException(409,'End the trip before deleting it')
    return trip

@app.delete('/api/v1/fleet/trips/{trip_id}/events/{event_id}')
def delete_fleet_trip_event(trip_id:int,event_id:int,payload:AdminTripDelete,db:Session=Depends(get_db),user:User=Depends(current_user)):
    trip=_admin_editable_trip(trip_id,db,user)
    if payload.confirm_trip_id!=trip_id:raise HTTPException(422,'Trip confirmation does not match')
    event=db.scalar(select(DrivingEvent).where(DrivingEvent.id==event_id,DrivingEvent.trip_id==trip_id))
    if event is None:raise HTTPException(404,'Trip event not found')
    db.delete(event)
    db.execute(text("""INSERT INTO admin_trip_deletion_audit(trip_id,company_id,performed_by,action,event_id,reason)
      VALUES (:t,:c,:u,'delete_event',:e,:r)"""),{'t':trip_id,'c':trip.company_id,'u':user.id,'e':event_id,'r':payload.reason.strip()})
    db.commit()
    return {'deleted':True,'trip_id':trip_id,'event_id':event_id}

@app.delete('/api/v1/fleet/trips/{trip_id}')
def delete_fleet_trip(trip_id:int,payload:AdminTripDelete,db:Session=Depends(get_db),user:User=Depends(current_user)):
    trip=_admin_editable_trip(trip_id,db,user)
    if payload.confirm_trip_id!=trip_id:raise HTTPException(422,'Trip confirmation does not match')
    params={'t':trip_id,'c':trip.company_id,'u':user.id,'r':payload.reason.strip()}
    # Retain only the replay guard (not the trip or its GPS coordinates).
    db.execute(text("""INSERT INTO deleted_mobile_trip_clients(driver_id,client_trip_id)
      SELECT driver_id,client_trip_id FROM mobile_trip_client_ids WHERE trip_id=:t
      ON CONFLICT (driver_id,client_trip_id) DO NOTHING"""),params)
    events=db.execute(delete(DrivingEvent).where(DrivingEvent.trip_id==trip_id)).rowcount
    points=db.execute(delete(DriverLocation).where(DriverLocation.trip_id==trip_id)).rowcount
    for table in ('mobile_gps_sample_receipts','mobile_safety_event_receipts',
                  'mobile_trip_client_ids','mobile_trip_numbers'):
        db.execute(text(f'DELETE FROM {table} WHERE trip_id=:t'),params)
    # Preserve the independent audit trail but remove trip-specific mileage adjustments.
    db.execute(text("DELETE FROM odometer_readings WHERE source='GPS_TRIP' AND note LIKE :note"),{'note':f'%trip #{trip_id}: %'})
    db.delete(trip)
    db.execute(text("""INSERT INTO admin_trip_deletion_audit(trip_id,company_id,performed_by,action,reason)
      VALUES (:t,:c,:u,'delete_trip',:r)"""),params)
    db.commit()
    return {'deleted':True,'trip_id':trip_id,'events_removed':events,'gps_points_removed':points,
            'note':'Existing vehicle odometer values are not automatically reversed.'}

# The phone says the trip has ended while its points are still uploading. The trip stays open (its distance still counts the
# points that arrive, and finish still adds it to the odometer once), but it no longer counts as a driver "on a trip": the car
# can be handed back and the next driver can start at once. Idempotent; a finished trip is simply reported as finished.
class TripEndedOnPhone(BaseModel):
    ended_at: datetime

@app.post('/api/v1/mobile/trips/{trip_id}/ended',dependencies=[Depends(limit('safety_event',uploads=True))])
def mark_mobile_trip_ended(trip_id:int,payload:TripEndedOnPhone,db:Session=Depends(get_db),user:User=Depends(trip_upload_user)):
    d=own_driver(db,user);trip=db.get(Trip,trip_id)
    if not trip or trip.driver_id!=d.id or trip.company_id!=d.company_id: raise HTTPException(404,'Trip not found')
    check_pass_covers(user,trip.started_at)
    if trip.status=='completed': return {'trip_id':trip.id,'status':'completed'}
    if trip.status!='active': raise HTTPException(409,'Trip cannot be marked as ended')
    ended=_safe_device_time(payload.ended_at)
    started=trip.started_at if trip.started_at.tzinfo else trip.started_at.replace(tzinfo=timezone.utc)
    if ended<started: raise HTTPException(422,'Trip end precedes trip start')
    if trip.device_ended_at is None:
        trip.device_ended_at=ended
        db.commit()
    return {'trip_id':trip.id,'status':'uploading','device_ended_at':trip.device_ended_at.isoformat()}

@app.post('/api/v1/mobile/trips/{trip_id}/finish')
def finish_mobile_trip(trip_id:int,payload:OfflineTripFinish | None=None,db:Session=Depends(get_db),user:User=Depends(trip_upload_user)):
    d=own_driver(db,user);trip=db.get(Trip,trip_id)
    if not trip or trip.driver_id!=d.id: raise HTTPException(404,'Trip not found')
    check_pass_covers(user,trip.started_at)
    wanted=payload.passenger if payload else None
    if trip.status=='completed':
        # already finished (a retry, or the system ended it): the app's passenger mark is still taken for a short while
        if wanted is not None and passenger_trips.driver_may_set(trip,wanted) and passenger_trips.set_passenger(db,trip,wanted,'driver'): db.commit()
        return {'trip_id':trip.id,'status':'completed','distance_km':trip.distance_km,'passenger':trip.is_passenger}
    if trip.status!='active': raise HTTPException(409,'Trip cannot be completed')
    if wanted is not None and passenger_trips.driver_may_set(trip,wanted): passenger_trips.set_passenger(db,trip,wanted,'driver')   # still active: nothing was added to the odometer yet
    # Lock the vehicle to serialize mileage updates from overlapping trip completions.
    vehicle=db.scalar(select(Vehicle).where(Vehicle.id==trip.vehicle_id).with_for_update())
    if not vehicle: raise HTTPException(404,'Vehicle not found')
    trip.ended_at=_safe_device_time(payload.ended_at if payload else None)
    if trip.ended_at<trip.started_at: raise HTTPException(422,'Trip finish precedes trip start')
    trip.status='completed'
    added=max(0.0,trip.distance_km or 0.0)
    if vehicle.odometer_km is not None and added>0 and not trip.is_passenger:
      # a vehicle whose tracker is its source takes its kilometres from the tracker's trips (app/tracker_trips.py)
      if not tracker_trips.tracker_covers(db,vehicle.id,trip.started_at,trip.ended_at):
        vehicle.odometer_km+=added
        db.add(OdometerReading(company_id=vehicle.company_id,vehicle_id=vehicle.id,reading_km=vehicle.odometer_km,source='GPS_TRIP',note=f'Completed trip #{trip.id}: +{added:.3f} km'))
    db.commit()
    return {'trip_id':trip.id,'status':'completed','distance_km':added,'vehicle_odometer_km':vehicle.odometer_km,'passenger':trip.is_passenger}


# ---- passenger trips (app/passenger_trips.py) ----------------------------------------------------------------------------------
class PassengerMark(BaseModel):
    passenger: bool
    reason: str | None = Field(default=None,max_length=500)

# The driver's app: "I am a passenger" / "I am driving", during the trip and for a short while after it ended.
@app.post('/api/v1/mobile/trips/{trip_id}/passenger',dependencies=[Depends(limit('safety_event',uploads=True))])
def mark_mobile_trip_passenger(trip_id:int,payload:PassengerMark,db:Session=Depends(get_db),user:User=Depends(trip_upload_user)):
    d=own_driver(db,user);trip=db.scalar(select(Trip).where(Trip.id==trip_id).with_for_update())
    if not trip or trip.driver_id!=d.id or trip.company_id!=d.company_id: raise HTTPException(404,'Trip not found')
    check_pass_covers(user,trip.started_at)
    if not passenger_trips.driver_may_change(trip): raise HTTPException(409,'This trip can now only be changed by a manager')
    if trip.passenger_set_by=='manager': raise HTTPException(409,'A manager has decided this trip')
    # one-way for the driver: once a trip is a passenger trip his app cannot make it a driving trip again
    if not passenger_trips.driver_may_set(trip,payload.passenger): raise HTTPException(409,'Passenger mode stays on until this trip is done; a manager can change it')
    passenger_trips.set_passenger(db,trip,payload.passenger,'driver')
    db.commit()
    return {'trip_id':trip.id,'passenger':trip.is_passenger,'status':trip.status}

# A manager: turn a driving trip into a passenger trip (the driver forgot the button) or a passenger trip into a driving trip.
@app.post('/api/v1/fleet/trips/{trip_id}/passenger')
def mark_fleet_trip_passenger(trip_id:int,payload:PassengerMark,request:Request,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager')
    trip=db.scalar(select(Trip).where(Trip.id==trip_id).with_for_update())
    if trip is None: raise HTTPException(404,'Trip not found')
    scope(user,trip.company_id)
    changed=passenger_trips.set_passenger(db,trip,payload.passenger,'manager')
    if changed:
        audit(db,'trip.passenger_mark',actor=user,target_type='trip',target_id=trip.id,company_id=trip.company_id,request=request,
              detail=('passenger' if payload.passenger else 'driving')+((': '+payload.reason.strip()) if payload.reason and payload.reason.strip() else ''))
    db.commit()
    return {'trip_id':trip.id,'passenger':trip.is_passenger,'status':trip.status,'changed':changed}

def period_start(period):
    now=datetime.now(timezone.utc)
    if period=='daily': return now-timedelta(days=1)
    if period=='weekly': return now-timedelta(days=7)
    if period=='monthly': return now-timedelta(days=30)
    if period=='yearly': return now-timedelta(days=365)
    raise HTTPException(422,'period must be daily, weekly, monthly or yearly')

@app.get('/api/v1/fleet/trips/{trip_id}/route')
def fleet_trip_route(trip_id:int, db:Session=Depends(get_db), user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager','representative','workshop_staff','driver')
    trip=db.get(Trip,trip_id)
    if not trip: raise HTTPException(404,'Trip not found')
    scope(user,trip.company_id)
    if user.role=='driver' and own_driver(db,user).id!=trip.driver_id:
        raise HTTPException(403,'Own trips only')
    points=list(db.scalars(select(DriverLocation).where(DriverLocation.trip_id==trip.id).order_by(DriverLocation.recorded_at,DriverLocation.id).limit(10001)).all())
    truncated=len(points)>10000
    points=points[:10000]
    events=list(db.scalars(select(DrivingEvent).where(DrivingEvent.trip_id==trip.id).order_by(DrivingEvent.recorded_at)).all())
    def point(p):
        return {'latitude':p.latitude,'longitude':p.longitude,'recorded_at':p.recorded_at.isoformat(),'speed_kmh':p.speed_kmh,'accuracy_m':p.accuracy_m}
    valid=[p for p in points if p.speed_kmh is not None and 0<=p.speed_kmh<=350 and p.accuracy_m is not None and p.accuracy_m<=100]
    return {'trip_id':trip.id,'status':trip.status,'is_passenger':trip.is_passenger,'started_at':trip.started_at.isoformat(),
            'ended_at':trip.ended_at.isoformat() if trip.ended_at else None,
            'distance_km':trip.distance_km,'max_speed_kmh':max((p.speed_kmh for p in valid),default=None),
            'points':[point(p) for p in points],'start':point(points[0]) if points else None,
            'end':point(points[-1]) if points else None,'truncated':truncated,
            'violations':[{'id':e.id,'type':e.event_type,'value':e.value,'latitude':e.latitude,
                           'longitude':e.longitude,'recorded_at':e.recorded_at.isoformat()} for e in events]}

# Precise historical search uses server-side company authorization and UTC timestamps.
@app.get('/api/v1/fleet/trips/search')
def search_fleet_trips(start_at:datetime,end_at:datetime,company_id:int|None=None,driver_id:int|None=None,vehicle_id:int|None=None,limit:int=500,passenger:bool=False,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager','representative','workshop_staff','driver')
    cid=chosen_company(user,company_id)
    if cid is None: raise HTTPException(422,'Select a company')
    scope(user,cid)
    if start_at.tzinfo is None or end_at.tzinfo is None:raise HTTPException(422,'Timezone offsets required')
    start_at=start_at.astimezone(timezone.utc);end_at=end_at.astimezone(timezone.utc)
    if end_at<=start_at or end_at-start_at>timedelta(days=366):raise HTTPException(422,'Select a positive interval of at most 366 days')
    if driver_id is not None:
        driver=db.get(Driver,driver_id)
        if not driver or driver.company_id!=cid:raise HTTPException(404,'Driver not found')
    if vehicle_id is not None:
        vehicle=db.get(Vehicle,vehicle_id)
        if not vehicle or vehicle.company_id!=cid:raise HTTPException(404,'Vehicle not found')
    if user.role=='driver':
        own=own_driver(db,user)
        if driver_id is not None and driver_id!=own.id:raise HTTPException(403,'Own trips only')
        driver_id=own.id
    limit=max(1,min(limit,2000))
    # the driving trips, or (passenger=true) the trips made as a passenger: the two are never mixed in one list
    query=select(Trip).where(Trip.company_id==cid,Trip.started_at>=start_at,Trip.started_at<=end_at,Trip.is_passenger.is_(passenger))
    if driver_id is not None:query=query.where(Trip.driver_id==driver_id)
    if vehicle_id is not None:query=query.where(Trip.vehicle_id==vehicle_id)
    rows=list(db.scalars(query.order_by(Trip.started_at.asc(),Trip.id.asc()).limit(limit+1)).all())
    truncated=len(rows)>limit
    rows=rows[:limit]
    names={d.id:d.full_name for d in db.scalars(select(Driver).where(Driver.company_id==cid)).all()}
    # Historical event counts are scoped to the already-authorized trip IDs.
    # Do not infer violations from speed samples or from the report period.
    trip_ids=[t.id for t in rows]
    event_counts={}
    if trip_ids:
        for tid,count in db.execute(select(DrivingEvent.trip_id,func.count(DrivingEvent.id)).where(DrivingEvent.trip_id.in_(trip_ids)).group_by(DrivingEvent.trip_id)):
            event_counts[tid]=count
    return {'company_id':cid,'start_at':start_at.isoformat(),'end_at':end_at.isoformat(),'truncated':truncated,'trips':[{'id':t.id,'driver_id':t.driver_id,'driver_name':names.get(t.driver_id,'Unknown'),'vehicle_id':t.vehicle_id,'started_at':t.started_at.isoformat(),'ended_at':t.ended_at.isoformat() if t.ended_at else None,'status':t.status,'distance_km':t.distance_km,'event_count':event_counts.get(t.id,0),'is_passenger':t.is_passenger,'passenger_set_by':t.passenger_set_by,
        'passenger_set_at':t.passenger_set_at.isoformat() if t.passenger_set_at else None,'system_ended':t.system_ended} for t in rows]}

@app.get('/api/v1/fleet/report',dependencies=[Depends(limit('report'))])
def fleet_report(period:Literal['daily','weekly','monthly','yearly']='daily',company_id:int|None=None,driver_id:int|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','company_admin','fleet_manager','representative','workshop_staff','driver')
    cid=chosen_company(user,company_id)
    if cid is None: raise HTTPException(422,'Select company')
    scope(user,cid)
    if user.role=='driver':
        d=own_driver(db,user)
        if driver_id is not None and driver_id!=d.id: raise HTTPException(403,'Own report only')
        driver_id=d.id
    if driver_id is not None:
        d=db.get(Driver,driver_id)
        if not d or d.company_id!=cid: raise HTTPException(404,'Driver not found in company')
    since=period_start(period)
    drivers=list(db.scalars(select(Driver).where(Driver.company_id==cid,Driver.kind=='driver',*([Driver.id==driver_id] if driver_id else []))).all())
    output=[]
    for d in drivers:
        trips=list(db.scalars(select(Trip).where(Trip.company_id==cid,Trip.driver_id==d.id,Trip.started_at>=since,passenger_trips.REAL_TRIP).order_by(Trip.started_at.desc())).all())
        # Live counters include active-trip events. The official score continues
        # to use completed trips only, keeping provisional data out of the RAG.
        events=list(db.scalars(select(DrivingEvent).where(DrivingEvent.company_id==cid,DrivingEvent.driver_id==d.id,DrivingEvent.recorded_at>=since,
            DrivingEvent.trip_id.not_in(select(Trip.id).where(Trip.is_passenger)))).all())
        completed_trip_ids={t.id for t in trips if t.status=='completed'}
        official_events=[e for e in events if e.trip_id in completed_trip_ids]
        counts={k:sum(e.event_type==k or (k=='speeding' and e.event_type=='excessive_speeding') for e in events) for k in ('speeding','harsh_braking','harsh_acceleration','harsh_cornering')}
        km=sum(max(0,t.distance_km or 0) for t in trips if t.status=='completed')
        breakdown=calculate_safety_score(official_events,km,score_policy(db,cid),speed_limits_for_trips(db,cid,[t for t in trips if t.status=='completed']),db=db,trips=[t for t in trips if t.status=='completed'],flexible_policy=flexible_rag_policy(db,cid))
        score=breakdown['score']
        loc=db.scalar(select(DriverLocation).where(DriverLocation.company_id==cid,DriverLocation.driver_id==d.id).order_by(DriverLocation.id.desc()).limit(1))
        output.append({'driver_id':d.id,'driver_name':d.full_name,'trips':len(trips),'score':score,'score_model':breakdown.get('score_model','legacy_100'),'risk':breakdown['risk'],'score_breakdown':breakdown,'violations':counts,'latest_location':{'latitude':loc.latitude,'longitude':loc.longitude,'recorded_at':loc.recorded_at.isoformat(),'accuracy_m':loc.accuracy_m} if loc else None,'trip_details':[{'id':t.id,'vehicle_id':t.vehicle_id,'started_at':t.started_at.isoformat(),'ended_at':t.ended_at.isoformat() if t.ended_at else None,'status':t.status,'distance_km':t.distance_km,'max_speed_kmh':db.scalar(select(func.max(DriverLocation.speed_kmh)).where(DriverLocation.trip_id==t.id,DriverLocation.accuracy_m<=100,DriverLocation.speed_kmh>=0,DriverLocation.speed_kmh<=350)),'violations':[{'type':e.event_type,'value':e.value,'recorded_at':e.recorded_at.isoformat()} for e in events if e.trip_id==t.id]} for t in trips]})
    scores=[x['score'] for x in output if x['score'] is not None]
    return {'company_id':cid,'period':period,'from':since.isoformat(),'driver_count':len(output),'trip_count':sum(x['trips'] for x in output),'average_score':round(sum(scores)/len(scores),2) if scores else None,'score_model':'flexible_rag' if flexible_rag_policy(db,cid)['enabled'] else 'legacy_100','drivers':output}
