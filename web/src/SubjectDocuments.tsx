// Documents of one vehicle or one driver, inside its own form (December 2026). A vehicle: periodic inspection (MVPI), insurance,
// registration. A driver: driving licence and Iqama / ID. Scan only (the owner, 18 December 2026): the driver scans each document in
// the app once, and the expiry day is read from it; no photo is kept, except of a card that shows no day, until it is set here. A
// manager has full control: the number and the expiry date, delete, and "Ask the driver to scan again". The insurance is the
// manager's alone. The company's reminder days (10 unless changed) are set at the bottom. What is shown is decided in documentsUi.ts;
// the server is backend/app/features/fleet_documents.py.
import { useEffect, useState } from 'react';
import SecureImage from './SecureImage';
import RowMenu from './RowMenu';
import { kindText, scanText, statusText, type DocItem } from './documentsUi';

type Lang = 'en'|'ar';
type Props = {subject:'vehicle'|'driver';subjectId:number;companyId:number;api:string;token:string;lang:Lang;canEdit:boolean;name:string};
type Answer = {vehicles:{vehicle_id:number;items:DocItem[]}[];drivers:{driver_id:number;items:DocItem[]}[];reminder_days?:number};

async function ask(api:string,token:string,path:string,options:RequestInit={}):Promise<unknown>{
  const reply=await fetch(`${api}${path}`,{...options,cache:'no-store',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'}});
  if(!reply.ok){
    let detail='';
    try{const body=await reply.json();detail=typeof body?.detail==='string'?body.detail:'';}catch{/* not JSON */}
    throw new Error(detail||`Request failed (${reply.status})`);
  }
  return reply.json();
}

function DocumentRow({item,path,api,token,lang,canEdit,name,onChanged}:{item:DocItem;path:string;api:string;token:string;lang:Lang;canEdit:boolean;name:string;onChanged:()=>void}){
  const en = lang==='en';
  const [day,setDay] = useState(item.expires_on||'');
  const [number,setNumber] = useState(item.number||'');
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState('');
  useEffect(()=>{setDay(item.expires_on||'');},[item.expires_on]);
  useEffect(()=>{setNumber(item.number||'');},[item.number]);
  const changed = day!==(item.expires_on||'')||number!==(item.number||'');

  const save = async()=>{
    const body:{expires_on?:string;number?:string}={};
    if(day!==(item.expires_on||''))body.expires_on=day;
    if(number!==(item.number||''))body.number=number.trim();
    setBusy(true);setMessage('');
    try{
      await ask(api,token,path,{method:'PUT',body:JSON.stringify(body)});
      setMessage(en?'Saved.':'تم الحفظ.');onChanged();
    }catch(e){setMessage(String(e).replace(/^Error: /,''));}
    finally{setBusy(false);}
  };
  const remove = async()=>{
    if(!window.confirm(en?`Delete the ${kindText(item.kind,lang)} of ${name}? The number and the expiry date are removed.`:`حذف ${kindText(item.kind,lang)} لـ ${name}؟ يُحذف الرقم وتاريخ الانتهاء.`))return;
    setBusy(true);setMessage('');
    try{await ask(api,token,path,{method:'DELETE'});onChanged();}
    catch(e){setMessage(String(e).replace(/^Error: /,''));}
    finally{setBusy(false);}
  };
  const rescan = async()=>{
    setBusy(true);setMessage('');
    try{
      const reply=await ask(api,token,`${path}/rescan`,{method:'POST'}) as {told_driver?:boolean};
      setMessage(reply.told_driver?(en?'The driver was asked to scan it again.':'طُلب من السائق مسحه مرة أخرى.')
        :(en?'Scanning is open again. No driver is linked to tell.':'أصبح المسح متاحاً مرة أخرى. لا يوجد سائق مرتبط لإبلاغه.'));
      onChanged();
    }catch(e){setMessage(String(e).replace(/^Error: /,''));}
    finally{setBusy(false);}
  };

  return <div className={`nq-sd-row is-${item.status}`}>
    <div className="nq-sd-title"><strong>{kindText(item.kind,lang)}</strong>
      <span className={`nq-sd-state is-${item.status}`}>{statusText(item,lang)}</span>
      <small>{scanText(item,lang)}</small></div>
    {item.has_photo&&<div className="nq-sd-photo">
      <SecureImage api={api} token={token} path={`${path}/photo`} alt={kindText(item.kind,lang)} className="nq-sd-image" version={item.updated_at}/>
      <small>{en?'This card shows no expiry date: read it here and save it. The photo is then removed.':'هذه البطاقة لا تُظهر تاريخ الانتهاء: اقرأه هنا واحفظه. تُحذف الصورة بعدها.'}</small></div>}
    <label>{en?'Number':'الرقم'}<input type="text" dir="ltr" maxLength={32} value={number} disabled={!canEdit||busy} onChange={e=>setNumber(e.target.value)}/></label>
    <label>{en?'Expiry date':'تاريخ الانتهاء'}<input type="date" value={day} disabled={!canEdit||busy} onChange={e=>setDay(e.target.value)}/></label>
    {canEdit&&<div className="nq-sd-actions">
      <button type="button" className="nq-sd-save" disabled={busy||!changed} onClick={()=>void save()}>{busy?(en?'Saving…':'جارٍ الحفظ…'):(en?'Save document':'حفظ المستند')}</button>
      {((item.driver_scans!==false&&!item.can_scan)||item.status!=='missing')&&<RowMenu lang={lang} label={en?`Actions for ${kindText(item.kind,lang)}`:`إجراءات ${kindText(item.kind,lang)}`} items={[
        ...(item.driver_scans!==false&&!item.can_scan?[{id:'rescan',label:en?'Ask the driver to scan again':'اطلب من السائق المسح مرة أخرى',disabled:busy,onSelect:()=>void rescan()}]:[]),
        ...(item.status!=='missing'?[{id:'delete',label:en?'Delete':'حذف',danger:true,disabled:busy,onSelect:()=>void remove()}]:[])]}/>}
    </div>}
    {message&&<p className="nq-sd-message" role="status">{message}</p>}
  </div>;
}

function ReminderDays({days,companyId,api,token,lang,canEdit,onChanged}:{days:number;companyId:number;api:string;token:string;lang:Lang;canEdit:boolean;onChanged:()=>void}){
  const en = lang==='en';
  const [value,setValue] = useState(String(days));
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState('');
  useEffect(()=>{setValue(String(days));},[days]);
  const save = async()=>{
    setBusy(true);setMessage('');
    try{
      await ask(api,token,'/api/v1/fleet/document-settings',{method:'PUT',body:JSON.stringify({company_id:companyId,reminder_days:Number(value)})});
      setMessage(en?'Saved.':'تم الحفظ.');onChanged();
    }catch(e){setMessage(String(e).replace(/^Error: /,''));}
    finally{setBusy(false);}
  };
  return <div className="nq-sd-reminder">
    <label>{en?'Remind the driver and the managers this many days before a document expires (whole company)':'تذكير السائق والمدراء قبل انتهاء المستند بعدد الأيام (للشركة كلها)'}
      <input type="number" min={1} max={60} value={value} disabled={!canEdit||busy} onChange={e=>setValue(e.target.value)}/></label>
    {canEdit&&<button type="button" className="nq-sd-save" disabled={busy||value===String(days)} onClick={()=>void save()}>{en?'Save':'حفظ'}</button>}
    <p className="nq-sd-help">{en?`The driver can scan the renewed document from ${days} days before it expires. Reminders: ${days}, 7, 3 and 1 days before, on the day, then weekly; the managers by e-mail.`
      :`يستطيع السائق مسح المستند المجدد قبل انتهائه بـ ${days} يوم. التذكير: قبل ${days} و7 و3 أيام ويوم واحد، ويوم الانتهاء، ثم أسبوعياً؛ والمدراء بالبريد.`}</p>
    {message&&<p className="nq-sd-message" role="status">{message}</p>}
  </div>;
}

export default function SubjectDocuments({subject,subjectId,companyId,api,token,lang,canEdit,name}:Props){
  const en = lang==='en';
  const [items,setItems] = useState<DocItem[]|null>(null);
  const [days,setDays] = useState(10);
  const [problem,setProblem] = useState('');
  const [reload,setReload] = useState(0);
  useEffect(()=>{
    let alive=true;
    ask(api,token,`/api/v1/fleet/documents?company_id=${companyId}`).then(reply=>{
      if(!alive)return;
      const answer=reply as Answer;
      const found=subject==='vehicle'?answer.vehicles.find(v=>v.vehicle_id===subjectId)?.items:answer.drivers.find(d=>d.driver_id===subjectId)?.items;
      setItems(found||[]);setDays(answer.reminder_days||10);setProblem('');
    }).catch(e=>{if(alive){setItems([]);setProblem(String(e).replace(/^Error: /,''));}});
    return ()=>{alive=false;};
  },[api,token,companyId,subject,subjectId,reload]);

  if(items===null)return <p className="nq-sd-help">{en?'Loading the documents…':'جارٍ تحميل المستندات…'}</p>;
  if(problem)return <p className="nq-sd-help">{en?'The documents could not be shown: ':'تعذر عرض المستندات: '}{problem}</p>;
  return <div className="nq-sd" dir={en?'ltr':'rtl'}>
    {items.map(item=><DocumentRow key={item.kind} item={item} path={`/api/v1/fleet/documents/${subject}/${subjectId}/${item.kind}`} api={api} token={token} lang={lang} canEdit={canEdit} name={name} onChanged={()=>setReload(n=>n+1)}/>)}
    <ReminderDays days={days} companyId={companyId} api={api} token={token} lang={lang} canEdit={canEdit} onChanged={()=>setReload(n=>n+1)}/>
  </div>;
}
