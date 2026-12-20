// Service reminders and service programs (December 2026): Maintenance Alerts > Reminders. One list of every reminder of the company,
// most urgent first; add, change, mark done, delete; and programs that put a set of services on all vehicles, a class or a group.
// The server computes every state (backend/app/features/service_reminders.py); what is shown is decided in serviceRemindersUi.ts.
import { useEffect, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import { VEHICLE_CLASSES, classLabel } from './vehicleClasses';
import { SUGGESTED, everyText, filterReminders, intervalProblem, lastText, leftText, numberOrNull, serviceText, stateText, targetText,
  type Filter, type Lang, type Program, type Reminder, type Service, type State } from './serviceRemindersUi';

type Data = {today:string;summary:{overdue:number;due_soon:number;ok:number;unknown:number;vehicles:number;vehicles_needing_service:number};reminders:Reminder[];services:Service[];can_manage:boolean};
type Programs = {programs:Program[];groups:{id:number;name:string}[]};
type Props = {lang:Lang;companyId:string;vehicles:{id:number;plate_number:string;make_model:string;odometer_km?:number|null;company_id:number}[];load:(path:string,options?:RequestInit)=>Promise<unknown>};
type ReminderDraft = {id:number|null;vehicle:string;service_type:string;custom_name:string;interval_km:string;interval_months:string;last_km:string;last_on:string;warn_km:string;warn_days:string};
type ItemDraft = {service_type:string;custom_name:string;interval_km:string;interval_months:string};
type ProgramDraft = {id:number|null;name:string;target:string;items:ItemDraft[]};
const text = (value:number|null|undefined)=>value===null||value===undefined?'':String(value);

export default function ServiceReminders({lang,companyId,vehicles,load}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Data|null>(null);
  const [programs,setPrograms] = useState<Programs>({programs:[],groups:[]});
  const [view,setView] = useState<'reminders'|'programs'>('reminders');
  const [filter,setFilter] = useState<Filter>({search:'',state:'all',vehicle:''});
  const [draft,setDraft] = useState<ReminderDraft|null>(null);
  const [done,setDone] = useState<{item:Reminder;km:string;on:string}|null>(null);
  const [programDraft,setProgramDraft] = useState<ProgramDraft|null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';
  const mine = vehicles.filter(v=>!companyId||String(v.company_id)===companyId);

  useEffect(()=>{
    let alive=true;
    Promise.all([loader.current(`/api/v1/service-reminders${query}`),loader.current(`/api/v1/service-programs${query}`)]).then(([r,p])=>{
      if(!alive)return;
      setData(r as Data);setPrograms(p as Programs);
    }).catch(e=>{if(alive)setMessage(String(e));});
    return ()=>{alive=false;};
  },[query,reload]);

  const run = async(work:()=>Promise<unknown>,said:string)=>{
    setBusy(true);setMessage('');
    try{await work();setDraft(null);setDone(null);setProgramDraft(null);setReload(k=>k+1);setMessage(said);}
    catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };
  const services = data?.services||[];
  const isCore = (code:string)=>services.find(s=>s.code===code)?.core||false;
  const pick = (code:string):Pick<ReminderDraft,'service_type'|'interval_km'|'interval_months'>=>{const [km,months]=SUGGESTED[code]||[null,null];return {service_type:code,interval_km:text(km),interval_months:text(months)};};
  const newReminder = ()=>{setDraft({id:null,vehicle:filter.vehicle,custom_name:'',last_km:'',last_on:'',warn_km:'500',warn_days:'14',...pick('ENGINE_OIL')});setDone(null);setMessage('');};
  const editReminder = (item:Reminder)=>{setDraft({id:item.id,vehicle:String(item.vehicle_id),service_type:item.service_type,custom_name:item.custom_name,interval_km:text(item.interval_km),interval_months:text(item.interval_months),
    last_km:text(item.last_service_km),last_on:item.last_service_on||'',warn_km:text(item.warning_before_km),warn_days:text(item.warning_before_days)});setDone(null);setMessage('');};
  const saveReminder = ()=>{
    if(!draft)return;
    if(!draft.vehicle){setMessage(en?'Choose the vehicle.':'اختر المركبة.');return;}
    const problem=intervalProblem(draft,isCore(draft.service_type),lang);
    if(problem){setMessage(problem);return;}
    void run(()=>loader.current('/api/v1/service-reminders',{method:'PUT',body:JSON.stringify({id:draft.id,vehicle_id:Number(draft.vehicle),service_type:draft.service_type,custom_name:draft.custom_name,
      interval_km:numberOrNull(draft.interval_km),interval_months:numberOrNull(draft.interval_months),last_service_km:draft.last_km.trim()===''?null:Number(draft.last_km),last_service_on:draft.last_on||null,
      warning_before_km:Number(draft.warn_km)||0,warning_before_days:Number(draft.warn_days)||0})}),en?'Reminder saved.':'تم حفظ التذكير.');
  };
  const removeReminder = (item:Reminder)=>{
    if(!window.confirm(en?`Delete the ${serviceText(item,lang)} reminder of ${item.plate}?`:`حذف تذكير ${serviceText(item,lang)} للمركبة ${item.plate}؟`))return;
    void run(()=>loader.current(`/api/v1/service-reminders/${item.id}`,{method:'DELETE'}),en?'Reminder deleted.':'تم حذف التذكير.');
  };
  const saveDone = ()=>{
    if(!done)return;
    void run(()=>loader.current(`/api/v1/service-reminders/${done.item.id}/done`,{method:'POST',body:JSON.stringify({reading_km:done.km.trim()===''?null:Number(done.km),done_on:done.on||null})}),
      en?'Service recorded. The reminder starts again from it.':'تم تسجيل الخدمة. يبدأ التذكير من جديد منها.');
  };
  const saveProgram = ()=>{
    if(!programDraft)return;
    if(!programDraft.name.trim()){setMessage(en?'Give the program a name.':'أدخل اسم البرنامج.');return;}
    for(const item of programDraft.items){const problem=intervalProblem(item,isCore(item.service_type),lang);if(problem){setMessage(`${services.find(s=>s.code===item.service_type)?.[en?'en':'ar']||''}: ${problem}`);return;}}
    const [kind,value]=programDraft.target.split(':');
    const body=JSON.stringify({name:programDraft.name,target_kind:kind,target_class:kind==='class'?value:null,group_id:kind==='group'?Number(value):null,company_id:companyId?Number(companyId):null,
      items:programDraft.items.map(item=>({service_type:item.service_type,custom_name:item.custom_name,interval_km:numberOrNull(item.interval_km),interval_months:numberOrNull(item.interval_months)}))});
    void run(()=>programDraft.id===null?loader.current('/api/v1/service-programs',{method:'POST',body}):loader.current(`/api/v1/service-programs/${programDraft.id}`,{method:'PUT',body}),
      en?'Program saved. Press "Apply to vehicles" to put it on the vehicles.':'تم حفظ البرنامج. اضغط «تطبيق على المركبات» لوضعه على المركبات.');
  };
  const applyProgram = (program:Program)=>{
    if(!window.confirm(en?`Apply "${program.name}" to ${program.vehicles} vehicles? Each vehicle keeps its last service; the intervals become the program's.`:`تطبيق «${program.name}» على ${program.vehicles} مركبة؟ تحتفظ كل مركبة بآخر خدمة لها وتصبح الفواصل فواصل البرنامج.`))return;
    setBusy(true);setMessage('');
    loader.current(`/api/v1/service-programs/${program.id}/apply`,{method:'POST'}).then(reply=>{const r=reply as {vehicles:number;added:number;changed:number};setReload(k=>k+1);
      setMessage(en?`Applied to ${r.vehicles} vehicles: ${r.added} reminders added, ${r.changed} updated.`:`طُبّق على ${r.vehicles} مركبة: أضيف ${r.added} تذكيراً وحُدّث ${r.changed}.`);}).catch(e=>setMessage(String(e))).finally(()=>setBusy(false));
  };
  // A reminder that is due goes to the workshop as a ticket (Workshop Requests): once while that ticket is open.
  const openTicket = (item:Reminder)=>{
    if(!window.confirm(en?`Open a workshop ticket for ${serviceText(item,lang)} of ${item.plate}?`:`فتح تذكرة ورشة لخدمة ${serviceText(item,lang)} للمركبة ${item.plate}؟`))return;
    setBusy(true);setMessage('');
    loader.current('/api/v1/workshop/assistance/requests',{method:'POST',body:JSON.stringify({vehicle_id:item.vehicle_id,category:'mechanic',reminder_id:item.id,priority:item.status==='OVERDUE'?'high':'medium',
      title:`${en?'Service due':'خدمة مستحقة'}: ${serviceText(item,lang)}`,description:`${everyText(item,lang)} · ${leftText(item,lang)}`})})
      .then(reply=>setMessage(en?`Ticket #${(reply as {id:number}).id} opened in Workshop Requests.`:`فُتحت التذكرة رقم ${(reply as {id:number}).id} في طلبات الورشة.`)).catch(e=>setMessage(String(e))).finally(()=>setBusy(false));
  };
  const removeProgram = (program:Program)=>{
    if(!window.confirm(en?`Delete the program "${program.name}"? The reminders it made stay on each vehicle.`:`حذف البرنامج «${program.name}»؟ تبقى التذكيرات التي أنشأها على كل مركبة.`))return;
    void run(()=>loader.current(`/api/v1/service-programs/${program.id}`,{method:'DELETE'}),en?'Program deleted.':'تم حذف البرنامج.');
  };

  if(!data)return <section className="panel nq-sr"><p className="nq-sr-help">{message||(en?'Loading the reminders…':'جارٍ تحميل التذكيرات…')}</p></section>;
  const shown=filterReminders(data.reminders,filter);
  const can=data.can_manage;
  const tiles:[State|'all',number,string][]=[['OVERDUE',data.summary.overdue,stateText('OVERDUE',lang)],['DUE_SOON',data.summary.due_soon,stateText('DUE_SOON',lang)],['OK',data.summary.ok,stateText('OK',lang)],['UNKNOWN',data.summary.unknown,stateText('UNKNOWN',lang)]];
  const serviceSelect = (value:string,onChange:(code:string)=>void,locked=false)=><select value={value} disabled={locked} onChange={e=>onChange(e.target.value)}>{services.map(s=><option key={s.code} value={s.code}>{en?s.en:s.ar}</option>)}</select>;

  return <section className="panel nq-sr" dir={en?'ltr':'rtl'}>
    <div className="nq-sr-tiles">
      {tiles.map(([state,count,label])=><button key={state} type="button" className={`nq-sr-tile is-${state.toLowerCase()}${filter.state===state?' is-active':''}`} aria-pressed={filter.state===state}
        onClick={()=>{setView('reminders');setFilter({...filter,state:filter.state===state?'all':state});}}><strong>{count}</strong><span>{label}</span></button>)}
      <div className="nq-sr-tile is-plain"><strong>{data.summary.vehicles_needing_service}<small> / {data.summary.vehicles}</small></strong><span>{en?'Vehicles needing service':'مركبات تحتاج خدمة'}</span></div>
    </div>
    <div className="nq-sr-bar">
      <div className="nq-ho-views" role="group" aria-label={en?'Reminders or programs':'التذكيرات أو البرامج'}>
        <button type="button" className={view==='reminders'?'is-active':''} aria-pressed={view==='reminders'} onClick={()=>setView('reminders')}>{en?'Reminders':'التذكيرات'}</button>
        <button type="button" className={view==='programs'?'is-active':''} aria-pressed={view==='programs'} onClick={()=>setView('programs')}>{en?`Service programs (${programs.programs.length})`:`برامج الصيانة (${programs.programs.length})`}</button></div>
      {can&&view==='reminders'&&!draft&&<button type="button" className="primary" onClick={newReminder}>{en?'Add reminder':'إضافة تذكير'}</button>}
      {can&&view==='programs'&&!programDraft&&<button type="button" className="primary" onClick={()=>{setProgramDraft({id:null,name:'',target:'all:',items:[{custom_name:'',...pick('ENGINE_OIL')}]});setMessage('');}}>{en?'New program':'برنامج جديد'}</button>}
    </div>
    {message&&<div className="notice" role="status">{message}</div>}

    {view==='reminders'&&draft&&<div className="nq-sr-editor">
      <h4>{draft.id===null?(en?'New reminder':'تذكير جديد'):(en?'Change reminder':'تعديل التذكير')}</h4>
      <div className="nq-sr-fields">
        <label>{en?'Vehicle':'المركبة'}<select value={draft.vehicle} disabled={draft.id!==null} onChange={e=>setDraft({...draft,vehicle:e.target.value})}><option value="">{en?'Choose…':'اختر…'}</option>{mine.map(v=><option key={v.id} value={v.id}>{v.plate_number} — {v.make_model}</option>)}</select></label>
        <label>{en?'Service':'الخدمة'}{serviceSelect(draft.service_type,code=>setDraft({...draft,...pick(code)}),draft.id!==null&&isCore(draft.service_type))}</label>
        {draft.service_type==='CUSTOM'&&<label>{en?'Service name':'اسم الخدمة'}<input value={draft.custom_name} maxLength={60} onChange={e=>setDraft({...draft,custom_name:e.target.value})}/></label>}
        <label>{en?'Every (km)':'كل (كم)'}<input type="number" min="0" value={draft.interval_km} onChange={e=>setDraft({...draft,interval_km:e.target.value})}/></label>
        <label>{en?'Every (months)':'كل (أشهر)'}<input type="number" min="0" value={draft.interval_months} onChange={e=>setDraft({...draft,interval_months:e.target.value})}/></label>
        <label>{en?'Last service odometer (km)':'عداد آخر خدمة (كم)'}<input type="number" min="0" value={draft.last_km} placeholder={en?'Today\'s odometer':'عداد اليوم'} onChange={e=>setDraft({...draft,last_km:e.target.value})}/></label>
        <label>{en?'Last service date':'تاريخ آخر خدمة'}<input type="date" max={data.today} value={draft.last_on} onChange={e=>setDraft({...draft,last_on:e.target.value})}/></label>
        <label>{en?'Warn before (km)':'تنبيه قبل (كم)'}<input type="number" min="0" value={draft.warn_km} onChange={e=>setDraft({...draft,warn_km:e.target.value})}/></label>
        <label>{en?'Warn before (days)':'تنبيه قبل (أيام)'}<input type="number" min="0" value={draft.warn_days} onChange={e=>setDraft({...draft,warn_days:e.target.value})}/></label>
      </div>
      <small className="nq-sr-help">{en?'Fill km, months, or both: the reminder is due at whichever comes first. The intervals offered are usual starting points; follow the vehicle\'s manual.':'أدخل الكيلومترات أو الأشهر أو كليهما: يُستحق التذكير عند أيهما أسبق. الفواصل المقترحة نقاط بداية معتادة؛ اتبع دليل المركبة.'}</small>
      <div className="nq-sr-actions"><button type="button" className="primary" disabled={busy} onClick={saveReminder}>{busy?(en?'Saving…':'جارٍ الحفظ…'):(en?'Save reminder':'حفظ التذكير')}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>{setDraft(null);setMessage('');}}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}

    {view==='reminders'&&done&&<div className="nq-sr-editor">
      <h4>{en?`Service done: ${serviceText(done.item,lang)} · ${done.item.plate}`:`تمت الخدمة: ${serviceText(done.item,lang)} · ${done.item.plate}`}</h4>
      <div className="nq-sr-fields">
        {done.item.interval_km!==null&&<label>{en?'Odometer at the service (km)':'العداد عند الخدمة (كم)'}<input type="number" min="0" value={done.km} onChange={e=>setDone({...done,km:e.target.value})}/></label>}
        <label>{en?'Service date':'تاريخ الخدمة'}<input type="date" max={data.today} value={done.on} onChange={e=>setDone({...done,on:e.target.value})}/></label>
      </div>
      <div className="nq-sr-actions"><button type="button" className="primary" disabled={busy} onClick={saveDone}>{en?'Record service':'تسجيل الخدمة'}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>setDone(null)}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}

    {view==='reminders'&&<>
      <div className="nq-sr-filter">
        <input type="search" value={filter.search} placeholder={en?'Search plate, service or program':'ابحث باللوحة أو الخدمة أو البرنامج'} onChange={e=>setFilter({...filter,search:e.target.value})}/>
        <select aria-label={en?'Vehicle':'المركبة'} value={filter.vehicle} onChange={e=>setFilter({...filter,vehicle:e.target.value})}><option value="">{en?'All vehicles':'كل المركبات'}</option>{mine.map(v=><option key={v.id} value={v.id}>{v.plate_number}</option>)}</select>
        <select aria-label={en?'State':'الحالة'} value={filter.state} onChange={e=>setFilter({...filter,state:e.target.value as Filter['state']})}><option value="all">{en?'All states':'كل الحالات'}</option>{(['OVERDUE','DUE_SOON','OK','UNKNOWN'] as const).map(s=><option key={s} value={s}>{stateText(s,lang)}</option>)}</select>
        <span>{shown.length} / {data.reminders.length}</span>
      </div>
      <div className="table-wrap"><table className="nq-sr-table">
        <thead><tr><th>{en?'Vehicle':'المركبة'}</th><th>{en?'Service':'الخدمة'}</th><th>{en?'Last service':'آخر خدمة'}</th><th>{en?'Left':'المتبقي'}</th><th>{en?'Expected':'المتوقع'}</th><th>{en?'State':'الحالة'}</th>{can&&<th>{en?'Actions':'الإجراءات'}</th>}</tr></thead>
        <tbody>
          {shown.map(item=><tr key={item.id}>
            <td><strong dir="ltr">{item.plate}</strong><small>{item.make_model}</small></td>
            <td>{serviceText(item,lang)}<small>{everyText(item,lang)}{item.program_name?` · ${item.program_name}`:''}</small></td>
            <td>{lastText(item,lang)}</td>
            <td>{leftText(item,lang)}{item.used!==null&&<span className={`nq-sr-meter is-${item.status.toLowerCase()}`} aria-hidden="true"><i style={{width:`${Math.round(item.used*100)}%`}}/></span>}</td>
            <td>{item.expected_on||'—'}{item.forecast_on&&item.expected_on===item.forecast_on&&<small>{en?'forecast from daily km':'تقدير من المسافة اليومية'}</small>}</td>
            <td><span className={`nq-sr-state is-${item.status.toLowerCase()}`}>{stateText(item.status,lang)}</span></td>
            {can&&<td className="nq-sr-row-actions"><RowMenu lang={lang} label={en?`Actions for ${item.plate}`:`إجراءات ${item.plate}`} items={[
              {id:'done',label:en?'Mark done':'تمت',onSelect:()=>{setDone({item,km:text(item.odometer_km),on:data.today});setDraft(null);setMessage('');}},
              ...((item.status==='OVERDUE'||item.status==='DUE_SOON')?[{id:'ticket',label:en?'Open a workshop ticket':'فتح تذكرة ورشة',disabled:busy,onSelect:()=>void openTicket(item)}]:[]),
              {id:'edit',label:en?'Edit':'تعديل',onSelect:()=>editReminder(item)},
              ...(item.service_type!=='TYRES'?[{id:'delete',label:en?'Delete':'حذف',danger:true,onSelect:()=>void removeReminder(item)}]:[])]}/></td>}
          </tr>)}
          {shown.length===0&&<tr><td colSpan={can?7:6}>{data.reminders.length===0?(en?'No reminders yet. Add one, or make a service program for a group of vehicles.':'لا تذكيرات بعد. أضف تذكيراً أو أنشئ برنامج صيانة لمجموعة مركبات.'):(en?'No reminders match.':'لا تذكيرات مطابقة.')}</td></tr>}
        </tbody></table></div>
    </>}

    {view==='programs'&&programDraft&&<div className="nq-sr-editor">
      <h4>{programDraft.id===null?(en?'New service program':'برنامج صيانة جديد'):(en?'Change program':'تعديل البرنامج')}</h4>
      <div className="nq-sr-fields">
        <label>{en?'Program name':'اسم البرنامج'}<input value={programDraft.name} maxLength={60} placeholder={en?'Bus service':'صيانة الحافلات'} onChange={e=>setProgramDraft({...programDraft,name:e.target.value})}/></label>
        <label>{en?'Applies to':'يُطبَّق على'}<select value={programDraft.target} onChange={e=>setProgramDraft({...programDraft,target:e.target.value})}>
          <option value="all:">{en?'All vehicles':'كل المركبات'}</option>{VEHICLE_CLASSES.map(cls=><option key={cls} value={'class:'+cls}>{en?`Class ${classLabel(cls,'en')}`:`الفئة ${classLabel(cls,'ar')}`}</option>)}
          {programs.groups.map(group=><option key={group.id} value={`group:${group.id}`}>{en?`Group: ${group.name}`:`المجموعة: ${group.name}`}</option>)}</select></label>
      </div>
      {programs.groups.length===0&&<small className="nq-sr-help">{en?'Vehicle groups are made in Configuration > Event rules.':'تُنشأ مجموعات المركبات في الإعدادات > قواعد الأحداث.'}</small>}
      <div className="nq-sr-items">{programDraft.items.map((item,index)=>{const change=(next:Partial<ItemDraft>)=>setProgramDraft({...programDraft,items:programDraft.items.map((old,i)=>i===index?{...old,...next}:old)});
        return <div key={index} className="nq-sr-item">
          <label>{en?'Service':'الخدمة'}{serviceSelect(item.service_type,code=>change(pick(code)))}</label>
          {item.service_type==='CUSTOM'&&<label>{en?'Name':'الاسم'}<input value={item.custom_name} maxLength={60} onChange={e=>change({custom_name:e.target.value})}/></label>}
          <label>{en?'Every (km)':'كل (كم)'}<input type="number" min="0" value={item.interval_km} onChange={e=>change({interval_km:e.target.value})}/></label>
          <label>{en?'Every (months)':'كل (أشهر)'}<input type="number" min="0" value={item.interval_months} onChange={e=>change({interval_months:e.target.value})}/></label>
          <button type="button" className="refresh nq-sr-danger" disabled={programDraft.items.length===1} onClick={()=>setProgramDraft({...programDraft,items:programDraft.items.filter((_,i)=>i!==index)})}>{en?'Remove':'إزالة'}</button>
        </div>;})}</div>
      <button type="button" className="refresh nq-sr-add" onClick={()=>{const used=new Set(programDraft.items.map(i=>i.service_type));const next=services.find(s=>!used.has(s.code))?.code||'CUSTOM';setProgramDraft({...programDraft,items:[...programDraft.items,{custom_name:'',...pick(next)}]});}}>{en?'+ Add a service':'+ إضافة خدمة'}</button>
      <div className="nq-sr-actions"><button type="button" className="primary" disabled={busy} onClick={saveProgram}>{en?'Save program':'حفظ البرنامج'}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>{setProgramDraft(null);setMessage('');}}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}
    {view==='programs'&&!programDraft&&<div className="nq-sr-programs">
      {programs.programs.map(program=><article key={program.id}>
        <header><strong dir="auto">{program.name}</strong><span>{targetText(program,lang)} · {program.vehicles} {en?'vehicles':'مركبة'}</span></header>
        <ul>{program.items.map((item,index)=><li key={index}><span>{serviceText(item,lang)}</span><small>{everyText(item,lang)}</small></li>)}</ul>
        <small className="nq-sr-help">{program.applied_at?(en?`Last applied ${new Date(program.applied_at).toLocaleDateString('en-GB',{timeZone:'Asia/Riyadh'})}`:`آخر تطبيق ${new Date(program.applied_at).toLocaleDateString('ar-SA',{timeZone:'Asia/Riyadh'})}`):(en?'Not applied yet':'لم يُطبَّق بعد')}</small>
        {can&&<footer><button type="button" className="primary" disabled={busy||program.vehicles===0} onClick={()=>applyProgram(program)}>{en?'Apply to vehicles':'تطبيق على المركبات'}</button>
          <RowMenu lang={lang} label={en?`Actions for ${program.name}`:`إجراءات ${program.name}`} items={[{id:'edit',label:en?'Edit':'تعديل',onSelect:()=>{setProgramDraft({id:program.id,name:program.name,target:program.target_kind==='class'?`class:${program.target_class}`:program.target_kind==='group'&&program.group_id!==null?`group:${program.group_id}`:'all:',
            items:program.items.map(item=>({service_type:item.service_type,custom_name:item.custom_name,interval_km:text(item.interval_km),interval_months:text(item.interval_months)}))});setMessage('');}},
            {id:'delete',label:en?'Delete':'حذف',danger:true,onSelect:()=>void removeProgram(program)}]}/></footer>}
      </article>)}
      {programs.programs.length===0&&<p className="nq-sr-help">{en?'A program is a set of services with their intervals (engine oil every 10,000 km, gear oil every 40,000 km…) that you put on all vehicles, a class or a group in one step. A vehicle added to the group later gets it when you apply again.':'البرنامج مجموعة خدمات بفواصلها (زيت المحرك كل 10,000 كم، زيت القير كل 40,000 كم…) تضعها على كل المركبات أو فئة أو مجموعة بخطوة واحدة. المركبة التي تُضاف للمجموعة لاحقاً تأخذه عند التطبيق مجدداً.'}</p>}
    </div>}
  </section>;
}
