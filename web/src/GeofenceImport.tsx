// Many geofences from one Excel or CSV sheet (December 2026). The sheet is checked first and nothing is saved until it is all
// good; then one button adds every zone. Circles only: other shapes are drawn on the map. The server is
// backend/app/features/geofence_zones.py (import_phase4_zones); wording and checks are in geofenceZonesUi.ts.
import { useRef, useState } from 'react';
import { IMPORT_TEMPLATE, importFileProblem, importSummary, kindText, toBase64, type Lang } from './geofenceZonesUi';

type Result = {rows:number;imported:number;problems:{row:number;problem:string}[];zones:{name:string;kind:string;kind_label:string|null;radius_m:number}[]};
type Props = {lang:Lang;companyId:string;load:(path:string,options?:RequestInit)=>Promise<unknown>;onDone:()=>void};

export default function GeofenceImport({lang,companyId,load,onDone}:Props){
  const en = lang==='en';
  const [open,setOpen] = useState(false);
  const [file,setFile] = useState<{name:string;content:string}|null>(null);
  const [result,setResult] = useState<Result|null>(null);
  const [problem,setProblem] = useState('');
  const [busy,setBusy] = useState(false);
  const picker = useRef<HTMLInputElement>(null);

  const send = async(chosen:{name:string;content:string},checkOnly:boolean)=>{
    setBusy(true);setProblem('');
    try{
      const reply=await load(`/api/v1/fleet/phase4/zones/import?company_id=${encodeURIComponent(companyId)}`,{method:'POST',body:JSON.stringify({filename:chosen.name,content_b64:chosen.content,check_only:checkOnly})}) as Result;
      setResult(reply);
      if(reply.imported>0){setFile(null);if(picker.current)picker.current.value='';onDone();}
    }catch(e){setProblem(String(e));setResult(null);}
    finally{setBusy(false);}
  };
  const choose = async(picked:File|undefined)=>{
    setResult(null);setFile(null);setProblem('');
    if(!picked)return;
    const wrong=importFileProblem(picked.name,picked.size,lang);
    if(wrong){setProblem(wrong);return;}
    const chosen={name:picked.name,content:toBase64(new Uint8Array(await picked.arrayBuffer()))};
    setFile(chosen);
    await send(chosen,true);
  };
  const template = ()=>{
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob(['﻿'+IMPORT_TEMPLATE],{type:'text/csv;charset=utf-8'}));
    link.download='nuqati-geofences.csv';link.click();
    window.setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  };

  if(!open)return <button type="button" className="refresh nq-gz-import-open" onClick={()=>setOpen(true)}>⬆ {en?'Import from Excel':'استيراد من Excel'}</button>;
  return <section className="nq-gz-import" dir={en?'ltr':'rtl'} aria-label={en?'Import geofences':'استيراد المناطق'}>
    <div className="nq-gz-import-head"><h4>{en?'Import many zones from a sheet':'استيراد مناطق كثيرة من ملف'}</h4>
      <button type="button" className="refresh" onClick={()=>{setOpen(false);setResult(null);setFile(null);setProblem('');}}>✕</button></div>
    <p className="nq-gz-help">{en?'One row for each zone: name, latitude, longitude, radius in metres, type, mode, speed limit and longest visit in minutes. Only the first three are needed. Circles only. The sheet is checked first; nothing is added until every row is good.'
      :'صف لكل منطقة: الاسم، خط العرض، خط الطول، نصف القطر بالمتر، النوع، الوضع، حد السرعة وأطول زيارة بالدقائق. الثلاثة الأولى فقط مطلوبة. دوائر فقط. يُفحص الملف أولاً ولا يُضاف شيء حتى تسلم كل الصفوف.'}</p>
    <div className="nq-gz-import-row">
      <button type="button" className="refresh" onClick={template}>{en?'Download the sheet to fill in':'تنزيل الملف لتعبئته'}</button>
      <label className="nq-gz-file">{en?'Excel (.xlsx) or CSV file':'ملف Excel (.xlsx) أو CSV'}<input ref={picker} type="file" accept=".xlsx,.csv" disabled={busy} onChange={e=>void choose(e.target.files?.[0])}/></label>
    </div>
    {problem&&<p className="nq-gz-problem" role="alert">{problem}</p>}
    {result&&<div className="nq-gz-result" aria-live="polite">
      <strong className={result.problems.length?'is-bad':'is-good'}>{importSummary(result,lang)}</strong>
      {result.problems.length>0&&<ul>{result.problems.map((row,index)=><li key={index}><b>{en?`Row ${row.row}`:`الصف ${row.row}`}</b> <span dir="auto">{row.problem}</span></li>)}</ul>}
      {result.problems.length===0&&result.imported===0&&result.zones.length>0&&<>
        <ul className="nq-gz-ready">{result.zones.slice(0,12).map((zone,index)=><li key={index}><span dir="auto">{zone.name}</span><small>{kindText(zone.kind,zone.kind_label,lang)} · {Math.round(zone.radius_m)} m</small></li>)}
          {result.zones.length>12&&<li><small>{en?`and ${result.zones.length-12} more`:`و${result.zones.length-12} أخرى`}</small></li>}</ul>
        <button type="button" className="primary" disabled={busy||!file} onClick={()=>file&&void send(file,false)}>{en?`Add ${result.zones.length} ${result.zones.length===1?'zone':'zones'}`:`إضافة ${result.zones.length} منطقة`}</button></>}
    </div>}
  </section>;
}
