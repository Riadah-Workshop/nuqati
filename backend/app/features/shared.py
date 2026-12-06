"""Small helpers used by several feature modules that were defined late in the original file."""

from fastapi import HTTPException
from sqlalchemy import select

from ..auth import allow
from ..models import Driver, DriverAccount

def own_driver(db,user):
    allow(user,'driver')
    a=db.scalar(select(DriverAccount).where(DriverAccount.user_id==user.id))
    if not a: raise HTTPException(403,'No driver profile linked to this account')
    d=db.get(Driver,a.driver_id)
    if not d or d.company_id!=user.company_id or d.status!='active': raise HTTPException(403,'Driver disabled or invalid')
    return d

def own_driving_driver(db,user):
    """own_driver, for what only someone who drives may do (start a trip, take a vehicle): a passenger account is refused."""
    d=own_driver(db,user)
    if d.kind!='driver': raise HTTPException(403,'This is a passenger account: it has no vehicle and records no trips')
    return d

def own_passenger(db,user):
    d=own_driver(db,user)
    if d.kind!='passenger': raise HTTPException(403,'Only a passenger account can do this')
    return d

def _company_logo_setting(company_id: int) -> str:
    return f'company_driver_logo:{company_id}'
