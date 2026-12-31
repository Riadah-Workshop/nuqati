// Journey management, step 1 (31 December 2026): a manager asks for a journey before the vehicle moves; the server works out its
// risk from what Nuqati knows and what the manager declares, and the risk decides who approves it. The company's risk factors,
// limits, approval routes and checks are in "Rules". What the page reads and sends: journeysUi.ts. The server:
// backend/app/features/journeys.py. Starting and closing a journey from the vehicle's tracker comes in the next step.
import { Fragment, useEffect, useRef, useState } from 'react';
import { CARGO, CARGO_TEXT, GATES, GATE_MODES, GATE_TEXT, GROUPS, GROUP_TEXT, LEVELS, LEVEL_TEXT, MODE_TEXT, ROADS, ROAD_TEXT, ROUTES, ROUTE_TEXT, STATUSES,
  STATUS_TEXT, WEATHER, WEATHER_TEXT, actions, clock, decideProblem, emptyForm, findingText, formProblem, hm, minutesOf, planBody, readAssessment, readJourney,
  readList, readSettings, settingsBody, settingsProblem, stepText, summary, when, type Assessment, type Form, type Journey, type Lang, type List,
  type Settings, type SettingsAnswer } from './journeysUi';
import './journeys.css';

type Request = (path: string, options?: RequestInit) => Promise<any>;
type VehicleRow = { id: number; plate_number: string; make_model: string; assigned_driver_id?: number | null; status?: string };
type DriverRow = { id: number; full_name: string; status: string; kind?: string };

