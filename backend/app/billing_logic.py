"""The rules of subscriptions, with no web framework and no database: prices, periods, the trial, and where a company stands.

A company pays a price per vehicle per month. It chooses to pay for 1 month (monthly), 3 months (quarterly) or 12 months (yearly) at a
time, and the longer periods can have a discount that the super administrator sets. An invoice is issued a few days before its period
starts, for the vehicles the company has on that day. The super administrator marks it paid when the money arrives (a card gateway can
call the same step later).

Where a company stands is always worked out from what is stored (the trial end, the invoices, the settings) and the time now, never kept
as a status that a job has to update, so it is right even when nothing ran in between.

    disabled   billing is switched off: nothing is checked, nothing is blocked
    exempt     free of charge (set by the super administrator): nothing is blocked
    trialing   the trial has not ended
    active     a paid invoice covers today
    past_due   the paid time ended (or the trial did) but the grace days have not: everything still works, a notice is shown
    locked     the grace days are over: the managers of the company can look at everything and change nothing (billing excepted)
    canceled   the company asked to end the subscription and the time it paid for is over: the same as locked, with its own words

The driver apps are never locked: a driver keeps recording trips and events whatever the company owes.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PERIODS = ("monthly", "quarterly", "yearly")
PERIOD_MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}
INVOICE_STATUSES = ("open", "paid", "void")
PAYMENT_METHODS = ("bank_transfer", "cash", "card", "other")
STATUSES = ("disabled", "exempt", "trialing", "active", "past_due", "locked", "canceled")

MAX_PRICE = Decimal("100000")
MAX_DISCOUNT = Decimal("90")
MAX_TAX = Decimal("50")
CENT = Decimal("0.01")
DAY = timedelta(days=1)


class BillingError(ValueError):
    """A refusal with a plain sentence for the person (never repeats what they sent)."""


# ---------------------------------------------------------------------------------------------------- numbers

def money(value) -> Decimal:
    """A non-negative amount with two decimals (half up), from a number or a text such as "12.5"."""
    if isinstance(value, bool) or value is None:
        raise BillingError("Enter an amount.")
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise BillingError("Enter an amount such as 12.50.") from None
    if not amount.is_finite():
        raise BillingError("Enter an amount such as 12.50.")
    if amount < 0:
        raise BillingError("An amount cannot be negative.")
    if amount > Decimal("1000000000"):
        raise BillingError("That amount is too large.")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def percentage(value, maximum: Decimal, what: str) -> Decimal:
    try:
        number = money(value)
    except BillingError:
        raise BillingError(f"Enter {what} as a number from 0 to {maximum}.") from None
    if number > maximum:
        raise BillingError(f"{what[0].upper()}{what[1:]} cannot be more than {maximum}.")
    return number


def whole_days(value, low: int, high: int, what: str) -> int:
    if isinstance(value, bool):
        raise BillingError(f"Enter {what} as a whole number from {low} to {high}.")
    if isinstance(value, float):
        if not value.is_integer():
            raise BillingError(f"Enter {what} as a whole number from {low} to {high}.")
        value = int(value)
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise BillingError(f"Enter {what} as a whole number from {low} to {high}.") from None
    if not low <= number <= high:
        raise BillingError(f"Enter {what} as a whole number from {low} to {high}.")
    return number


def text_money(value: Decimal) -> str:
    return f"{value.quantize(CENT, rounding=ROUND_HALF_UP):.2f}"


# ---------------------------------------------------------------------------------------------------- settings

@dataclass(frozen=True)
class Config:
    enabled: bool = False
    enabled_since: datetime | None = None
    currency: str = "SAR"
    trial_days: int = 14
    price_per_vehicle_month: Decimal = Decimal("0.00")
    discount_quarterly_pct: Decimal = Decimal("0.00")
    discount_yearly_pct: Decimal = Decimal("0.00")
    tax_pct: Decimal = Decimal("0.00")
    grace_days: int = 7
    invoice_lead_days: int = 7


def clean_config_changes(changes: dict) -> dict:
    """The fields the super administrator sent, checked and in their stored form. Anything not sent stays as it is."""
    out: dict = {}
    for key, value in changes.items():
        if value is None:
            continue
        if key == "enabled":
            if not isinstance(value, bool):
                raise BillingError("Billing is either on or off.")
            out[key] = value
        elif key == "currency":
            code = str(value).strip().upper()
            if len(code) != 3 or not code.isascii() or not code.isalpha():
                raise BillingError("The currency is a three-letter code such as SAR.")
            out[key] = code
        elif key == "trial_days":
            out[key] = whole_days(value, 0, 365, "the trial days")
        elif key == "price_per_vehicle_month":
            price = money(value)
            if price > MAX_PRICE:
                raise BillingError(f"The price of one vehicle for one month cannot be more than {MAX_PRICE}.")
            out[key] = price
        elif key == "discount_quarterly_pct":
            out[key] = percentage(value, MAX_DISCOUNT, "the discount for three months")
        elif key == "discount_yearly_pct":
            out[key] = percentage(value, MAX_DISCOUNT, "the discount for a year")
        elif key == "tax_pct":
            out[key] = percentage(value, MAX_TAX, "the tax")
        elif key == "grace_days":
            out[key] = whole_days(value, 0, 90, "the grace days")
        elif key == "invoice_lead_days":
            out[key] = whole_days(value, 0, 60, "the days before a period that its invoice is issued")
        else:
            raise BillingError("That setting does not exist.")
    return out


def apply_config_changes(config: Config, changes: dict, now: datetime) -> Config:
    """The settings after the changes. The first time billing is switched on is remembered, and never moved."""
    new = replace(config, **changes)
    if new.enabled and new.enabled_since is None:
        new = replace(new, enabled_since=now)
    return new


# ---------------------------------------------------------------------------------------------------- time

def aware(moment: datetime) -> datetime:
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)


def add_months(moment: datetime, months: int) -> datetime:
    """The same day and time `months` later; a day that the month does not have (31 January + 1 month) becomes the last day."""
    index = moment.year * 12 + (moment.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def trial_end(company_created_at: datetime, config: Config, now: datetime) -> datetime:
    """When the trial of a company ends: its length after the later of the day the company was made and the day billing was first
    switched on (a company that existed before billing is not charged for the time before it)."""
    start = aware(company_created_at)
    if config.enabled_since is not None and aware(config.enabled_since) > start:
        start = aware(config.enabled_since)
    elif config.enabled_since is None and now > start:
        start = aware(now)
    return start + timedelta(days=config.trial_days)


# ---------------------------------------------------------------------------------------------------- prices

@dataclass(frozen=True)
class Quote:
    billing_period: str
    months: int
    vehicles: int
    unit_price: Decimal
    discount_pct: Decimal
    subtotal: Decimal
    tax_pct: Decimal
    tax: Decimal
    total: Decimal
    currency: str

    def as_json(self) -> dict:
        return {"billing_period": self.billing_period, "months": self.months, "vehicles": self.vehicles,
                "unit_price": text_money(self.unit_price), "discount_pct": text_money(self.discount_pct),
                "subtotal": text_money(self.subtotal), "tax_pct": text_money(self.tax_pct), "tax": text_money(self.tax),
                "total": text_money(self.total), "currency": self.currency}


def discount_for(config: Config, billing_period: str) -> Decimal:
    if billing_period == "quarterly":
        return config.discount_quarterly_pct
    if billing_period == "yearly":
        return config.discount_yearly_pct
    return Decimal("0.00")


def quote(config: Config, vehicles: int, billing_period: str, unit_price: Decimal | None = None) -> Quote:
    """What `vehicles` vehicles cost for one billing period. `unit_price` is the price of one vehicle for one month when this company
    has its own; otherwise the general one is used."""
    if billing_period not in PERIOD_MONTHS:
        raise BillingError("Choose monthly, quarterly or yearly.")
    if vehicles < 0:
        raise BillingError("The number of vehicles cannot be negative.")
    unit = config.price_per_vehicle_month if unit_price is None else unit_price
    months = PERIOD_MONTHS[billing_period]
    discount = discount_for(config, billing_period)
    subtotal = (unit * vehicles * months * (Decimal(100) - discount) / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)
    tax = (subtotal * config.tax_pct / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)
    return Quote(billing_period, months, vehicles, unit, discount, subtotal, config.tax_pct, tax, subtotal + tax, config.currency)


# ---------------------------------------------------------------------------------------------------- where a company stands

@dataclass(frozen=True)
class Sub:
    trial_ends_at: datetime
    billing_period: str = "monthly"
    cancel_at_period_end: bool = False
    exempt: bool = False
    price_per_vehicle_month: Decimal | None = None


@dataclass(frozen=True)
class Invoice:
    period_start: datetime
    period_end: datetime
    status: str          # open, paid, void
    total: Decimal = Decimal("0.00")
    due_at: datetime | None = None


@dataclass(frozen=True)
class Standing:
    status: str
    locked: bool
    trial_ends_at: datetime | None = None
    paid_until: datetime | None = None
    grace_ends_at: datetime | None = None
    days_left: int | None = None

    def as_json(self) -> dict:
        def stamp(moment):
            return None if moment is None else aware(moment).isoformat()
        return {"status": self.status, "locked": self.locked, "trial_ends_at": stamp(self.trial_ends_at),
                "paid_until": stamp(self.paid_until), "grace_ends_at": stamp(self.grace_ends_at), "days_left": self.days_left}


def days_until(moment: datetime, now: datetime) -> int:
    """Whole days left, rounded up (a trial that ends in 2 hours has 1 day left); 0 when it is over."""
    seconds = (aware(moment) - aware(now)).total_seconds()
    return 0 if seconds <= 0 else int(-(-seconds // 86400))


def standing(config: Config, sub: Sub, invoices: list[Invoice], now: datetime) -> Standing:
    """Where the company stands at `now`. Only the stored facts are used."""
    now = aware(now)
    if not config.enabled:
        return Standing("disabled", False)
    if sub.exempt:
        return Standing("exempt", False)
    trial = aware(sub.trial_ends_at)
    paid = [i for i in invoices if i.status == "paid"]
    covering = [i for i in paid if aware(i.period_start) <= now < aware(i.period_end)]
    ended = [aware(i.period_end) for i in paid if aware(i.period_end) <= now]
    paid_until = max([aware(i.period_end) for i in paid] + [trial])
    if now < trial:
        return Standing("trialing", False, trial_ends_at=trial, paid_until=paid_until, days_left=days_until(trial, now))
    if covering:
        until = max(aware(i.period_end) for i in covering)
        # a paid invoice for the next period, already paid, extends the cover without a gap
        for nxt in sorted(paid, key=lambda i: aware(i.period_start)):
            if aware(nxt.period_start) <= until < aware(nxt.period_end):
                until = aware(nxt.period_end)
        return Standing("active", False, trial_ends_at=trial, paid_until=until, days_left=days_until(until, now))
    last_cover = max(ended + [trial])
    if sub.cancel_at_period_end:
        return Standing("canceled", True, trial_ends_at=trial, paid_until=last_cover)
    grace_end = last_cover + timedelta(days=config.grace_days)
    if now < grace_end:
        return Standing("past_due", False, trial_ends_at=trial, paid_until=last_cover, grace_ends_at=grace_end,
                        days_left=days_until(grace_end, now))
    return Standing("locked", True, trial_ends_at=trial, paid_until=last_cover, grace_ends_at=grace_end)


def next_invoice_period(config: Config, sub: Sub, invoices: list[Invoice], now: datetime) -> tuple[datetime, datetime] | None:
    """The period that should be invoiced now, or None. One invoice at a time: nothing is issued while an invoice is still open (a
    company that does not pay is not given more invoices), nor once the subscription is set to end, nor while billing is off."""
    now = aware(now)
    if not config.enabled or sub.exempt or sub.cancel_at_period_end:
        return None
    live = sorted((i for i in invoices if i.status != "void"), key=lambda i: aware(i.period_start))
    if any(i.status == "open" for i in live):
        return None
    start = aware(sub.trial_ends_at)
    if live:
        start = max(start, max(aware(i.period_end) for i in live))
    if now < start - timedelta(days=config.invoice_lead_days):
        return None
    months = PERIOD_MONTHS[sub.billing_period]
    end = add_months(start, months)
    # a period that is already over is not invoiced (the company was locked during it): the invoice is for the period that holds today
    for _ in range(1200):
        if end > now:
            break
        start, end = end, add_months(end, months)
    return start, end


def due_date(period_start: datetime, now: datetime) -> datetime:
    """An invoice is due when its period starts (or at once when it is issued late)."""
    return max(aware(period_start), aware(now))


# ---------------------------------------------------------------------------------------------------- payments and changes

def check_payment(method: str, reference: str | None) -> tuple[str, str | None]:
    if method not in PAYMENT_METHODS:
        raise BillingError("Choose how it was paid: bank transfer, cash, card or other.")
    ref = (reference or "").strip()
    if len(ref) > 120:
        raise BillingError("The payment reference can be 120 characters at most.")
    if any(ord(c) < 32 for c in ref):
        raise BillingError("The payment reference can only be plain text.")
    return method, ref or None


def check_reason(reason: str | None) -> str:
    text = (reason or "").strip()
    if not text:
        raise BillingError("Give a reason (a few words).")
    if len(text) > 200:
        raise BillingError("The reason can be 200 characters at most.")
    if any(ord(c) < 32 for c in text):
        raise BillingError("The reason can only be plain text.")
    return text


def check_period(billing_period: str) -> str:
    if billing_period not in PERIOD_MONTHS:
        raise BillingError("Choose monthly, quarterly or yearly.")
    return billing_period


def check_note(note: str | None) -> str:
    text = (note or "").strip()
    if len(text) > 300:
        raise BillingError("The note can be 300 characters at most.")
    if any(ord(c) < 32 for c in text):
        raise BillingError("The note can only be plain text.")
    return text


def invoice_number(issued_at: datetime, invoice_id: int) -> str:
    return f"NQ-{aware(issued_at).year}-{invoice_id:06d}"


LOCKED_MESSAGE = ("The subscription of this company has ended, so changes are paused. Viewing still works and the drivers' apps keep "
                  "recording. Open Billing to renew.")
