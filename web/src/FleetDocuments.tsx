// Documents (December 2026): for every vehicle its periodic inspection (MVPI), insurance and registration, and for every driver his
// driving licence and Iqama / ID: a photo and the day it expires. Drivers add them from the app (Settings > My documents); a
// manager adds, changes and deletes them here. A vehicle's documents stay with the vehicle when its driver changes.
// What is shown is decided in documentsUi.ts; the server's side is backend/app/features/fleet_documents.py.
import { useEffect, useMemo, useRef, useState } from 'react';
import SecureImage from './SecureImage';
import { readBase64 } from './photoApi';
import { countByStatus, fileProblem, fitSize, kindText, statusText, visibleSubjects, type DocItem, type DocSubject } from './documentsUi';

type Lang = 'en'|'ar';
type Props = {lang:Lang;companyId:string;api:string;token:string;load:(path:string,options?:RequestInit)=>Promise<unknown>};
type Answer = {vehicles:{vehicle_id:number;plate_number:string;make_model:string;items:DocItem[]}[];drivers:{driver_id:number;full_name:string;account_kind:string;items:DocItem[]}[];needs_attention:number;expired:number};
type Open = {subject:'vehicle'|'driver';id:number;name:string;item:DocItem};

// A picture is drawn smaller before it is sent (the longest side 1600, then lower quality until it is under 900 KB); a PDF goes as it is.
async function prepare(file:File):Promise<{mime:string;base64:string}>{
  if(file.type==='application/pdf')return {mime:file.type,base64:await readBase64(file)};
  const bitmap=await createImageBitmap(file);
  const size=fitSize(bitmap.width,bitmap.height,1600);
  const canvas=document.createElement('canvas');canvas.width=size.width;canvas.height=size.height;
  canvas.getContext('2d')?.drawImage(bitmap,0,0,size.width,size.height);
  for(const quality of [0.82,0.7,0.58,0.45]){
    const blob=await new Promise<Blob|null>(done=>canvas.toBlob(done,'image/jpeg',quality));
    if(blob&&blob.size<=900*1024)return {mime:'image/jpeg',base64:await readBase64(blob)};
  }
  throw new Error('too large');
}

