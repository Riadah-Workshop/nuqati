// Attendance sheet (December 2026): who boarded which bus and when. A passenger account (Drivers > Account type > Passenger) scans
// the code on a bus's sticker in the app to check in, and checks out when leaving; each boarding is one line here. The second view
// prints the sticker of a bus: its QR code and the same code in letters, for a phone whose camera cannot read it.
// What is shown and exported is decided in attendanceUi.ts; the server's side is backend/app/features/passenger_accounts.py.
import { useEffect, useMemo, useRef, useState } from 'react';
import QrCode from './QrCode';
import { DAY_MS, clockOf, dayOf, filterLines, minutesText, sheetCsv, sheetSummary, stateText, type AttendanceLine } from './attendanceUi';

type Lang = 'en'|'ar';
type Bus = {id:number;plate_number:string;make_model:string;door_number?:string|null};
type Sticker = {vehicle_id:number;plate_number:string;door_number:string;code:string;qr_text:string};
type Props = {lang:Lang;companyId:string;companyName:string;vehicles:Bus[];canMakeCode:boolean;load:(path:string,options?:RequestInit)=>Promise<unknown>};

export default function AttendanceSheet({lang,companyId,companyName,vehicles,canMakeCode,load}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [view,setView] = useState<'sheet'|'stickers'>('sheet');
  const [days,setDays] = useState(1);
  const [bus,setBus] = useState('');
  const [search,setSearch] = useState('');
  const [lines,setLines] = useState<AttendanceLine[]|null>(null);
  const [truncated,setTruncated] = useState(false);
  const [message,setMessage] = useState('');
  const [reload,setReload] = useState(0);
  const [stickerBus,setStickerBus] = useState('');
  const [sticker,setSticker] = useState<Sticker|null>(null);
  const [busy,setBusy] = useState(false);

  useEffect(()=>{
    if(view!=='sheet')return;
    let alive=true;
    setLines(null);
    const now=Date.now();
    const q=new URLSearchParams({start_at:new Date(now-days*DAY_MS).toISOString(),end_at:new Date(now+60000).toISOString()});
    if(companyId)q.set('company_id',companyId);
    if(bus)q.set('vehicle_id',bus);
    loader.current(`/api/v1/fleet/attendance?${q}`).then(result=>{
      if(!alive)return;
      const data=result as {lines?:AttendanceLine[];truncated?:boolean};
      setLines(data.lines||[]);setTruncated(Boolean(data.truncated));setMessage('');
    }).catch(e=>{if(alive){setLines([]);setMessage(String(e));}});
    return ()=>{alive=false;};
  },[view,days,bus,companyId,reload]);

  const shown = useMemo(()=>filterLines(lines||[],search),[lines,search]);
  const summary = useMemo(()=>sheetSummary(shown),[shown]);
  const exportSheet = ()=>{
    const url=URL.createObjectURL(new Blob(['﻿'+sheetCsv(shown,lang)],{type:'text/csv;charset=utf-8'}));
    const a=document.createElement('a');a.href=url;a.download=`nuqati-attendance-${dayOf(new Date().toISOString())}.csv`;a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  const makeSticker = async(id:string)=>{
    setStickerBus(id);setSticker(null);setMessage('');
    if(!id)return;
    setBusy(true);
    try{setSticker(await loader.current(`/api/v1/fleet/vehicles/${id}/boarding-code`,{method:'POST'}) as Sticker);}
    catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };
  // Only the sticker is printed: the class is on <body> for the time of the print and no longer.
  const printSticker = ()=>{
    document.body.classList.add('nq-print-sticker');
    const done=()=>{document.body.classList.remove('nq-print-sticker');window.removeEventListener('afterprint',done);};
    window.addEventListener('afterprint',done);
    window.print();
  };

  return <section className="panel nq-lt nq-att" dir={en?'ltr':'rtl'}>
    <div className="nq-lt-top">
      <div className="nq-lt-views" role="group" aria-label={en?'View':'العرض'}>
        <button type="button" aria-pressed={view==='sheet'} className={view==='sheet'?'is-active':''} onClick={()=>setView('sheet')}>{en?'Attendance sheet':'كشف الحضور'}</button>
        <button type="button" aria-pressed={view==='stickers'} className={view==='stickers'?'is-active':''} onClick={()=>setView('stickers')}>{en?'Bus stickers':'ملصقات الحافلات'}</button>
      </div>
      {view==='sheet'&&<div className="nq-lt-views" role="group" aria-label={en?'Period':'الفترة'}>
        {[[1,en?'24 hours':'٢٤ ساعة'],[7,en?'7 days':'٧ أيام'],[30,en?'30 days':'٣٠ يوماً'],[90,en?'90 days':'٩٠ يوماً']].map(([n,text])=>
          <button key={n} type="button" aria-pressed={days===n} className={days===n?'is-active':''} onClick={()=>setDays(n as number)}>{text}</button>)}
      </div>}
      {view==='sheet'&&<div className="nq-lt-fresh">
        <button type="button" className="nq-lt-wall" onClick={()=>setReload(n=>n+1)}>{en?'Refresh':'تحديث'}</button>
        <button type="button" className="nq-lt-wall" disabled={!shown.length} onClick={exportSheet}>{en?'Export to Excel (CSV)':'تصدير إلى إكسل (CSV)'}</button>
      </div>}
    </div>
    {message&&<div className="notice" role="status">{message}</div>}
    {view==='sheet'&&<>
      <div className="nq-att-filters">
        <label>{en?'Bus':'الحافلة'}<select value={bus} onChange={e=>setBus(e.target.value)}><option value="">{en?'All buses':'كل الحافلات'}</option>
          {vehicles.map(v=><option key={v.id} value={v.id}>{v.plate_number}{v.door_number?` · ${v.door_number}`:''}</option>)}</select></label>
        <label>{en?'Search':'بحث'}<input type="search" value={search} onChange={e=>setSearch(e.target.value)} placeholder={en?'Passenger, plate or door number':'الراكب أو اللوحة أو رقم الباب'}/></label>
      </div>
      <div className="nq-att-strip" role="status">
        <div><b>{lines===null?'…':summary.boardings}</b><span>{en?'Boardings':'مرات الصعود'}</span></div>
        <div><b>{lines===null?'…':summary.passengers}</b><span>{en?'Passengers':'الركاب'}</span></div>
        <div><b>{lines===null?'…':summary.buses}</b><span>{en?'Buses':'الحافلات'}</span></div>
        <div className={summary.onBoard?'is-live':''}><b>{lines===null?'…':summary.onBoard}</b><span>{en?'On board now':'على المتن الآن'}</span></div>
        <div className={summary.noCheckOut?'is-warn':''}><b>{lines===null?'…':summary.noCheckOut}</b><span>{en?'No check-out':'بدون تسجيل نزول'}</span></div>
      </div>
      {truncated&&<div className="notice" role="status">{en?'Only the newest 5,000 boardings are shown. Choose a shorter period or one bus.':'تُعرض أحدث ٥٠٠٠ مرة صعود فقط. اختر فترة أقصر أو حافلة واحدة.'}</div>}
      {lines&&shown.length===0&&<div className="nq-lt-none"><strong>{en?'No boardings in this period':'لا صعود في هذه الفترة'}</strong>
        <span>{en?'Add passenger accounts under Drivers (Account type: Passenger) and print each bus sticker from "Bus stickers". A passenger checks in by scanning it in the app.':'أضف حسابات الركاب من صفحة السائقين (نوع الحساب: راكب) واطبع ملصق كل حافلة من «ملصقات الحافلات». يسجل الراكب صعوده بمسح الملصق في التطبيق.'}</span></div>}
      {shown.length>0&&<div className="table-wrap"><table>
        <thead><tr><th>{en?'Date':'التاريخ'}</th><th>{en?'Passenger':'الراكب'}</th><th>{en?'Bus':'الحافلة'}</th><th>{en?'Check-in':'الصعود'}</th><th>{en?'Check-out':'النزول'}</th><th>{en?'Time on board':'المدة'}</th><th>{en?'Status':'الحالة'}</th><th>{en?'Arrived safely':'وصل بسلام'}</th></tr></thead>
        <tbody>{shown.map(l=><tr key={l.id}>
          <td>{dayOf(l.checked_in_at)}</td><td dir="auto">{l.passenger_name}</td><td dir="auto">{l.plate_number}{l.door_number?` · ${l.door_number}`:''}</td>
          <td>{clockOf(l.checked_in_at)}</td><td>{l.state==='done'?clockOf(l.checked_out_at):'—'}</td><td>{minutesText(l.minutes,lang)}</td>
          <td><span className={`nq-att-state is-${l.state}`}>{stateText(l.state,lang)}</span></td><td>{l.arrived_safe_at?clockOf(l.arrived_safe_at):'—'}</td>
        </tr>)}</tbody></table></div>}
    </>}
    {view==='stickers'&&<div className="nq-att-stickers">
      <div className="nq-att-filters">
        <label>{en?'Bus':'الحافلة'}<select value={stickerBus} disabled={busy||!canMakeCode} onChange={e=>void makeSticker(e.target.value)}><option value="">{en?'Choose a bus':'اختر حافلة'}</option>
          {vehicles.map(v=><option key={v.id} value={v.id}>{v.plate_number}{v.door_number?` · ${v.door_number}`:''} — {v.make_model}</option>)}</select></label>
        {sticker&&<button type="button" className="nq-lt-wall" onClick={printSticker}>{en?'Print the sticker':'طباعة الملصق'}</button>}
      </div>
      {!canMakeCode&&<p className="nq-att-help">{en?'Only an administrator or a fleet manager can open a bus sticker.':'فتح ملصق الحافلة متاح للمدير أو مدير الأسطول فقط.'}</p>}
      {!sticker&&canMakeCode&&<p className="nq-att-help">{en?'Choose a bus to see its boarding sticker. Put it inside the bus, by the door. The code stays the same, so a printed sticker keeps working.':'اختر حافلة لعرض ملصق الصعود. ضعه داخل الحافلة عند الباب. الرمز ثابت، فيبقى الملصق المطبوع صالحاً.'}</p>}
      {sticker&&<div className="nq-att-sticker">
        <strong className="nq-att-sticker-title">Scan to check in · امسح لتسجيل الصعود</strong>
        <QrCode text={sticker.qr_text} label={en?'Boarding code of the bus':'رمز صعود الحافلة'} className="nq-att-qr"/>
        <span className="nq-att-code" dir="ltr">{sticker.code.slice(0,3)} {sticker.code.slice(3)}</span>
        <span className="nq-att-plate" dir="auto">{sticker.plate_number}{sticker.door_number?` · ${sticker.door_number}`:''}</span>
        <small dir="auto">{companyName} · Nuqati</small>
      </div>}
    </div>}
  </section>;
}
