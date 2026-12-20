"""Countries and sites (the rules: app/places_logic.py).

* `GET    /api/v1/fleet/places`                     the countries and cities to choose from
* `GET    /api/v1/fleet/sites`                      the company's country and its sites, with their drivers and vehicles
* `PUT    /api/v1/fleet/sites-country`              the company's country
* `POST   /api/v1/fleet/sites`                      a new site
* `PUT    /api/v1/fleet/sites/{site_id}`            change it (a new name is given to its drivers' "Site / Branch" too)
* `DELETE /api/v1/fleet/sites/{site_id}`            remove it (only once no driver is in it)
* `PUT    /api/v1/fleet/sites/{site_id}/vehicles`   which vehicles have it as their home site

A driver belongs to the site whose name is his "Site / Branch" (driver_metadata.site_name), as the reports and messages already group
drivers by that name. Reading: the roles that read the event rules. Changing: Super Admin and company admin."""
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import places_logic as places
from ..api_app import app
from ..audit import audit
from ..auth import current_user
from ..db import get_db
from ..models import User
from .event_rules import READERS, _company

ADMINS = ('super_admin', 'company_admin')


class SiteIn(BaseModel):
    site: dict
    company_id: int | None = None


class CountryIn(BaseModel):
    country: str = Field(min_length=2, max_length=2)
    company_id: int | None = None


class VehiclesIn(BaseModel):
    vehicle_ids: list[int] = Field(default_factory=list, max_length=5000)


def company_countries(db: Session, cid: int) -> set:
    """The countries a company works in: its own, and those of its sites."""
    own = db.execute(text('SELECT country FROM companies WHERE id = :c'), {'c': cid}).scalar() or 'SA'
    return {own, *(r[0] for r in db.execute(text('SELECT DISTINCT country FROM company_sites WHERE company_id = :c'), {'c': cid}).all())}


def site_cities(db: Session, cid: int) -> list:
    """The cities of the company's sites (the truck bans it is shown)."""
    return sorted(r[0] for r in db.execute(text('SELECT DISTINCT city FROM company_sites WHERE company_id = :c AND city IS NOT NULL'),
                                           {'c': cid}).all())


def _site(db: Session, user: User, site_id: int):
    row = db.execute(text('SELECT id, company_id, name, country, city, timezone FROM company_sites WHERE id = :i'), {'i': site_id}).mappings().first()
    if row is None or _company(db, user, row['company_id'], *ADMINS) != row['company_id']:
        raise HTTPException(404, 'Site not found')
    return row


def _clean(raw):
    try:
        return places.clean_site(raw)
    except places.PlaceError as error:
        raise HTTPException(422, str(error))


@app.get('/api/v1/fleet/places')
def get_places(user: User = Depends(current_user)):
    return places.catalog()


@app.get('/api/v1/fleet/sites')
def get_sites(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, company_id, *READERS)
    country = db.execute(text('SELECT country FROM companies WHERE id = :c'), {'c': cid}).scalar() or 'SA'
    counted = db.execute(text('''SELECT lower(btrim(m.site_name)), min(btrim(m.site_name)), count(*) FROM driver_metadata m JOIN drivers d ON d.id = m.driver_id
                                 WHERE d.company_id = :c GROUP BY 1'''), {'c': cid}).all()
    drivers = {key: n for key, _name, n in counted}
    written = {key: name for key, name, _n in counted}
    vehicles = {}
    for vid, sid in db.execute(text('SELECT id, site_id FROM vehicles WHERE company_id = :c AND site_id IS NOT NULL'), {'c': cid}).all():
        vehicles.setdefault(sid, []).append(vid)
    sites = [{**dict(r), 'drivers': drivers.get(r['name'].lower(), 0), 'vehicle_ids': sorted(vehicles.get(r['id'], []))}
             for r in db.execute(text('SELECT id, name, country, city, timezone FROM company_sites WHERE company_id = :c ORDER BY name'),
                                 {'c': cid}).mappings().all()]
    known = {s['name'].lower() for s in sites}
    # site names drivers have that are not set up as sites yet, with the Saudi city their name suggests ("Riyadh depot")
    unplaced = [{'name': written[key], 'city': places.guess_city(written[key]) if country == 'SA' else None}
                for key in sorted(drivers) if key and key not in known]
    return {'company_id': cid, 'country': country, 'can_edit': user.role in ADMINS, 'sites': sites, 'site_names_without_site': unplaced}


