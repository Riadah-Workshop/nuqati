// Live Video (21 December 2026): watch a vehicle's road or cabin camera now. The vehicles with a camera are listed on the side; the
// chosen vehicle shows a tile per camera. "Start" asks the camera to send; the picture plays as it arrives and ends by itself after
// a few minutes (it uses the camera's SIM data), when the page is closed, or on "Stop". While the driver has Privacy Mode on, live
// video is not shown. Nothing is recorded here: recordings are in the Video Gallery.
//
// The picture is a fragmented MP4 the server passes on as the camera service writes it (features/vehicle_videos.py, live_stream). It
// is fetched with the person's token and fed to the browser's own player (Media Source), so there is no public link and no plug-in.
import { useEffect, useMemo, useRef, useState } from 'react';
import { CircleStop, Images, Radio, Video as VideoIcon } from 'lucide-react';
import { cameraLabel, clock, liveEndText, liveMime, liveSeek, sourceText, type Camera, type CameraList, type CameraVehicle, type Lang, type LiveSession } from './videoUi';
import './video.css';

type Request = (path:string, options?:RequestInit)=>Promise<any>;
type Props = {lang:Lang;companyId:string;api:string;token:string;request:Request;initialVehicleId?:string;onOpenGallery?:(vehicleId:number)=>void;onOpenVehicles?:()=>void};

/** Feeds the growing stream to a <video>. Calls onProblem when the browser cannot play it or the stream breaks. */
function LivePlayer({api,token,session,label,onProblem}:{api:string;token:string;session:LiveSession;label:string;onProblem:(text:string)=>void}){
  const ref = useRef<HTMLVideoElement>(null);
  const problem = useRef(onProblem); problem.current = onProblem;
  useEffect(()=>{
    const video=ref.current;
    if(!video||!session.stream_path)return;
    const Source:typeof MediaSource|undefined=(window as any).ManagedMediaSource||(window as any).MediaSource;
    const mime=liveMime(session.codecs);
    if(!Source||!Source.isTypeSupported(mime)){problem.current('unsupported');return;}
    const stop=new AbortController();
    const media=new Source();
    const url=URL.createObjectURL(media);
    video.disableRemotePlayback=true;
    video.src=url;
    const pump=async()=>{
      const buffer=media.addSourceBuffer(mime);
      buffer.mode='segments';
      const settled=()=>new Promise<void>(done=>{if(!buffer.updating)done();else buffer.addEventListener('updateend',()=>done(),{once:true});});
      const reply=await fetch(`${api}${session.stream_path}`,{headers:{Authorization:`Bearer ${token}`},cache:'no-store',signal:stop.signal});
      if(!reply.ok||!reply.body)throw new Error(`HTTP ${reply.status}`);
      const reader=reply.body.getReader();
      for(;;){
        const {done,value}=await reader.read();
        if(done)break;
        await settled();
        buffer.appendBuffer(value);
        await settled();
        if(video.buffered.length){
          const start=video.buffered.start(0), end=video.buffered.end(video.buffered.length-1);
          const jump=liveSeek(video.currentTime,start,end);
          if(jump!==null)video.currentTime=jump;
          if(video.paused)void video.play().catch(()=>undefined);
          // keep half a minute behind the picture, not the whole viewing
          if(video.currentTime-start>40){buffer.remove(start,video.currentTime-20);await settled();}
        }
      }
    };
    media.addEventListener('sourceopen',()=>{pump().catch(e=>{if(!stop.signal.aborted)problem.current(String(e instanceof Error?e.message:e));});},{once:true});
    return ()=>{stop.abort();video.removeAttribute('src');video.load();URL.revokeObjectURL(url);};
  },[api,token,session.id,session.stream_path,session.codecs]);
  return <video ref={ref} className="nq-vid-player is-live" muted autoPlay playsInline controls aria-label={label}/>;
}

