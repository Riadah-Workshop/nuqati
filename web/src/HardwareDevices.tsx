import { useEffect, useState } from 'react';

import RowMenu from './RowMenu';
import TrackerParameters from './TrackerParameters';
type Vehicle={id:number;company_id:number;plate_number:string};
type Device={id:number;vehicle_id:number;kind?:'tracker'|'dashcam';cameras?:string[];vendor:string;model:string;imei:string;enabled:boolean;last_seen_at:string|null;trip_count?:number;ignition_seen?:boolean};
const API=import.meta.env.VITE_API_BASE_URL ?? '';
// The dashcam families with their own SIM and GPS (backend/app/hardware.py DASHCAM_VENDORS); 'jt808' is any other camera that speaks JT/T 808 and 1078.
// The makes of tracker the server reads, the model offered first for each, and the port the tracker must be pointed at
// (backend/app/hardware.py TRACKER_VENDORS and TRACKER_PORTS).
const TRACKER_BRANDS:[string,string,string,number][]=[['teltonika','Teltonika','FMC920',5027],['ruptela','Ruptela','Eco5',5028],['meitrack','Meitrack','T711L',5029]];
const DASHCAM_BRANDS:[string,string][]=[['jimi','Jimi IoT'],['howen','Howen'],['streamax','Streamax'],['jt808','Other (JT/T 808 and 1078)']];
const DASHCAM_MODELS:Record<string,string>={jimi:'JC400P',howen:'Hero-ME40',streamax:'AD Plus 2.0',jt808:''};
export default function HardwareDevices({vehicles,token,lang,canManage=true}:{vehicles:Vehicle[];token:string;lang:'en'|'ar';canManage?:boolean}){
 const [openDevice,setOpenDevice]=useState<Device|null>(null);   // the tracker whose parameters and inputs are shown
 const [vehicle,setVehicle]=useState('');
 const [kind,setKind]=useState<'tracker'|'dashcam'>('tracker');
 const [cameras,setCameras]=useState<string[]>(['road','cabin']);
 const [vendor,setVendor]=useState('teltonika');
 const [model,setModel]=useState('FMC920');
 const [imei,setImei]=useState('');
 const [devices,setDevices]=useState<Device[]>([]);
 const [error,setError]=useState('');
 const [latest,setLatest]=useState<any>(null);
 const [notice,setNotice]=useState('');
 const ar=lang==='ar';
 async function api(path:string,init?:RequestInit){const r=await fetch(`${API}${path}`,{...init,headers:{'Authorization':`Bearer ${token}`,'Content-Type':'application/json',...init?.headers}});const j=await r.json().catch(()=>({}));if(!r.ok)throw Error(j.detail||`HTTP ${r.status}`);return j;}
 async function refresh(){try{setDevices(await api('/api/v1/hardware/devices'));setError('');}catch(e){setError(String(e));}}
 useEffect(()=>{if(token)refresh();},[token]);
 async function link(e:React.FormEvent){e.preventDefault();try{await api('/api/v1/hardware/devices',{method:'POST',body:JSON.stringify({vehicle_id:Number(vehicle),kind,vendor,model,imei,...(kind==='dashcam'?{cameras}:{})})});setImei('');await refresh();}catch(e){setError(String(e));}}
 async function toggle(d:Device){try{await api(`/api/v1/hardware/devices/${d.id}/enabled?enabled=${!d.enabled}`,{method:'PATCH'});await refresh();}catch(e){setError(String(e));}}
 // Make the vehicle's trips again from the tracker's stored records (after the ignition wire was connected, or to catch up).
 async function rebuild(d:Device){try{setNotice('');const r=await api(`/api/v1/hardware/devices/${d.id}/rebuild-trips?days=30`,{method:'POST'});setNotice(ar?`أُعيد إنشاء الرحلات لآخر ٣٠ يوماً: ${r.completed} رحلة مكتملة${r.open?'، ورحلة جارية':''}.`:`Trips of the last 30 days were made again: ${r.completed} completed${r.open?', and one running now':''}.`);setError('');await refresh();}catch(e){setError(String(e));}}
 async function showLatest(d:Device){try{setLatest(await api(`/api/v1/hardware/vehicles/${d.vehicle_id}/latest`));setError('');}catch(e){setError(String(e));}}
 return <section className="panel" style={{marginTop:18}}>
 <h3>{ar?'أجهزة التتبع المرتبطة بالمركبات':'Vehicle GPS Hardware'}</h3>
 <p>{ar?'مصدر سجل المركبة بالترتيب: جهاز التتبع، ثم كاميرا المركبة، ثم هاتف السائق. الكاميرا بجانب جهاز تتبع تعطي الفيديو فقط. فيديوهاتها في صفحتي «معرض الفيديو» و«البث المباشر».':'The source of a vehicle\u2019s record, in order: its tracker, then its dashcam, then its driver\u2019s phone. A dashcam beside a tracker gives video only. Its videos are on the Video Gallery and Live Video pages.'}</p>
 <p>{ar?'المركبة التي بها جهاز تتبع لها سجلها الخاص: رحلاتها من تشغيل المحرك إلى إطفائه، وموقعها المباشر، وعدّاد مسافتها، كلها من الجهاز. سجل السائق ونقاطه يبقيان من تطبيقه.':'A vehicle with a tracker has its own record: its trips from ignition on to ignition off, its live position and its mileage all come from the tracker. The driver\u2019s record and scores stay with his app.'}</p>
 <form className="entry-form" onSubmit={link}>
 <label>{ar?'المركبة':'Vehicle'}<select required value={vehicle} onChange={e=>setVehicle(e.target.value)}><option value="">{ar?'اختر مركبة':'Select vehicle'}</option>{vehicles.map(v=><option value={v.id} key={v.id}>{v.plate_number} · #{v.id}</option>)}</select></label>
 <label>{ar?'نوع الجهاز':'Device type'}<select data-device-kind value={kind} onChange={e=>{const k=e.target.value as 'tracker'|'dashcam';setKind(k);setVendor(k==='tracker'?'teltonika':'jimi');setModel(k==='tracker'?'FMC920':'JC400P');setImei('');}}><option value="tracker">{ar?'جهاز تتبع':'Tracker'}</option><option value="dashcam">{ar?'كاميرا مركبة (داش كام)':'Dashcam'}</option></select></label>
 {kind==='tracker'
  ?<label>{ar?'الشركة المصنعة':'Manufacturer'}<select data-tracker-make value={vendor} onChange={e=>{setVendor(e.target.value);setModel(TRACKER_BRANDS.find(b=>b[0]===e.target.value)?.[2]||'');}}>{TRACKER_BRANDS.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
  :<label>{ar?'الشركة المصنعة':'Manufacturer'}<select value={vendor} onChange={e=>{setVendor(e.target.value);setModel(DASHCAM_MODELS[e.target.value]||'');}}>{DASHCAM_BRANDS.map(([id,name])=><option key={id} value={id}>{id==='jt808'?(ar?'أخرى (JT/T 808 و1078)':name):name}</option>)}</select></label>}
 <label>{ar?'الموديل':'Model'}<input required value={model} onChange={e=>setModel(e.target.value)}/></label>
 {kind==='tracker'
  ?<label>IMEI (15 digits)<input required pattern="[0-9]{15}" maxLength={15} value={imei} onChange={e=>setImei(e.target.value.trim())}/></label>
  :<label>{ar?'رقم الجهاز (IMEI أو رقم الطرفية)':'Device number (IMEI or terminal number)'}<input required pattern="[0-9A-Za-z]{6,20}" maxLength={20} value={imei} onChange={e=>setImei(e.target.value.trim())}/></label>}
 {kind==='dashcam'&&<fieldset style={{display:'flex',gap:14,alignItems:'center',border:0,padding:0,margin:0}}><legend style={{fontSize:12}}>{ar?'الكاميرات':'Cameras'}</legend>
  {(['road','cabin'] as const).map(c=><label key={c} style={{display:'flex',flexDirection:'row',alignItems:'center',gap:6,minWidth:0,flex:'none'}}><input type="checkbox" style={{width:'auto'}} checked={cameras.includes(c)} onChange={e=>setCameras(now=>e.target.checked?[...now.filter(x=>x!==c),c]:now.filter(x=>x!==c))}/>{c==='road'?(ar?'الطريق':'Road'):(ar?'المقصورة':'Cabin')}</label>)}</fieldset>}
 <button className="primary">{ar?'ربط جهاز':'Link device'}</button>
 </form>
 {error&&<p role="alert">{error}</p>}
 <button type="button" className="refresh" onClick={refresh}>{ar?'تحديث':'Refresh devices'}</button>
 <div className="table-wrap"><table><thead><tr><th>{ar?'المركبة':'Vehicle'}</th><th>{ar?'الموديل':'Device'}</th><th>IMEI</th><th>{ar?'آخر اتصال':'Last seen'}</th><th>{ar?'الرحلات':'Trips'}</th><th>{ar?'سلك التشغيل':'Ignition wire'}</th><th>{ar?'الحالة':'Status'}</th><th>{ar?'الإجراء':'Action'}</th></tr></thead><tbody>
 {devices.map(d=><tr key={d.id}><td>{vehicles.find(v=>v.id===d.vehicle_id)?.plate_number||`#${d.vehicle_id}`}</td><td>{d.vendor} {d.model}{d.kind==='dashcam'?<small> · {ar?'كاميرا':'dashcam'}{d.cameras?.length?` (${d.cameras.map(c=>c==='road'?(ar?'الطريق':'road'):(ar?'المقصورة':'cabin')).join(' + ')})`:''}</small>:null}</td><td>{d.imei}</td><td>{d.last_seen_at?new Date(d.last_seen_at).toLocaleString():'—'}</td><td>{d.trip_count??'—'}</td><td>{d.last_seen_at?(d.ignition_seen?(ar?'يعمل':'Working'):(ar?'لم يظهر بعد · الرحلات بالحركة':'Not seen yet · trips by movement')):'—'}</td><td>{d.enabled?'Enabled':'Disabled'}</td><td><RowMenu lang={ar?'ar':'en'} label={ar?`إجراءات ${d.imei}`:`Actions for ${d.imei}`} items={[
  ...(d.kind!=='dashcam'?[{id:'parameters',label:ar?'المعاملات والمداخل':'Parameters and inputs',onSelect:()=>setOpenDevice(d)}]:[]),
  {id:'latest',label:ar?'آخر موقع':'Latest position',onSelect:()=>void showLatest(d)},
  {id:'rebuild',label:ar?'إعادة إنشاء الرحلات':'Make trips again',onSelect:()=>void rebuild(d)},
  {id:'toggle',label:d.enabled?(ar?'تعطيل':'Disable'):(ar?'تفعيل':'Enable'),danger:d.enabled,onSelect:()=>void toggle(d)}]}/></td></tr>)}
 </tbody></table></div>
 {notice&&<p role="status">{notice}</p>}
 {openDevice&&<TrackerParameters lang={lang} deviceId={openDevice.id} canManage={canManage} api={api} onClose={()=>setOpenDevice(null)} onChanged={()=>void refresh()}
   title={`${vehicles.find(v=>v.id===openDevice.vehicle_id)?.plate_number||`#${openDevice.vehicle_id}`} · ${openDevice.vendor} ${openDevice.model} · ${openDevice.imei}`}/>}
 {latest&&<p>{ar?'آخر بيانات الجهاز':'Latest device telemetry'}: {latest.latest?`${latest.latest.latitude.toFixed(6)}, ${latest.latest.longitude.toFixed(6)} · ${latest.latest.speed_kmh} km/h · ${new Date(latest.latest.recorded_at).toLocaleString()}`:(ar?'لا توجد بيانات بعد':'No points received yet')}</p>}
 <small>{ar?'تبدأ الرحلة عند تشغيل المحرك (سلك التشغيل DIN1 أو جهد البطارية) وتنتهي عند إطفائه. إن لم يكن سلك التشغيل موصولاً فالحركة تقوم مقامه: تبدأ الرحلة فوق ٥ كم/س أو عند استشعار الجهاز للحركة، وتنتهي بعد ٥ دقائق من الوقوف. ':'A trip starts when the ignition goes on (the DIN1 wire, or power voltage) and ends when it goes off. If the ignition wire is not connected, movement stands in for it: the trip starts above 5 km/h or when the tracker\u2019s accelerometer reports movement, and ends after 5 minutes standing. '}</small>
 <small>{ar?'الكاميرات: الربط متاح الآن؛ استقبال بيانات كل علامة (Jimi، Howen، Streamax، JT/T 808) يُفعَّل عند توصيل خدمة الكاميرات. ':'Dashcams: linking is available now; receiving from each brand (Jimi, Howen, Streamax, JT/T 808) starts when the camera service for it is connected. '}</small>
 <small>{ar?'لإضافة جهاز تتبع: اختر الشركة المصنعة وأدخل رقم IMEI فقط. ثم وجّه الجهاز إلى عنوان الخادم على منفذ شركته: ':'To add a tracker: choose its make and enter its IMEI, nothing else. Then point the tracker at the server on its make\u2019s port: '}{TRACKER_BRANDS.map(([,name,,port])=>`${name} ${port}`).join(' · ')}{ar?' (TCP). أجهزة Meitrack يجب أن ترسل تقارير AAA النصية.':' (TCP). A Meitrack tracker must send its text reports (AAA).'}</small>
 </section>;
}
