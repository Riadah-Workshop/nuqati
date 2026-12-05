import { useEffect, useState } from 'react';
import { Clock3, RefreshCw } from 'lucide-react';
import { visitDuration } from './geofenceVisitsUi';

type Visit = {
  id: number; zone_id: string; zone_name: string; vehicle_id: number; plate_number: string; driver_name: string | null;
  entered_at: string; exited_at: string | null; started_inside: boolean; seconds_inside: number; inside_now: boolean;
};

/** Time inside each geofence: one row per stay, from the first GPS point inside to the first point outside (app/geofence_visits.py). */
export default function GeofenceVisits({ companyId, lang, request }:
  { companyId: string; lang: 'en' | 'ar'; request: (path: string) => Promise<any> }) {
  const ar = lang === 'ar';
  const [days, setDays] = useState(7);
  const [visits, setVisits] = useState<Visit[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  async function load() {
    if (!companyId) { setVisits([]); return; }
    setLoading(true); setError('');
    try { setVisits((await request(`/api/v1/fleet/geofence-visits?company_id=${companyId}&days=${days}`)).visits || []); }
    catch (e) { setError(String(e)); } finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [companyId, days]);
  const when = (iso: string | null) => iso ? new Date(iso).toLocaleString(ar ? 'ar-SA' : 'en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '';
  return <section className="panel">
    <div className="panel-heading">
      <div><h3><Clock3 size={18}/> {ar ? 'الوقت داخل المناطق الجغرافية' : 'Time inside geofences'}</h3>
        <p>{ar ? 'كل زيارة من أول نقطة GPS داخل المنطقة إلى أول نقطة خارجها، حتى عبر عدة رحلات.' : 'Each stay runs from the first GPS point inside the zone to the first point outside it, even across trips.'}</p></div>
      <div className="nq-selection-controls">
        <label>{ar ? 'الفترة' : 'Period'}<select value={days} onChange={e => setDays(Number(e.target.value))}>
          {[1, 7, 30, 92].map(d => <option key={d} value={d}>{ar ? `آخر ${d} يوم` : `Last ${d} day${d > 1 ? 's' : ''}`}</option>)}
        </select></label>
        <button type="button" className="refresh" disabled={loading} onClick={() => void load()}><RefreshCw size={15}/>{ar ? 'تحديث' : 'Refresh'}</button>
      </div>
    </div>
    {error && <div role="alert" className="notice">{error}</div>}
    {!companyId ? <div className="nq-selection-empty">{ar ? 'اختر شركة أولاً.' : 'Choose a company first.'}</div>
      : !visits.length ? <div className="nq-selection-empty">{loading ? (ar ? 'جارٍ التحميل…' : 'Loading…') : (ar ? 'لا توجد زيارات في هذه الفترة.' : 'No visits in this period.')}</div>
      : <div className="table-wrap"><table><thead><tr>
          <th>{ar ? 'المنطقة' : 'Zone'}</th><th>{ar ? 'المركبة' : 'Vehicle'}</th><th>{ar ? 'السائق' : 'Driver'}</th>
          <th>{ar ? 'الدخول' : 'Entered'}</th><th>{ar ? 'الخروج' : 'Left'}</th><th>{ar ? 'المدة داخل المنطقة' : 'Time inside'}</th>
        </tr></thead><tbody>
          {visits.map(v => <tr key={v.id}>
            <td>{v.zone_name}</td><td>{v.plate_number}</td><td>{v.driver_name || '—'}</td>
            <td>{v.started_inside && <span title={ar ? 'كانت المركبة داخل المنطقة عند بدء الرحلة' : 'The vehicle was already inside when the trip began'}>≤ </span>}{when(v.entered_at)}</td>
            <td>{v.inside_now ? <strong className="nq-inside-now">{ar ? 'داخل المنطقة الآن' : 'Still inside'}</strong> : when(v.exited_at)}</td>
            <td>{v.started_inside ? (ar ? 'على الأقل ' : 'at least ') : ''}{visitDuration(v.seconds_inside, lang)}</td>
          </tr>)}
        </tbody></table></div>}
  </section>;
}
