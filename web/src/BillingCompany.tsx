import { useEffect, useRef, useState, type ReactNode } from 'react';
import './billing.css';
import {
  PAY_METHODS, PERIODS, REASON_MAX, REFERENCE_MAX, day, daysText, failureText, invoiceStatusText, invoiceTone, money, payMethodText, payPayload,
  payProblem, percent, periodText, saving, shown, statusText, statusTone, voidProblem,
  type Invoice, type Lang, type View,
} from './billingUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;
export type PanelProps = {
  request: Request; lang: Lang; role: string;
  /** The company this panel is about. A manager's own company is chosen by the server, so it stays null for them. */
  companyId: number | null;
  /** Bump to load again (the super administrator changed something about this company elsewhere on the page). */
  refreshKey?: number;
  /** Called after something was changed here, so the page around it can reload (the table of companies, the banner). */
  onChanged?: () => void;
};

export default function CompanyPanel({ request, lang, role, companyId, refreshKey = 0, onChanged }: PanelProps) {
  const ar = lang === 'ar';
  const admin = role === 'super_admin';
  const canChange = admin || role === 'company_admin';
  const canSeeInvoices = admin || role === 'company_admin' || role === 'fleet_manager';
  const query = companyId ? `?company_id=${companyId}` : '';
  const [view, setView] = useState<View | null>(null);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [note, setNote] = useState('');
  const [bad, setBad] = useState(false);
  const [busy, setBusy] = useState(false);
  const [paying, setPaying] = useState<number | null>(null);
  const [method, setMethod] = useState('bank_transfer');
  const [reference, setReference] = useState('');
  const [voiding, setVoiding] = useState<number | null>(null);
  const [reason, setReason] = useState('');
  const [formProblem, setFormProblem] = useState('');
  // counts the company/refresh the page is about: an answer that arrives after the person moved on is dropped
  const latest = useRef(0);

  function fail(error: unknown) { setBad(true); setNote(failureText(error, lang)); }

  async function load() {
    const mine = latest.current;
    try {
      const loaded: View = await request('/api/v1/billing/status' + query);
      if (mine !== latest.current) return;
      const list: Invoice[] = loaded.enabled && canSeeInvoices ? await request('/api/v1/billing/invoices' + query) : [];
      if (mine !== latest.current) return;
      setView(loaded); setInvoices(list);
    } catch (error) { if (mine === latest.current) fail(error); }
  }
  useEffect(() => {
    latest.current += 1;
    setView(null); setInvoices([]); setPaying(null); setVoiding(null); setNote(''); setBad(false); setFormProblem('');
    void load();
  }, [companyId, refreshKey]);

  /** One change at a time: run it, show the new standing, reload the invoices, say what happened. */
  async function act(run: () => Promise<View>, done: string) {
    if (busy) return;
    const mine = latest.current;
    setBusy(true); setNote(''); setBad(false);
    try {
      const changed = await run();
      const list: Invoice[] | null = canSeeInvoices ? await request('/api/v1/billing/invoices' + query) : null;
      if (mine !== latest.current) return;
      setView(changed);
      if (list) setInvoices(list);
      setPaying(null); setVoiding(null); setReason(''); setReference(''); setFormProblem('');
      setNote(done);
      onChanged?.();
    } catch (error) { if (mine === latest.current) fail(error); } finally { setBusy(false); }
  }
  const body = (extra: object = {}) => JSON.stringify(companyId ? { company_id: companyId, ...extra } : extra);

  const choose = (period: string) => act(() => request('/api/v1/billing/plan', { method: 'PUT', body: body({ billing_period: period }) }),
    ar ? 'تم اختيار الخطة.' : 'Plan chosen.');
  const cancel = () => {
    if (!window.confirm(ar ? 'إنهاء الاشتراك عند نهاية الفترة المدفوعة؟ ستتوقف التعديلات بعدها.' : 'End the subscription when the paid period ends? Changes will be paused after that.')) return;
    void act(() => request('/api/v1/billing/cancel', { method: 'POST', body: body() }), ar ? 'سينتهي الاشتراك بنهاية الفترة المدفوعة.' : 'The subscription will end when the paid period ends.');
  };
  const resume = () => act(() => request('/api/v1/billing/resume', { method: 'POST', body: body() }), ar ? 'تم استئناف الاشتراك.' : 'The subscription continues.');
  const markPaid = (invoice: Invoice) => {
    const problem = payProblem(method, reference, lang);
    if (problem) { setFormProblem(problem); return; }
    void act(() => request(`/api/v1/billing/invoices/${invoice.id}/mark-paid`, { method: 'POST', body: JSON.stringify(payPayload(method, reference)) }),
      ar ? `سُجّلت الفاتورة ${invoice.number} كمدفوعة.` : `Invoice ${invoice.number} is recorded as paid.`);
  };
  const voidIt = (invoice: Invoice) => {
    const problem = voidProblem(reason, lang);
    if (problem) { setFormProblem(problem); return; }
    void act(() => request(`/api/v1/billing/invoices/${invoice.id}/void`, { method: 'POST', body: JSON.stringify({ reason: reason.trim() }) }),
      ar ? `أُلغيت الفاتورة ${invoice.number}.` : `Invoice ${invoice.number} is cancelled.`);
  };

  if (!view) return <section className="panel nq-bill" aria-busy={!note}>{note ? <div className="nq-bill-note nq-bill-bad" role="alert">{note}</div> : <p className="nq-bill-hint">{ar ? 'جارٍ التحميل…' : 'Loading…'}</p>}</section>;
  if (!view.enabled) {
    return <section className="panel nq-bill"><h3>{ar ? 'الاشتراك' : 'Subscription'}</h3>
      <p className="nq-bill-hint" data-testid="off">{ar ? 'الاشتراكات غير مفعّلة بعد، ولا يوجد ما يُدفع. سيظهر هنا كل شيء عند تفعيلها.' : 'Subscriptions are not switched on yet, so there is nothing to pay. Everything will appear here once they are.'}</p>
      {note && <div className={`nq-bill-note ${bad ? 'nq-bill-bad' : ''}`} role="status">{note}</div>}
    </section>;
  }

  const currency = view.currency;
  const status = view.status;
  const facts: Array<[string, ReactNode]> = [];
  if (status === 'trialing') facts.push([ar ? 'تنتهي التجربة' : 'Free trial ends', `${day(view.trial_ends_at)} · ${daysText(view.days_left ?? 0, lang)}`]);
  if (status === 'active') facts.push([ar ? 'مدفوع حتى' : 'Paid until', `${day(view.paid_until)} · ${daysText(view.days_left ?? 0, lang)}`]);
  if (status === 'past_due') {
    facts.push([ar ? 'انتهى الاشتراك في' : 'Covered until', day(view.paid_until)]);
    facts.push([ar ? 'تتوقف التعديلات في' : 'Changes pause on', `${day(view.grace_ends_at)} · ${daysText(view.days_left ?? 0, lang)}`]);
  }
  if (status === 'locked' || status === 'canceled') facts.push([ar ? 'انتهى في' : 'Ended on', day(view.paid_until)]);
  if (status !== 'exempt') {
    facts.push([ar ? 'المركبات' : 'Vehicles', String(view.vehicles ?? 0)]);
    facts.push([ar ? 'سعر المركبة في الشهر' : 'Price per vehicle per month', <><bdi dir="ltr">{money(view.unit_price, currency)}</bdi>{view.has_own_price ? (ar ? ' (سعر خاص)' : ' (special price)') : ''}</>]);
    facts.push([ar ? 'الخطة' : 'Plan', periodText(view.billing_period || 'monthly', lang)]);
  }

  return <section className="panel nq-bill" data-status={status} data-locked={view.locked ? 'yes' : 'no'}>
    <div className="nq-bill-head">
      <div><h3>{ar ? 'الاشتراك' : 'Subscription'}</h3>
        <p className="nq-bill-hint">{ar ? 'السعر لكل مركبة في الشهر، ويُحسب على عدد المركبات عند إصدار كل فاتورة.' : 'The price is per vehicle per month, for the vehicles you have when each invoice is issued.'}</p></div>
      <span className={`nq-bill-chip nq-bill-${statusTone(status)}`} data-testid="status">{statusText(status, lang)}</span>
    </div>

    {status === 'exempt'
      ? <p className="nq-bill-hint" data-testid="exempt">{ar ? 'هذه الشركة معفاة من الرسوم ولا توجد فواتير.' : 'This company is free of charge, so there are no invoices.'}</p>
      : <>
        <dl className="nq-bill-facts">{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>

        <h4>{ar ? 'اختر الخطة' : 'Choose a plan'}</h4>
        {!canChange && <p className="nq-bill-hint">{ar ? 'مدير الشركة وحده يستطيع تغيير الخطة.' : 'Only the company administrator can change the plan.'}</p>}
        <ul className="nq-bill-plans">{PERIODS.map((period) => {
          const quote = view.quotes?.[period];
          if (!quote) return null;
          const current = view.billing_period === period;
          const off = saving(quote);
          return <li key={period} className={`nq-bill-plan ${current ? 'is-current' : ''}`} data-period={period}>
            <strong>{periodText(period, lang)}</strong>
            <span className="nq-bill-total" dir="ltr">{money(quote.total, quote.currency)}</span>
            <small>{ar ? `لكل ${quote.months === 1 ? 'شهر' : `${quote.months} أشهر`}، شاملة ضريبة ${percent(quote.tax_pct)}` : `for ${quote.months === 1 ? '1 month' : `${quote.months} months`}, including ${percent(quote.tax_pct)} tax`}</small>
            <small><bdi dir="ltr">{money(Number(quote.subtotal) / quote.months, quote.currency)}</bdi> {ar ? 'في الشهر قبل الضريبة' : 'per month before tax'}</small>
            {off && <span className="nq-bill-save">{ar ? <>وفّر <bdi dir="ltr">{off.percent}</bdi> (<bdi dir="ltr">{off.amount}</bdi>)</> : `Save ${off.percent} (${off.amount})`}</span>}
            {current ? <span className="nq-bill-current">{ar ? 'خطتك الحالية' : 'Your plan'}</span>
              : canChange && <button type="button" className="primary" disabled={busy} onClick={() => void choose(period)}>{ar ? 'اختيار' : 'Choose'}</button>}
          </li>;
        })}</ul>

        {canChange && <div className="nq-bill-actions">
          {view.cancel_at_period_end
            ? <button type="button" className="primary" disabled={busy} onClick={() => void resume()}>{ar ? 'استئناف الاشتراك' : 'Continue the subscription'}</button>
            : (status === 'active' || status === 'trialing' || status === 'past_due') && <button type="button" className="refresh" disabled={busy} onClick={cancel}>{ar ? 'إنهاء الاشتراك عند نهاية الفترة' : 'End the subscription at the end of the period'}</button>}
        </div>}
      </>}

    {note && <div className={`nq-bill-note ${bad ? 'nq-bill-bad' : ''}`} role={bad ? 'alert' : 'status'} data-testid="note">{note}</div>}

    {status !== 'exempt' && (canSeeInvoices
      ? <>
        <h4>{ar ? 'الفواتير' : 'Invoices'}</h4>
        <p className="nq-bill-hint">{ar ? 'هذه طلبات دفع للاشتراك وليست فواتير ضريبية. بعد الدفع يسجّل مدير المنصة الدفعة فتظهر الفاتورة كمدفوعة.' : 'These are payment requests for the subscription, not tax invoices. After you pay, the platform administrator records the payment and the invoice shows as paid.'}</p>
        {invoices.length === 0
          ? <p className="nq-bill-hint" data-testid="no-invoices">{ar ? 'لا توجد فواتير بعد. تصدر الفاتورة الأولى قبل انتهاء الفترة التجريبية.' : 'No invoices yet. The first one is issued shortly before the trial ends.'}</p>
          : <div className="table-wrap"><table className="nq-bill-table"><thead><tr>
            <th>{ar ? 'الرقم' : 'Number'}</th><th>{ar ? 'الفترة' : 'Period'}</th><th>{ar ? 'المركبات' : 'Vehicles'}</th><th>{ar ? 'الإجمالي' : 'Total'}</th>
            <th>{ar ? 'الحالة' : 'Status'}</th><th>{ar ? 'الاستحقاق / الدفع' : 'Due / paid'}</th>{admin && <th>{ar ? 'إجراء' : 'Action'}</th>}</tr></thead>
            <tbody>{invoices.map((invoice) => <tr key={invoice.id} data-invoice={invoice.number} data-status={invoice.status}>
              <td dir="ltr">{invoice.number}</td>
              <td dir="ltr">{day(invoice.period_start)} → {day(invoice.period_end)}<br /><small>{periodText(invoice.billing_period, lang)}{Number(invoice.discount_pct) > 0 ? ` · −${percent(invoice.discount_pct)}` : ''}</small></td>
              <td>{invoice.vehicles}</td>
              <td dir="ltr">{money(invoice.total, invoice.currency)}<br /><small>{ar ? 'ضريبة' : 'tax'} {money(invoice.tax, invoice.currency)}</small></td>
              <td><span className={`nq-bill-chip nq-bill-${invoiceTone(invoice)}`}>{invoiceStatusText(invoice, lang)}</span>{invoice.status === 'void' && invoice.void_reason && <><br /><small>{invoice.void_reason}</small></>}</td>
              <td dir="ltr">{invoice.status === 'paid' ? <>{day(invoice.paid_at)}<br /><small>{payMethodText(invoice.paid_method, lang)}{invoice.paid_reference ? ` · ${invoice.paid_reference}` : ''}</small></> : day(invoice.due_at)}</td>
              {admin && <td>{invoice.status === 'open' && <div className="nq-bill-row-actions">
                <button type="button" className="primary" disabled={busy} onClick={() => { setPaying(invoice.id); setVoiding(null); setFormProblem(''); }}>{ar ? 'تسجيل دفعة' : 'Record payment'}</button>
                <button type="button" className="refresh" disabled={busy} onClick={() => { setVoiding(invoice.id); setPaying(null); setFormProblem(''); }}>{ar ? 'إلغاء الفاتورة' : 'Cancel invoice'}</button></div>}</td>}
            </tr>)}</tbody></table></div>}

        {admin && paying !== null && (() => {
          const invoice = invoices.find((item) => item.id === paying);
          if (!invoice) return null;
          return <form className="nq-bill-form" aria-label={ar ? 'تسجيل دفعة' : 'Record payment'} onSubmit={(event) => { event.preventDefault(); markPaid(invoice); }}>
            <strong>{ar ? `الفاتورة ${invoice.number}` : `Invoice ${invoice.number}`} · <span dir="ltr">{money(invoice.total, invoice.currency)}</span></strong>
            <label>{ar ? 'طريقة الدفع' : 'How it was paid'}<select value={method} onChange={(event) => setMethod(event.target.value)}>
              {PAY_METHODS.map((key) => <option key={key} value={key}>{payMethodText(key, lang)}</option>)}</select></label>
            <label>{ar ? 'المرجع (رقم التحويل مثلًا، اختياري)' : 'Reference (a transfer number, optional)'}<input value={reference} maxLength={REFERENCE_MAX} onChange={(event) => setReference(event.target.value)} /></label>
            {formProblem && <div className="nq-bill-note nq-bill-bad" role="alert">{formProblem}</div>}
            <div className="nq-bill-actions"><button className="primary" type="submit" disabled={busy}>{ar ? 'تأكيد الدفع' : 'Confirm payment'}</button>
              <button type="button" className="refresh" onClick={() => { setPaying(null); setFormProblem(''); }}>{ar ? 'تراجع' : 'Back'}</button></div>
          </form>;
        })()}

        {admin && voiding !== null && (() => {
          const invoice = invoices.find((item) => item.id === voiding);
          if (!invoice) return null;
          return <form className="nq-bill-form" aria-label={ar ? 'إلغاء الفاتورة' : 'Cancel invoice'} onSubmit={(event) => { event.preventDefault(); voidIt(invoice); }}>
            <strong>{ar ? `إلغاء الفاتورة ${invoice.number}` : `Cancel invoice ${invoice.number}`}</strong>
            <label>{ar ? 'السبب' : 'Reason'}<input value={reason} maxLength={REASON_MAX} onChange={(event) => setReason(event.target.value)} /></label>
            {formProblem && <div className="nq-bill-note nq-bill-bad" role="alert">{formProblem}</div>}
            <div className="nq-bill-actions"><button className="primary" type="submit" disabled={busy}>{ar ? 'إلغاء الفاتورة' : 'Cancel this invoice'}</button>
              <button type="button" className="refresh" onClick={() => { setVoiding(null); setFormProblem(''); }}>{ar ? 'تراجع' : 'Back'}</button></div>
          </form>;
        })()}
      </>
      : view.open_invoice && <p className="nq-bill-hint" data-testid="open-invoice">{ar ? `فاتورة مفتوحة: ${view.open_invoice.number}، ${shown(money(view.open_invoice.total, view.open_invoice.currency), lang)}، تستحق في ${day(view.open_invoice.due_at)}.`
        : `Open invoice: ${view.open_invoice.number}, ${money(view.open_invoice.total, view.open_invoice.currency)}, due ${day(view.open_invoice.due_at)}.`}</p>)}
  </section>;
}
