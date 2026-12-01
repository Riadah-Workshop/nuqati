"""Subscriptions on the database: read and write the three billing tables with plain statements (migration 0010).

The rules are in billing_logic.py and are the only place that decides anything; this module only fetches, stores and assembles. It is
imported by the routes (features/billing.py) and by the check that pauses changes for a company whose subscription has ended
(billing_gate.py), so it never imports the web application. Every statement is a plain text with bound values.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import text

from . import billing_logic as bl

_CONFIG = """SELECT enabled, enabled_since, currency, trial_days, price_per_vehicle_month, discount_quarterly_pct, discount_yearly_pct,
    tax_pct, grace_days, invoice_lead_days FROM billing_config WHERE id = 1"""
_CONFIG_SAVE = """INSERT INTO billing_config (id, enabled, enabled_since, currency, trial_days, price_per_vehicle_month, discount_quarterly_pct,
    discount_yearly_pct, tax_pct, grace_days, invoice_lead_days, updated_by, updated_at)
    VALUES (1, :enabled, :since, :currency, :trial, :price, :dq, :dy, :tax, :grace, :lead, :uid, CURRENT_TIMESTAMP)
    ON CONFLICT (id) DO UPDATE SET enabled = EXCLUDED.enabled, enabled_since = EXCLUDED.enabled_since, currency = EXCLUDED.currency,
        trial_days = EXCLUDED.trial_days, price_per_vehicle_month = EXCLUDED.price_per_vehicle_month,
        discount_quarterly_pct = EXCLUDED.discount_quarterly_pct, discount_yearly_pct = EXCLUDED.discount_yearly_pct,
        tax_pct = EXCLUDED.tax_pct, grace_days = EXCLUDED.grace_days, invoice_lead_days = EXCLUDED.invoice_lead_days,
        updated_by = EXCLUDED.updated_by, updated_at = EXCLUDED.updated_at"""
_SUB = """SELECT company_id, billing_period, trial_ends_at, cancel_at_period_end, canceled_at, exempt, price_per_vehicle_month, note
    FROM company_subscriptions WHERE company_id = :c"""
_SUB_CREATE = """INSERT INTO company_subscriptions (company_id, trial_ends_at) VALUES (:c, :trial) ON CONFLICT (company_id) DO NOTHING"""
_COMPANY_CREATED = "SELECT COALESCE(created_at, CURRENT_TIMESTAMP) FROM companies WHERE id = :c"
_VEHICLES = "SELECT count(*) FROM vehicles WHERE company_id = :c"
_INVOICES = """SELECT id, company_id, number, period_start, period_end, billing_period, vehicles, unit_price, months, discount_pct, subtotal,
    tax_pct, tax, total, currency, status, issued_at, due_at, paid_at, paid_method, paid_reference, void_reason
    FROM billing_invoices WHERE company_id = :c ORDER BY period_start DESC, id DESC"""
_INVOICE_ONE = """SELECT id, company_id, number, status, total, period_start, period_end FROM billing_invoices WHERE id = :id"""
_NEXT_ID = "SELECT nextval(pg_get_serial_sequence('billing_invoices', 'id'))"
_INVOICE_ADD = """INSERT INTO billing_invoices (id, company_id, number, period_start, period_end, billing_period, vehicles, unit_price, months,
    discount_pct, subtotal, tax_pct, tax, total, currency, status, issued_at, due_at, paid_at, paid_method)
    VALUES (:id, :c, :number, :ps, :pe, :bp, :v, :unit, :months, :disc, :subtotal, :taxp, :tax, :total, :cur, :status, :issued, :due,
    :paid_at, :paid_method) ON CONFLICT DO NOTHING RETURNING id"""
_MARK_PAID = """UPDATE billing_invoices SET status = 'paid', paid_at = :now, paid_method = :method, paid_reference = :ref, updated_by = :uid
    WHERE id = :id AND status = 'open' RETURNING id"""
_VOID = """UPDATE billing_invoices SET status = 'void', void_reason = :reason, updated_by = :uid WHERE id = :id AND status = 'open' RETURNING id"""
_VOID_NOT_STARTED = """UPDATE billing_invoices SET status = 'void', void_reason = :reason WHERE company_id = :c AND status = 'open'
    AND period_start > :now"""
_VOID_ALL_OPEN = """UPDATE billing_invoices SET status = 'void', void_reason = :reason WHERE company_id = :c AND status = 'open'"""
_SUB_PLAN = """UPDATE company_subscriptions SET billing_period = :p, updated_at = CURRENT_TIMESTAMP, updated_by = :uid WHERE company_id = :c"""
_SUB_CANCEL = """UPDATE company_subscriptions SET cancel_at_period_end = :flag, canceled_at = :at, updated_at = CURRENT_TIMESTAMP,
    updated_by = :uid WHERE company_id = :c"""
_SUB_ADMIN = """UPDATE company_subscriptions SET billing_period = :p, exempt = :exempt, price_per_vehicle_month = :price, note = :note,
    trial_ends_at = :trial, updated_at = CURRENT_TIMESTAMP, updated_by = :uid WHERE company_id = :c"""
_COMPANIES = "SELECT id, name FROM companies ORDER BY name, id"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------------------------------- settings

def load_config(db) -> bl.Config:
    row = db.execute(text(_CONFIG)).mappings().first()
    if row is None:
        return bl.Config()
    return bl.Config(enabled=bool(row["enabled"]), enabled_since=row["enabled_since"], currency=row["currency"], trial_days=row["trial_days"],
                     price_per_vehicle_month=row["price_per_vehicle_month"], discount_quarterly_pct=row["discount_quarterly_pct"],
                     discount_yearly_pct=row["discount_yearly_pct"], tax_pct=row["tax_pct"], grace_days=row["grace_days"],
                     invoice_lead_days=row["invoice_lead_days"])


def save_config(db, config: bl.Config, user_id: int | None) -> None:
    db.execute(text(_CONFIG_SAVE), {"enabled": config.enabled, "since": config.enabled_since, "currency": config.currency,
                                    "trial": config.trial_days, "price": config.price_per_vehicle_month, "dq": config.discount_quarterly_pct,
                                    "dy": config.discount_yearly_pct, "tax": config.tax_pct, "grace": config.grace_days,
                                    "lead": config.invoice_lead_days, "uid": user_id})


def config_json(config: bl.Config) -> dict:
    return {"enabled": config.enabled, "enabled_since": None if config.enabled_since is None else bl.aware(config.enabled_since).isoformat(),
            "currency": config.currency, "trial_days": config.trial_days, "price_per_vehicle_month": bl.text_money(config.price_per_vehicle_month),
            "discount_quarterly_pct": bl.text_money(config.discount_quarterly_pct), "discount_yearly_pct": bl.text_money(config.discount_yearly_pct),
            "tax_pct": bl.text_money(config.tax_pct), "grace_days": config.grace_days, "invoice_lead_days": config.invoice_lead_days}


# ---------------------------------------------------------------------------------------------------- one company

def vehicle_count(db, company_id: int) -> int:
    return int(db.execute(text(_VEHICLES), {"c": company_id}).scalar_one())


def load_sub_row(db, company_id: int):
    return db.execute(text(_SUB), {"c": company_id}).mappings().first()


def ensure_sub_row(db, company_id: int, config: bl.Config, now: datetime):
    """The subscription row of a company; made now, with its trial, the first time it is needed."""
    row = load_sub_row(db, company_id)
    if row is None:
        created = db.execute(text(_COMPANY_CREATED), {"c": company_id}).scalar_one()
        db.execute(text(_SUB_CREATE), {"c": company_id, "trial": bl.trial_end(created, config, now)})
        row = load_sub_row(db, company_id)
    return row


def to_sub(row) -> bl.Sub:
    return bl.Sub(trial_ends_at=row["trial_ends_at"], billing_period=row["billing_period"], cancel_at_period_end=bool(row["cancel_at_period_end"]),
                  exempt=bool(row["exempt"]), price_per_vehicle_month=row["price_per_vehicle_month"])


def virtual_sub(db, company_id: int, config: bl.Config, now: datetime) -> bl.Sub:
    """What the row would be if it existed, for a read that must not write."""
    created = db.execute(text(_COMPANY_CREATED), {"c": company_id}).scalar_one_or_none()
    return bl.Sub(trial_ends_at=bl.trial_end(created or now, config, now))


def load_invoice_rows(db, company_id: int) -> list[dict]:
    return [dict(row) for row in db.execute(text(_INVOICES), {"c": company_id}).mappings().all()]


def to_invoices(rows: list[dict]) -> list[bl.Invoice]:
    return [bl.Invoice(period_start=r["period_start"], period_end=r["period_end"], status=r["status"], total=r["total"], due_at=r["due_at"])
            for r in rows]


def standing_of_company(db, company_id: int, now: datetime | None = None) -> bl.Standing:
    """Where a company stands, read only (the check on every change by a manager)."""
    now = now or now_utc()
    config = load_config(db)
    if not config.enabled:
        return bl.Standing("disabled", False)
    row = load_sub_row(db, company_id)
    sub = to_sub(row) if row is not None else virtual_sub(db, company_id, config, now)
    return bl.standing(config, sub, to_invoices(load_invoice_rows(db, company_id)), now)


def issue_invoice(db, company_id: int, config: bl.Config, sub_row, start: datetime, end: datetime, now: datetime):
    """Issue the invoice of one period for the vehicles the company has now. Nothing is added if the period already has a live invoice
    (two requests at once). An invoice of 0.00 is paid at once ("no_charge")."""
    result = bl.quote(config, vehicle_count(db, company_id), sub_row["billing_period"], sub_row["price_per_vehicle_month"])
    new_id = int(db.execute(text(_NEXT_ID)).scalar_one())
    free = result.total == 0
    db.execute(text(_INVOICE_ADD), {
        "id": new_id, "c": company_id, "number": bl.invoice_number(now, new_id), "ps": start, "pe": end, "bp": result.billing_period,
        "v": result.vehicles, "unit": result.unit_price, "months": result.months, "disc": result.discount_pct, "subtotal": result.subtotal,
        "taxp": result.tax_pct, "tax": result.tax, "total": result.total, "cur": result.currency, "status": "paid" if free else "open",
        "issued": now, "due": bl.due_date(start, now), "paid_at": now if free else None, "paid_method": "no_charge" if free else None})
    return new_id


def run_cycle(db, company_id: int, now: datetime | None = None):
    """Make the subscription row if it is missing and issue the invoice that is due, if any. Safe to call again and again."""
    now = now or now_utc()
    config = load_config(db)
    if not config.enabled:
        return None
    row = ensure_sub_row(db, company_id, config, now)
    rows = load_invoice_rows(db, company_id)
    period = bl.next_invoice_period(config, to_sub(row), to_invoices(rows), now)
    if period is None:
        return None
    return issue_invoice(db, company_id, config, row, period[0], period[1], now)


# ---------------------------------------------------------------------------------------------------- changes

def set_plan(db, company_id: int, billing_period: str, user_id: int, now: datetime) -> None:
    """Choose monthly, quarterly or yearly. An invoice that has not started yet and is still open is voided: the next run issues it again
    for the new period. Anything already paid, or already started, stays."""
    db.execute(text(_SUB_PLAN), {"p": billing_period, "uid": user_id, "c": company_id})
    db.execute(text(_VOID_NOT_STARTED), {"reason": "billing period changed", "c": company_id, "now": now})


def set_cancel(db, company_id: int, cancel: bool, user_id: int, now: datetime) -> None:
    db.execute(text(_SUB_CANCEL), {"flag": cancel, "at": now if cancel else None, "uid": user_id, "c": company_id})
    if cancel:
        db.execute(text(_VOID_NOT_STARTED), {"reason": "subscription ended by the company", "c": company_id, "now": now})


def set_admin_fields(db, company_id: int, fields: dict, user_id: int) -> None:
    db.execute(text(_SUB_ADMIN), {"p": fields["billing_period"], "exempt": fields["exempt"], "price": fields["price"], "note": fields["note"],
                                  "trial": fields["trial_ends_at"], "uid": user_id, "c": company_id})
    if fields.get("void_open"):
        db.execute(text(_VOID_ALL_OPEN), {"reason": "trial or start date changed", "c": company_id})


def invoice_by_id(db, invoice_id: int):
    return db.execute(text(_INVOICE_ONE), {"id": invoice_id}).mappings().first()


def mark_paid(db, invoice_id: int, method: str, reference: str | None, user_id: int, now: datetime) -> bool:
    return db.execute(text(_MARK_PAID), {"id": invoice_id, "now": now, "method": method, "ref": reference, "uid": user_id}).first() is not None


def void_invoice(db, invoice_id: int, reason: str, user_id: int) -> bool:
    return db.execute(text(_VOID), {"id": invoice_id, "reason": reason, "uid": user_id}).first() is not None


def company_names(db) -> list[tuple[int, str]]:
    return [(int(r["id"]), r["name"]) for r in db.execute(text(_COMPANIES)).mappings().all()]


# ---------------------------------------------------------------------------------------------------- what the screens get

def invoice_json(row: dict, now: datetime) -> dict:
    def stamp(moment):
        return None if moment is None else bl.aware(moment).isoformat()
    return {"id": row["id"], "company_id": row["company_id"], "number": row["number"], "status": row["status"],
            "period_start": stamp(row["period_start"]), "period_end": stamp(row["period_end"]), "billing_period": row["billing_period"],
            "vehicles": row["vehicles"], "unit_price": bl.text_money(row["unit_price"]), "months": row["months"],
            "discount_pct": bl.text_money(row["discount_pct"]), "subtotal": bl.text_money(row["subtotal"]), "tax_pct": bl.text_money(row["tax_pct"]),
            "tax": bl.text_money(row["tax"]), "total": bl.text_money(row["total"]), "currency": row["currency"], "issued_at": stamp(row["issued_at"]),
            "due_at": stamp(row["due_at"]), "paid_at": stamp(row["paid_at"]), "paid_method": row["paid_method"],
            "paid_reference": row["paid_reference"], "void_reason": row["void_reason"],
            "overdue": row["status"] == "open" and bl.aware(row["due_at"]) <= bl.aware(now)}


def company_view(db, company_id: int, now: datetime | None = None, *, persist: bool = True) -> dict:
    """Everything the billing page of one company shows. With `persist` the subscription row is made and the invoice that is due is issued."""
    now = now or now_utc()
    config = load_config(db)
    if not config.enabled:
        return {"enabled": False, "status": "disabled", "locked": False, "currency": config.currency}
    if persist:
        run_cycle(db, company_id, now)
        row = ensure_sub_row(db, company_id, config, now)
        sub = to_sub(row)
    else:
        row = load_sub_row(db, company_id)
        sub = to_sub(row) if row is not None else virtual_sub(db, company_id, config, now)
    rows = load_invoice_rows(db, company_id)
    state = bl.standing(config, sub, to_invoices(rows), now)
    vehicles = vehicle_count(db, company_id)
    own_price = sub.price_per_vehicle_month
    unit = config.price_per_vehicle_month if own_price is None else own_price
    open_invoice = next((r for r in rows if r["status"] == "open"), None)
    return {"enabled": True, **state.as_json(), "billing_period": sub.billing_period, "cancel_at_period_end": sub.cancel_at_period_end,
            "exempt": sub.exempt, "vehicles": vehicles, "currency": config.currency, "unit_price": bl.text_money(unit),
            "has_own_price": own_price is not None, "tax_pct": bl.text_money(config.tax_pct), "grace_days": config.grace_days,
            "quotes": {name: bl.quote(config, vehicles, name, own_price).as_json() for name in bl.PERIODS},
            "open_invoice": None if open_invoice is None else invoice_json(open_invoice, now)}

