"""Video Gallery and Live Video: the dashcam's video, under the vehicle it is linked to (21 December 2026, the owner).

* Video Gallery (/api/v1/fleet/videos): the clips of a vehicle. Event clips arrive from the camera by themselves; a manager can
  ask the camera for any time ("ask by time"), and the clip appears when the camera has sent it. Kept 15 days.
* Live Video (/api/v1/fleet/live-video): a manager watches the road or the cabin camera now, for a few minutes at a time.

Who: Super Admin, company admin, fleet manager. Video of the cabin shows a person, so the two pages are not open to the other
dashboard roles, and every viewing, request, deletion and live session is written to the security audit (who, which vehicle, which
camera; never a place). While the vehicle's driver has Privacy Mode on, live video is refused, as the live map hides the position.

A vehicle has video when one of its enabled devices has cameras. The file never leaves by a public link: the page fetches it with
the person's token and plays it from memory, as photos are shown.

The cameras' own protocols are not here. A camera service (app/dashcam_videos.py, "For a camera service") passes requests to the
camera and stores what comes back; until one is connected for a vehicle's camera, requests wait and live video ends unanswered.
"""
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import dashcam_videos as store
from .. import dashcam_videos_logic as rules
from .. import tracker_trips
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import SessionLocal, get_db
from ..models import User, Vehicle

VIDEO_ROLES = ('super_admin', 'company_admin', 'fleet_manager')
MAX_LIST = 500
STREAM_CHUNK = 256 * 1024
STREAM_POLL_SECONDS = 0.25
STREAM_CHECK_SECONDS = 2.0


def _iso(when):
    return when.isoformat() if when else None


def _company(user: User, company_id: int | None) -> int:
    allow(user, *VIDEO_ROLES)
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    return cid


def _vehicle(db: Session, user: User, vehicle_id: int) -> Vehicle:
    allow(user, *VIDEO_ROLES)
    vehicle = db.get(Vehicle, vehicle_id)
    if not vehicle:
        raise HTTPException(404, 'Vehicle not found')
    scope(user, vehicle.company_id)
    return vehicle


def _camera_device(db: Session, vehicle_id: int):
    """The vehicle's enabled device with cameras (the newest, when a camera was replaced)."""
    return db.execute(text('''SELECT id, vendor, model, kind, cameras, last_seen_at FROM telematics_devices
            WHERE vehicle_id = :v AND enabled AND cameras <> '' ORDER BY id DESC LIMIT 1'''), {'v': vehicle_id}).mappings().first()


def _privacy_on(db: Session, driver_id: int | None) -> bool:
    if not driver_id:
        return False
    row = db.execute(text('SELECT privacy_enabled FROM mobile_privacy_audit WHERE driver_id = :d ORDER BY selected_at DESC LIMIT 1'),
                     {'d': driver_id}).first()
    return bool(row and row[0])


def _source(db: Session, vehicle_id: int, kinds: set, now: datetime) -> str:
    """Where the vehicle's own record (trips, mileage, position) comes from now: tracker, else dashcam, else the driver's phone."""
    if 'tracker' in kinds and tracker_trips.tracker_is_source(db, vehicle_id, now, now):
        return 'tracker'
    if kinds and tracker_trips.tracker_covers(db, vehicle_id, now, now):
        return 'dashcam' if 'dashcam' in kinds else 'tracker'
    return 'phone'


def _video_json(row) -> dict:
    return {'id': row['id'], 'vehicle_id': row['vehicle_id'], 'camera': row['camera'], 'kind': row['kind'], 'event_type': row['event_type'],
            'started_at': _iso(row['started_at']), 'ended_at': _iso(row['ended_at']),
            'seconds': round((row['ended_at'] - row['started_at']).total_seconds()),
            'status': row['status'], 'failure': row['failure'], 'requested_at': _iso(row['requested_at']),
            'requested_by_name': row['requested_by_name'], 'received_at': _iso(row['received_at']),
            'delete_after': _iso(row['delete_after']), 'size_bytes': row['size_bytes']}


