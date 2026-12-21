// Video Gallery (21 December 2026): the dashcam's videos, under the vehicle the camera is linked to. Event clips arrive from the
// camera by themselves; "Ask the camera for a time" asks it for any moment, and the video appears here when the camera has sent it.
// Road and cabin of the same moment are one card. A video is fetched with the person's token and played from memory, never by a
// public link, and is deleted 15 days after it arrived. Wording and arithmetic: videoUi.ts. Server: features/vehicle_videos.py.
import { useEffect, useMemo, useRef, useState } from 'react';
import { CalendarClock, Download, Play, Search, Trash2, Video as VideoIcon, X } from 'lucide-react';
import { riyadhDate } from './liveTrackingUi';
import { CAMERAS, KEEP_DAYS, REQUEST_LENGTHS, cameraLabel, counts, dayRange, deletedIn, grouped, lengthText, requestProblem, sizeText, videoState, videoTitle,
  type Camera, type CameraList, type Lang, type Video } from './videoUi';
import './video.css';

type Request = (path:string, options?:RequestInit)=>Promise<any>;
type Props = {lang:Lang;companyId:string;api:string;token:string;request:Request;canManage:boolean;initialVehicleId?:string;onOpenLive?:(vehicleId:number)=>void;onOpenVehicles?:()=>void};
type Playing = {id:number;url:string}|{id:number;loading:true}|{id:number;error:string};

