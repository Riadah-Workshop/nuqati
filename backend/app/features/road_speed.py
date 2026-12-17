"""Speeding judged by the road's own limit: the road data, the results and their review (rules: app/road_speed_logic.py; checking
trips: app/road_speed_check.py).

Road data (a machine, not a person: the monthly workflow .github/workflows/road-speed-data.yml). Each call carries the header
`X-Nuqati-Roads-Token`, equal to the server's NUQATI_ROADS_TOKEN (at least 32 characters; without it these routes answer 404):
* `POST /api/v1/public/road-data/start`              {"pieces": expected count, "built_at", "source"} -> a new version number
* `POST /api/v1/public/road-data/{version}/part`     a gzip of CSV lines (ops/roads/road_data_logic.py), at most 8 MB
* `POST /api/v1/public/road-data/{version}/finish`   switch to the new version when (nearly) every piece arrived; the old one is removed

The company's results:
* `GET  /api/v1/fleet/road-speed?company_id=&days=`         kilometres by where the limit came from, and the findings
* `POST /api/v1/fleet/road-speed/{finding_id}/review`      "correct" or "wrong" (audited)
* `PUT  /api/v1/fleet/road-speed/rules`                    the company's own numbers (company admin; audited)

The driver's app (when the company's setting is 'trial' or 'on'; it warns and counts on the phone either way):
* `GET  /api/v1/mobile/road-speed/cells?cells=y:x,...`     the road pieces round him and the company's numbers
"""
import gzip
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import road_speed_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..auth_limits import enforce_auth_limit
from ..db import get_db
from ..models import User
from ..rate_limits import limit
from ..road_speed_check import ACTIVE_KEY, active_version, company_rules
from .geofence_zones import phase4_settings
from .shared import own_driver

LOADING_KEY = 'road_data:loading'
MAX_PART_BYTES = 8 * 1024 * 1024
MAX_UNPACKED = 80 * 1024 * 1024
MIN_PIECES = 1000
READERS = ('super_admin', 'company_admin', 'fleet_manager', 'representative')
REVIEWERS = ('super_admin', 'company_admin', 'fleet_manager')


def _machine(db: Session, request: Request) -> None:
    """Only the workflow that holds the token; anyone else sees nothing (404) and is slowed down."""
    expected = os.environ.get('NUQATI_ROADS_TOKEN', '')
    given = request.headers.get('x-nuqati-roads-token', '')
    if len(expected) < 32 or not hmac.compare_digest(expected.encode(), given.encode()):
        enforce_auth_limit(db, request, 'road-data', 'upload')
        db.commit()
        raise HTTPException(404, 'Not Found')


def _setting(db: Session, key: str):
    value = db.execute(text('SELECT value FROM app_settings WHERE key = :k'), {'k': key}).scalar()
    try:
        return json.loads(value) if value else None
    except ValueError:
        return None


def _save(db: Session, key: str, value) -> None:
    db.execute(text('INSERT INTO app_settings (key, value) VALUES (:k, :v) ON CONFLICT (key) DO UPDATE SET value = :v'),
               {'k': key, 'v': json.dumps(value)})


class StartIn(BaseModel):
    pieces: int = Field(ge=MIN_PIECES, le=20_000_000)
    built_at: str = Field(default='', max_length=40)
    source: str = Field(default='OpenStreetMap (Geofabrik)', max_length=80)


@app.post('/api/v1/public/road-data/start')
def road_data_start(payload: StartIn, request: Request, db: Session = Depends(get_db)):
    _machine(db, request)
    newest = db.execute(text('SELECT COALESCE(max(version), 0) FROM road_segments')).scalar() or 0
    active = active_version(db)
    version = max(int(newest), active['version'] if active else 0) + 1
    db.execute(text('DELETE FROM road_segments WHERE version >= :v'), {'v': version})
    _save(db, LOADING_KEY, {'version': version, 'expected': payload.pieces, 'received': 0, 'built_at': payload.built_at,
                            'source': payload.source, 'started_at': datetime.now(timezone.utc).isoformat()})
    db.commit()
    return {'version': version}


