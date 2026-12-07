// Workshop requests as tickets (December 2026): what the Workshop Requests page shows and checks. No React here
// (tests/workshopTickets.test.ts). The rules are the server's (backend/app/workshop_tickets_logic.py).
export type Lang = 'en'|'ar';
export type Ticket = {id:number;company_id:number;driver_id:number|null;vehicle_id:number|null;driver_name:string|null;plate_number:string|null;category:string;title:string;description:string;
  latitude:number|null;longitude:number|null;status:string;resolution_note:string;priority:string;assignee:string;due_on:string|null;cost:number|string|null;source:string;
  opened_by_name:string|null;reminder_id:number|null;resolved_at:string|null;created_at:string;updated_at:string};
export type TicketEvent = {id:number;actor_name:string;kind:string;from_value:string;to_value:string;note:string;created_at:string};

export const STATUSES = ['new','assigned','in_progress','awaiting_parts','at_workshop','resolved','cancelled'] as const;
export const PRIORITIES = ['critical','high','medium','low'] as const;
export const CATEGORIES = ['mechanic','electrician','towing','manager'] as const;
const CLOSED = new Set(['resolved','cancelled']);
const STATUS_WORDS:Record<string,[string,string]> = {new:['New','جديد'],assigned:['Assigned','تم الإسناد'],in_progress:['In progress','قيد التنفيذ'],awaiting_parts:['Awaiting parts','بانتظار القطع'],
  at_workshop:['At workshop','في الورشة'],resolved:['Resolved','تم الحل'],cancelled:['Cancelled','ملغي']};
const PRIORITY_WORDS:Record<string,[string,string]> = {critical:['Critical','حرجة'],high:['High','عالية'],medium:['Medium','متوسطة'],low:['Low','منخفضة']};
const CATEGORY_WORDS:Record<string,[string,string]> = {manager:['Manager','المدير'],mechanic:['Mechanic','ميكانيكي'],electrician:['Electrician','كهربائي'],towing:['Towing','سطحة']};
const pick = (words:Record<string,[string,string]>,key:string,lang:Lang)=>words[key]?.[lang==='en'?0:1]||key;
export const statusText = (status:string,lang:Lang)=>pick(STATUS_WORDS,status,lang);
export const priorityText = (priority:string,lang:Lang)=>pick(PRIORITY_WORDS,priority,lang);
export const categoryText = (category:string,lang:Lang)=>pick(CATEGORY_WORDS,category,lang);
export const isOpen = (ticket:Pick<Ticket,'status'>)=>!CLOSED.has(ticket.status);

// Today in Riyadh as YYYY-MM-DD: due days are Saudi days, wherever the browser is.
export const riyadhDay = (now:Date)=>new Date(now.getTime()+3*3600*1000).toISOString().slice(0,10);
export const isOverdue = (ticket:Pick<Ticket,'status'|'due_on'>,today:string)=>isOpen(ticket)&&Boolean(ticket.due_on)&&String(ticket.due_on)<today;

// "3 h", "2 d": how long an open ticket has been open, or how long a closed one took.
export function ageText(ticket:Pick<Ticket,'created_at'|'resolved_at'|'status'>,now:Date,lang:Lang){
  const end=CLOSED.has(ticket.status)&&ticket.resolved_at?new Date(ticket.resolved_at).getTime():now.getTime();
  const minutes=Math.max(0,Math.round((end-new Date(ticket.created_at).getTime())/60000));
  const en=lang==='en';
  if(minutes<60)return `${minutes} ${en?'min':'د'}`;
  if(minutes<48*60)return `${Math.round(minutes/60)} ${en?'h':'س'}`;
  return `${Math.round(minutes/1440)} ${en?'d':'ي'}`;
}
// What the ticket is about, in one line: its title, else what the driver wrote, else the kind of help asked for.
export const aboutText = (ticket:Pick<Ticket,'title'|'description'|'category'>,lang:Lang)=>ticket.title||ticket.description||categoryText(ticket.category,lang);
export function sourceText(ticket:Pick<Ticket,'source'|'opened_by_name'|'driver_name'>,lang:Lang){
  const en=lang==='en';
  if(ticket.source==='reminder')return en?`From a service reminder · ${ticket.opened_by_name||''}`:`من تذكير صيانة · ${ticket.opened_by_name||''}`;
  if(ticket.source==='manager')return en?`Opened by ${ticket.opened_by_name||'a manager'}`:`فتحها ${ticket.opened_by_name||'مدير'}`;
  return en?`Sent by the driver${ticket.driver_name?` ${ticket.driver_name}`:''}`:`أرسلها السائق${ticket.driver_name?` ${ticket.driver_name}`:''}`;
}

