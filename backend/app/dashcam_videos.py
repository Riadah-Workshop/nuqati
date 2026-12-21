"""Dashcam video: the database and the disk (rules: app/dashcam_videos_logic.py; tables: migration 0047).

Three kinds of caller:

* The dashboard's routes (app/features/vehicle_videos.py): a manager lists the videos of a vehicle, asks the camera for a time,
  watches a file, starts and stops live video.
* A camera service: the program that speaks one family of cameras' own protocol (JT/T 808 and 1078, Jimi, Teltonika DualCam).
  It runs beside the API as the tracker receiver does, and uses the functions in the section "For a camera service" below:
  what is waiting to be asked of a camera, a clip that arrived, a live picture that started or ended. No camera service is in this
  file; each one is its own module, so a new brand does not touch the pages.
* The API's monitor thread: `housekeeping` deletes what is 15 days old and ends what was left open.

Files are kept under NUQATI_VIDEO_DIR (default /data/videos), which must be a volume both the API and the camera services see:

    clips/ab/abcdef....mp4      a stored clip; the name is random and says nothing about the vehicle
    live/<stream key>.mp4       a live picture while it is being watched: a fragmented MP4 that grows, deleted when the session ends

Nothing here ever serves a file by its name: the routes look a row up first and check the company.
"""
from __future__ import annotations

import hashlib
import logging
import os
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from . import dashcam_videos_logic as rules
from . import tracker_trips
from .audit import audit

log = logging.getLogger('nuqati.dashcam_videos')

DIR_SETTING = 'NUQATI_VIDEO_DIR'
DEFAULT_DIR = '/data/videos'
COPY_CHUNK = 1024 * 1024


def video_dir() -> Path:
    return Path(os.environ.get(DIR_SETTING) or DEFAULT_DIR)


def clip_path(storage_key: str) -> Path:
    return video_dir() / 'clips' / storage_key[:2] / f'{storage_key}.mp4'


def live_path(stream_key: str) -> Path:
    return video_dir() / 'live' / f'{stream_key}.mp4'


def storage_ready() -> bool:
    """Can a file be written? False on a server where the video volume was not set up; the pages say so instead of failing."""
    try:
        folder = video_dir()
        folder.mkdir(parents=True, exist_ok=True)
        return os.access(folder, os.W_OK)
    except OSError:
        return False


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def _remove(path: Path):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        log.exception('NUQATI_VIDEO_FILE_NOT_REMOVED')


# ---- For a camera service ----------------------------------------------------------------------------------------------------------
def device_by_number(db, vendor: str, number: str):
    """The enabled device with cameras that a connecting camera says it is, or None."""
    return db.execute(text('''SELECT id, company_id, vehicle_id, kind, cameras FROM telematics_devices
                              WHERE imei = :n AND vendor = :v AND enabled AND cameras <> \'\''''), {'n': number, 'v': vendor}).mappings().first()


def store_positions(db, device_id: int, points: list[dict], accuracy_source: str) -> int:
    """Keep the positions a dashcam with its own GPS sent, and let them make the vehicle's trips (app/tracker_trips.py: only while
    no tracker is the vehicle's source). Each point: recorded_at, latitude, longitude, speed_kmh, heading, satellites, altitude_m,
    ignition (the camera's ACC wire, or None) and raw_io (JSON text; {"io": {"16": metres}} carries the camera's odometer).
    The same point sent twice is kept once. Commits. Returns how many were new."""
    device = db.execute(text('SELECT id, company_id, vehicle_id FROM telematics_devices WHERE id = :d AND enabled'), {'d': device_id}).mappings().first()
    if not device:
        return 0
    new_times = []
    for point in points:
        saved = db.execute(text('''INSERT INTO telematics_points (device_id, company_id, vehicle_id, recorded_at, latitude, longitude,
                speed_kmh, heading, satellites, altitude_m, ignition, accuracy_source, raw_io)
            VALUES (:device_id, :company_id, :vehicle_id, :recorded_at, :latitude, :longitude,
                :speed_kmh, :heading, :satellites, :altitude_m, :ignition, :source, :raw_io)
            ON CONFLICT (device_id, recorded_at, latitude, longitude) DO NOTHING RETURNING recorded_at'''),
            {'heading': None, 'satellites': None, 'altitude_m': None, 'ignition': None, 'raw_io': None, **point,
             'device_id': device['id'], 'company_id': device['company_id'], 'vehicle_id': device['vehicle_id'], 'source': accuracy_source[:40]}).first()
        if saved:
            new_times.append(saved[0])
    db.execute(text('UPDATE telematics_devices SET last_seen_at = CURRENT_TIMESTAMP WHERE id = :id'), {'id': device['id']})
    db.commit()
    if new_times:
        try:
            tracker_trips.apply_new_points(db, device['id'], min(new_times))
        except Exception:
            db.rollback()
            log.exception('NUQATI_DASHCAM_TRIPS_NOT_UPDATED device=%s', device['id'])
    return len(new_times)


