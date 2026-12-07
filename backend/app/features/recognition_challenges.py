"""Driver challenges with a live leaderboard, badges, and the cleanest vehicle of the month.

The rules are in app/recognition_challenges_logic.py. A manager sets a challenge, watches the leaderboard, and closes it after
its last day, which freezes the result. Drivers see the top three, their own place and their badges (the driver's side, at the
end). The monthly award (features/recognition.py) is unchanged.
"""
import time
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import recognition_challenges_logic as rules
from .. import recognition_logic as month_rules
from ..announcement_logic import Audience, MessageError, clean_text
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import Driver, DrivingEvent, Trip, User
from ..passenger_trips import REAL_TRIP
from ..rate_limits import limit
from .announcements import MANAGER_ROLES, create_announcement
from .fleet_settings import speed_limits_for_trips
from .scoring import calculate_safety_score, flexible_rag_policy, score_policy
from .shared import own_driver

RIYADH = timezone(timedelta(hours=3))
CACHE_SECONDS = 120
_boards: dict = {}   # challenge id -> (time, score model, entries): the driver's side reads this, so many phones cost one computation

CHALLENGE_SQL = text("""SELECT id, company_id, name, rule, starts_on, ends_on, reward, min_distance_km, score_model, created_at, cancelled_at, closed_at
                          FROM recognition_challenges WHERE id = :i""")
LIST_SQL = text("""SELECT id, company_id, name, rule, starts_on, ends_on, reward, min_distance_km, score_model, created_at, cancelled_at, closed_at
                     FROM recognition_challenges WHERE company_id = :c ORDER BY ends_on DESC, id DESC LIMIT 60""")
DRIVER_LIST_SQL = text("""SELECT id, company_id, name, rule, starts_on, ends_on, reward, min_distance_km, score_model, created_at, cancelled_at, closed_at
                            FROM recognition_challenges
                           WHERE company_id = :c AND cancelled_at IS NULL AND starts_on <= :today AND ends_on >= :since
                           ORDER BY ends_on DESC, id DESC LIMIT 6""")
OPEN_COUNT_SQL = text("SELECT count(*) FROM recognition_challenges WHERE company_id = :c AND cancelled_at IS NULL AND closed_at IS NULL")
INSERT_SQL = text("""INSERT INTO recognition_challenges (company_id, name, rule, starts_on, ends_on, reward, min_distance_km, created_by)
                     VALUES (:c, :n, :r, :s, :e, :w, :k, :u) RETURNING id""")
CANCEL_SQL = text("UPDATE recognition_challenges SET cancelled_at = now() WHERE id = :i")
CLOSE_SQL = text("UPDATE recognition_challenges SET closed_at = now(), score_model = :m WHERE id = :i")
RESULT_INSERT_SQL = text("""INSERT INTO recognition_challenge_results (challenge_id, company_id, driver_id, rank, value, distance_km, reason)
                            VALUES (:i, :c, :d, :r, :v, :k, :why)""")
RESULTS_SQL = text("""SELECT r.driver_id, d.full_name AS name, r.rank, r.value, r.distance_km, r.reason
                        FROM recognition_challenge_results r JOIN drivers d ON d.id = r.driver_id
                       WHERE r.challenge_id = :i ORDER BY r.rank NULLS LAST, d.full_name""")
CLEAN_DAYS_SQL = text("SELECT driver_id, count(*) AS days FROM vehicle_cleaning WHERE company_id = :c AND day >= :a AND day <= :b GROUP BY driver_id")
HIDDEN_SQL = text("""SELECT p.driver_id FROM driver_recognition_prefs p JOIN drivers d ON d.id = p.driver_id
                      WHERE d.company_id = :c AND p.hide_name""")
MEDALS_SQL = text("SELECT kind, rank, count(*) AS n FROM recognition_awards WHERE driver_id = :d AND revoked_at IS NULL GROUP BY kind, rank")
WINS_SQL = text("""SELECT count(*) FROM recognition_challenge_results r JOIN recognition_challenges c ON c.id = r.challenge_id
                    WHERE r.driver_id = :d AND r.rank = 1 AND c.closed_at IS NOT NULL AND c.cancelled_at IS NULL""")
OWN_CLEAN_SQL = text("SELECT count(*) FROM vehicle_cleaning WHERE driver_id = :d AND day > :since")


def _company(user: User, company_id: int | None) -> int:
    allow(user, *MANAGER_ROLES)
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'company_id is required')
    scope(user, cid)
    return cid


def _today() -> date:
    return datetime.now(RIYADH).date()


def _challenge(db: Session, challenge_id: int, cid: int):
    row = db.execute(CHALLENGE_SQL, {'i': challenge_id}).mappings().first()
    if row is None or row['company_id'] != cid:
        raise HTTPException(404, 'Challenge not found')
    return row


