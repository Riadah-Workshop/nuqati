// Live Tracking: everything about the selected vehicle in one panel beside the map (December 2026). Where it is and how fast, today's
// trips as a 24-hour line, the latest events of its trip, and the actions: follow it, show its trail, open its history, message the driver.
// The panel loads today's trips and the trip's route itself (two endpoints the dashboard already had) and hands the route to the map.
import { useEffect, useMemo, useRef, useState } from 'react';
import { Clock3, Gauge, MapPin, RefreshCw, X } from 'lucide-react';
import { eventLabel, eventValueText } from './tripDialogUi';
import { isSessionEvent, speedingStretches } from './eventMarks';
import EventMark from './EventMark';
import LocationShareDialog from './LocationShareDialog';
import type { LiveReplayPoint, LiveTrail } from './LiveFleetMap';
import { DAY_MS, dayBars, replayAt, riyadhDate, riyadhDateStart, riyadhDayStart, timedPoints, toLiveTrail, tripRoutePath, type Route, type TripRow } from './liveTrackingUi';

type Lang = 'en'|'ar';
type Area = {id:string;name:string;status:string};
export type PanelPosition = {vehicle_id:number;plate:string;vehicle_class?:string;make_model?:string|null;driver_name:string|null;driver_id:number|null;latitude:number|null;longitude:number|null;recorded_at:string|null;speed_kmh:number|null;age_seconds:number|null;state:string;trip_active:boolean;geofences:Area[];source?:'tracker'|'dashcam'|'phone';ignition?:boolean|null};
type Props = {lang:Lang;position:PanelPosition;companyId:string;refreshKey:number|null;canAsk:boolean;canMessage:boolean;
  canShare?:boolean;call?:(path:string,options?:RequestInit)=>Promise<any>;
  load:(path:string)=>Promise<unknown>;follow:boolean;trailOn:boolean;ageText:(seconds:number|null,lang:Lang)=>string;
  onFollow:(on:boolean)=>void;onTrailOn:(on:boolean)=>void;onTrail:(trail:LiveTrail|null)=>void;onReplay:(point:LiveReplayPoint)=>void;onClose:()=>void;onHistory:()=>void;onMessage:()=>void;onAsk:()=>void};

