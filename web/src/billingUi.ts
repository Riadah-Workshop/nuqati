// Pure helpers for the Subscription pages (src/Billing.tsx, src/BillingAdmin.tsx, src/BillingBanner.tsx). No imports on purpose:
// web/tests/billing.test.ts runs this file with plain Node, so the words a person reads about their subscription, the amounts, the
// banner rules and the checks before a request is sent are tested in CI. The server is always the judge (backend/app/billing_logic.py
// decides the standing, the price and the invoices); nothing here works out where a company stands, it only shows what the server sent.

export type Lang = 'en' | 'ar';

export const PERIODS = ['monthly', 'quarterly', 'yearly'] as const;
export type Period = (typeof PERIODS)[number];

const PERIOD_TEXT: Record<Period, { en: string; ar: string }> = {
  monthly: { en: 'Monthly', ar: 'شهري' },
  quarterly: { en: 'Every 3 months', ar: 'كل ٣ أشهر' },
  yearly: { en: 'Yearly', ar: 'سنوي' },
};
export function periodText(period: string, lang: Lang): string {
  const found = PERIOD_TEXT[period as Period];
  return found ? found[lang] : period;
}

const STATUS_TEXT: Record<string, { en: string; ar: string }> = {
  disabled: { en: 'Not switched on', ar: 'غير مفعّل' },
  exempt: { en: 'Free of charge', ar: 'معفاة من الرسوم' },
  trialing: { en: 'Free trial', ar: 'فترة تجريبية' },
  active: { en: 'Active', ar: 'نشط' },
  past_due: { en: 'Payment overdue', ar: 'دفعة متأخرة' },
  locked: { en: 'Paused until payment', ar: 'متوقف حتى السداد' },
  canceled: { en: 'Ended', ar: 'منتهٍ' },
};
export function statusText(status: string, lang: Lang): string {
  const found = STATUS_TEXT[status];
  return found ? found[lang] : status;
}

/** How a status looks: ok = green, soon = amber, bad = red, quiet = grey. */
export function statusTone(status: string): 'ok' | 'soon' | 'bad' | 'quiet' {
  if (status === 'active' || status === 'trialing') return 'ok';
  if (status === 'past_due') return 'soon';
  if (status === 'locked' || status === 'canceled') return 'bad';
  return 'quiet';
}

// ---- what the server sends ------------------------------------------------------------------------------------------------

export type Quote = {
  billing_period: string; months: number; vehicles: number; unit_price: string; discount_pct: string; subtotal: string;
  tax_pct: string; tax: string; total: string; currency: string;
};
export type Invoice = {
  id: number; company_id: number; number: string; status: 'open' | 'paid' | 'void'; period_start: string; period_end: string;
  billing_period: string; vehicles: number; unit_price: string; months: number; discount_pct: string; subtotal: string; tax_pct: string;
  tax: string; total: string; currency: string; issued_at: string; due_at: string; paid_at: string | null; paid_method: string | null;
  paid_reference: string | null; void_reason: string | null; overdue: boolean;
};
export type View = {
  enabled: boolean; status: string; locked: boolean; currency: string; trial_ends_at?: string | null; paid_until?: string | null;
  grace_ends_at?: string | null; days_left?: number | null; billing_period?: string; cancel_at_period_end?: boolean; exempt?: boolean;
  vehicles?: number; unit_price?: string; has_own_price?: boolean; tax_pct?: string; grace_days?: number;
  quotes?: Record<string, Quote>; open_invoice?: Invoice | null;
};
export type Config = {
  enabled: boolean; enabled_since: string | null; currency: string; trial_days: number; price_per_vehicle_month: string;
  discount_quarterly_pct: string; discount_yearly_pct: string; tax_pct: string; grace_days: number; invoice_lead_days: number;
};

// ---- amounts and dates ----------------------------------------------------------------------------------------------------

