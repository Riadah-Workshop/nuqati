"""How the server turns a trip's GPS samples into kilometres (the number that is added to the vehicle's odometer).

The old rule compared each sample with the one before it and counted the step only when it was 5 m or more. At one sample a
second (iPhone) that is about 18 km/h, at one every two seconds (Android) about 9 km/h: slow traffic counted almost nothing, and
the same drive gave different kilometres on the two phones.

This rule measures from an *anchor*: the last point that was counted. A sample far enough from the anchor counts the whole
stretch since it and becomes the new anchor; a sample too close leaves the anchor where it is, so slow movement adds up until it
is far enough, whatever the sampling rate. Parked GPS jitter does not: a step needs the phone to report movement, or a
displacement that GPS noise cannot produce.

Pure functions only (no database), so they are tested without one (backend/test_trip_distance.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

GOOD_ACCURACY_M = 30.0      # samples worse than this never count and never become the anchor
MIN_STEP_M = 8.0            # the smallest stretch counted
ACCURACY_FACTOR = 1.5       # ... raised to 1.5 x the worse accuracy of the two points
MAX_STEP_FLOOR_M = 25.0     # ... but never above this, so a poor fix cannot freeze the count
MOVING_KMH = 3.0            # the phone reports at least this speed: it is moving
MIN_AVERAGE_M_S = 0.5       # ... and the stretch since the anchor was covered at 1.8 km/h or more on average (slow drift is not)
NOISE_PROOF_M = 40.0        # a displacement this large counts even with no reported speed
MAX_STEP_M = 1000.0         # longer stretches are gaps or jumps: not counted, the anchor moves on
MAX_SPEED_M_S = 80.0        # no road vehicle covers more than this


@dataclass(frozen=True)
class Point:
    lat: float
    lon: float
    accuracy_m: float
    speed_kmh: float
    seconds: float          # capture time, seconds on any common clock


def metres(a: Point, b: Point) -> float:
    a1, a2 = math.radians(a.lat), math.radians(b.lat)
    da, dl = a2 - a1, math.radians(b.lon - a.lon)
    h = math.sin(da / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin(dl / 2) ** 2
    return 6371000 * 2 * math.asin(min(1.0, math.sqrt(max(0.0, h))))


@dataclass(frozen=True)
class Step:
    counted_m: float        # metres to add to the trip
    new_anchor: bool        # the sample becomes the anchor


def step(anchor: Point | None, point: Point) -> Step:
    """What one new sample does, given the trip's anchor (None: the trip has no good point yet)."""
    if point.accuracy_m > GOOD_ACCURACY_M:
        return Step(0.0, False)
    if anchor is None:
        return Step(0.0, True)
    elapsed = point.seconds - anchor.seconds
    if elapsed <= 0:
        return Step(0.0, False)
    m = metres(anchor, point)
    floor = min(MAX_STEP_FLOOR_M, max(MIN_STEP_M, ACCURACY_FACTOR * max(anchor.accuracy_m, point.accuracy_m)))
    if m < floor:
        return Step(0.0, False)                      # too close yet: keep the anchor, let the stretch grow
    if m > min(MAX_SPEED_M_S * elapsed, MAX_STEP_M) or m / elapsed > max(12.0, point.speed_kmh / 3.6 + 8.0):
        return Step(0.0, True)                       # a jump, a spike or a gap: count nothing, start again from here
    if m < NOISE_PROOF_M and (point.speed_kmh < MOVING_KMH or m / elapsed < MIN_AVERAGE_M_S):
        return Step(0.0, False)                      # standing still: GPS drift, not driving
    return Step(m, True)


def distance_m(points: list[Point]) -> float:
    """The whole trip at once (used by tests and simulations; the server applies `step` one sample at a time)."""
    anchor, total = None, 0.0
    for p in points:
        s = step(anchor, p)
        total += s.counted_m
        if s.new_anchor:
            anchor = p
    return total
