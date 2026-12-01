import { useEffect, useState } from 'react';
import './billing.css';
import CompanyPanel from './BillingCompany';
import {
  LIMITS, NOTE_MAX, configChanges, configProblem, day, draftFromConfig, exampleLine, extendProblem, failureText, money, periodText,
  priceOverrideProblem, statusText, statusTone,
  type Config, type ConfigDraft, type Invoice, type Lang,
} from './billingUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;
type Row = {
  company_id: number; name: string; status: string; locked: boolean; vehicles: number; trial_ends_at?: string | null; paid_until?: string | null;
  grace_ends_at?: string | null; days_left?: number | null; billing_period?: string; cancel_at_period_end?: boolean; exempt?: boolean;
  unit_price?: string; has_own_price?: boolean; note?: string; open_invoice?: Invoice | null;
};
type Listing = { enabled: boolean; currency: string; companies: Row[] };

/** What the super administrator sees: the settings of subscriptions, every company's standing, and the tools for one company. */
export default function BillingAdmin({ request, lang, onChanged }: { request: Request; lang: Lang; onChanged?: () => void }) {
  const ar = lang === 'ar';
  const [config, setConfig] = useState<Config | null>(null);
  const [draft, setDraft] = useState<ConfigDraft | null>(null);
  const [listing, setListing] = useState<Listing | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [bad, setBad] = useState(false);
  const fail = (error: unknown) => { setBad(true); setNote(failureText(error, lang)); };

  async function load() {
    try {
      const [loadedConfig, loadedList] = await Promise.all([request('/api/v1/billing/config'), request('/api/v1/billing/companies')]);
      setConfig(loadedConfig); setDraft((old) => old || draftFromConfig(loadedConfig)); setListing(loadedList);
    } catch (error) { fail(error); }
  }
  useEffect(() => { void load(); }, []);
  const afterChange = () => { setTick((value) => value + 1); void load(); onChanged?.(); };

  const problem = draft ? configProblem(draft, lang) : '';
  const changes = draft && config ? configChanges(draft, config) : {};
  const changed = Object.keys(changes).length > 0;

  async function save() {
    if (!draft || !config || busy || problem || !changed) return;
    if (changes.enabled === true && !window.confirm(ar
      ? `تفعيل الاشتراكات؟ ستحصل كل شركة على فترة تجريبية ${draft.trial_days} يومًا من اليوم، وبعدها تتوقف تعديلات الشركة التي لم تدفع.`
      : `Switch subscriptions on? Every company gets a free trial of ${draft.trial_days} days from today; after that a company that has not paid is paused.`)) return;
    if (changes.enabled === false && !window.confirm(ar
      ? 'إيقاف الاشتراكات؟ يُرفع كل إيقاف فورًا، وتستمر عدّادات الفترة التجريبية.'
      : 'Switch subscriptions off? Every pause is lifted at once. Trial clocks keep running.')) return;
    setBusy(true); setNote(''); setBad(false);
    try {
      const saved: Config = await request('/api/v1/billing/config', { method: 'PUT', body: JSON.stringify(changes) });
      setConfig(saved); setDraft(draftFromConfig(saved));
      setNote(ar ? 'حُفظت الإعدادات.' : 'Settings saved.');
      afterChange();
    } catch (error) { fail(error); } finally { setBusy(false); }
  }
  const edit = (patch: Partial<ConfigDraft>) => setDraft((old) => (old ? { ...old, ...patch } : old));

  if (!config || !draft || !listing) return <section className="panel nq-bill" aria-busy={!note}>{note ? <div className="nq-bill-note nq-bill-bad" role="alert">{note}</div> : <p className="nq-bill-hint">{ar ? 'جارٍ التحميل…' : 'Loading…'}</p>}</section>;

  const field = (label: string, key: keyof ConfigDraft, suffix = '') => (
    <label>{label}<span className="nq-bill-input"><input inputMode="decimal" value={String(draft[key])} onChange={(event) => edit({ [key]: event.target.value } as Partial<ConfigDraft>)} />{suffix && <em>{suffix}</em>}</span></label>
  );
  const selectedRow = listing.companies.find((row) => row.company_id === selected) || null;
  const sample = 10; // the example under the settings is for a company with ten vehicles

  return <div className="nq-bill-admin">
    <section className="panel nq-bill" aria-label={ar ? 'إعدادات الاشتراكات' : 'Subscription settings'}>
      <div className="nq-bill-head"><div><h3>{ar ? 'إعدادات الاشتراكات' : 'Subscription settings'}</h3>
        <p className="nq-bill-hint">{ar ? 'تنطبق على كل الشركات. الاشتراكات متوقفة إلى أن تفعّلها هنا.' : 'These apply to every company. Subscriptions stay off until you switch them on here.'}</p></div>
        <span className={`nq-bill-chip nq-bill-${config.enabled ? 'ok' : 'quiet'}`} data-testid="switch-state">{config.enabled ? (ar ? 'مفعّلة' : 'On') : (ar ? 'متوقفة' : 'Off')}</span></div>
      <form className="nq-bill-settings" onSubmit={(event) => { event.preventDefault(); void save(); }}>
        <label className="nq-bill-switch"><input type="checkbox" checked={draft.enabled} onChange={(event) => edit({ enabled: event.target.checked })} />
          <span>{ar ? 'تفعيل نظام الاشتراكات' : 'Subscriptions are switched on'}</span></label>
        {field(ar ? 'العملة (ثلاثة أحرف)' : 'Currency (three letters)', 'currency')}
        {field(ar ? `أيام الفترة التجريبية (0–${LIMITS.trial_days})` : `Free trial days (0–${LIMITS.trial_days})`, 'trial_days')}
        {field(ar ? 'سعر المركبة الواحدة لشهر' : 'Price of one vehicle for one month', 'price', draft.currency.toUpperCase())}
        {field(ar ? 'خصم الدفع كل ٣ أشهر' : 'Discount for paying 3 months at a time', 'discount_quarterly', '%')}
        {field(ar ? 'خصم الدفع سنويًا' : 'Discount for paying a year at a time', 'discount_yearly', '%')}
        {field(ar ? 'الضريبة' : 'Tax added to the price', 'tax', '%')}
        {field(ar ? `أيام السماح بعد انتهاء الفترة (0–${LIMITS.grace_days})` : `Grace days after a period ends (0–${LIMITS.grace_days})`, 'grace_days')}
        {field(ar ? `إصدار الفاتورة قبل الفترة بـ (أيام، 0–${LIMITS.invoice_lead_days})` : `Issue the invoice this many days before (0–${LIMITS.invoice_lead_days})`, 'invoice_lead_days')}
        {problem && <div className="nq-bill-note nq-bill-bad nq-bill-wide" role="alert" data-testid="settings-problem">{problem}</div>}
        {!problem && <p className="nq-bill-hint nq-bill-wide" data-testid="example">{exampleLine(draft, sample, lang)}</p>}
        <div className="nq-bill-actions nq-bill-wide">
          <button className="primary" type="submit" disabled={busy || Boolean(problem) || !changed}>{ar ? 'حفظ الإعدادات' : 'Save settings'}</button>
          <button type="button" className="refresh" disabled={!changed} onClick={() => setDraft(draftFromConfig(config))}>{ar ? 'تراجع عن التغييرات' : 'Undo changes'}</button>
        </div>
      </form>
      {note && <div className={`nq-bill-note ${bad ? 'nq-bill-bad' : ''}`} role={bad ? 'alert' : 'status'} data-testid="note">{note}</div>}
    </section>

    <section className="panel nq-bill" aria-label={ar ? 'اشتراكات الشركات' : 'Companies'}>
      <h3>{ar ? 'اشتراكات الشركات' : 'Companies'}</h3>
      {listing.companies.length === 0
        ? <p className="nq-bill-hint">{ar ? 'لا توجد شركات.' : 'There are no companies.'}</p>
        : <div className="table-wrap"><table className="nq-bill-table"><thead><tr>
          <th>{ar ? 'الشركة' : 'Company'}</th><th>{ar ? 'الحالة' : 'Status'}</th><th>{ar ? 'المركبات' : 'Vehicles'}</th><th>{ar ? 'الخطة' : 'Plan'}</th>
          <th>{ar ? 'حتى' : 'Until'}</th><th>{ar ? 'فاتورة مفتوحة' : 'Open invoice'}</th><th /></tr></thead>
          <tbody>{listing.companies.map((row) => {
            const until = row.status === 'trialing' ? row.trial_ends_at : row.status === 'active' ? row.paid_until : row.status === 'past_due' ? row.grace_ends_at : null;
            return <tr key={row.company_id} data-company={row.name} className={row.company_id === selected ? 'is-selected' : ''}>
              <td>{row.name}{row.note ? <><br /><small>{row.note}</small></> : null}</td>
              <td><span className={`nq-bill-chip nq-bill-${statusTone(row.status)}`}>{statusText(row.status, lang)}</span></td>
              <td>{row.vehicles}</td>
              <td>{row.billing_period ? periodText(row.billing_period, lang) : '—'}{row.has_own_price ? <><br /><small>{ar ? 'سعر خاص' : 'special price'}</small></> : null}</td>
              <td dir="ltr">{day(until)}</td>
              <td dir="ltr">{row.open_invoice ? <>{row.open_invoice.number}<br /><small>{money(row.open_invoice.total, row.open_invoice.currency)}</small></> : '—'}</td>
              <td><button type="button" className="refresh" aria-pressed={row.company_id === selected} onClick={() => setSelected(row.company_id === selected ? null : row.company_id)}>{ar ? 'إدارة' : 'Manage'}</button></td>
            </tr>;
          })}</tbody></table></div>}
    </section>

    {selectedRow && <>
      {/* a change made inside the company page only refreshes the table: reloading the page itself would wipe the note it just showed */}
      <CompanyPanel request={request} lang={lang} role="super_admin" companyId={selectedRow.company_id} refreshKey={tick} onChanged={() => { void load(); }} />
      {listing.enabled && <CompanyTools key={selectedRow.company_id} request={request} lang={lang} row={selectedRow} onChanged={afterChange} />}
    </>}
  </div>;
}

