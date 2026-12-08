"""Errors the two apps report, and support's list of them (rules: app/app_errors_logic.py).

The phone sends what went wrong and where in the code, already cleaned; the server cleans it again and keeps one line per error
and account. The person sees a polite message with a reference; support (a Super Admin) finds the report by it on the Mobile
Diagnostics page and marks it resolved.
"""
from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import app_errors_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user
from ..db import get_db
from ..models import User
from ..rate_limits import limit

PRUNE_SQL = text("DELETE FROM app_error_reports WHERE last_seen < now() - make_interval(days => :days)")
FIND_SQL = text("""SELECT id, reference FROM app_error_reports
                    WHERE fingerprint = :f AND user_id = :u AND app_version = :v AND resolved_at IS NULL ORDER BY id DESC LIMIT 1""")
BUMP_SQL = text("UPDATE app_error_reports SET occurrences = occurrences + :n, last_seen = now() WHERE id = :i")
INSERT_SQL = text("""INSERT INTO app_error_reports (account_company, user_id, app, platform, app_version, os_version, kind, message, stack, screen,
                                                    reference, fingerprint, occurrences)
                     VALUES (:c, :u, :app, :platform, :app_version, :os_version, :kind, :message, :stack, :screen, :reference, :fingerprint, :count)""")
LIST_SQL = text("""
    SELECT r.id, r.app, r.platform, r.app_version, r.os_version, r.kind, r.message, r.stack, r.screen, r.reference, r.occurrences,
           r.first_seen, r.last_seen, r.resolved_at, r.resolution_note, u.full_name AS user_name, u.role AS user_role, c.name AS company_name
      FROM app_error_reports r
      LEFT JOIN users u ON u.id = r.user_id
      LEFT JOIN companies c ON c.id = r.account_company
     WHERE (:state = 'all' OR (:state = 'open' AND r.resolved_at IS NULL) OR (:state = 'resolved' AND r.resolved_at IS NOT NULL))
       AND (CAST(:app AS varchar) IS NULL OR r.app = :app)
       AND (CAST(:q AS varchar) IS NULL OR r.reference = :q OR r.message ILIKE :like)
     ORDER BY r.last_seen DESC LIMIT 200""")
COUNT_SQL = text("SELECT count(*) FROM app_error_reports WHERE resolved_at IS NULL")
ONE_SQL = text("SELECT id, resolved_at FROM app_error_reports WHERE id = :i")
RESOLVE_SQL = text("UPDATE app_error_reports SET resolved_at = now(), resolved_by = :u, resolution_note = :n WHERE id = :i")
REOPEN_SQL = text("UPDATE app_error_reports SET resolved_at = NULL, resolved_by = NULL WHERE id = :i")


class ErrorReportIn(BaseModel):
    app: str = Field(max_length=12)
    kind: str = Field(default='handled', max_length=16)
    message: str = Field(max_length=2000)
    stack: str = Field(default='', max_length=20000)
    screen: str = Field(default='', max_length=200)
    reference: str = Field(default='', max_length=20)
    platform: str = Field(default='', max_length=20)
    app_version: str = Field(default='', max_length=60)
    os_version: str = Field(default='', max_length=120)
    count: int = Field(default=1, ge=1, le=100000)


class ErrorBatchIn(BaseModel):
    reports: list[ErrorReportIn] = Field(min_length=1, max_length=rules.MAX_REPORTS)


class ResolveIn(BaseModel):
    note: str = Field(default='', max_length=300)
    resolved: bool = True


@app.post('/api/v1/mobile/app-errors', dependencies=[Depends(limit('error_report'))])
def report_app_errors(payload: ErrorBatchIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """From a signed-in phone (a driver, a passenger or a manager). Answers with the reference kept for each report, in order."""
    db.execute(PRUNE_SQL, {'days': rules.KEEP_DAYS})
    references = []
    for item in payload.reports:
        report = rules.clean(item.model_dump())
        if report is None:
            references.append(None)
            continue
        known = db.execute(FIND_SQL, {'f': report['fingerprint'], 'u': user.id, 'v': report['app_version']}).first()
        if known is not None:
            db.execute(BUMP_SQL, {'n': report['count'], 'i': known.id})
            references.append(known.reference)
        else:
            db.execute(INSERT_SQL, {**report, 'c': user.company_id, 'u': user.id})
            references.append(report['reference'])
    db.commit()
    return {'accepted': sum(1 for r in references if r), 'references': references}


@app.get('/api/v1/maintenance/mobile-diagnostics/app-errors')
def list_app_errors(state: str = Query('open', pattern='^(open|resolved|all)$'), app_name: str | None = Query(None, alias='app', pattern='^(driver|manager)$'),
                    q: str | None = Query(None, max_length=80), db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Support's list: newest first, at most 200. `q` is a reference (E-7KQ2M9) or words of the message."""
    allow(user, 'super_admin')
    query = (q or '').strip() or None
    rows = db.execute(LIST_SQL, {'state': state, 'app': app_name, 'q': query.upper() if query else None,
                                 'like': '%' + query.replace('%', '').replace('_', '') + '%' if query else None}).mappings().all()
    return {'open': db.execute(COUNT_SQL).scalar_one(), 'keep_days': rules.KEEP_DAYS, 'reports': [dict(r) for r in rows]}


@app.post('/api/v1/maintenance/mobile-diagnostics/app-errors/{report_id}/resolve')
def resolve_app_error(report_id: int, payload: ResolveIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    row = db.execute(ONE_SQL, {'i': report_id}).first()
    if row is None:
        raise HTTPException(404, 'Report not found')
    if payload.resolved:
        db.execute(RESOLVE_SQL, {'u': user.id, 'n': payload.note.strip()[:300], 'i': report_id})
    else:
        db.execute(REOPEN_SQL, {'i': report_id})
    audit(db, 'app_error.resolve', actor=user, target_type='app_error_report', target_id=report_id, request=request, detail={'resolved': payload.resolved})
    db.commit()
    return {'id': report_id, 'resolved': payload.resolved}