function CameraTile({camera,vehicle,lang,api,token,request,limit}:{camera:Camera;vehicle:CameraVehicle;lang:Lang;api:string;token:string;request:Request;limit:number}){
  const en = lang==='en';
  const t = (english:string,arabic:string)=>en?english:arabic;
  const call = useRef(request); call.current = request;
  const [session,setSession] = useState<LiveSession|null>(null);
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState('');
  const [waited,setWaited] = useState(0);
  const open = useRef<number|null>(null);
  const stopQuietly = (id:number)=>{void call.current(`/api/v1/fleet/live-video/sessions/${id}/stop`,{method:'POST'}).catch(()=>undefined);};
  // leaving the page or choosing another vehicle ends the viewing
  useEffect(()=>()=>{if(open.current!==null)stopQuietly(open.current);},[]);
  // while a session is open, ask about it every 3 seconds: that is also how the server knows the page is still watching
  const sessionId = session&&session.status!=='ended'?session.id:null;
  useEffect(()=>{
    if(sessionId===null)return;
    const timer=window.setInterval(()=>{
      setWaited(w=>w+3);
      call.current(`/api/v1/fleet/live-video/sessions/${sessionId}`).then(r=>{const next=r as LiveSession;setSession(next);
        if(next.status==='ended'){open.current=null;setMessage(liveEndText(next.end_reason,lang));}}).catch(()=>undefined);
    },3000);
    return ()=>window.clearInterval(timer);
  },[sessionId,lang]);
  async function start(){
    setBusy(true);setMessage('');setWaited(0);
    try{const r=await call.current('/api/v1/fleet/live-video/sessions',{method:'POST',body:JSON.stringify({vehicle_id:vehicle.vehicle_id,camera})}) as LiveSession;
      open.current=r.id;setSession(r);}
    catch(e){setMessage(String(e instanceof Error?e.message:e));}finally{setBusy(false);}
  }
  async function stop(){
    if(!session)return;
    const id=session.id;open.current=null;
    setSession({...session,status:'ended',end_reason:'stopped',stream_path:null});setMessage(liveEndText('stopped',lang));
    try{await call.current(`/api/v1/fleet/live-video/sessions/${id}/stop`,{method:'POST'});}catch{/* the server ends it by itself when nobody watches */}
  }
  const live = session?.status==='live';
  const calling = session?.status==='requested';
  const label = `${cameraLabel(camera,lang)} · ${vehicle.plate_number}`;
  return <div className={'nq-vid-live-tile'+(live?' is-live':'')} data-camera={camera}>
    <div className="nq-vid-tile-head"><span>{cameraLabel(camera,lang)}</span>
      {live&&<small className="nq-vid-live-badge"><i/> {t('LIVE','مباشر')} · {t('ends in','ينتهي بعد')} {clock(session!.seconds_left??limit)}</small>}</div>
    {live&&session?<LivePlayer api={api} token={token} session={session} label={label} onProblem={text=>{
        setMessage(text==='unsupported'?t('This browser cannot play the camera\u2019s video format. Try Chrome or Edge on a computer.','هذا المتصفح لا يشغّل صيغة فيديو الكاميرا. جرّب Chrome أو Edge على الحاسوب.')
          :t('The picture was interrupted. Start again.','انقطعت الصورة. ابدأ من جديد.'));void stop();}}/>
      :<div className="nq-vid-stage is-live-stage">
        {calling?<span className="nq-vid-wait" role="status"><Radio size={20}/>{t('Calling the camera…','جار الاتصال بالكاميرا…')} {clock(waited)}</span>
          :vehicle.privacy?<span className="nq-vid-wait">{t('The driver has Privacy Mode on. Live video is not shown.','السائق فعّل وضع الخصوصية. لا يُعرض البث المباشر.')}</span>
          :<button type="button" className="nq-vid-play" disabled={busy} onClick={()=>void start()} aria-label={t(`Start live video: ${label}`,`بدء البث المباشر: ${label}`)}>
            <Radio size={22}/>{busy?t('Starting…','جار البدء…'):session?t('Start again','ابدأ من جديد'):t('Start live video','ابدأ البث المباشر')}</button>}
      </div>}
    {message&&<p className="nq-vid-notice" role="status">{message}</p>}
    {(live||calling)&&<div className="nq-vid-tile-actions"><button type="button" className="nq-vid-link is-danger" onClick={()=>void stop()}><CircleStop size={13}/>{t('Stop','إيقاف')}</button></div>}
  </div>;
}