# ---- the vehicles that have cameras (both pages' picker) ---------------------------------------------------------------------------
@app.get('/api/v1/fleet/videos/cameras')
def video_cameras(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    now = datetime.now(timezone.utc)
    rows = db.execute(text('''SELECT DISTINCT ON (d.vehicle_id) d.vehicle_id, d.id AS device_id, d.vendor, d.model, d.kind, d.cameras, d.last_seen_at,
                v.plate_number, v.make_model, v.assigned_driver_id
            FROM telematics_devices d JOIN vehicles v ON v.id = d.vehicle_id
            WHERE d.company_id = :c AND d.enabled AND d.cameras <> '' ORDER BY d.vehicle_id, d.id DESC'''), {'c': cid}).mappings().all()
    kinds = {}
    for vehicle_id, kind in db.execute(text('SELECT vehicle_id, kind FROM telematics_devices WHERE company_id = :c AND enabled'), {'c': cid}):
        kinds.setdefault(vehicle_id, set()).add(kind)
    vehicles = [{'vehicle_id': r['vehicle_id'], 'plate_number': r['plate_number'], 'make_model': r['make_model'], 'device_id': r['device_id'],
                 'vendor': r['vendor'], 'model': r['model'], 'cameras': list(rules.cameras_of(r['cameras'])),
                 'last_seen_at': _iso(r['last_seen_at']), 'online': rules.is_online(r['last_seen_at'], now),
                 'record_source': _source(db, r['vehicle_id'], kinds.get(r['vehicle_id'], set()), now),
                 'privacy': _privacy_on(db, r['assigned_driver_id'])} for r in rows]
    vehicles.sort(key=lambda v: v['plate_number'])
    return {'company_id': cid, 'storage_ready': store.storage_ready(), 'keep_days': rules.KEEP_DAYS,
            'request_seconds': [rules.REQUEST_MIN_SECONDS, rules.REQUEST_MAX_SECONDS], 'request_back_days': rules.REQUEST_BACK_DAYS,
            'live_max_seconds': rules.LIVE_MAX_SECONDS, 'vehicles': vehicles}


# ---- Video Gallery -------------------------------------------------------------------------------------------------------------------
@app.get('/api/v1/fleet/videos')
def list_videos(start_at: datetime, end_at: datetime, company_id: int | None = None, vehicle_id: int | None = None,
                camera: str | None = None, kind: str | None = None, limit: int = 200,
                db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise HTTPException(422, 'Timezone offsets required')
    if end_at <= start_at or end_at - start_at > timedelta(days=92):
        raise HTTPException(422, 'Select a positive interval of at most 92 days')
    if camera is not None and camera not in rules.CAMERAS:
        raise HTTPException(422, 'Unknown camera')
    if kind is not None and kind not in ('event', 'requested'):
        raise HTTPException(422, 'Unknown kind')
    limit = max(1, min(limit, MAX_LIST))
    rows = db.execute(text('''SELECT v.id, v.company_id, v.vehicle_id, v.camera, v.kind, v.event_type, v.started_at, v.ended_at, v.status, v.failure,
                v.requested_at, v.received_at, v.delete_after, v.size_bytes, v.storage_key, v.mime_type, u.full_name AS requested_by_name
            FROM vehicle_videos v LEFT JOIN users u ON u.id = v.requested_by
            WHERE v.company_id = :c AND v.started_at >= :a AND v.started_at <= :b
              AND (CAST(:vehicle AS integer) IS NULL OR v.vehicle_id = :vehicle)
              AND (CAST(:camera AS text) IS NULL OR v.camera = :camera) AND (CAST(:kind AS text) IS NULL OR v.kind = :kind)
            ORDER BY v.started_at DESC, v.id DESC LIMIT :n'''),
            {'c': cid, 'a': start_at, 'b': end_at, 'vehicle': vehicle_id, 'camera': camera, 'kind': kind, 'n': limit + 1}).mappings().all()
    return {'company_id': cid, 'keep_days': rules.KEEP_DAYS, 'truncated': len(rows) > limit, 'videos': [_video_json(r) for r in rows[:limit]]}


class VideoRequestIn(BaseModel):
    vehicle_id: int
    cameras: list[str] = Field(min_length=1, max_length=2)
    start_at: datetime
    seconds: int


@app.post('/api/v1/fleet/videos/requests', status_code=201)
def request_video(data: VideoRequestIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Ask the vehicle's camera for a time. One row per camera; each becomes a video when the camera has sent it."""
    vehicle = _vehicle(db, user, data.vehicle_id)
    device = _camera_device(db, vehicle.id)
    if not device:
        raise HTTPException(409, 'This vehicle has no camera')
    now = datetime.now(timezone.utc)
    try:
        start_at, end_at, cameras = rules.check_request(data.start_at, data.seconds, data.cameras, rules.cameras_of(device['cameras']), now)
    except rules.VideoError as problem:
        raise HTTPException(422, str(problem)) from None
    waiting = db.execute(text("SELECT count(*) FROM vehicle_videos WHERE vehicle_id = :v AND status IN ('requested','sent')"), {'v': vehicle.id}).scalar()
    if waiting + len(cameras) > rules.MAX_WAITING_PER_VEHICLE:
        raise HTTPException(409, 'Too many requests are waiting for this camera')
    ids = []
    for camera in cameras:
        same = db.execute(text('''SELECT id FROM vehicle_videos WHERE device_id = :d AND camera = :c AND kind = 'requested'
                AND started_at = :s AND ended_at = :e AND status IN ('requested','sent','ready')'''),
                {'d': device['id'], 'c': camera, 's': start_at, 'e': end_at}).scalar()
        if same:
            ids.append(same)        # asked for already: the same row answers
            continue
        ids.append(db.execute(text('''INSERT INTO vehicle_videos (company_id, vehicle_id, device_id, camera, kind, started_at, ended_at, status,
                requested_by, requested_at) VALUES (:co, :v, :d, :c, 'requested', :s, :e, 'requested', :u, :now) RETURNING id'''),
                {'co': vehicle.company_id, 'v': vehicle.id, 'd': device['id'], 'c': camera, 's': start_at, 'e': end_at, 'u': user.id, 'now': now}).scalar_one())
    audit(db, 'video.request', actor=user, target_type='vehicle', target_id=vehicle.id, company_id=vehicle.company_id, request=request,
          detail={'cameras': list(cameras), 'start_at': start_at.isoformat(), 'seconds': data.seconds})
    db.commit()
    return {'ids': ids, 'online': rules.is_online(device['last_seen_at'], now)}


def _video(db: Session, user: User, video_id: int):
    allow(user, *VIDEO_ROLES)
    row = db.execute(text('''SELECT v.id, v.company_id, v.vehicle_id, v.camera, v.kind, v.event_type, v.started_at, v.ended_at, v.status, v.failure,
                v.requested_at, v.received_at, v.delete_after, v.size_bytes, v.storage_key, v.mime_type, u.full_name AS requested_by_name
            FROM vehicle_videos v LEFT JOIN users u ON u.id = v.requested_by WHERE v.id = :id'''), {'id': video_id}).mappings().first()
    if not row:
        raise HTTPException(404, 'Video not found')
    scope(user, row['company_id'])
    return row


@app.get('/api/v1/fleet/videos/{video_id}/file')
def video_file(video_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _video(db, user, video_id)
    if row['status'] != 'ready' or not row['storage_key']:
        raise HTTPException(409, 'The camera has not sent this video yet')
    path = store.clip_path(row['storage_key'])
    try:
        file = path.open('rb')
    except OSError:
        raise HTTPException(404, 'The video file is no longer on the server') from None
    audit(db, 'video.view', actor=user, target_type='vehicle_video', target_id=video_id, company_id=row['company_id'], request=request,
          detail={'vehicle_id': row['vehicle_id'], 'camera': row['camera'], 'kind': row['kind']})
    db.commit()

    def chunks():
        with file:
            while chunk := file.read(STREAM_CHUNK):
                yield chunk

    return StreamingResponse(chunks(), media_type=rules.MIME_MP4, headers={
        'Content-Length': str(row['size_bytes']), 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
        'Content-Disposition': f'inline; filename="nuqati-video-{video_id}.mp4"'})


@app.delete('/api/v1/fleet/videos/{video_id}')
def delete_video(video_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _video(db, user, video_id)
    store.delete_video(db, video_id)
    audit(db, 'video.delete', actor=user, target_type='vehicle_video', target_id=video_id, company_id=row['company_id'], request=request,
          detail={'vehicle_id': row['vehicle_id'], 'camera': row['camera'], 'kind': row['kind'], 'status': row['status']})
    db.commit()
    return {'deleted': True}


# ---- Live Video ----------------------------------------------------------------------------------------------------------------------
class LiveIn(BaseModel):
    vehicle_id: int
    camera: str = Field(pattern=r'^(road|cabin)$')


def _session_json(row, now: datetime) -> dict:
    left = None
    if row['status'] == 'live' and row['live_at'] is not None:
        left = max(0, round(rules.LIVE_MAX_SECONDS - (now - row['live_at']).total_seconds()))
    return {'id': row['id'], 'vehicle_id': row['vehicle_id'], 'camera': row['camera'], 'status': row['status'], 'end_reason': row['end_reason'],
            'requested_at': _iso(row['requested_at']), 'live_at': _iso(row['live_at']), 'ended_at': _iso(row['ended_at']),
            'codecs': row['codecs'], 'seconds_left': left,
            'stream_path': f"/api/v1/fleet/live-video/sessions/{row['id']}/stream" if row['status'] == 'live' else None}


def _session(db: Session, user: User, session_id: int):
    allow(user, *VIDEO_ROLES)
    row = db.execute(text('SELECT * FROM live_video_sessions WHERE id = :id'), {'id': session_id}).mappings().first()
    if not row:
        raise HTTPException(404, 'Live session not found')
    scope(user, row['company_id'])
    return row


@app.post('/api/v1/fleet/live-video/sessions', status_code=201)
def start_live(data: LiveIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    vehicle = _vehicle(db, user, data.vehicle_id)
    device = _camera_device(db, vehicle.id)
    if not device or data.camera not in rules.cameras_of(device['cameras']):
        raise HTTPException(409, f'This vehicle has no {data.camera} camera')
    if _privacy_on(db, vehicle.assigned_driver_id):
        raise HTTPException(409, 'The driver has Privacy Mode on; live video is not shown')
    if not store.storage_ready():
        raise HTTPException(503, 'The video storage is not set up on the server')
    now = datetime.now(timezone.utc)
    store.end_stale_live(db, now)
    # one viewing of a camera at a time: a second person joins the first one's picture
    open_one = db.execute(text("SELECT * FROM live_video_sessions WHERE device_id = :d AND camera = :c AND status IN ('requested','live')"),
                          {'d': device['id'], 'c': data.camera}).mappings().first()
    if open_one:
        db.execute(text('UPDATE live_video_sessions SET last_watched_at = :now WHERE id = :id'), {'now': now, 'id': open_one['id']})
        session_id = open_one['id']
    else:
        session_id = db.execute(text('''INSERT INTO live_video_sessions (company_id, vehicle_id, device_id, camera, requested_by, requested_at,
                last_watched_at, stream_key) VALUES (:co, :v, :d, :c, :u, :now, :now, :key) RETURNING id'''),
                {'co': vehicle.company_id, 'v': vehicle.id, 'd': device['id'], 'c': data.camera, 'u': user.id, 'now': now,
                 'key': secrets.token_hex(16)}).scalar_one()
    audit(db, 'live_video.start', actor=user, target_type='vehicle', target_id=vehicle.id, company_id=vehicle.company_id, request=request,
          detail={'camera': data.camera, 'session_id': session_id, 'joined': bool(open_one)})
    db.commit()
    row = db.execute(text('SELECT * FROM live_video_sessions WHERE id = :id'), {'id': session_id}).mappings().first()
    return {**_session_json(row, now), 'online': rules.is_online(device['last_seen_at'], now), 'answer_seconds': rules.LIVE_ANSWER_SECONDS}


@app.get('/api/v1/fleet/live-video/sessions/{session_id}')
def live_state(session_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The page asks every few seconds while it is open; that is also how the server knows somebody is still watching."""
    row = _session(db, user, session_id)
    now = datetime.now(timezone.utc)
    if row['status'] != 'ended':
        reason = rules.live_end_reason(row['status'], row['requested_at'], row['live_at'], now, now)
        if reason:
            store.end_live(db, session_id, reason, now)
        else:
            db.execute(text('UPDATE live_video_sessions SET last_watched_at = :now WHERE id = :id'), {'now': now, 'id': session_id})
            db.commit()
        row = db.execute(text('SELECT * FROM live_video_sessions WHERE id = :id'), {'id': session_id}).mappings().first()
    return _session_json(row, now)


@app.post('/api/v1/fleet/live-video/sessions/{session_id}/stop')
def stop_live(session_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _session(db, user, session_id)
    stopped = store.end_live(db, session_id, 'stopped')
    if stopped:
        audit(db, 'live_video.stop', actor=user, target_type='vehicle', target_id=row['vehicle_id'], company_id=row['company_id'], request=request,
              detail={'camera': row['camera'], 'session_id': session_id})
        db.commit()
    return {'stopped': stopped}


def _still_live(session_id: int) -> bool:
    with SessionLocal() as db:
        return db.execute(text("SELECT status FROM live_video_sessions WHERE id = :id"), {'id': session_id}).scalar() == 'live'


def live_chunks(path, still_live, *, poll=STREAM_POLL_SECONDS, check=STREAM_CHECK_SECONDS, clock=time.monotonic, sleep=time.sleep):
    """The growing live file for one viewer: its opening part, then whole boxes from the newest whole fragment on, as they are written.
    Ends when the session is no longer live or the file is gone."""
    try:
        file = path.open('rb')
    except OSError:
        return
    with file:
        known = b''                 # the file's bytes from `base` on that are not passed on yet
        base = 0
        joined = False
        boxes_seen = []             # (type, start, size) of every whole box, until the viewer has joined
        last_check = clock()
        while True:
            fresh = file.read(STREAM_CHUNK)
            if fresh:
                known += fresh
            boxes = rules.whole_boxes(known, base)
            if boxes:
                end = boxes[-1][1] + boxes[-1][2]
                if not joined:
                    boxes_seen += boxes
                    start = rules.live_join(boxes_seen)
                    if start is not None:
                        opening_end, newest = start
                        read_to = file.tell()
                        file.seek(0)
                        yield file.read(opening_end)
                        file.seek(newest)
                        yield file.read(end - newest)
                        file.seek(read_to)
                        joined = True
                        boxes_seen = []
                else:
                    yield known[:end - base]
                known = known[end - base:]
                base = end
            if clock() - last_check >= check:
                last_check = clock()
                if not still_live():
                    return
            if not fresh:
                sleep(poll)


@app.get('/api/v1/fleet/live-video/sessions/{session_id}/stream')
def live_stream(session_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _session(db, user, session_id)
    if row['status'] != 'live':
        raise HTTPException(409, 'The camera is not sending yet')
    path = store.live_path(row['stream_key'])
    db.close()      # the picture is sent for minutes: do not hold a database connection for it
    return StreamingResponse(live_chunks(path, lambda: _still_live(session_id)), media_type=rules.MIME_MP4,
                             headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'X-Accel-Buffering': 'no'})
