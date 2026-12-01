// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/billingUi.ts (the words, amounts, banner and checks of the Subscription pages), which has no imports on purpose.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  LIMITS, PAY_METHODS, PERIODS, amount, bannerFor, configChanges, configProblem, daysText, day, draftFromConfig, exampleLine, extendProblem,
  failureText, invoiceStatusText, invoiceTone, lockedMessage, money, payMethodText, payPayload, payProblem, percent, periodText,
  priceOverrideProblem, saving, shown, statusText, statusTone, voidProblem, type Config, type Invoice, type Quote, type View,
} from '../src/billingUi.ts';

const CONFIG: Config = {
  enabled: true, enabled_since: '2026-12-01T00:00:00+00:00', currency: 'SAR', trial_days: 30, price_per_vehicle_month: '20.00',
  discount_quarterly_pct: '5.00', discount_yearly_pct: '15.00', tax_pct: '15.00', grace_days: 7, invoice_lead_days: 7,
};
const INVOICE: Invoice = {
  id: 1, company_id: 1, number: 'NQ-2026-000001', status: 'open', period_start: '2026-12-31T21:00:00+00:00', period_end: '2027-01-31T21:00:00+00:00',
  billing_period: 'monthly', vehicles: 10, unit_price: '20.00', months: 1, discount_pct: '0.00', subtotal: '200.00', tax_pct: '15.00', tax: '30.00',
  total: '230.00', currency: 'SAR', issued_at: '2026-12-25T09:00:00+00:00', due_at: '2026-12-31T21:00:00+00:00', paid_at: null, paid_method: null,
  paid_reference: null, void_reason: null, overdue: false,
};
const view = (patch: Partial<View>): View => ({ enabled: true, status: 'active', locked: false, currency: 'SAR', days_left: 20, ...patch });

test('amounts are shown with thousands, two decimals and the currency, and never as "NaN"', () => {
  assert.equal(amount('1234.5'), '1,234.50');
  assert.equal(amount('0'), '0.00');
  assert.equal(amount(1234567.891), '1,234,567.89');
  assert.equal(amount('12'), '12.00');
  assert.equal(money('230.00', 'SAR'), '230.00 SAR');
  for (const bad of [null, undefined, '', 'abc', NaN]) assert.equal(amount(bad as never), '—', String(bad));
  assert.equal(money(null, 'SAR'), '—', 'no currency after a dash');
});

test('a percentage has no trailing zeros', () => {
  assert.equal(percent('10.00'), '10%');
  assert.equal(percent('12.50'), '12.5%');
  assert.equal(percent('0.00'), '0%');
  assert.equal(percent('x'), '—');
});

test('a day is the Saudi calendar day, the same in both languages', () => {
  assert.equal(day('2026-12-31T21:00:00+00:00'), '2027-01-01', '21:00 UTC is already the next day in Riyadh');
  assert.equal(day('2026-12-31T20:59:59+00:00'), '2026-12-31');
  assert.equal(day(null), '—');
  assert.equal(day('not a date'), '—');
});

test('days are counted in words in both languages', () => {
  assert.equal(daysText(1, 'en'), '1 day');
  assert.equal(daysText(0, 'en'), '0 days');
  assert.equal(daysText(5, 'en'), '5 days');
  assert.equal(daysText(-3, 'en'), '0 days', 'never a negative count');
  assert.equal(daysText(1, 'ar'), 'يوم واحد');
  assert.equal(daysText(2, 'ar'), 'يومان');
  assert.equal(daysText(7, 'ar'), '7 أيام');
  assert.equal(daysText(11, 'ar'), '11 يومًا');
});

