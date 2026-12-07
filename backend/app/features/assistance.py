"""Roadside/workshop assistance requests and contacts.

Since December 2026 a request is a ticket (app/workshop_tickets_logic.py): priority, assignee, due day, cost, and a timeline.

* `GET   /api/v1/workshop/assistance/requests`                      the list (as before, with the new fields, counters and today)
* `POST  /api/v1/workshop/assistance/requests`                      a manager opens a ticket himself, or from a service reminder
* `PATCH /api/v1/workshop/assistance/requests/{request_id}`         state and note (as before), and priority, assignee, due day, cost
* `GET   /api/v1/workshop/assistance/requests/{request_id}/events`  the timeline
* `POST  /api/v1/workshop/assistance/requests/{request_id}/notes`   add a note to the timeline
"""

import json
from datetime import date, datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import workshop_tickets_logic as tickets
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user, scope, tenant
from ..db import engine, get_db
from ..models import AppSetting, Driver, User, Vehicle
from .shared import own_driver

# Workshop assistance: company-scoped ticketing and configurable workshop contacts.

ASSISTANCE_TYPES={'manager','mechanic','electrician','towing'}
class AssistanceCreate(BaseModel):
    category: str
    # optional since December 2026: a category and the phone's position are enough to ask for help
    description: str = Field(default='',max_length=2000)
    latitude: float | None = Field(default=None,ge=-90,le=90)
    longitude: float | None = Field(default=None,ge=-180,le=180)
    location_accuracy_m: float | None = Field(default=None,ge=0,le=100000)

class AssistanceUpdate(BaseModel):
    status: str
    resolution_note: str = Field(default='',max_length=2000)
    # December 2026: the ticket fields. Left out = unchanged, so the earlier page and any earlier caller keep working.
    priority: str | None = None
    assignee: str | None = Field(default=None,max_length=200)
    due_on: date | None = None
    clear_due: bool = False
    cost: float | None = Field(default=None,ge=0,le=10000000)
    clear_cost: bool = False

class TicketCreate(BaseModel):
    vehicle_id: int
    driver_id: int | None = None
    category: str = 'mechanic'
    title: str = Field(default='',max_length=300)
    description: str = Field(default='',max_length=2000)
    priority: str = 'medium'
    assignee: str = Field(default='',max_length=200)
    due_on: date | None = None
    reminder_id: int | None = None

class TicketNote(BaseModel):
    note: str = Field(min_length=1,max_length=2000)

RIYADH=timezone(timedelta(hours=3))
def _today(): return datetime.now(RIYADH).date()

def _event(db,request_id,company_id,user,kind,old='',new='',note=''):
    """One more line of a ticket's timeline. `user` is None for the driver's own opening."""
    db.execute(text("""INSERT INTO workshop_ticket_events (request_id,company_id,actor_id,actor_name,kind,from_value,to_value,note)
      VALUES (:r,:c,:a,:n,:k,:f,:t,:note)"""),{'r':request_id,'c':company_id,'a':user.id if user is not None else None,
      'n':user.full_name if user is not None else '','k':kind,'f':str(old)[:200],'t':str(new)[:200],'note':note})

def _tell_driver(db,company_id,driver_id,request_id,status,note):
    """A message in the driver's app (with a notification) that the state of his request changed. Never stops the save."""
    try:
        from .announcements import reachable_drivers
        from .push import notify_drivers
        if driver_id is None or driver_id not in {r[0] for r in reachable_drivers(db,company_id)}: return
        title,body=tickets.driver_notice(request_id,status,note)
        announcement=db.execute(text("""INSERT INTO announcements (company_id,created_by,category,title,body,audience_kind,audience,link_kind,link_id)
          VALUES (:c,NULL,'other',:t,:b,'drivers',:a,'workshop_request',:r) RETURNING id"""),{'c':company_id,'t':title,'b':body,
          'a':json.dumps({'driver_ids':[driver_id]}),'r':request_id}).scalar_one()
        db.execute(text('INSERT INTO announcement_recipients (announcement_id,driver_id) VALUES (:a,:d)'),{'a':announcement,'d':driver_id})
        db.commit()
        notify_drivers([driver_id])
    except Exception:
        db.rollback()
        import logging
        logging.getLogger('nuqati.assistance').exception('NUQATI_TICKET_DRIVER_NOTICE_FAILED')

