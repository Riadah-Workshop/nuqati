import { useEffect, useState } from 'react';

import RowMenu from './RowMenu';
type Vehicle={id:number;company_id:number;plate_number:string};
type Device={id:number;vehicle_id:number;vendor:string;model:string;imei:string;enabled:boolean;last_seen_at:string|null;trip_count?:number;ignition_seen?:boolean};
const API=import.meta.env.VITE_API_BASE_URL ?? '';
export default function HardwareDevices({vehicles,token,lang}:{vehicles:Vehicle[];token:string;lang:'en'|'ar'}){
 const [vehicle,setVehicle]=useState('');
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
 async function link(e:React.FormEvent){e.preventDefault();try{await api('/api/v1/hardware/devices',{method:'POST',body:JSON.stringify({vehicle_id:Number(vehicle),vendor,model,imei})});setImei('');await refresh();}catch(e){setError(String(e));}}
 async function toggle(d:Device){try{await api(`/api/v1/hardware/devices/${d.id}/enabled?enabled=${!d.enabled}`,{method:'PATCH'});await refresh();}catch(e){setError(String(e));}}
 // Make the vehicle's trips again from the tracker's stored records (after the ignition wire was connected, or to catch up).
 async function rebuild(d:Device){try{setNotice('');const r=await api(`/api/v1/hardware/devices/${d.id}/rebuild-trips?days=30`,{method:'POST'});setNotice(ar?`أُعيد إنشاء الرحلات لآخر ٣٠ يوماً: ${r.completed} رحلة مكتملة${r.open?'، ورحلة جارية':''}.`:`Trips of the last 30 days were made again: ${r.completed} completed${r.open?', and one running now':''}.`);setError('');await refresh();}catch(e){setError(String(e));}}
 async function showLatest(d:Device){try{setLatest(await api(`/api/v1/hardware/vehicles/${d.vehicle_id}/latest`));setError('');}catch(e){setError(String(e));}}
 return <section className="panel" style={{marginTop:18}}>
 <h3>{ar?'أجهزة التتبع المرتبطة بالمركبات':'Vehicle GPS Hardware'}</h3>
 <p>{ar?'المركبة التي بها جهاز تتبع لها سجلها الخاص: رحلاتها من تشغيل المحرك إلى إطفائه، وموقعها المباشر، وعدّاد مسافتها، كلها من الجهاز. سجل السائق ونقاطه يبقيان من تطبيقه.':'A vehicle with a tracker has its own record: its trips from ignition on to ignition off, its live position and its mileage all come from the tracker. The driver\u2019s record and scores stay with his app.'}</p>
 <form className="entry-form" onSubmit={link}>
 <label>{ar?'المركبة':'Vehicle'}<select required value={vehicle} onChange={e=>setVehicle(e.target.value)}><option value="">{ar?'اختر مركبة':'Select vehicle'}</option>{vehicles.map(v=><option value={v.id} key={v.id}>{v.plate_number} · #{v.id}</option>)}</select></label>
 <label>{ar?'الشركة المصنعة':'Manufacturer'}<select value={vendor} onChange={e=>{setVendor(e.target.value);setModel(e.target.value==='teltonika'?'FMC920':'Ruptela');}}><option value="teltonika">Teltonika</option><option value="ruptela">Ruptela (registration only)</option></select></label>
 <label>{ar?'الموديل':'Model'}<input required value={model} onChange={e=>setModel(e.target.value)}/></label>
 <label>IMEI (15 digits)<input required pattern="[0-9]{15}" maxLength={15} value={imei} onChange={e=>setImei(e.target.value.trim())}/></label>
 <button className="primary">{ar?'ربط جهاز':'Link device'}</button>
 </form>
 {error&&<p role="alert">{error}</p>}
 <button type="button" className="refresh" onClick={refresh}>{ar?'تحديث':'Refresh devices'}</button>
 <div className="table-wrap"><table><thead><tr><th>{ar?'المركبة':'Vehicle'}</th><th>{ar?'الموديل':'Device'}</th><th>IMEI</th><th>{ar?'آخر اتصال':'Last seen'}</th><th>{ar?'الرحلات':'Trips'}</th><th>{ar?'سلك التشغيل':'Ignition wire'}</th><th>{ar?'الحالة':'Status'}</th><th>{ar?'الإجراء':'Action'}</th></tr></thead><tbody>
 {devices.map(d=><tr key={d.id}><td>{vehicles.find(v=>v.id===d.vehicle_id)?.plate_number||`#${d.vehicle_id}`}</td><td>{d.vendor} {d.model}</td><td>{d.imei}</td><td>{d.last_seen_at?new Date(d.last_seen_at).toLocaleString():'—'}</td><td>{d.trip_count??'—'}</td><td>{d.last_seen_at?(d.ignition_seen?(ar?'يعمل':'Working'):(ar?'لم يظهر بعد · الرحلات بالحركة':'Not seen yet · trips by movement')):'—'}</td><td>{d.enabled?'Enabled':'Disabled'}</td><td><RowMenu lang={ar?'ar':'en'} label={ar?`إجراءات ${d.imei}`:`Actions for ${d.imei}`} items={[
  {id:'latest',label:ar?'آخر موقع':'Latest position',onSelect:()=>void showLatest(d)},
  {id:'rebuild',label:ar?'إعادة إنشاء الرحلات':'Make trips again',onSelect:()=>void rebuild(d)},
  {id:'toggle',label:d.enabled?(ar?'تعطيل':'Disable'):(ar?'تفعيل':'Enable'),danger:d.enabled,onSelect:()=>void toggle(d)}]}/></td></tr>)}
 </tbody></table></div>
 {notice&&<p role="status">{notice}</p>}
 {latest&&<p>{ar?'آخر بيانات الجهاز':'Latest device telemetry'}: {latest.latest?`${latest.latest.latitude.toFixed(6)}, ${latest.latest.longitude.toFixed(6)} · ${latest.latest.speed_kmh} km/h · ${new Date(latest.latest.recorded_at).toLocaleString()}`:(ar?'لا توجد بيانات بعد':'No points received yet')}</p>}
 <small>{ar?'تبدأ الرحلة عند تشغيل المحرك (سلك التشغيل DIN1 أو جهد البطارية) وتنتهي عند إطفائه. إن لم يكن سلك التشغيل موصولاً فالحركة تقوم مقامه: تبدأ الرحلة فوق ٥ كم/س أو عند استشعار الجهاز للحركة، وتنتهي بعد ٥ دقائق من الوقوف. ':'A trip starts when the ignition goes on (the DIN1 wire, or power voltage) and ends when it goes off. If the ignition wire is not connected, movement stands in for it: the trip starts above 5 km/h or when the tracker\u2019s accelerometer reports movement, and ends after 5 minutes standing. '}</small>
 <small>{ar?'استقبال Ruptela يحتاج بروتوكول الشركة الرسمي؛ الربط متاح لكن الاستقبال غير مفعل.':'Ruptela ingestion requires official protocol documentation; linking is available but ingestion is not enabled.'}</small>
 </section>;
}
