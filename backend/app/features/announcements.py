"""Manager announcements to drivers: send to all drivers, to sites or to chosen drivers, and the driver's inbox.

A message is plain text (see announcement_logic.py). The audience is fixed when the message is sent: one row per driver in
`announcement_recipients`. Managers see how many phones fetched and opened it; drivers see only their own messages.
Message bodies are never written to the security audit trail (only the id, category, audience kind and recipient count).
"""
import json
from datetime import datetime

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..announcement_logic import (CATEGORIES, MessageError, audience_json, clean_audience, clean_message, clean_times,
                                  pick_recipients)
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope, limited, tenant, chosen_company
from ..db import get_db
from ..models import User
from ..rate_limits import limit
from .push import notify_drivers
from .shared import own_driver

MANAGER_ROLES = ('super_admin', 'company_admin', 'fleet_manager')


def _company(user: User, company_id: int | None) -> int:
    allow(user, *MANAGER_ROLES)
    cid=chosen_company(user,company_id)
    if cid is None:
        raise HTTPException(422, 'company_id is required')
    scope(user, cid)
    return cid


def reachable_drivers(db: Session, company_id: int):
    """Active drivers of the company that have an app account, so can open a message: (id, site, name)."""
    rows = db.execute(text("""
        SELECT d.id, COALESCE(m.site_name, '') AS site, d.full_name
          FROM drivers d
          JOIN driver_accounts a ON a.driver_id = d.id
          JOIN users u ON u.id = a.user_id AND u.is_active
          LEFT JOIN driver_metadata m ON m.driver_id = d.id
         WHERE d.company_id = :cid AND d.status = 'active'
         ORDER BY d.id"""), {'cid': company_id}).all()
    return [(r[0], r[1], r[2]) for r in rows]


def create_announcement(db: Session, *, company_id: int, sender: User, category: str, title: str, body: str, audience,
                        meeting_at=None, expires_at=None, link_kind: str | None = None, link_id: int | None = None,
                        request: Request | None = None) -> dict:
    """Used by the route below and by other features (the monthly award announcement). Commits."""
    try:
        title, body, category = clean_message(title, body, category)
        meeting_at, expires_at = clean_times(meeting_at, expires_at)
        drivers = reachable_drivers(db, company_id)
        recipients, missing = pick_recipients(audience, [(d, s) for d, s, _ in drivers])
    except MessageError as exc:
        raise HTTPException(422, str(exc))
    if missing:
        raise HTTPException(422, f'{len(missing)} chosen driver(s) cannot receive messages (not an active driver of this company with an app account)')
    if not recipients:
        raise HTTPException(422, 'No driver can receive this message: nobody in the chosen audience is active with an app account')
    announcement_id = db.execute(text("""
        INSERT INTO announcements (company_id, created_by, category, title, body, audience_kind, audience,
                                   meeting_at, expires_at, link_kind, link_id)
        VALUES (:cid, :uid, :category, :title, :body, :kind, :audience, :meeting, :expires, :lk, :li)
        RETURNING id"""), {'cid': company_id, 'uid': sender.id, 'category': category, 'title': title, 'body': body,
                           'kind': audience.kind, 'audience': json.dumps(audience_json(audience), ensure_ascii=False),
                           'meeting': meeting_at, 'expires': expires_at, 'lk': link_kind, 'li': link_id}).scalar_one()
    db.execute(text("INSERT INTO announcement_recipients (announcement_id, driver_id) VALUES (:a, :d)"),
               [{'a': announcement_id, 'd': driver_id} for driver_id in recipients])
    audit(db, 'announcement.send', actor=sender, target_type='announcement', target_id=announcement_id, company_id=company_id,
          request=request, detail={'category': category, 'audience': audience.kind, 'recipients': len(recipients)})
    db.commit()
    notify_drivers(recipients)   # the iPhones of the drivers addressed are told there is a new message; never blocks and never fails the send
    return {'id': announcement_id, 'recipients': len(recipients)}


class AudienceIn(BaseModel):
    kind: str = Field(max_length=10)
    sites: list[str] = Field(default_factory=list, max_length=200)
    driver_ids: list[int] = Field(default_factory=list, max_length=5000)


class AnnouncementIn(BaseModel):
    title: str = Field(max_length=1000)
    body: str = Field(max_length=40000)
    category: str = Field(default='announcement', max_length=20)
    audience: AudienceIn
    meeting_at: datetime | None = None
    expires_at: datetime | None = None
    company_id: int | None = None