/** "1234.5" -> "1,234.50"; a number the server did not send as text still works; anything else shows a dash. */
export function amount(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—';
  const number = Number(value);
  if (!Number.isFinite(number)) return '—';
  const cents = Math.round(Math.abs(number) * 100);
  const whole = Math.floor(cents / 100);
  const fraction = String(cents % 100).padStart(2, '0');
  return `${number < 0 ? '-' : ''}${String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${fraction}`;
}
export function money(value: string | number | null | undefined, currency: string): string {
  const text = amount(value);
  return text === '—' ? text : `${text} ${currency}`;
}
/** "10.00" -> "10", "12.50" -> "12.5" (a percentage without noise). */
export function percent(value: string | number | null | undefined): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return '—';
  return `${Math.round(number * 100) / 100}%`;
}

/** An amount inside an Arabic sentence is kept as one left-to-right piece, so "230.00 SAR" is not shown as "SAR 230.00". English is left as it is. */
export function shown(text: string, lang: Lang): string {
  return lang === 'ar' ? `\u2066${text}\u2069` : text;
}

const DAY_FORMAT = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Riyadh', year: 'numeric', month: '2-digit', day: '2-digit' });
/** The calendar day (Saudi time) of a moment the server sent, as 2026-12-31. The same in both languages, so an invoice reads the same everywhere. */
export function day(iso: string | null | undefined): string {
  if (!iso) return '—';
  const moment = new Date(iso);
  return Number.isNaN(moment.getTime()) ? '—' : DAY_FORMAT.format(moment);
}

export function daysText(days: number, lang: Lang): string {
  const n = Math.max(0, Math.round(days));
  if (lang === 'en') return n === 1 ? '1 day' : `${n} days`;
  if (n === 1) return 'يوم واحد';
  if (n === 2) return 'يومان';
  if (n >= 3 && n <= 10) return `${n} أيام`;
  return `${n} يومًا`;
}

/** What choosing a longer period saves compared with paying month by month ('' when it saves nothing). */
export function saving(quote: Quote | undefined): { percent: string; amount: string } | null {
  if (!quote || !(Number(quote.discount_pct) > 0)) return null;
  const before = Math.round(Number(quote.unit_price) * 100) * quote.vehicles * quote.months;
  const gone = before - Math.round(Number(quote.subtotal) * 100);
  if (!(gone > 0)) return null;
  return { percent: percent(quote.discount_pct), amount: money(gone / 100, quote.currency) };
}

// ---- the banner at the top of every page ----------------------------------------------------------------------------------

export type Banner = { tone: 'info' | 'warn' | 'bad'; text: string };
const SOON_DAYS = 7;

