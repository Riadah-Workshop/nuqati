"""Monthly driver recognition: review the ranking, publish it, announce the best driver, and what drivers see.

The ranking is computed from the monthly fleet report (the same figures a manager already sees there) by the rules in
recognition_logic.py. A month is reviewed (exclusions need a written reason), published once (the result is frozen with
the rules that were applied) and can then only be revoked per award, with a reason. Certificates carry a random number.

Drivers of the company see the honour roll (top ten) and their own awards. A driver can choose to hide their name from
the other drivers' honour roll; managers always see names. Prizes are the company's own business and are not handled here.
"""
import json
from datetime import date
from typing import Literal

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import recognition_logic as logic
from ..announcement_logic import Audience, MessageError, clean_text
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope, limited, tenant, chosen_company
from ..auth_limits import enforce_auth_limit
from ..db import get_db
from ..models import User
from ..rate_limits import limit
from .announcements import MANAGER_ROLES, create_announcement
from .monthly_reports import _monthly_fleet_data
from .scoring import flexible_rag_policy, score_policy
from .shared import own_driver


def _company(user: User, company_id: int | None) -> int:
    allow(user, *MANAGER_ROLES)
    cid=chosen_company(user,company_id)
    if cid is None:
        raise HTTPException(422, 'company_id is required')
    scope(user, cid)
    return cid


def _month(value: str) -> tuple[int, int]:
    try:
        return logic.parse_month(value)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


def _reason(value: str, name: str = 'Reason') -> str:
    try:
        return clean_text(value, name=name, max_len=300, multiline=False)
    except MessageError as exc:
        raise HTTPException(422, str(exc))


def _first(year: int, month: int) -> date:
    return date(year, month, 1)


# ---- computing a month ------------------------------------------------------------------------------------------------------------

def _candidates(db: Session, cid: int, year: int, month: int):
    data = _monthly_fleet_data(db, cid, year, month)
    model = data['score_model']
    status = {row[0]: row[1] for row in db.execute(text('SELECT id, status FROM drivers WHERE company_id = :c'), {'c': cid})}
    people = []
    for row in data['drivers']:
        score = row['score']
        if score is None:
            penalty = None
        elif model == logic.LOWER_IS_BETTER:
            penalty = float(score)
        else:
            penalty = float(sum((row['score_breakdown'].get('deductions') or {}).values()))
        people.append(logic.Candidate(row['driver_id'], row['driver_name'], model, None if score is None else float(score), penalty,
                                      float(row['distance_km']), int(row['active_days']), int(row['trip_count']),
                                      status.get(row['driver_id']) == 'active'))
    return model, people


def _exclusions(db: Session, cid: int, year: int, month: int) -> dict[int, str]:
    rows = db.execute(text('SELECT driver_id, reason FROM recognition_exclusions WHERE company_id = :c AND month = :m'),
                      {'c': cid, 'm': _first(year, month)}).all()
    return {r[0]: r[1] for r in rows}


def _review(db: Session, cid: int, year: int, month: int) -> dict:
    model, people = _candidates(db, cid, year, month)
    minimum = (flexible_rag_policy(db, cid) if model == logic.LOWER_IS_BETTER else score_policy(db, cid)).get('minimum_distance_km')
    rules = logic.effective_rules(float(minimum) if minimum else None)
    excluded = _exclusions(db, cid, year, month)
    entries = logic.rank_candidates(people, rules, excluded)
    py, pm = logic.previous_month(year, month)
    _, before_people = _candidates(db, cid, py, pm)
    before = logic.rank_candidates(before_people, rules, _exclusions(db, cid, py, pm)) if before_people and \
        {c.model for c in before_people} == {model} else []
    improved = logic.most_improved(entries, before, rules)
    return {'model': model, 'rules': rules, 'excluded': excluded, 'entries': entries, 'improved': improved,
            'fingerprint': logic.fingerprint(entries + before, logic.month_label(year, month))}


