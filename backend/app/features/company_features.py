"""Company features of the driver app: which parts of the app a company's drivers see.

* `GET /api/v1/companies/{id}/app-features`   the switches and the list of features (the company's own staff, the Super Admin)
* `PUT /api/v1/companies/{id}/app-features`   set them (the Super Admin only), audited `company.app_features_update`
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
    features: dict


def company_app_features(db: Session, company_id: int) -> dict:
    """The switches of one company; everything on when it was never set up."""
    row = db.get(AppSetting, rules.setting_key(company_id))
    return rules.from_stored(row.value if row else '')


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
    return {'company_id': company_id, 'features': company_app_features(db, company_id), 'catalogue': rules.catalogue()}


@app.put('/api/v1/companies/{company_id}/app-features')
def put_company_app_features(company_id: int, payload: AppFeaturesIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    _company(db, company_id)
    why = rules.problem(payload.features)
    if why:
        raise HTTPException(422, why)
    before = company_app_features(db, company_id)
    # a switch that is not sent keeps its value
    after = rules.normalize({**before, **payload.features})
    key = rules.setting_key(company_id)
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=rules.to_stored(after)))
    else:
        row.value = rules.to_stored(after)
    audit(db, 'company.app_features_update', actor=user, target_type='company', target_id=company_id, company_id=company_id,
          detail={'changed': rules.changed(before, after)})
    db.commit()
    return {'company_id': company_id, 'features': after, 'catalogue': rules.catalogue()}