@app.post('/api/v1/public/road-data/{version}/part')
async def road_data_part(version: int, request: Request, db: Session = Depends(get_db)):
    _machine(db, request)
    loading = _setting(db, LOADING_KEY)
    if not loading or loading.get('version') != version:
        raise HTTPException(409, 'This version is not being loaded')
    body = await request.body()
    if len(body) > MAX_PART_BYTES:
        raise HTTPException(413, 'A part is at most 8 MB')
    try:
        with gzip.GzipFile(fileobj=__import__('io').BytesIO(body)) as packed:
            raw = packed.read(MAX_UNPACKED + 1)
    except (OSError, EOFError):
        raise HTTPException(422, 'A part is a gzip file') from None
    if len(raw) > MAX_UNPACKED:
        raise HTTPException(413, 'A part unpacks to at most 80 MB')
    rows = rules.parse_rows(raw.decode('utf-8', errors='replace'))
    values = []
    for cat, sign, one_way, lat1, lon1, lat2, lon2 in rows:
        cy, cx = rules.cell_of((lat1 + lat2) / 2, (lon1 + lon2) / 2)
        values.append((version, cy, cx, cat, sign, bool(one_way), lat1, lon1, lat2, lon2))
    if values:
        raw_connection = db.connection().connection
        with raw_connection.cursor() as cursor:
            from psycopg2.extras import execute_values
            execute_values(cursor, '''INSERT INTO road_segments (version, cell_y, cell_x, category, sign, one_way, lat1, lon1, lat2, lon2)
                                      VALUES %s''', values, page_size=5000)
    loading['received'] = int(loading.get('received', 0)) + len(values)
    _save(db, LOADING_KEY, loading)
    db.commit()
    return {'version': version, 'received': loading['received'], 'in_this_part': len(values)}


@app.post('/api/v1/public/road-data/{version}/finish')
def road_data_finish(version: int, request: Request, db: Session = Depends(get_db)):
    _machine(db, request)
    loading = _setting(db, LOADING_KEY)
    if not loading or loading.get('version') != version:
        raise HTTPException(409, 'This version is not being loaded')
    stored = db.execute(text('SELECT count(*) FROM road_segments WHERE version = :v'), {'v': version}).scalar() or 0
    if stored < MIN_PIECES or stored < 0.98 * int(loading.get('expected') or 0):
        raise HTTPException(422, f'Only {stored} of {loading.get("expected")} pieces arrived; the old road data stays')
    _save(db, ACTIVE_KEY, {'version': version, 'pieces': stored, 'built_at': loading.get('built_at', ''), 'source': loading.get('source', ''),
                           'loaded_at': datetime.now(timezone.utc).isoformat()})
    db.execute(text('DELETE FROM app_settings WHERE key = :k'), {'k': LOADING_KEY})
    db.execute(text('DELETE FROM road_segments WHERE version <> :v'), {'v': version})
    db.commit()
    return {'version': version, 'pieces': stored, 'active': True}


