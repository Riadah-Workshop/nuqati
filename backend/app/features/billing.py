"""Subscriptions: the switch, the trial, the price per vehicle, invoices, and marking an invoice as paid.

Everything is OFF until a super administrator switches billing on (PUT /api/v1/billing/config). Then each company has a trial, then pays
a price per vehicle per month for 1, 3 or 12 months at a time (it chooses), invoiced a few days before each period; the super
administrator marks an invoice as paid when the money arrives. A card gateway can later call the same "mark paid" step.

The rules are in billing_logic.py, the database statements in billing_db.py, and the pause of changes for a company that has not paid
in billing_gate.py. The security audit trail gets who changed what (the setting names and amounts, the invoice number), never a free
text reference.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy.orm import Session

from .. import billing_db as store
from .. import billing_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user
from ..db import get_db
from ..models import Company, User

COMPANY_ROLES = ('company_admin', 'fleet_manager', 'representative')
CHANGE_ROLES = ('company_admin',)


class ConfigIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled: StrictBool | None = None
    currency: str | None = Field(None, max_length=8)
    trial_days: int | float | str | None = None
    price_per_vehicle_month: int | float | str | None = None
    discount_quarterly_pct: int | float | str | None = None
    discount_yearly_pct: int | float | str | None = None
    tax_pct: int | float | str | None = None
    grace_days: int | float | str | None = None
    invoice_lead_days: int | float | str | None = None


class PlanIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    billing_period: str = Field(max_length=12)
    company_id: int | None = None


class CompanyActionIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    company_id: int | None = None


class CompanyBillingIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    exempt: StrictBool | None = None
    price_per_vehicle_month: Any = None          # a number; send it with `clear_price` to go back to the general price
    clear_price: StrictBool | None = None
    billing_period: str | None = Field(None, max_length=12)
    trial_extend_days: int | float | str | None = None
    restart: StrictBool | None = None            # start billing again from now (a company that was locked and is coming back)
    note: str | None = Field(None, max_length=300)


class PayIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    method: str = Field(max_length=24)
    reference: str | None = Field(None, max_length=200)


class VoidIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    reason: str = Field(max_length=300)


def _refuse(exc: rules.BillingError):
    raise HTTPException(422, str(exc))


def _company(db: Session, user: User, company_id: int | None) -> int:
    """The company a request is about: your own, or (super administrator) the one you name."""
    if user.role == 'super_admin':
        if company_id is None:
            raise HTTPException(422, 'company_id is required')
        if db.get(Company, company_id) is None:
            raise HTTPException(404, 'Company not found')
        return company_id
    if user.company_id is None or (company_id is not None and company_id != user.company_id):
        raise HTTPException(403, 'Company access denied')
    return user.company_id


def _need_billing_on(db: Session):
    if not store.load_config(db).enabled:
        raise HTTPException(409, 'Billing is not switched on.')


# ---------------------------------------------------------------- a company: where it stands, its invoices, its choices

@app.get('/api/v1/billing/status')
def billing_status(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', *COMPANY_ROLES)
    cid = _company(db, user, company_id)
    view = store.company_view(db, cid, persist=True)
    db.commit()
    return view


@app.get('/api/v1/billing/invoices')
def billing_invoices(company_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', 'company_admin', 'fleet_manager')
    cid = _company(db, user, company_id)
    store.run_cycle(db, cid)
    db.commit()
    now = store.now_utc()
    return [store.invoice_json(row, now) for row in store.load_invoice_rows(db, cid)]


@app.put('/api/v1/billing/plan')
def billing_set_plan(payload: PlanIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', *CHANGE_ROLES)
    cid = _company(db, user, payload.company_id)
    _need_billing_on(db)
    try:
        period = rules.check_period(payload.billing_period)
    except rules.BillingError as exc:
        _refuse(exc)
    now = store.now_utc()
    store.ensure_sub_row(db, cid, store.load_config(db), now)
    store.set_plan(db, cid, period, user.id, now)
    audit(db, 'billing.plan_set', actor=user, target_type='company', target_id=cid, company_id=cid, request=request,
          detail={'billing_period': period})
    store.run_cycle(db, cid, now)
    view = store.company_view(db, cid, now, persist=False)
    db.commit()
    return view


@app.post('/api/v1/billing/cancel')
def billing_cancel(payload: CompanyActionIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', *CHANGE_ROLES)
    cid = _company(db, user, payload.company_id)
    _need_billing_on(db)
    now = store.now_utc()
    store.ensure_sub_row(db, cid, store.load_config(db), now)
    store.set_cancel(db, cid, True, user.id, now)
    audit(db, 'billing.cancel', actor=user, target_type='company', target_id=cid, company_id=cid, request=request)
    view = store.company_view(db, cid, now, persist=False)
    db.commit()
    return view


@app.post('/api/v1/billing/resume')
def billing_resume(payload: CompanyActionIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin', *CHANGE_ROLES)
    cid = _company(db, user, payload.company_id)
    _need_billing_on(db)
    now = store.now_utc()
    store.ensure_sub_row(db, cid, store.load_config(db), now)
    store.set_cancel(db, cid, False, user.id, now)
    audit(db, 'billing.resume', actor=user, target_type='company', target_id=cid, company_id=cid, request=request)
    store.run_cycle(db, cid, now)
    view = store.company_view(db, cid, now, persist=False)
    db.commit()
    return view


# ---------------------------------------------------------------- the super administrator: settings, companies, payments

@app.get('/api/v1/billing/config')
def billing_get_config(db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    return store.config_json(store.load_config(db))


@app.put('/api/v1/billing/config')
def billing_set_config(payload: ConfigIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    try:
        changes = rules.clean_config_changes(payload.model_dump(exclude_none=True))
    except rules.BillingError as exc:
        _refuse(exc)
    current = store.load_config(db)
    new = rules.apply_config_changes(current, changes, store.now_utc())
    store.save_config(db, new, user.id)
    shown = {key: (value if isinstance(value, (bool, int)) else str(value)) for key, value in changes.items()}
    audit(db, 'billing.config_set', actor=user, target_type='billing', target_id=1, request=request, detail=shown)
    db.commit()
    return store.config_json(new)


@app.get('/api/v1/billing/companies')
def billing_companies(db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    config = store.load_config(db)
    now = store.now_utc()
    rows = []
    for company_id, name in store.company_names(db):
        if not config.enabled:
            rows.append({'company_id': company_id, 'name': name, 'status': 'disabled', 'locked': False,
                         'vehicles': store.vehicle_count(db, company_id)})
            continue
        view = store.company_view(db, company_id, now, persist=True)
        sub = store.load_sub_row(db, company_id)
        invoices = store.load_invoice_rows(db, company_id)
        open_row = next((r for r in invoices if r['status'] == 'open'), None)
        rows.append({'company_id': company_id, 'name': name, **{k: view[k] for k in (
            'status', 'locked', 'trial_ends_at', 'paid_until', 'grace_ends_at', 'days_left', 'billing_period', 'cancel_at_period_end',
            'exempt', 'vehicles', 'unit_price', 'has_own_price')},
            'note': sub['note'] if sub else '', 'open_invoice': None if open_row is None else store.invoice_json(open_row, now)})
    db.commit()
    return {'enabled': config.enabled, 'currency': config.currency, 'companies': rows}


@app.put('/api/v1/billing/companies/{company_id}')
def billing_set_company(company_id: int, payload: CompanyBillingIn, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    allow(user, 'super_admin')
    cid = _company(db, user, company_id)
    _need_billing_on(db)
    config = store.load_config(db)
    now = store.now_utc()
    row = store.ensure_sub_row(db, cid, config, now)
    sent = payload.model_fields_set
    try:
        if payload.restart and payload.trial_extend_days is not None:
            raise rules.BillingError('Choose either "start again now" or "extend the trial", not both.')
        period = rules.check_period(payload.billing_period) if payload.billing_period is not None else row['billing_period']
        price = row['price_per_vehicle_month']
        if payload.clear_price:
            price = None
        elif 'price_per_vehicle_month' in sent and payload.price_per_vehicle_month is not None:
            price = rules.money(payload.price_per_vehicle_month)
            if price > rules.MAX_PRICE:
                raise rules.BillingError(f'The price of one vehicle for one month cannot be more than {rules.MAX_PRICE}.')
        note = rules.check_note(payload.note) if payload.note is not None else row['note']
        trial = rules.aware(row['trial_ends_at'])
        trial_changed = False
        days = 0
        if payload.restart:
            trial, trial_changed = now, True
        elif payload.trial_extend_days is not None:
            days = rules.whole_days(payload.trial_extend_days, 1, 365, 'the days to add to the trial')
            trial, trial_changed = max(trial, now) + timedelta(days=days), True
    except rules.BillingError as exc:
        _refuse(exc)
    exempt = row['exempt'] if payload.exempt is None else payload.exempt
    store.set_admin_fields(db, cid, {'billing_period': period, 'exempt': exempt, 'price': price, 'note': note, 'trial_ends_at': trial,
                                     'void_open': trial_changed}, user.id)
    detail: dict = {}
    if payload.exempt is not None:
        detail['exempt'] = exempt
    if payload.billing_period is not None:
        detail['billing_period'] = period
    if payload.clear_price:
        detail['price'] = 'general'
    elif price is not None and 'price_per_vehicle_month' in sent:
        detail['price'] = str(price)
    if payload.restart:
        detail['restart'] = True
    elif payload.trial_extend_days is not None:
        detail['trial_extend_days'] = days
    audit(db, 'billing.company_set', actor=user, target_type='company', target_id=cid, company_id=cid, request=request, detail=detail)
    store.run_cycle(db, cid, now)
    view = store.company_view(db, cid, now, persist=False)
    db.commit()
    return view


@app.post('/api/v1/billing/invoices/{invoice_id}/mark-paid')
def billing_mark_paid(invoice_id: int, payload: PayIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    try:
        method, reference = rules.check_payment(payload.method, payload.reference)
    except rules.BillingError as exc:
        _refuse(exc)
    invoice = store.invoice_by_id(db, invoice_id)
    if invoice is None:
        raise HTTPException(404, 'Invoice not found')
    if invoice['status'] != 'open':
        raise HTTPException(409, 'This invoice is already paid.' if invoice['status'] == 'paid' else 'This invoice was cancelled (void).')
    now = store.now_utc()
    if not store.mark_paid(db, invoice_id, method, reference, user.id, now):
        raise HTTPException(409, 'This invoice is no longer open.')
    audit(db, 'billing.invoice_paid', actor=user, target_type='invoice', target_id=invoice_id, company_id=invoice['company_id'], request=request,
          detail={'number': invoice['number'], 'total': rules.text_money(invoice['total']), 'method': method})
    store.run_cycle(db, invoice['company_id'], now)
    view = store.company_view(db, invoice['company_id'], now, persist=False)
    db.commit()
    return view


@app.post('/api/v1/billing/invoices/{invoice_id}/void')
def billing_void_invoice(invoice_id: int, payload: VoidIn, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    try:
        reason = rules.check_reason(payload.reason)
    except rules.BillingError as exc:
        _refuse(exc)
    invoice = store.invoice_by_id(db, invoice_id)
    if invoice is None:
        raise HTTPException(404, 'Invoice not found')
    if invoice['status'] != 'open':
        raise HTTPException(409, 'Only an invoice that is still open can be cancelled.')
    if not store.void_invoice(db, invoice_id, reason, user.id):
        raise HTTPException(409, 'This invoice is no longer open.')
    audit(db, 'billing.invoice_void', actor=user, target_type='invoice', target_id=invoice_id, company_id=invoice['company_id'], request=request,
          detail={'number': invoice['number'], 'total': rules.text_money(invoice['total'])})
    view = store.company_view(db, invoice['company_id'], persist=False)
    db.commit()
    return view
