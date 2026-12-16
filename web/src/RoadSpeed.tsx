// Road Speed (December 2026): speeding judged by the road's own limit, laid out like Live Tracking: the findings on the left, the map
// in the middle, the chosen finding on the right with its facts and the Correct / Wrong review. Every number is the company's own
// ("Change the numbers"). What is read and shown: roadSpeedUi.ts. The server: backend/app/features/road_speed.py, road_speed_check.py.
import { useEffect, useMemo, useRef, useState } from 'react';
import LiveFleetMap from './LiveFleetMap';
import { Bike, BusFront, CarFront, ChevronDown, Minus, Plus, Truck } from 'lucide-react';
import { CLASSES, CLASS_LOOK, DEFAULT_RULES, FIELDS, GROUPS, GROUP_TEXT, NAME_MAX, STEP, example, knownShare, line, mapLink, readReport, readRules, roadName, ruleText, rulesProblem, shown, sourceName, status, wrongShare,
  type Field, type Filter, type Group, type Lang, type Report, type Rules } from './roadSpeedUi';
import './road-speed.css';

type Request = (path: string, options?: RequestInit) => Promise<any>;
const GROUP_ICON = { lv: CarFront, hv: Truck, bu: BusFront, mc: Bike } as const;

export default function RoadSpeed({ companyId, lang, canReview, canChange, request }: { companyId: string; lang: Lang; canReview: boolean; canChange: boolean; request: Request }) {
  const en = lang === 'en';
  const call = useRef(request); call.current = request;
  const [days, setDays] = useState(14);
  const [filter, setFilter] = useState<Filter>('all');
  const [report, setReport] = useState<Report | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [draft, setDraft] = useState<Rules | null>(null);
  const [texts, setTexts] = useState<Partial<Record<Field, string>>>({});
  const [group, setGroup] = useState<Group>('lv');
  const [namesOpen, setNamesOpen] = useState(false);
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const when = (iso: string) => new Date(iso).toLocaleString(en ? 'en-GB' : 'ar-SA', { timeZone: 'Asia/Riyadh', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

  useEffect(() => {
    let alive = true;
    const q = new URLSearchParams({ days: String(days) }); if (companyId) q.set('company_id', companyId);
    call.current(`/api/v1/fleet/road-speed?${q}`).then(r => { if (alive) { const rep = readReport(r); setReport(rep); setDraft(d => d ?? rep.rules); } }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [companyId, days, reload]);

  const list = useMemo(() => report ? shown(report.findings, filter) : [], [report, filter]);
  const open = report?.findings.find(f => f.id === selected) ?? null;
  // every finding with a place is a mark on the map; the chosen one gets the pin and the map flies to it
  const marks = useMemo(() => list.filter(f => f.latitude !== null && f.longitude !== null).map(f => ({ id: f.id, driver_id: 0, type: f.kind, latitude: f.latitude as number,
    longitude: f.longitude as number, recorded_at: f.started_at, value: f.peak_kmh, layer: 'active' as const, label: line(f, lang, report?.rules.names), detail: `${f.driver} · ${f.plate_number}` })), [list, lang]);
  const pin: [number, number] | null = open && open.latitude !== null && open.longitude !== null ? [open.latitude, open.longitude] : null;
  const focus = pin ? { latitude: pin[0], longitude: pin[1], key: `rs-${open!.id}` } : null;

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
      setNote(en ? 'Saved. Drivers’ apps and the next trips use these numbers.' : 'حُفظت. تطبيقات السائقين والرحلات القادمة تستخدم هذه الأرقام.');
      setReload(n => n + 1);
    } catch (r) { setError(String(r)); } finally { setSaving(false); }
  }

  // Off, Trial or On, set here since December 2026 (it was under Configuration, Risk levels).
  async function saveMode(mode: 'off' | 'trial' | 'on') {
    if (!report || report.mode === mode) return;
    setError(''); setNote('');
    try {
      await call.current('/api/v1/fleet/road-speed/mode', { method: 'PUT', body: JSON.stringify({ ...(companyId ? { company_id: Number(companyId) } : {}), mode }) });
      setReport({ ...report, mode });
      setNote(mode === 'on' ? (en ? 'On: drivers are warned and the stretches count in scores.' : 'مفعّل: يُنبَّه السائق وتُحسب في النقاط.')
        : mode === 'trial' ? (en ? 'Trial: drivers are warned, scores do not change.' : 'تجربة: يُنبَّه السائق دون تغيير النقاط.') : (en ? 'Off: nothing is checked.' : 'متوقف: لا يُفحص شيء.'));
    } catch (r) { setError(String(r)); }
  }

  const wrong = report ? wrongShare(report.reviewed) : null;
  const toReview = report ? report.findings.filter(f => !f.review).length : 0;
  const modeText = report?.mode === 'on' ? (en ? 'On' : 'مفعّل') : report?.mode === 'trial' ? (en ? 'Trial' : 'تجربة') : (en ? 'Off' : 'متوقف');
  return <section className="panel nq-lt nq-pt nq-rs" dir={en ? 'ltr' : 'rtl'}>
    <div className="nq-rs-head">
      <div className="nq-rs-tiles">
        <div className={`nq-rs-tile is-mode-${report?.mode ?? 'off'}`}>
          {canChange && report ? <div className="nq-rs-mode" role="radiogroup" aria-label={en ? 'Speeding by road limit' : 'السرعة حسب حد الطريق'}>
            {(['off', 'trial', 'on'] as const).map(m => <button key={m} type="button" role="radio" aria-checked={report.mode === m} className={report.mode === m ? `is-on is-${m}` : ''} onClick={() => void saveMode(m)}>
              {m === 'on' ? (en ? 'On' : 'مفعّل') : m === 'trial' ? (en ? 'Trial' : 'تجربة') : (en ? 'Off' : 'متوقف')}</button>)}
          </div> : <strong>{report ? modeText : '…'}</strong>}
          <span>{report?.mode === 'on' ? (en ? 'Drivers warned · counts in scores' : 'تنبيه السائق · تُحسب في النقاط') : report?.mode === 'trial' ? (en ? 'Drivers warned · scores unchanged' : 'تنبيه السائق · دون تغيير النقاط') : (en ? 'Nothing is checked' : 'لا يُفحص شيء')}</span></div>
        <div className="nq-rs-tile"><strong>{report ? `${knownShare(report.km)}%` : '–'}</strong><span>{en ? `of driven km with a known limit · ${report?.trips ?? 0} trips` : `من الكيلومترات بحد معروف · ${report?.trips ?? 0} رحلة`}</span></div>
        <div className="nq-rs-tile"><strong>{report?.findings.length ?? '–'}</strong><span>{en ? `over the limit · last ${days} days` : `تجاوزات · آخر ${days} يوماً`}</span></div>
        <div className={`nq-rs-tile${wrong !== null && wrong > 5 ? ' is-warn' : ''}`}><strong>{wrong === null ? '–' : `${wrong}%`}</strong><span>{en ? 'marked wrong (go live at 5% or less)' : 'خاطئة (التفعيل عند 5% أو أقل)'}</span></div>
      </div>
      <div className="nq-rs-rule">
        <span>{ruleText(report?.rules ?? DEFAULT_RULES, lang)}{en ? ' Heavy vehicles, buses and motorcycles have their own numbers.' : ' وللمركبات الثقيلة والحافلات والدراجات النارية أرقامها الخاصة.'}</span>
        <button type="button" className="nq-rs-button" aria-expanded={rulesOpen} onClick={() => setRulesOpen(o => !o)}>{rulesOpen ? (en ? 'Close' : 'إغلاق') : (canChange ? (en ? 'Change the numbers' : 'تغيير الأرقام') : (en ? 'Show the numbers' : 'عرض الأرقام'))}</button>
      </div>
    </div>
    {rulesOpen && draft && (() => {
      const set = (k: Field, value: number) => { setTexts(x => { const { [k]: _, ...rest } = x; return rest; }); setDraft({ ...draft, [k]: value }); };
      // A number with − and + (5 km/h or 1 second a step), typed freely too; checked on Save (rulesProblem) and by the server.
      const stepper = (k: Field, label: string, unit: 'kmh' | 'seconds') => {
        const [, lo, hi] = FIELDS[k], v = draft[k], step = STEP[unit];
        return <div className="nq-rs-stepper">
          <button type="button" disabled={!canChange || !(v > lo)} aria-label={`${label} −${step}`} onClick={() => set(k, Math.max(lo, (Number.isFinite(v) ? v : lo) - step))}><Minus size={16}/></button>
          <input inputMode="numeric" disabled={!canChange} aria-label={label} value={texts[k] ?? String(v)}
            onChange={e => { const t = e.target.value; setTexts(x => ({ ...x, [k]: t })); setDraft({ ...draft, [k]: t.trim() === '' ? NaN : Number(t) }); }}/>
          <button type="button" disabled={!canChange || !(v < hi)} aria-label={`${label} +${step}`} onClick={() => set(k, Math.min(hi, (Number.isFinite(v) ? v : lo) + step))}><Plus size={16}/></button>
          <small>{unit === 'kmh' ? (en ? 'km/h' : 'كم/س') : (en ? 'sec' : 'ث')}</small>
        </div>;
      };
      const g = group, gName = GROUP_TEXT[g][en ? 0 : 1];
      return <div className="nq-rs-rules">
        <div className="nq-rs-groups" role="tablist" aria-label={en ? 'Vehicle category' : 'فئة المركبة'}>
          {GROUPS.map(x => { const Icon = GROUP_ICON[x]; return <button key={x} type="button" role="tab" aria-selected={g === x} className={g === x ? 'is-on' : ''} onClick={() => setGroup(x)}>
            <Icon size={18} aria-hidden="true"/><span>{GROUP_TEXT[x][en ? 0 : 1]}</span></button>; })}
        </div>
        <section className="nq-rs-card" aria-label={`${gName} · ${en ? 'speed by road' : 'السرعة حسب الطريق'}`}>
          <header><h3>{en ? 'Speed limit by road colour' : 'حد السرعة حسب لون الطريق'}</h3><span>{gName}</span></header>
          {CLASSES.map(c => { const look = CLASS_LOOK[c]; const name = draft.names[c][en ? 'en' : 'ar']; return <div key={c} className="nq-rs-road">
            <span className={`nq-rs-swatch${look.arrows ? ' has-arrows' : ''}`} style={{ background: look.colour }} aria-hidden="true">{c === 'divided' ? '⇄' : look.arrows ? '→' : ''}</span>
            <span className="nq-rs-road-text"><b>{name}</b><small>{look.map[en ? 0 : 1]}</small></span>
            {stepper(`${g}_${c}_kmh` as Field, `${gName} · ${name}`, 'kmh')}
          </div>; })}
        </section>
        <section className="nq-rs-card" aria-label={`${gName} · ${en ? 'when it is a violation' : 'متى تكون مخالفة'}`}>
          <header><h3>{en ? 'When it is a violation' : 'متى تكون مخالفة'}</h3><span>{gName}</span></header>
          <div className="nq-rs-road"><span className="nq-rs-road-text"><b>{en ? 'Over the limit by more than' : 'تجاوز الحد بأكثر من'}</b></span>
            {stepper(`${g}_margin_kmh` as Field, `${gName} · ${en ? 'over the limit by more than' : 'تجاوز الحد بأكثر من'}`, 'kmh')}</div>
          <div className="nq-rs-road"><span className="nq-rs-road-text"><b>{en ? 'For at least' : 'لمدة لا تقل عن'}</b></span>
            {stepper(`${g}_hold_seconds` as Field, `${gName} · ${en ? 'for at least' : 'لمدة لا تقل عن'}`, 'seconds')}</div>
          {rulesProblem(draft, lang) === '' && <p className="nq-rs-example">{example(draft, lang, g)}</p>}
        </section>
        <section className="nq-rs-card">
          <button type="button" className="nq-rs-names-toggle" aria-expanded={namesOpen} onClick={() => setNamesOpen(o => !o)}>
            <span>{en ? 'Road names' : 'أسماء الطرق'}</span><small>{en ? 'What drivers and managers see, for every category' : 'ما يراه السائقون والمدراء، لكل الفئات'}</small><ChevronDown size={18} aria-hidden="true"/></button>
          {namesOpen && CLASSES.map(c => { const look = CLASS_LOOK[c]; return <div key={c} className="nq-rs-name-row">
            <span className={`nq-rs-swatch${look.arrows ? ' has-arrows' : ''}`} style={{ background: look.colour }} aria-hidden="true">{c === 'divided' ? '⇄' : look.arrows ? '→' : ''}</span>
            {(['en', 'ar'] as const).map(l => <input key={l} className="nq-rs-name" dir={l === 'ar' ? 'rtl' : 'ltr'} maxLength={NAME_MAX} disabled={!canChange}
              aria-label={`${look.map[en ? 0 : 1]} · ${l === 'en' ? (en ? 'name in English' : 'الاسم بالإنجليزية') : (en ? 'name in Arabic' : 'الاسم بالعربية')}`} value={draft.names[c][l]}
              onChange={e => setDraft({ ...draft, names: { ...draft.names, [c]: { ...draft.names[c], [l]: e.target.value } } })}/>)}
          </div>; })}
        </section>
        {canChange ? <div className="nq-rs-rules-actions">
          <button type="button" className="nq-rs-button" onClick={() => { setDraft({ ...DEFAULT_RULES, names: draft.names }); setTexts({}); }}>{en ? 'Back to the default numbers' : 'العودة للأرقام الافتراضية'}</button>
          <button type="button" className="nq-rs-button is-primary" disabled={saving} onClick={() => void saveRules()}>{saving ? (en ? 'Saving…' : 'جارٍ الحفظ…') : (en ? 'Save' : 'حفظ')}</button>
        </div> : <p className="nq-rs-note">{en ? 'Only the company admin changes the numbers.' : 'مدير الشركة فقط يغيّر الأرقام.'}</p>}
      </div>;
    })()}
    {note && <div className="notice" role="status">{note}</div>}
    {error && <div className="notice error" role="alert">{error}</div>}
    {report && !report.loaded && <div className="notice">{en ? 'Road data is not loaded yet: trips are checked once it is.' : 'بيانات الطرق لم تُحمّل بعد: تُفحص الرحلات بعد تحميلها.'}</div>}

    <div className="nq-lt-stage">
      <aside className="nq-lt-list" aria-label={en ? 'Speeding against the road limit' : 'تجاوزات حد الطريق'}>
        <div className="nq-rs-bar">
          <div className="nq-rs-chips" role="group" aria-label={en ? 'Show' : 'عرض'}>
            {(['all', 'review', 'counted'] as Filter[]).map(f => <button key={f} type="button" aria-pressed={filter === f} className={filter === f ? 'is-on' : ''} onClick={() => setFilter(f)}>
              {f === 'all' ? (en ? 'All' : 'الكل') : f === 'review' ? (en ? `To review · ${toReview}` : `للمراجعة · ${toReview}`) : (en ? 'Counted' : 'محسوبة')}</button>)}
          </div>
          <select value={days} onChange={e => setDays(Number(e.target.value))} aria-label={en ? 'Period' : 'الفترة'}>
            {[1, 7, 14, 30, 90].map(d => <option key={d} value={d}>{d === 1 ? (en ? 'Today' : 'اليوم') : (en ? `${d} days` : `${d} يوماً`)}</option>)}
          </select>
        </div>
        <div className="nq-lt-rows">
          {list.map(f => <button key={f.id} type="button" className={'nq-lt-feed-row ' + (selected === f.id ? 'is-chosen' : '')} aria-pressed={selected === f.id} onClick={() => setSelected(f.id)}>
            <span className={`nq-rs-sign${f.kind === 'excessive_speeding' ? ' is-severe' : ''}${f.review ? ' is-done' : ''}`} aria-label={en ? `limit ${f.limit_kmh}` : `الحد ${f.limit_kmh}`}>{f.limit_kmh}</span>
            <span className="nq-lt-row-text">
              <span className="nq-lt-row-line"><strong dir="auto">{f.driver}</strong><span className="nq-rs-peak">{Math.round(f.peak_kmh)} {en ? 'km/h' : 'كم/س'}</span></span>
              <span className="nq-lt-row-line nq-lt-row-sub"><span dir="auto">{f.plate_number} · {roadName(f, lang, report?.rules.names)}</span><span className="nq-lt-age">{when(f.started_at)}</span></span>
            </span>
          </button>)}
          {report && !list.length && <div className="nq-lt-none"><strong>{report.mode === 'off' && !report.findings.length ? (en ? 'Off for this company' : 'متوقف لهذه الشركة') : (en ? 'Nothing here' : 'لا شيء هنا')}</strong>
            <span>{report.mode === 'off' && !report.findings.length ? (en ? 'Choose Trial or On in Configuration, under "Speeding by road limit".' : 'اختر تجربة أو مفعّل من الإعدادات، في «السرعة حسب حد الطريق».') : (en ? 'No speeding against the road limits in this period.' : 'لا تجاوز لحدود الطرق في هذه الفترة.')}</span></div>}
        </div>
      </aside>
      <div className="nq-lt-map">
        <LiveFleetMap lang={lang} positions={[]} zones={[]} events={marks} showZones={false} pin={pin} focus={focus} fitKey={`rs|${days}|${filter}|${marks.length}`}/>
      </div>
      {open && <aside className="nq-lt-panel" aria-label={en ? 'Speeding' : 'تجاوز السرعة'}>
        <header className="nq-lt-panel-head"><div><strong>{open.kind === 'excessive_speeding' ? (en ? 'Excessive speeding' : 'تجاوز شديد للسرعة') : (en ? 'Speeding' : 'تجاوز السرعة')}</strong>
          <span className="nq-lt-pill">{status(open, lang)}</span></div>
          <button type="button" className="nq-lt-panel-close" aria-label={en ? 'Close' : 'إغلاق'} onClick={() => setSelected(null)}>×</button></header>
        <div className="nq-rs-compare">
          <span className="nq-rs-sign is-big">{open.limit_kmh}</span>
          <div><b>{Math.round(open.peak_kmh)}</b><span>{en ? 'km/h at the peak' : 'كم/س في الذروة'}</span></div>
          <div><b>+{Math.round(open.peak_kmh - open.limit_kmh)}</b><span>{en ? 'over the limit' : 'فوق الحد'}</span></div>
        </div>
        <p className="nq-lt-panel-driver" dir="auto">{open.driver}</p>
        <div className="nq-lt-panel-facts">
          <div><span>{en ? 'Vehicle' : 'المركبة'}</span><b dir="auto">{open.plate_number || '—'}</b></div>
          <div><span>{en ? 'Lasted' : 'المدة'}</span><b>{open.seconds} {en ? 's' : 'ث'}</b></div>
          <div className="is-wide"><span>{en ? 'When' : 'الوقت'}</span><b>{when(open.started_at)}</b></div>
          <div className="is-wide"><span>{en ? 'Road' : 'الطريق'}</span><b>{roadName(open, lang, report?.rules.names)} · {sourceName(open, lang)}</b></div>
          {mapLink(open) && <div className="is-wide"><span>{en ? 'Place' : 'المكان'}</span><b><a href={`https://maps.google.com/?q=${open.latitude},${open.longitude}`} target="_blank" rel="noreferrer">{en ? 'Open in Google Maps' : 'فتح في خرائط Google'}</a> · <a href={mapLink(open)} target="_blank" rel="noreferrer">OpenStreetMap</a></b></div>}
        </div>
        {canReview && <div className="nq-rs-review">
          <span>{en ? 'Is the limit right for this road?' : 'هل الحد صحيح لهذا الطريق؟'}</span>
          <div><button type="button" className={`nq-rs-button${open.review === 'correct' ? ' is-primary' : ''}`} aria-pressed={open.review === 'correct'} onClick={() => void review(open.id, 'correct')}>{en ? 'Correct' : 'صحيحة'}</button>
            <button type="button" className={`nq-rs-button${open.review === 'wrong' ? ' is-danger' : ''}`} aria-pressed={open.review === 'wrong'} onClick={() => void review(open.id, 'wrong')}>{en ? 'Wrong' : 'خاطئة'}</button></div>
        </div>}
        {!canReview && open.review && <p className="nq-rs-note">{open.review === 'correct' ? (en ? 'Checked: correct' : 'رُوجعت: صحيحة') : (en ? 'Checked: wrong' : 'رُوجعت: خاطئة')}</p>}
      </aside>}
    </div>
    {report?.loaded && report.builtAt && <p className="nq-rs-credit">{en ? `Road data from ${report.builtAt.slice(0, 10)} · © OpenStreetMap contributors` : `بيانات الطرق بتاريخ ${report.builtAt.slice(0, 10)} · © OpenStreetMap contributors`}</p>}
  </section>;
}
