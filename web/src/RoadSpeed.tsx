// Road Speed (December 2026): speeding judged by the road's own limit. Streets 80; main roads 90 to 110 (110 without a sign); highways
// 120 to 140 (140 without a sign); trucks and buses keep their ceiling. Each company chooses Off, Trial or On in Configuration.
// What is read and shown: roadSpeedUi.ts. The server: backend/app/features/road_speed.py and backend/app/road_speed_check.py.
import { useEffect, useRef, useState } from 'react';
import { knownShare, line, mapLink, readReport, status, wrongShare, type Lang, type Report } from './roadSpeedUi';

type Request = (path: string, options?: RequestInit) => Promise<any>;

export default function RoadSpeed({ companyId, lang, canReview, request }: { companyId: string; lang: Lang; canReview: boolean; request: Request }) {
  const en = lang === 'en';
  const call = useRef(request); call.current = request;
  const [days, setDays] = useState(14);
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const when = (iso: string) => new Date(iso).toLocaleString(en ? 'en-GB' : 'ar-SA', { timeZone: 'Asia/Riyadh', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

  useEffect(() => {
    let alive = true;
    const q = new URLSearchParams({ days: String(days) }); if (companyId) q.set('company_id', companyId);
    call.current(`/api/v1/fleet/road-speed?${q}`).then(r => { if (alive) setReport(readReport(r)); }).catch(r => { if (alive) setError(String(r)); });
    return () => { alive = false; };
  }, [companyId, days, reload]);

  async function review(id: number, value: 'correct' | 'wrong') {
    setError('');
    try { await call.current(`/api/v1/fleet/road-speed/${id}/review`, { method: 'POST', body: JSON.stringify({ review: value }) }); setReload(n => n + 1); }
    catch (r) { setError(String(r)); }
  }

  const wrong = report ? wrongShare(report.reviewed) : null;
  const modeText = report?.mode === 'on' ? (en ? 'On: counted in scores' : 'مفعّل: محسوبة في النقاط') : report?.mode === 'trial' ? (en ? 'Trial: listed only' : 'تجربة: عرض فقط') : (en ? 'Off' : 'متوقف');
  return <section className="panel nq-rs">
    <div className="nq-rs-rule">
      <strong>{en ? 'The rule' : 'القاعدة'}</strong>
      <span>{en ? 'Streets 80 · main roads 90–110 (110 without a sign) · highways 120–140 (140 without a sign) · heavy trucks at most 80, medium trucks and buses 100 · a violation is more than 10 km/h over for 10 seconds.'
        : 'الشوارع 80 · الطرق الرئيسية 90–110 (110 بدون لوحة) · الطرق السريعة 120–140 (140 بدون لوحة) · الشاحنات الثقيلة 80 كحد أقصى، المتوسطة والحافلات 100 · المخالفة أكثر من 10 كم/س لمدة 10 ثوان.'}</span>
    </div>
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