export default function VideoGallery({lang,companyId,api,token,request,canManage,initialVehicleId='',onOpenLive,onOpenVehicles}:Props){
  const en = lang==='en';
  const t = (english:string,arabic:string)=>en?english:arabic;
  const call = useRef(request); call.current = request;
  const [setup,setSetup] = useState<CameraList|null>(null);
  const [vehicleId,setVehicleId] = useState(initialVehicleId);
  const [from,setFrom] = useState(()=>riyadhDate(Date.now()-6*86400000));
  const [to,setTo] = useState(()=>riyadhDate(Date.now()));
  const [camera,setCamera] = useState<''|Camera>('');
  const [kind,setKind] = useState<''|'event'|'requested'>('');
  const [videos,setVideos] = useState<Video[]|null>(null);
  const [truncated,setTruncated] = useState(false);
  const [loading,setLoading] = useState(false);
  const [error,setError] = useState('');
  const [note,setNote] = useState('');
  const [playing,setPlaying] = useState<Record<number,Playing>>({});
  const [asking,setAsking] = useState(false);
  const [ask,setAsk] = useState({vehicleId:'',day:riyadhDate(Date.now()),time:'',seconds:60,cameras:['road'] as string[]});
  const [sending,setSending] = useState(false);
  const urls = useRef<string[]>([]);
  useEffect(()=>()=>{urls.current.forEach(url=>URL.revokeObjectURL(url));},[]);

  const companyQuery = companyId?`company_id=${companyId}`:'';
  useEffect(()=>{let alive=true;setSetup(null);
    call.current(`/api/v1/fleet/videos/cameras${companyQuery?`?${companyQuery}`:''}`).then(r=>{if(alive)setSetup(r as CameraList);}).catch(e=>{if(alive)setError(String(e));});
    return ()=>{alive=false;};
  },[companyId]);

  const search = (quiet=false)=>{
    const range=dayRange(from,to);
    if(!range){setError(t('Choose a first and a last day, at most 92 days apart.','اختر اليوم الأول والأخير، بفارق لا يتجاوز ٩٢ يوماً.'));return;}
    if(!quiet){setLoading(true);setError('');}
    const q=new URLSearchParams({start_at:range.start,end_at:range.end,limit:'300'});
    if(companyId)q.set('company_id',companyId);
    if(vehicleId)q.set('vehicle_id',vehicleId);
    if(camera)q.set('camera',camera);
    if(kind)q.set('kind',kind);
    call.current(`/api/v1/fleet/videos?${q}`).then(r=>{setVideos((r.videos||[]) as Video[]);setTruncated(Boolean(r.truncated));})
      .catch(e=>{if(!quiet){setVideos([]);setError(String(e));}}).finally(()=>{if(!quiet)setLoading(false);});
  };
  useEffect(()=>{search();},[companyId,vehicleId,camera,kind]);
  // while a request waits for its camera, look again every 20 seconds
  const waiting = useMemo(()=>counts(videos||[]).waiting,[videos]);
  useEffect(()=>{if(!waiting)return;const timer=window.setInterval(()=>search(true),20000);return ()=>window.clearInterval(timer);},[waiting,from,to,vehicleId,camera,kind,companyId]);

  const vehicles = setup?.vehicles||[];
  const byId = useMemo(()=>new Map(vehicles.map(v=>[v.vehicle_id,v])),[setup]);
  const plate = (id:number)=>byId.get(id)?.plate_number||`#${id}`;
  const when = (iso:string)=>new Date(iso).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit'});
  const keepDays = setup?.keep_days??KEEP_DAYS;
  const sum = counts(videos||[]);
  const cards = useMemo(()=>grouped(videos||[]),[videos]);
  const now = Date.now();

  async function play(video:Video){
    setPlaying(p=>({...p,[video.id]:{id:video.id,loading:true}}));
    try{
      const reply=await fetch(`${api}/api/v1/fleet/videos/${video.id}/file`,{headers:{Authorization:`Bearer ${token}`},cache:'no-store'});
      if(!reply.ok)throw new Error((await reply.json().catch(()=>({}))).detail||`HTTP ${reply.status}`);
      const url=URL.createObjectURL(await reply.blob());urls.current.push(url);
      setPlaying(p=>({...p,[video.id]:{id:video.id,url}}));
    }catch(e){setPlaying(p=>({...p,[video.id]:{id:video.id,error:String(e instanceof Error?e.message:e)}}));}
  }
  function close(video:Video){setPlaying(p=>{const next={...p};const was=next[video.id];if(was&&'url' in was){URL.revokeObjectURL(was.url);urls.current=urls.current.filter(u=>u!==was.url);}delete next[video.id];return next;});}
  async function remove(video:Video){
    if(!window.confirm(t('Delete this video now? It cannot be brought back.','حذف هذا الفيديو الآن؟ لا يمكن استرجاعه.')))return;
    try{await call.current(`/api/v1/fleet/videos/${video.id}`,{method:'DELETE'});close(video);search(true);}catch(e){setError(String(e));}
  }
  function openAsk(){setAsk(a=>({...a,vehicleId:a.vehicleId||vehicleId||(vehicles[0]?String(vehicles[0].vehicle_id):'')}));setAsking(true);setNote('');setError('');}
  const askVehicle = byId.get(Number(ask.vehicleId));
  const askCameras = ask.cameras.filter(c=>askVehicle?.cameras.includes(c as Camera));
  async function send(){
    const limits={request_seconds:setup?.request_seconds??[10,180] as [number,number],request_back_days:setup?.request_back_days??30};
    const problem=requestProblem({...ask,cameras:askCameras},limits,Date.now(),lang);
    if(problem){setError(problem);return;}
    setSending(true);setError('');
    try{
      const r=await call.current('/api/v1/fleet/videos/requests',{method:'POST',body:JSON.stringify({vehicle_id:Number(ask.vehicleId),cameras:askCameras,
        start_at:new Date(Date.parse(`${ask.day}T${ask.time.length===5?ask.time+':00':ask.time}+03:00`)).toISOString(),seconds:ask.seconds})});
      setAsking(false);
      setNote(r.online?t('Sent to the camera. The video appears here when the camera has uploaded it.','أُرسل الطلب إلى الكاميرا. يظهر الفيديو هنا عند اكتمال رفعه.')
        :t('Saved. The camera is not connected now; it is asked as soon as it connects, for up to a day.','تم الحفظ. الكاميرا غير متصلة الآن؛ سيُرسل الطلب فور اتصالها، خلال يوم.'));
      search(true);
    }catch(e){setError(String(e instanceof Error?e.message:e));}finally{setSending(false);}
  }

  if(setup&&vehicles.length===0)return <section className="nq-vid" aria-label={t('Video Gallery','معرض الفيديو')}>
    <div className="nq-vid-empty"><VideoIcon size={28}/><strong>{t('No vehicle has a camera yet.','لا توجد مركبة بها كاميرا بعد.')}</strong>
      <span>{t('Link a dashcam to a vehicle in Vehicles > GPS hardware devices, with the cameras it has (road, cabin). Its videos then appear here, under that vehicle.',
        'اربط كاميرا بالمركبة من «السيارات» ← «أجهزة تتبع GPS» مع تحديد كاميراتها (الطريق، المقصورة). ستظهر فيديوهاتها هنا تحت تلك المركبة.')}</span>
      {onOpenVehicles&&<button type="button" className="nq-vid-button is-primary" onClick={onOpenVehicles}>{t('Open Vehicles','فتح السيارات')}</button>}</div>
  </section>;

  return <section className="nq-vid" aria-label={t('Video Gallery','معرض الفيديو')}>
    <div className="nq-vid-toolbar">
      <label>{t('Vehicle','المركبة')}<select value={vehicleId} onChange={e=>setVehicleId(e.target.value)}><option value="">{t('All vehicles with a camera','جميع المركبات التي بها كاميرا')}</option>
        {vehicles.map(v=><option key={v.vehicle_id} value={v.vehicle_id}>{v.plate_number}{v.make_model?` — ${v.make_model}`:''}</option>)}</select></label>
      <label>{t('From','من')}<input type="date" value={from} max={to} onChange={e=>setFrom(e.target.value)}/></label>
      <label>{t('To','إلى')}<input type="date" value={to} min={from} onChange={e=>setTo(e.target.value)}/></label>
      <label>{t('Camera','الكاميرا')}<select value={camera} onChange={e=>setCamera(e.target.value as ''|Camera)}><option value="">{t('Road and cabin','الطريق والمقصورة')}</option>
        {CAMERAS.map(c=><option key={c} value={c}>{cameraLabel(c,lang)}</option>)}</select></label>
      <label>{t('Show','عرض')}<select value={kind} onChange={e=>setKind(e.target.value as ''|'event'|'requested')}><option value="">{t('Everything','الكل')}</option>
        <option value="event">{t('Event clips','مقاطع الأحداث')}</option><option value="requested">{t('Asked by time','المطلوبة بالوقت')}</option></select></label>
      <div className="nq-vid-toolbar-actions"><button type="button" className="nq-vid-button" disabled={loading} onClick={()=>search()}><Search size={15}/>{loading?t('Searching…','جار البحث…'):t('Search','بحث')}</button>
        {canManage&&<button type="button" className="nq-vid-button is-primary" onClick={openAsk}><CalendarClock size={15}/>{t('Ask the camera for a time','اطلب وقتاً من الكاميرا')}</button>}</div>
    </div>

    {setup&&!setup.storage_ready&&<p className="nq-vid-notice is-warn" role="alert">{t('The video storage is not set up on the server yet, so videos cannot be kept. See the deployment note (NUQATI_VIDEO_DIR).',
      'لم يُجهَّز تخزين الفيديو على الخادم بعد، فلا يمكن حفظ الفيديوهات. راجع ملاحظة النشر (NUQATI_VIDEO_DIR).')}</p>}

    {asking&&<div className="nq-vid-ask" role="group" aria-label={t('Ask the camera for a time','اطلب وقتاً من الكاميرا')}>
      <header><strong>{t('Ask the camera for a time','اطلب وقتاً من الكاميرا')}</strong><button type="button" className="nq-vid-icon" onClick={()=>setAsking(false)} aria-label={t('Close','إغلاق')}><X size={16}/></button></header>
      <p>{t('The camera records everything on its memory card. Choose the moment you need; the camera uploads only that part, and it appears in the gallery.',
        'تسجّل الكاميرا كل شيء على بطاقة الذاكرة. اختر اللحظة المطلوبة؛ ترفع الكاميرا ذلك الجزء فقط ويظهر في المعرض.')}</p>
      <div className="nq-vid-ask-grid">
        <label>{t('Vehicle','المركبة')}<select value={ask.vehicleId} onChange={e=>setAsk(a=>({...a,vehicleId:e.target.value}))}><option value="">{t('Choose','اختر')}</option>
          {vehicles.map(v=><option key={v.vehicle_id} value={v.vehicle_id}>{v.plate_number}</option>)}</select></label>
        <label>{t('Day','اليوم')}<input type="date" value={ask.day} max={riyadhDate(Date.now())} onChange={e=>setAsk(a=>({...a,day:e.target.value}))}/></label>
        <label>{t('From · Saudi time','من · بتوقيت السعودية')}<input type="time" step={1} value={ask.time} onChange={e=>setAsk(a=>({...a,time:e.target.value}))}/></label>
        <label>{t('Length','المدة')}<select value={ask.seconds} onChange={e=>setAsk(a=>({...a,seconds:Number(e.target.value)}))}>
          {REQUEST_LENGTHS.map(s=><option key={s} value={s}>{lengthText(s,lang)}</option>)}</select></label>
        <fieldset><legend>{t('Cameras','الكاميرات')}</legend>{CAMERAS.map(c=>{const has=!askVehicle||askVehicle.cameras.includes(c);
          return <label key={c} className={has?'':'is-off'}><input type="checkbox" disabled={!has} checked={has&&ask.cameras.includes(c)}
            onChange={e=>setAsk(a=>({...a,cameras:e.target.checked?[...a.cameras.filter(x=>x!==c),c]:a.cameras.filter(x=>x!==c)}))}/>{cameraLabel(c,lang)}</label>;})}</fieldset>
      </div>
      {askVehicle&&!askVehicle.online&&<p className="nq-vid-notice">{t('This camera is not connected now. The request waits for it, for up to a day.','هذه الكاميرا غير متصلة الآن. ينتظر الطلب اتصالها، حتى يوم واحد.')}</p>}
      <div className="nq-vid-ask-actions"><button type="button" className="nq-vid-button is-primary" disabled={sending} onClick={send}>{sending?t('Sending…','جار الإرسال…'):t('Ask the camera','اطلب من الكاميرا')}</button>
        <button type="button" className="nq-vid-button" onClick={()=>setAsking(false)}>{t('Cancel','إلغاء')}</button></div>
    </div>}

    {error&&<p className="nq-vid-notice is-bad" role="alert">{error}</p>}
    {note&&<p className="nq-vid-notice is-ok" role="status">{note}</p>}

    {videos&&<p className="nq-vid-summary">{t(`${sum.ready} ready · ${sum.waiting} waiting for the camera · ${sum.failed} not sent`,`${sum.ready} جاهز · ${sum.waiting} بانتظار الكاميرا · ${sum.failed} لم يُرسل`)}
      {' · '}{t(`A video is deleted ${keepDays} days after it arrives.`,`يُحذف الفيديو بعد ${keepDays} يوماً من وصوله.`)}
      {truncated&&<> · {t('Only the newest 300 are shown: choose a shorter range.','تُعرض أحدث ٣٠٠ فقط: اختر نطاقاً أقصر.')}</>}</p>}

    {videos&&videos.length===0&&!loading&&<div className="nq-vid-empty"><VideoIcon size={28}/><strong>{t('No videos in this range.','لا فيديوهات في هذا النطاق.')}</strong>
      <span>{t('Event clips appear here when a camera sends them. For any other moment, ask the camera for a time.','تظهر مقاطع الأحداث هنا عند إرسالها من الكاميرا. لأي لحظة أخرى اطلب وقتاً من الكاميرا.')}</span></div>}

    <div className="nq-vid-grid">{cards.map(group=>{const first=group[0];const vehicle=byId.get(first.vehicle_id);
      return <article key={group.map(v=>v.id).join('-')} className={'nq-vid-card'+(first.kind==='event'?' is-event':'')}>
        <header><span className="nq-vid-plate">{plate(first.vehicle_id)}</span><strong>{videoTitle(first,lang)}</strong>
          {onOpenLive&&vehicle&&<button type="button" className="nq-vid-link" onClick={()=>onOpenLive(first.vehicle_id)}>{t('Live','مباشر')}</button>}</header>
        <p className="nq-vid-when">{when(first.started_at)} · {lengthText(first.seconds,lang)}{first.kind==='requested'&&first.requested_by_name?<> · <span dir="auto">{t('asked by','طلبه')} {first.requested_by_name}</span></>:null}</p>
        <div className={'nq-vid-tiles'+(group.length>1?' is-pair':'')}>{group.map(video=>{const state=videoState(video,Boolean(vehicle?.online),lang);const p=playing[video.id];
          return <div key={video.id} className={`nq-vid-tile is-${state.tone}`} data-camera={video.camera}>
            <div className="nq-vid-tile-head"><span>{cameraLabel(video.camera,lang)}</span><small>{state.playable?[sizeText(video.size_bytes),deletedIn(video.delete_after,now,lang)].filter(Boolean).join(' · '):state.text}</small></div>
            {p&&'url' in p?<video className="nq-vid-player" src={p.url} controls autoPlay playsInline/>
              :<div className="nq-vid-stage">{state.playable?<button type="button" className="nq-vid-play" disabled={Boolean(p&&'loading' in p)} onClick={()=>void play(video)}
                  aria-label={t(`Play the ${video.camera} camera video of ${plate(video.vehicle_id)}`,`تشغيل فيديو ${cameraLabel(video.camera,lang)} للمركبة ${plate(video.vehicle_id)}`)}>
                  <Play size={22}/>{p&&'loading' in p?t('Loading…','جار التحميل…'):t('Play','تشغيل')}</button>
                :<span className="nq-vid-wait">{state.text}</span>}
                {p&&'error' in p&&<small role="alert">{p.error}</small>}</div>}
            <div className="nq-vid-tile-actions">
              {p&&'url' in p&&<><a className="nq-vid-link" href={p.url} download={`nuqati-${plate(video.vehicle_id)}-${video.camera}-${video.started_at.slice(0,19).replaceAll(':','')}.mp4`}><Download size={13}/>{t('Download','تنزيل')}</a>
                <button type="button" className="nq-vid-link" onClick={()=>close(video)}><X size={13}/>{t('Close','إغلاق')}</button></>}
              {canManage&&<button type="button" className="nq-vid-link is-danger" onClick={()=>void remove(video)}><Trash2 size={13}/>{video.status==='ready'?t('Delete','حذف'):t('Remove','إزالة')}</button>}
            </div>
          </div>;})}</div>
      </article>;})}</div>
  </section>;
}
