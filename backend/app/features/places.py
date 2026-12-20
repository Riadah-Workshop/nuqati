"""Country and city (the rules: app/places_logic.py; 20 December 2026, the owner).

The company has a country, set by the Super Admin in the company's editor (`PATCH /api/v1/companies/{id}`); everyone else only sees it.
Each driver has a city of that country, set when he is added or later by the Super Admin or the company admin.

* `GET /api/v1/fleet/places`                 the countries and cities to choose from
* `GET /api/v1/fleet/company-place`          the company's country and its cities
* `PUT /api/v1/drivers/{driver_id}/city`     a driver's city (Super Admin, company admin)"""
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import places_logic as places
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope
from ..db import get_db
from ..models import Driver, User
from .event_rules import READERS, _company


class CityIn(BaseModel):
    city: str | None = Field(default=None, max_length=40)


def company_country(db: Session, cid: int) -> str:
    return db.execute(text('SELECT country FROM companies WHERE id = :c'), {'c': cid}).scalar() or 'SA'


def driver_cities(db: Session, cid: int) -> list:
    """The cities of the company's drivers (the truck bans it is shown)."""
    return sorted(r[0] for r in db.execute(text('SELECT DISTINCT city FROM drivers WHERE company_id = :c AND city IS NOT NULL'), {'c': cid}).all())


def clean_city(db: Session, cid: int, city):
    """A city of the company's country, or None; 422 otherwise."""
    if city in (None, ''):
        return None
    if not places.city_ok(city, company_country(db, cid)):
        raise HTTPException(422, "Choose a city of the company's country")
    return city


@app.get('/api/v1/fleet/places')
def get_places(user: User = Depends(current_user)):
    return places.catalog()


@app.get('/api/v1/fleet/company-place')
def get_company_place(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, company_id, *READERS, 'driver')
    country = company_country(db, cid)
    names = places.COUNTRIES.get(country, (country, country))
    return {'company_id': cid, 'country': country, 'country_en': names[0], 'country_ar': names[1], 'can_edit_country': user.role in ('super_admin',),   # only the Super Admin sets a company's country
            'cities': [c for c in places.catalog()['cities'] if c['country'] == country]}


@app.put('/api/v1/drivers/{driver_id}/city')
def put_driver_city(driver_id: int, payload: CityIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', 'company_admin')
    row = db.get(Driver, driver_id)
    if row is None:
        raise HTTPException(404, 'Driver not found')
    scope(user, row.company_id)
    row.city = clean_city(db, row.company_id, payload.city)
    audit(db, 'driver.city', actor=user, target_type='driver', target_id=driver_id, company_id=row.company_id, detail={'city': row.city})
    db.commit()
    return {'driver_id': driver_id, 'city': row.city}
