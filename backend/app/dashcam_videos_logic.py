"""Dashcam video: the rules, with no database and no disk, so they are tested without either (test_dashcam_videos_logic.py).

The owner's decisions (21 December 2026):

* The Video Gallery holds event clips the camera sends by itself, and any time a manager asks the camera for.
* Road and cabin cameras are both shown.
* A video stays 15 days on the server, then it is deleted.

The database and disk side is app/dashcam_videos.py; the routes are app/features/vehicle_videos.py.
"""
from __future__ import annotations

import struct
from datetime import datetime, timedelta

CAMERAS = ('road', 'cabin')
KEEP_DAYS = 15                                  # a stored video is deleted this long after it arrived
KEEP_FOR = timedelta(days=KEEP_DAYS)

# ---- a time a manager asks the camera for -------------------------------------------------------------------------------------------
REQUEST_MIN_SECONDS = 10
REQUEST_MAX_SECONDS = 180                       # one request; a longer time is several requests (the file travels over the camera's SIM)
REQUEST_BACK_DAYS = 30                          # the camera's memory card decides what it still has; older than this is not asked
REQUEST_WAIT = timedelta(hours=24)              # a parked camera sleeps: the request waits for it this long, then fails
MAX_WAITING_PER_VEHICLE = 20
FAILED_KEPT_FOR = KEEP_FOR                      # a request that failed leaves the list after the same 15 days

# ---- a stored file ------------------------------------------------------------------------------------------------------------------
MAX_CLIP_BYTES = 300 * 1024 * 1024
MIME_MP4 = 'video/mp4'

# ---- live video ---------------------------------------------------------------------------------------------------------------------
LIVE_ANSWER_SECONDS = 60                        # the camera did not start sending within this: the session ends
LIVE_MAX_SECONDS = 300                          # one viewing; "Continue" starts another (the stream uses the camera's SIM data)
LIVE_UNWATCHED_SECONDS = 30                     # nobody asked about the session for this long (the page was closed): it ends
ONLINE_WITHIN = timedelta(minutes=5)            # a device heard from this recently is connected


class VideoError(ValueError):
    """Something the rules refuse; the message is safe to show to the person."""


def cameras_of(stored: str | None) -> tuple[str, ...]:
    """'road,cabin' -> ('road', 'cabin'), in the fixed order, unknown names dropped."""
    have = {part.strip() for part in (stored or '').split(',')}
    return tuple(camera for camera in CAMERAS if camera in have)


def cameras_text(cameras) -> str:
    """The stored form of a choice of cameras; raises for a name that is not a camera."""
    chosen = list(dict.fromkeys(cameras or ()))
    if any(camera not in CAMERAS for camera in chosen):
        raise VideoError('Unknown camera')
    return ','.join(camera for camera in CAMERAS if camera in chosen)


def is_online(last_seen_at: datetime | None, now: datetime) -> bool:
    return last_seen_at is not None and now - last_seen_at <= ONLINE_WITHIN


def check_request(start_at: datetime, seconds: int, cameras, device_cameras, now: datetime) -> tuple[datetime, datetime, tuple[str, ...]]:
    """A manager asks the camera for a time. Returns (start, end, cameras) or raises VideoError."""
    if start_at.tzinfo is None:
        raise VideoError('Timezone offset required')
    if not isinstance(seconds, int) or not REQUEST_MIN_SECONDS <= seconds <= REQUEST_MAX_SECONDS:
        raise VideoError(f'Ask for {REQUEST_MIN_SECONDS} to {REQUEST_MAX_SECONDS} seconds at a time')
    end_at = start_at + timedelta(seconds=seconds)
    if end_at > now:
        raise VideoError('The time asked for has not passed yet')
    if start_at < now - timedelta(days=REQUEST_BACK_DAYS):
        raise VideoError(f'The camera does not keep recordings older than {REQUEST_BACK_DAYS} days')
    asked = list(cameras or ())
    chosen = tuple(camera for camera in CAMERAS if camera in asked)
    if not chosen or len(chosen) != len(asked):        # nothing chosen, a name that is not a camera, or the same camera twice
        raise VideoError('Choose the road camera, the cabin camera or both')
    missing = [camera for camera in chosen if camera not in device_cameras]
    if missing:
        raise VideoError(f'This vehicle has no {missing[0]} camera')
    return start_at, end_at, chosen


def looks_like_mp4(head: bytes) -> bool:
    """The first bytes of an MP4 file: a box of type 'ftyp' (or 'styp' for a file cut from a stream)."""
    return len(head) >= 12 and head[4:8] in (b'ftyp', b'styp') and 8 <= struct.unpack('>I', head[:4])[0] <= 4096


# ---- live stream: a fragmented MP4 file that grows --------------------------------------------------------------------------------
# The camera service writes the live picture as a fragmented MP4 (ftyp, moov, then moof+mdat pairs, each pair a second or two of
# video). The API reads the growing file and passes it on to the viewer's browser. A viewer who joins late gets the start of the
# file (ftyp and moov, which describe the video) and then the newest whole fragment, never half of one.
BOX_HEADER = 8


def whole_boxes(data: bytes, offset: int = 0) -> list[tuple[bytes, int, int]]:
    """The complete top-level boxes in `data`, as (type, start, size) with `start` counted from `offset`. Stops at the first box
    that is not complete yet (the file is still being written) or not a plain box."""
    found = []
    position = 0
    while position + BOX_HEADER <= len(data):
        size = struct.unpack('>I', data[position:position + 4])[0]
        kind = data[position + 4:position + 8]
        header = BOX_HEADER
        if size == 1:                           # a 64-bit size follows the type
            if position + 16 > len(data):
                break
            size = struct.unpack('>Q', data[position + 8:position + 16])[0]
            header = 16
        if size < header or not kind.isalnum():
            break                               # not a box: stop rather than guess
        if position + size > len(data):
            break
        found.append((kind, offset + position, size))
        position += size
    return found


def live_join(boxes: list[tuple[bytes, int, int]]) -> tuple[int, int] | None:
    """Where a new viewer starts in the growing file: (end of the opening part, start of the newest whole fragment), or None while
    the file does not hold its opening part and one whole fragment yet."""
    first_fragment = next((start for kind, start, _ in boxes if kind == b'moof'), None)
    if first_fragment is None or not any(kind == b'moov' and start < first_fragment for kind, start, _ in boxes):
        return None
    newest = None
    for index, (kind, start, _) in enumerate(boxes):
        if kind == b'moof' and index + 1 < len(boxes) and boxes[index + 1][0] == b'mdat':
            newest = start
    if newest is None:
        return None
    return first_fragment, newest


def live_end_reason(status: str, requested_at: datetime, live_at: datetime | None, last_watched_at: datetime, now: datetime) -> str | None:
    """Why an open live session must end now, or None when it goes on."""
    if status == 'requested' and (now - requested_at).total_seconds() > LIVE_ANSWER_SECONDS:
        return 'no_answer'
    if (now - last_watched_at).total_seconds() > LIVE_UNWATCHED_SECONDS:
        return 'not_watched'
    if status == 'live' and live_at is not None and (now - live_at).total_seconds() > LIVE_MAX_SECONDS:
        return 'time_limit'
    return None
