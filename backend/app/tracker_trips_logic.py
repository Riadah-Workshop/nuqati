"""How a hardware tracker's points become the vehicle's trips (21 December 2026, the owner).

A vehicle with a tracker has its own record, separate from its driver's phone: the trip starts when the ignition wire goes on
and ends when it goes off. This is how the large tracking systems do it: the box in the vehicle is the record of the vehicle,
the phone is the record of the driver.

The rules, in the order they are applied to each point (points are always given oldest first):

* ignition on, no trip open                -> a trip starts at that point
* ignition off, trip open                  -> the trip ends at that point
* nothing for NO_DATA_END_S, trip open     -> the trip ends at the last point received (the tracker lost power or coverage)
* the ignition wire is not connected (the tracker reports ignition off, or nothing, while the vehicle moves): movement stands
  in for the ignition (21 December 2026, the owner). The trip starts when the speed is above MOVING_KMH or the tracker's
  accelerometer reports movement (IO 240), and ends where the vehicle stopped once it has been still for STILL_END_S. Such a
  trip becomes an ignition trip the moment the tracker reports ignition on.
* a trip that ends shorter than MIN_TRIP_M and MIN_TRIP_S is not kept (the key turned and back, a door alarm, a jump start);
  a movement trip is kept only when the vehicle went somewhere (MIN_TRIP_M), so a parked vehicle that is shaken makes none

Distance is the tracker's own odometer (IO 16, metres) when it sends one, because the tracker measures every second and sends
only some of its points; otherwise it is measured between the points, from an anchor, as for the phone (app/trip_distance.py)
but with limits that fit one point every 30 to 300 seconds.

Pure functions only (no database), tested in backend/test_tracker_trips_logic.py. The database side is app/tracker_trips.py.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

NO_DATA_END_S = 1800.0      # an open trip with nothing received for this long ends at its last point
MOVING_KMH = 5.0            # no ignition signal: a speed above this starts a trip
STILL_KMH = 3.0             # no ignition signal: below this the vehicle is standing
STILL_END_S = 300.0         # no ignition signal: standing this long ends the trip, at the moment it stopped
MIN_TRIP_M = 100.0          # a finished trip shorter than this ...
MIN_TRIP_S = 300.0          # ... and briefer than this is not kept
MIN_SATELLITES = 3          # fewer satellites: the position is not used (the tracker sends 0,0 without a fix)
MIN_STEP_M = 15.0           # the smallest stretch counted
NOISE_PROOF_M = 40.0        # a displacement this large counts even with no reported speed
MAX_SPEED_M_S = 70.0        # 252 km/h: a longer stretch for its time is a jump, not driving
MAX_SPEED_KMH = 250.0       # speeds above this are not believed
ODOMETER_MAX_FACTOR = 3.0   # the tracker's odometer is used unless it disagrees wildly with the points ...
ODOMETER_SLACK_M = 5000.0   # ... (more than 3 x the measured distance plus 5 km)


@dataclass(frozen=True)
class Point:
    seconds: float              # capture time, seconds since the epoch (UTC)
    lat: float
    lon: float
    speed_kmh: float
    satellites: int
    ignition: bool | None       # None: the tracker did not send IO 239 in this record
    odometer_m: float | None = None   # IO 16 (total odometer, metres), when the tracker sends it
    movement: bool | None = None      # IO 240 (the tracker's accelerometer says it is moving), when the tracker sends it

    @property
    def has_fix(self) -> bool:
        return (self.satellites >= MIN_SATELLITES and -90 <= self.lat <= 90 and -180 <= self.lon <= 180
                and not (abs(self.lat) < 1e-6 and abs(self.lon) < 1e-6))


@dataclass(frozen=True)
class OpenTrip:
    """A trip that has started and not ended: everything needed to continue it with later points."""
    started_s: float
    last_s: float                       # the newest point taken into the trip
    by: str                             # 'ignition' or 'movement'
    measured_m: float = 0.0             # between the points
    max_speed_kmh: float = 0.0
    anchor: tuple[float, float, float] | None = None    # lat, lon, seconds of the last point counted
    start_pos: tuple[float, float] | None = None
    end_pos: tuple[float, float] | None = None          # the last position with a fix
    odometer_start_m: float | None = None
    odometer_last_m: float | None = None
    still_since_s: float | None = None                  # movement trips: since when the vehicle is standing

    @property
    def distance_m(self) -> float:
        return trip_distance_m(self.measured_m, self.odometer_start_m, self.odometer_last_m)


@dataclass(frozen=True)
class ClosedTrip:
    started_s: float
    ended_s: float
    by: str
    end_reason: str                     # 'ignition_off', 'no_data' or 'stopped'
    distance_m: float
    max_speed_kmh: float
    start_pos: tuple[float, float] | None
    end_pos: tuple[float, float] | None

    @property
    def kept(self) -> bool:
        if self.by == 'movement':
            return self.distance_m >= MIN_TRIP_M
        return self.distance_m >= MIN_TRIP_M or self.ended_s - self.started_s >= MIN_TRIP_S


def metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a1, a2 = math.radians(lat1), math.radians(lat2)
    da, dl = a2 - a1, math.radians(lon2 - lon1)
    h = math.sin(da / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin(dl / 2) ** 2
    return 6371000 * 2 * math.asin(min(1.0, math.sqrt(max(0.0, h))))


def trip_distance_m(measured_m: float, odometer_start_m: float | None, odometer_last_m: float | None) -> float:
    """The tracker's odometer when it has one that makes sense, otherwise the distance measured between the points."""
    if odometer_start_m is not None and odometer_last_m is not None:
        by_odometer = odometer_last_m - odometer_start_m
        if 0 <= by_odometer <= measured_m * ODOMETER_MAX_FACTOR + ODOMETER_SLACK_M:
            return by_odometer
    return measured_m


