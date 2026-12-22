// Historical Tracking on a map, in the layout of Live Tracking (December 2026). Three questions the trips table cannot answer:
//   Day        what did this vehicle do on this day? One line for the 24 hours (driving, idle, parked), its stops numbered on the map,
//              its speed as a chart; pointing at a time moves the marker to where the vehicle was.
//   Hotspots   where do violations gather in a period? Every event as the mark of its kind, and the places with the most.
//   Who was here   which vehicles were near a place in a time range? Click the map, choose a distance and a range.
// The map is the Live Tracking frame (LiveFleetMap), told what to draw.
import { inputEventLabel } from './trackerParamsUi';
import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { MapPin, Search } from 'lucide-react';
import LiveFleetMap, { type LiveReplayPoint, type LiveStop, type LiveTrail } from './LiveFleetMap';
import EventMark from './EventMark';
import { MARKS, MARK_GROUPS, countByGroup, isSessionEvent, markOf, speedingStretches, type MarkGroup } from './eventMarks';
import { eventLabel, eventValueText } from './tripDialogUi';
import { DAY_MS, dayPoints, daySegments, dayStops, durationText, hotspots, replayAt, riyadhDate, riyadhDateStart, speedSeries, tripRoutePath, type Route, type TripRow } from './liveTrackingUi';

type Lang = 'en'|'ar';
type VehicleOption = {id:number;plate_number:string;make_model?:string|null};
type MapEvent = {id:number;driver_id:number;type:string;latitude:number;longitude:number;recorded_at:string;value:number;layer:'active'|'passive';label:string;detail:string;vehicle_id?:number|null};
type Visit = {trip_id:number;vehicle_id:number;plate:string|null;driver_name:string|null;entered_at:string;left_at:string;points:number;max_speed_kmh:number|null;latitude:number;longitude:number};
type Mode = 'day'|'hotspots'|'who';
type Props = {lang:Lang;companyId:string;vehicles:VehicleOption[];load:(path:string)=>Promise<unknown>;initialVehicleId?:string;initialDate?:string;onOpenTrip?:(tripId:number)=>void};

const SEGMENT_COLOUR = {driving:'#22a565',idle:'#f0a63a',parked:'#3b4b5a'} as const;
const localInput = (ms:number)=>{const d=new Date(ms-new Date(ms).getTimezoneOffset()*60000);return d.toISOString().slice(0,16);};

