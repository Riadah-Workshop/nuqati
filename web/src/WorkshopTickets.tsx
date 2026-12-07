// Workshop Requests as a ticket desk (December 2026). Counters on top, one list with open tickets first, and for the ticket
// in hand: its state, priority, assignee, due day, cost, the driver's shared place, a timeline of everything that happened, and
// notes. A manager can open a ticket himself. Drivers still send requests from the app; each arrives here as a ticket.
// The server is backend/app/features/assistance.py; what is shown is decided in workshopTicketsUi.ts.
import { useEffect, useRef, useState } from 'react';
import { CATEGORIES, PRIORITIES, STATUSES, aboutText, ageText, categoryText, counters, eventText, filterTickets, isOverdue, newTicketProblem, priorityText, riyadhDay, sourceText, statusText,
  type Counters, type Filter, type Lang, type Ticket, type TicketEvent } from './workshopTicketsUi';

type Props = {lang:Lang;companyId:string;companyName:string;canManage:boolean;load:(path:string,options?:RequestInit)=>Promise<unknown>;
  vehicles:{id:number;company_id:number;plate_number:string;make_model:string;assigned_driver_id?:number|null}[];drivers:{id:number;company_id:number;full_name:string;kind?:string}[]};
type Edit = {status:string;priority:string;assignee:string;due:string;cost:string;note:string};
type NewTicket = {vehicle:string;driver:string;category:string;title:string;description:string;priority:string;assignee:string;due:string};