def _start(p: Point, by: str) -> OpenTrip:
    pos = (p.lat, p.lon) if p.has_fix else None
    return OpenTrip(started_s=p.seconds, last_s=p.seconds, by=by,
                    max_speed_kmh=_speed(p), anchor=(p.lat, p.lon, p.seconds) if pos else None,
                    start_pos=pos, end_pos=pos, odometer_start_m=p.odometer_m, odometer_last_m=p.odometer_m)


def _speed(p: Point) -> float:
    return p.speed_kmh if p.has_fix and 0 <= p.speed_kmh <= MAX_SPEED_KMH else 0.0


def _take(trip: OpenTrip, p: Point) -> OpenTrip:
    """The trip with one more point: distance, top speed, last position."""
    measured, anchor, start_pos, end_pos = trip.measured_m, trip.anchor, trip.start_pos, trip.end_pos
    if p.has_fix:
        end_pos = (p.lat, p.lon)
        if start_pos is None:
            start_pos = end_pos
        if anchor is None:
            anchor = (p.lat, p.lon, p.seconds)
        else:
            elapsed = p.seconds - anchor[2]
            m = metres(anchor[0], anchor[1], p.lat, p.lon)
            if elapsed > 0 and m >= MIN_STEP_M:
                if m > MAX_SPEED_M_S * elapsed:
                    anchor = (p.lat, p.lon, p.seconds)              # a jump: count nothing, go on from here
                elif m >= NOISE_PROOF_M or p.speed_kmh >= STILL_KMH:
                    measured += m
                    anchor = (p.lat, p.lon, p.seconds)
    return replace(trip, last_s=p.seconds, measured_m=measured, anchor=anchor, start_pos=start_pos, end_pos=end_pos,
                   max_speed_kmh=max(trip.max_speed_kmh, _speed(p)),
                   odometer_start_m=trip.odometer_start_m if trip.odometer_start_m is not None else p.odometer_m,
                   odometer_last_m=p.odometer_m if p.odometer_m is not None else trip.odometer_last_m)


def _close(trip: OpenTrip, ended_s: float, reason: str) -> ClosedTrip:
    return ClosedTrip(started_s=trip.started_s, ended_s=max(trip.started_s, ended_s), by=trip.by, end_reason=reason,
                      distance_m=trip.distance_m, max_speed_kmh=trip.max_speed_kmh, start_pos=trip.start_pos, end_pos=trip.end_pos)


def close_for_silence(trip: OpenTrip) -> ClosedTrip:
    """The tracker went quiet: the trip ends at its last point (a still vehicle on a movement trip: where it stopped)."""
    return _close(trip, trip.still_since_s if trip.still_since_s is not None else trip.last_s, 'no_data')


def is_silent(trip: OpenTrip, now_s: float) -> bool:
    return now_s - trip.last_s > NO_DATA_END_S


def advance(trip: OpenTrip | None, points: list[Point]) -> tuple[list[ClosedTrip], OpenTrip | None]:
    """Apply points (oldest first) to the open trip, if any. Returns the trips that ended and the trip still open.

    A point that is not newer than the open trip's last point is ignored: the caller rebuilds when old points arrive late.
    """
    closed: list[ClosedTrip] = []
    for p in points:
        if trip is not None and p.seconds <= trip.last_s:
            continue
        if trip is not None and p.seconds - trip.last_s > NO_DATA_END_S:
            closed.append(close_for_silence(trip))
            trip = None
        if p.ignition is True:
            if trip is None:
                trip = _start(p, 'ignition')
            else:
                # a movement trip continues as an ignition trip once the tracker reports ignition
                trip = replace(_take(trip, p), by='ignition', still_since_s=None)
        elif p.ignition is False and trip is not None and trip.by == 'ignition':
            trip = _take(trip, p)
            closed.append(_close(trip, p.seconds, 'ignition_off'))
            trip = None
        else:
            # ignition off or not reported, and no trip the ignition started: the wire may not be connected, so movement decides
            moving = (p.has_fix and p.speed_kmh > MOVING_KMH) or p.movement is True
            standing = not moving and (not p.has_fix or p.speed_kmh < STILL_KMH)
            if trip is None:
                if moving:
                    trip = _start(p, 'movement')
            elif trip.by == 'ignition':
                trip = _take(trip, p)
            else:
                trip = _take(trip, p)
                if not standing:
                    trip = replace(trip, still_since_s=None)
                else:
                    since = trip.still_since_s if trip.still_since_s is not None else p.seconds
                    trip = replace(trip, still_since_s=since)
                    if p.seconds - since >= STILL_END_S:
                        closed.append(_close(trip, since, 'stopped'))
                        trip = None
    return closed, trip
