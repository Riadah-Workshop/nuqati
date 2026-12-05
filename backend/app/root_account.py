"""The root account: one Super Admin marked `users.is_root`, the platform owner. Above the other Super Admins:

    root  >  super admins  >  company admins, fleet managers, representatives, workshop staff, drivers

- Only the root creates, promotes, demotes, edits, deactivates, deletes or resets the two-step sign-in of a Super Admin.
- Nobody changes the root account from the dashboard except the root itself (its name). It is set, or moved to another Super
  Admin, on the server only:  python -m app.make_root someone@example.com
- Until a root is set, Super Admins keep the powers they had before, so nobody is locked out by the upgrade.
"""
from fastapi import HTTPException
from sqlalchemy import select

from .models import User


def root_exists(db) -> bool:
    return db.scalar(select(User.id).where(User.is_root.is_(True)).limit(1)) is not None


def guard(db, actor: User, target: User | None, *, new_role: str | None = None) -> None:
    """Refuse an administrator's action on `target` (None: an account being created with `new_role`) that only the root may do."""
    if target is not None and target.is_root and actor.id != target.id:
        raise HTTPException(403, 'The root account can only be changed by its owner')
    touches_super_admin = new_role == 'super_admin' or (target is not None and target.role == 'super_admin')
    if touches_super_admin and (target is None or actor.id != target.id) and not actor.is_root and root_exists(db):
        raise HTTPException(403, 'Only the root account can manage Super Admins')