export default function WorkshopTickets({lang,companyId,companyName,canManage,load,vehicles,drivers}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [tickets,setTickets] = useState<Ticket[]|null>(null);
  const [from,setFrom] = useState('');
  const [to,setTo] = useState('');
  const [filter,setFilter] = useState<Filter>({search:'',status:'all',priority:'all',tile:''});
  const [openId,setOpenId] = useState<number|null>(null);
  const [edit,setEdit] = useState<Edit|null>(null);
  const [events,setEvents] = useState<TicketEvent[]>([]);
  const [note,setNote] = useState('');
  const [draft,setDraft] = useState<NewTicket|null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const now = new Date();
  const today = riyadhDay(now);

  useEffect(()=>{
    if(!companyId){setTickets([]);return;}
    let alive=true;
    const query=new URLSearchParams({company_id:companyId});
    if(from)query.set('from_date',from);
    if(to)query.set('to_date',to);
    loader.current(`/api/v1/workshop/assistance/requests?${query}`).then(reply=>{if(alive)setTickets(reply as Ticket[]);}).catch(e=>{if(alive){setTickets([]);setMessage(String(e));}});
    return ()=>{alive=false;};
  },[companyId,from,to,reload]);
  useEffect(()=>{
    if(openId===null){setEvents([]);return;}
    let alive=true;
    loader.current(`/api/v1/workshop/assistance/requests/${openId}/events`).then(reply=>{if(alive)setEvents((reply as {events:TicketEvent[]}).events);}).catch(()=>{if(alive)setEvents([]);});
    return ()=>{alive=false;};
  },[openId,reload]);

  const all = tickets||[];
  const opened = all.find(t=>t.id===openId)||null;
  const counted = counters(all,today);
  const shown = filterTickets(all,filter,today);
  const mineVehicles = vehicles.filter(v=>String(v.company_id)===companyId);
  const mineDrivers = drivers.filter(d=>String(d.company_id)===companyId&&d.kind!=='passenger');
  const knownAssignees = [...new Set(all.map(t=>t.assignee).filter(Boolean))].sort();
  const timeText = (iso:string)=>new Date(iso).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',dateStyle:'medium',timeStyle:'short'});

  const openTicket = (ticket:Ticket)=>{setOpenId(ticket.id);setDraft(null);setNote('');setMessage('');
    setEdit({status:ticket.status,priority:ticket.priority,assignee:ticket.assignee,due:ticket.due_on||'',cost:ticket.cost===null?'':String(Number(ticket.cost)),note:ticket.resolution_note||''});};
  const run = async(work:()=>Promise<unknown>,said:string,after?:()=>void)=>{
    setBusy(true);setMessage('');
    try{await work();after?.();setReload(k=>k+1);setMessage(said);}
    catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };
  const saveTicket = ()=>{
    if(!opened||!edit)return;
    if(edit.cost.trim()!==''&&!(Number(edit.cost)>=0)){setMessage(en?'The cost must be a number.':'التكلفة يجب أن تكون رقماً.');return;}
    const body:Record<string,unknown>={status:edit.status,resolution_note:edit.note,priority:edit.priority,assignee:edit.assignee};
    if(edit.due)body.due_on=edit.due;else body.clear_due=true;
    if(edit.cost.trim()!=='')body.cost=Number(edit.cost);else body.clear_cost=true;
    void run(()=>loader.current(`/api/v1/workshop/assistance/requests/${opened.id}`,{method:'PATCH',body:JSON.stringify(body)}),
      edit.status!==opened.status?(en?'Saved. The driver is told of the new state in his app.':'تم الحفظ. يُبلَّغ السائق بالحالة الجديدة في تطبيقه.'):(en?'Saved.':'تم الحفظ.'));
  };
  const addNote = ()=>{
    if(!opened||!note.trim())return;
    void run(()=>loader.current(`/api/v1/workshop/assistance/requests/${opened.id}/notes`,{method:'POST',body:JSON.stringify({note})}),en?'Note added.':'أضيفت الملاحظة.',()=>setNote(''));
  };
  const draftVehicle = draft?mineVehicles.find(v=>String(v.id)===draft.vehicle):undefined;
  const needsDriver = Boolean(draftVehicle)&&!draftVehicle?.assigned_driver_id;
  const createTicket = ()=>{
    if(!draft)return;
    const problem=newTicketProblem({...draft,needsDriver},lang);
    if(problem){setMessage(problem);return;}
    void run(()=>loader.current('/api/v1/workshop/assistance/requests',{method:'POST',body:JSON.stringify({vehicle_id:Number(draft.vehicle),driver_id:needsDriver?Number(draft.driver):null,category:draft.category,
      title:draft.title,description:draft.description,priority:draft.priority,assignee:draft.assignee,due_on:draft.due||null})}),en?'Ticket opened.':'فُتحت التذكرة.',()=>setDraft(null));
  };
  const tiles:[keyof Counters,string,string][] = [['open','Open','مفتوحة'],['new','New','جديدة'],['working','In progress','قيد التنفيذ'],['awaiting_parts','Awaiting parts','بانتظار القطع'],
    ['at_workshop','At workshop','في الورشة'],['overdue','Overdue','متأخرة'],['resolved','Resolved','تم حلها']];

  if(!companyId)return <section className="panel nq-wt"><div className="nq-selection-empty">{en?'Select a company to see its workshop tickets.':'اختر شركة لعرض تذاكر الورشة.'}</div></section>;
  return <section className="panel nq-wt" dir={en?'ltr':'rtl'}>
    <div className="nq-sr-tiles">{tiles.map(([key,enLabel,arLabel])=><button key={key} type="button" className={`nq-sr-tile is-${key==='overdue'?'overdue':key==='resolved'?'ok':'plainish'}${filter.tile===key?' is-active':''}`}
      aria-pressed={filter.tile===key} onClick={()=>setFilter({...filter,tile:filter.tile===key?'':key})}><strong>{counted[key]}</strong><span>{en?enLabel:arLabel}</span></button>)}</div>
    <div className="nq-sr-bar">
      <div className="nq-wt-filter">
        <input type="search" value={filter.search} placeholder={en?'Search number, driver, plate, issue, assignee':'ابحث بالرقم أو السائق أو اللوحة أو المشكلة أو المسند إليه'} onChange={e=>setFilter({...filter,search:e.target.value})}/>
        <select aria-label={en?'State':'الحالة'} value={filter.status} onChange={e=>setFilter({...filter,status:e.target.value})}><option value="all">{en?'All states':'كل الحالات'}</option>{STATUSES.map(s=><option key={s} value={s}>{statusText(s,lang)}</option>)}</select>
        <select aria-label={en?'Priority':'الأولوية'} value={filter.priority} onChange={e=>setFilter({...filter,priority:e.target.value})}><option value="all">{en?'All priorities':'كل الأولويات'}</option>{PRIORITIES.map(p=><option key={p} value={p}>{priorityText(p,lang)}</option>)}</select>
        <label>{en?'From':'من'}<input type="date" value={from} max={to||undefined} onChange={e=>setFrom(e.target.value)}/></label>
        <label>{en?'To':'إلى'}<input type="date" value={to} min={from||undefined} onChange={e=>setTo(e.target.value)}/></label>
        <span>{shown.length} / {all.length} · {companyName}</span>
      </div>
      {canManage&&!draft&&<button type="button" className="primary" onClick={()=>{setDraft({vehicle:'',driver:'',category:'mechanic',title:'',description:'',priority:'medium',assignee:'',due:''});setOpenId(null);setEdit(null);setMessage('');}}>{en?'New ticket':'تذكرة جديدة'}</button>}
    </div>
    {message&&<div className="notice" role="status">{message}</div>}
    <datalist id="nq-wt-assignees">{knownAssignees.map(name=><option key={name} value={name}/>)}</datalist>

    {draft&&<div className="nq-sr-editor">
      <h4>{en?'New ticket':'تذكرة جديدة'}</h4>
      <div className="nq-sr-fields">
        <label>{en?'Vehicle':'المركبة'}<select value={draft.vehicle} onChange={e=>setDraft({...draft,vehicle:e.target.value,driver:''})}><option value="">{en?'Choose…':'اختر…'}</option>{mineVehicles.map(v=><option key={v.id} value={v.id}>{v.plate_number} — {v.make_model}</option>)}</select></label>
        {needsDriver&&<label>{en?'Driver (the vehicle has none)':'السائق (المركبة بلا سائق)'}<select value={draft.driver} onChange={e=>setDraft({...draft,driver:e.target.value})}><option value="">{en?'Choose…':'اختر…'}</option>{mineDrivers.map(d=><option key={d.id} value={d.id}>{d.full_name}</option>)}</select></label>}
        <label>{en?'Kind of work':'نوع العمل'}<select value={draft.category} onChange={e=>setDraft({...draft,category:e.target.value})}>{CATEGORIES.map(c=><option key={c} value={c}>{categoryText(c,lang)}</option>)}</select></label>
        <label>{en?'Priority':'الأولوية'}<select value={draft.priority} onChange={e=>setDraft({...draft,priority:e.target.value})}>{PRIORITIES.map(p=><option key={p} value={p}>{priorityText(p,lang)}</option>)}</select></label>
        <label>{en?'Assign to':'إسناد إلى'}<input list="nq-wt-assignees" value={draft.assignee} maxLength={120} placeholder={en?'A person or a workshop':'شخص أو ورشة'} onChange={e=>setDraft({...draft,assignee:e.target.value})}/></label>
        <label>{en?'Due day (empty: from the priority)':'يوم الاستحقاق (فارغ: حسب الأولوية)'}<input type="date" min={today} value={draft.due} onChange={e=>setDraft({...draft,due:e.target.value})}/></label>
      </div>
      <label className="nq-wt-wide">{en?'What is it about':'الموضوع'}<input value={draft.title} maxLength={160} onChange={e=>setDraft({...draft,title:e.target.value})}/></label>
      <label className="nq-wt-wide">{en?'Details (optional)':'التفاصيل (اختياري)'}<textarea rows={3} maxLength={2000} value={draft.description} onChange={e=>setDraft({...draft,description:e.target.value})}/></label>
      <small className="nq-sr-help">{en?'The ticket belongs to the vehicle\'s driver: he sees it in his app and is told when its state changes.':'التذكرة تتبع سائق المركبة: يراها في تطبيقه ويُبلَّغ عند تغيّر حالتها.'}</small>
      <div className="nq-sr-actions"><button type="button" className="primary" disabled={busy} onClick={createTicket}>{en?'Open ticket':'فتح التذكرة'}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>{setDraft(null);setMessage('');}}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}

    {opened&&edit&&<div className="nq-sr-editor nq-wt-ticket">
      <header><div><h4>#{opened.id} · {aboutText(opened,lang)}</h4>
        <small>{opened.plate_number||'—'} · {opened.driver_name||'—'} · {categoryText(opened.category,lang)} · {sourceText(opened,lang)} · {timeText(opened.created_at)}</small></div>
        <button type="button" className="refresh" onClick={()=>{setOpenId(null);setEdit(null);}}>{en?'Close':'إغلاق'}</button></header>
      {opened.title&&opened.description&&<p className="nq-wt-text" dir="auto">{opened.description}</p>}
      {opened.latitude!==null&&opened.longitude!==null&&<p className="nq-wt-text">📍 <a href={`https://www.google.com/maps?q=${opened.latitude},${opened.longitude}`} target="_blank" rel="noreferrer">{en?'Open the place the driver shared':'فتح الموقع الذي شاركه السائق'}</a></p>}
      <div className="nq-sr-fields">
        <label>{en?'State':'الحالة'}<select value={edit.status} disabled={!canManage} onChange={e=>setEdit({...edit,status:e.target.value})}>{STATUSES.map(s=><option key={s} value={s}>{statusText(s,lang)}</option>)}</select></label>
        <label>{en?'Priority':'الأولوية'}<select value={edit.priority} disabled={!canManage} onChange={e=>setEdit({...edit,priority:e.target.value})}>{PRIORITIES.map(p=><option key={p} value={p}>{priorityText(p,lang)}</option>)}</select></label>
        <label>{en?'Assigned to':'مسندة إلى'}<input list="nq-wt-assignees" value={edit.assignee} maxLength={120} disabled={!canManage} onChange={e=>setEdit({...edit,assignee:e.target.value})}/></label>
        <label>{en?'Due day':'يوم الاستحقاق'}<input type="date" value={edit.due} disabled={!canManage} onChange={e=>setEdit({...edit,due:e.target.value})}/></label>
        <label>{en?'Cost (SAR)':'التكلفة (ريال)'}<input type="number" min="0" step="0.01" value={edit.cost} disabled={!canManage} onChange={e=>setEdit({...edit,cost:e.target.value})}/></label>
      </div>
      <label className="nq-wt-wide">{en?'Advice / resolution (the driver reads it)':'الملاحظة / الحل (يقرؤها السائق)'}<textarea rows={2} maxLength={2000} value={edit.note} disabled={!canManage} onChange={e=>setEdit({...edit,note:e.target.value})}/></label>
      {canManage&&<div className="nq-sr-actions"><button type="button" className="primary" disabled={busy} onClick={saveTicket}>{busy?(en?'Saving…':'جارٍ الحفظ…'):(en?'Save ticket':'حفظ التذكرة')}</button></div>}
      <h5>{en?'Timeline':'سجل التذكرة'}</h5>
      <ol className="nq-wt-timeline">{events.map(event=><li key={event.id}><time>{timeText(event.created_at)}</time><div><strong>{eventText(event,lang)}</strong>{event.actor_name&&<small> · {event.actor_name}</small>}{event.note&&<p dir="auto">{event.note}</p>}</div></li>)}
        {events.length===0&&<li><div><small>{en?'Nothing was recorded for this ticket before tickets had a timeline.':'لم يُسجَّل لهذه التذكرة شيء قبل إضافة السجل.'}</small></div></li>}</ol>
      {canManage&&<div className="nq-wt-note"><input value={note} maxLength={2000} placeholder={en?'Add a note for your team (the driver does not see it)':'أضف ملاحظة لفريقك (لا يراها السائق)'} onChange={e=>setNote(e.target.value)}/>
        <button type="button" className="refresh" disabled={busy||!note.trim()} onClick={addNote}>{en?'Add note':'إضافة ملاحظة'}</button></div>}
    </div>}

    <div className="table-wrap"><table className="nq-sr-table">
      <thead><tr><th>#</th><th>{en?'Vehicle / driver':'المركبة / السائق'}</th><th>{en?'Issue':'المشكلة'}</th><th>{en?'Priority':'الأولوية'}</th><th>{en?'Assigned to':'مسندة إلى'}</th><th>{en?'Due':'الاستحقاق'}</th><th>{en?'Age':'العمر'}</th><th>{en?'State':'الحالة'}</th><th/></tr></thead>
      <tbody>
        {shown.map(ticket=>{const late=isOverdue(ticket,today);
          return <tr key={ticket.id} className={ticket.id===openId?'is-open':''}>
            <td>#{ticket.id}<small>{timeText(ticket.created_at)}</small></td>
            <td><strong dir="ltr">{ticket.plate_number||'—'}</strong><small>{ticket.driver_name||'—'}</small></td>
            <td dir="auto">{aboutText(ticket,lang)}<small>{categoryText(ticket.category,lang)}{ticket.source!=='driver'?` · ${en?'by a manager':'من مدير'}`:''}</small></td>
            <td><span className={`nq-wt-priority is-${ticket.priority}`}>{priorityText(ticket.priority,lang)}</span></td>
            <td dir="auto">{ticket.assignee||'—'}</td>
            <td>{ticket.due_on||'—'}{late&&<small className="nq-wt-late">{en?'Overdue':'متأخرة'}</small>}</td>
            <td>{ageText(ticket,now,lang)}</td>
            <td><span className={`nq-sr-state is-${ticket.status==='resolved'?'ok':ticket.status==='cancelled'?'unknown':late?'overdue':'due_soon'}`}>{statusText(ticket.status,lang)}</span></td>
            <td><button type="button" className="refresh" onClick={()=>openTicket(ticket)}>{en?'Open':'فتح'}</button></td>
          </tr>;})}
        {shown.length===0&&<tr><td colSpan={9}>{tickets===null?(en?'Loading…':'جارٍ التحميل…'):all.length===0?(en?'No tickets yet. Drivers send requests from the app; a manager can open one with "New ticket".':'لا تذاكر بعد. يرسل السائقون الطلبات من التطبيق، ويمكن للمدير فتح تذكرة من «تذكرة جديدة».'):(en?'No tickets match.':'لا تذاكر مطابقة.')}</td></tr>}
      </tbody></table></div>
  </section>;
}
