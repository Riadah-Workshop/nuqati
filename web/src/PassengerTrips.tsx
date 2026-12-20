// Passenger trips (December 2026): the trips a driver made while riding in someone else's car. The driver marks them in the app
// ("Passenger"), or a manager marks a driving trip afterwards in Historical Tracking. They are kept with their route, but they are
// not the vehicle's and not the driver's driving: no odometer, no score, no reports. From here a manager can look at one on the map,
// turn it back into a driving trip (it then moves to Historical Tracking) or delete it.
import { useEffect, useMemo, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import LiveFleetMap, { type LiveTrail } from './LiveFleetMap';
import { DAY_MS, dayPoints, durationText, type Route } from './liveTrackingUi';

type Lang = 'en'|'ar';
type PassengerTrip = {id:number;driver_id:number;driver_name:string;vehicle_id:number;started_at:string;ended_at:string|null;status:string;distance_km:number|null;
  passenger_set_by:string|null;passenger_set_at:string|null;system_ended:boolean};
type Props = {lang:Lang;companyId:string;canConvert:boolean;canDelete:boolean;plateOf:(vehicleId:number)=>string;
  load:(path:string,options?:RequestInit)=>Promise<unknown>;onChanged?:()=>void};

export default function PassengerTrips({lang,companyId,canConvert,canDelete,plateOf,load,onChanged}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [days,setDays] = useState(7);
  const [trips,setTrips] = useState<PassengerTrip[]|null>(null);
  const [selected,setSelected] = useState<number|null>(null);
  const [route,setRoute] = useState<Route|null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const when = (iso:string)=>new Date(iso).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});
  const clock = (iso:string)=>new Date(iso).toLocaleTimeString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',hour:'2-digit',minute:'2-digit'});

  useEffect(()=>{
    let alive=true;
    setTrips(null);
    const now=Date.now();
    const q=new URLSearchParams({start_at:new Date(now-days*DAY_MS).toISOString(),end_at:new Date(now+60000).toISOString(),passenger:'true',limit:'1000'});
    if(companyId)q.set('company_id',companyId);
    loader.current(`/api/v1/fleet/trips/search?${q}`).then(result=>{if(alive)setTrips([...((result as {trips?:PassengerTrip[]}).trips||[])].reverse());})
      .catch(e=>{if(alive){setTrips([]);setMessage(String(e));}});
    return ()=>{alive=false;};
  },[days,companyId,reload]);

  const open = trips?.find(t=>t.id===selected)||null;
  useEffect(()=>{
    setRoute(null);
    if(selected===null)return;
    let alive=true;
    loader.current(`/api/v1/fleet/trips/${selected}/route`).then(result=>{if(alive)setRoute(result as Route);}).catch(()=>{/* the list still shows the trip */});
    return ()=>{alive=false;};
  },[selected]);
  // The route only: the events on it are someone else's driving.
  const trail:LiveTrail|null = useMemo(()=>{
    if(!route)return null;
    const points=dayPoints([route],1500);
    return points.length?{tripId:route.trip_id,points:points.map(p=>[p.latitude,p.longitude,p.speed_kmh] as [number,number,number|null]),events:[]}:null;
  },[route]);

  const makeDriving = async(trip:PassengerTrip)=>{
    if(!window.confirm(en?`Make trip #${trip.id} a driving trip of ${trip.driver_name}? It will count for the score and the vehicle, and move to Historical Tracking.`:`تحويل الرحلة #${trip.id} إلى رحلة قيادة للسائق ${trip.driver_name}؟ ستُحتسب في التقييم والمركبة وتنتقل إلى التتبع التاريخي.`))return;
    setBusy(true);setMessage('');
    try{
      await loader.current(`/api/v1/fleet/trips/${trip.id}/passenger`,{method:'POST',body:JSON.stringify({passenger:false})});
      setTrips(list=>list?list.filter(t=>t.id!==trip.id):list);setSelected(null);
      setMessage(en?`Trip #${trip.id} is now a driving trip. It is in Historical Tracking.`:`أصبحت الرحلة #${trip.id} رحلة قيادة وهي الآن في التتبع التاريخي.`);
      onChanged?.();
    }catch(e){setMessage(String(e));}finally{setBusy(false);}
  };
  const remove = async(trip:PassengerTrip)=>{
    const typed=window.prompt(en?`Permanently delete passenger trip #${trip.id} and its GPS points? Type the trip number to confirm.`:`حذف رحلة الراكب #${trip.id} نهائياً مع نقاط GPS؟ اكتب رقم الرحلة للتأكيد.`);
    if(typed!==String(trip.id))return;
    const reason=window.prompt(en?'Reason for deletion (minimum 8 characters):':'سبب الحذف (8 أحرف على الأقل):');
    if(!reason||reason.trim().length<8)return;
    setBusy(true);setMessage('');
    try{
      await loader.current(`/api/v1/fleet/trips/${trip.id}`,{method:'DELETE',body:JSON.stringify({confirm_trip_id:trip.id,reason:reason.trim()})});
      setTrips(list=>list?list.filter(t=>t.id!==trip.id):list);setSelected(null);
      setMessage(en?`Trip #${trip.id} was permanently deleted.`:`تم حذف الرحلة #${trip.id} نهائياً.`);
    }catch(e){setMessage(String(e));}finally{setBusy(false);}
  };
  const minutes = (t:PassengerTrip)=>Math.max(0,Math.round(((t.ended_at?Date.parse(t.ended_at):Date.now())-Date.parse(t.started_at))/60000));

  return <section className="panel nq-lt nq-pt" dir={en?'ltr':'rtl'}>
    <div className="nq-lt-top">
      <div className="nq-lt-views" role="group" aria-label={en?'Period':'الفترة'}>
        {[[1,en?'Today':'اليوم'],[7,en?'7 days':'٧ أيام'],[30,en?'30 days':'٣٠ يوماً'],[90,en?'90 days':'٩٠ يوماً']].map(([n,text])=>
          <button key={n} type="button" aria-pressed={days===n} className={days===n?'is-active':''} onClick={()=>{setDays(n as number);setSelected(null);}}>{text}</button>)}
      </div>
      <div className="nq-lt-fresh"><span className="nq-lt-pulse">{trips===null?'…':en?`${trips.length} passenger trips`:`${trips.length} رحلة راكب`}</span>
        <button type="button" className="nq-lt-wall" onClick={()=>setReload(n=>n+1)}>{en?'Refresh':'تحديث'}</button></div>
    </div>
    {message&&<div className="notice" role="status">{message}</div>}
    <div className="nq-lt-stage">
      <aside className="nq-lt-list" aria-label={en?'Passenger trips':'رحلات الراكب'}>
        <div className="nq-lt-rows">
          {(trips||[]).map(t=><button key={t.id} type="button" className={'nq-lt-feed-row '+(selected===t.id?'is-chosen':'')} aria-pressed={selected===t.id} onClick={()=>setSelected(selected===t.id?null:t.id)}>
            <span className="nq-pt-badge" aria-hidden="true">P</span>
            <span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong dir="auto">{t.driver_name}</strong><span className="nq-lt-speed"><b>{(t.distance_km||0).toFixed(1)}</b> {en?'km':'كم'}</span></span>
              <span className="nq-lt-row-line nq-lt-row-sub"><span>{when(t.started_at)} – {t.ended_at?clock(t.ended_at):(en?'now':'الآن')}</span><span className="nq-lt-age">{t.passenger_set_by==='manager'?(en?'by manager':'من المدير'):(en?'by driver':'من السائق')}</span></span></span>
          </button>)}
          {trips&&trips.length===0&&<div className="nq-lt-none"><strong>{en?'No passenger trips in this period':'لا رحلات راكب في هذه الفترة'}</strong><span>{en?'A driver marks one with the Passenger button in the app; a manager can mark a trip in Historical Tracking.':'يحددها السائق بزر «راكب» في التطبيق، ويمكن للمدير تحديد رحلة من التتبع التاريخي.'}</span></div>}
        </div>
      </aside>
      <div className="nq-lt-map">
        <LiveFleetMap lang={lang} positions={[]} zones={[]} events={[]} showZones={false} trail={trail} fitKey={`pt|${selected??0}|${trail?trail.points.length:0}`}/>
      </div>
      {open&&<aside className="nq-lt-panel" aria-label={en?`Passenger trip ${open.id}`:`رحلة راكب ${open.id}`}>
        <header className="nq-lt-panel-head"><div><strong>#{open.id}</strong><span className="nq-lt-pill nq-pt-pill">{en?'Passenger':'راكب'}</span>{open.status==='active'&&<span className="nq-lt-pill is-moving">{en?'Running':'جارية'}</span>}{open.system_ended&&<span className="nq-lt-pill">{en?'Ended by the system':'أنهاها النظام'}</span>}</div>
          <button type="button" className="nq-lt-panel-close" aria-label={en?'Close':'إغلاق'} onClick={()=>setSelected(null)}>×</button></header>
        <p className="nq-lt-panel-driver" dir="auto">{open.driver_name}</p>
        <div className="nq-lt-panel-facts">
          <div><span>{en?'Distance':'المسافة'}</span><b>{(open.distance_km||0).toFixed(1)} {en?'km':'كم'}</b></div>
          <div><span>{en?'Duration':'المدة'}</span><b>{durationText(minutes(open),lang)}</b></div>
          <div className="is-wide"><span>{en?'When':'الوقت'}</span><b>{when(open.started_at)} – {open.ended_at?clock(open.ended_at):(en?'now':'الآن')}</b></div>
          <div className="is-wide"><span>{en?'Marked':'حُددت'}</span><b>{open.passenger_set_by==='manager'?(en?'By a manager':'من مدير'):(en?'By the driver, in the app':'من السائق في التطبيق')}{open.passenger_set_at?` · ${when(open.passenger_set_at)}`:''}</b></div>
          <div className="is-wide"><span>{en?"Driver's own vehicle (not used on this trip)":'مركبة السائق (لم تُستخدم في هذه الرحلة)'}</span><b dir="auto">{plateOf(open.vehicle_id)||'—'}</b></div>
        </div>
        <p className="nq-lt-panel-empty">{en?'Not counted: odometer, score, violations, reports.':'لا تُحتسب: العداد، التقييم، المخالفات، التقارير.'}</p>
        <div className="nq-lt-panel-actions">
          {(canConvert||(canDelete&&open.status!=='active'))&&<RowMenu lang={lang} label={en?'Trip actions':'إجراءات الرحلة'} items={[
            ...(canConvert?[{id:'convert',label:en?'Make it a driving trip':'تحويل إلى رحلة قيادة',disabled:busy,onSelect:()=>void makeDriving(open)}]:[]),
            ...(canDelete&&open.status!=='active'?[{id:'delete',label:en?'Delete':'حذف',danger:true,disabled:busy,onSelect:()=>void remove(open)}]:[])]}/>}
        </div>
      </aside>}
    </div>
  </section>;
}
