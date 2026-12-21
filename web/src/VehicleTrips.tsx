// Historical Tracking > Vehicles: the trips of the vehicles themselves (21 December 2026). A vehicle with a tracker shows its
// tracker's trips (ignition on to ignition off); a vehicle without one shows its driver's phone trips. The Trips tab beside it stays
// the drivers' record, from their phones. "Map" opens the vehicle's day on the map.
import { useEffect, useMemo, useRef, useState } from 'react';
import { MapPin, Search } from 'lucide-react';
import { formatDuration } from './tripDialogUi';
import { riyadhDate } from './liveTrackingUi';
import { dayRange, endNote, newestFirst, sourceLabel, totals, tripMinutes, type VehicleTrip } from './vehicleTripsUi';
import './trip-dialog.css';

type Lang = 'en'|'ar';
type VehicleOption = {id:number;plate_number:string;make_model?:string|null};
type Props = {lang:Lang;companyId:string;vehicles:VehicleOption[];load:(path:string)=>Promise<unknown>;initialVehicleId?:string;
  onShowDay:(vehicleId:number,date:string)=>void};

export default function VehicleTrips({lang,companyId,vehicles,load,initialVehicleId='',onShowDay}:Props){
  const en = lang==='en';
  const t = (english:string,arabic:string)=>en?english:arabic;
  const loader = useRef(load); loader.current = load;
  const [vehicleId,setVehicleId] = useState(initialVehicleId);
  const [from,setFrom] = useState(()=>riyadhDate(Date.now()-6*86400000));
  const [to,setTo] = useState(()=>riyadhDate(Date.now()));
  const [trips,setTrips] = useState<VehicleTrip[]|null>(null);
  const [truncated,setTruncated] = useState(false);
  const [loading,setLoading] = useState(false);
  const [error,setError] = useState('');
  const search = ()=>{
    const range=dayRange(from,to);
    if(!range){setError(t('Choose a first and a last day, at most 92 days apart.','اختر اليوم الأول والأخير، بفارق لا يتجاوز ٩٢ يوماً.'));return;}
    setLoading(true);setError('');
    const q=new URLSearchParams({start_at:range.start,end_at:range.end,limit:'1000'});
    if(companyId)q.set('company_id',companyId);
    if(vehicleId)q.set('vehicle_id',vehicleId);
    loader.current(`/api/v1/fleet/vehicle-trips/search?${q}`).then(result=>{
      const r=result as {trips?:VehicleTrip[];truncated?:boolean};
      setTrips(newestFirst(r.trips||[]));setTruncated(Boolean(r.truncated));
    }).catch(()=>{setTrips([]);setError(t('The trips could not be loaded.','تعذر تحميل الرحلات.'));}).finally(()=>setLoading(false));
  };
  useEffect(()=>{search();},[companyId,vehicleId]);
  const now = Date.now();
  const sum = useMemo(()=>totals(trips||[],now),[trips]);
  const plate = (id:number)=>vehicles.find(v=>v.id===id)?.plate_number||`#${id}`;
  const when = (iso:string)=>new Date(iso).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});
  return <section className="nq-trips" aria-label={t('Vehicle trips','رحلات المركبات')}>
    <div className="nq-trips-toolbar">
      <div className="nq-trips-heading">
        <h3>{t('Vehicle trips','رحلات المركبات')}</h3>
        <small>{t('A vehicle with a tracker shows its tracker\u2019s trips, from ignition on to ignition off. With a dashcam and no tracker, the dashcam\u2019s. With neither, its driver\u2019s phone trips.',
          'المركبة التي بها جهاز تتبع تعرض رحلات الجهاز، من تشغيل المحرك إلى إطفائه. وإن كان بها كاميرا بلا جهاز تتبع فرحلات الكاميرا. وإن لم يكن بها أيٌّ منهما فرحلات هاتف سائقها.')}</small>
      </div>
      <div className="nuqati-history-filter-grid">
        <label>{t('Vehicle','المركبة')}<select value={vehicleId} onChange={e=>setVehicleId(e.target.value)}><option value="">{t('All vehicles','جميع المركبات')}</option>
          {vehicles.map(v=><option key={v.id} value={v.id}>{v.plate_number}{v.make_model?` — ${v.make_model}`:''}</option>)}</select></label>
        <label>{t('From','من')}<input type="date" value={from} max={to} onChange={e=>setFrom(e.target.value)}/></label>
        <label>{t('To','إلى')}<input type="date" value={to} min={from} onChange={e=>setTo(e.target.value)}/></label>
        <button type="button" className="primary" disabled={loading} onClick={search}><Search size={15}/>{loading?t('Searching…','جار البحث…'):t('Search','بحث')}</button>
      </div>
    </div>
    {error&&<p role="alert">{error}</p>}
    {trips&&trips.length>0&&<p className="nq-trips-summary">{t(
      `${sum.trips} trips · ${sum.km.toFixed(1)} km · ${formatDuration(sum.minutes,lang)} · ${sum.tracker} from trackers, ${sum.dashcam?`${sum.dashcam} from dashcams, `:''}${sum.phone} from phones${sum.active?` · ${sum.active} running now`:''}`,
      `${sum.trips} رحلة · ${sum.km.toFixed(1)} كم · ${formatDuration(sum.minutes,lang)} · ${sum.tracker} من أجهزة التتبع، ${sum.dashcam?`${sum.dashcam} من الكاميرات، `:''}${sum.phone} من الهواتف${sum.active?` · ${sum.active} جارية الآن`:''}`)}
      {truncated&&<> · {t('Only the first 1,000 are shown: choose a shorter range.','تُعرض أول ١٠٠٠ فقط: اختر نطاقاً أقصر.')}</>}</p>}
    {trips&&trips.length===0&&!loading&&<div className="nq-trips-empty"><strong>{t('No vehicle trips in this range.','لا رحلات للمركبات في هذا النطاق.')}</strong></div>}
    {trips&&trips.length>0&&<div className="nq-trips-table-wrap"><table className="nq-trips-table">
      <thead><tr><th>{t('Vehicle','المركبة')}</th><th>{t('Source','المصدر')}</th><th>{t('Driver','السائق')}</th><th>{t('Start · Saudi time','البداية · السعودية')}</th>
        <th>{t('Stop · Saudi time','النهاية · السعودية')}</th><th>{t('Duration','المدة')}</th><th>{t('Distance','المسافة')}</th><th>{t('Max speed','السرعة القصوى')}</th>
        <th>{t('Status','الحالة')}</th><th>{t('Map','الخريطة')}</th></tr></thead>
      <tbody>{trips.map(trip=><tr key={`${trip.source}${trip.id}`} className="nq-trips-row">
        <td data-label={t('Vehicle','المركبة')}><span className="nq-trips-plate"><span>{plate(trip.vehicle_id)}</span></span></td>
        <td data-label={t('Source','المصدر')}>{sourceLabel(trip.source,lang)}</td>
        <td data-label={t('Driver','السائق')} dir="auto">{trip.driver_name||t('No driver','لا يوجد سائق')}</td>
        <td data-label={t('Start','البداية')}>{when(trip.started_at)}</td>
        <td data-label={t('Stop','النهاية')}>{trip.ended_at?when(trip.ended_at):'—'}</td>
        <td data-label={t('Duration','المدة')}>{formatDuration(tripMinutes(trip,now),lang)}</td>
        <td data-label={t('Distance','المسافة')}>{(trip.distance_km||0).toFixed(1)} {t('km','كم')}</td>
        <td data-label={t('Max speed','السرعة القصوى')}>{trip.max_speed_kmh?`${Math.round(trip.max_speed_kmh)} ${t('km/h','كم/س')}`:'—'}</td>
        <td data-label={t('Status','الحالة')}>{trip.status==='active'?t('Running','جارية'):t('Completed','مكتملة')}{endNote(trip,lang)&&<small> · {endNote(trip,lang)}</small>}</td>
        <td data-label={t('Map','الخريطة')}><button type="button" className="refresh" onClick={()=>onShowDay(trip.vehicle_id,riyadhDate(Date.parse(trip.started_at)))}
          aria-label={t(`Show ${plate(trip.vehicle_id)} on the map for this day`,`عرض ${plate(trip.vehicle_id)} على الخريطة لهذا اليوم`)}><MapPin size={14}/>{t('Map','الخريطة')}</button></td>
      </tr>)}</tbody></table></div>}
  </section>;
}
