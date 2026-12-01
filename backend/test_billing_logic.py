"""Subscriptions: the rules with no web framework and no database (app/billing_logic.py).

Where a company stands, which period is invoiced, what a period costs and what a super administrator may set are all worked out from
plain values here, so every case below is a fixed date and a fixed number.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from app import billing_logic as bl

UTC = timezone.utc
D = Decimal


def at(year, month, day, hour=12):
    return datetime(year, month, day, hour, tzinfo=UTC)


CONFIG = bl.Config(enabled=True, enabled_since=at(2027, 1, 1), currency="SAR", trial_days=14, price_per_vehicle_month=D("20.00"),
                   discount_quarterly_pct=D("5.00"), discount_yearly_pct=D("15.00"), tax_pct=D("15.00"), grace_days=7,
                   invoice_lead_days=7)
TRIAL_END = at(2027, 2, 1)
SUB = bl.Sub(trial_ends_at=TRIAL_END)


def invoice(start, end, status="open", total="100.00"):
    return bl.Invoice(period_start=start, period_end=end, status=status, total=D(total))


# ---- amounts ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("given,expected", [("12.5", "12.50"), (12, "12.00"), (12.345, "12.35"), ("12.344", "12.34"), ("0", "0.00"),
                                            (D("7.005"), "7.01"), (" 3 ", "3.00")])
def test_an_amount_has_two_decimals_and_rounds_half_up(given, expected):
    assert str(bl.money(given)) == expected


@pytest.mark.parametrize("given", [-1, "-0.01", "abc", "", None, True, "NaN", "Infinity", "1e999"])
def test_a_bad_amount_is_refused_in_words(given):
    with pytest.raises(bl.BillingError) as raised:
        bl.money(given)
    assert str(raised.value) and "Decimal" not in str(raised.value)


def test_the_quote_of_a_period_is_vehicles_times_price_times_months_less_the_discount_plus_tax():
    one = bl.quote(CONFIG, 10, "monthly")
    assert (one.months, one.discount_pct, str(one.subtotal), str(one.tax), str(one.total)) == (1, D("0.00"), "200.00", "30.00", "230.00")
    quarter = bl.quote(CONFIG, 10, "quarterly")
    assert (quarter.months, str(quarter.subtotal), str(quarter.total)) == (3, "570.00", "655.50")      # 10 x 20 x 3 = 600, less 5 %
    year = bl.quote(CONFIG, 10, "yearly")
    assert (year.months, str(year.subtotal), str(year.tax), str(year.total)) == (12, "2040.00", "306.00", "2346.00")   # 2400 less 15 %


def test_the_quote_uses_the_price_of_the_company_when_it_has_one_and_charges_nothing_for_no_vehicles():
    own = bl.quote(CONFIG, 3, "monthly", unit_price=D("12.50"))
    assert (str(own.unit_price), str(own.subtotal)) == ("12.50", "37.50")
    empty = bl.quote(CONFIG, 0, "yearly")
    assert (str(empty.subtotal), str(empty.tax), str(empty.total)) == ("0.00", "0.00", "0.00")
    free = bl.quote(CONFIG, 5, "monthly", unit_price=D("0.00"))
    assert str(free.total) == "0.00"


def test_rounding_happens_once_on_the_subtotal_and_once_on_the_tax():
    config = bl.Config(enabled=True, price_per_vehicle_month=D("0.33"), tax_pct=D("15.00"))
    result = bl.quote(config, 7, "monthly")          # 7 x 0.33 = 2.31, tax 0.3465 -> 0.35
    assert (str(result.subtotal), str(result.tax), str(result.total)) == ("2.31", "0.35", "2.66")


def test_a_bad_period_or_a_negative_count_is_refused():
    with pytest.raises(bl.BillingError):
        bl.quote(CONFIG, 1, "weekly")
    with pytest.raises(bl.BillingError):
        bl.quote(CONFIG, -1, "monthly")


def test_the_quote_has_the_same_words_for_the_screens():
    assert bl.quote(CONFIG, 2, "quarterly").as_json() == {
        "billing_period": "quarterly", "months": 3, "vehicles": 2, "unit_price": "20.00", "discount_pct": "5.00", "subtotal": "114.00",
        "tax_pct": "15.00", "tax": "17.10", "total": "131.10", "currency": "SAR"}


# ---- dates -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("start,months,expected", [
    (at(2027, 1, 31), 1, at(2027, 2, 28)), (at(2028, 1, 31), 1, at(2028, 2, 29)), (at(2027, 12, 31), 1, at(2028, 1, 31)),
    (at(2027, 3, 15), 12, at(2028, 3, 15)), (at(2027, 11, 30), 3, at(2028, 2, 29)), (at(2027, 5, 31), 1, at(2027, 6, 30)),
    (at(2027, 1, 1), 0, at(2027, 1, 1))])
def test_adding_months_keeps_the_day_or_takes_the_last_day_of_a_shorter_month(start, months, expected):
    assert bl.add_months(start, months) == expected


def test_the_trial_starts_when_the_company_was_made_or_when_billing_was_first_switched_on_whichever_is_later():
    old_company = bl.trial_end(at(2026, 6, 1), CONFIG, at(2027, 3, 1))
    assert old_company == at(2027, 1, 15), "a company that existed before billing: the trial runs from the day billing started"
    new_company = bl.trial_end(at(2027, 3, 1), CONFIG, at(2027, 3, 2))
    assert new_company == at(2027, 3, 15), "a company made after: the trial runs from the day it was made"
    assert bl.trial_end(at(2027, 3, 1), bl.replace(CONFIG, trial_days=0), at(2027, 3, 1)) == at(2027, 3, 1), "no trial at all"


def test_a_naive_date_is_read_as_utc():
    assert bl.aware(datetime(2027, 1, 1, 12)) == at(2027, 1, 1)


# ---- where a company stands ------------------------------------------------------------------------------------------

def stand(now, invoices=(), sub=SUB, config=CONFIG):
    return bl.standing(config, sub, list(invoices), now)


def test_billing_switched_off_blocks_nothing_whatever_else_is_true():
    off = bl.replace(CONFIG, enabled=False)
    result = stand(at(2030, 1, 1), config=off)
    assert (result.status, result.locked) == ("disabled", False)


def test_a_free_company_is_never_blocked():
    result = stand(at(2030, 1, 1), sub=bl.replace(SUB, exempt=True))
    assert (result.status, result.locked) == ("exempt", False)


def test_during_the_trial_and_its_last_hours():
    result = stand(at(2027, 1, 20))
    assert (result.status, result.locked, result.days_left) == ("trialing", False, 12)     # 1 Feb 12:00 less 20 Jan 12:00
    last = stand(TRIAL_END - timedelta(hours=2))
    assert (last.status, last.days_left) == ("trialing", 1), "part of a day counts as a day"


def test_after_the_trial_without_payment_the_company_is_past_due_for_the_grace_days_and_then_locked():
    first_day = stand(TRIAL_END)
    assert (first_day.status, first_day.locked, first_day.days_left) == ("past_due", False, 7)
    assert first_day.grace_ends_at == at(2027, 2, 8)
    inside = stand(at(2027, 2, 8, 11))
    assert (inside.status, inside.locked) == ("past_due", False)
    outside = stand(at(2027, 2, 8))
    assert (outside.status, outside.locked, outside.days_left) == ("locked", True, None)


def test_zero_grace_days_lock_at_once():
    result = stand(TRIAL_END, config=bl.replace(CONFIG, grace_days=0))
    assert (result.status, result.locked) == ("locked", True)


def test_a_paid_invoice_makes_the_company_active_until_the_end_of_its_period():
    paid = invoice(TRIAL_END, at(2027, 3, 1), "paid")
    result = stand(at(2027, 2, 15), [paid])
    assert (result.status, result.locked, result.paid_until, result.days_left) == ("active", False, at(2027, 3, 1), 14)


def test_an_invoice_that_is_only_open_or_void_gives_no_cover():
    for status in ("open", "void"):
        assert stand(at(2027, 2, 5), [invoice(TRIAL_END, at(2027, 3, 1), status)]).status == "past_due"
        assert stand(at(2027, 2, 15), [invoice(TRIAL_END, at(2027, 3, 1), status)]).status == "locked"


def test_paying_the_next_period_early_extends_the_cover_without_a_gap():
    first = invoice(TRIAL_END, at(2027, 3, 1), "paid")
    second = invoice(at(2027, 3, 1), at(2027, 4, 1), "paid")
    result = stand(at(2027, 2, 15), [first, second])
    assert result.paid_until == at(2027, 4, 1)


def test_when_the_paid_time_ends_the_grace_days_count_from_its_end_not_from_the_trial():
    paid = invoice(TRIAL_END, at(2027, 3, 1), "paid")
    assert stand(at(2027, 3, 5), [paid]).status == "past_due"
    assert stand(at(2027, 3, 5), [paid]).grace_ends_at == at(2027, 3, 8)
    assert stand(at(2027, 3, 9), [paid]).status == "locked"


def test_paying_later_for_a_period_that_started_late_gives_cover_from_then_not_from_the_old_end():
    restart = invoice(at(2027, 5, 1), at(2027, 6, 1), "paid")      # the company was locked, then started again on 1 May
    assert stand(at(2027, 4, 20), [restart]).status == "locked"
    assert stand(at(2027, 5, 10), [restart]).status == "active"


def test_a_company_that_cancelled_keeps_what_it_paid_for_and_is_then_closed_without_grace():
    cancelled = bl.replace(SUB, cancel_at_period_end=True)
    paid = invoice(TRIAL_END, at(2027, 3, 1), "paid")
    assert stand(at(2027, 2, 20), [paid], sub=cancelled).status == "active"
    after = stand(at(2027, 3, 2), [paid], sub=cancelled)
    assert (after.status, after.locked) == ("canceled", True)
    in_trial = stand(at(2027, 2, 10), sub=cancelled)
    assert (in_trial.status, in_trial.locked) == ("canceled", True), "cancelled during the trial: closed when the trial ends"
    before_trial_end = stand(at(2027, 1, 20), sub=cancelled)
    assert before_trial_end.status == "trialing"


def test_the_standing_has_the_same_words_for_the_screens():
    result = stand(at(2027, 1, 20)).as_json()
    assert result == {"status": "trialing", "locked": False, "trial_ends_at": "2027-02-01T12:00:00+00:00",
                      "paid_until": "2027-02-01T12:00:00+00:00", "grace_ends_at": None, "days_left": 12}


# ---- which period is invoiced ----------------------------------------------------------------------------------------

def test_nothing_is_invoiced_before_the_lead_days_and_the_first_invoice_starts_when_the_trial_ends():
    assert bl.next_invoice_period(CONFIG, SUB, [], at(2027, 1, 24)) is None
    assert bl.next_invoice_period(CONFIG, SUB, [], at(2027, 1, 25)) == (TRIAL_END, at(2027, 3, 1))


def test_the_period_follows_the_billing_period_the_company_chose():
    quarterly = bl.replace(SUB, billing_period="quarterly")
    yearly = bl.replace(SUB, billing_period="yearly")
    assert bl.next_invoice_period(CONFIG, quarterly, [], at(2027, 1, 30)) == (TRIAL_END, at(2027, 5, 1))
    assert bl.next_invoice_period(CONFIG, yearly, [], at(2027, 1, 30)) == (TRIAL_END, at(2028, 2, 1))


def test_the_next_invoice_follows_the_last_one_and_only_when_nothing_is_open():
    paid = invoice(TRIAL_END, at(2027, 3, 1), "paid")
    assert bl.next_invoice_period(CONFIG, SUB, [paid], at(2027, 2, 10)) is None, "too early: more than 7 days before 1 March"
    assert bl.next_invoice_period(CONFIG, SUB, [paid], at(2027, 2, 22)) == (at(2027, 3, 1), at(2027, 4, 1))
    open_one = invoice(at(2027, 3, 1), at(2027, 4, 1), "open")
    assert bl.next_invoice_period(CONFIG, SUB, [paid, open_one], at(2027, 3, 20)) is None, "a company that does not pay gets no more invoices"


def test_a_voided_invoice_is_ignored_and_its_period_can_be_invoiced_again():
    voided = invoice(TRIAL_END, at(2027, 3, 1), "void")
    assert bl.next_invoice_period(CONFIG, SUB, [voided], at(2027, 1, 30)) == (TRIAL_END, at(2027, 3, 1))


def test_no_invoice_when_billing_is_off_the_company_is_free_or_the_subscription_ends():
    for config, sub in ((bl.replace(CONFIG, enabled=False), SUB), (CONFIG, bl.replace(SUB, exempt=True)),
                        (CONFIG, bl.replace(SUB, cancel_at_period_end=True))):
        assert bl.next_invoice_period(config, sub, [], at(2027, 2, 1)) is None


def test_periods_that_are_already_over_are_not_invoiced_only_the_one_that_holds_today():
    # nobody looked for four months after the trial: the company was locked meanwhile, so the invoice is for the period that holds today
    assert bl.next_invoice_period(CONFIG, SUB, [], at(2027, 6, 10)) == (at(2027, 6, 1), at(2027, 7, 1))
    quarterly = bl.replace(SUB, billing_period="quarterly")
    assert bl.next_invoice_period(CONFIG, quarterly, [], at(2027, 6, 10)) == (at(2027, 5, 1), at(2027, 8, 1))


def test_a_trial_that_is_extended_moves_the_first_period():
    longer = bl.replace(SUB, trial_ends_at=at(2027, 2, 15))
    assert bl.next_invoice_period(CONFIG, longer, [], at(2027, 2, 1)) is None
    assert bl.next_invoice_period(CONFIG, longer, [], at(2027, 2, 9)) == (at(2027, 2, 15), at(2027, 3, 15))


def test_a_restart_after_a_lock_invoices_from_the_new_trial_end_not_from_the_old_paid_period():
    old_paid = invoice(TRIAL_END, at(2027, 3, 1), "paid")
    restarted = bl.replace(SUB, trial_ends_at=at(2027, 5, 10))
    assert bl.next_invoice_period(CONFIG, restarted, [old_paid], at(2027, 5, 10)) == (at(2027, 5, 10), at(2027, 6, 10))


def test_the_due_date_is_the_start_of_the_period_or_now_when_it_is_issued_late():
    assert bl.due_date(at(2027, 3, 1), at(2027, 2, 22)) == at(2027, 3, 1)
    assert bl.due_date(at(2027, 3, 1), at(2027, 3, 4)) == at(2027, 3, 4)


# ---- what the super administrator may set ----------------------------------------------------------------------------

def test_the_settings_are_checked_and_stored_in_their_final_form():
    changes = bl.clean_config_changes({"enabled": True, "currency": " sar ", "trial_days": "30", "price_per_vehicle_month": "19.999",
                                       "discount_quarterly_pct": 5, "discount_yearly_pct": "12.5", "tax_pct": 15.0, "grace_days": 0,
                                       "invoice_lead_days": 14.0})
    assert changes == {"enabled": True, "currency": "SAR", "trial_days": 30, "price_per_vehicle_month": D("20.00"),
                       "discount_quarterly_pct": D("5.00"), "discount_yearly_pct": D("12.50"), "tax_pct": D("15.00"), "grace_days": 0,
                       "invoice_lead_days": 14}


def test_a_setting_that_is_not_sent_or_is_null_stays_as_it_is():
    assert bl.clean_config_changes({"trial_days": None}) == {}
    assert bl.clean_config_changes({}) == {}


@pytest.mark.parametrize("changes", [
    {"enabled": "yes"}, {"enabled": 1}, {"currency": "SA"}, {"currency": "S4R"}, {"currency": "ريال"}, {"trial_days": -1}, {"trial_days": 366},
    {"trial_days": "x"}, {"trial_days": 1.5}, {"trial_days": True}, {"price_per_vehicle_month": -1}, {"price_per_vehicle_month": 100001},
    {"price_per_vehicle_month": "abc"}, {"discount_quarterly_pct": 91}, {"discount_yearly_pct": -5}, {"tax_pct": 51}, {"grace_days": 91},
    {"invoice_lead_days": 61}, {"unknown": 1}])
def test_a_bad_setting_is_refused_with_a_sentence_that_does_not_repeat_it(changes):
    with pytest.raises(bl.BillingError) as raised:
        bl.clean_config_changes(changes)
    message = str(raised.value)
    assert message.endswith(".") and len(message) < 140
    for value in changes.values():
        if len(str(value)) >= 3:
            assert str(value) not in message


def test_the_day_billing_was_first_switched_on_is_remembered_and_never_moved():
    off = bl.Config()
    first = bl.apply_config_changes(off, {"enabled": True}, at(2027, 1, 1))
    assert first.enabled_since == at(2027, 1, 1)
    paused = bl.apply_config_changes(first, {"enabled": False}, at(2027, 2, 1))
    assert paused.enabled_since == at(2027, 1, 1)
    again = bl.apply_config_changes(paused, {"enabled": True}, at(2027, 3, 1))
    assert again.enabled_since == at(2027, 1, 1)
    assert bl.apply_config_changes(off, {"trial_days": 5}, at(2027, 1, 1)).enabled_since is None


def test_a_payment_needs_a_known_method_and_a_short_plain_reference():
    assert bl.check_payment("bank_transfer", "  TRX 889  ") == ("bank_transfer", "TRX 889")
    assert bl.check_payment("cash", "") == ("cash", None)
    assert bl.check_payment("card", None) == ("card", None)
    for method, reference in (("crypto", None), ("cash", "x" * 121), ("cash", "line\nbreak")):
        with pytest.raises(bl.BillingError):
            bl.check_payment(method, reference)


def test_a_reason_and_a_note_are_short_plain_text():
    assert bl.check_reason("  wrong vehicle count ") == "wrong vehicle count"
    assert bl.check_note(None) == ""
    for call, value in ((bl.check_reason, ""), (bl.check_reason, "   "), (bl.check_reason, "x" * 201), (bl.check_reason, "a\tb"),
                        (bl.check_note, "x" * 301), (bl.check_note, "a\x00b")):
        with pytest.raises(bl.BillingError):
            call(value)


def test_the_invoice_number_has_the_year_and_a_six_digit_counter():
    assert bl.invoice_number(at(2027, 3, 4), 17) == "NQ-2027-000017"
    assert bl.invoice_number(at(2027, 12, 31, 23), 1234567) == "NQ-2027-1234567"


def test_the_locked_message_says_what_still_works():
    assert "Viewing still works" in bl.LOCKED_MESSAGE and "drivers' apps keep recording" in bl.LOCKED_MESSAGE


def test_the_rules_module_stays_free_of_the_web_framework_and_the_database():
    source = (Path(__file__).resolve().parent / "app" / "billing_logic.py").read_text(encoding="utf-8")
    for forbidden in ("fastapi", "sqlalchemy", "pydantic", "import os", "open(", "requests", "random", "datetime.now", "utcnow"):
        assert forbidden not in source, f"billing_logic.py stays pure: {forbidden}"
