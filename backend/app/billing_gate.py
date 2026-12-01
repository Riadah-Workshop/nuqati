"""Pauses changes for a company whose subscription has ended.

A global check on the application (see api_app.py): when billing is switched on and a company is `locked` or `canceled`
(billing_logic.py), the managers of that company get "402 Payment Required" on every request that CHANGES something (POST, PUT, PATCH,
DELETE). Reading is never blocked, so a company can always look at and export its own data, and the billing routes, signing in and the
account's own password and e-mail routes are never blocked, so it can always pay and always sign in.

Not affected, on purpose: the driver apps (a driver keeps recording trips and events whatever the company owes), a super administrator,
and anyone with no company. While billing is switched off (the default) nothing is checked beyond one read of the settings.
"""
from fastapi import HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials

from . import billing_db
from .auth import current_user
from .billing_logic import LOCKED_MESSAGE
from .db import SessionLocal

CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# Still allowed when the subscription has ended: sign in and out, the account's own password / e-mail / two-step sign-in, and billing.
OPEN_PREFIXES = ("/api/v1/auth/", "/api/v1/account/", "/api/v1/billing/")
CHECKED_ROLES = frozenset({"company_admin", "fleet_manager", "representative", "workshop_staff"})


def billing_gate(request: Request) -> None:
    if request.method not in CHANGING_METHODS or request.url.path.startswith(OPEN_PREFIXES):
        return
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        return
    with SessionLocal() as db:
        try:
            user = current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)
        except HTTPException:
            return                      # the route itself refuses a bad or expired sign-in
        if user.role not in CHECKED_ROLES or user.company_id is None:
            return
        if billing_db.standing_of_company(db, user.company_id).locked:
            raise HTTPException(402, LOCKED_MESSAGE)