export default function FleetDocuments({lang,companyId,api,token,load}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Answer|null>(null);
  const [view,setView] = useState<'vehicle'|'driver'>('vehicle');
  const [search,setSearch] = useState('');
  const [attentionOnly,setAttentionOnly] = useState(false);
  const [open,setOpen] = useState<Open|null>(null);
  const [day,setDay] = useState('');
  const [file,setFile] = useState<File|null>(null);
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState('');
  const [reload,setReload] = useState(0);

  useEffect(()=>{
    let alive=true;
    const q=new URLSearchParams();if(companyId)q.set('company_id',companyId);
    loader.current(`/api/v1/fleet/documents?${q}`).then(result=>{if(alive){setData(result as Answer);setMessage('');}})
      .catch(e=>{if(alive){setData({vehicles:[],drivers:[],needs_attention:0,expired:0});setMessage(String(e));}});
    return ()=>{alive=false;};
  },[companyId,reload]);

  const subjects:DocSubject[] = useMemo(()=>!data?[]:view==='vehicle'
    ?data.vehicles.map(v=>({id:v.vehicle_id,name:v.plate_number,note:v.make_model,items:v.items}))
    :data.drivers.map(d=>({id:d.driver_id,name:d.full_name,note:d.account_kind==='passenger'?(en?'Passenger':'راكب'):'',items:d.items})),[data,view,en]);
  const shown = useMemo(()=>visibleSubjects(subjects,search,attentionOnly),[subjects,search,attentionOnly]);
  const counts = useMemo(()=>countByStatus(subjects),[subjects]);
  const kinds = view==='vehicle'?['mvpi','insurance','registration']:['licence','iqama'];
  const path = (o:Open)=>`/api/v1/fleet/documents/${o.subject}/${o.id}/${o.item.kind}`;
  const choose = (subject:DocSubject,item:DocItem)=>{setOpen({subject:view,id:subject.id,name:subject.name,item});setDay(item.expires_on||'');setFile(null);setMessage('');};

  const save = async()=>{
    if(!open)return;
    const body:{expires_on?:string;mime_type?:string;data_base64?:string}={};
    if(day!==(open.item.expires_on||''))body.expires_on=day;
    if(file){
      const problem=fileProblem(file.type,file.size,lang);
      if(problem){setMessage(problem);return;}
    }
    setBusy(true);setMessage('');
    try{
      if(file){const ready=await prepare(file);body.mime_type=ready.mime;body.data_base64=ready.base64;}
      if(!('expires_on' in body)&&!body.data_base64){setMessage(en?'Nothing was changed.':'لم يتغير شيء.');return;}
      const item=await loader.current(path(open),{method:'PUT',body:JSON.stringify(body)}) as DocItem;
      setOpen({...open,item});setFile(null);setReload(n=>n+1);
      setMessage(en?'Saved.':'تم الحفظ.');
    }catch(e){setMessage(String(e).includes('too large')?(en?'The picture is too large even after shrinking. Try a clearer, closer photo.':'الصورة كبيرة جداً حتى بعد التصغير. جرّب صورة أقرب وأوضح.'):String(e));}
    finally{setBusy(false);}
  };
  const remove = async()=>{
    if(!open||!window.confirm(en?`Delete the ${kindText(open.item.kind,lang)} of ${open.name}? The photo and the expiry date are removed.`:`حذف ${kindText(open.item.kind,lang)} لـ ${open.name}؟ تُحذف الصورة وتاريخ الانتهاء.`))return;
    setBusy(true);setMessage('');
    try{await loader.current(path(open),{method:'DELETE'});setOpen(null);setReload(n=>n+1);}
    catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };

  return <section className="panel nq-lt nq-docs" dir={en?'ltr':'rtl'}>
    <div className="nq-lt-top">
      <div className="nq-lt-views" role="group" aria-label={en?'Whose documents':'مستندات مَن'}>
        <button type="button" aria-pressed={view==='vehicle'} className={view==='vehicle'?'is-active':''} onClick={()=>{setView('vehicle');setOpen(null);}}>{en?'Vehicles':'المركبات'}</button>
        <button type="button" aria-pressed={view==='driver'} className={view==='driver'?'is-active':''} onClick={()=>{setView('driver');setOpen(null);}}>{en?'Drivers':'السائقون'}</button>
      </div>
      <div className="nq-lt-fresh"><button type="button" className="nq-lt-wall" onClick={()=>setReload(n=>n+1)}>{en?'Refresh':'تحديث'}</button></div>
    </div>
    <div className="nq-att-strip" role="status">
      <div className={counts.expired?'is-bad':''}><b>{data?counts.expired:'…'}</b><span>{en?'Expired':'منتهية'}</span></div>
      <div className={counts.expiring?'is-warn':''}><b>{data?counts.expiring:'…'}</b><span>{en?'Expiring within 30 days':'تنتهي خلال ٣٠ يوماً'}</span></div>
      <div><b>{data?counts.missing+counts.no_date:'…'}</b><span>{en?'Missing or no date':'غير مضافة أو بلا تاريخ'}</span></div>
      <div className={counts.valid?'is-live':''}><b>{data?counts.valid:'…'}</b><span>{en?'Valid':'سارية'}</span></div>
    </div>
    <div className="nq-att-filters">
      <label>{en?'Search':'بحث'}<input type="search" value={search} onChange={e=>setSearch(e.target.value)} placeholder={view==='vehicle'?(en?'Plate or model':'اللوحة أو الطراز'):(en?'Name':'الاسم')}/></label>
      <label className="nq-docs-check"><input type="checkbox" checked={attentionOnly} onChange={e=>setAttentionOnly(e.target.checked)}/>{en?'Only what needs attention':'ما يحتاج إجراءً فقط'}</label>
    </div>
    {message&&!open&&<div className="notice" role="status">{message}</div>}
    <div className="nq-docs-stage">
      <div className="table-wrap"><table>
        <thead><tr><th>{view==='vehicle'?(en?'Vehicle':'المركبة'):(en?'Driver':'السائق')}</th>{kinds.map(k=><th key={k}>{kindText(k,lang)}</th>)}</tr></thead>
        <tbody>
          {shown.map(s=><tr key={s.id}>
            <td dir="auto"><strong>{s.name}</strong>{s.note&&<small className="nq-docs-note"> · {s.note}</small>}</td>
            {kinds.map(k=>{const item=s.items.find(i=>i.kind===k);
              if(!item)return <td key={k}>—</td>;
              return <td key={k}><button type="button" className={`nq-docs-cell is-${item.status}${open&&open.id===s.id&&open.subject===view&&open.item.kind===k?' is-open':''}`} onClick={()=>choose(s,item)}>
                <b>{statusText(item,lang)}</b><span dir="ltr">{item.expires_on||(en?'no date':'بلا تاريخ')}{item.has_photo?' · 📎':''}</span></button></td>;})}
          </tr>)}
          {data&&shown.length===0&&<tr><td colSpan={kinds.length+1}>{en?'Nothing to show.':'لا يوجد ما يُعرض.'}</td></tr>}
        </tbody></table></div>
      {open&&<aside className="nq-docs-editor" aria-label={`${kindText(open.item.kind,lang)} · ${open.name}`}>
        <header><div><strong>{kindText(open.item.kind,lang)}</strong><span dir="auto">{open.name}</span></div>
          <button type="button" className="nq-lt-panel-close" aria-label={en?'Close':'إغلاق'} onClick={()=>setOpen(null)}>×</button></header>
        <p className={`nq-docs-state is-${open.item.status}`}>{statusText(open.item,lang)}{open.item.by_driver?(en?' · added by the driver':' · أضافه السائق'):''}</p>
        {open.item.has_photo
          ?<SecureImage api={api} token={token} path={`${path(open)}/photo`} alt={kindText(open.item.kind,lang)} className="nq-docs-photo" version={open.item.updated_at}/>
          :<p className="nq-docs-empty">{en?'No photo yet.':'لا توجد صورة بعد.'}</p>}
        <label>{en?'Expiry date':'تاريخ الانتهاء'}<input type="date" value={day} onChange={e=>setDay(e.target.value)}/></label>
        <label>{open.item.has_photo?(en?'Replace the photo (picture or PDF)':'استبدال الصورة (صورة أو PDF)'):(en?'Add a photo (picture or PDF)':'إضافة صورة (صورة أو PDF)')}
          <input type="file" accept="image/jpeg,image/png,application/pdf" onChange={e=>setFile(e.target.files?.[0]||null)}/></label>
        {message&&<div className="notice" role="status">{message}</div>}
        <div className="nq-docs-actions">
          <button type="button" className="primary" disabled={busy} onClick={()=>void save()}>{busy?(en?'Saving…':'جارٍ الحفظ…'):(en?'Save':'حفظ')}</button>
          {open.item.status!=='missing'&&<button type="button" className="refresh nq-docs-delete" disabled={busy} onClick={()=>void remove()}>{en?'Delete':'حذف'}</button>}
        </div>
      </aside>}
    </div>
  </section>;
}