/** The one line a manager sees on every page, or null when there is nothing to say. Only what the server sent is used. */
export function bannerFor(view: View | null | undefined, lang: Lang): Banner | null {
  if (!view || !view.enabled || view.status === 'disabled' || view.status === 'exempt') return null;
  const ar = lang === 'ar';
  const left = view.days_left ?? 0;
  const open = view.open_invoice || null;
  if (view.status === 'trialing' && left <= SOON_DAYS) {
    return { tone: 'info', text: ar ? `تنتهي الفترة التجريبية بعد ${daysText(left, lang)} (${day(view.trial_ends_at)}). اختر خطة من صفحة الاشتراك.`
      : `Your free trial ends in ${daysText(left, lang)} (${day(view.trial_ends_at)}). Choose a plan on the Subscription page.` };
  }
  if (view.status === 'active' && view.cancel_at_period_end) {
    return { tone: 'info', text: ar ? `ينتهي اشتراكك في ${day(view.paid_until)}. يمكنك استئنافه من صفحة الاشتراك.`
      : `Your subscription ends on ${day(view.paid_until)}. You can resume it on the Subscription page.` };
  }
  if (view.status === 'active' && open) {
    return { tone: 'info', text: ar ? `فاتورة الفترة القادمة جاهزة: ${open.number}، المبلغ ${shown(money(open.total, open.currency), lang)}، تستحق في ${day(open.due_at)}.`
      : `The invoice for your next period is ready: ${open.number}, ${money(open.total, open.currency)}, due ${day(open.due_at)}.` };
  }
  if (view.status === 'past_due') {
    return { tone: 'warn', text: ar ? `الدفعة متأخرة${open ? ` (الفاتورة ${open.number})` : ''}. ستتوقف التعديلات بعد ${daysText(left, lang)} إن لم تُسدَّد.`
      : `Payment is overdue${open ? ` (invoice ${open.number})` : ''}. Changes will be paused in ${daysText(left, lang)} unless it is paid.` };
  }
  if (view.status === 'locked') {
    return { tone: 'bad', text: ar ? 'انتهى الاشتراك فتوقفت التعديلات. ما زال بإمكانك عرض كل شيء، وتطبيقات السائقين تواصل التسجيل. افتح صفحة الاشتراك للتجديد.'
      : 'The subscription has ended, so changes are paused. You can still view everything and the drivers\' apps keep recording. Open the Subscription page to renew.' };
  }
  if (view.status === 'canceled') {
    return { tone: 'bad', text: ar ? 'انتهى اشتراكك فتوقفت التعديلات. ما زال بإمكانك عرض كل شيء. افتح صفحة الاشتراك لاستئنافه.'
      : 'Your subscription has ended, so changes are paused. You can still view everything. Open the Subscription page to resume it.' };
  }
  return null;
}

/** The sentence shown when the server refuses a change with 402 (the server's own is English only). */
export function lockedMessage(lang: Lang): string {
  return lang === 'ar'
    ? 'انتهى اشتراك هذه الشركة فتوقفت التعديلات. العرض ما زال متاحًا وتطبيقات السائقين تواصل التسجيل. افتح صفحة الاشتراك للتجديد.'
    : 'The subscription of this company has ended, so changes are paused. Viewing still works and the drivers\' apps keep recording. Open the Subscription page to renew.';
}

// ---- invoices -------------------------------------------------------------------------------------------------------------

export function invoiceStatusText(invoice: Pick<Invoice, 'status' | 'overdue'>, lang: Lang): string {
  if (invoice.status === 'paid') return lang === 'ar' ? 'مدفوعة' : 'Paid';
  if (invoice.status === 'void') return lang === 'ar' ? 'ملغاة' : 'Cancelled';
  if (invoice.overdue) return lang === 'ar' ? 'متأخرة' : 'Overdue';
  return lang === 'ar' ? 'بانتظار الدفع' : 'Waiting for payment';
}
export function invoiceTone(invoice: Pick<Invoice, 'status' | 'overdue'>): 'ok' | 'soon' | 'bad' | 'quiet' {
  if (invoice.status === 'paid') return 'ok';
  if (invoice.status === 'void') return 'quiet';
  return invoice.overdue ? 'bad' : 'soon';
}

export const PAY_METHODS = ['bank_transfer', 'cash', 'card', 'other'] as const;
const PAY_TEXT: Record<string, { en: string; ar: string }> = {
  bank_transfer: { en: 'Bank transfer', ar: 'تحويل بنكي' },
  cash: { en: 'Cash', ar: 'نقدًا' },
  card: { en: 'Card', ar: 'بطاقة' },
  other: { en: 'Other', ar: 'أخرى' },
};
export function payMethodText(method: string | null, lang: Lang): string {
  if (!method) return '';
  const found = PAY_TEXT[method];
  return found ? found[lang] : method;
}

export const REFERENCE_MAX = 120;
export const REASON_MAX = 300;
export const NOTE_MAX = 300;
const hasControl = (text: string) => Array.from(text).some((c) => c.charCodeAt(0) < 32);

