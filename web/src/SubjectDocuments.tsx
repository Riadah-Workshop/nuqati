// Documents of one vehicle or one driver, inside its own form (December 2026). A vehicle: periodic inspection (MVPI), insurance,
// registration. A driver: driving licence and Iqama / ID. Each is a photo (or PDF) and the day it expires: add, change, delete.
// Each document is saved by its own button, at once; it does not wait for the form's Save. Drivers add the same documents from
// the app (Settings > My documents). What is shown is decided in documentsUi.ts; the server is backend/app/features/fleet_documents.py.
import { useEffect, useState } from 'react';
import SecureImage from './SecureImage';
import { readBase64 } from './photoApi';
import { fileProblem, fitSize, kindText, statusText, type DocItem } from './documentsUi';

type Lang = 'en'|'ar';
type Props = {subject:'vehicle'|'driver';subjectId:number;companyId:number;api:string;token:string;lang:Lang;canEdit:boolean;name:string};
type Answer = {vehicles:{vehicle_id:number;items:DocItem[]}[];drivers:{driver_id:number;items:DocItem[]}[]};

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
  const [file,setFile] = useState<File|null>(null);
  const [fileKey,setFileKey] = useState(0);
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState('');
  useEffect(()=>{setDay(item.expires_on||'');},[item.expires_on]);
  useEffect(()=>{setNumber(item.number||'');},[item.number]);
  const changed = day!==(item.expires_on||'')||number!==(item.number||'')||file!==null;

  const save = async()=>{
    const body:{expires_on?:string;number?:string;mime_type?:string;data_base64?:string}={};
    if(day!==(item.expires_on||''))body.expires_on=day;
    if(number!==(item.number||''))body.number=number.trim();
    if(file){const problem=fileProblem(file.type,file.size,lang);if(problem){setMessage(problem);return;}}
    setBusy(true);setMessage('');
    try{
      if(file){const ready=await prepare(file);body.mime_type=ready.mime;body.data_base64=ready.base64;}
      await ask(api,token,path,{method:'PUT',body:JSON.stringify(body)});
      setFile(null);setFileKey(n=>n+1);setMessage(en?'Saved.':'تم الحفظ.');onChanged();
    }catch(e){setMessage(String(e).includes('too large')?(en?'The picture is too large even after shrinking. Try a clearer, closer photo.':'الصورة كبيرة جداً حتى بعد التصغير. جرّب صورة أقرب وأوضح.'):String(e).replace(/^Error: /,''));}
    finally{setBusy(false);}
  };
  const remove = async()=>{
    if(!window.confirm(en?`Delete the ${kindText(item.kind,lang)} of ${name}? The photo and the expiry date are removed.`:`حذف ${kindText(item.kind,lang)} لـ ${name}؟ تُحذف الصورة وتاريخ الانتهاء.`))return;
    setBusy(true);setMessage('');
    try{await ask(api,token,path,{method:'DELETE'});setFile(null);setFileKey(n=>n+1);onChanged();}
    catch(e){setMessage(String(e).replace(/^Error: /,''));}
    finally{setBusy(false);}
  };

  return <div className={`nq-sd-row is-${item.status}`}>
    <div className="nq-sd-title"><strong>{kindText(item.kind,lang)}</strong>
      <span className={`nq-sd-state is-${item.status}`}>{statusText(item,lang)}</span>
      {item.by_driver&&<small>{en?'added by the driver':'أضافه السائق'}</small>}</div>
    <div className="nq-sd-photo">{item.has_photo
      ?<SecureImage api={api} token={token} path={`${path}/photo`} alt={kindText(item.kind,lang)} className="nq-sd-image" version={item.updated_at}/>
      :<span className="nq-sd-none">{en?'No photo':'لا صورة'}</span>}</div>
    <label>{en?'Number':'الرقم'}<input type="text" dir="ltr" maxLength={32} value={number} disabled={!canEdit||busy} onChange={e=>setNumber(e.target.value)}/></label>
    <label>{en?'Expiry date':'تاريخ الانتهاء'}<input type="date" value={day} disabled={!canEdit||busy} onChange={e=>setDay(e.target.value)}/></label>
    {canEdit&&<label>{item.has_photo?(en?'Replace photo or PDF':'استبدال الصورة أو PDF'):(en?'Add photo or PDF':'إضافة صورة أو PDF')}
      <input key={fileKey} type="file" accept="image/jpeg,image/png,application/pdf" disabled={busy} onChange={e=>setFile(e.target.files?.[0]||null)}/></label>}
    {canEdit&&<div className="nq-sd-actions">
      <button type="button" className="nq-sd-save" disabled={busy||!changed} onClick={()=>void save()}>{busy?(en?'Saving…':'جارٍ الحفظ…'):(en?'Save document':'حفظ المستند')}</button>
      {item.status!=='missing'&&<button type="button" className="nq-sd-delete" disabled={busy} onClick={()=>void remove()}>{en?'Delete':'حذف'}</button>}
    </div>}
    {message&&<p className="nq-sd-message" role="status">{message}</p>}
  </div>;
}

export default function SubjectDocuments({subject,subjectId,companyId,api,token,lang,canEdit,name}:Props){
  const en = lang==='en';
  const [items,setItems] = useState<DocItem[]|null>(null);
  const [problem,setProblem] = useState('');
  const [reload,setReload] = useState(0);
  useEffect(()=>{
    let alive=true;
    ask(api,token,`/api/v1/fleet/documents?company_id=${companyId}`).then(reply=>{
      if(!alive)return;
      const answer=reply as Answer;
      const found=subject==='vehicle'?answer.vehicles.find(v=>v.vehicle_id===subjectId)?.items:answer.drivers.find(d=>d.driver_id===subjectId)?.items;
      setItems(found||[]);setProblem('');
    }).catch(e=>{if(alive){setItems([]);setProblem(String(e).replace(/^Error: /,''));}});
    return ()=>{alive=false;};
  },[api,token,companyId,subject,subjectId,reload]);

  if(items===null)return <p className="nq-sd-help">{en?'Loading the documents…':'جارٍ تحميل المستندات…'}</p>;
  if(problem)return <p className="nq-sd-help">{en?'The documents could not be shown: ':'تعذر عرض المستندات: '}{problem}</p>;
  return <div className="nq-sd" dir={en?'ltr':'rtl'}>
    {items.map(item=><DocumentRow key={item.kind} item={item} path={`/api/v1/fleet/documents/${subject}/${subjectId}/${item.kind}`} api={api} token={token} lang={lang} canEdit={canEdit} name={name} onChanged={()=>setReload(n=>n+1)}/>)}
    <p className="nq-sd-help">{en?'Each document is saved by its own button. The driver is reminded in the app 30, 14, 7, 3 and 1 days before a document expires, and weekly after.'
      :'يُحفظ كل مستند بزره الخاص. يُذكَّر السائق في التطبيق قبل انتهاء المستند بـ 30 و14 و7 و3 أيام ويوم واحد، ثم أسبوعياً بعد الانتهاء.'}</p>
  </div>;
}
