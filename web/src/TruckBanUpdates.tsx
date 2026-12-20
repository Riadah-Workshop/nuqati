// Keeping the truck ban times up to date (20 December 2026, the owner): for the Super Admin, on the Truck ban times tab. Reminders
// (before Ramadan, end of a season, each quarter) and proposals the server's watcher read from Muroor announcements: old and new
// times side by side, with the source; Apply or Ignore. Nothing is applied by itself (backend/app/features/truck_ban_watch.py).
import { useEffect, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import { ruleSummary, type Lang, type Rule } from './truckBansUi';

type Update = {id:number;kind:'reminder'|'proposal';title:string;body:string;source_url:string|null;status:string;created_at:string;
  proposed:{new:Rule[];replaced:number[];published?:string}|null};
type Data = {configured:boolean;last_check:string|null;checking:boolean;updates:Update[]};
type Props = {lang:Lang;rules:Rule[];load:(path:string,options?:RequestInit)=>Promise<unknown>;onApplied:()=>void};

export default function TruckBanUpdates({lang,rules,load,onApplied}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Data|null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  useEffect(()=>{
    let alive=true;
    loader.current('/api/v1/fleet/truck-ban-updates').then(r=>{if(alive)setData(r as Data);}).catch(()=>{});
    return ()=>{alive=false;};
  },[reload]);
  const act = async(path:string,done:string,applied=false)=>{
    setBusy(true);setMessage('');
    try{await loader.current(path,{method:'POST'});setMessage(done);setReload(n=>n+1);if(applied)onApplied();}
    catch(e){setMessage(String(e).replace(/^Error: /,''));}
    finally{setBusy(false);}
  };
  if(!data)return null;
  const open=data.updates.filter(u=>u.status==='open');
  const when=(iso:string|null)=>iso?new Date(iso).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',dateStyle:'medium',timeStyle:'short'}):(en?'never':'لم يتم بعد');
  const byId=(id:number)=>rules.find(r=>r.id===id);
  return <section className="nq-tbu" aria-label={en?'Updates from Muroor':'تحديثات المرور'}>
    <header><div><h5>{en?'Updates from Muroor':'تحديثات من المرور'}{open.length>0&&<span className="nq-tbu-count">{open.length}</span>}</h5>
      <small>{data.configured?(en?`Checked automatically every week (daily before Ramadan and Hajj). Last check: ${when(data.last_check)}.`:`يُفحص تلقائياً كل أسبوع (يومياً قبل رمضان والحج). آخر فحص: ${when(data.last_check)}.`)
        :(en?'Reminders are on. Automatic checking needs an AI key on the server (NUQATI_ANTHROPIC_API_KEY).':'التذكيرات تعمل. الفحص التلقائي يحتاج مفتاح ذكاء اصطناعي في الخادم (NUQATI_ANTHROPIC_API_KEY).')}</small></div>
      {data.configured&&<button type="button" className="refresh" disabled={busy||data.checking} onClick={()=>void act('/api/v1/fleet/truck-ban-updates/check',en?'Checking now; it takes a minute or two.':'جارٍ الفحص؛ يستغرق دقيقة أو دقيقتين.')}>
        {data.checking?(en?'Checking…':'جارٍ الفحص…'):(en?'Check now':'افحص الآن')}</button>}</header>
    {open.length===0&&<p className="nq-er-help">{en?'Nothing waiting.':'لا شيء بانتظارك.'}</p>}
    {open.map(u=><article key={u.id} className={`nq-tbu-item is-${u.kind}`}>
      <div className="nq-tbu-head"><strong>{u.title}</strong>
        <RowMenu lang={lang} label={en?`Actions for ${u.title}`:`إجراءات ${u.title}`} items={u.kind==='proposal'?[
          {id:'apply',label:en?'Apply: add the new times, turn off the old':'تطبيق: إضافة الأوقات الجديدة وإيقاف القديمة',disabled:busy,onSelect:()=>void act(`/api/v1/fleet/truck-ban-updates/${u.id}/apply`,en?'Applied. Check the new rules below, then they reach the trucks.':'تم التطبيق. راجع القواعد الجديدة في الأسفل، ثم تصل إلى الشاحنات.',true)},
          {id:'ignore',label:en?'Ignore':'تجاهل',danger:true,disabled:busy,onSelect:()=>void act(`/api/v1/fleet/truck-ban-updates/${u.id}/ignore`,en?'Ignored.':'تم التجاهل.')}]
          :[{id:'done',label:en?'Done':'تم',disabled:busy,onSelect:()=>void act(`/api/v1/fleet/truck-ban-updates/${u.id}/ignore`,en?'Marked as done.':'تم.')}]}/></div>
      <p className="nq-tbu-body">{u.body}</p>
      {u.source_url&&<a href={u.source_url} target="_blank" rel="noreferrer">{en?'Open the source':'فتح المصدر'}</a>}
      {u.kind==='proposal'&&u.proposed&&<div className="nq-tbu-diff">
        {u.proposed.replaced.length>0&&<div><b>{en?'Turned off':'تُوقف'}</b><ul>{u.proposed.replaced.map(id=>{const r=byId(id);return <li key={id} className="is-old">{r?`${en?r.name_en:r.name_ar}: ${ruleSummary(r,lang)}`:`#${id}`}</li>;})}</ul></div>}
        <div><b>{en?'New':'جديد'}</b><ul>{u.proposed.new.map((r,i)=><li key={i} className="is-new">{en?r.name_en:r.name_ar}: {ruleSummary(r,lang)}</li>)}</ul></div>
        <small>{en?'Read by AI from the announcement: compare with the source before applying.':'قرأها الذكاء الاصطناعي من الإعلان: قارن بالمصدر قبل التطبيق.'}</small>
      </div>}
    </article>)}
    {message&&<p className="nq-er-help" role="status">{message}</p>}
  </section>;
}
