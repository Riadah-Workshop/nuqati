// Vehicle Cleaning (December 2026): once a day the driver photographs the cleaned vehicle with the app's camera, 1 to 4 photos.
// Here a manager sees each day's photos, how many of the days a driver drove he also sent photos, and can delete a line (for
// example photos of another car). The photos are removed 72 hours after they were taken; the line that it was done stays.
// The server's side is backend/app/features/vehicle_cleaning.py.
import { useEffect, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import SecureImage from './SecureImage';
import { rateClass, rateText } from './documentsUi';

type Lang = 'en'|'ar';
type Line = {id:number;day:string;driver_id:number;full_name:string;vehicle_id:number;plate_number:string;photo_count:number;created_at:string;photo_ids:number[]};
type Summary = {driver_id:number;full_name:string;driven_days:number;cleaned_days:number;rate:number|null};
type Answer = {lines:Line[];drivers:Summary[];photo_hours:number};
type Props = {lang:Lang;companyId:string;api:string;token:string;canDelete:boolean;load:(path:string,options?:RequestInit)=>Promise<unknown>};

export default function VehicleCleaning({lang,companyId,api,token,canDelete,load}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [days,setDays] = useState(7);
  const [data,setData] = useState<Answer|null>(null);
  const [message,setMessage] = useState('');
  const [reload,setReload] = useState(0);
  const clock = (iso:string)=>new Date(iso).toLocaleTimeString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',hour:'2-digit',minute:'2-digit'});

  useEffect(()=>{
    let alive=true;setData(null);
    const q=new URLSearchParams({days:String(days)});if(companyId)q.set('company_id',companyId);
    loader.current(`/api/v1/fleet/cleaning?${q}`).then(result=>{if(alive){setData(result as Answer);setMessage('');}})
      .catch(e=>{if(alive){setData({lines:[],drivers:[],photo_hours:72});setMessage(String(e));}});
    return ()=>{alive=false;};
  },[days,companyId,reload]);

  const remove = async(line:Line)=>{
    if(!window.confirm(en?`Delete the cleaning of ${line.full_name} on ${line.day}? His photos are removed and that day counts as not cleaned.`:`حذف تنظيف ${line.full_name} بتاريخ ${line.day}؟ تُحذف صوره ويُحتسب اليوم بلا تنظيف.`))return;
    try{await loader.current(`/api/v1/fleet/cleaning/${line.id}`,{method:'DELETE'});setReload(n=>n+1);}
    catch(e){setMessage(String(e));}
  };

  return <section className="panel nq-lt nq-clean" dir={en?'ltr':'rtl'}>
    <div className="nq-lt-top">
      <div className="nq-lt-views" role="group" aria-label={en?'Period':'الفترة'}>
        {[[1,en?'Today':'اليوم'],[7,en?'7 days':'٧ أيام'],[30,en?'30 days':'٣٠ يوماً']].map(([n,text])=>
          <button key={n} type="button" aria-pressed={days===n} className={days===n?'is-active':''} onClick={()=>setDays(n as number)}>{text}</button>)}
      </div>
      <div className="nq-lt-fresh"><button type="button" className="nq-lt-wall" onClick={()=>setReload(n=>n+1)}>{en?'Refresh':'تحديث'}</button></div>
    </div>
    {message&&<div className="notice" role="status">{message}</div>}
    <p className="nq-att-help">{en?`Photos are removed ${data?.photo_hours??72} hours after they were taken. The line that the vehicle was cleaned stays.`:`تُحذف الصور بعد ${data?.photo_hours??72} ساعة من التقاطها. يبقى سجل أن المركبة نُظفت.`}</p>
    {data&&data.drivers.length>0&&<div className="table-wrap nq-clean-summary"><table>
      <thead><tr><th>{en?'Driver':'السائق'}</th><th>{en?'Days driven':'أيام القيادة'}</th><th>{en?'Days cleaned':'أيام التنظيف'}</th><th>{en?'Cleaning rate':'نسبة التنظيف'}</th></tr></thead>
      <tbody>{data.drivers.map(d=><tr key={d.driver_id}><td dir="auto">{d.full_name}</td><td>{d.driven_days}</td><td>{d.cleaned_days}</td>
        <td><span className={`nq-clean-rate ${rateClass(d.rate)}`}>{rateText(d.rate,lang)}</span></td></tr>)}</tbody></table></div>}
    {data&&data.lines.length===0&&<div className="nq-lt-none"><strong>{en?'No cleaning photos in this period':'لا صور تنظيف في هذه الفترة'}</strong>
      <span>{en?'Drivers send them from the app with the "Vehicle cleaning" button on the home page, once a day.':'يرسلها السائقون من التطبيق بزر «تنظيف المركبة» في الصفحة الرئيسية، مرة يومياً.'}</span></div>}
    <div className="nq-clean-lines">
      {(data?.lines||[]).map(line=><article key={line.id} className="nq-clean-line">
        <header><div><strong dir="auto">{line.full_name}</strong><span dir="auto">{line.plate_number} · {line.day} · {clock(line.created_at)}</span></div>
          {canDelete&&<RowMenu lang={lang} label={en?`Actions for ${line.plate_number} · ${line.day}`:`إجراءات ${line.plate_number} · ${line.day}`} items={[
            {id:'delete',label:en?'Delete photos':'حذف الصور',danger:true,onSelect:()=>void remove(line)}]}/>}</header>
        {line.photo_ids.length>0
          ?<div className="nq-clean-photos">{line.photo_ids.map(id=><SecureImage key={id} api={api} token={token} path={`/api/v1/fleet/cleaning/${line.id}/photos/${id}`} alt={en?'Cleaning photo':'صورة تنظيف'} className="nq-clean-photo"/>)}</div>
          :<p className="nq-docs-empty">{en?`${line.photo_count} photos, removed after ${data?.photo_hours??72} hours.`:`${line.photo_count} صور، حُذفت بعد ${data?.photo_hours??72} ساعة.`}</p>}
      </article>)}
    </div>
  </section>;
}