test('every period and every status has words in both languages', () => {
  for (const period of PERIODS) for (const lang of ['en', 'ar'] as const) assert.ok(periodText(period, lang).length > 0 && periodText(period, lang) !== period);
  for (const status of ['disabled', 'exempt', 'trialing', 'active', 'past_due', 'locked', 'canceled']) {
    for (const lang of ['en', 'ar'] as const) assert.notEqual(statusText(status, lang), status, `${status} ${lang}`);
  }
  assert.equal(statusText('something_new', 'en'), 'something_new', 'a status this page does not know is shown as sent');
  assert.deepEqual(['active', 'trialing', 'past_due', 'locked', 'canceled', 'exempt', 'disabled'].map(statusTone), ['ok', 'ok', 'soon', 'bad', 'bad', 'quiet', 'quiet']);
});

test('what a longer period saves is worked out from the server\'s own numbers', () => {
  const yearly: Quote = { billing_period: 'yearly', months: 12, vehicles: 10, unit_price: '20.00', discount_pct: '15.00', subtotal: '2040.00', tax_pct: '15.00', tax: '306.00', total: '2346.00', currency: 'SAR' };
  assert.deepEqual(saving(yearly), { percent: '15%', amount: '360.00 SAR' });
  assert.equal(saving({ ...yearly, discount_pct: '0.00', subtotal: '2400.00' }), null, 'no discount, nothing to show');
  assert.equal(saving({ ...yearly, vehicles: 0, subtotal: '0.00' }), null, 'no vehicles, nothing saved');
  assert.equal(saving(undefined), null);
});

test('the banner says nothing when billing is off, exempt, or far from any date', () => {
  assert.equal(bannerFor(null, 'en'), null);
  assert.equal(bannerFor(undefined, 'en'), null);
  assert.equal(bannerFor({ enabled: false, status: 'disabled', locked: false, currency: 'SAR' }, 'en'), null);
  assert.equal(bannerFor(view({ status: 'exempt' }), 'en'), null);
  assert.equal(bannerFor(view({ status: 'trialing', days_left: 20 }), 'en'), null, 'a long trial left is not worth a banner');
  assert.equal(bannerFor(view({ status: 'active', days_left: 200 }), 'en'), null);
});

test('a trial that is nearly over says how long is left and where to go', () => {
  const banner = bannerFor(view({ status: 'trialing', days_left: 3, trial_ends_at: '2026-12-31T21:00:00+00:00' }), 'en')!;
  assert.equal(banner.tone, 'info');
  assert.match(banner.text, /ends in 3 days \(2027-01-01\)/);
  assert.match(banner.text, /Subscription page/);
  const arabic = bannerFor(view({ status: 'trialing', days_left: 1, trial_ends_at: '2026-12-31T20:00:00+00:00' }), 'ar')!;
  assert.match(arabic.text, /يوم واحد/);
  assert.match(arabic.text, /2026-12-31/);
});

test('a subscription set to end, an invoice ready, overdue and locked each get their own banner', () => {
  const ending = bannerFor(view({ status: 'active', cancel_at_period_end: true, paid_until: '2027-01-31T21:00:00+00:00' }), 'en')!;
  assert.equal(ending.tone, 'info');
  assert.match(ending.text, /ends on 2027-02-01/);
  const ready = bannerFor(view({ status: 'active', open_invoice: INVOICE }), 'en')!;
  assert.equal(ready.tone, 'info');
  assert.match(ready.text, /NQ-2026-000001/);
  assert.match(ready.text, /230\.00 SAR/);
  const late = bannerFor(view({ status: 'past_due', days_left: 4, open_invoice: { ...INVOICE, overdue: true } }), 'en')!;
  assert.equal(late.tone, 'warn');
  assert.match(late.text, /overdue \(invoice NQ-2026-000001\)/);
  assert.match(late.text, /paused in 4 days/);
  const lateAr = bannerFor(view({ status: 'past_due', days_left: 2 }), 'ar')!;
  assert.match(lateAr.text, /يومان/);
  const locked = bannerFor(view({ status: 'locked', locked: true }), 'en')!;
  assert.equal(locked.tone, 'bad');
  assert.match(locked.text, /changes are paused/);
  assert.match(locked.text, /still view everything/);
  assert.equal(bannerFor(view({ status: 'canceled', locked: true }), 'en')!.tone, 'bad');
  assert.match(bannerFor(view({ status: 'canceled', locked: true }), 'ar')!.text, /استئنافه/);
});