export default function HistoryExplorer({lang,companyId,vehicles,load,initialVehicleId='',initialDate='',onOpenTrip}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [mode,setMode] = useState<Mode>('day');
  const [hidden,setHidden] = useState<MarkGroup[]>([]);
  const [focus,setFocus] = useState<{latitude:number;longitude:number;key:string}|null>(null);
  const [error,setError] = useState('');
  const clock = (ms:number|string,seconds=false)=>new Date(ms).toLocaleTimeString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',hour:'2-digit',minute:'2-digit',...(seconds?{second:'2-digit'}:{})});
  const dayText = (iso:string)=>new Date(iso).toLocaleDateString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',day:'2-digit',month:'short'});
  const worded = <T extends {type:string;value:number}>(e:T)=>({...e,label:eventLabel(e.type,lang),detail:eventValueText(e.type,e.value,lang)});
  const company = (q:URLSearchParams)=>{if(companyId)q.set('company_id',companyId);return q;};

  // ---------------- Day ----------------
  const [vehicleId,setVehicleId] = useState(initialVehicleId||(vehicles[0]?String(vehicles[0].id):''));
  const [date,setDate] = useState(()=>initialDate||riyadhDate(Date.now()));
  const [trips,setTrips] = useState<TripRow[]|null>(null);
  const [routes,setRoutes] = useState<Route[]>([]);
  const [dayLoading,setDayLoading] = useState(false);
  const [cursor,setCursor] = useState<number|null>(null);
  // The strip under the map shows the whole day, or only the hours the vehicle was used (from half an hour before its first trip).
  const [wholeDay,setWholeDay] = useState(false);
  useEffect(()=>{if(!vehicleId&&vehicles[0])setVehicleId(String(vehicles[0].id));},[vehicles,vehicleId]);
  useEffect(()=>{
    if(mode!=='day'||!vehicleId)return;
    const from=riyadhDateStart(date);
    if(!Number.isFinite(from))return;
    let alive=true;
    setDayLoading(true);setTrips(null);setRoutes([]);setCursor(null);setError('');
    const q=company(new URLSearchParams({start_at:new Date(from).toISOString(),end_at:new Date(from+DAY_MS-1000).toISOString(),vehicle_id:vehicleId,limit:'200'}));
    // the vehicle's own trips: its tracker's when it has one, its driver's phone trips when it has none
    loader.current(`/api/v1/fleet/vehicle-trips/search?${q}`).then(async result=>{
      const found=((result as {trips?:TripRow[]}).trips||[]).slice(0,40);
      // the day's routes, one after the other (a day has a handful of trips)
      const loaded:Route[]=[];
      for(const t of found){
        try{loaded.push(await loader.current(tripRoutePath(t)) as Route);}catch{/* a trip without a readable route is left out of the map */}
        if(!alive)return;
      }
      if(alive){setTrips(found);setRoutes(loaded);}
    }).catch(()=>{if(alive){setTrips([]);setError(en?'The day could not be loaded.':'تعذر تحميل اليوم.');}}).finally(()=>{if(alive)setDayLoading(false);});
    return ()=>{alive=false;};
  },[mode,vehicleId,date,companyId]);

  const dayStart = riyadhDateStart(date);
  const until = Math.min(dayStart+DAY_MS,Date.now());
  const day = useMemo(()=>{
    const points=dayPoints(routes);
    const segments=daySegments(routes,dayStart,until);
    const stops=dayStops(segments);
    const violations=routes.flatMap(r=>r.violations).filter(v=>!isSessionEvent(v.type)).sort((a,b)=>Date.parse(a.recorded_at)-Date.parse(b.recorded_at));
    const sum=(kind:string)=>Math.round(segments.filter(s=>s.kind===kind).reduce((n,s)=>n+(s.to-s.from),0)/60000);
    return {points,segments,stops,violations,driving:sum('driving'),idle:sum('idle'),
      stretches:routes.flatMap(r=>speedingStretches(r.points,r.violations)),
      top:points.reduce((m,p)=>Math.max(m,p.speed_kmh??0),0)};
  },[routes,dayStart,until]);
  const dayTrail:LiveTrail|null = useMemo(()=>day.points.length?{tripId:dayStart/1000+Number(vehicleId||0),points:day.points.map(p=>[p.latitude,p.longitude,p.speed_kmh] as [number,number,number|null]),
    events:day.violations.map(v=>({type:v.type,label:eventLabel(v.type,lang),detail:eventValueText(v.type,v.value,lang),latitude:v.latitude,longitude:v.longitude,recorded_at:v.recorded_at})),stretches:day.stretches}:null,[day,lang,dayStart,vehicleId]);
  const dayStopsOnMap:LiveStop[] = useMemo(()=>day.stops.map(s=>({n:s.n,latitude:s.latitude,longitude:s.longitude,parked:s.kind==='parked',
    label:`${s.n} · ${s.kind==='parked'?(en?'Parked':'متوقفة'):(en?'Idle':'خمول')} · ${clock(s.from)}–${clock(s.to)} · ${durationText(s.minutes,lang)}`})),[day.stops,lang]);
  const spot = cursor!==null&&day.points.length?replayAt(day.points,cursor-day.points[0].ms):null;
  const dayReplay:LiveReplayPoint = spot&&cursor!==null&&cursor>=day.points[0].ms&&cursor<=day.points[day.points.length-1].ms?{latitude:spot.latitude,longitude:spot.longitude,heading:spot.heading}:null;
  const totalKm = (trips||[]).reduce((n,t)=>n+Math.max(0,t.distance_km||0),0);
  const HOUR = 3600000;
  const used = day.points.length>1&&!wholeDay;
  const stripFrom = used?Math.max(dayStart,Math.floor((day.points[0].ms-HOUR/2)/HOUR)*HOUR):dayStart;
  const stripTo = used?Math.min(dayStart+DAY_MS,Math.ceil((day.points[day.points.length-1].ms+HOUR/2)/HOUR)*HOUR):dayStart+DAY_MS;
  const stripSpan = Math.max(HOUR,stripTo-stripFrom);
  const series = useMemo(()=>speedSeries(day.points,stripFrom,stripFrom+stripSpan,288),[day.points,stripFrom,stripSpan]);
  const pointAt = (e:ReactPointerEvent<HTMLDivElement>)=>{
    const box=e.currentTarget.getBoundingClientRect();
    const share=Math.min(1,Math.max(0,(e.clientX-box.left)/box.width));
    setCursor(stripFrom+(en?share:1-share)*stripSpan);
  };
  const inStrip = (ms:number)=>ms>=stripFrom&&ms<=stripFrom+stripSpan;
  const side = (ms:number)=>`${Math.min(100,Math.max(0,(ms-stripFrom)/stripSpan*100))}%`;
  const stripHours = Array.from({length:5},(_,i)=>clock(stripFrom+stripSpan*i/4));

  // ---------------- Hotspots ----------------
  const [spotFrom,setSpotFrom] = useState(()=>riyadhDate(Date.now()-6*DAY_MS));
  const [spotTo,setSpotTo] = useState(()=>riyadhDate(Date.now()));
  const [spotVehicle,setSpotVehicle] = useState('');
  const [spotEvents,setSpotEvents] = useState<MapEvent[]|null>(null);
  const [spotTruncated,setSpotTruncated] = useState(false);
  const [spotLoading,setSpotLoading] = useState(false);
  const loadSpots = ()=>{
    const from=riyadhDateStart(spotFrom), to=riyadhDateStart(spotTo)+DAY_MS-1000;
    if(!Number.isFinite(from)||!Number.isFinite(to)||to<=from){setError(en?'Choose a first and a last day.':'اختر اليوم الأول والأخير.');return;}
    if(to-from>92*DAY_MS){setError(en?'At most 92 days.':'٩٢ يوماً على الأكثر.');return;}
    setSpotLoading(true);setError('');
    const q=company(new URLSearchParams({start_at:new Date(from).toISOString(),end_at:new Date(to).toISOString()}));
    if(spotVehicle)q.set('vehicle_id',spotVehicle);
    loader.current(`/api/v1/fleet/events-map?${q}`).then(result=>{
      const r=result as {events?:Omit<MapEvent,'layer'|'label'|'detail'>[];truncated?:boolean};
      setSpotEvents((r.events||[]).map(e=>({...worded(e),layer:'active' as const})));setSpotTruncated(Boolean(r.truncated));
    }).catch(()=>{setSpotEvents([]);setError(en?'The events could not be loaded.':'تعذر تحميل الأحداث.');}).finally(()=>setSpotLoading(false));
  };
  useEffect(()=>{if(mode==='hotspots'&&spotEvents===null&&!spotLoading)loadSpots();},[mode]);
  useEffect(()=>{setSpotEvents(null);},[companyId]);
  const spotShown = useMemo(()=>(spotEvents||[]).filter(e=>!hidden.includes(markOf(e.type).group)),[spotEvents,hidden]);
  const places = useMemo(()=>hotspots(spotShown,t=>markOf(t).group),[spotShown]);

  // ---------------- Who was here ----------------
  const [pin,setPin] = useState<[number,number]|null>(null);
  const [radius,setRadius] = useState(250);
  const [whoFrom,setWhoFrom] = useState(()=>localInput(riyadhDateStart(riyadhDate(Date.now()))));
  const [whoTo,setWhoTo] = useState(()=>localInput(Date.now()));
  const [visits,setVisits] = useState<Visit[]|null>(null);
  const [whoLoading,setWhoLoading] = useState(false);
  const [whoRoute,setWhoRoute] = useState<Route|null>(null);
  const [whoAt,setWhoAt] = useState<number|null>(null);
  const searchWho = ()=>{
    const from=new Date(whoFrom).getTime(), to=new Date(whoTo).getTime();
    if(!pin){setError(en?'Click the map to choose the place.':'انقر على الخريطة لاختيار المكان.');return;}
    if(!Number.isFinite(from)||!Number.isFinite(to)||to<=from||to-from>7*DAY_MS){setError(en?'Choose a range of at most 7 days.':'اختر نطاقاً لا يتجاوز ٧ أيام.');return;}
    setWhoLoading(true);setError('');setWhoRoute(null);setWhoAt(null);
    const q=company(new URLSearchParams({latitude:String(pin[0]),longitude:String(pin[1]),radius_m:String(radius),start_at:new Date(from).toISOString(),end_at:new Date(to).toISOString()}));
    loader.current(`/api/v1/fleet/passed-through?${q}`).then(result=>setVisits((result as {visits?:Visit[]}).visits||[]))
      .catch(()=>{setVisits([]);setError(en?'The search could not be done.':'تعذر تنفيذ البحث.');}).finally(()=>setWhoLoading(false));
  };
  const showVisit = (v:Visit)=>{
    setWhoAt(Date.parse(v.entered_at));
    if(whoRoute?.trip_id===v.trip_id)return;
    loader.current(`/api/v1/fleet/trips/${v.trip_id}/route`).then(result=>setWhoRoute(result as Route)).catch(()=>setWhoRoute(null));
  };
  const whoPoints = useMemo(()=>whoRoute?dayPoints([whoRoute],1500):[],[whoRoute]);
  const whoTrail:LiveTrail|null = useMemo(()=>whoRoute&&whoPoints.length?{tripId:whoRoute.trip_id,points:whoPoints.map(p=>[p.latitude,p.longitude,p.speed_kmh] as [number,number,number|null]),
    events:whoRoute.violations.map(v=>({type:v.type,label:eventLabel(v.type,lang),detail:eventValueText(v.type,v.value,lang),latitude:v.latitude,longitude:v.longitude,recorded_at:v.recorded_at})),
    stretches:speedingStretches(whoRoute.points,whoRoute.violations)}:null,[whoRoute,whoPoints,lang]);
  const whoSpot = whoAt!==null&&whoPoints.length?replayAt(whoPoints,whoAt-whoPoints[0].ms):null;

  // ---------------- what the map shows ----------------
  const trail = mode==='day'?dayTrail:mode==='who'?whoTrail:null;
  const mapEvents = mode==='hotspots'?(spotEvents||[]):[];
  const replay:LiveReplayPoint = mode==='day'?dayReplay:mode==='who'&&whoSpot?{latitude:whoSpot.latitude,longitude:whoSpot.longitude,heading:whoSpot.heading}:null;
  const counts = countByGroup(mode==='hotspots'?(spotEvents||[]).map(e=>e.type):trail?trail.events.map(e=>e.type):[]);
  const fitKey = mode==='day'?`day|${vehicleId}|${date}|${routes.length}`:mode==='hotspots'?`spots|${spotEvents?.length??0}|${spotFrom}|${spotTo}`:`who|${pin?pin.join(','):''}|${radius}|${whoRoute?.trip_id??0}`;
  const tabs:[Mode,string][] = [['day',en?'Day':'اليوم'],['hotspots',en?'Hotspots':'النقاط الساخنة'],['who',en?'Who was here':'من مرّ هنا']];

  return <div className="nq-lt nq-hx" dir={en?'ltr':'rtl'}>
    <div className="nq-lt-stage">
      <aside className="nq-lt-list nq-hx-side">
        <div className="nq-lt-listviews" role="tablist">{tabs.map(([id,text])=><button key={id} type="button" role="tab" aria-selected={mode===id} className={mode===id?'is-active':''} onClick={()=>{setMode(id);setError('');setFocus(null);}}>{text}</button>)}</div>
        {error&&<div className="nq-lt-feedback" role="alert">{error}</div>}

        {mode==='day'&&<>
          <div className="nq-hx-fields">
            <label>{en?'Vehicle':'المركبة'}<select value={vehicleId} onChange={e=>setVehicleId(e.target.value)}>{vehicles.map(v=><option key={v.id} value={v.id}>{v.plate_number}{v.make_model?` — ${v.make_model}`:''}</option>)}</select></label>
            <label>{en?'Day':'اليوم'}<input type="date" value={date} max={riyadhDate(Date.now())} onChange={e=>setDate(e.target.value)}/></label>
          </div>
          {dayLoading&&<p className="nq-lt-panel-empty">{en?'Loading the day…':'جار تحميل اليوم…'}</p>}
          {!dayLoading&&trips&&trips.length===0&&<div className="nq-lt-none"><strong>{en?'No trips on this day':'لا رحلات في هذا اليوم'}</strong></div>}
          {!dayLoading&&trips&&trips.length>0&&<>
            <div className="nq-hx-tiles">
              <div><b>{trips.length}</b><span>{en?'Trips':'رحلات'}</span></div>
              <div><b>{totalKm.toFixed(1)}</b><span>{en?'km':'كم'}</span></div>
              <div><b>{durationText(day.driving,lang)}</b><span>{en?'Driving':'قيادة'}</span></div>
              <div><b>{durationText(day.idle,lang)}</b><span>{en?'Idle':'خمول'}</span></div>
              <div><b>{day.stops.length}</b><span>{en?'Stops':'توقفات'}</span></div>
              <div><b>{day.violations.length}</b><span>{en?'Events':'أحداث'}</span></div>
            </div>
            <div className="nq-lt-rows">
              <h4 className="nq-hx-head">{en?'Stops':'التوقفات'}</h4>
              {day.stops.map(s=><button key={s.n} type="button" className="nq-lt-feed-row" onClick={()=>{setFocus({latitude:s.latitude,longitude:s.longitude,key:`s${s.n}:${Date.now()}`});setCursor(s.from);}}>
                <span className={'nq-hx-stop '+s.kind}>{s.n}</span><span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong>{s.kind==='parked'?(en?'Parked':'متوقفة'):(en?'Idle':'خمول')}</strong><span className="nq-lt-speed"><b>{durationText(s.minutes,lang)}</b></span></span>
                <span className="nq-lt-row-line nq-lt-row-sub"><span>{clock(s.from)} – {clock(s.to)}</span></span></span></button>)}
              {day.stops.length===0&&<p className="nq-lt-panel-empty">{en?'No stop of 3 minutes or more.':'لا توقف لثلاث دقائق أو أكثر.'}</p>}
              <h4 className="nq-hx-head">{en?'Events':'الأحداث'}</h4>
              {day.violations.map(v=><button key={v.id} type="button" className="nq-lt-feed-row" onClick={()=>{setFocus({latitude:v.latitude,longitude:v.longitude,key:`e${v.id}:${Date.now()}`});setCursor(Date.parse(v.recorded_at));}}>
                <EventMark type={v.type} size={20} lang={lang}/><span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong>{eventLabel(v.type,lang)}</strong><span className="nq-lt-speed">{eventValueText(v.type,v.value,lang)}</span></span>
                <span className="nq-lt-row-line nq-lt-row-sub"><span>{clock(v.recorded_at,true)}</span></span></span></button>)}
              {day.violations.length===0&&<p className="nq-lt-panel-empty">{en?'No events.':'لا أحداث.'}</p>}
              <h4 className="nq-hx-head">{en?'Trips':'الرحلات'}</h4>
              {trips.map(t=><button key={t.id} type="button" className="nq-lt-feed-row" onClick={()=>{setCursor(Date.parse(t.started_at));if(t.source!=='tracker'&&t.source!=='dashcam')onOpenTrip?.(t.id);}}>
                <span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong>{clock(t.started_at)} – {t.ended_at?clock(t.ended_at):(en?'now':'الآن')}{t.source==='tracker'?(en?' · tracker':' · جهاز التتبع'):t.source==='dashcam'?(en?' · dashcam':' · الكاميرا'):''}</strong><span className="nq-lt-speed">{(t.distance_km||0).toFixed(1)} {en?'km':'كم'}{t.event_count>0?` · ${t.event_count}`:''}</span></span></span></button>)}
              {routes.some(r=>(r.input_events||[]).length>0)&&<>
                <h4 className="nq-hx-head">{en?'Tracker inputs':'مداخل جهاز التتبع'}</h4>
                {routes.flatMap(r=>r.input_events||[]).sort((a,b)=>Date.parse(a.recorded_at)-Date.parse(b.recorded_at)).map((e,n)=>
                  <button key={`${e.recorded_at}|${e.kind}|${e.number}|${n}`} type="button" className="nq-lt-feed-row" onClick={()=>setCursor(Date.parse(e.recorded_at))}>
                    <span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong>{clock(e.recorded_at)}</strong><span className="nq-lt-speed">{inputEventLabel(e,lang)}</span></span></span></button>)}
              </>}
            </div>
          </>}
        </>}

        {mode==='hotspots'&&<>
          <div className="nq-hx-fields">
            <label>{en?'From':'من'}<input type="date" value={spotFrom} max={spotTo} onChange={e=>setSpotFrom(e.target.value)}/></label>
            <label>{en?'To':'إلى'}<input type="date" value={spotTo} max={riyadhDate(Date.now())} onChange={e=>setSpotTo(e.target.value)}/></label>
            <label className="is-wide">{en?'Vehicle':'المركبة'}<select value={spotVehicle} onChange={e=>setSpotVehicle(e.target.value)}><option value="">{en?'All vehicles':'جميع المركبات'}</option>{vehicles.map(v=><option key={v.id} value={v.id}>{v.plate_number}</option>)}</select></label>
            <button type="button" className="primary is-wide" disabled={spotLoading} onClick={loadSpots}><Search size={14}/>{spotLoading?(en?'Loading…':'جار التحميل…'):(en?'Show violations':'عرض المخالفات')}</button>
          </div>
          {spotEvents&&<p className="nq-lt-panel-empty">{en?`${spotShown.length} events on the map`:`${spotShown.length} حدث على الخريطة`}{spotTruncated&&(en?' (the newest 5,000; shorten the period for all)':' (أحدث ٥٠٠٠؛ قصّر الفترة لعرض الكل)')}</p>}
          <div className="nq-lt-rows">
            {places.length>0&&<h4 className="nq-hx-head">{en?'Places with the most':'الأماكن الأكثر مخالفات'}</h4>}
            {places.map((place,i)=><button key={`${place.latitude},${place.longitude}`} type="button" className="nq-lt-feed-row" onClick={()=>setFocus({latitude:place.latitude,longitude:place.longitude,key:`h${i}:${Date.now()}`})}>
              <span className="nq-hx-stop parked">{i+1}</span><span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong>{en?`${place.count} events`:`${place.count} حدث`}</strong></span>
              <span className="nq-lt-row-line nq-hx-mix">{MARK_GROUPS.filter(g=>place.kinds[g]).map(g=><span key={g}><EventMark group={g} size={15} lang={lang}/>{place.kinds[g]}</span>)}</span></span></button>)}
            {spotEvents&&spotEvents.length===0&&!spotLoading&&<div className="nq-lt-none"><strong>{en?'No violations in this period':'لا مخالفات في هذه الفترة'}</strong></div>}
          </div>
        </>}

        {mode==='who'&&<>
          <p className="nq-hx-hint"><MapPin size={13}/>{pin?(en?'Place chosen. Click the map again to move it.':'تم اختيار المكان. انقر على الخريطة لتغييره.'):(en?'Click the map to choose the place.':'انقر على الخريطة لاختيار المكان.')}</p>
          <div className="nq-hx-fields">
            <label className="is-wide">{en?'Within':'ضمن مسافة'}<select value={radius} onChange={e=>setRadius(Number(e.target.value))}>{[100,250,500,1000,2000].map(m=><option key={m} value={m}>{m<1000?`${m} ${en?'m':'م'}`:`${m/1000} ${en?'km':'كم'}`}</option>)}</select></label>
            <label className="is-wide">{en?'From (your local time)':'من (توقيت جهازك)'}<input type="datetime-local" value={whoFrom} onChange={e=>setWhoFrom(e.target.value)}/></label>
            <label className="is-wide">{en?'To (your local time)':'إلى (توقيت جهازك)'}<input type="datetime-local" value={whoTo} onChange={e=>setWhoTo(e.target.value)}/></label>
            <button type="button" className="primary is-wide" disabled={whoLoading||!pin} onClick={searchWho}><Search size={14}/>{whoLoading?(en?'Searching…':'جار البحث…'):(en?'Who was here?':'من مرّ هنا؟')}</button>
          </div>
          <div className="nq-lt-rows">
            {visits&&visits.length===0&&<div className="nq-lt-none"><strong>{en?'No vehicle was there in this range':'لم تمر أي مركبة في هذا النطاق'}</strong></div>}
            {(visits||[]).map(v=><button key={`${v.trip_id}:${v.entered_at}`} type="button" className={'nq-lt-feed-row '+(whoRoute?.trip_id===v.trip_id&&whoAt===Date.parse(v.entered_at)?'is-chosen':'')} onClick={()=>showVisit(v)}>
              <span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong dir="auto">{v.plate||'—'}</strong><span className="nq-lt-speed">{v.max_speed_kmh==null?'—':<><b>{Math.round(v.max_speed_kmh)}</b> {en?'km/h':'كم/س'}</>}</span></span>
              <span className="nq-lt-row-line nq-lt-row-sub"><span dir="auto">{v.driver_name||'—'}</span><span className="nq-lt-age">{dayText(v.entered_at)} {clock(v.entered_at)} – {clock(v.left_at)}</span></span></span></button>)}
          </div>
        </>}
      </aside>

      <div className="nq-hx-main">
        <div className="nq-lt-map">
          <LiveFleetMap lang={lang} positions={[]} zones={[]} events={mapEvents} showActive showZones={false} trail={trail} replay={replay} stops={mode==='day'?dayStopsOnMap:[]} hiddenMarks={hidden} focus={focus} fitKey={fitKey}
            picking={mode==='who'} pin={mode==='who'?pin:null} area={mode==='who'&&pin?{latitude:pin[0],longitude:pin[1],radius_m:radius}:null} onPoint={(latitude,longitude)=>{setPin([latitude,longitude]);setVisits(null);setWhoRoute(null);setWhoAt(null);}}/>
          {MARK_GROUPS.some(g=>counts[g]>0)&&<div className="nq-lt-marks" role="group" aria-label={en?'Violations on the map: click a kind to hide or show it':'المخالفات على الخريطة: انقر على نوع لإخفائه أو إظهاره'}>
            {MARK_GROUPS.filter(g=>counts[g]>0).map(g=>{const off=hidden.includes(g);
              return <button key={g} type="button" className={off?'is-off':''} aria-pressed={!off} onClick={()=>setHidden(v=>off?v.filter(x=>x!==g):[...v,g])}><EventMark group={g} size={18} lang={lang}/><span>{MARKS[g][lang]}</span><b>{counts[g]}</b></button>;})}
          </div>}
        </div>

        {mode==='day'&&<div className="nq-hx-strip">
          <div className="nq-hx-strip-head"><strong>{cursor!==null?clock(cursor,true):(en?'Point at a time':'أشر إلى وقت')}</strong>
            {spot&&dayReplay&&<span>{spot.speed_kmh==null?'—':`${Math.round(spot.speed_kmh)} ${en?'km/h':'كم/س'}`}</span>}
            <span className="nq-hx-key"><i style={{background:SEGMENT_COLOUR.driving}}/>{en?'Driving':'قيادة'}<i style={{background:SEGMENT_COLOUR.idle}}/>{en?'Idle':'خمول'}<i style={{background:SEGMENT_COLOUR.parked}}/>{en?'Parked':'متوقفة'}</span>
            <span className="nq-hx-top">{en?`Top ${Math.round(day.top)} km/h`:`الأعلى ${Math.round(day.top)} كم/س`}</span>
            <button type="button" className="nq-hx-zoom" aria-pressed={wholeDay} onClick={()=>setWholeDay(v=>!v)}>{wholeDay?(en?'Hours used':'ساعات الاستخدام'):(en?'24 hours':'٢٤ ساعة')}</button></div>
          <div className="nq-hx-track" onPointerMove={pointAt} onPointerDown={pointAt} role="slider" aria-label={en?'Time of day':'وقت اليوم'} aria-valuemin={0} aria-valuemax={24} aria-valuenow={cursor===null?0:Math.round((cursor-dayStart)/HOUR*10)/10} tabIndex={0}
            onKeyDown={e=>{const step=e.key==='ArrowRight'?(en?1:-1):e.key==='ArrowLeft'?(en?-1:1):0;if(step){e.preventDefault();setCursor(v=>Math.min(stripFrom+stripSpan,Math.max(stripFrom,(v??stripFrom)+step*60000)));}}}>
            <div className="nq-hx-marks">{day.violations.filter(v=>inStrip(Date.parse(v.recorded_at))).map(v=><span key={v.id} style={{insetInlineStart:side(Date.parse(v.recorded_at))}}><EventMark type={v.type} size={14} lang={lang}/></span>)}</div>
            <div className="nq-hx-bar">{day.segments.filter(s=>s.to>stripFrom&&s.from<stripFrom+stripSpan).map((s,i)=><i key={i} style={{insetInlineStart:side(s.from),width:`${Math.max(0.15,(Math.min(s.to,stripFrom+stripSpan)-Math.max(s.from,stripFrom))/stripSpan*100)}%`,background:SEGMENT_COLOUR[s.kind]}}/>)}</div>
            <svg className="nq-hx-chart" viewBox="0 0 288 60" preserveAspectRatio="none" aria-hidden="true" style={en?undefined:{transform:'scaleX(-1)'}}>
              {series.map((v,i)=>v===null?null:<rect key={i} x={i} width={1} y={60-Math.min(60,v/Math.max(60,day.top)*58)} height={Math.min(60,v/Math.max(60,day.top)*58)}/>)}
            </svg>
            {cursor!==null&&inStrip(cursor)&&<em style={{insetInlineStart:side(cursor)}}/>}
          </div>
          <div className="nq-lt-day-hours" aria-hidden="true">{stripHours.map((h,i)=><span key={i}>{h}</span>)}</div>
        </div>}
      </div>
    </div>
  </div>;
}
