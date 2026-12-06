// Live Tracking: everything about the selected vehicle in one panel beside the map (December 2026). Where it is and how fast, today's
// trips as a 24-hour line, the latest events of its trip, and the actions: follow it, show its trail, open its history, message the driver.
// The panel loads today's trips and the trip's route itself (two endpoints the dashboard already had) and hands the route to the map.
import { useEffect, useMemo, useRef, useState } from 'react';
import { Clock3, Gauge, MapPin, RefreshCw, X } from 'lucide-react';
import { eventLabel, eventValueText } from './tripDialogUi';
import type { LiveTrail } from './LiveFleetMap';
import { DAY_MS, dayBars, riyadhDayStart, toLiveTrail, type Route, type TripRow } from './liveTrackingUi';

type Lang = 'en'|'ar';
type Area = {id:string;name:string;status:string};
export type PanelPosition = {vehicle_id:number;plate:string;vehicle_class?:string;make_model?:string|null;driver_name:string|null;driver_id:number|null;latitude:number|null;longitude:number|null;recorded_at:string|null;speed_kmh:number|null;age_seconds:number|null;state:string;trip_active:boolean;geofences:Area[]};
type Props = {lang:Lang;position:PanelPosition;companyId:string;refreshKey:number|null;canAsk:boolean;canMessage:boolean;
  load:(path:string)=>Promise<unknown>;follow:boolean;trailOn:boolean;ageText:(seconds:number|null,lang:Lang)=>string;
  onFollow:(on:boolean)=>void;onTrailOn:(on:boolean)=>void;onTrail:(trail:LiveTrail|null)=>void;onClose:()=>void;onHistory:()=>void;onMessage:()=>void;onAsk:()=>void};

