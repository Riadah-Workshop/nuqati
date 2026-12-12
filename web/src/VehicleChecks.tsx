// Vehicle checks (Vehicle Handover page, view "Right vehicle?"): trips that started away from where the vehicle was parked, and two
// phones driving one vehicle at once, worked out from the trips with no device in the vehicle. A manager marks each "Fine" or
// "Look into it". What is shown: vehicleChecksUi.ts. The server: backend/app/features/vehicle_checks.py.
import { useEffect, useRef, useState } from 'react';
import { detail, readChecks, reviewText, title, type Check, type Lang } from './vehicleChecksUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;

export default function VehicleChecks({ companyId, lang, canReview, request }: { companyId: string; lang: Lang; canReview: boolean; request: Request }) {
  const en = lang === 'en';
  const call = useRef(request); call.current = request;
  const [days, setDays] = useState(14);
  const [data, setData] = useState<{ checks: Check[]; open: number } | null>(null);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<number | null>(null);
  const [reload, setReload] = useState(0);
  const when = (iso: string) => new Date(iso).toLocaleString(en ? 'en-GB' : 'ar-SA', { timeZone: 'Asia/Riyadh', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

  useEffect(() => {
    let alive = true;
    const q = new URLSearchParams({ days: String(days) }); if (companyId) q.set('company_id', companyId);
    call.current(`/api/v1/fleet/vehicle-checks?${q}`).then(r => { if (alive) setData(readChecks(r)); }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [companyId, days, reload]);

  async function review(c: Check, state: 'fine' | 'investigate') {
    setBusy(c.trip_id); setError('');
    try {
      await call.current(`/api/v1/fleet/vehicle-checks/${c.trip_id}/review`, { method: 'POST', body: JSON.stringify({ state, note: (notes[c.trip_id] || '').trim() }) });
      setReload(n => n + 1);
    } catch (r) { setError(String(r)); } finally { setBusy(null); }
  }

  return <section className="panel nq-vc">
    <div className="nq-vc-head">
      <div><strong>{data ? (data.open ? (en ? `${data.open} to review` : `${data.open} للمراجعة`) : (en ? 'Nothing to review' : 'لا شيء للمراجعة')) : '…'}</strong>
        <p>{en ? 'Is each driver in the vehicle the system says he holds? Worked out from the trips: a trip that began more than 1 km from where the vehicle was parked, or two drivers on one vehicle at once.'
          : 'هل كل سائق في المركبة المسجلة له؟ من الرحلات: رحلة بدأت على بعد أكثر من 1 كم من مكان وقوف المركبة، أو سائقان على مركبة واحدة في الوقت نفسه.'}</p></div>
      <select value={days} onChange={e => setDays(Number(e.target.value))} aria-label={en ? 'Period' : 'الفترة'}>
        {[7, 14, 30, 60].map(d => <option key={d} value={d}>{en ? `Last ${d} days` : `آخر ${d} يوماً`}</option>)}
      </select>
    </div>
    {error && <div className="notice error" role="alert">{error}</div>}
    {data && !data.checks.length && <p className="nq-vc-empty">{en ? 'Every trip started where its vehicle was.' : 'كل الرحلات بدأت حيث كانت مركباتها.'}</p>}
    <ul className="nq-vc-list">{data?.checks.map(c => <li key={`${c.kind}-${c.trip_id}`} className={c.review ? 'is-done' : ''}>
      <div className="nq-vc-main">
        <strong>{title(c, lang)}</strong>
        <span className="nq-vc-who" dir="auto">{c.driver} · {c.plate_number} · {when(c.started_at)}</span>
        <span>{detail(c, lang)}</span>
        <small className={c.review?.state === 'investigate' ? 'is-warn' : ''}>{reviewText(c.review, lang)}</small>
      </div>
      {canReview && <div className="nq-vc-actions">
        <input value={notes[c.trip_id] ?? ''} maxLength={200} onChange={e => setNotes(n => ({ ...n, [c.trip_id]: e.target.value }))} placeholder={en ? 'Note (optional)' : 'ملاحظة (اختياري)'} aria-label={en ? 'Note' : 'ملاحظة'}/>
        <button type="button" disabled={busy === c.trip_id} onClick={() => void review(c, 'fine')}>{en ? 'Fine' : 'سليم'}</button>
        <button type="button" className="is-warn" disabled={busy === c.trip_id} onClick={() => void review(c, 'investigate')}>{en ? 'Look into it' : 'يحتاج متابعة'}</button>
      </div>}
    </li>)}</ul>
  </section>;
}