export type Counters = {open:number;new:number;working:number;awaiting_parts:number;at_workshop:number;resolved:number;overdue:number};
export function counters(tickets:Pick<Ticket,'status'|'due_on'>[],today:string):Counters{
  const out:Counters={open:0,new:0,working:0,awaiting_parts:0,at_workshop:0,resolved:0,overdue:0};
  for(const ticket of tickets){
    if(isOpen(ticket))out.open+=1;
    if(ticket.status==='new')out.new+=1;
    if(ticket.status==='assigned'||ticket.status==='in_progress')out.working+=1;
    if(ticket.status==='awaiting_parts')out.awaiting_parts+=1;
    if(ticket.status==='at_workshop')out.at_workshop+=1;
    if(ticket.status==='resolved')out.resolved+=1;
    if(isOverdue(ticket,today))out.overdue+=1;
  }
  return out;
}
export type Filter = {search:string;status:string;priority:string;tile:''|keyof Counters};
const TILE:Record<string,(t:Pick<Ticket,'status'|'due_on'>,today:string)=>boolean> = {
  open:t=>isOpen(t),new:t=>t.status==='new',working:t=>t.status==='assigned'||t.status==='in_progress',awaiting_parts:t=>t.status==='awaiting_parts',
  at_workshop:t=>t.status==='at_workshop',resolved:t=>t.status==='resolved',overdue:(t,today)=>isOverdue(t,today)};
const RANK:Record<string,number> = {critical:0,high:1,medium:2,low:3};
// The list: what the filters leave, open tickets first, then by priority, then the oldest first.
export function filterTickets(tickets:Ticket[],filter:Filter,today:string){
  const needle=filter.search.trim().toLowerCase();
  return tickets.filter(t=>(filter.status==='all'||t.status===filter.status)&&(filter.priority==='all'||t.priority===filter.priority)&&(!filter.tile||TILE[filter.tile](t,today))
    &&(!needle||[String(t.id),t.driver_name||'',t.plate_number||'',t.title,t.description,t.assignee,t.category].some(part=>part.toLowerCase().includes(needle))))
    .sort((a,b)=>Number(!isOpen(a))-Number(!isOpen(b))||(RANK[a.priority]??9)-(RANK[b.priority]??9)||(isOpen(a)?a.id-b.id:b.id-a.id));
}

// One line of the timeline in words.
export function eventText(event:Pick<TicketEvent,'kind'|'from_value'|'to_value'>,lang:Lang){
  const en=lang==='en';
  const to=event.to_value, from=event.from_value;
  switch(event.kind){
    case 'opened':return en?'Ticket opened':'فُتحت التذكرة';
    case 'status':return en?`State: ${statusText(from,lang)} → ${statusText(to,lang)}`:`الحالة: ${statusText(from,lang)} ← ${statusText(to,lang)}`;
    case 'priority':return en?`Priority: ${priorityText(from,lang)} → ${priorityText(to,lang)}`:`الأولوية: ${priorityText(from,lang)} ← ${priorityText(to,lang)}`;
    case 'assign':return to?(en?`Assigned to ${to}`:`أُسندت إلى ${to}`):(en?'Assignee removed':'أُزيل الإسناد');
    case 'due':return to?(en?`Due day: ${to}`:`يوم الاستحقاق: ${to}`):(en?'Due day removed':'أُزيل يوم الاستحقاق');
    case 'cost':return to?(en?`Cost: ${to} SAR`:`التكلفة: ${to} ريال`):(en?'Cost removed':'أُزيلت التكلفة');
    case 'note':return en?'Note':'ملاحظة';
    default:return event.kind;
  }
}
// Why a new ticket cannot be opened, or ''.
export function newTicketProblem(draft:{vehicle:string;driver:string;needsDriver:boolean;title:string;description:string},lang:Lang){
  const en=lang==='en';
  if(!draft.vehicle)return en?'Choose the vehicle.':'اختر المركبة.';
  if(draft.needsDriver&&!draft.driver)return en?'This vehicle has no driver: choose the driver the ticket is for.':'هذه المركبة بلا سائق: اختر السائق المعني بالتذكرة.';
  if(!draft.title.trim()&&!draft.description.trim())return en?'Say what the ticket is about.':'اكتب موضوع التذكرة.';
  return '';
}