def _json(row, today: date) -> dict:
    return {'id': row['id'], 'name': row['name'], 'rule': row['rule'], 'starts_on': row['starts_on'], 'ends_on': row['ends_on'],
            'reward': row['reward'], 'min_distance_km': float(row['min_distance_km']),
            'state': rules.state(row['starts_on'], row['ends_on'], row['cancelled_at'] is not None, row['closed_at'] is not None, today),
            'days_left': max(0, (row['ends_on'] - today).days + 1) if today <= row['ends_on'] else 0}


def _figures(db: Session, cid: int, rule: str, first: date, last: date):
    """(score model, one row per driver that drove or cleaned in the days): driver_id, name, value, distance_km."""
    start = datetime(first.year, first.month, first.day, tzinfo=RIYADH)
    end = datetime(last.year, last.month, last.day, tzinfo=RIYADH) + timedelta(days=1)
    names = {d.id: d.full_name for d in db.scalars(select(Driver).where(Driver.company_id == cid, Driver.kind == 'driver', Driver.status == 'active')).all()}
    trips = list(db.scalars(select(Trip).where(Trip.company_id == cid, Trip.status == 'completed', REAL_TRIP, Trip.started_at >= start, Trip.started_at < end)).all())
    by_driver: dict = {}
    for trip in trips:
        by_driver.setdefault(trip.driver_id, []).append(trip)
    clean = {r.driver_id: int(r.days) for r in db.execute(CLEAN_DAYS_SQL, {'c': cid, 'a': first, 'b': last})} if rule == 'cleanest_vehicle' else {}
    events_by_trip: dict = {}
    if rule != 'cleanest_vehicle' and trips:
        trip_ids = {t.id for t in trips}
        for event in db.scalars(select(DrivingEvent).where(DrivingEvent.company_id == cid, DrivingEvent.recorded_at >= start,
                                                           DrivingEvent.recorded_at < end + timedelta(days=2))).all():
            if event.trip_id in trip_ids:
                events_by_trip.setdefault(event.trip_id, []).append(event)
    model = month_rules.HIGHER_IS_BETTER
    policy = flexible = limits = None
    if rule == 'safest_score':
        policy, flexible, limits = score_policy(db, cid), flexible_rag_policy(db, cid), speed_limits_for_trips(db, cid, trips)
    rows = []
    for driver_id, name in names.items():
        own = by_driver.get(driver_id, [])
        if not own and not clean.get(driver_id):
            continue
        km = sum(max(0, t.distance_km or 0) for t in own)
        events = [e for t in own for e in events_by_trip.get(t.id, [])]
        score = None
        if rule == 'safest_score' and own:
            result = calculate_safety_score(events, km, policy, limits, db=db, trips=own, flexible_policy=flexible)
            score, model = result['score'], result.get('score_model') or model
        value = rules.value_for(rule, score=score, speeding=sum(e.event_type in rules.SPEEDING_KINDS for e in events),
                                harsh=sum(e.event_type in rules.HARSH_KINDS for e in events), clean_days=clean.get(driver_id, 0), distance_km=km)
        rows.append({'driver_id': driver_id, 'name': name, 'value': value, 'distance_km': round(km, 2)})
    return model, rows


def _board(db: Session, row, today: date, *, fresh: bool):
    """(score model, entries) of a challenge: the frozen result when it is closed, otherwise the figures as they stand."""
    if row['closed_at'] is not None:
        entries = [{'driver_id': r['driver_id'], 'name': r['name'], 'rank': r['rank'], 'reason': r['reason'],
                    'value': None if r['value'] is None else float(r['value']), 'distance_km': float(r['distance_km'])}
                   for r in db.execute(RESULTS_SQL, {'i': row['id']}).mappings()]
        return row['score_model'] or month_rules.HIGHER_IS_BETTER, entries
    if today < row['starts_on']:
        return month_rules.HIGHER_IS_BETTER, []
    kept = _boards.get(row['id'])
    if not fresh and kept and time.monotonic() - kept[0] < CACHE_SECONDS:
        return kept[1], kept[2]
    model, rows = _figures(db, row['company_id'], row['rule'], row['starts_on'], min(row['ends_on'], today))
    entries = rules.rank(rows, row['rule'], model, float(row['min_distance_km']))
    _boards[row['id']] = (time.monotonic(), model, entries)
    if len(_boards) > 500:
        _boards.pop(next(iter(_boards)))
    return model, entries


def _hidden(db: Session, cid: int) -> set:
    return {r[0] for r in db.execute(HIDDEN_SQL, {'c': cid})}


# ---- manager ----------------------------------------------------------------------------------------------------------------------

class ChallengeIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    rule: Literal['safest_score', 'fewest_speeding', 'fewest_harsh', 'cleanest_vehicle']
    starts_on: date
    ends_on: date
    reward: str = Field(default='', max_length=300)
    min_distance_km: float = Field(default=100, ge=0, le=5000)


class CloseIn(BaseModel):
    announce: bool = False


@app.get('/api/v1/recognition/challenges/list', dependencies=[Depends(limit('report'))])
def challenge_list(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    today = _today()
    return {'company_id': cid, 'today': today, 'rules': list(rules.RULES), 'max_days': rules.MAX_DAYS,
            'challenges': [_json(row, today) for row in db.execute(LIST_SQL, {'c': cid}).mappings()]}


@app.post('/api/v1/recognition/challenges/create', status_code=201)
def challenge_create(payload: ChallengeIn, request: Request, company_id: int | None = None, db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    cid = _company(user, company_id)
    today = _today()
    try:
        name = clean_text(payload.name, name='Name', max_len=120, multiline=False)
        reward = clean_text(payload.reward, name='Reward', max_len=300, multiline=False) if payload.reward.strip() else ''
    except MessageError as exc:
        raise HTTPException(422, str(exc))
    wrong = rules.problem(name, payload.rule, payload.starts_on, payload.ends_on, reward, payload.min_distance_km, today)
    if wrong:
        raise HTTPException(422, wrong)
    if db.execute(OPEN_COUNT_SQL, {'c': cid}).scalar_one() >= rules.MAX_OPEN:
        raise HTTPException(409, f'At most {rules.MAX_OPEN} challenges can be open at once: close or cancel one first')
    new_id = db.execute(INSERT_SQL, {'c': cid, 'n': name, 'r': payload.rule, 's': payload.starts_on, 'e': payload.ends_on, 'w': reward,
                                     'k': payload.min_distance_km, 'u': user.id}).scalar_one()
    audit(db, 'recognition.challenge_create', actor=user, target_type='recognition_challenge', target_id=new_id, company_id=cid, request=request,
          detail={'rule': payload.rule, 'starts_on': payload.starts_on.isoformat(), 'ends_on': payload.ends_on.isoformat()})
    db.commit()
    return _json(_challenge(db, new_id, cid), today)


@app.get('/api/v1/recognition/challenges/{challenge_id}/board', dependencies=[Depends(limit('report'))])
def challenge_board(challenge_id: int, company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The whole leaderboard with names, for managers."""
    cid = _company(user, company_id)
    today = _today()
    row = _challenge(db, challenge_id, cid)
    model, entries = _board(db, row, today, fresh=True)
    return {**_json(row, today), 'score_model': model, 'lower_is_better': rules.lower_is_better(row['rule'], model), 'entries': entries,
            'can_close': rules.state(row['starts_on'], row['ends_on'], row['cancelled_at'] is not None, row['closed_at'] is not None, today) == 'ended'}


@app.post('/api/v1/recognition/challenges/{challenge_id}/cancel')
def challenge_cancel(challenge_id: int, request: Request, company_id: int | None = None, db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    cid = _company(user, company_id)
    row = _challenge(db, challenge_id, cid)
    if row['closed_at'] is not None or row['cancelled_at'] is not None:
        raise HTTPException(409, 'This challenge is already closed or cancelled')
    db.execute(CANCEL_SQL, {'i': challenge_id})
    audit(db, 'recognition.challenge_cancel', actor=user, target_type='recognition_challenge', target_id=challenge_id, company_id=cid, request=request)
    db.commit()
    _boards.pop(challenge_id, None)
    return _json(_challenge(db, challenge_id, cid), _today())


@app.post('/api/v1/recognition/challenges/{challenge_id}/close', dependencies=[Depends(limit('announce'))])
def challenge_close(challenge_id: int, payload: CloseIn, request: Request, company_id: int | None = None, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    """Freezes the result after the last day. With `announce`, every driver gets a message; a winner who hid his name is not named."""
    cid = _company(user, company_id)
    today = _today()
    row = _challenge(db, challenge_id, cid)
    if rules.state(row['starts_on'], row['ends_on'], row['cancelled_at'] is not None, row['closed_at'] is not None, today) != 'ended':
        raise HTTPException(409, 'A challenge is closed after its last day, once')
    model, entries = _board(db, row, today, fresh=True)
    for entry in entries:
        db.execute(RESULT_INSERT_SQL, {'i': challenge_id, 'c': cid, 'd': entry['driver_id'], 'r': entry['rank'], 'v': entry['value'],
                                       'k': entry['distance_km'], 'why': entry['reason']})
    db.execute(CLOSE_SQL, {'i': challenge_id, 'm': model})
    winners = [entry for entry in entries if entry['rank'] == 1]
    audit(db, 'recognition.challenge_close', actor=user, target_type='recognition_challenge', target_id=challenge_id, company_id=cid, request=request,
          detail={'ranked': sum(1 for entry in entries if entry['rank'] is not None), 'winners': len(winners), 'announce': payload.announce})
    db.commit()
    _boards.pop(challenge_id, None)
    recipients = 0
    if payload.announce:
        hidden = _hidden(db, cid)
        named = [] if any(w['driver_id'] in hidden for w in winners) else [w['name'] for w in winners]
        title, body = rules.closing_message(row['name'], row['reward'], named)
        try:
            recipients = create_announcement(db, company_id=cid, sender=user, category='recognition', title=title, body=body,
                                             audience=Audience('all'), request=request)['recipients']
        except HTTPException:
            recipients = 0   # no driver can receive messages yet: the challenge is closed all the same
    return {**_json(_challenge(db, challenge_id, cid), today), 'winners': len(winners), 'recipients': recipients}


def _clean_rows(db: Session, cid: int, year: int, month: int) -> list:
    first = date(year, month, 1)
    last = (date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)) - timedelta(days=1)
    days = {r.driver_id: int(r.days) for r in db.execute(CLEAN_DAYS_SQL, {'c': cid, 'a': first, 'b': last})}
    names = {d.id: d.full_name for d in db.scalars(select(Driver).where(Driver.company_id == cid, Driver.id.in_(days or {0}))).all()}
    return rules.clean_award([{'driver_id': driver_id, 'name': names[driver_id], 'days': count} for driver_id, count in days.items() if driver_id in names])


@app.get('/api/v1/recognition/challenges/clean-award', dependencies=[Depends(limit('report'))])
def clean_award(month: str, company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The cleanest vehicle of a month: the drivers with the most days with a cleaning photo (at least 8). No certificate."""
    cid = _company(user, company_id)
    try:
        year, mon = month_rules.parse_month(month)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {'month': month_rules.month_label(year, mon), 'min_days': rules.CLEAN_AWARD_MIN_DAYS, 'winners': _clean_rows(db, cid, year, mon)}


# ---- the driver's side ----------------------------------------------------------------------------------------------------------

@app.get('/api/v1/mobile/recognition-progress', dependencies=[Depends(limit('report'))])
def mobile_recognition_progress(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A driver's badges, his place in the company's challenges (the top three and himself, never the whole list), and last
    month's cleanest vehicle."""
    driver = own_driver(db, user)
    today = _today()
    hidden = _hidden(db, driver.company_id)
    challenges = []
    for row in db.execute(DRIVER_LIST_SQL, {'c': driver.company_id, 'today': today, 'since': today - timedelta(days=30)}).mappings():
        model, entries = _board(db, row, today, fresh=False)
        item = _json(row, today)
        item.pop('min_distance_km')
        challenges.append({**item, 'min_distance_km': float(row['min_distance_km']), 'lower_is_better': rules.lower_is_better(row['rule'], model),
                           **rules.driver_view(entries, driver.id, hidden)})
    medals = {'gold': 0, 'silver': 0, 'bronze': 0, 'most_improved': 0}
    for r in db.execute(MEDALS_SQL, {'d': driver.id}).mappings():
        key = 'most_improved' if r['kind'] == 'most_improved' else month_rules.medal(r['rank'])
        if key:
            medals[key] += int(r['n'])
    last_event = db.scalar(select(func.max(DrivingEvent.recorded_at)).where(DrivingEvent.driver_id == driver.id, DrivingEvent.event_type.in_(rules.BEHAVIOUR_KINDS)))
    since = [Trip.started_at > last_event] if last_event is not None else []
    safe_km = float(db.scalar(select(func.coalesce(func.sum(Trip.distance_km), 0)).where(Trip.driver_id == driver.id, Trip.status == 'completed', REAL_TRIP, *since)) or 0)
    clean_days = int(db.execute(OWN_CLEAN_SQL, {'d': driver.id, 'since': today - timedelta(days=rules.CLEAN_BADGE_DAYS[1])}).scalar_one())
    wins = int(db.execute(WINS_SQL, {'d': driver.id}).scalar_one())
    year, mon = month_rules.previous_month(today.year, today.month)
    clean = [{'rank': w['rank'], 'days': w['days'], 'is_me': w['driver_id'] == driver.id,
              'name': None if w['driver_id'] in hidden and w['driver_id'] != driver.id else w['name']} for w in _clean_rows(db, driver.company_id, year, mon)]
    level, ahead = rules.safe_km_level(safe_km)
    return {'badges': rules.badges(**medals, challenges_won=wins, safe_km=safe_km, clean_days_30=clean_days),
            'safe_km': round(safe_km, 1), 'safe_km_level': level, 'safe_km_next': ahead, 'clean_days_30': clean_days,
            'challenges': challenges, 'clean_award': {'month': month_rules.month_label(year, mon), 'winners': clean}}
