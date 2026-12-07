"""A Super Admin signs in as a company's user (the rules: app/impersonation.py).

* `POST /api/v1/admin/impersonate`        start: the user and a written reason; answers with a 30-minute token for that user
* `POST /api/v1/admin/impersonate/stop`   end: recorded, so the trail shows when it began and when it ended

Both are written to the security audit under the Super Admin's own name, in the user's company."""
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import impersonation
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, encode_impersonation
from ..db import get_db
from ..models import User
from .auth_accounts import user_view


class ImpersonateIn(BaseModel):
    user_id: int
    reason: str = Field(min_length=1, max_length=400)


@app.post('/api/v1/admin/impersonate')
def start_impersonation(payload: ImpersonateIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    target = db.get(User, payload.user_id)
    problem = impersonation.target_problem(user.role, user.id, target)
    if problem:
        raise HTTPException(404 if target is None else 422, problem)
    reason = impersonation.clean_reason(payload.reason)
    if not reason:
        raise HTTPException(422, 'Write the reason (at least 5 characters): it is recorded')
    audit(db, 'admin.impersonate_start', actor=user, target_type='user', target_id=target.id, company_id=target.company_id,
          detail={'as_user': target.full_name, 'as_role': target.role, 'reason': reason, 'minutes': impersonation.LIFETIME_SECONDS // 60})
    db.commit()
    target.impersonator = user
    return {'access_token': encode_impersonation(user, target), 'token_type': 'bearer', 'expires_in': impersonation.LIFETIME_SECONDS,
            'user': user_view(target)}


@app.post('/api/v1/admin/impersonate/stop')
def stop_impersonation(db: Session = Depends(get_db), user: User = Depends(current_user)):
    by = getattr(user, 'impersonator', None)
    if by is None:
        raise HTTPException(409, 'You are signed in as yourself')
    audit(db, 'admin.impersonate_stop', actor=user, target_type='user', target_id=user.id, company_id=user.company_id)
    db.commit()
    return {'status': 'stopped'}
