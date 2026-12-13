import { useEffect, useState } from 'react';
import { Clock3, RefreshCw } from 'lucide-react';
import { visitDuration } from './geofenceVisitsUi';
import { kindColour, kindText, limitText } from './geofenceZonesUi';

type Visit = {
  id: number; zone_id: string; zone_name: string; vehicle_id: number; plate_number: string; driver_name: string | null;
  entered_at: string; exited_at: string | null; started_inside: boolean; seconds_inside: number; inside_now: boolean;
  limit_minutes?: number | null; too_long?: boolean;
};
type ZoneLine = {
  zone_id: string; zone_name: string; kind: string; kind_label: string | null; limit_minutes: number | null; exists: boolean;
  visits: number; total_seconds: number; average_seconds: number; longest_seconds: number; inside_now: number; too_long: number; too_long_now: number;
};

/** Time inside each geofence: one line per zone (visits, average, longest, stays longer than the zone allows), then one row per
 *  stay, from the first GPS point inside to the first point outside (app/geofence_visits.py, app/geofence_zone_logic.py). */
export default function GeofenceVisits({ companyId, lang, request }:
  { companyId: string; lang: 'en' | 'ar'; request: (path: string) => Promise<any> }) {
  const ar = lang === 'ar';
  const [days, setDays] = useState(7);
  const [visits, setVisits] = useState<Visit[]>([]);
  const [zones, setZones] = useState<ZoneLine[]>([]);
  const [zoneId, setZoneId] = useState('');
  const [onlyLong, setOnlyLong] = useState(false);
  // two views of the same period: one line per zone, or one line per stay (choosing a zone or "Show them" opens the stays)
  const [view, setView] = useState<'zones' | 'stays'>('zones');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  async function load() {
    if (!companyId) { setVisits([]); setZones([]); return; }
    setLoading(true); setError('');
    try {
      const [list, report] = await Promise.all([request(`/api/v1/fleet/geofence-visits?company_id=${companyId}&days=${days}`),
        request(`/api/v1/fleet/geofence-visits/summary?company_id=${companyId}&days=${days}`)]);
      setVisits(list.visits || []); setZones(report.zones || []);
    }
    catch (e) { setError(String(e)); } finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, [companyId, days]);
  const when = (iso: string | null) => iso ? new Date(iso).toLocaleString(ar ? 'ar-SA' : 'en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '';
  const longNow = zones.reduce((sum, zone) => sum + zone.too_long_now, 0);
  const shown = visits.filter(v => (!zoneId || v.zone_id === zoneId) && (!onlyLong || v.too_long));
  return <section className="panel nq-gv">
    <div className="nq-gv-head">
      <h3><Clock3 size={18}/> {ar ? 'الوقت داخل المناطق' : 'Time inside geofences'}</h3>
      <div className="nq-gv-views" role="group" aria-label={ar ? 'العرض' : 'View'}>
        <button type="button" aria-pressed={view === 'zones'} className={view === 'zones' ? 'is-on' : ''} onClick={() => setView('zones')}>{ar ? 'حسب المنطقة' : 'By zone'}</button>
        <button type="button" aria-pressed={view === 'stays'} className={view === 'stays' ? 'is-on' : ''} onClick={() => setView('stays')}>{ar ? `الزيارات · ${shown.length}` : `Stays · ${shown.length}`}</button>
      </div>
      <div className="nq-gv-controls">
        <select value={days} onChange={e => setDays(Number(e.target.value))} aria-label={ar ? 'الفترة' : 'Period'}>
          {[1, 7, 30, 92].map(d => <option key={d} value={d}>{ar ? `آخر ${d} يوم` : `Last ${d} day${d > 1 ? 's' : ''}`}</option>)}
        </select>
        <button type="button" className="refresh" disabled={loading} onClick={() => void load()}><RefreshCw size={15}/>{ar ? 'تحديث' : 'Refresh'}</button>
      </div>
    </div>
    <p className="nq-gv-help">{ar ? 'الزيارة من أول نقطة داخل المنطقة إلى أول نقطة خارجها، حتى عبر عدة رحلات.' : 'A stay runs from the first GPS point inside to the first point outside, even across trips.'}</p>
    {error && <div role="alert" className="notice">{error}</div>}
    {longNow > 0 && <div role="alert" className="nq-gz-alert">⏱️ {ar ? `${longNow} مركبة داخل منطقة الآن لمدة أطول من المسموح.` : `${longNow} ${longNow === 1 ? 'vehicle is' : 'vehicles are'} inside a zone right now for longer than the zone allows.`}
      <button type="button" className="refresh" onClick={() => { setOnlyLong(true); setZoneId(''); setView('stays'); }}>{ar ? 'عرضها' : 'Show them'}</button></div>}
    {!companyId ? <div className="nq-selection-empty">{ar ? 'اختر شركة أولاً.' : 'Choose a company first.'}</div> : <>
      {view === 'zones' && zones.length === 0 && <div className="nq-selection-empty">{loading ? (ar ? 'جارٍ التحميل…' : 'Loading…') : (ar ? 'لا توجد زيارات في هذه الفترة.' : 'No visits in this period.')}</div>}
      {view === 'zones' && zones.length > 0 && <div className="table-wrap nq-gz-zones"><table><thead><tr>
        <th>{ar ? 'المنطقة' : 'Zone'}</th><th>{ar ? 'النوع' : 'Type'}</th><th>{ar ? 'الزيارات' : 'Visits'}</th><th>{ar ? 'المتوسط' : 'Average'}</th>
        <th>{ar ? 'الأطول' : 'Longest'}</th><th>{ar ? 'داخلها الآن' : 'Inside now'}</th><th>{ar ? 'أطول زيارة مسموحة' : 'Longest allowed'}</th><th>{ar ? 'تجاوزت المدة' : 'Too long'}</th>
      </tr></thead><tbody>
        {zones.map(zone => <tr key={zone.zone_id} className={zone.zone_id === zoneId ? 'is-chosen' : ''}>
          <td><button type="button" className="nq-gz-zone-pick" aria-pressed={zone.zone_id === zoneId} onClick={() => { setZoneId(zone.zone_id); setView('stays'); }}>
            <i className="nq-gz-dot" style={{ background: kindColour(zone.kind) }} aria-hidden="true"/><span dir="auto">{zone.zone_name}</span></button>
            {!zone.exists && <small> ({ar ? 'محذوفة' : 'deleted'})</small>}</td>
          <td>{kindText(zone.kind, zone.kind_label, lang)}</td><td>{zone.visits}</td>
          <td>{zone.visits ? visitDuration(zone.average_seconds, lang) : '—'}</td><td>{zone.visits ? visitDuration(zone.longest_seconds, lang) : '—'}</td>
          <td>{zone.inside_now || '—'}</td><td>{limitText(zone.limit_minutes, lang) || '—'}</td>
          <td>{zone.too_long ? <strong className="nq-gz-long">{zone.too_long}{zone.too_long_now ? (ar ? ` (${zone.too_long_now} الآن)` : ` (${zone.too_long_now} now)`) : ''}</strong> : '—'}</td>
        </tr>)}
      </tbody></table></div>}
      {view === 'stays' && (zoneId || onlyLong) && <div className="nq-gz-shown">
        {zoneId && <span>{ar ? 'المنطقة' : 'Zone'}: <b dir="auto">{zones.find(z => z.zone_id === zoneId)?.zone_name}</b></span>}
        {onlyLong && <span>{ar ? 'الزيارات الأطول من المسموح فقط' : 'Only stays longer than allowed'}</span>}
        <button type="button" className="refresh" onClick={() => { setZoneId(''); setOnlyLong(false); }}>{ar ? 'عرض الكل' : 'Show all'}</button></div>}
      {view === 'stays' && (!shown.length ? <div className="nq-selection-empty">{loading ? (ar ? 'جارٍ التحميل…' : 'Loading…') : (ar ? 'لا توجد زيارات في هذه الفترة.' : 'No visits in this period.')}</div>
      : <div className="table-wrap"><table><thead><tr>
          <th>{ar ? 'المنطقة' : 'Zone'}</th><th>{ar ? 'المركبة' : 'Vehicle'}</th><th>{ar ? 'السائق' : 'Driver'}</th>
          <th>{ar ? 'الدخول' : 'Entered'}</th><th>{ar ? 'الخروج' : 'Left'}</th><th>{ar ? 'المدة داخل المنطقة' : 'Time inside'}</th>
        </tr></thead><tbody>
          {shown.map(v => <tr key={v.id}>
            <td>{v.zone_name}</td><td>{v.plate_number}</td><td>{v.driver_name || '—'}</td>
            <td>{v.started_inside && <span title={ar ? 'كانت المركبة داخل المنطقة عند بدء الرحلة' : 'The vehicle was already inside when the trip began'}>≤ </span>}{when(v.entered_at)}</td>
            <td>{v.inside_now ? <strong className="nq-inside-now">{ar ? 'داخل المنطقة الآن' : 'Still inside'}</strong> : when(v.exited_at)}</td>
            <td>{v.started_inside ? (ar ? 'على الأقل ' : 'at least ') : ''}{visitDuration(v.seconds_inside, lang)}
              {v.too_long && <strong className="nq-gz-long"> · {ar ? `أطول من ${limitText(v.limit_minutes, lang)}` : `over ${limitText(v.limit_minutes, lang)}`}</strong>}</td>
          </tr>)}
        </tbody></table></div>)}
    </>}
  </section>;
}
