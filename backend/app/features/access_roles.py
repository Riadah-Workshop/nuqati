"""Custom roles of a company (the rules: app/access_control.py).

* `GET    /api/v1/roles`                    the company's roles, how many users hold each, and the list of pages
* `POST   /api/v1/roles`                    make one: a name and a level per page
* `PUT    /api/v1/roles/{role_id}`          change its name or levels (it applies at each holder's next request)
* `DELETE /api/v1/roles/{role_id}`          remove one that nobody holds
* `PUT    /api/v1/users/{user_id}/role`     give a user a role, or take it away (role_id null)

For a Super Admin and for a company admin within his own company. Everything is written to the security audit."""
import json

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import access_control as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, chosen_company, current_user, scope
from ..db import get_db
from ..models import User


class RoleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    permissions: dict = Field(default_factory=dict)
    company_id: int | None = None


class AssignIn(BaseModel):
    role_id: int | None = None


def _company(user: User, company_id) -> int:
    allow(user, 'super_admin', 'company_admin')
    cid = chosen_company(user, company_id)
    if cid is None:
        raise HTTPException(422, 'Select a company')
    scope(user, cid)
    return cid


def _checked(user: User, payload: RoleIn):
    name = rules.clean_name(payload.name)
    if not name:
        raise HTTPException(422, 'Give the role a name')
    permissions = rules.clean_permissions(payload.permissions)
    if all(level == 'none' for level in permissions.values()):
        raise HTTPException(422, 'Give the role at least one page')
    if not rules.covers(getattr(user, 'permissions', None), permissions):
        raise HTTPException(403, 'You cannot give more than your own role has')
    return name, permissions


def _role(db: Session, user: User, role_id: int):
    allow(user, 'super_admin', 'company_admin')
    row = db.execute(text('SELECT id, company_id, name, permissions FROM company_roles WHERE id = :i'), {'i': role_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Role not found')
    scope(user, row['company_id'])
    return row


@app.get('/api/v1/roles')
def list_roles(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, company_id)
    rows = db.execute(text('''SELECT r.id, r.name, r.permissions, r.updated_at,
                                     (SELECT COUNT(*) FROM users u WHERE u.custom_role_id = r.id) AS holders
                              FROM company_roles r WHERE r.company_id = :c ORDER BY r.name'''), {'c': cid}).mappings().all()
    return {'company_id': cid, 'pages': list(rules.PAGES), 'levels': list(rules.LEVELS),
            'roles': [{'id': r['id'], 'name': r['name'], 'permissions': rules.clean_permissions(r['permissions']), 'holders': r['holders'],
                       'updated_at': r['updated_at'].isoformat()} for r in rows]}


@app.post('/api/v1/roles', status_code=201)
def create_role(payload: RoleIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cid = _company(user, payload.company_id)
    name, permissions = _checked(user, payload)
    try:
        role_id = db.execute(text('''INSERT INTO company_roles (company_id, name, permissions, created_by)
                                     VALUES (:c, :n, CAST(:p AS jsonb), :u) RETURNING id'''),
                             {'c': cid, 'n': name, 'p': json.dumps(permissions), 'u': user.id}).scalar_one()
        audit(db, 'role.create', actor=user, target_type='role', target_id=role_id, company_id=cid, detail={'name': name, 'levels': permissions})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'A role with this name exists')
    return {'id': role_id, 'name': name, 'permissions': permissions, 'holders': 0}


@app.put('/api/v1/roles/{role_id}')
def update_role(role_id: int, payload: RoleIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _role(db, user, role_id)
    if getattr(user, 'custom_role_id', None) == role_id:
        raise HTTPException(403, 'You cannot change the role you hold yourself')
    name, permissions = _checked(user, payload)
    try:
        db.execute(text('UPDATE company_roles SET name = :n, permissions = CAST(:p AS jsonb), updated_at = now() WHERE id = :i'),
                   {'n': name, 'p': json.dumps(permissions), 'i': role_id})
        audit(db, 'role.update', actor=user, target_type='role', target_id=role_id, company_id=row['company_id'],
              detail={'name': name, 'levels': permissions})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'A role with this name exists')
    return {'id': role_id, 'name': name, 'permissions': permissions}


@app.delete('/api/v1/roles/{role_id}')
def delete_role(role_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = _role(db, user, role_id)
    holders = db.execute(text('SELECT COUNT(*) FROM users WHERE custom_role_id = :i'), {'i': role_id}).scalar_one()
    if holders:
        # deleting it would give its holders back everything their account type allows
        raise HTTPException(409, f'{holders} user(s) hold this role. Give them another role or remove it from them first')
    db.execute(text('DELETE FROM company_roles WHERE id = :i'), {'i': role_id})
    audit(db, 'role.delete', actor=user, target_type='role', target_id=role_id, company_id=row['company_id'], detail={'name': row['name']})
    db.commit()
    return {'removed': True}


@app.put('/api/v1/users/{user_id}/role')
def assign_role(user_id: int, payload: AssignIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', 'company_admin')
    target = db.scalar(select(User).where(User.id == user_id).with_for_update())
    problem = rules.assign_problem(user.role, user.id, target)
    if problem:
        raise HTTPException(404 if target is None else 422, problem)
    if target.company_id is None:
        raise HTTPException(422, 'This account belongs to no company')
    scope(user, target.company_id)
    mine = getattr(user, 'permissions', None)
    name = None
    if payload.role_id is not None:
        role = db.execute(text('SELECT id, name, permissions FROM company_roles WHERE id = :i AND company_id = :c'),
                          {'i': payload.role_id, 'c': target.company_id}).mappings().first()
        if role is None:
            raise HTTPException(404, 'Role not found in this company')
        if not rules.covers(mine, rules.clean_permissions(role['permissions'])):
            raise HTTPException(403, 'You cannot give more than your own role has')
        name = role['name']
    elif mine is not None:
        # taking a role away gives the full account type back: only someone who is not limited himself may do that
        raise HTTPException(403, 'You cannot give more than your own role has')
    before = target.custom_role_id
    target.custom_role_id = payload.role_id
    audit(db, 'user.role_assign', actor=user, target_type='user', target_id=target.id, company_id=target.company_id,
          detail={'role_id': payload.role_id, 'role': name, 'was_role_id': before})
    db.commit()
    return {'user_id': target.id, 'custom_role_id': payload.role_id, 'custom_role_name': name}
