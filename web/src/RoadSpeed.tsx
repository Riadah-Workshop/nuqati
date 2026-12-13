// Road Speed (December 2026): speeding judged by the road's own limit. Streets 80; main roads 90 to 110 (110 without a sign); highways
// 120 to 140 (140 without a sign); trucks and buses keep their ceiling. Each company chooses Off, Trial or On in Configuration.
// What is read and shown: roadSpeedUi.ts. The server: backend/app/features/road_speed.py and backend/app/road_speed_check.py.
import { useEffect, useRef, useState } from 'react';
import { DEFAULT_RULES, FIELDS, FIELD_TEXT, knownShare, line, mapLink, readReport, readRules, ruleText, rulesProblem, status, wrongShare, type Field, type Lang, type Report, type Rules } from './roadSpeedUi';
import './road-speed.css';

type Request = (path: string, options?: RequestInit) => Promise<any>;

export default function RoadSpeed({ companyId, lang, canReview, canChange, request }: { companyId: string; lang: Lang; canReview: boolean; canChange: boolean; request: Request }) {
  const en = lang === 'en';
  const call = useRef(request); call.current = request;
  const [days, setDays] = useState(14);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [draft, setDraft] = useState<Rules | null>(null);
  const [texts, setTexts] = useState<Partial<Record<Field, string>>>({});
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const when = (iso: string) => new Date(iso).toLocaleString(en ? 'en-GB' : 'ar-SA', { timeZone: 'Asia/Riyadh', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

  useEffect(() => {
    let alive = true;
    const q = new URLSearchParams({ days: String(days) }); if (companyId) q.set('company_id', companyId);
    call.current(`/api/v1/fleet/road-speed?${q}`).then(r => { if (alive) { const rep = readReport(r); setReport(rep); setDraft(d => d ?? rep.rules); } }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [companyId, days, reload]);

  async function review(id: number, value: 'correct' | 'wrong') {
    setError('');
    try { await call.current(`/api/v1/fleet/road-speed/${id}/review`, { method: 'POST', body: JSON.stringify({ review: value }) }); setReload(n => n + 1); }
    catch (r) { setError(String(r)); }
  }

  async function saveRules() {
    if (!draft) return;
    const why = rulesProblem(draft, lang);
    if (why) { setError(why); return; }
    setSaving(true); setError(''); setNote('');
    try {
      const r = await call.current('/api/v1/fleet/road-speed/rules', { method: 'PUT', body: JSON.stringify({ ...(companyId ? { company_id: Number(companyId) } : {}), rules: draft }) });
      setDraft(readRules((r as any)?.rules)); setTexts({});
      setNote(en ? 'Saved. Trips from now on are checked with these numbers.' : 'حُفظت. تُفحص الرحلات من الآن بهذه الأرقام.');
      setReload(n => n + 1);
    } catch (r) { setError(String(r)); } finally { setSaving(false); }
  }

  const wrong = report ? wrongShare(report.reviewed) : null;
  const modeText = report?.mode === 'on' ? (en ? 'On: counted in scores' : 'مفعّل: محسوبة في النقاط') : report?.mode === 'trial' ? (en ? 'Trial: listed only' : 'تجربة: عرض فقط') : (en ? 'Off' : 'متوقف');
  return <section className="panel nq-rs">
    <div className="nq-rs-rule">
      <strong>{en ? 'The rule' : 'القاعدة'}</strong>
      <span>{ruleText(report?.rules ?? DEFAULT_RULES, lang)}</span>
      <button type="button" className="nq-rs-rules-toggle" aria-expanded={rulesOpen} onClick={() => setRulesOpen(o => !o)}>{rulesOpen ? (en ? 'Close' : 'إغلاق') : (canChange ? (en ? 'Change the numbers' : 'تغيير الأرقام') : (en ? 'Show the numbers' : 'عرض الأرقام'))}</button>
    </div>
    {rulesOpen && draft && <div className="nq-rs-rules">
      <div className="nq-rs-fields">{(Object.keys(FIELDS) as Field[]).map(k => <label key={k}>
        <span>{FIELD_TEXT[k][en ? 0 : 1]}</span>
        <span className="nq-rs-input"><input inputMode="numeric" disabled={!canChange} value={texts[k] ?? String(draft[k])}
          onChange={e => { const t = e.target.value; setTexts(x => ({ ...x, [k]: t })); setDraft({ ...draft, [k]: t.trim() === '' ? NaN : Number(t) }); }}/>
          <small>{FIELD_TEXT[k][2] === 's' ? (en ? 's' : 'ث') : (en ? 'km/h' : 'كم/س')}</small></span>
      </label>)}
        <label className="nq-rs-check"><input type="checkbox" disabled={!canChange} checked={draft.use_signs} onChange={e => setDraft({ ...draft, use_signs: e.target.checked })}/>
          <span>{en ? 'Use speed signs from the map on main roads and highways' : 'استخدام لوحات السرعة من الخريطة على الطرق الرئيسية والسريعة'}</span></label>
      </div>
      {canChange ? <div className="nq-rs-rules-actions">
        <button type="button" onClick={() => { setDraft({ ...DEFAULT_RULES }); setTexts({}); }}>{en ? 'Back to the defaults' : 'العودة للقيم الافتراضية'}</button>
        <button type="button" className="primary" disabled={saving} onClick={() => void saveRules()}>{saving ? (en ? 'Saving…' : 'جارٍ الحفظ…') : (en ? 'Save' : 'حفظ')}</button>
      </div> : <p className="nq-rs-note">{en ? 'Only the company admin changes the numbers.' : 'مدير الشركة فقط يغيّر الأرقام.'}</p>}
    </div>}
    {note && <div className="notice" role="status">{note}</div>}
    <div className="nq-rs-tiles">
      <div className="nq-rs-tile"><strong>{report ? modeText : '…'}</strong><span>{en ? 'This company (change it in Configuration)' : 'هذه الشركة (غيّرها من الإعدادات)'}</span></div>
      <div className="nq-rs-tile"><strong>{report ? `${knownShare(report.km)}%` : '–'}</strong><span>{en ? `Driven km with a known limit (${report?.trips ?? 0} trips)` : `كم بحد معروف (${report?.trips ?? 0} رحلة)`}</span></div>
      <div className="nq-rs-tile"><strong>{report?.findings.length ?? '–'}</strong><span>{en ? `Findings, last ${days} days` : `نتائج آخر ${days} يوماً`}</span></div>
      <div className={`nq-rs-tile${wrong !== null && wrong > 5 ? ' is-warn' : ''}`}><strong>{wrong === null ? '–' : `${wrong}%`}</strong><span>{en ? 'Marked wrong by a manager (go live at 5% or less)' : 'خاطئة حسب المراجعة (التفعيل عند 5% أو أقل)'}</span></div>
    </div>
    <div className="nq-rs-bar">
      <select value={days} onChange={e => setDays(Number(e.target.value))} aria-label={en ? 'Period' : 'الفترة'}>
        {[7, 14, 30, 90].map(d => <option key={d} value={d}>{en ? `Last ${d} days` : `آخر ${d} يوماً`}</option>)}
      </select>
      {report && !report.loaded && <span className="nq-rs-note">{en ? 'Road data is not loaded yet: trips are checked once it is.' : 'بيانات الطرق لم تُحمّل بعد: تُفحص الرحلات بعد تحميلها.'}</span>}
      {report?.loaded && report.builtAt && <span className="nq-rs-note">{en ? `Road data from ${report.builtAt.slice(0, 10)} (© OpenStreetMap contributors)` : `بيانات الطرق بتاريخ ${report.builtAt.slice(0, 10)} (© OpenStreetMap contributors)`}</span>}
    </div>
    {error && <div className="notice error" role="alert">{error}</div>}
    {report && report.mode === 'off' && !report.findings.length && <p className="nq-rs-empty">{en ? 'Off for this company. Choose Trial or On in Configuration.' : 'متوقف لهذه الشركة. اختر تجربة أو مفعّل من الإعدادات.'}</p>}
    {report && report.mode !== 'off' && !report.findings.length && <p className="nq-rs-empty">{en ? 'No speeding against the road limits in this period.' : 'لا تجاوز لحدود الطرق في هذه الفترة.'}</p>}
    <ul className="nq-rs-list">{report?.findings.map(f => <li key={f.id} className={f.review ? 'is-done' : ''}>
      <div className="nq-rs-main">
        <strong>{line(f, lang)}</strong>
        <span dir="auto">{f.driver} · {f.plate_number} · {when(f.started_at)}</span>
        <small>{status(f, lang)}{f.review ? ` · ${f.review === 'correct' ? (en ? 'Checked: correct' : 'رُوجعت: صحيحة') : (en ? 'Checked: wrong' : 'رُوجعت: خاطئة')}` : ''}</small>
      </div>
      <div className="nq-rs-actions">
        {mapLink(f) && <a href={mapLink(f)} target="_blank" rel="noopener noreferrer">{en ? 'Map' : 'الخريطة'}</a>}
        {canReview && <><button type="button" onClick={() => void review(f.id, 'correct')} aria-pressed={f.review === 'correct'}>{en ? 'Correct' : 'صحيحة'}</button>
          <button type="button" className="is-warn" onClick={() => void review(f.id, 'wrong')} aria-pressed={f.review === 'wrong'}>{en ? 'Wrong' : 'خاطئة'}</button></>}
      </div>
    </li>)}</ul>
  </section>;
}