test('the 402 refusal is shown in the language of the person, other refusals as sent', () => {
  const english = 'The subscription of this company has ended, so changes are paused. Viewing still works and the drivers\' apps keep recording. Open Billing to renew.';
  assert.equal(failureText(new Error(english), 'en'), lockedMessage('en'));
  assert.match(failureText(new Error(english), 'ar'), /انتهى اشتراك هذه الشركة/);
  assert.equal(failureText(new Error('Invoice not found'), 'ar'), 'Invoice not found');
  assert.equal(failureText('plain text', 'en'), 'plain text');
});

test('an invoice says where it stands in words and colour', () => {
  assert.equal(invoiceStatusText({ status: 'paid', overdue: false }, 'en'), 'Paid');
  assert.equal(invoiceStatusText({ status: 'void', overdue: false }, 'en'), 'Cancelled');
  assert.equal(invoiceStatusText({ status: 'open', overdue: true }, 'en'), 'Overdue');
  assert.equal(invoiceStatusText({ status: 'open', overdue: false }, 'en'), 'Waiting for payment');
  assert.equal(invoiceStatusText({ status: 'open', overdue: true }, 'ar'), 'متأخرة');
  assert.deepEqual([{ status: 'paid', overdue: false }, { status: 'void', overdue: false }, { status: 'open', overdue: true }, { status: 'open', overdue: false }].map(invoiceTone),
    ['ok', 'quiet', 'bad', 'soon']);
});

test('recording a payment needs a known method and a short plain reference', () => {
  for (const method of PAY_METHODS) assert.equal(payProblem(method, '', 'en'), '', method);
  assert.match(payProblem('', '', 'en'), /Choose how it was paid/);
  assert.match(payProblem('bitcoin', '', 'en'), /Choose how it was paid/);
  assert.equal(payProblem('cash', 'x'.repeat(120), 'en'), '');
  assert.match(payProblem('cash', 'x'.repeat(121), 'en'), /longer than 120/);
  assert.match(payProblem('cash', 'a\u0000b', 'en'), /plain text/);
  assert.match(payProblem('cash', 'x'.repeat(121), 'ar'), /120/);
  assert.deepEqual(payPayload('bank_transfer', '  TR-9981  '), { method: 'bank_transfer', reference: 'TR-9981' });
  assert.deepEqual(payPayload('cash', '   '), { method: 'cash' }, 'an empty reference is not sent');
  assert.equal(payMethodText('bank_transfer', 'ar'), 'تحويل بنكي');
  assert.equal(payMethodText(null, 'en'), '');
});

test('cancelling an invoice needs a reason', () => {
  assert.match(voidProblem('', 'en'), /reason/);
  assert.match(voidProblem('   ', 'en'), /reason/);
  assert.equal(voidProblem('Entered twice', 'en'), '');
  assert.match(voidProblem('x'.repeat(301), 'en'), /longer than 300/);
  assert.match(voidProblem('', 'ar'), /سبب/);
});

test('the settings are checked the way the server checks them', () => {
  const ok = draftFromConfig(CONFIG);
  assert.equal(configProblem(ok, 'en'), '');
  const bad = (patch: Partial<typeof ok>) => configProblem({ ...ok, ...patch }, 'en');
  assert.match(bad({ currency: 'SA' }), /three-letter/);
  assert.match(bad({ currency: 'S4R' }), /three-letter/);
  assert.match(bad({ trial_days: '366' }), /Trial days/);
  assert.match(bad({ trial_days: '1.5' }), /Trial days/);
  assert.match(bad({ trial_days: '' }), /Trial days/);
  assert.equal(bad({ trial_days: '0' }), '', 'no trial at all is allowed');
  assert.match(bad({ price: '-1' }), /Price of one vehicle/);
  assert.match(bad({ price: '10.999' }), /two decimals/);
  assert.match(bad({ price: '100000.01' }), /Price of one vehicle/);
  assert.equal(bad({ price: '100000' }), '');
  assert.match(bad({ discount_quarterly: '91' }), /3 months/);
  assert.match(bad({ discount_yearly: '90.5' }), /year/);
  assert.equal(bad({ discount_yearly: '90' }), '');
  assert.match(bad({ tax: '51' }), /Tax/);
  assert.match(bad({ grace_days: '91' }), /Grace days/);
  assert.match(bad({ invoice_lead_days: '61' }), /before a period/);
  assert.match(configProblem({ ...ok, tax: '51' }, 'ar'), /الضريبة/);
  assert.deepEqual(LIMITS, { trial_days: 365, price: 100000, discount: 90, tax: 50, grace_days: 90, invoice_lead_days: 60 }, 'the limits are the server\'s');
});