def heard_from(db, device_id: int):
    """The camera is connected (it signed in, or sent its heartbeat). Commits."""
    db.execute(text('UPDATE telematics_devices SET last_seen_at = CURRENT_TIMESTAMP WHERE id = :id'), {'id': device_id})
    db.commit()


def waiting_requests(db, device_id: int, now: datetime | None = None) -> list[dict]:
    """The times managers asked this camera for and that were not passed to it yet, oldest first. Marks them as sent. Commits."""
    rows = db.execute(text('''UPDATE vehicle_videos SET status = 'sent', sent_at = :now
            WHERE id IN (SELECT id FROM vehicle_videos WHERE device_id = :d AND status = 'requested' ORDER BY id FOR UPDATE SKIP LOCKED)
            RETURNING id, camera, started_at, ended_at'''), {'d': device_id, 'now': _now(now)}).mappings().all()
    db.commit()
    return sorted((dict(row) for row in rows), key=lambda row: row['id'])


def fail_request(db, request_id: int, reason: str = 'not_recorded'):
    """The camera answered that it cannot give this time (nothing recorded then, card error). Commits."""
    db.execute(text("UPDATE vehicle_videos SET status = 'failed', failure = :r WHERE id = :id AND status IN ('requested','sent')"),
               {'id': request_id, 'r': reason[:40]})
    db.commit()


def store_clip(db, *, device_id: int, camera: str, started_at: datetime, ended_at: datetime, source: Path,
               event_type: str | None = None, request_id: int | None = None, now: datetime | None = None) -> int | None:
    """Keep a clip that arrived from a camera: an event clip it sent by itself, or the answer to a request (`request_id`).

    `source` is a finished MP4 file; it is copied, and the caller removes its own copy. Returns the row's id, or None when the
    clip is refused (not an MP4, too large, unknown device or camera, the request no longer waits) or is already stored. Commits."""
    now = _now(now)
    device = db.execute(text('SELECT id, company_id, vehicle_id, cameras FROM telematics_devices WHERE id = :d'), {'d': device_id}).mappings().first()
    if not device or camera not in rules.cameras_of(device['cameras']) or ended_at <= started_at:
        return None
    try:
        size = source.stat().st_size
        with source.open('rb') as file:
            head = file.read(16)
    except OSError:
        return None
    if not 0 < size <= rules.MAX_CLIP_BYTES or not rules.looks_like_mp4(head):
        log.warning('NUQATI_VIDEO_REFUSED device=%s size=%s', device_id, size)
        return None
    if request_id is not None:
        waiting = db.execute(text('''SELECT id FROM vehicle_videos WHERE id = :id AND device_id = :d AND camera = :c
                AND status IN ('requested','sent') FOR UPDATE'''), {'id': request_id, 'd': device_id, 'c': camera}).first()
        if not waiting:
            return None
    elif db.execute(text('''SELECT 1 FROM vehicle_videos WHERE device_id = :d AND camera = :c AND kind = 'event' AND started_at = :s'''),
                    {'d': device_id, 'c': camera, 's': started_at}).first():
        return None                              # the camera sent the same event clip again
    key = secrets.token_hex(20)
    target = clip_path(key)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix('.part')
    digest = hashlib.sha256()
    try:
        with source.open('rb') as reader, partial.open('wb') as writer:
            while chunk := reader.read(COPY_CHUNK):
                digest.update(chunk)
                writer.write(chunk)
        partial.replace(target)
    except OSError:
        _remove(partial)
        log.exception('NUQATI_VIDEO_NOT_STORED device=%s', device_id)
        return None
    values = {'key': key, 'size': size, 'sha': digest.hexdigest(), 'now': now, 'until': now + rules.KEEP_FOR, 'mime': rules.MIME_MP4}
    try:
        if request_id is not None:
            db.execute(text('''UPDATE vehicle_videos SET status = 'ready', failure = NULL, storage_key = :key, size_bytes = :size, sha256 = :sha,
                    mime_type = :mime, received_at = :now, delete_after = :until WHERE id = :id'''), {**values, 'id': request_id})
            row_id = request_id
        else:
            row_id = db.execute(text('''INSERT INTO vehicle_videos (company_id, vehicle_id, device_id, camera, kind, event_type, started_at, ended_at,
                    status, storage_key, size_bytes, sha256, mime_type, received_at, delete_after)
                VALUES (:c, :v, :d, :camera, 'event', :event, :s, :e, 'ready', :key, :size, :sha, :mime, :now, :until) RETURNING id'''),
                {**values, 'c': device['company_id'], 'v': device['vehicle_id'], 'd': device_id, 'camera': camera,
                 'event': (event_type or 'event')[:40], 's': started_at, 'e': ended_at}).scalar_one()
        db.commit()
    except Exception:
        db.rollback()
        _remove(target)
        raise
    return row_id


def live_requests(db, device_id: int) -> list[dict]:
    """The live sessions waiting for this camera to start sending, and where to write each picture."""
    rows = db.execute(text("SELECT id, camera, stream_key FROM live_video_sessions WHERE device_id = :d AND status = 'requested' ORDER BY id"),
                      {'d': device_id}).mappings().all()
    return [{'id': row['id'], 'camera': row['camera'], 'path': live_path(row['stream_key'])} for row in rows]


