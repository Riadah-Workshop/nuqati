// The status of one vehicle, on its page (December 2026): the status now, changing it, and its history. Rules: vehicleStatusUi.ts.
import { useEffect, useState } from 'react';
import { BACK_IN_SERVICE, STATUS_COLOUR, asksToRemoveDriver, changeProblem, choiceName, choicesFor, eventLine, readHistory, readStatus, statusBody, statusHelp, statusName,
  type StatusChoice, type StatusEvent, type VehicleStatus } from './vehicleStatusUi';
import './vehicle-status.css';

type Lang = 'en' | 'ar';
type Request = (path: string, options?: RequestInit) => Promise<any>;
const today = () => new Date(Date.now() + 3 * 3600_000).toISOString().slice(0, 10);   // Riyadh

export default function VehicleStatusCard({ vehicleId, plate, status, canChange, lang, request, onChanged }:
  { vehicleId: number; plate: string; status: unknown; canChange: boolean; lang: Lang; request: Request; onChanged: () => void }) {
  const en = lang === 'en';
  const current = readStatus(status);
  const [next, setNext] = useState<VehicleStatus | StatusChoice>(current);
  const [note, setNote] = useState('');
  const [accidentOn, setAccidentOn] = useState('');
  const [history, setHistory] = useState<StatusEvent[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => { setNext(current); }, [current]);
  useEffect(() => {
    let alive = true;
    request(`/api/v1/vehicles/${vehicleId}/status-history`).then(r => { if (alive) setHistory(readHistory(r)); }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [vehicleId, reload]);
  const problem = changeProblem(current, next, note, accidentOn, today(), lang);
  async function save(confirmUnassign = false) {
    setBusy(true); setError(''); setDone('');
    try {
      await request(`/api/v1/vehicles/${vehicleId}/status`, { method: 'PUT', body: JSON.stringify(statusBody(next, note, accidentOn, confirmUnassign)) });
      setDone(next === BACK_IN_SERVICE ? (en ? `${plate} is back in service.` : `${plate} عادت للخدمة.`) : (en ? `${plate} is now ${statusName(next, lang)}.` : `${plate} الآن ${statusName(next, lang)}.`));
      setNote(''); setAccidentOn(''); setReload(n => n + 1); onChanged();
    } catch (reason) {
      const text = String(reason);
      // the vehicle has a driver: the manager confirms he is removed (he is told on his phone)
      if (!confirmUnassign && asksToRemoveDriver(text) && window.confirm(text.replace(/^Error:\s*/, '') + (en ? '\n\nHe will be told on his phone.' : '\n\nسيُبلَّغ على هاتفه.'))) {
        setBusy(false); await save(true); return;
      }
      setError(text);
    } finally { setBusy(false); }
  }
  return <section className="panel nq-vs" aria-label={en ? 'Vehicle status' : 'حالة المركبة'}>
    <header className="nq-vs-head"><h3>{en ? 'Status' : 'الحالة'}</h3>
      <span className="nq-vs-pill" style={{ ['--c' as any]: STATUS_COLOUR[current] }}>{statusName(current, lang)}</span>
      <small>{statusHelp(current, lang)}</small></header>
    {canChange && <div className="nq-vs-change">
      <p className="nq-vs-muted">{en ? 'Active and Parked are set by themselves by the driver link. Choose In workshop or Accident when needed.' : 'نشطة ومتوقفة تُضبطان تلقائياً حسب ربط السائق. اختر «في الورشة» أو «حادث» عند الحاجة.'}</p>
      <div className="nq-vs-choices" role="radiogroup" aria-label={en ? 'New status' : 'الحالة الجديدة'}>
        {choicesFor(current).map(s => <button key={s} type="button" role="radio" aria-checked={next === s} className={next === s ? 'is-on' : ''} style={{ ['--c' as any]: s === BACK_IN_SERVICE ? STATUS_COLOUR.active : STATUS_COLOUR[s] }}
          disabled={busy} onClick={() => setNext(s)}><i aria-hidden="true"/>{choiceName(s, lang)}</button>)}
      </div>
      {next !== current && <div className="nq-vs-form">
        {next === 'accident' && <label>{en ? 'Accident date' : 'تاريخ الحادث'}<input type="date" max={today()} value={accidentOn} onChange={e => setAccidentOn(e.target.value)}/></label>}
        <label className="nq-vs-note">{next === 'accident' ? (en ? 'What happened' : 'ماذا حدث') : (en ? 'Note (optional)' : 'ملاحظة (اختيارية)')}
          <input value={note} maxLength={500} onChange={e => setNote(e.target.value)} placeholder={en ? 'e.g. brakes, waiting for parts' : 'مثال: الفرامل، بانتظار قطع'}/></label>
        <button type="button" className="primary" disabled={busy || !!problem} title={problem || undefined} onClick={() => void save()}>
          {busy ? (en ? 'Saving…' : 'جارٍ الحفظ…') : next === BACK_IN_SERVICE ? (en ? 'Put it back in service' : 'إعادتها للخدمة') : (en ? `Make it ${statusName(next as VehicleStatus, lang)}` : `تحويل إلى ${statusName(next as VehicleStatus, lang)}`)}</button>
      </div>}
    </div>}
    {done && <p role="status" className="nq-vs-done">{done}</p>}
    {error && <p role="alert" className="nq-vs-error">{error}</p>}
    <h4>{en ? 'History' : 'السجل'}</h4>
    {history === null ? <p className="nq-vs-muted">{en ? 'Loading…' : 'جارٍ التحميل…'}</p> : !history.length ? <p className="nq-vs-muted">{en ? 'No changes yet.' : 'لا تغييرات بعد.'}</p> :
      <ol className="nq-vs-history">{history.map(e => <li key={e.id} className={e.kind === 'driven' ? 'is-driven' : ''}>
        <i style={{ background: STATUS_COLOUR[e.to] }} aria-hidden="true"/>
        <span><b>{eventLine(e, lang)}</b>{e.note && <small>{e.note}</small>}</span>
        <time dateTime={e.at}>{e.at ? new Date(e.at).toLocaleString(en ? 'en-GB' : 'ar-SA', { dateStyle: 'medium', timeStyle: 'short' }) : ''}</time>
      </li>)}</ol>}
  </section>;
}