export default function LiveVehiclePanel({lang,position:p,companyId,refreshKey,canAsk,canMessage,canShare,call,load,follow,trailOn,ageText,onFollow,onTrailOn,onTrail,onReplay,onClose,onHistory,onMessage,onAsk}:Props){
  const en = lang==='en';
  const [trips,setTrips] = useState<TripRow[]|null>(null);
  const [route,setRoute] = useState<Route|null>(null);
  const [failed,setFailed] = useState(false);
  const tripsAt = useRef(0);
  const trail = useRef(onTrail); trail.current = onTrail;
  const loader = useRef(load); loader.current = load;
  // History: a day, its trips, and one of them replayed on the map (a blue arrow that moves along the route).
  const [mode,setMode] = useState<'live'|'history'>('live');
  const [sharing,setSharing] = useState(false);
  const [histDate,setHistDate] = useState(()=>riyadhDate(Date.now()));
  const [histTrips,setHistTrips] = useState<TripRow[]|null>(null);
  const [histRoute,setHistRoute] = useState<Route|null>(null);
  const [histLoading,setHistLoading] = useState(false);
  const [playing,setPlaying] = useState(false);
  const [rate,setRate] = useState(30);
  const [elapsed,setElapsed] = useState(0);
  const replay = useRef(onReplay); replay.current = onReplay;
  const words = (type:string,value:number)=>({label:eventLabel(type,lang),detail:eventValueText(type,value,lang)});

  // Today's trips: when the vehicle is chosen, and again about once a minute while it stays chosen.
  useEffect(()=>{setTrips(null);setRoute(null);setFailed(false);tripsAt.current=0;},[p.vehicle_id]);
  useEffect(()=>{
    if(Date.now()-tripsAt.current<55000)return;
    tripsAt.current=Date.now();
    let alive=true;
    const now=Date.now();
    const q=new URLSearchParams({start_at:new Date(riyadhDayStart(now)).toISOString(),end_at:new Date(now+60000).toISOString(),vehicle_id:String(p.vehicle_id),limit:'200'});
    if(companyId)q.set('company_id',companyId);
    loader.current(`/api/v1/fleet/vehicle-trips/search?${q}`).then(result=>{if(alive){setTrips(((result as {trips?:TripRow[]}).trips||[]));setFailed(false);}}).catch(()=>{if(alive){setFailed(true);tripsAt.current=0;}});
    return ()=>{alive=false;};
  },[p.vehicle_id,companyId,refreshKey]);

  // The trip whose route is shown: the one running now, otherwise the last one of today.
  const shownTrip = useMemo(()=>{
    if(!trips||!trips.length)return null;
    return trips.find(t=>t.status==='active')||trips[trips.length-1];
  },[trips]);
  const shownTripId = shownTrip?.id??null, shownTripActive = shownTrip?.status==='active', shownTripPath = shownTrip?tripRoutePath(shownTrip):'';
  // Its route: once for a finished trip, at every refresh of the page for a running one.
  useEffect(()=>{
    if(shownTripId===null){setRoute(null);return;}
    let alive=true;
    loader.current(shownTripPath).then(result=>{if(alive)setRoute(result as Route);}).catch(()=>{/* the last route stays */});
    return ()=>{alive=false;};
  },[shownTripId,shownTripActive?refreshKey:0]);
  // What the map draws behind the vehicle: in History the chosen trip, otherwise the running (or last) trip while Trail is on.
  useEffect(()=>{
    // with the pieces of road driven while speeding (drawn as road, not as pins)
    const drawn=(r:Route)=>({...toLiveTrail(r,words),stretches:speedingStretches(r.points,r.violations)});
    if(mode==='history'){trail.current(histRoute?drawn(histRoute):null);return;}
    trail.current(trailOn&&route&&route.trip_id===shownTripId?drawn(route):null);
  },[mode,histRoute,route,trailOn,lang,shownTripId]);
  useEffect(()=>()=>{trail.current(null);},[]);

  // The trips of the chosen day.
  useEffect(()=>{
    if(mode!=='history')return;
    let alive=true;
    setHistTrips(null);setHistRoute(null);setPlaying(false);setElapsed(0);
    const from=riyadhDateStart(histDate);
    if(!Number.isFinite(from)){setHistTrips([]);return;}
    const q=new URLSearchParams({start_at:new Date(from).toISOString(),end_at:new Date(from+DAY_MS-1000).toISOString(),vehicle_id:String(p.vehicle_id),limit:'200'});
    if(companyId)q.set('company_id',companyId);
    loader.current(`/api/v1/fleet/vehicle-trips/search?${q}`).then(result=>{if(alive)setHistTrips((result as {trips?:TripRow[]}).trips||[]);}).catch(()=>{if(alive)setHistTrips([]);});
    return ()=>{alive=false;};
  },[mode,histDate,p.vehicle_id,companyId]);
  const openTrip=(id:number)=>{
    setHistLoading(true);setPlaying(false);setElapsed(0);
    loader.current(tripRoutePath((histTrips||[]).find(t=>t.id===id)||{id})).then(result=>{setHistRoute(result as Route);}).catch(()=>{setHistRoute(null);}).finally(()=>setHistLoading(false));
  };
  const histPoints = useMemo(()=>histRoute?timedPoints(histRoute):[],[histRoute]);
  const duration = histPoints.length>1?histPoints[histPoints.length-1].ms-histPoints[0].ms:0;
  const spot = mode==='history'&&histPoints.length?replayAt(histPoints,elapsed):null;
  useEffect(()=>{replay.current(spot?{latitude:spot.latitude,longitude:spot.longitude,heading:spot.heading}:null);},[spot?.latitude,spot?.longitude,spot?.heading]);
  useEffect(()=>()=>{replay.current(null);},[]);
  // Playing: every tenth of a second the replay moves on by a tenth of a second times the chosen speed, and stops at the end.
  useEffect(()=>{
    if(!playing||duration<=0)return;
    const tick=window.setInterval(()=>setElapsed(v=>Math.min(duration,v+100*rate)),100);
    return ()=>window.clearInterval(tick);
  },[playing,rate,duration]);
  useEffect(()=>{if(playing&&elapsed>=duration)setPlaying(false);},[playing,elapsed,duration]);


  const now = refreshKey??Date.now();
  const dayStart = riyadhDayStart(now);
  const bars = dayBars(trips||[],dayStart,now);
  const km = (trips||[]).reduce((sum,t)=>sum+Math.max(0,t.distance_km||0),0);
  const minutes = Math.round((trips||[]).reduce((sum,t)=>sum+Math.max(0,(t.ended_at?Date.parse(t.ended_at):now)-Date.parse(t.started_at)),0)/60000);
  const clock = (iso:string)=>new Date(iso).toLocaleTimeString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',hour:'2-digit',minute:'2-digit'});
  const kind = p.state==='moving'?'moving':p.state==='stationary'?'stationary':'unknown';
  const inside = (p.geofences||[]).filter(z=>z.status==='inside').map(z=>z.name).join(', ');
  const hasPlace = typeof p.latitude==='number'&&typeof p.longitude==='number';
  const events = route&&route.trip_id===shownTripId?route.violations.filter(v=>!isSessionEvent(v.type)).reverse().slice(0,5):[];

  return <aside className="nq-lt-panel" aria-label={en?`Vehicle ${p.plate}`:`المركبة ${p.plate}`}>
    <header className="nq-lt-panel-head">
      <div><strong dir="auto">{p.plate}</strong>{p.vehicle_class&&<span className={'nq-vclass nq-vclass-'+String(p.vehicle_class).toLowerCase()}>{p.vehicle_class}</span>}
        <span className={'nq-lt-pill is-'+kind}><i className={'nuqati-live-dot '+kind}/>{kind==='moving'?(en?'Moving':'متحركة'):kind==='stationary'?(en?'Stopped':'متوقفة'):p.state==='privacy'?(en?'Private':'خاص'):(en?'Offline':'غير متصلة')}</span></div>
      <button type="button" className="nq-lt-panel-close" aria-label={en?'Close':'إغلاق'} title={en?'Close':'إغلاق'} onClick={onClose}><X size={16}/></button>
    </header>
    <p className="nq-lt-panel-driver" dir="auto">{p.driver_name||(en?'No driver':'لا يوجد سائق')}{p.make_model&&<span> · {p.make_model}</span>}</p>

    <div className="nq-lt-panel-tabs" role="tablist">
      <button type="button" role="tab" aria-selected={mode==='live'} className={mode==='live'?'is-active':''} onClick={()=>setMode('live')}>{en?'Live':'مباشر'}</button>
      <button type="button" role="tab" aria-selected={mode==='history'} className={mode==='history'?'is-active':''} onClick={()=>{setMode('history');onFollow(false);}}>{en?'History':'السجل'}</button>
    </div>

    {mode==='history'&&<section className="nq-lt-panel-block nq-lt-hist">
      <label className="nq-lt-hist-date">{en?'Day':'اليوم'}<input type="date" value={histDate} max={riyadhDate(Date.now())} onChange={e=>setHistDate(e.target.value)}/></label>
      {histTrips===null&&<p className="nq-lt-panel-empty">…</p>}
      {histTrips&&histTrips.length===0&&<p className="nq-lt-panel-empty">{en?'No trips on this day.':'لا رحلات في هذا اليوم.'}</p>}
      {histTrips&&histTrips.length>0&&<ul className="nq-lt-trips nq-lt-trips-pick">{histTrips.map(t=><li key={t.id} className={histRoute?.trip_id===t.id?'is-active':''}>
        <button type="button" aria-pressed={histRoute?.trip_id===t.id} onClick={()=>openTrip(t.id)}><span>{clock(t.started_at)} – {t.ended_at?clock(t.ended_at):(en?'now':'الآن')}</span><span>{(t.distance_km||0).toFixed(1)} {en?'km':'كم'}</span>{t.event_count>0&&<b title={en?'Events':'أحداث'}>{t.event_count}</b>}</button></li>)}</ul>}
      {histLoading&&<p className="nq-lt-panel-empty">{en?'Loading the route…':'جار تحميل المسار…'}</p>}
      {histRoute&&!histLoading&&(duration>0&&spot?<div className="nq-lt-player">
        <div className="nq-lt-player-row">
          <button type="button" className="nq-lt-play" aria-label={playing?(en?'Pause':'إيقاف مؤقت'):(en?'Play':'تشغيل')} onClick={()=>{if(!playing&&elapsed>=duration)setElapsed(0);setPlaying(v=>!v);}}>{playing?'❚❚':'▶'}</button>
          <input type="range" min={0} max={duration} step={1000} value={elapsed} aria-label={en?'Position in the trip':'الموضع في الرحلة'} onChange={e=>{setElapsed(Number(e.target.value));}}/>
          <select aria-label={en?'Replay speed':'سرعة الإعادة'} value={rate} onChange={e=>setRate(Number(e.target.value))}>{[10,30,60,120].map(x=><option key={x} value={x}>{x}×</option>)}</select>
        </div>
        <div className="nq-lt-player-read"><time>{new Date(spot.ms).toLocaleTimeString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',hour:'2-digit',minute:'2-digit',second:'2-digit'})}</time><b>{spot.speed_kmh==null?'—':`${Math.round(spot.speed_kmh)} ${en?'km/h':'كم/س'}`}</b></div>
      </div>:<p className="nq-lt-panel-empty">{en?'This trip has no route to replay.':'لا يوجد مسار لإعادة عرض هذه الرحلة.'}</p>)}
      {histRoute&&histRoute.violations.length>0&&<ul className="nq-lt-events">{histRoute.violations.filter(v=>!isSessionEvent(v.type)).slice(0,8).map(v=><li key={v.id}><EventMark type={v.type} size={16} lang={lang}/><span>{eventLabel(v.type,lang)}</span><span>{eventValueText(v.type,v.value,lang)}</span><time>{clock(v.recorded_at)}</time></li>)}</ul>}
      <button type="button" className="nq-lt-hist-more" onClick={onHistory}>{en?'Open Historical Tracking':'فتح التتبع التاريخي'}</button>
    </section>}

    {mode==='live'&&<>
    <div className="nq-lt-panel-facts">
      <div><Gauge size={14}/><span>{en?'Speed':'السرعة'}</span><b>{kind==='unknown'||p.speed_kmh==null?'—':`${Math.round(Number(p.speed_kmh))} ${en?'km/h':'كم/س'}`}</b></div>
      <div><Clock3 size={14}/><span>{en?'Position age':'عمر الموقع'}</span><b>{p.state==='privacy'?'—':ageText(p.age_seconds,lang)}</b></div>
      {(p.source==='tracker'||p.source==='dashcam')&&<div className="is-wide"><Gauge size={14}/><span>{en?'Source':'المصدر'}</span><b>{p.source==='dashcam'?(en?'Vehicle dashcam':'كاميرا المركبة'):(en?'Vehicle tracker':'جهاز تتبع المركبة')}{p.ignition===true?(en?' · ignition on':' · المحرك يعمل'):p.ignition===false?(en?' · ignition off':' · المحرك مطفأ'):''}</b></div>}
      <div className="is-wide"><MapPin size={14}/><span>{en?'Place':'المكان'}</span><b dir="auto">{inside||(hasPlace?(en?'Outside geofences':'خارج المناطق'):'—')}</b>
        {hasPlace&&<a href={`https://www.google.com/maps?q=${p.latitude},${p.longitude}`} target="_blank" rel="noopener noreferrer">{en?'Open in Google Maps':'فتح في خرائط Google'}</a>}</div>
    </div>

    <div className="nq-lt-panel-actions">
      <button type="button" className={follow?'is-on':''} aria-pressed={follow} disabled={!hasPlace} onClick={()=>onFollow(!follow)}>{en?'Follow':'تتبّع'}</button>
      <button type="button" className={trailOn?'is-on':''} aria-pressed={trailOn} onClick={()=>onTrailOn(!trailOn)}>{en?'Trail':'المسار'}</button>
      {canMessage&&<button type="button" onClick={onMessage}>{en?'Message':'رسالة'}</button>}
      {canShare&&call&&<button type="button" onClick={()=>setSharing(true)}>{en?'Share location':'مشاركة الموقع'}</button>}
      {canAsk&&<button type="button" className="nq-lt-panel-ask" title={en?'Request position':'طلب الموقع'} aria-label={en?'Request position':'طلب الموقع'} onClick={onAsk}><RefreshCw size={13}/></button>}
    </div>
    {sharing&&call&&<LocationShareDialog lang={lang} vehicleId={p.vehicle_id} plate={p.plate} tripActive={p.trip_active} call={call} onClose={()=>setSharing(false)}/>}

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
      <ul className="nq-lt-events">{events.map(v=><li key={v.id}><EventMark type={v.type} size={16} lang={lang}/><span>{eventLabel(v.type,lang)}</span><span>{eventValueText(v.type,v.value,lang)}</span><time>{clock(v.recorded_at)}</time></li>)}</ul>
    </section>}
    </>}
  </aside>;
}