test('saving sends only what changed, amounts as exact text and counts as numbers', () => {
  const draft = draftFromConfig(CONFIG);
  assert.deepEqual(configChanges(draft, CONFIG), {}, 'nothing touched, nothing sent');
  assert.deepEqual(configChanges({ ...draft, enabled: false }, CONFIG), { enabled: false });
  assert.deepEqual(configChanges({ ...draft, price: '25.5', trial_days: '14' }, CONFIG), { price_per_vehicle_month: '25.5', trial_days: 14 });
  assert.deepEqual(configChanges({ ...draft, price: '20' }, CONFIG), {}, '20 and 20.00 are the same price');
  assert.deepEqual(configChanges({ ...draft, currency: ' usd ' }, CONFIG), { currency: 'USD' });
  assert.deepEqual(configChanges({ ...draft, discount_yearly: '20', tax: '0', grace_days: '0', invoice_lead_days: '14', discount_quarterly: '7.5' }, CONFIG),
    { discount_quarterly_pct: '7.5', discount_yearly_pct: '20', tax_pct: '0', grace_days: 0, invoice_lead_days: 14 });
});

test('the example line turns the settings into amounts, and stays quiet while they are wrong', () => {
  const draft = draftFromConfig(CONFIG);
  const line = exampleLine(draft, 10, 'en');
  assert.match(line, /10 vehicles/);
  assert.match(line, /Monthly 200\.00 SAR/);
  assert.match(line, /Every 3 months 570\.00 SAR/);
  assert.match(line, /Yearly 2,040\.00 SAR/);
  assert.equal(exampleLine({ ...draft, price: 'abc' }, 10, 'en'), '');
  assert.match(exampleLine(draft, 10, 'ar'), /10 مركبات/);
});

test('days to add to a trial are a whole number from 1 to 365; the price of one company is a plain amount', () => {
  assert.equal(extendProblem('14', 'en'), '');
  assert.equal(extendProblem('365', 'en'), '');
  for (const bad of ['', '0', '366', '1.5', '-3', 'x']) assert.match(extendProblem(bad, 'en'), /whole number from 1 to 365/, bad);
  assert.match(extendProblem('0', 'ar'), /365/);
  assert.equal(priceOverrideProblem('12.50', 'en'), '');
  assert.match(priceOverrideProblem('', 'en'), /Price for this company/);
  assert.match(priceOverrideProblem('12.555', 'en'), /two decimals/);
});

test('an amount inside an Arabic sentence is kept as one left-to-right piece; English is untouched', () => {
  assert.equal(shown('230.00 SAR', 'en'), '230.00 SAR');
  assert.equal(shown('230.00 SAR', 'ar'), '\u2066230.00 SAR\u2069');
  const ready = bannerFor(view({ status: 'active', open_invoice: INVOICE }), 'ar')!;
  assert.ok(ready.text.includes('\u2066230.00 SAR\u2069'), 'the amount of the banner is isolated in Arabic');
  assert.ok(!bannerFor(view({ status: 'active', open_invoice: INVOICE }), 'en')!.text.includes('\u2066'));
  assert.ok(exampleLine(draftFromConfig(CONFIG), 10, 'ar').includes('\u2066200.00 SAR\u2069'));
});
