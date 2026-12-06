"""Harsh braking, harsh acceleration and harsh cornering, judged from a trip's GPS points (December 2026).

Before, one pair of GPS speed readings was enough: the phone sent "acceleration" for a point, the server compared the same two
speeds and called that a confirmation, and an event raised by the phone itself was accepted as long as any GPS point lay within
5 s of it. One wrong reading (under a bridge, leaving a tunnel, between tall buildings) became an official event.

The rule here is the one the two phone recorders use (NuqatiIOSNativeTracking.windowChange, NuqatiNativeTrackingService.speedWindow):

* the change is measured over a **window of about two seconds**: from the newest point that is at least 1.8 s old, at most 4.5 s back;
* with two or more steps inside the window, a change that is really **one jump** is refused (one step carries more than four
  fifths of it, or a step goes the other way);
* the faster end of the window is at **15 km/h or more**, and both ends are good fixes (20 m).

Pure functions only (no database), so they are tested without one (backend/test_harsh_events.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

WINDOW_MIN_S = 1.8          # the window starts at the newest point at least this old ...
WINDOW_MAX_S = 4.5          # ... and is refused when that point is further back than this
ONE_JUMP_SHARE = 0.8        # a step that carries more than this share of the change makes it a jump
AGAINST_SLACK_M_S = 0.5     # a step against the change smaller than this is noise, not a reversal
AGAINST_SLACK_DEG = 3.0
GOOD_ACCURACY_M = 20.0      # both ends of a speed window
MIN_SPEED_KMH = 15.0        # the faster end of a speed window
PHONE_EVENT_REACH_S = 2.0   # a phone's event is compared with windows that end within this of its time
PHONE_EVENT_TOLERANCE = 0.8 # ... and stands when the server measures at least this share of the limit (the phone sees every fix, the server every second one)
REPEAT_S = 15.0             # one harsh incident per group (harsh and severe together) in this time; the phones use the same

CORNER_MIN_RATE_DEG_S = 18.0    # a turn slower than this is a bend, whatever the speed
CORNER_MIN_LEG_M = 15.0         # each of the two legs that give the heading ...
CORNER_LEG_ACCURACY_FACTOR = 2.0  # ... and at least twice the worst accuracy of its points
CORNER_MAX_ACCURACY_M = 25.0
CORNER_STEP_MIN_S, CORNER_STEP_MAX_S = 0.7, 8.0


@dataclass(frozen=True)
class Point:
    at: float            # seconds
    speed_kmh: float
    accuracy_m: float | None = None
    latitude: float = 0.0
    longitude: float = 0.0


def window_change(points, *, angular=False, min_s=WINDOW_MIN_S, max_s=WINDOW_MAX_S):
    """(change, seconds) of the values in `points` (pairs of (seconds, value), oldest first) over the window, or None.

    The value is a speed, or a course in degrees with `angular` (steps are then taken the short way round)."""
    if not points:
        return None
    end_at = points[-1][0]
    base = next((i for i in range(len(points) - 1, -1, -1) if end_at - points[i][0] >= min_s), None)
    if base is None:
        return None
    seconds = end_at - points[base][0]
    if seconds > max_s:
        return None
    steps = []
    for i in range(base + 1, len(points)):
        step = points[i][1] - points[i - 1][1]
        if angular:
            step = (step + 540) % 360 - 180
        steps.append(step)
    total = sum(steps)
    slack = AGAINST_SLACK_DEG if angular else AGAINST_SLACK_M_S
    if len(steps) > 1:
        for step in steps:
            if step * total < 0 and abs(step) > slack:
                return None
            if abs(step) > ONE_JUMP_SHARE * abs(total):
                return None
    return total, seconds


def speed_change_ms2(points):
    """Acceleration (m/s2, negative when braking) over the window that ends at the last of `points` (Point, oldest first), or None
    when there is no window, an end is a poor fix, the vehicle is crawling, or the change is one jump."""
    points = [p for p in points if p.speed_kmh is not None]
    if len(points) < 2:
        return None
    found = window_change([(p.at, p.speed_kmh / 3.6) for p in points])
    if found is None:
        return None
    change, seconds = found
    end = points[-1]
    base = next(p for p in reversed(points) if end.at - p.at >= WINDOW_MIN_S)
    for p in (base, end):
        if p.accuracy_m is None or p.accuracy_m > GOOD_ACCURACY_M:
            return None
    if max(base.speed_kmh, end.speed_kmh) < MIN_SPEED_KMH:
        return None
    return change / seconds


def phone_event_stands(points, event_at, base_kind, limit_ms2):
    """Does the trip's own GPS record show the braking or acceleration a phone reported at `event_at`?

    `points` are the trip's points around the event (Point, oldest first). Every window that ends within 2 s of the event is tried;
    the event stands when one of them shows at least four fifths of the limit in the event's direction."""
    sign = -1.0 if base_kind == 'harsh_braking' else 1.0
    best = 0.0
    for i, end in enumerate(points):
        if abs(end.at - event_at) > PHONE_EVENT_REACH_S:
            continue
        value = speed_change_ms2(points[:i + 1])
        if value is not None:
            best = max(best, sign * value)
    return best >= PHONE_EVENT_TOLERANCE * limit_ms2, round(best, 2)


def _distance_m(a, b):
    lat1, lat2 = math.radians(a.latitude), math.radians(b.latitude)
    x = math.radians(b.longitude - a.longitude) * math.cos((lat1 + lat2) / 2)
    return math.hypot(x, lat2 - lat1) * 6371000.0


def _heading_deg(a, b):
    lat1, lat2 = math.radians(a.latitude), math.radians(b.latitude)
    delta = math.radians(b.longitude - a.longitude)
    y = math.sin(delta) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(delta)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def corner_ms2(before, middle, here, min_speed_kmh):
    """Lateral acceleration (m/s2) of the turn made over three points, or None when it cannot be judged or is not a turn.

    The heading comes from positions, so each leg must be long enough to carry one: 15 m and twice the worst accuracy. The turn is
    spread over the middle of the two steps (as the Android recorder does) and must be 18 degrees a second or more."""
    for p in (before, middle, here):
        if p.accuracy_m is None or p.accuracy_m > CORNER_MAX_ACCURACY_M:
            return None
    if here.speed_kmh < min_speed_kmh or middle.speed_kmh < min_speed_kmh * 0.7:
        return None
    first_s, second_s = middle.at - before.at, here.at - middle.at
    if not (CORNER_STEP_MIN_S <= first_s <= CORNER_STEP_MAX_S and CORNER_STEP_MIN_S <= second_s <= CORNER_STEP_MAX_S):
        return None
    needed = max(CORNER_MIN_LEG_M, CORNER_LEG_ACCURACY_FACTOR * max(before.accuracy_m, middle.accuracy_m, here.accuracy_m))
    if _distance_m(before, middle) < needed or _distance_m(middle, here) < needed:
        return None
    change = abs((_heading_deg(middle, here) - _heading_deg(before, middle) + 540) % 360 - 180)
    rate = change / ((first_s + second_s) / 2)
    if rate < CORNER_MIN_RATE_DEG_S:
        return None
    return (here.speed_kmh / 3.6) * math.radians(rate)