export default function LiveVehiclePanel({lang,position:p,companyId,refreshKey,canAsk,canMessage,load,follow,trailOn,ageText,onFollow,onTrailOn,onTrail,onClose,onHistory,onMessage,onAsk}:Props){
  const en = lang==='en';
  const [trips,setTrips] = useState<TripRow[]|null>(null);
  const [route,setRoute] = useState<Route|null>(null);
  const [failed,setFailed] = useState(false);
  const tripsAt = useRef(0);
  const trail = useRef(onTrail); trail.current = onTrail;
  const loader = useRef(load); loader.current = load;

  // Today's trips: when the vehicle is chosen, and again about once a minute while it stays chosen.
  useEffect(()=>{setTrips(null);setRoute(null);setFailed(false);tripsAt.current=0;},[p.vehicle_id]);
  useEffect(()=>{
    if(Date.now()-tripsAt.current<55000)return;
    tripsAt.current=Date.now();
    let alive=true;
    const now=Date.now();
    const q=new URLSearchParams({start_at:new Date(riyadhDayStart(now)).toISOString(),end_at:new Date(now+60000).toISOString(),vehicle_id:String(p.vehicle_id),limit:'200'});
    if(companyId)q.set('company_id',companyId);
    loader.current(`/api/v1/fleet/trips/search?${q}`).then(result=>{if(alive){setTrips(((result as {trips?:TripRow[]}).trips||[]));setFailed(false);}}).catch(()=>{if(alive){setFailed(true);tripsAt.current=0;}});
    return ()=>{alive=false;};
  },[p.vehicle_id,companyId,refreshKey]);

  // The trip whose route is shown: the one running now, otherwise the last one of today.
  const shownTrip = useMemo(()=>{
    if(!trips||!trips.length)return null;
    return trips.find(t=>t.status==='active')||trips[trips.length-1];
  },[trips]);
  const shownTripId = shownTrip?.id??null, shownTripActive = shownTrip?.status==='active';
  // Its route: once for a finished trip, at every refresh of the page for a running one.
  useEffect(()=>{
    if(shownTripId===null){setRoute(null);return;}
    let alive=true;
    loader.current(`/api/v1/fleet/trips/${shownTripId}/route`).then(result=>{if(alive)setRoute(result as Route);}).catch(()=>{/* the last route stays */});
    return ()=>{alive=false;};
  },[shownTripId,shownTripActive?refreshKey:0]);
  useEffect(()=>{trail.current(trailOn&&route&&route.trip_id===shownTripId?toLiveTrail(route,(type,value)=>({label:eventLabel(type,lang),detail:eventValueText(type,value,lang)})):null);},[route,trailOn,lang,shownTripId]);
  useEffect(()=>()=>{trail.current(null);},[]);

  const now = refreshKey??Date.now();
  const dayStart = riyadhDayStart(now);
  const bars = dayBars(trips||[],dayStart,now);
  const km = (trips||[]).reduce((sum,t)=>sum+Math.max(0,t.distance_km||0),0);
  const minutes = Math.round((trips||[]).reduce((sum,t)=>sum+Math.max(0,(t.ended_at?Date.parse(t.ended_at):now)-Date.parse(t.started_at)),0)/60000);
  const clock = (iso:string)=>new Date(iso).toLocaleTimeString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',hour:'2-digit',minute:'2-digit'});
  const kind = p.state==='moving'?'moving':p.state==='stationary'?'stationary':'unknown';
  const inside = (p.geofences||[]).filter(z=>z.status==='inside').map(z=>z.name).join(', ');
  const hasPlace = typeof p.latitude==='number'&&typeof p.longitude==='number';
  const events = route&&route.trip_id===shownTripId?[...route.violations].reverse().slice(0,5):[];

  return <aside className="nq-lt-panel" aria-label={en?`Vehicle ${p.plate}`:`المركبة ${p.plate}`}>
    <header className="nq-lt-panel-head">
      <div><strong dir="auto">{p.plate}</strong>{p.vehicle_class&&<span className={'nq-vclass nq-vclass-'+String(p.vehicle_class).toLowerCase()}>{p.vehicle_class}</span>}
        <span className={'nq-lt-pill is-'+kind}><i className={'nuqati-live-dot '+kind}/>{kind==='moving'?(en?'Moving':'متحركة'):kind==='stationary'?(en?'Stopped':'متوقفة'):p.state==='privacy'?(en?'Private':'خاص'):(en?'Offline':'غير متصلة')}</span></div>
      <button type="button" className="nq-lt-panel-close" aria-label={en?'Close':'إغلاق'} title={en?'Close':'إغلاق'} onClick={onClose}><X size={16}/></button>
    </header>
    <p className="nq-lt-panel-driver" dir="auto">{p.driver_name||(en?'No driver':'لا يوجد سائق')}{p.make_model&&<span> · {p.make_model}</span>}</p>

    <div className="nq-lt-panel-facts">
      <div><Gauge size={14}/><span>{en?'Speed':'السرعة'}</span><b>{kind==='unknown'||p.speed_kmh==null?'—':`${Math.round(Number(p.speed_kmh))} ${en?'km/h':'كم/س'}`}</b></div>
      <div><Clock3 size={14}/><span>{en?'Position age':'عمر الموقع'}</span><b>{p.state==='privacy'?'—':ageText(p.age_seconds,lang)}</b></div>
      <div className="is-wide"><MapPin size={14}/><span>{en?'Place':'المكان'}</span><b dir="auto">{inside||(hasPlace?(en?'Outside geofences':'خارج المناطق'):'—')}</b>
        {hasPlace&&<a href={`https://www.google.com/maps?q=${p.latitude},${p.longitude}`} target="_blank" rel="noopener noreferrer">{en?'Open in Google Maps':'فتح في خرائط Google'}</a>}</div>
    </div>

    <div className="nq-lt-panel-actions">
      <button type="button" className={follow?'is-on':''} aria-pressed={follow} disabled={!hasPlace} onClick={()=>onFollow(!follow)}>{en?'Follow':'تتبّع'}</button>
      <button type="button" className={trailOn?'is-on':''} aria-pressed={trailOn} onClick={()=>onTrailOn(!trailOn)}>{en?'Trail':'المسار'}</button>
      <button type="button" onClick={onHistory}>{en?'History':'السجل'}</button>
      {canMessage&&<button type="button" onClick={onMessage}>{en?'Message':'رسالة'}</button>}
      {canAsk&&<button type="button" className="nq-lt-panel-ask" title={en?'Request position':'طلب الموقع'} aria-label={en?'Request position':'طلب الموقع'} onClick={onAsk}><RefreshCw size={13}/></button>}
    </div>

    <section className="nq-lt-panel-block">
      <h4>{en?'Today':'اليوم'}<span>{trips===null?(failed?(en?'Could not load':'تعذر التحميل'):'…'):en?`${trips.length} trips · ${km.toFixed(1)} km · ${Math.floor(minutes/60)} h ${minutes%60} min`:`${trips.length} رحلة · ${km.toFixed(1)} كم · ${Math.floor(minutes/60)} س ${minutes%60} د`}</span></h4>
      <div className="nq-lt-day" role="img" aria-label={en?`Trips today on a 24-hour line: ${bars.length}`:`رحلات اليوم على خط ٢٤ ساعة: ${bars.length}`}>
        {bars.map(b=><i key={b.id} className={b.active?'is-active':''} style={{insetInlineStart:`${b.left}%`,width:`${Math.min(b.width,100-b.left)}%`}}/>)}
        <em style={{insetInlineStart:`${Math.min(100,(now-dayStart)/DAY_MS*100)}%`}}/>
      </div>
      <div className="nq-lt-day-hours" aria-hidden="true"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div>
      {trips&&trips.length>0&&<ul className="nq-lt-trips">{[...trips].reverse().slice(0,6).map(t=><li key={t.id} className={t.status==='active'?'is-active':''}>
        <span>{clock(t.started_at)} – {t.ended_at?clock(t.ended_at):(en?'now':'الآن')}</span><span>{(t.distance_km||0).toFixed(1)} {en?'km':'كم'}</span>{t.event_count>0&&<b title={en?'Events':'أحداث'}>{t.event_count}</b>}</li>)}</ul>}
      {trips&&trips.length===0&&<p className="nq-lt-panel-empty">{en?'No trips today.':'لا رحلات اليوم.'}</p>}
    </section>

    {events.length>0&&<section className="nq-lt-panel-block">
      <h4>{shownTripActive?(en?'Events of this trip':'أحداث هذه الرحلة'):(en?'Events of the last trip':'أحداث آخر رحلة')}</h4>
      <ul className="nq-lt-events">{events.map(v=><li key={v.id}><i/><span>{eventLabel(v.type,lang)}</span><span>{eventValueText(v.type,v.value,lang)}</span><time>{clock(v.recorded_at)}</time></li>)}</ul>
    </section>}
  </aside>;
}
