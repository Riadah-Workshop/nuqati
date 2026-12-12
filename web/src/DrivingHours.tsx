// Driving hours (December 2026): every driver's time since his last break, today and this week, and what was broken, worked out by
// the server from the trips. The company chooses its checks and the values per vehicle class in "Rules"; a new company starts with
// the TGA values for every class. What the page reads and shows: drivingHoursUi.ts. The server: backend/app/features/driving_hours.py.
import { Fragment, useEffect, useRef, useState } from 'react';
import { CHECKS, CHECK_TEXT, CLASSES, CLASS_TEXT, FIELDS, FIELD_TEXT, hm, readReport, readSettings, reportCsv, settingsBody, settingsProblem, shown, sorted,
  status, summary, typed, unit, when, withTga, type Field, type Lang, type Report, type Settings } from './drivingHoursUi';
import './driving-hours.css';

type Request = (path: string, options?: RequestInit) => Promise<any>;

export default function DrivingHours({ companyId, lang, canChange, request }: { companyId: string; lang: Lang; canChange: boolean; request: Request }) {
  const en = lang === 'en';
  const call = useRef(request); call.current = request;
  const [days, setDays] = useState(7);
  const [report, setReport] = useState<Report | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [draft, setDraft] = useState<Settings | null>(null);
  const [texts, setTexts] = useState<Record<string, string>>({});
  const [rulesOpen, setRulesOpen] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [search, setSearch] = useState('');
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const query = (extra: string) => (companyId ? `?company_id=${companyId}&` : '?') + extra;

  useEffect(() => {
    let alive = true;
    setError('');
    call.current('/api/v1/fleet/driving-hours' + query(`days=${days}`)).then(r => { if (alive) setReport(readReport(r)); }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [companyId, days, reload]);
  useEffect(() => {
    let alive = true;
    call.current('/api/v1/fleet/driving-hours/settings' + (companyId ? `?company_id=${companyId}` : ''))
      .then(r => { if (alive) { const s = readSettings(r); setSettings(s); setDraft(s); setTexts({}); } }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [companyId]);
  // the times move on their own: read again every two minutes while the page is open
  useEffect(() => { const t = window.setInterval(() => setReload(n => n + 1), 120_000); return () => window.clearInterval(t); }, []);

  function exportCsv() {
    if (!report) return;
    const url = URL.createObjectURL(new Blob(['﻿' + reportCsv(report, lang)], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a'); a.href = url; a.download = `nuqati-driving-hours-${new Date().toISOString().slice(0, 10)}.csv`; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function setValue(cls: string, field: Field, text: string) {
    if (!draft) return;
    setTexts(t => ({ ...t, [cls + field]: text }));
    setDraft({ ...draft, classes: { ...draft.classes, [cls]: { ...draft.classes[cls], [field]: typed(field, text) } } });
  }

  async function save() {
    if (!draft) return;
    const why = settingsProblem(draft, lang);
    if (why) { setError(why); return; }
    setBusy(true); setError(''); setNote('');
    try {
      const r = await call.current('/api/v1/fleet/driving-hours/settings', { method: 'PUT', body: JSON.stringify(settingsBody(companyId, draft)) });
      const s = readSettings(r); setSettings(s); setDraft(s); setTexts({});
      setNote(en ? 'Saved. Drivers see the new values in the app within a few minutes.' : 'حُفظت. يرى السائقون القيم الجديدة في التطبيق خلال دقائق.');
      setReload(n => n + 1);
    } catch (r) { setError(String(r)); } finally { setBusy(false); }
  }

  const changed = JSON.stringify(draft) !== JSON.stringify(settings);
  const totals = report ? summary(report) : null;
  const rows = report ? sorted(report.rows, search) : [];
  return <section className="panel nq-dh" aria-busy={!report}>
    <div className="nq-dh-head">
      <div className="nq-dh-tiles">
        <div className="nq-dh-tile"><strong>{totals?.driving ?? '–'}</strong><span>{en ? 'Driving now' : 'يقودون الآن'}</span></div>
        <div className={`nq-dh-tile${totals?.overdue ? ' is-over' : ''}`}><strong>{totals?.overdue ?? '–'}</strong><span>{en ? 'Break overdue now' : 'متأخرون عن الاستراحة الآن'}</span></div>
        <div className="nq-dh-tile"><strong>{totals?.findings ?? '–'}</strong><span>{en ? `Breaches, last ${days} days` : `مخالفات آخر ${days} أيام`}</span></div>
      </div>
      <div className="nq-dh-bar">
        <input className="nq-dh-search" type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder={en ? 'Search drivers' : 'ابحث عن سائق'} aria-label={en ? 'Search drivers' : 'ابحث عن سائق'}/>
        <select value={days} onChange={e => setDays(Number(e.target.value))} aria-label={en ? 'Period' : 'الفترة'}>
          {[1, 7, 14, 31].map(d => <option key={d} value={d}>{en ? (d === 1 ? 'Today and yesterday' : `Last ${d} days`) : (d === 1 ? 'اليوم وأمس' : d === 7 ? 'آخر 7 أيام' : `آخر ${d} يومًا`)}</option>)}
        </select>
        <button type="button" onClick={exportCsv} disabled={!report?.rows.length}>{en ? 'Export' : 'تصدير'}</button>
        <button type="button" className={rulesOpen ? 'is-active' : ''} aria-expanded={rulesOpen} onClick={() => setRulesOpen(o => !o)}>{en ? 'Rules' : 'القواعد'}</button>
      </div>
    </div>
    {error && <div className="notice error" role="alert">{error}</div>}
    {note && <div className="notice" role="status">{note}</div>}

    {rulesOpen && draft && <div className="nq-dh-rules">
      <p className="nq-dh-hint">{en ? 'A new company starts with the Transport General Authority values for every vehicle class. Choose the checks you use and change any value. Nothing here lowers a driver\'s score.'
        : 'تبدأ كل شركة جديدة بقيم الهيئة العامة للنقل لكل فئات المركبات. اختر الفحوص التي تستخدمها وغيّر أي قيمة. لا يؤثر شيء هنا على نقاط السائق.'}</p>
      <label className="nq-dh-switch"><input type="checkbox" checked={draft.enabled} disabled={!canChange} onChange={e => setDraft({ ...draft, enabled: e.target.checked })}/>
        <span>{en ? 'Driving hours are on for this company' : 'ساعات القيادة مفعّلة لهذه الشركة'}</span></label>
      <div className="nq-dh-checks">
        {CHECKS.map(c => <label key={c} className="nq-dh-check"><input type="checkbox" checked={draft.checks[c]} disabled={!canChange || !draft.enabled}
          onChange={e => setDraft({ ...draft, checks: { ...draft.checks, [c]: e.target.checked } })}/>
          <span><strong>{CHECK_TEXT[c][en ? 0 : 1]}</strong><small>{CHECK_TEXT[c][en ? 2 : 3]}</small></span></label>)}
      </div>
      <div className="nq-dh-table-wrap">
        <table className="nq-dh-values">
          <thead><tr><th>{en ? 'Value' : 'القيمة'}</th>{CLASSES.map(k => <th key={k} title={CLASS_TEXT[k][en ? 0 : 1]}>{CLASS_TEXT[k][en ? 0 : 1]}</th>)}</tr></thead>
          <tbody>{FIELDS.map(f => <tr key={f} className={draft.checks[FIELD_TEXT[f][2]] ? '' : 'is-off'}>
            <th scope="row">{FIELD_TEXT[f][en ? 0 : 1]} <small>({unit(f) === 'h' ? (en ? 'hours' : 'ساعات') : unit(f) === 'min' ? (en ? 'minutes' : 'دقائق') : (en ? 'days' : 'أيام')})</small></th>
            {CLASSES.map(k => <td key={k}><input inputMode="decimal" value={texts[k + f] ?? shown(f, draft.classes[k][f])} disabled={!canChange || !draft.enabled}
              aria-label={`${FIELD_TEXT[f][en ? 0 : 1]} · ${CLASS_TEXT[k][en ? 0 : 1]}`} onChange={e => setValue(k, f, e.target.value)}/></td>)}
          </tr>)}</tbody>
        </table>
      </div>
      {canChange && <div className="nq-dh-actions">
        <button type="button" onClick={() => { setDraft(withTga(draft)); setTexts({}); }}>{en ? 'Use TGA values' : 'استخدم قيم الهيئة'}</button>
        <button type="button" onClick={() => { setDraft(settings); setTexts({}); }} disabled={!changed || busy}>{en ? 'Cancel' : 'إلغاء'}</button>
        <button type="button" className="primary" onClick={() => void save()} disabled={!changed || busy}>{busy ? (en ? 'Saving…' : 'جارٍ الحفظ…') : (en ? 'Save rules' : 'حفظ القواعد')}</button>
      </div>}
      {!canChange && <p className="nq-dh-hint">{en ? 'Only the company admin changes the rules.' : 'مدير الشركة فقط يغيّر القواعد.'}</p>}
    </div>}

    {report && !report.enabled && <p className="nq-dh-empty">{en ? 'Driving hours are off for this company. Turn them on in Rules.' : 'ساعات القيادة متوقفة لهذه الشركة. فعّلها من القواعد.'}</p>}
    {report && report.enabled && !rows.length && <p className="nq-dh-empty">{en ? 'No drivers to show.' : 'لا يوجد سائقون للعرض.'}</p>}
    {report && report.enabled && rows.length > 0 && <div className="nq-dh-table-wrap">
      <table className="nq-dh-drivers">
        <thead><tr><th>{en ? 'Driver' : 'السائق'}</th><th>{en ? 'Now' : 'الآن'}</th><th>{en ? 'Since break' : 'منذ الاستراحة'}</th><th>{en ? 'Today' : 'اليوم'}</th>
          <th>{en ? 'This week' : 'هذا الأسبوع'}</th><th>{en ? 'Breaches' : 'المخالفات'}</th></tr></thead>
        <tbody>{rows.map(r => { const s = status(r, lang); const isOpen = open === r.driver_id; return <Fragment key={r.driver_id}>
          <tr className={isOpen ? 'is-open' : ''}>
            <th scope="row"><span className="nq-dh-name">{r.name}</span><small>{CLASS_TEXT[r.vehicle_class]?.[en ? 0 : 1] || r.vehicle_class}</small></th>
            <td><span className={`nq-dh-status is-${s.tone}`}>{s.text}</span></td>
            <td>{r.driving_now ? hm(r.since_break_min, lang) : '–'}</td>
            <td>{hm(r.today_min, lang)}</td>
            <td>{hm(r.week_min, lang)}</td>
            <td>{r.findings.length ? <button type="button" className="nq-dh-count" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : r.driver_id)}>{r.findings.length}</button> : <span className="nq-dh-none">0</span>}</td>
          </tr>
          {isOpen && <tr className="nq-dh-detail"><td colSpan={6}><ul>{r.findings.map((f, i) => <li key={i}>
            <strong>{CHECK_TEXT[f.check][en ? 0 : 1]}</strong><span>{when(f.at, lang)}</span><em>{en ? `${hm(f.over_min, lang)} over` : `تجاوز ${hm(f.over_min, lang)}`}</em></li>)}</ul></td></tr>}
        </Fragment>; })}</tbody>
      </table>
    </div>}
  </section>;
}
