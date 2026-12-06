"""Which trips passed through a place: the arithmetic of `GET /api/v1/fleet/passed-through` (features/history_map.py).

Pure functions, no database (backend/test_area_search.py)."""
from __future__ import annotations

import math

EARTH_M = 6371000.0


def distance_m(lat1, lng1, lat2, lng2):
    """Straight-line distance in metres on a sphere."""
    r = math.pi / 180
    h = math.sin((lat2 - lat1) * r / 2) ** 2 + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin((lng2 - lng1) * r / 2) ** 2
    return 2 * EARTH_M * math.asin(min(1.0, math.sqrt(h)))


def bounding_box(latitude, longitude, radius_m):
    """(south, north, west, east) of the square that holds the circle: what the database filters by before the exact distance."""
    dlat = math.degrees(radius_m / EARTH_M)
    dlng = math.degrees(radius_m / (EARTH_M * max(0.01, math.cos(math.radians(latitude)))))
    return latitude - dlat, latitude + dlat, longitude - dlng, longitude + dlng


def visits(rows, latitude, longitude, radius_m, gap_s=300):
    """`rows`: (trip_id, latitude, longitude, recorded_at, speed_kmh) in time order per trip. One visit per stay of a trip inside the
    circle; a trip that leaves for more than `gap_s` seconds and comes back has two. Each: trip_id, entered_at, left_at, points,
    max_speed_kmh, and the point nearest the centre."""
    found, open_by_trip = [], {}
    for trip_id, lat, lng, at, speed in rows:
        if lat is None or lng is None:
            continue
        away = distance_m(latitude, longitude, lat, lng)
        if away > radius_m:
            continue
        visit = open_by_trip.get(trip_id)
        if visit is None or (at - visit['left_at']).total_seconds() > gap_s:
            visit = {'trip_id': trip_id, 'entered_at': at, 'left_at': at, 'points': 0, 'max_speed_kmh': None,
                     'nearest_m': away, 'latitude': lat, 'longitude': lng}
            open_by_trip[trip_id] = visit
            found.append(visit)
        visit['left_at'] = at
        visit['points'] += 1
        if speed is not None and (visit['max_speed_kmh'] is None or speed > visit['max_speed_kmh']):
            visit['max_speed_kmh'] = speed
        if away < visit['nearest_m']:
            visit['nearest_m'], visit['latitude'], visit['longitude'] = away, lat, lng
    found.sort(key=lambda v: v['entered_at'])
    return found