/** '' when the payment can be recorded, otherwise why not. */
export function payProblem(method: string, reference: string, lang: Lang): string {
  const ar = lang === 'ar';
  if (!(PAY_METHODS as readonly string[]).includes(method)) return ar ? 'اختر طريقة الدفع.' : 'Choose how it was paid.';
  if (reference.trim().length > REFERENCE_MAX) return ar ? `المرجع أطول من ${REFERENCE_MAX} حرفًا.` : `The reference is longer than ${REFERENCE_MAX} characters.`;
  if (hasControl(reference)) return ar ? 'المرجع نص عادي فقط.' : 'The reference can only be plain text.';
  return '';
}
export function payPayload(method: string, reference: string): { method: string; reference?: string } {
  const text = reference.trim();
  return text ? { method, reference: text } : { method };
}

export function voidProblem(reason: string, lang: Lang): string {
  const text = reason.trim();
  if (!text) return lang === 'ar' ? 'اكتب سبب الإلغاء (بضع كلمات).' : 'Give a reason for cancelling (a few words).';
  if (text.length > REASON_MAX) return lang === 'ar' ? `السبب أطول من ${REASON_MAX} حرفًا.` : `The reason is longer than ${REASON_MAX} characters.`;
  if (hasControl(text)) return lang === 'ar' ? 'السبب نص عادي فقط.' : 'The reason can only be plain text.';
  return '';
}

// ---- the settings of the super administrator -----------------------------------------------------------------------------

export type ConfigDraft = {
  enabled: boolean; currency: string; trial_days: string; price: string; discount_quarterly: string; discount_yearly: string; tax: string;
  grace_days: string; invoice_lead_days: string;
};

export function draftFromConfig(config: Config): ConfigDraft {
  return {
    enabled: config.enabled, currency: config.currency, trial_days: String(config.trial_days), price: config.price_per_vehicle_month,
    discount_quarterly: config.discount_quarterly_pct, discount_yearly: config.discount_yearly_pct, tax: config.tax_pct,
    grace_days: String(config.grace_days), invoice_lead_days: String(config.invoice_lead_days),
  };
}

const AMOUNT = /^\d{1,9}(\.\d{1,2})?$/;
const WHOLE = /^\d{1,4}$/;
export function amountProblem(text: string, maximum: number, what: { en: string; ar: string }, lang: Lang): string {
  const value = text.trim();
  if (!AMOUNT.test(value) || Number(value) > maximum) {
    return lang === 'ar' ? `${what.ar}: اكتب رقمًا من 0 إلى ${maximum} (حتى خانتين عشريتين).` : `${what.en}: enter a number from 0 to ${maximum} (up to two decimals).`;
  }
  return '';
}
export function wholeProblem(text: string, maximum: number, what: { en: string; ar: string }, lang: Lang): string {
  const value = text.trim();
  if (!WHOLE.test(value) || Number(value) > maximum) {
    return lang === 'ar' ? `${what.ar}: اكتب عددًا صحيحًا من 0 إلى ${maximum}.` : `${what.en}: enter a whole number from 0 to ${maximum}.`;
  }
  return '';
}

export const LIMITS = { trial_days: 365, price: 100000, discount: 90, tax: 50, grace_days: 90, invoice_lead_days: 60 } as const;

/** '' when the settings can be saved, otherwise the first thing to fix. */
export function configProblem(draft: ConfigDraft, lang: Lang): string {
  if (!/^[A-Za-z]{3}$/.test(draft.currency.trim())) return lang === 'ar' ? 'العملة رمز من ثلاثة أحرف مثل SAR.' : 'The currency is a three-letter code such as SAR.';
  return wholeProblem(draft.trial_days, LIMITS.trial_days, { en: 'Trial days', ar: 'أيام التجربة' }, lang)
    || amountProblem(draft.price, LIMITS.price, { en: 'Price of one vehicle for one month', ar: 'سعر المركبة الواحدة لشهر' }, lang)
    || amountProblem(draft.discount_quarterly, LIMITS.discount, { en: 'Discount for 3 months', ar: 'خصم ٣ أشهر' }, lang)
    || amountProblem(draft.discount_yearly, LIMITS.discount, { en: 'Discount for a year', ar: 'خصم السنة' }, lang)
    || amountProblem(draft.tax, LIMITS.tax, { en: 'Tax', ar: 'الضريبة' }, lang)
    || wholeProblem(draft.grace_days, LIMITS.grace_days, { en: 'Grace days', ar: 'أيام السماح' }, lang)
    || wholeProblem(draft.invoice_lead_days, LIMITS.invoice_lead_days, { en: 'Days before a period to issue its invoice', ar: 'أيام إصدار الفاتورة قبل الفترة' }, lang);
}