@app.get('/api/v1/fleet/road-speed')
def fleet_road_speed(company_id: int | None = None, days: int = Query(14, ge=1, le=90), db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    allow(user, *READERS)
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    km = db.execute(text('''SELECT count(*), COALESCE(sum(km_sign), 0), COALESCE(sum(km_road), 0), COALESCE(sum(km_street), 0),
                                   COALESCE(sum(km_unknown), 0), COALESCE(sum(km_residential), 0) FROM road_speed_trips
                            WHERE company_id = :c AND checked_at > :s AND mode <> 'failed' '''), {'c': cid, 's': since}).first()
    rows = db.execute(text('''SELECT f.id, f.trip_id, f.kind, f.started_at, f.seconds, f.peak_kmh, f.limit_kmh, f.source, f.category,
                                     f.latitude, f.longitude, f.phone_flagged, f.mode, f.event_id IS NOT NULL, f.review, d.full_name,
                                     v.plate_number, f.vehicle_class
                              FROM road_speed_findings f JOIN drivers d ON d.id = f.driver_id
                              JOIN trips t ON t.id = f.trip_id LEFT JOIN vehicles v ON v.id = t.vehicle_id
                              WHERE f.company_id = :c AND f.started_at > :s ORDER BY f.started_at DESC LIMIT 500'''),
                      {'c': cid, 's': since}).all()
    findings = [{'id': r[0], 'trip_id': r[1], 'kind': r[2], 'started_at': r[3].isoformat(), 'seconds': r[4], 'peak_kmh': r[5],
                 'limit_kmh': r[6], 'source': r[7], 'category': r[8], 'latitude': r[9], 'longitude': r[10], 'phone_flagged': r[11],
                 'mode': r[12], 'counted': r[13], 'review': r[14], 'driver': r[15], 'plate_number': r[16] or '', 'vehicle_class': r[17]}
                for r in rows]
    reviewed = [f for f in findings if f['review']]
    active = active_version(db)
    return {'company_id': cid, 'days': days, 'mode': phase4_settings(db, cid).get('road_speed', 'off'),
            'road_data': {'loaded': active is not None, 'pieces': active.get('pieces') if active else 0,
                          'built_at': active.get('built_at', '') if active else '', 'loaded_at': active.get('loaded_at', '') if active else ''},
            'trips': km[0], 'km': {'sign': round(km[1], 1), 'road': round(km[2], 1), 'residential': round(km[5], 1), 'street': round(km[3], 1),
                                   'unknown': round(km[4], 1)},
            'findings': findings,
            'reviewed': {'correct': sum(f['review'] == 'correct' for f in reviewed), 'wrong': sum(f['review'] == 'wrong' for f in reviewed)},
            'rules': company_rules(db, cid), 'defaults': rules.DEFAULT_RULES, 'fields': {k: list(v) for k, v in rules.FIELDS.items()}}


class RulesIn(BaseModel):
    company_id: int | None = None
    rules: dict


@app.put('/api/v1/fleet/road-speed/rules')
def put_road_speed_rules(payload: RulesIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The company admin (or the Super Admin) changes the company's numbers. What is not sent keeps its value. Trips already
    checked keep their findings; the next trips use the new numbers."""
    allow(user, 'super_admin', 'company_admin')
    cid = chosen_company(user, payload.company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    why = rules.rules_problem(payload.rules)
    if why:
        raise HTTPException(422, why)
    before = company_rules(db, cid)
    after = rules.clean_rules({**before, **payload.rules})
    _save(db, rules.rules_key(cid), after)
    audit(db, 'road_speed.rules_update', actor=user, target_type='company', target_id=cid, company_id=cid, request=request,
          detail={'changed': rules.rules_changed(before, after)})
    db.commit()
    return {'company_id': cid, 'rules': after}


class ModeIn(BaseModel):
    company_id: int | None = None
    mode: Literal['off', 'trial', 'on']


@app.put('/api/v1/fleet/road-speed/mode')
def put_road_speed_mode(payload: ModeIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Off, Trial or On, set on the Road Speed page itself (December 2026; it was under Configuration, Risk levels). Only this key of
    the company's safety settings changes."""
    allow(user, 'super_admin', 'company_admin')
    cid = chosen_company(user, payload.company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    before = phase4_settings(db, cid).get('road_speed', 'off')
    settings = {**phase4_settings(db, cid), 'road_speed': payload.mode}
    _save(db, f'phase4_settings:{cid}', settings)
    audit(db, 'road_speed.mode_update', actor=user, target_type='company', target_id=cid, company_id=cid, request=request,
          detail={'from': before, 'to': payload.mode})
    db.commit()
    return {'company_id': cid, 'mode': payload.mode}


class ReviewIn(BaseModel):
    review: str = Field(max_length=10)


@app.post('/api/v1/fleet/road-speed/{finding_id}/review')
def review_road_speed(finding_id: int, payload: ReviewIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *REVIEWERS)
    if payload.review not in rules.REVIEWS:
        raise HTTPException(422, 'review must be correct or wrong')
    row = db.execute(text('SELECT company_id FROM road_speed_findings WHERE id = :f'), {'f': finding_id}).first()
    if row is None:
        raise HTTPException(404, 'Finding not found')
    scope(user, row[0])
    db.execute(text('UPDATE road_speed_findings SET review = :r, reviewed_by = :u, reviewed_at = now() WHERE id = :f'),
               {'r': payload.review, 'u': user.id, 'f': finding_id})
    audit(db, 'road_speed.review', actor=user, target_type='road_speed_finding', target_id=finding_id, company_id=row[0], request=request,
          detail={'review': payload.review})
    db.commit()
    return {'id': finding_id, 'review': payload.review}


MAX_CELLS = 9


@app.get('/api/v1/mobile/road-speed/cells', dependencies=[Depends(limit('report'))])
def mobile_road_speed_cells(cells: str = Query('', max_length=200), categories: int = Query(1, ge=1, le=9),
                            db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The road pieces of a few grid cells round the driver, with his company's numbers, so the app shows the road's limit on the
    Driving page and warns him when he is over it, when his company's setting is 'trial' or 'on' (the phone does the sums itself; Trial
    only keeps the stretches out of the score).
    `cells`: up to 9 cells as `y:x` (road_speed_logic.cell_of); the app keeps what it already has and asks only for new cells."""
    driver = own_driver(db, user)
    mode = phase4_settings(db, driver.company_id).get('road_speed', 'off')
    active = active_version(db)
    if mode not in ('trial', 'on') or active is None or driver.kind != 'driver':
        return {'enabled': False}
    return _cells_answer(db, driver, mode, active, _parse_cells(cells.split(','), MAX_CELLS), categories)


def _parse_cells(parts, most: int) -> list:
    wanted = []
    for part in list(parts)[:most]:
        try:
            y, x = (int(v) for v in str(part).split(':'))
        except ValueError:
            continue
        if 1500 <= y <= 3300 and 3300 <= x <= 5700:
            wanted.append((y, x))
    return wanted


def _cells_answer(db: Session, driver, mode: str, active: dict, wanted: list, categories: int = 1) -> dict:
    out = {f'{y}:{x}': [] for y, x in wanted}
    if wanted:
        ys, xs = [w[0] for w in wanted], [w[1] for w in wanted]
        for row in db.execute(text('''SELECT cell_y, cell_x, category, sign, one_way, lat1, lon1, lat2, lon2 FROM road_segments
                                      WHERE version = :v AND cell_y BETWEEN :y0 AND :y1 AND cell_x BETWEEN :x0 AND :x1'''),
                              {'v': active['version'], 'y0': min(ys), 'y1': max(ys), 'x0': min(xs), 'x1': max(xs)}).all():
            key = f'{row[0]}:{row[1]}'
            if key in out:
                out[key].append([rules.for_app(row[2], categories), row[3] or 0, 1 if row[4] else 0, round(row[5], 5), round(row[6], 5), round(row[7], 5), round(row[8], 5)])
    vehicle_class = db.scalar(text('SELECT vehicle_class FROM vehicles WHERE assigned_driver_id = :d AND company_id = :c LIMIT 1'),
                              {'d': driver.id, 'c': driver.company_id}) or 'LV'
    return {'enabled': True, 'mode': mode, 'version': active['version'], 'vehicle_class': vehicle_class, 'rules': company_rules(db, driver.company_id),
            'cell_size': rules.CELL, 'match_m': rules.MATCH_M, 'tie_m': rules.TIE_M, 'near_main_m': rules.NEAR_MAIN_M, 'max_accuracy_m': rules.MAX_ACCURACY_M,
            'cells': out}


@app.get('/api/v1/mobile/road-speed/region', dependencies=[Depends(limit('report'))])
def mobile_road_speed_region(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The cells of the driver's own region (road_speed_logic.region_cells), for the phone to download on Wi-Fi and keep, so the road's
    limit works without internet. The phone asks again when the data version changes or once a week."""
    driver = own_driver(db, user)
    mode = phase4_settings(db, driver.company_id).get('road_speed', 'off')
    active = active_version(db)
    if mode not in ('trial', 'on') or active is None or driver.kind != 'driver':
        return {'enabled': False}
    since = datetime.now(timezone.utc) - timedelta(days=rules.REGION_DAYS)
    driven = {(int(r[0]), int(r[1])): int(r[2]) for r in db.execute(text('''
        SELECT CAST(floor(latitude / :c) AS integer), CAST(floor(longitude / :c) AS integer), count(*) FROM driver_locations
        WHERE driver_id = :d AND company_id = :co AND recorded_at >= :s GROUP BY 1, 2'''),
        {'c': rules.CELL, 'd': driver.id, 'co': driver.company_id, 's': since}).all()}
    cells = rules.region_cells(driven)
    return {'enabled': True, 'version': active['version'], 'batch': rules.REGION_BATCH, 'cells': [f'{y}:{x}' for y, x in cells]}


class RoadCellsIn(BaseModel):
    cells: list[str] = Field(default_factory=list, max_length=rules.REGION_BATCH)
    categories: int = Field(1, ge=1, le=9)   # 2: the app knows between cities and turns (rules.for_app)


@app.post('/api/v1/mobile/road-speed/cells', dependencies=[Depends(limit('report'))])
def mobile_road_speed_cells_batch(data: RoadCellsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Up to 100 cells at once, the same answer as the GET: the offline region's download, on Wi-Fi."""
    driver = own_driver(db, user)
    mode = phase4_settings(db, driver.company_id).get('road_speed', 'off')
    active = active_version(db)
    if mode not in ('trial', 'on') or active is None or driver.kind != 'driver':
        return {'enabled': False}
    return _cells_answer(db, driver, mode, active, _parse_cells(data.cells, rules.REGION_BATCH), data.categories)
