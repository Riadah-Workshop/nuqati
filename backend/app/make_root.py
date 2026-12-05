"""Make one Super Admin the root account (app/root_account.py). Run on the server, once, or again to move it:

    docker compose exec api python -m app.make_root owner@example.com

The account must already exist and be an active Super Admin. Any other root mark is removed in the same transaction, so there is
always exactly one root. Written to the audit log.
"""
from __future__ import annotations

import sys

from sqlalchemy import select, update


def make_root(db, email: str) -> str:
    from .audit import audit
    from .models import User
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        raise SystemExit(f'No account with the email {email!r}.')
    if user.role != 'super_admin' or not user.is_active:
        raise SystemExit('The root account must be an active Super Admin. Make it one in the dashboard first.')
    if user.is_root:
        return f'{user.email} is already the root account.'
    db.execute(update(User).where(User.is_root.is_(True)).values(is_root=False))
    db.flush()
    user.is_root = True
    audit(db, 'user.root_assigned', target_type='user', target_id=user.id, detail={'email': user.email, 'by': 'server command'})
    db.commit()
    return f'{user.email} is now the root account.'


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__)
        return 2
    from .db import SessionLocal
    with SessionLocal() as db:
        print(make_root(db, args[0]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