const same = (a: string, b: string) => Number(a) === Number(b);
/** Only what changed, so saving never touches a setting the person did not touch. Amounts go as text (exact), whole numbers as numbers. */
export function configChanges(draft: ConfigDraft, config: Config): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  if (draft.enabled !== config.enabled) out.enabled = draft.enabled;
  if (draft.currency.trim().toUpperCase() !== config.currency) out.currency = draft.currency.trim().toUpperCase();
  if (!same(draft.trial_days, String(config.trial_days))) out.trial_days = Number(draft.trial_days);
  if (!same(draft.price, config.price_per_vehicle_month)) out.price_per_vehicle_month = draft.price.trim();
  if (!same(draft.discount_quarterly, config.discount_quarterly_pct)) out.discount_quarterly_pct = draft.discount_quarterly.trim();
  if (!same(draft.discount_yearly, config.discount_yearly_pct)) out.discount_yearly_pct = draft.discount_yearly.trim();
  if (!same(draft.tax, config.tax_pct)) out.tax_pct = draft.tax.trim();
  if (!same(draft.grace_days, String(config.grace_days))) out.grace_days = Number(draft.grace_days);
  if (!same(draft.invoice_lead_days, String(config.invoice_lead_days))) out.invoice_lead_days = Number(draft.invoice_lead_days);
  return out;
}

/** A plain line telling what the settings mean for a company with `vehicles` vehicles (shown under the form so the numbers are not abstract). */
export function exampleLine(draft: ConfigDraft, vehicles: number, lang: Lang): string {
  if (configProblem(draft, lang)) return '';
  const unit = Number(draft.price);
  const cents = (months: number, discount: string) => Math.round(unit * 100 * vehicles * months * (100 - Number(discount)) / 100) / 100;
  const cur = draft.currency.trim().toUpperCase();
  const parts = [`${periodText('monthly', lang)} ${shown(money(cents(1, '0'), cur), lang)}`, `${periodText('quarterly', lang)} ${shown(money(cents(3, draft.discount_quarterly), cur), lang)}`,
    `${periodText('yearly', lang)} ${shown(money(cents(12, draft.discount_yearly), cur), lang)}`];
  const head = lang === 'ar' ? `مثال لشركة بـ ${vehicles} مركبات (قبل الضريبة): ` : `Example for a company with ${vehicles} vehicles (before tax): `;
  return head + parts.join(' · ');
}

/** '' when `text` is a whole number of days from 1 to `maximum` (the days to add to a trial). */
export function extendProblem(text: string, lang: Lang): string {
  const value = text.trim();
  if (!/^\d{1,3}$/.test(value) || Number(value) < 1 || Number(value) > 365) {
    return lang === 'ar' ? 'أيام التمديد: اكتب عددًا صحيحًا من 1 إلى 365.' : 'Days to add: enter a whole number from 1 to 365.';
  }
  return '';
}

export function priceOverrideProblem(text: string, lang: Lang): string {
  return amountProblem(text, LIMITS.price, { en: 'Price for this company', ar: 'سعر هذه الشركة' }, lang);
}

/** The server's refusal is English; a 402 is shown in the person's language. */
export function failureText(error: unknown, lang: Lang): string {
  const text = error instanceof Error ? error.message : String(error);
  return /subscription of this company has ended/i.test(text) ? lockedMessage(lang) : text;
}