def live_started(db, session_id: int, codecs: str, now: datetime | None = None) -> bool:
    """The camera's picture is being written to the session's file. `codecs` is what a browser needs to play it, for example
    'avc1.64001f' or 'avc1.64001f,mp4a.40.2'. Commits."""
    done = db.execute(text('''UPDATE live_video_sessions SET status = 'live', live_at = :now, codecs = :codecs
            WHERE id = :id AND status = 'requested' RETURNING id'''), {'id': session_id, 'now': _now(now), 'codecs': codecs[:80]}).first()
    db.commit()
    return bool(done)


def live_wanted(db, device_id: int) -> set[int]:
    """The sessions of this camera that are still open; the camera service stops sending for any other."""
    return set(db.execute(text("SELECT id FROM live_video_sessions WHERE device_id = :d AND status IN ('requested','live')"), {'d': device_id}).scalars().all())


def end_live(db, session_id: int, reason: str, now: datetime | None = None) -> bool:
    """End a session (the manager stopped, the camera stopped, a limit was reached) and delete its picture. Commits."""
    row = db.execute(text('''UPDATE live_video_sessions SET status = 'ended', ended_at = :now, end_reason = :r
            WHERE id = :id AND status IN ('requested','live') RETURNING stream_key'''), {'id': session_id, 'now': _now(now), 'r': reason}).first()
    db.commit()
    if row:
        _remove(live_path(row[0]))
    return bool(row)


# ---- For the dashboard's routes ---------------------------------------------------------------------------------------------------
def delete_video(db, video_id: int) -> bool:
    """Remove one video: the row, then the file. Does not commit the row (the route audits in the same transaction)."""
    row = db.execute(text('DELETE FROM vehicle_videos WHERE id = :id RETURNING storage_key'), {'id': video_id}).first()
    if row is None:
        return False
    if row[0]:
        _remove(clip_path(row[0]))
    return True


# ---- For the monitor thread --------------------------------------------------------------------------------------------------------
def housekeeping(db, now: datetime | None = None) -> dict:
    """Delete videos whose 15 days are over, fail requests no camera answered in a day, drop old failed requests, end live sessions
    left open, and remove files that belong to no row. Commits. Returns the counts."""
    now = _now(now)
    expired = db.execute(text('DELETE FROM vehicle_videos WHERE delete_after IS NOT NULL AND delete_after <= :now RETURNING storage_key, company_id'),
                         {'now': now}).all()
    for key, _ in expired:
        if key:
            _remove(clip_path(key))
    unanswered = db.execute(text('''UPDATE vehicle_videos SET status = 'failed', failure = 'no_answer'
            WHERE status IN ('requested','sent') AND requested_at <= :t RETURNING id'''), {'t': now - rules.REQUEST_WAIT}).all()
    dropped = db.execute(text("DELETE FROM vehicle_videos WHERE status = 'failed' AND requested_at <= :t RETURNING id"),
                         {'t': now - rules.FAILED_KEPT_FOR}).all()
    if expired:
        # one line per run, as the GPS clean-up writes: how many and the rule, never which vehicle
        audit(db, 'retention.video_purge', detail={'deleted': len(expired), 'keep_days': rules.KEEP_DAYS, 'companies': len({c for _, c in expired})})
    db.commit()
    ended = end_stale_live(db, now)
    orphans = _remove_orphans(db, now)
    return {'deleted': len(expired), 'unanswered': len(unanswered), 'dropped': len(dropped), 'live_ended': ended, 'orphans': orphans}


def end_stale_live(db, now: datetime | None = None) -> int:
    """End the open live sessions that no camera answered, nobody watches any more, or that reached the time limit. Commits."""
    now = _now(now)
    ended = 0
    for row in db.execute(text("SELECT id, status, requested_at, live_at, last_watched_at FROM live_video_sessions WHERE status IN ('requested','live')")).mappings().all():
        reason = rules.live_end_reason(row['status'], row['requested_at'], row['live_at'], row['last_watched_at'], now)
        if reason and end_live(db, row['id'], reason, now):
            ended += 1
    return ended


def _remove_orphans(db, now: datetime) -> int:
    """Files on the disk that no row points to (a crash between writing the file and the row), older than an hour."""
    removed = 0
    root = video_dir()
    try:
        clips = [path for path in (root / 'clips').glob('*/*') if path.is_file()]
        lives = [path for path in (root / 'live').glob('*.mp4') if path.is_file()]
    except OSError:
        return 0
    known = set(db.execute(text('SELECT storage_key FROM vehicle_videos WHERE storage_key IS NOT NULL')).scalars().all())
    open_live = set(db.execute(text("SELECT stream_key FROM live_video_sessions WHERE status IN ('requested','live')")).scalars().all())
    for path, keep in [(p, p.stem in known) for p in clips] + [(p, p.stem in open_live) for p in lives]:
        try:
            if not keep and now.timestamp() - path.stat().st_mtime > 3600:
                path.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def remove_all_files():
    """For tests only: empty the video folder."""
    shutil.rmtree(video_dir(), ignore_errors=True)
