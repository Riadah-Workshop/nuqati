"""Read access to the change log (`GET /api/v1/change-log`): what changed in the database and who changed it. docs/CHANGE_LOG.md."""

from datetime import datetime

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from .. import change_log
from ..api_app import app
from ..auth import allow, current_user, limited, tenant
from ..db import get_db
from ..models import User


@app.get('/api/v1/change-log')
def list_change_log(table: str | None = None, row_id: str | None = None, action: str | None = None, actor_user_id: int | None = None,
                    since: datetime | None = None, until: datetime | None = None, search: str | None = None,
                    limit: int = 100, offset: int = 0, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Newest first. A company admin sees the changes of their own company. A Super Admin sees the company they are working in
    (X-Nuqati-Company) and the changes that belong to no company (platform settings and accounts)."""
    allow(user, 'super_admin', 'company_admin')
    if not 1 <= limit <= 500 or offset < 0:
        raise HTTPException(422, 'Limit must be 1-500 and offset nonnegative')
    if action is not None and action not in change_log.ACTIONS:
        raise HTTPException(422, 'Action must be INSERT, UPDATE or DELETE')
    if not change_log.valid_table(table):
        raise HTTPException(422, 'Unknown table')
    if search is not None and len(search) > 80:
        raise HTTPException(422, 'Search text is too long')
    if since is not None and until is not None and since > until:
        raise HTTPException(422, 'Start must be before end')
    company_id = tenant(user) if limited(user) else None
    return change_log.read(db, company_id=company_id, platform_rows=user.role == 'super_admin', table=table, row_id=(row_id or None),
                           action=action, actor_user_id=actor_user_id, since=since, until=until, search=(search or '').strip() or None,
                           limit=limit, offset=offset)


@app.get('/api/v1/change-log/tables')
def change_log_tables(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The tables that are logged, for the filter of the dashboard page."""
    allow(user, 'super_admin', 'company_admin')
    return change_log.logged_tables(db)