class AssistanceContacts(BaseModel):
    manager: str = Field(default='',max_length=24)
    mechanic: str = Field(default='',max_length=24)
    electrician: str = Field(default='',max_length=24)
    towing: str = Field(default='',max_length=24)

def assistance_contacts(db):
    setting=db.get(AppSetting,'workshop_assistance_phones')
    try: saved=json.loads(setting.value) if setting else {}
    except (TypeError,ValueError): saved={}
    return {key:str(saved.get(key,'')).strip() for key in ASSISTANCE_TYPES}

@app.get('/api/v1/mobile/assistance/contacts')
def get_assistance_contacts(db:Session=Depends(get_db),user:User=Depends(current_user)):
    own_driver(db,user)
    return assistance_contacts(db)

@app.get('/api/v1/workshop/assistance/contacts')
def workshop_get_contacts(db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','workshop_staff','company_admin','fleet_manager','representative')
    return assistance_contacts(db)

@app.put('/api/v1/workshop/assistance/contacts')
def workshop_save_contacts(payload:AssistanceContacts,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin')
    data=payload.model_dump()
    import re
    for value in data.values():
        if value and not re.fullmatch(r'\+?[0-9 ()-]{7,24}',value):raise HTTPException(422,'Use a valid phone number')
    setting=db.get(AppSetting,'workshop_assistance_phones')
    if setting: setting.value=json.dumps(data)
    else: db.add(AppSetting(key='workshop_assistance_phones',value=json.dumps(data)))
    db.commit()
    return data

@app.post('/api/v1/mobile/assistance/requests')
def create_assistance(payload:AssistanceCreate,db:Session=Depends(get_db),user:User=Depends(current_user)):
    driver=own_driver(db,user)
    if payload.category not in ASSISTANCE_TYPES:raise HTTPException(422,'Unsupported assistance category')
    if (payload.latitude is None)!=(payload.longitude is None):raise HTTPException(422,'Coordinates must be provided together')
    vehicle=db.scalar(select(Vehicle).where(Vehicle.company_id==driver.company_id,Vehicle.assigned_driver_id==driver.id))
    priority=tickets.default_priority(payload.category)
    row=db.execute(text("""INSERT INTO workshop_assistance_requests
      (company_id,driver_id,vehicle_id,category,description,latitude,longitude,location_accuracy_m,priority,due_on,source)
      VALUES (:cid,:did,:vid,:cat,:descr,:lat,:lon,:acc,:priority,:due,'driver') RETURNING id"""),
      {'cid':driver.company_id,'did':driver.id,'vid':vehicle.id if vehicle else None,
       'cat':payload.category,'descr':payload.description,'lat':payload.latitude,
       'lon':payload.longitude,'acc':payload.location_accuracy_m,'priority':priority,'due':tickets.due_for(priority,_today())}).scalar_one()
    db.execute(text("""INSERT INTO workshop_ticket_events (request_id,company_id,actor_name,kind,to_value)
      VALUES (:r,:c,:n,'opened','new')"""),{'r':row,'c':driver.company_id,'n':driver.full_name})
    db.commit()
    return {'id':row,'status':'new','delivered':True}

@app.get('/api/v1/mobile/assistance/requests')
def own_assistance_requests(db:Session=Depends(get_db),user:User=Depends(current_user)):
    driver=own_driver(db,user)
    return [dict(v) for v in db.execute(text("""SELECT id,category,description,status,resolution_note,created_at
        FROM workshop_assistance_requests WHERE driver_id=:did AND company_id=:cid
        ORDER BY id DESC LIMIT 50"""),{'did':driver.id,'cid':driver.company_id}).mappings().all()]

@app.get('/api/v1/workshop/assistance/requests')
def workshop_assistance_requests(company_id:int|None=None,from_date:date|None=None,to_date:date|None=None,
                                 db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,'super_admin','workshop_staff','company_admin','fleet_manager','representative')
    # Preserve the existing company security scope. Dates are inclusive Saudi-local days.
    cid=company_id if user.role in ('super_admin','workshop_staff') else user.company_id
    # A Super Admin working in one company (X-Nuqati-Company) sees that company's requests; workshop staff keep the shared inbox.
    if user.role=='super_admin' and cid is None: cid=tenant(user)
    if user.role not in ('super_admin','workshop_staff') and company_id is not None and company_id!=user.company_id:
        raise HTTPException(403,'Company access denied')
    if from_date and to_date and from_date>to_date:
        raise HTTPException(422,'From date must be on or before to date')
    predicates=[]
    args={}
    if cid is not None:
        predicates.append('a.company_id=:cid')
        args['cid']=cid
    if from_date is not None:
        predicates.append("(a.created_at AT TIME ZONE 'Asia/Riyadh')::date>=:from_date")
        args['from_date']=from_date
    if to_date is not None:
        predicates.append("(a.created_at AT TIME ZONE 'Asia/Riyadh')::date<=:to_date")
        args['to_date']=to_date
    where='WHERE '+' AND '.join(predicates) if predicates else ''
    return [dict(v) for v in db.execute(text(f"""SELECT a.*,d.full_name AS driver_name,v.plate_number,u.full_name AS opened_by_name
      FROM workshop_assistance_requests a LEFT JOIN drivers d ON d.id=a.driver_id
      LEFT JOIN vehicles v ON v.id=a.vehicle_id LEFT JOIN users u ON u.id=a.opened_by {where} ORDER BY a.id DESC LIMIT 500"""),args).mappings().all()]

@app.patch('/api/v1/workshop/assistance/requests/{request_id}')
def update_assistance_request(request_id:int,payload:AssistanceUpdate,db:Session=Depends(get_db),user:User=Depends(current_user)):
    allow(user,*tickets.MANAGERS)
    if payload.status not in tickets.STATUSES:
        raise HTTPException(422,'Unsupported status')
    if payload.priority is not None and payload.priority not in tickets.PRIORITIES:
        raise HTTPException(422,'Unsupported priority')
    before=db.execute(text("""SELECT company_id,driver_id,status,resolution_note,priority,assignee,due_on,cost
      FROM workshop_assistance_requests WHERE id=:id"""),{'id':request_id}).mappings().first()
    if before is None:raise HTTPException(404,'Request not found')
    company=before['company_id']
    if user.role not in ('super_admin','workshop_staff'):scope(user,company)
    after={'status':payload.status,'priority':payload.priority if payload.priority is not None else before['priority'],
           'assignee':tickets.clean(payload.assignee) if payload.assignee is not None else before['assignee'],
           'due_on':None if payload.clear_due else payload.due_on if payload.due_on is not None else before['due_on'],
           'cost':None if payload.clear_cost else payload.cost if payload.cost is not None else before['cost']}
    db.execute(text("""UPDATE workshop_assistance_requests SET status=:status,resolution_note=:note,priority=:priority,assignee=:assignee,
      due_on=:due_on,cost=:cost,
      resolved_at=CASE WHEN :status IN ('resolved','cancelled') THEN COALESCE(resolved_at,CURRENT_TIMESTAMP) ELSE NULL END,
      updated_at=CURRENT_TIMESTAMP WHERE id=:id"""),{'id':request_id,'note':payload.resolution_note,**after})
    changed=tickets.changes(dict(before),after)
    note_changed=payload.resolution_note.strip()!=(before['resolution_note'] or '').strip()
    for index,(kind,old,new) in enumerate(changed):
        # the note of this save is written once, on the first line it made
        _event(db,request_id,company,user,kind,old,new,payload.resolution_note.strip() if note_changed and index==0 else '')
    if note_changed and not changed and payload.resolution_note.strip():
        _event(db,request_id,company,user,'note',note=payload.resolution_note.strip())
    if changed or note_changed:
        audit(db,'assistance.update',actor=user,target_type='workshop_request',target_id=request_id,company_id=company,
              detail={'status':payload.status,'changed':[kind for kind,_old,_new in changed]})
    db.commit()
    if before['status']!=payload.status:
        _tell_driver(db,company,before['driver_id'],request_id,payload.status,payload.resolution_note.strip() if note_changed else '')
    return {'id':request_id,'status':payload.status}

def _own_ticket(db,user,request_id,*roles):
    allow(user,*roles)
    row=db.execute(text('SELECT id,company_id FROM workshop_assistance_requests WHERE id=:id'),{'id':request_id}).mappings().first()
    if row is None:raise HTTPException(404,'Request not found')
    if user.role not in ('super_admin','workshop_staff'):scope(user,row['company_id'])
    return row

@app.get('/api/v1/workshop/assistance/requests/{request_id}/events')
def assistance_request_events(request_id:int,db:Session=Depends(get_db),user:User=Depends(current_user)):
    _own_ticket(db,user,request_id,'super_admin','workshop_staff','company_admin','fleet_manager','representative')
    return {'events':[dict(v) for v in db.execute(text("""SELECT id,actor_name,kind,from_value,to_value,note,created_at
      FROM workshop_ticket_events WHERE request_id=:r ORDER BY id"""),{'r':request_id}).mappings().all()]}

@app.post('/api/v1/workshop/assistance/requests/{request_id}/notes',status_code=201)
def add_assistance_note(request_id:int,payload:TicketNote,db:Session=Depends(get_db),user:User=Depends(current_user)):
    row=_own_ticket(db,user,request_id,*tickets.MANAGERS)
    note=payload.note.strip()
    if not note:raise HTTPException(422,'Write the note')
    _event(db,request_id,row['company_id'],user,'note',note=note)
    db.execute(text('UPDATE workshop_assistance_requests SET updated_at=CURRENT_TIMESTAMP WHERE id=:id'),{'id':request_id})
    audit(db,'assistance.note',actor=user,target_type='workshop_request',target_id=request_id,company_id=row['company_id'])
    db.commit()
    return {'added':True}

@app.post('/api/v1/workshop/assistance/requests',status_code=201)
def open_assistance_ticket(payload:TicketCreate,db:Session=Depends(get_db),user:User=Depends(current_user)):
    """A manager opens a ticket for a vehicle. It belongs to the vehicle's driver (who sees it in his app and is told of its
    progress); a vehicle without a driver needs one chosen."""
    allow(user,*tickets.MANAGERS)
    vehicle=db.get(Vehicle,payload.vehicle_id)
    if vehicle is None:raise HTTPException(404,'Vehicle not found')
    if user.role not in ('super_admin','workshop_staff'):scope(user,vehicle.company_id)
    if payload.category not in tickets.CATEGORIES:raise HTTPException(422,'Unsupported assistance category')
    if payload.priority not in tickets.PRIORITIES:raise HTTPException(422,'Unsupported priority')
    driver_id=payload.driver_id if payload.driver_id is not None else vehicle.assigned_driver_id
    if driver_id is None:raise HTTPException(422,'This vehicle has no driver: choose the driver the ticket is for')
    driver=db.get(Driver,driver_id)
    if driver is None or driver.company_id!=vehicle.company_id:raise HTTPException(404,'Driver not found for this company')
    title=tickets.clean(payload.title,160)
    if not title and not payload.description.strip():raise HTTPException(422,'Say what the ticket is about')
    source='manager'
    if payload.reminder_id is not None:
        if not db.execute(text('SELECT 1 FROM maintenance_schedules WHERE id=:i AND vehicle_id=:v AND company_id=:c'),
                          {'i':payload.reminder_id,'v':vehicle.id,'c':vehicle.company_id}).first():
            raise HTTPException(404,'Reminder not found for this vehicle')
        if db.execute(text("""SELECT 1 FROM workshop_assistance_requests WHERE reminder_id=:i AND company_id=:c
                              AND status NOT IN ('resolved','cancelled')"""),{'i':payload.reminder_id,'c':vehicle.company_id}).first():
            raise HTTPException(409,'This reminder already has an open ticket')
        source='reminder'
    due=payload.due_on or tickets.due_for(payload.priority,_today())
    assignee=tickets.clean(payload.assignee)
    row=db.execute(text("""INSERT INTO workshop_assistance_requests
      (company_id,driver_id,vehicle_id,category,title,description,priority,assignee,due_on,source,opened_by,reminder_id,status)
      VALUES (:c,:d,:v,:cat,:title,:descr,:priority,:assignee,:due,:source,:u,:reminder,:status) RETURNING id"""),
      {'c':vehicle.company_id,'d':driver.id,'v':vehicle.id,'cat':payload.category,'title':title,'descr':payload.description.strip(),
       'priority':payload.priority,'assignee':assignee,'due':due,'source':source,'u':user.id,'reminder':payload.reminder_id,
       'status':'assigned' if assignee else 'new'}).scalar_one()
    _event(db,row,vehicle.company_id,user,'opened',new='assigned' if assignee else 'new',note=title)
    audit(db,'assistance.open',actor=user,target_type='workshop_request',target_id=row,company_id=vehicle.company_id,
          detail={'vehicle_id':vehicle.id,'priority':payload.priority,'source':source})
    db.commit()
    return {'id':row,'status':'assigned' if assignee else 'new','due_on':due}