def _entry_json(entry: logic.Entry, excluded: dict[int, str]) -> dict:
    return {'driver_id': entry.driver_id, 'name': entry.name, 'rank': entry.rank, 'eligible': entry.eligible,
            'reason': entry.reason, 'exclusion_reason': excluded.get(entry.driver_id), 'score': entry.score,
            'distance_km': entry.distance_km, 'active_days': entry.active_days, 'trip_count': entry.trip_count}


def _period(db: Session, cid: int, year: int, month: int):
    return db.execute(text('SELECT id, score_model, rules, published_at, announced_at FROM recognition_periods '
                           'WHERE company_id = :c AND month = :m'), {'c': cid, 'm': _first(year, month)}).mappings().first()


def _direction(model: str) -> str:
    return 'lower_is_better' if model == logic.LOWER_IS_BETTER else 'higher_is_better'


# ---- manager: review -------------------------------------------------------------------------------------------------------------

@app.get('/api/v1/recognition/preview', dependencies=[Depends(limit('report'))])
def recognition_preview(month: str, company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The ranking of a month as it stands now, with who is eligible, why others are not, and the fingerprint to publish it."""
    cid = _company(user, company_id)
    year, mon = _month(month)
    review = _review(db, cid, year, mon)
    period = _period(db, cid, year, mon)
    return {'company_id': cid, 'month': logic.month_label(year, mon), 'score_model': review['model'],
            'score_direction': _direction(review['model']), 'rules': review['rules'].as_dict(),
            'publishable_from': logic.publishable_from(year, mon, review['rules']).isoformat(),
            'can_publish': logic.can_publish(year, mon, rules=review['rules']) and period is None,
            'published': period is not None, 'fingerprint': review['fingerprint'],
            'entries': [_entry_json(e, review['excluded']) for e in review['entries']],
            'most_improved': [_entry_json(e, review['excluded']) for e in review['improved']]}


class ExcludeIn(BaseModel):
    driver_id: int
    reason: str = Field(max_length=2000)


class IncludeIn(BaseModel):
    driver_id: int


def _open_month(db: Session, cid: int, year: int, month: int):
    if _period(db, cid, year, month) is not None:
        raise HTTPException(409, 'This month is already published. Revoke an award instead.')


@app.post('/api/v1/recognition/{month}/exclude')
def recognition_exclude(month: str, payload: ExcludeIn, request: Request, company_id: int | None = None,
                        db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    year, mon = _month(month)
    reason = _reason(payload.reason)
    _open_month(db, cid, year, mon)
    if db.execute(text('SELECT 1 FROM drivers WHERE id = :d AND company_id = :c'), {'d': payload.driver_id, 'c': cid}).first() is None:
        raise HTTPException(404, 'Driver not found in this company')
    db.execute(text("""INSERT INTO recognition_exclusions (company_id, month, driver_id, reason, excluded_by)
                       VALUES (:c, :m, :d, :r, :u)
                       ON CONFLICT (company_id, month, driver_id) DO UPDATE SET reason = :r, excluded_by = :u, created_at = now()"""),
               {'c': cid, 'm': _first(year, mon), 'd': payload.driver_id, 'r': reason, 'u': user.id})
    audit(db, 'recognition.exclude', actor=user, target_type='recognition_month', target_id=logic.month_label(year, mon),
          company_id=cid, request=request, detail={'driver_id': payload.driver_id})
    db.commit()
    return {'status': 'excluded', 'driver_id': payload.driver_id}


@app.post('/api/v1/recognition/{month}/include')
def recognition_include(month: str, payload: IncludeIn, request: Request, company_id: int | None = None,
                        db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    year, mon = _month(month)
    _open_month(db, cid, year, mon)
    removed = db.execute(text('DELETE FROM recognition_exclusions WHERE company_id = :c AND month = :m AND driver_id = :d'),
                         {'c': cid, 'm': _first(year, mon), 'd': payload.driver_id}).rowcount
    if removed:
        audit(db, 'recognition.include', actor=user, target_type='recognition_month', target_id=logic.month_label(year, mon),
              company_id=cid, request=request, detail={'driver_id': payload.driver_id})
        db.commit()
    return {'status': 'included', 'driver_id': payload.driver_id}


# ---- manager: publish, read, revoke ---------------------------------------------------------------------------------------------

class PublishIn(BaseModel):
    fingerprint: str = Field(max_length=64)


@app.post('/api/v1/recognition/{month}/publish')
def recognition_publish(month: str, payload: PublishIn, request: Request, company_id: int | None = None,
                        db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    year, mon = _month(month)
    review = _review(db, cid, year, mon)
    rules = review['rules']
    if not logic.can_publish(year, mon, rules=rules):
        raise HTTPException(422, f'This month can be published from {logic.publishable_from(year, mon, rules).date().isoformat()}, '
                                 'after late trips have been synced')
    _open_month(db, cid, year, mon)
    if payload.fingerprint != review['fingerprint']:
        raise HTTPException(409, 'The figures changed since you reviewed them. Review the ranking again before publishing.')
    roll = logic.honour_roll(review['entries'], rules)
    if not roll:
        raise HTTPException(422, 'No driver is eligible this month, so there is nothing to publish')
    period_id = db.execute(text("""INSERT INTO recognition_periods (company_id, month, score_model, rules, published_by)
                                   VALUES (:c, :m, :model, :rules, :u)
                                   ON CONFLICT (company_id, month) DO NOTHING RETURNING id"""),
                           {'c': cid, 'm': _first(year, mon), 'model': review['model'], 'rules': json.dumps(rules.as_dict()),
                            'u': user.id}).scalar()
    if period_id is None:
        raise HTTPException(409, 'This month is already published.')
    rows = []
    for entry in roll:
        rows.append((entry, 'rank', entry.rank, logic.new_certificate_number() if logic.has_certificate(entry.rank, rules) else None))
    for entry in review['improved']:
        rows.append((entry, 'most_improved', None, logic.new_certificate_number()))
    db.execute(text("""INSERT INTO recognition_awards (period_id, company_id, driver_id, kind, rank, score, distance_km, active_days,
                                                       trip_count, certificate_no)
                       VALUES (:p, :c, :d, :kind, :rank, :score, :km, :days, :trips, :cert)"""),
               [{'p': period_id, 'c': cid, 'd': e.driver_id, 'kind': kind, 'rank': rank, 'score': e.score, 'km': e.distance_km,
                 'days': e.active_days, 'trips': e.trip_count, 'cert': cert} for e, kind, rank, cert in rows])
    audit(db, 'recognition.publish', actor=user, target_type='recognition_month', target_id=logic.month_label(year, mon),
          company_id=cid, request=request, detail={'ranked': len(roll), 'most_improved': len(review['improved'])})
    db.commit()
    return {'status': 'published', 'period_id': period_id, 'month': logic.month_label(year, mon), 'awards': len(rows)}


def _awards(db: Session, period_id: int, *, visible_only: bool) -> list[dict]:
    rows = db.execute(text("""
        SELECT a.id, a.driver_id, d.full_name AS name, a.kind, a.rank, a.score, a.distance_km, a.active_days, a.trip_count,
               a.certificate_no, a.revoked_at, a.revoke_reason, COALESCE(p.hide_name, false) AS hide_name
          FROM recognition_awards a
          JOIN drivers d ON d.id = a.driver_id
          LEFT JOIN driver_recognition_prefs p ON p.driver_id = a.driver_id
         WHERE a.period_id = :p AND (NOT :visible OR a.revoked_at IS NULL)
         ORDER BY (a.kind = 'most_improved'), a.rank, d.full_name, a.id"""), {'p': period_id, 'visible': visible_only}).mappings().all()
    out = []
    for r in rows:
        item = dict(r)
        item['score'] = float(item['score'])
        item['distance_km'] = float(item['distance_km'])
        item['medal'] = logic.medal(item['rank']) if item['kind'] == 'rank' else None
        out.append(item)
    return out


@app.get('/api/v1/recognition/periods', dependencies=[Depends(limit('report'))])
def recognition_periods(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    rows = db.execute(text("""
        SELECT p.id, to_char(p.month, 'YYYY-MM') AS month, p.score_model, p.published_at, p.announced_at,
               (SELECT string_agg(d.full_name, ', ' ORDER BY d.full_name) FROM recognition_awards a JOIN drivers d ON d.id = a.driver_id
                 WHERE a.period_id = p.id AND a.kind = 'rank' AND a.rank = 1 AND a.revoked_at IS NULL) AS winners
          FROM recognition_periods p WHERE p.company_id = :c ORDER BY p.month DESC LIMIT 36"""), {'c': cid}).mappings().all()
    return {'company_id': cid, 'items': [dict(r) for r in rows]}


@app.get('/api/v1/recognition/{month}')
def recognition_month(month: str, company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    year, mon = _month(month)
    period = _period(db, cid, year, mon)
    if period is None:
        raise HTTPException(404, 'This month has not been published')
    return {'company_id': cid, 'month': logic.month_label(year, mon), 'score_model': period['score_model'],
            'score_direction': _direction(period['score_model']), 'rules': json.loads(period['rules'] or '{}'),
            'published_at': period['published_at'], 'announced_at': period['announced_at'],
            'awards': _awards(db, period['id'], visible_only=False)}


class RevokeIn(BaseModel):
    reason: str = Field(max_length=2000)


@app.post('/api/v1/recognition/awards/{award_id}/revoke')
def recognition_revoke(award_id: int, payload: RevokeIn, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    allow(user, *MANAGER_ROLES)
    row = db.execute(text('SELECT company_id, revoked_at FROM recognition_awards WHERE id = :a'), {'a': award_id}).first()
    if row is None:
        raise HTTPException(404, 'Award not found')
    scope(user, row[0])
    reason = _reason(payload.reason)
    if row[1] is None:
        db.execute(text('UPDATE recognition_awards SET revoked_at = now(), revoked_by = :u, revoke_reason = :r WHERE id = :a'),
                   {'u': user.id, 'r': reason, 'a': award_id})
        audit(db, 'recognition.revoke', actor=user, target_type='recognition_award', target_id=award_id, company_id=row[0],
              request=request)
        db.commit()
    return {'id': award_id, 'status': 'revoked'}


# ---- manager: announce the best driver ---------------------------------------------------------------------------------------

def _winners(db: Session, period_id: int) -> list[dict]:
    return [a for a in _awards(db, period_id, visible_only=True) if a['kind'] == 'rank' and a['rank'] == 1]


def _announcement_names(winners: list[dict]):
    """Names for the message to everybody; None when any winner asked not to be named (then nobody is named)."""
    if not winners or any(w['hide_name'] for w in winners):
        return None
    return [w['name'] for w in winners]


@app.get('/api/v1/recognition/{month}/announce-draft')
def recognition_announce_draft(month: str, company_id: int | None = None, db: Session = Depends(get_db),
                               user: User = Depends(current_user)):
    cid = _company(user, company_id)
    year, mon = _month(month)
    period = _period(db, cid, year, mon)
    if period is None:
        raise HTTPException(404, 'This month has not been published')
    winners = _winners(db, period['id'])
    title, body = logic.default_announcement(year, mon, _announcement_names(winners))
    return {'title': title, 'body': body, 'winners': len(winners), 'names_hidden': any(w['hide_name'] for w in winners)}


class AnnounceIn(BaseModel):
    audience: Literal['all', 'winners'] = 'all'
    title: str | None = Field(default=None, max_length=1000)
    body: str | None = Field(default=None, max_length=40000)


@app.post('/api/v1/recognition/{month}/announce', dependencies=[Depends(limit('announce'))])
def recognition_announce(month: str, payload: AnnounceIn, request: Request, company_id: int | None = None,
                         db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Tells the drivers (or only the winners) who the best driver of the month is. May be sent again whenever wanted."""
    cid = _company(user, company_id)
    year, mon = _month(month)
    period = _period(db, cid, year, mon)
    if period is None:
        raise HTTPException(404, 'This month has not been published')
    winners = _winners(db, period['id'])
    if not winners:
        raise HTTPException(409, 'There is no best driver to announce for this month (the awards were revoked)')
    sent = 0
    if payload.audience == 'winners' and (payload.title is not None or payload.body is not None):
        raise HTTPException(422, 'Each winner gets a personal message; custom text is only for a message to all drivers')
    if payload.audience == 'all':
        title, body = logic.default_announcement(year, mon, _announcement_names(winners))
        if payload.title is not None or payload.body is not None:
            if not (payload.title and payload.body):
                raise HTTPException(422, 'Send both a title and a message, or neither')
            lowered = (payload.title + ' ' + payload.body).casefold()
            if any(w['hide_name'] and w['name'].casefold() in lowered for w in winners):
                raise HTTPException(422, 'A winner asked not to be named, so the text cannot contain their name')
            title, body = payload.title, payload.body
        sent += create_announcement(db, company_id=cid, sender=user, category='recognition', title=title, body=body,
                                    audience=Audience('all'), link_kind='recognition', link_id=period['id'], request=request)['recipients']
        private = [w for w in winners if w['hide_name']]
    else:
        private = winners
    for winner in private:
        title, body = logic.default_announcement(year, mon, [winner['name']])
        create_announcement(db, company_id=cid, sender=user, category='recognition', title=title, body=body,
                            audience=Audience('drivers', driver_ids=(winner['driver_id'],)), link_kind='recognition',
                            link_id=period['id'], request=request)
    db.execute(text('UPDATE recognition_periods SET announced_at = now() WHERE id = :p'), {'p': period['id']})
    audit(db, 'recognition.announce', actor=user, target_type='recognition_month', target_id=logic.month_label(year, mon),
          company_id=cid, request=request, detail={'audience': payload.audience, 'winners': len(winners), 'to_everyone': sent})
    db.commit()
    return {'status': 'announced', 'audience': payload.audience, 'winners': len(winners), 'recipients': sent or len(private)}


# ---- the driver's side --------------------------------------------------------------------------------------------------------

def _roll_for_driver(db: Session, period, me: int) -> dict:
    items = []
    for award in _awards(db, period['id'], visible_only=True):
        mine = award['driver_id'] == me
        items.append({'kind': award['kind'], 'rank': award['rank'], 'medal': award['medal'], 'score': award['score'], 'is_me': mine,
                      'name': None if award['hide_name'] and not mine else award['name'],
                      'name_hidden': bool(award['hide_name']),
                      'certificate_no': award['certificate_no'] if mine else None})
    return {'month': period['month'], 'score_model': period['score_model'], 'score_direction': _direction(period['score_model']),
            'published_at': period['published_at'], 'items': items}


def _published(db: Session, company_id: int, month: str | None = None):
    sql = ("SELECT id, to_char(month, 'YYYY-MM') AS month, score_model, published_at FROM recognition_periods "
           "WHERE company_id = :c AND (CAST(:m AS text) IS NULL OR to_char(month, 'YYYY-MM') = :m) ORDER BY month DESC LIMIT 1")
    return db.execute(text(sql), {'c': company_id, 'm': month}).mappings().first()


@app.get('/api/v1/mobile/recognition/preferences')
def mobile_recognition_preferences(db: Session = Depends(get_db), user: User = Depends(current_user)):
    driver = own_driver(db, user)
    hide = db.execute(text('SELECT hide_name FROM driver_recognition_prefs WHERE driver_id = :d'), {'d': driver.id}).scalar()
    return {'hide_name': bool(hide)}


class PreferencesIn(BaseModel):
    hide_name: bool


@app.put('/api/v1/mobile/recognition/preferences')
def mobile_recognition_set_preferences(payload: PreferencesIn, request: Request, db: Session = Depends(get_db),
                                       user: User = Depends(current_user)):
    driver = own_driver(db, user)
    db.execute(text("""INSERT INTO driver_recognition_prefs (driver_id, hide_name) VALUES (:d, :h)
                       ON CONFLICT (driver_id) DO UPDATE SET hide_name = :h, updated_at = now()"""),
               {'d': driver.id, 'h': payload.hide_name})
    audit(db, 'recognition.name_preference', actor=user, target_type='driver', target_id=driver.id, company_id=driver.company_id,
          request=request, detail={'hide_name': payload.hide_name})
    db.commit()
    return {'hide_name': payload.hide_name}


@app.get('/api/v1/mobile/recognition', dependencies=[Depends(limit('report'))])
def mobile_recognition(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The latest honour roll of the driver's company, the months that have one, and the driver's own awards."""
    driver = own_driver(db, user)
    latest = _published(db, driver.company_id)
    months = [r[0] for r in db.execute(text("SELECT to_char(month, 'YYYY-MM') FROM recognition_periods WHERE company_id = :c "
                                            "ORDER BY month DESC LIMIT 12"), {'c': driver.company_id})]
    mine = db.execute(text("""
        SELECT a.id, to_char(p.month, 'YYYY-MM') AS month, a.kind, a.rank, a.score, a.certificate_no, p.score_model, c.name AS company_name
          FROM recognition_awards a
          JOIN recognition_periods p ON p.id = a.period_id
          JOIN companies c ON c.id = a.company_id
         WHERE a.driver_id = :d AND a.revoked_at IS NULL
         ORDER BY p.month DESC, a.kind"""), {'d': driver.id}).mappings().all()
    awards = []
    for r in mine:
        item = dict(r)
        item['score'] = float(item['score'])
        item['medal'] = logic.medal(item['rank']) if item['kind'] == 'rank' else None
        item['has_certificate'] = bool(item['certificate_no'])
        awards.append(item)
    return {'months': months, 'latest': _roll_for_driver(db, latest, driver.id) if latest else None, 'mine': awards,
            'hide_name': bool(db.execute(text('SELECT hide_name FROM driver_recognition_prefs WHERE driver_id = :d'),
                                         {'d': driver.id}).scalar())}


@app.get('/api/v1/mobile/recognition/{month}', dependencies=[Depends(limit('report'))])
def mobile_recognition_month(month: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    driver = own_driver(db, user)
    year, mon = _month(month)
    period = _published(db, driver.company_id, logic.month_label(year, mon))
    if period is None:
        raise HTTPException(404, 'No honour roll for this month')
    return _roll_for_driver(db, period, driver.id)


# ---- the public check behind the QR code on a printed certificate ------------------------------------------------------------------

def _not_found() -> HTTPException:
    return HTTPException(404, 'Certificate not found', headers={'Cache-Control': 'no-store'})


@app.get('/api/v1/public/certificates/{number}')
def check_certificate(number: str, request: Request, response: Response, db: Session = Depends(get_db)):
    """Public, no sign-in: is there a certificate with this number, and is it still valid?

    Answers only what the printed page already says to whoever holds it: valid or revoked, the award (kind and rank) and the month.
    Never the driver, the company, the score or the reason for a revoke. The number is 12 random characters (about 58 bits), the
    attempts per connection and per number are throttled like a password, and nothing is cached (a revoke must show at once)."""
    clean = logic.normalise_certificate_number(number)
    enforce_auth_limit(db, request, 'certificate-check', clean or number[:40])
    response.headers['Cache-Control'] = 'no-store'
    if clean is None:
        raise _not_found()
    row = db.execute(text("""
        SELECT a.kind, a.rank, a.revoked_at, to_char(p.month, 'YYYY-MM') AS month
          FROM recognition_awards a
          JOIN recognition_periods p ON p.id = a.period_id
         WHERE a.certificate_no = :n"""), {'n': clean}).mappings().first()
    if row is None:
        raise _not_found()
    return {'status': 'revoked' if row['revoked_at'] else 'valid', 'kind': row['kind'], 'rank': row['rank'], 'month': row['month']}