export default function Journeys({ companyId, lang, canManage, canChange, role, userId, vehicles, drivers, request }: { companyId: string; lang: Lang;
  canManage: boolean; canChange: boolean; role: string; userId: number; vehicles: VehicleRow[]; drivers: DriverRow[]; request: Request }) {
  const en = lang === 'en';
  const t = (pair: [string, string] | undefined, fallback = '') => pair ? pair[en ? 0 : 1] : fallback;
  const call = useRef(request); call.current = request;
  const [list, setList] = useState<List | null>(null);
  const [answer, setAnswer] = useState<SettingsAnswer | null>(null);
  const [draft, setDraft] = useState<Settings | null>(null);
  const [filter, setFilter] = useState('');
  const [rulesOpen, setRulesOpen] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<Form>(emptyForm);
  const [checked, setChecked] = useState<Assessment | null>(null);
  const [open, setOpen] = useState<Journey | null>(null);
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const who = { role, id: userId, canManage };
  const query = (extra = '') => { const parts = [companyId ? `company_id=${companyId}` : '', extra].filter(Boolean); return parts.length ? '?' + parts.join('&') : ''; };

  useEffect(() => {
    let alive = true;
    call.current('/api/v1/fleet/journeys' + query(filter ? `status=${filter}` : '')).then(r => { if (alive) setList(readList(r)); }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [companyId, filter, reload]);
  useEffect(() => {
    let alive = true;
    call.current('/api/v1/fleet/journeys/settings' + query()).then(r => { if (alive) { const a = readSettings(r); setAnswer(a); setDraft(a.settings); } }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [companyId]);
  // other managers ask and approve too: read again every minute while the page is open
  useEffect(() => { const timer = window.setInterval(() => setReload(n => n + 1), 60_000); return () => window.clearInterval(timer); }, []);

  const factorName = (id: string) => { const f = answer?.factors.find(x => x.id === id); return f ? (en ? f.en : f.ar) : id; };
  const change = (patch: Partial<Form>) => { setForm(f => ({ ...f, ...patch })); setChecked(null); };

  function chooseVehicle(id: string) {
    const holder = vehicles.find(v => String(v.id) === id)?.assigned_driver_id;
    change({ vehicle_id: id, ...(holder ? { driver_id: String(holder) } : {}) });
  }

  async function check(): Promise<Assessment | null> {
    const why = formProblem(form, lang, Date.now(), answer?.maxHours, answer?.maxPassengers);
    if (why) { setError(why); return null; }
    setBusy(true); setError(''); setMessage('');
    try {
      const result = readAssessment(await call.current('/api/v1/fleet/journeys/assess', { method: 'POST', body: JSON.stringify(planBody(companyId, form)) }));
      setChecked(result);
      return result;
    } catch (r) { setError(String(r)); return null; } finally { setBusy(false); }
  }

  async function ask() {
    const result = checked ?? await check();
    if (!result || result.blocks.length) return;
    setBusy(true); setError('');
    try {
      const made = readJourney(await call.current('/api/v1/fleet/journeys', { method: 'POST', body: JSON.stringify(planBody(companyId, form)) }));
      setMessage(made.status === 'approved' ? (en ? `Journey #${made.id} is approved.` : `الرحلة #${made.id} معتمدة.`)
        : (en ? `Journey #${made.id} is waiting for approval: ${t(ROUTE_TEXT[made.approval_route])}.` : `الرحلة #${made.id} بانتظار الاعتماد: ${t(ROUTE_TEXT[made.approval_route])}.`));
      setForm(emptyForm()); setChecked(null); setFormOpen(false); setReload(n => n + 1);
    } catch (r) { setError(String(r)); } finally { setBusy(false); }
  }

  async function show(j: Journey) {
    if (open?.id === j.id) { setOpen(null); return; }
    setNote(''); setError('');
    try { setOpen(readJourney(await call.current(`/api/v1/fleet/journeys/${j.id}`))); } catch (r) { setError(String(r)); }
  }

  async function act(j: Journey, path: string, body: object, needsNote: boolean) {
    if (needsNote && !note.trim()) { setError(en ? 'Write the reason first' : 'اكتب السبب أولاً'); return; }
    setBusy(true); setError(''); setMessage('');
    try {
      const after = readJourney(await call.current(`/api/v1/fleet/journeys/${j.id}/${path}`, { method: 'POST', body: JSON.stringify(body) }));
      setOpen(after); setNote(''); setReload(n => n + 1);
      setMessage((en ? `Journey #${after.id}: ` : `الرحلة #${after.id}: `) + t(STATUS_TEXT[after.status]));
    } catch (r) { setError(String(r)); } finally { setBusy(false); }
  }

  async function save() {
    if (!draft) return;
    const why = settingsProblem(draft, lang, answer?.maxPoints);
    if (why) { setError(why); return; }
    setBusy(true); setError(''); setMessage('');
    try {
      const a = readSettings(await call.current('/api/v1/fleet/journeys/settings', { method: 'PUT', body: JSON.stringify(settingsBody(companyId, draft)) }));
      setAnswer(a); setDraft(a.settings); setReload(n => n + 1);
      setMessage(en ? 'Saved. New requests use these rules; journeys already asked for keep their assessment.' : 'حُفظت. الطلبات الجديدة تستخدم هذه القواعد، والرحلات المطلوبة سابقاً تحتفظ بتقييمها.');
    } catch (r) { setError(String(r)); } finally { setBusy(false); }
  }

  const changed = JSON.stringify(draft) !== JSON.stringify(answer?.settings);
  const totals = list ? summary(list) : null;
  const usable = vehicles.filter(v => (v.status ?? 'active') === 'active');
  const people = drivers.filter(d => d.status === 'active' && (d.kind ?? 'driver') === 'driver');
  const number = (text: string) => /^\d+$/.test(text.trim()) ? Number(text) : NaN;

  return <section className="panel nq-jm" aria-busy={!list}>
    <div className="nq-jm-head">
      <div className="nq-jm-tiles">
        <div className={`nq-jm-tile${totals?.waiting ? ' is-waiting' : ''}`}><strong>{totals?.waiting ?? '–'}</strong><span>{en ? 'Waiting for approval' : 'بانتظار الاعتماد'}</span></div>
        <div className="nq-jm-tile"><strong>{totals?.approved ?? '–'}</strong><span>{en ? 'Approved, not started' : 'معتمدة ولم تبدأ'}</span></div>
        <div className="nq-jm-tile"><strong>{totals?.moving ?? '–'}</strong><span>{en ? 'In progress' : 'في الطريق'}</span></div>
      </div>
      <div className="nq-jm-bar">
        {canManage && <button type="button" className="primary" disabled={!list?.enabled} aria-expanded={formOpen} onClick={() => { setFormOpen(o => !o); setError(''); }}>{en ? 'New journey' : 'رحلة جديدة'}</button>}
        <select value={filter} onChange={e => setFilter(e.target.value)} aria-label={en ? 'Status' : 'الحالة'}>
          <option value="">{en ? 'Every status' : 'كل الحالات'}</option>
          {STATUSES.map(s => <option key={s} value={s}>{t(STATUS_TEXT[s])}</option>)}
        </select>
        <button type="button" className={rulesOpen ? 'is-active' : ''} aria-expanded={rulesOpen} onClick={() => setRulesOpen(o => !o)}>{en ? 'Rules' : 'القواعد'}</button>
      </div>
    </div>
    {error && <div className="notice error" role="alert">{error}</div>}
    {message && <div className="notice" role="status">{message}</div>}
    {list && !list.enabled && <p className="nq-jm-empty">{en ? 'Journey management is off for this company. The company admin turns it on in Rules.' : 'إدارة الرحلات متوقفة لهذه الشركة. يفعّلها مدير الشركة من القواعد.'}</p>}

    {formOpen && list?.enabled && <form className="nq-jm-form" onSubmit={e => { e.preventDefault(); void ask(); }}>
      <div className="nq-jm-fields">
        <label><span>{en ? 'Vehicle' : 'المركبة'}</span><select value={form.vehicle_id} onChange={e => chooseVehicle(e.target.value)}>
          <option value="">{en ? 'Choose' : 'اختر'}</option>{usable.map(v => <option key={v.id} value={v.id}>{v.plate_number}{v.make_model ? ` · ${v.make_model}` : ''}</option>)}</select></label>
        <label><span>{en ? 'Driver' : 'السائق'}</span><select value={form.driver_id} onChange={e => change({ driver_id: e.target.value })}>
          <option value="">{en ? 'Choose' : 'اختر'}</option>{people.map(d => <option key={d.id} value={d.id}>{d.full_name}</option>)}</select></label>
        <label><span>{en ? 'From' : 'من'}</span><input value={form.origin} maxLength={160} onChange={e => change({ origin: e.target.value })}/></label>
        <label><span>{en ? 'To' : 'إلى'}</span><input value={form.destination} maxLength={160} onChange={e => change({ destination: e.target.value })}/></label>
        <label><span>{en ? 'Departure' : 'الانطلاق'}</span><input type="datetime-local" value={form.start} onChange={e => change({ start: e.target.value })}/></label>
        <label><span>{en ? 'Arrival' : 'الوصول'}</span><input type="datetime-local" value={form.end} min={form.start || undefined} onChange={e => change({ end: e.target.value })}/></label>
        <label><span>{en ? 'Road' : 'الطريق'}</span><select value={form.road} onChange={e => change({ road: e.target.value })}>{ROADS.map(r => <option key={r} value={r}>{t(ROAD_TEXT[r])}</option>)}</select></label>
        <label><span>{en ? 'Weather' : 'الطقس'}</span><select value={form.weather} onChange={e => change({ weather: e.target.value })}>{WEATHER.map(w => <option key={w} value={w}>{t(WEATHER_TEXT[w])}</option>)}</select></label>
        <label><span>{en ? 'Load' : 'الحمولة'}</span><select value={form.cargo} onChange={e => change({ cargo: e.target.value })}>{CARGO.map(c => <option key={c} value={c}>{t(CARGO_TEXT[c])}</option>)}</select></label>
        <label><span>{en ? 'Passengers' : 'الركاب'}</span><input inputMode="numeric" value={form.passengers} onChange={e => change({ passengers: e.target.value })}/></label>
        <label className="nq-jm-wide"><span>{en ? 'Purpose (optional)' : 'الغرض (اختياري)'}</span><input value={form.purpose} maxLength={300} onChange={e => change({ purpose: e.target.value })}/></label>
        <label className="nq-jm-tick nq-jm-wide"><input type="checkbox" checked={form.no_coverage} onChange={e => change({ no_coverage: e.target.checked })}/>
          <span>{en ? 'Part of the way has no mobile coverage' : 'جزء من الطريق بلا تغطية'}</span></label>
      </div>
      {checked && <div className={`nq-jm-result is-${checked.blocks.length ? 'blocked' : checked.level}`} role="status">
        <div className="nq-jm-result-top">
          <span className={`nq-jm-level is-${checked.level}`}>{t(LEVEL_TEXT[checked.level])} · {checked.score}</span>
          <strong>{checked.blocks.length ? (en ? 'This journey cannot be asked for' : 'لا يمكن طلب هذه الرحلة') : t(ROUTE_TEXT[checked.route])}</strong>
          <span>{hm(checked.duration_min, lang)}</span>
        </div>
        {checked.blocks.length > 0 && <ul className="nq-jm-blocks">{checked.blocks.map((b, i) => <li key={i}>{findingText(b, lang)}</li>)}</ul>}
        {checked.warnings.length > 0 && <ul className="nq-jm-warnings">{checked.warnings.map((w, i) => <li key={i}>{findingText(w, lang)}</li>)}</ul>}
        {checked.factors.length > 0 ? <ul className="nq-jm-factors">{checked.factors.map(f => <li key={f.id}><span>{factorName(f.id)}</span><em>+{f.points}</em></li>)}</ul>
          : <p className="nq-jm-hint">{en ? 'No risk factor applies.' : 'لا ينطبق أي عامل خطر.'}</p>}
      </div>}
      <div className="nq-jm-actions">
        <button type="button" onClick={() => { setForm(emptyForm()); setChecked(null); setFormOpen(false); }} disabled={busy}>{en ? 'Close' : 'إغلاق'}</button>
        <button type="button" onClick={() => void check()} disabled={busy}>{en ? 'Check the risk' : 'افحص الخطر'}</button>
        <button type="submit" className="primary" disabled={busy || Boolean(checked?.blocks.length)}>{busy ? (en ? 'Working…' : 'جارٍ العمل…') : (en ? 'Ask for the journey' : 'اطلب الرحلة')}</button>
      </div>
    </form>}

    {rulesOpen && draft && answer && <div className="nq-jm-rules">
      <p className="nq-jm-hint">{en ? 'Each risk factor that applies adds its points. The total gives the level, and the level gives who approves. Nothing here changes a driver\'s score.'
        : 'كل عامل خطر ينطبق يضيف نقاطه. المجموع يحدد المستوى، والمستوى يحدد من يعتمد. لا يؤثر شيء هنا على نقاط السائق.'}</p>
      <label className="nq-jm-tick"><input type="checkbox" checked={draft.enabled} disabled={!canChange} onChange={e => setDraft({ ...draft, enabled: e.target.checked })}/>
        <span>{en ? 'Journey management is on for this company' : 'إدارة الرحلات مفعّلة لهذه الشركة'}</span></label>
      <label className="nq-jm-tick"><input type="checkbox" checked={draft.self_approval} disabled={!canChange} onChange={e => setDraft({ ...draft, self_approval: e.target.checked })}/>
        <span>{en ? 'A manager may approve a journey he asked for himself' : 'يجوز للمدير اعتماد رحلة طلبها بنفسه'}</span></label>

      <h3>{en ? 'Levels and approval' : 'المستويات والاعتماد'}</h3>
      <div className="nq-jm-table-wrap"><table className="nq-jm-levels"><thead><tr><th>{en ? 'Level' : 'المستوى'}</th><th>{en ? 'From points' : 'من نقاط'}</th><th>{en ? 'Who approves' : 'من يعتمد'}</th></tr></thead>
        <tbody>{LEVELS.map(level => <tr key={level}>
          <th scope="row"><span className={`nq-jm-level is-${level}`}>{t(LEVEL_TEXT[level])}</span></th>
          <td>{level === 'low' ? '0' : <input inputMode="numeric" value={Number.isNaN(draft.bands[level]) ? '' : draft.bands[level]} disabled={!canChange} aria-label={t(LEVEL_TEXT[level])}
            onChange={e => setDraft({ ...draft, bands: { ...draft.bands, [level]: number(e.target.value) } })}/>}</td>
          <td><select value={draft.routes[level]} disabled={!canChange} aria-label={en ? 'Who approves' : 'من يعتمد'}
            onChange={e => setDraft({ ...draft, routes: { ...draft.routes, [level]: e.target.value as typeof ROUTES[number] } })}>
            {ROUTES.map(r => <option key={r} value={r}>{t(ROUTE_TEXT[r])}</option>)}</select></td>
        </tr>)}</tbody></table></div>

      <h3>{en ? 'Checks before a journey is asked for' : 'فحوص قبل طلب الرحلة'}</h3>
      <div className="nq-jm-gates">{GATES.map(g => <label key={g}><span>{t(GATE_TEXT[g])}</span>
        <select value={draft.gates[g]} disabled={!canChange} onChange={e => setDraft({ ...draft, gates: { ...draft.gates, [g]: e.target.value } })}>
          {GATE_MODES.map(m => <option key={m} value={m}>{t(MODE_TEXT[m])}</option>)}</select></label>)}</div>

      <h3>{en ? 'Risk factors' : 'عوامل الخطر'}</h3>
      <div className="nq-jm-gates">
        <label><span>{en ? 'Night starts' : 'بداية الليل'}</span><input type="time" value={clock(draft.night_from_min)} disabled={!canChange}
          onChange={e => { const m = minutesOf(e.target.value); if (m !== null) setDraft({ ...draft, night_from_min: m }); }}/></label>
        <label><span>{en ? 'Night ends' : 'نهاية الليل'}</span><input type="time" value={clock(draft.night_to_min)} disabled={!canChange}
          onChange={e => { const m = minutesOf(e.target.value); if (m !== null) setDraft({ ...draft, night_to_min: m }); }}/></label>
        <label><span>{en ? 'Driver score is low below' : 'درجة السائق منخفضة تحت'}</span><input inputMode="numeric" value={Number.isNaN(draft.low_score_below) ? '' : draft.low_score_below} disabled={!canChange}
          onChange={e => setDraft({ ...draft, low_score_below: number(e.target.value) })}/></label>
      </div>
      <div className="nq-jm-table-wrap"><table className="nq-jm-points"><thead><tr><th>{en ? 'Factor' : 'العامل'}</th><th>{en ? 'Counts' : 'يُحتسب'}</th><th>{en ? 'Points' : 'النقاط'}</th></tr></thead>
        <tbody>{GROUPS.map(group => <Fragment key={group}>
          <tr className="nq-jm-group"><th colSpan={3}>{t(GROUP_TEXT[group])}</th></tr>
          {answer.factors.filter(f => f.group === group).map(f => { const value = draft.factors[f.id]; return <tr key={f.id} className={value.on ? '' : 'is-off'}>
            <th scope="row">{en ? f.en : f.ar}</th>
            <td><input type="checkbox" checked={value.on} disabled={!canChange} aria-label={en ? f.en : f.ar}
              onChange={e => setDraft({ ...draft, factors: { ...draft.factors, [f.id]: { ...value, on: e.target.checked } } })}/></td>
            <td><input inputMode="numeric" value={Number.isNaN(value.points) ? '' : value.points} disabled={!canChange || !value.on} aria-label={(en ? 'Points: ' : 'النقاط: ') + (en ? f.en : f.ar)}
              onChange={e => setDraft({ ...draft, factors: { ...draft.factors, [f.id]: { ...value, points: number(e.target.value) } } })}/></td>
          </tr>; })}
        </Fragment>)}</tbody></table></div>
      {canChange ? <div className="nq-jm-actions">
        <button type="button" onClick={() => setDraft(answer.settings)} disabled={!changed || busy}>{en ? 'Cancel' : 'إلغاء'}</button>
        <button type="button" className="primary" onClick={() => void save()} disabled={!changed || busy}>{busy ? (en ? 'Saving…' : 'جارٍ الحفظ…') : (en ? 'Save rules' : 'حفظ القواعد')}</button>
      </div> : <p className="nq-jm-hint">{en ? 'Only the company admin changes the rules.' : 'مدير الشركة فقط يغيّر القواعد.'}</p>}
    </div>}

    {list && list.enabled && !list.journeys.length && <p className="nq-jm-empty">{en ? 'No journeys to show.' : 'لا توجد رحلات للعرض.'}</p>}
    {list && list.journeys.length > 0 && <div className="nq-jm-table-wrap">
      <table className="nq-jm-list">
        <thead><tr><th>#</th><th>{en ? 'Vehicle and driver' : 'المركبة والسائق'}</th><th>{en ? 'Journey' : 'الرحلة'}</th><th>{en ? 'Planned' : 'المخطط'}</th>
          <th>{en ? 'Risk' : 'الخطر'}</th><th>{en ? 'Status' : 'الحالة'}</th><th></th></tr></thead>
        <tbody>{list.journeys.map(j => { const isOpen = open?.id === j.id; const detail = isOpen ? open : null; const can = actions(j, who);
          const approvedBy = (detail?.approvals ?? []).filter(a => a.decision === 'approved').map(a => a.user_id);
          const whyNot = detail ? decideProblem(detail, who, list.selfApproval, lang, approvedBy) : '';
          return <Fragment key={j.id}>
            <tr className={isOpen ? 'is-open' : ''}>
              <td>{j.id}</td>
              <th scope="row"><span className="nq-jm-name">{j.plate_number}</span><small>{j.driver_name}</small></th>
              <td><span className="nq-jm-name">{j.origin} {en ? '→' : '←'} {j.destination}</span>{j.purpose && <small>{j.purpose}</small>}</td>
              <td><span>{when(j.planned_start, lang)}</span><small>{when(j.planned_end, lang)}</small></td>
              <td><span className={`nq-jm-level is-${j.risk_level}`}>{t(LEVEL_TEXT[j.risk_level])} · {j.risk_score}</span></td>
              <td><span className={`nq-jm-status is-${j.status}`}>{t(STATUS_TEXT[j.status])}</span><small>{stepText(j, lang)}</small></td>
              <td><button type="button" aria-expanded={isOpen} onClick={() => void show(j)}>{isOpen ? (en ? 'Hide' : 'إخفاء') : (en ? 'Open' : 'فتح')}</button></td>
            </tr>
            {detail && <tr className="nq-jm-detail"><td colSpan={7}><div className="nq-jm-detail-box">
              <div className="nq-jm-detail-grid">
                <div><h4>{en ? 'Plan' : 'الخطة'}</h4><ul>
                  <li>{t(ROAD_TEXT[detail.road], detail.road)} · {t(WEATHER_TEXT[detail.weather], detail.weather)} · {t(CARGO_TEXT[detail.cargo], detail.cargo)}</li>
                  <li>{en ? `Passengers: ${detail.passengers}` : `الركاب: ${detail.passengers}`}{detail.no_coverage ? (en ? ' · no coverage on part of the way' : ' · بلا تغطية في جزء من الطريق') : ''}</li>
                  <li>{(en ? 'Asked for by ' : 'طلبها ') + (detail.requested_by_name || '–')} · {when(detail.created_at, lang)}</li>
                  {detail.started_at && <li>{(en ? 'Started ' : 'بدأت ') + when(detail.started_at, lang)}</li>}
                  {detail.completed_at && <li>{(en ? 'Completed ' : 'اكتملت ') + when(detail.completed_at, lang)}</li>}
                  {detail.closing_note && <li>{detail.closing_note}</li>}
                </ul></div>
                <div><h4>{en ? 'Risk' : 'الخطر'}: {detail.risk_score} · {t(LEVEL_TEXT[detail.risk_level])}</h4>
                  {detail.factors.length ? <ul className="nq-jm-factors">{detail.factors.map(f => <li key={f.id}><span>{factorName(f.id)}</span><em>+{f.points}</em></li>)}</ul>
                    : <p className="nq-jm-hint">{en ? 'No risk factor applied.' : 'لم ينطبق أي عامل خطر.'}</p>}
                  {detail.warnings.length > 0 && <ul className="nq-jm-warnings">{detail.warnings.map((w, i) => <li key={i}>{findingText(w, lang)}</li>)}</ul>}
                </div>
                <div><h4>{en ? 'Approval' : 'الاعتماد'}: {t(ROUTE_TEXT[detail.approval_route])}</h4>
                  {(detail.approvals ?? []).length ? <ul>{(detail.approvals ?? []).map((a, i) => <li key={i}>
                    <strong>{a.decision === 'approved' ? (en ? 'Approved' : 'اعتمد') : (en ? 'Rejected' : 'رفض')}</strong> · {a.user_name || '–'} · {when(a.created_at, lang)}{a.note ? ` · ${a.note}` : ''}</li>)}</ul>
                    : <p className="nq-jm-hint">{detail.steps_needed ? (en ? 'No decision yet.' : 'لا قرار بعد.') : (en ? 'Low risk: approved when it was asked for.' : 'خطر منخفض: اعتُمدت عند طلبها.')}</p>}
                </div>
              </div>
              {(detail.status === 'requested' || can.cancel || can.start || can.complete) && canManage && <div className="nq-jm-decide">
                {(detail.status === 'requested' || can.cancel || can.complete) && <input value={note} maxLength={500} onChange={e => setNote(e.target.value)}
                  placeholder={en ? 'Note (needed to reject or cancel)' : 'ملاحظة (لازمة للرفض أو الإلغاء)'} aria-label={en ? 'Note' : 'ملاحظة'}/>}
                {detail.status === 'requested' && (whyNot ? <span className="nq-jm-hint">{whyNot}</span> : <>
                  <button type="button" className="primary" disabled={busy} onClick={() => void act(detail, 'decision', { approve: true, note }, false)}>{en ? 'Approve' : 'اعتماد'}</button>
                  <button type="button" className="danger" disabled={busy} onClick={() => void act(detail, 'decision', { approve: false, note }, true)}>{en ? 'Reject' : 'رفض'}</button>
                </>)}
                {can.start && <button type="button" className="primary" disabled={busy} onClick={() => void act(detail, 'start', {}, false)}>{en ? 'Start' : 'بدء'}</button>}
                {can.complete && <button type="button" className="primary" disabled={busy} onClick={() => void act(detail, 'complete', { note }, false)}>{en ? 'Complete' : 'إكمال'}</button>}
                {can.cancel && <button type="button" disabled={busy} onClick={() => void act(detail, 'cancel', { note }, true)}>{en ? 'Cancel the journey' : 'إلغاء الرحلة'}</button>}
              </div>}
            </div></td></tr>}
          </Fragment>; })}</tbody>
      </table>
    </div>}
  </section>;
}