@app.put('/api/v1/fleet/sites-country')
def put_company_country(payload: CountryIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, payload.company_id, *ADMINS)
    country = payload.country.upper()
    if not places.country_ok(country):
        raise HTTPException(422, 'Choose a country')
    db.execute(text('UPDATE companies SET country = :k WHERE id = :c'), {'k': country, 'c': cid})
    audit(db, 'sites.country', actor=user, target_type='company', target_id=cid, company_id=cid, detail={'country': country})
    db.commit()
    return {'company_id': cid, 'country': country}


@app.post('/api/v1/fleet/sites', status_code=201)
def create_site(payload: SiteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(db, user, payload.company_id, *ADMINS)
    site = _clean(payload.site)
    try:
        site_id = db.execute(text('''INSERT INTO company_sites (company_id, name, country, city, timezone) VALUES (:c, :name, :country, :city, :timezone)
                                     RETURNING id'''), {'c': cid, **site}).scalar_one()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'There is already a site with this name')
    audit(db, 'sites.create', actor=user, target_type='company_site', target_id=site_id, company_id=cid, detail=site)
    db.commit()
    return {'id': site_id, **site}


@app.put('/api/v1/fleet/sites/{site_id}')
def update_site(site_id: int, payload: SiteIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _site(db, user, site_id)
    site = _clean(payload.site)
    try:
        db.execute(text('UPDATE company_sites SET name = :name, country = :country, city = :city, timezone = :timezone WHERE id = :i'), {'i': site_id, **site})
        if site['name'] != row['name']:
            db.execute(text('''UPDATE driver_metadata m SET site_name = :new FROM drivers d
                               WHERE d.id = m.driver_id AND d.company_id = :c AND lower(btrim(m.site_name)) = lower(:old)'''),
                       {'new': site['name'], 'old': row['name'], 'c': row['company_id']})
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'There is already a site with this name')
    audit(db, 'sites.update', actor=user, target_type='company_site', target_id=site_id, company_id=row['company_id'], detail=site)
    db.commit()
    return {'id': site_id, **site}


@app.delete('/api/v1/fleet/sites/{site_id}')
def delete_site(site_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _site(db, user, site_id)
    used = db.execute(text('''SELECT count(*) FROM driver_metadata m JOIN drivers d ON d.id = m.driver_id
                              WHERE d.company_id = :c AND lower(btrim(m.site_name)) = lower(:n)'''), {'c': row['company_id'], 'n': row['name']}).scalar()
    if used:
        raise HTTPException(409, f'{used} driver(s) are in this site: move them to another site first')
    db.execute(text('DELETE FROM company_sites WHERE id = :i'), {'i': site_id})
    audit(db, 'sites.delete', actor=user, target_type='company_site', target_id=site_id, company_id=row['company_id'], detail={'name': row['name']})
    db.commit()
    return {'deleted': True}


_SET_VEHICLES = text('UPDATE vehicles SET site_id = :s WHERE company_id = :c AND id IN :ids').bindparams(bindparam('ids', expanding=True))


@app.put('/api/v1/fleet/sites/{site_id}/vehicles')
def set_site_vehicles(site_id: int, payload: VehiclesIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _site(db, user, site_id)
    cid = row['company_id']
    db.execute(text('UPDATE vehicles SET site_id = NULL WHERE company_id = :c AND site_id = :s'), {'c': cid, 's': site_id})
    ids = sorted(set(payload.vehicle_ids))
    moved = db.execute(_SET_VEHICLES, {'s': site_id, 'c': cid, 'ids': ids}).rowcount if ids else 0
    audit(db, 'sites.vehicles', actor=user, target_type='company_site', target_id=site_id, company_id=cid, detail={'vehicles': moved})
    db.commit()
    return {'site_id': site_id, 'vehicles': moved}