function CompanyTools({ request, lang, row, onChanged }: { request: Request; lang: Lang; row: Row; onChanged: () => void }) {
  const ar = lang === 'ar';
  const [price, setPrice] = useState(row.has_own_price ? row.unit_price || '' : '');
  const [extend, setExtend] = useState('');
  const [text, setText] = useState(row.note || '');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [bad, setBad] = useState(false);

  async function send(payload: object, done: string, ask = '') {
    if (busy) return;
    if (ask && !window.confirm(ask)) return;
    setBusy(true); setNote(''); setBad(false);
    try {
      await request(`/api/v1/billing/companies/${row.company_id}`, { method: 'PUT', body: JSON.stringify(payload) });
      setNote(done); onChanged();
    } catch (error) { setBad(true); setNote(failureText(error, lang)); } finally { setBusy(false); }
  }
  const check = (problem: string) => { if (problem) { setBad(true); setNote(problem); return false; } return true; };

  return <section className="panel nq-bill" aria-label={ar ? `أدوات ${row.name}` : `Tools for ${row.name}`} data-testid="tools">
    <h3>{ar ? `أدوات الشركة: ${row.name}` : `Tools for ${row.name}`}</h3>
    <div className="nq-bill-tools">
      <div className="nq-bill-tool">
        <label className="nq-bill-switch"><input type="checkbox" checked={Boolean(row.exempt)} disabled={busy}
          onChange={(event) => void send({ exempt: event.target.checked }, event.target.checked ? (ar ? 'الشركة معفاة الآن.' : 'The company is free of charge now.') : (ar ? 'أُلغي الإعفاء.' : 'The exemption is removed.'))} />
          <span>{ar ? 'معفاة من الرسوم (لا فواتير ولا إيقاف)' : 'Free of charge (no invoices, never paused)'}</span></label>
      </div>
      <div className="nq-bill-tool">
        <label>{ar ? `سعر خاص لهذه الشركة (لكل مركبة في الشهر)` : 'Special price for this company (per vehicle per month)'}
          <span className="nq-bill-input"><input inputMode="decimal" value={price} placeholder={ar ? 'السعر العام' : 'the general price'} onChange={(event) => setPrice(event.target.value)} /></span></label>
        <div className="nq-bill-actions">
          <button type="button" className="primary" disabled={busy} onClick={() => { if (check(priceOverrideProblem(price, lang))) void send({ price_per_vehicle_month: price.trim() }, ar ? 'حُفظ السعر الخاص.' : 'The special price is saved.'); }}>{ar ? 'حفظ السعر' : 'Save price'}</button>
          {row.has_own_price && <button type="button" className="refresh" disabled={busy} onClick={() => void send({ clear_price: true }, ar ? 'عادت الشركة إلى السعر العام.' : 'The company uses the general price again.')}>{ar ? 'العودة للسعر العام' : 'Use the general price'}</button>}
        </div>
      </div>
      <div className="nq-bill-tool">
        <label>{ar ? 'تمديد الفترة التجريبية (بالأيام)' : 'Extend the free trial (days)'}
          <span className="nq-bill-input"><input inputMode="numeric" value={extend} onChange={(event) => setExtend(event.target.value)} /></span></label>
        <div className="nq-bill-actions"><button type="button" className="primary" disabled={busy} onClick={() => { if (check(extendProblem(extend, lang))) void send({ trial_extend_days: Number(extend) }, ar ? 'مُدّدت الفترة التجريبية.' : 'The trial is extended.'); }}>{ar ? 'إضافة الأيام' : 'Add the days'}</button></div>
      </div>
      <div className="nq-bill-tool">
        <p className="nq-bill-hint">{ar ? 'لشركة توقفت ثم عادت: تُلغى الفواتير المفتوحة وتصدر فاتورة جديدة للفترة التي تبدأ الآن، ولها أيام السماح لتدفعها.'
          : 'For a company that was paused and is coming back: open invoices are cancelled and a new invoice is issued for the period that starts now; the company has the grace days to pay it.'}</p>
        <div className="nq-bill-actions"><button type="button" className="refresh" disabled={busy} onClick={() => void send({ restart: true }, ar ? 'بدأت الفوترة من جديد.' : 'Billing starts again from today.',
          ar ? 'بدء الفوترة من جديد من اليوم؟ ستُلغى الفواتير المفتوحة.' : 'Start billing again from today? Open invoices will be cancelled.')}>{ar ? 'بدء الفوترة من اليوم' : 'Start billing again from today'}</button></div>
      </div>
      <div className="nq-bill-tool">
        <label>{ar ? 'ملاحظة (للمدير العام فقط)' : 'Note (visible to the super administrator only)'}
          <textarea value={text} maxLength={NOTE_MAX} rows={2} onChange={(event) => setText(event.target.value)} /></label>
        <div className="nq-bill-actions"><button type="button" className="primary" disabled={busy || text.trim() === (row.note || '')} onClick={() => void send({ note: text.trim() }, ar ? 'حُفظت الملاحظة.' : 'The note is saved.')}>{ar ? 'حفظ الملاحظة' : 'Save note'}</button></div>
      </div>
    </div>
    {note && <div className={`nq-bill-note ${bad ? 'nq-bill-bad' : ''}`} role={bad ? 'alert' : 'status'} data-testid="tools-note">{note}</div>}
  </section>;
}