export default function LiveVideo({lang,companyId,api,token,request,initialVehicleId='',onOpenGallery,onOpenVehicles}:Props){
  const en = lang==='en';
  const t = (english:string,arabic:string)=>en?english:arabic;
  const call = useRef(request); call.current = request;
  const [setup,setSetup] = useState<CameraList|null>(null);
  const [chosen,setChosen] = useState(initialVehicleId);
  const [error,setError] = useState('');
  useEffect(()=>{let alive=true;
    const load=()=>call.current(`/api/v1/fleet/videos/cameras${companyId?`?company_id=${companyId}`:''}`).then(r=>{if(alive){setSetup(r as CameraList);setError('');}}).catch(e=>{if(alive)setError(String(e));});
    void load();
    const timer=window.setInterval(load,30000);      // who is connected changes: look again every 30 seconds
    return ()=>{alive=false;window.clearInterval(timer);};
  },[companyId]);
  const vehicles = setup?.vehicles||[];
  const vehicle = useMemo(()=>vehicles.find(v=>String(v.vehicle_id)===chosen)||null,[setup,chosen]);
  useEffect(()=>{if(setup&&!vehicle&&vehicles.length)setChosen(String((vehicles.find(v=>v.online)||vehicles[0]).vehicle_id));},[setup]);
  const seen = (iso:string|null)=>iso?new Date(iso).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):t('never','لم يتصل');
  const limit = setup?.live_max_seconds??300;

  if(setup&&vehicles.length===0)return <section className="nq-vid" aria-label={t('Live Video','البث المباشر')}>
    <div className="nq-vid-empty"><VideoIcon size={28}/><strong>{t('No vehicle has a camera yet.','لا توجد مركبة بها كاميرا بعد.')}</strong>
      <span>{t('Link a dashcam to a vehicle in Vehicles > GPS hardware devices, with the cameras it has (road, cabin). The vehicle then appears here.',
        'اربط كاميرا بالمركبة من «السيارات» ← «أجهزة تتبع GPS» مع تحديد كاميراتها (الطريق، المقصورة). ستظهر المركبة هنا.')}</span>
      {onOpenVehicles&&<button type="button" className="nq-vid-button is-primary" onClick={onOpenVehicles}>{t('Open Vehicles','فتح السيارات')}</button>}</div>
  </section>;

  return <section className="nq-vid nq-vid-live" aria-label={t('Live Video','البث المباشر')}>
    {error&&<p className="nq-vid-notice is-bad" role="alert">{error}</p>}
    {setup&&!setup.storage_ready&&<p className="nq-vid-notice is-warn" role="alert">{t('The video storage is not set up on the server yet, so live video cannot start. See the deployment note (NUQATI_VIDEO_DIR).',
      'لم يُجهَّز تخزين الفيديو على الخادم بعد، فلا يمكن بدء البث. راجع ملاحظة النشر (NUQATI_VIDEO_DIR).')}</p>}
    <div className="nq-vid-live-layout">
      <aside className="nq-vid-list" aria-label={t('Vehicles with a camera','المركبات التي بها كاميرا')}>
        {vehicles.map(v=><button key={v.vehicle_id} type="button" className={'nq-vid-row'+(String(v.vehicle_id)===chosen?' is-on':'')} aria-pressed={String(v.vehicle_id)===chosen} onClick={()=>setChosen(String(v.vehicle_id))}>
          <i className={v.online?'is-online':''} aria-hidden="true"/>
          <span><strong>{v.plate_number}</strong><small>{v.online?t('Connected','متصلة'):`${t('Last connected','آخر اتصال')}: ${seen(v.last_seen_at)}`}</small></span>
          <em>{v.cameras.length===2?t('Road + cabin','طريق + مقصورة'):cameraLabel(v.cameras[0],lang)}</em></button>)}
      </aside>
      {vehicle&&<div className="nq-vid-live-main" key={vehicle.vehicle_id}>
        <header><div><h3>{vehicle.plate_number}{vehicle.make_model?<small> · {vehicle.make_model}</small>:null}</h3>
          <p>{vehicle.vendor} {vehicle.model} · {vehicle.online?t('Connected','متصلة'):t('Not connected now','غير متصلة الآن')} · {sourceText(vehicle.record_source,lang)}</p></div>
          {onOpenGallery&&<button type="button" className="nq-vid-button" onClick={()=>onOpenGallery(vehicle.vehicle_id)}><Images size={15}/>{t('Video Gallery','معرض الفيديو')}</button>}</header>
        {!vehicle.online&&<p className="nq-vid-notice">{t('This camera is not connected now (the vehicle may be parked with the camera asleep). You can still try: the request is sent, and ends unanswered after a minute.',
          'هذه الكاميرا غير متصلة الآن (قد تكون المركبة متوقفة والكاميرا في وضع السكون). يمكنك المحاولة: يُرسل الطلب وينتهي دون رد بعد دقيقة.')}</p>}
        <div className={'nq-vid-live-tiles'+(vehicle.cameras.length>1?' is-pair':'')}>
          {vehicle.cameras.map(camera=><CameraTile key={camera} camera={camera} vehicle={vehicle} lang={lang} api={api} token={token} request={request} limit={limit}/>)}
        </div>
        <p className="nq-vid-foot">{t(`A viewing ends by itself after ${Math.round(limit/60)} minutes, to save the camera\u2019s SIM data, and every viewing is written to the security audit. Nothing is recorded from this page.`,
          `تنتهي المشاهدة تلقائياً بعد ${Math.round(limit/60)} دقائق لتوفير بيانات شريحة الكاميرا، وتُسجَّل كل مشاهدة في سجل الأمان. لا يُسجَّل شيء من هذه الصفحة.`)}</p>
      </div>}
    </div>
  </section>;
}
