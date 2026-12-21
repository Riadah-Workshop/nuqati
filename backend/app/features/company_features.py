"""Company features of the driver app: which parts of the app a company's drivers see.

* `GET /api/v1/companies/{id}/app-features`   the switches and the list of features (the company's own staff, the Super Admin)
* `PUT /api/v1/companies/{id}/app-features`   set them (the Super Admin), audited `company.app_features_update`; also
                                              `score_period` (weekly / monthly): the score on the widgets and the wallet card.
                                              A company admin changes only `rules.COMPANY_ADMIN_KEYS` (the emergency numbers)
                                              of his own company.
* the app reads its company's switches in `GET /api/v1/mobile/me` (`features`), see driver_accounts.py

Kept in `app_settings` under `company_app_features:<company id>`; a company with no row has everything on. Rules:
app/company_features_logic.py.
"""
from fastapi import Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import company_features_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope
from ..db import get_db
from ..models import AppSetting, Company, User


class AppFeaturesIn(BaseModel):
    features: dict = {}
    # 'weekly' or 'monthly': the score on the widgets and the wallet card. Not sent: it stays as it is.
    score_period: str | None = None


def company_app_features(db: Session, company_id: int) -> dict:
    """The switches of one company; everything on when it was never set up."""
    row = db.get(AppSetting, rules.setting_key(company_id))
    return rules.from_stored(row.value if row else '')


def company_score_period(db: Session, company_id: int) -> str:
    """'weekly' (the last 7 days) or 'monthly' (this month): the score this company's drivers see on their widgets and card."""
    row = db.get(AppSetting, rules.score_period_key(company_id))
    return rules.clean_score_period(row.value if row else None)


def _company(db: Session, company_id: int) -> Company:
    company = db.get(Company, company_id)
    if not company:
        raise HTTPException(404, 'Company not found')
    return company


@app.get('/api/v1/companies/{company_id}/app-features')
def get_company_app_features(company_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', 'company_admin', 'fleet_manager', 'representative', 'workshop_staff')
    scope(user, company_id)   # a company account reads its own company only
    _company(db, company_id)
    return {'company_id': company_id, 'features': company_app_features(db, company_id), 'catalogue': rules.catalogue(),
            'score_period': company_score_period(db, company_id), 'company_admin_keys': list(rules.COMPANY_ADMIN_KEYS)}


@app.put('/api/v1/companies/{company_id}/app-features')
def put_company_app_features(company_id: int, payload: AppFeaturesIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', 'company_admin')
    scope(user, company_id)   # a company admin: his own company only
    _company(db, company_id)
    why = rules.problem(payload.features)
    if why:
        raise HTTPException(422, why)
    if user.role == 'company_admin':
        # the emergency numbers switch and nothing else (the owner, 2026-12-21)
        refused = rules.company_admin_problem(payload.features, payload.score_period)
        if refused:
            raise HTTPException(403, refused)
    if payload.score_period is not None and rules.score_period_problem(payload.score_period):
        raise HTTPException(422, rules.score_period_problem(payload.score_period))
    before = company_app_features(db, company_id)
    # a switch that is not sent keeps its value
    after = rules.normalize({**before, **payload.features})
    key = rules.setting_key(company_id)
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=rules.to_stored(after)))
    else:
        row.value = rules.to_stored(after)
    detail = {'changed': rules.changed(before, after)}
    period = company_score_period(db, company_id)
    if payload.score_period is not None and payload.score_period != period:
        period_row = db.get(AppSetting, rules.score_period_key(company_id))
        if period_row is None:
            db.add(AppSetting(key=rules.score_period_key(company_id), value=payload.score_period))
        else:
            period_row.value = payload.score_period
        detail['score_period'] = payload.score_period
        period = payload.score_period
    audit(db, 'company.app_features_update', actor=user, target_type='company', target_id=company_id, company_id=company_id, detail=detail)
    db.commit()
    return {'company_id': company_id, 'features': after, 'catalogue': rules.catalogue(), 'score_period': period,
            'company_admin_keys': list(rules.COMPANY_ADMIN_KEYS)}