@app.get('/api/v1/announcements/audience', dependencies=[Depends(limit('report'))])
def announcement_audience(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Who a message can reach right now: the sites with their driver counts and the drivers, for the sender's pickers."""
    cid = _company(user, company_id)
    drivers = reachable_drivers(db, cid)
    sites: dict[str, int] = {}
    for _, site, _ in drivers:
        sites[site] = sites.get(site, 0) + 1
    without_app = db.execute(text("""
        SELECT count(*) FROM drivers d
         WHERE d.company_id = :cid AND d.status = 'active'
           AND NOT EXISTS (SELECT 1 FROM driver_accounts a WHERE a.driver_id = d.id)"""), {'cid': cid}).scalar_one()
    return {'company_id': cid, 'reachable': len(drivers), 'without_app_account': int(without_app),
            'sites': [{'name': name, 'drivers': count} for name, count in sorted(sites.items()) if name],
            'drivers': [{'id': d, 'name': n, 'site': s} for d, s, n in drivers],
            'categories': list(CATEGORIES)}


@app.post('/api/v1/announcements', dependencies=[Depends(limit('announce'))])
def send_announcement(payload: AnnouncementIn, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(current_user)):
    cid = _company(user, payload.company_id)
    try:
        audience = clean_audience(payload.audience.kind, payload.audience.sites, payload.audience.driver_ids)
    except MessageError as exc:
        raise HTTPException(422, str(exc))
    return create_announcement(db, company_id=cid, sender=user, category=payload.category, title=payload.title,
                               body=payload.body, audience=audience, meeting_at=payload.meeting_at,
                               expires_at=payload.expires_at, request=request)


def _header(row) -> dict:
    data = dict(row)
    try:
        data['audience'] = json.loads(data.get('audience') or '{}')
    except ValueError:
        data['audience'] = {}
    return data


@app.get('/api/v1/announcements', dependencies=[Depends(limit('report'))])
def list_announcements(company_id: int | None = None, limit_rows: int = 30, offset: int = 0,
                       db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    rows = db.execute(text("""
        SELECT a.id, a.category, a.title, a.audience_kind, a.audience, a.meeting_at, a.expires_at, a.link_kind, a.link_id,
               a.retracted_at, a.created_at, u.full_name AS sender,
               COALESCE(c.total, 0) AS recipients, COALESCE(c.delivered, 0) AS delivered, COALESCE(c.opened, 0) AS read_count
          FROM announcements a
          LEFT JOIN users u ON u.id = a.created_by
          LEFT JOIN (SELECT r.announcement_id, count(*) AS total, count(r.delivered_at) AS delivered, count(r.read_at) AS opened
                       FROM announcement_recipients r JOIN announcements x ON x.id = r.announcement_id
                      WHERE x.company_id = :cid GROUP BY r.announcement_id) c ON c.announcement_id = a.id
         WHERE a.company_id = :cid
         ORDER BY a.id DESC LIMIT :n OFFSET :o"""),
        {'cid': cid, 'n': max(1, min(limit_rows, 100)), 'o': max(0, offset)}).mappings().all()
    return {'company_id': cid, 'items': [_header(r) for r in rows]}


@app.get('/api/v1/announcements/{announcement_id}', dependencies=[Depends(limit('report'))])
def announcement_detail(announcement_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, *MANAGER_ROLES)
    head = db.execute(text("""
        SELECT a.id, a.company_id, a.category, a.title, a.body, a.audience_kind, a.audience, a.meeting_at, a.expires_at,
               a.link_kind, a.link_id, a.retracted_at, a.created_at, u.full_name AS sender
          FROM announcements a LEFT JOIN users u ON u.id = a.created_by WHERE a.id = :id"""),
        {'id': announcement_id}).mappings().first()
    if head is None:
        raise HTTPException(404, 'Message not found')
    scope(user, head['company_id'])
    recipients = db.execute(text("""
        SELECT r.driver_id, d.full_name AS name, COALESCE(m.site_name, '') AS site, r.delivered_at, r.read_at
          FROM announcement_recipients r
          JOIN drivers d ON d.id = r.driver_id
          LEFT JOIN driver_metadata m ON m.driver_id = d.id
         WHERE r.announcement_id = :id
         ORDER BY (r.read_at IS NOT NULL), d.full_name"""), {'id': announcement_id}).mappings().all()
    result = _header(head)
    result['recipients'] = [dict(r) for r in recipients]
    return result


@app.post('/api/v1/announcements/{announcement_id}/retract')
def retract_announcement(announcement_id: int, request: Request, db: Session = Depends(get_db),
                         user: User = Depends(current_user)):
    """Hides the message from the drivers' inboxes. The record and its read statistics stay."""
    allow(user, *MANAGER_ROLES)
    row = db.execute(text("SELECT company_id, retracted_at FROM announcements WHERE id = :id"),
                     {'id': announcement_id}).first()
    if row is None:
        raise HTTPException(404, 'Message not found')
    scope(user, row[0])
    if row[1] is None:
        db.execute(text("UPDATE announcements SET retracted_at = now(), retracted_by = :u WHERE id = :id"),
                   {'u': user.id, 'id': announcement_id})
        audit(db, 'announcement.retract', actor=user, target_type='announcement', target_id=announcement_id,
              company_id=row[0], request=request)
        db.commit()
    return {'id': announcement_id, 'status': 'retracted'}


# --- the driver's inbox -------------------------------------------------------------------------------------------------

# A message is visible to a driver while it is addressed to them, not retracted and not expired. The condition is written out in
# both queries below on purpose: no SQL text in this module is assembled from variables (test_security_guards.py).

@app.get('/api/v1/mobile/inbox', dependencies=[Depends(limit('report'))])
def mobile_inbox(after_id: int = 0, limit_rows: int = 50, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The driver's messages, newest first. `after_id` returns only newer ones (what the app asks for when it polls);
    `unread` always counts everything unread. Messages returned here count as delivered to the phone."""
    driver = own_driver(db, user)
    rows = db.execute(text("""
        SELECT a.id, a.category, a.title, a.body, a.meeting_at, a.expires_at, a.link_kind, a.link_id, a.created_at,
               r.read_at, u.full_name AS sender
          FROM announcement_recipients r
          JOIN announcements a ON a.id = r.announcement_id
          LEFT JOIN users u ON u.id = a.created_by
         WHERE r.driver_id = :did AND a.retracted_at IS NULL AND (a.expires_at IS NULL OR a.expires_at > now())
           AND a.id > :after
         ORDER BY a.id DESC LIMIT :n"""),
        {'did': driver.id, 'after': max(0, after_id), 'n': max(1, min(limit_rows, 100))}).mappings().all()
    items = [dict(r) for r in rows]
    if items:
        db.execute(text("""UPDATE announcement_recipients SET delivered_at = now()
                            WHERE driver_id = :did AND delivered_at IS NULL AND announcement_id = ANY(:ids)"""),
                   {'did': driver.id, 'ids': [i['id'] for i in items]})
        db.commit()
    unread = db.execute(text("""SELECT count(*) FROM announcement_recipients r JOIN announcements a ON a.id = r.announcement_id
                                 WHERE r.driver_id = :did AND a.retracted_at IS NULL
                                   AND (a.expires_at IS NULL OR a.expires_at > now()) AND r.read_at IS NULL"""),
                        {'did': driver.id}).scalar_one()
    return {'unread': int(unread), 'items': items}


@app.post('/api/v1/mobile/inbox/read-all')
def mobile_inbox_read_all(db: Session = Depends(get_db), user: User = Depends(current_user)):
    driver = own_driver(db, user)
    db.execute(text("""UPDATE announcement_recipients SET read_at = COALESCE(read_at, now()), delivered_at = COALESCE(delivered_at, now())
                        WHERE driver_id = :did AND read_at IS NULL"""), {'did': driver.id})
    db.commit()
    return {'status': 'ok'}


@app.post('/api/v1/mobile/inbox/{announcement_id}/read')
def mobile_inbox_read(announcement_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    driver = own_driver(db, user)
    done = db.execute(text("""UPDATE announcement_recipients SET read_at = COALESCE(read_at, now()), delivered_at = COALESCE(delivered_at, now())
                               WHERE announcement_id = :a AND driver_id = :did"""), {'a': announcement_id, 'did': driver.id})
    if done.rowcount == 0:
        raise HTTPException(404, 'Message not found')
    db.commit()
    return {'id': announcement_id, 'status': 'read'}
