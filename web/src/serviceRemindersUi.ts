// Service reminders and service programs (December 2026): what the Maintenance Alerts > Reminders screen shows and checks.
// No React here (tests/serviceReminders.test.ts). The server computes every state and day (backend/app/service_reminders_logic.py).
export type Lang = 'en'|'ar';
export type State = 'OVERDUE'|'DUE_SOON'|'OK'|'UNKNOWN';
export type Reminder = {id:number;vehicle_id:number;plate:string;make_model:string;service_type:string;custom_name:string;name_en:string;name_ar:string;
  interval_km:number|null;interval_months:number|null;last_service_km:number;last_service_on:string|null;warning_before_km:number;warning_before_days:number;
  odometer_km:number|null;core:boolean;program_id:number|null;program_name:string|null;next_due_km:number|null;remaining_km:number|null;due_on:string|null;
  days_left:number|null;forecast_on:string|null;expected_on:string|null;status:State;used:number|null};
export type Service = {code:string;en:string;ar:string;core:boolean};
export type ProgramItem = {service_type:string;custom_name:string;interval_km:number|null;interval_months:number|null;warning_before_km:number;warning_before_days:number;name_en?:string;name_ar?:string};
export type Program = {id:number;name:string;target_kind:'all'|'class'|'group';target_class:string|null;group_id:number|null;group_name:string|null;applied_at:string|null;items:ProgramItem[];vehicles:number};

const n = (value:number)=>Math.round(value).toLocaleString('en-US');
export const stateText = (state:State,lang:Lang)=>(({OVERDUE:['Overdue','متأخرة'],DUE_SOON:['Due soon','قريبة'],OK:['OK','سليمة'],UNKNOWN:['Needs odometer','تحتاج قراءة العداد']} as const)[state][lang==='en'?0:1]);
export const serviceText = (item:{name_en?:string;name_ar?:string;service_type:string},lang:Lang)=>(lang==='en'?item.name_en:item.name_ar)||item.service_type;

// Usual starting intervals offered when a service is picked: [km, months]. A starting point to edit, not a manufacturer's schedule.
export const SUGGESTED:Record<string,[number|null,number|null]> = {
  ENGINE_OIL:[5000,6],OIL_FILTER:[5000,6],TRANSMISSION_OIL:[40000,24],DIFFERENTIAL_OIL:[40000,24],AIR_FILTER:[20000,12],CABIN_FILTER:[15000,12],
  FUEL_FILTER:[40000,24],SPARK_PLUGS:[60000,null],BRAKE_PADS:[30000,null],BRAKE_FLUID:[40000,24],COOLANT:[60000,36],POWER_STEERING_FLUID:[60000,36],
  BATTERY:[null,24],TYRES:[60000,null],TYRE_ROTATION:[10000,null],WHEEL_ALIGNMENT:[20000,12],TIMING_BELT:[100000,60],AC_SERVICE:[null,12],
  WIPERS:[null,12],GENERAL_INSPECTION:[10000,6],CUSTOM:[null,12],
};

// "every 10,000 km or 6 months"
export function everyText(item:{interval_km:number|null;interval_months:number|null},lang:Lang){
  const en=lang==='en';
  const parts:string[]=[];
  if(item.interval_km)parts.push(`${n(item.interval_km)} ${en?'km':'كم'}`);
  if(item.interval_months)parts.push(en?`${item.interval_months} ${item.interval_months===1?'month':'months'}`:`${item.interval_months} شهر`);
  return parts.length?`${en?'every':'كل'} ${parts.join(en?' or ':' أو ')}`:'—';
}
// What is left, in the words of the nearer limit: "1,200 km left", "in 12 days", "300 km over", "8 days late".
export function leftText(item:Pick<Reminder,'remaining_km'|'days_left'|'status'>,lang:Lang){
  const en=lang==='en';
  const km=item.remaining_km, days=item.days_left;
  const kmText=km===null?'':km<=0?(en?`${n(-km)} km over`:`تجاوزت ${n(-km)} كم`):(en?`${n(km)} km left`:`باقي ${n(km)} كم`);
  const dayText=days===null?'':days<0?(en?`${-days} ${days===-1?'day':'days'} late`:`متأخرة ${-days} يوم`):days===0?(en?'due today':'مستحقة اليوم'):(en?`in ${days} ${days===1?'day':'days'}`:`بعد ${days} يوم`);
  if(!kmText&&!dayText)return en?'Enter the odometer':'أدخل قراءة العداد';
  return [kmText,dayText].filter(Boolean).join(' · ');
}
export function lastText(item:Pick<Reminder,'interval_km'|'last_service_km'|'last_service_on'>,lang:Lang){
  const parts:string[]=[];
  if(item.interval_km)parts.push(`${n(item.last_service_km)} ${lang==='en'?'km':'كم'}`);
  if(item.last_service_on)parts.push(item.last_service_on);
  return parts.join(' · ')||'—';
}
export function targetText(program:Pick<Program,'target_kind'|'target_class'|'group_name'|'group_id'>,lang:Lang){
  const en=lang==='en';
  if(program.target_kind==='class')return en?`Class ${program.target_class}`:`الفئة ${program.target_class}`;
  if(program.target_kind==='group')return program.group_id===null?(en?'Its group was deleted':'حُذفت مجموعته'):(en?`Group: ${program.group_name||''}`:`المجموعة: ${program.group_name||''}`);
  return en?'All vehicles':'كل المركبات';
}

export type Filter = {search:string;state:'all'|State;vehicle:string};
export function filterReminders(items:Reminder[],filter:Filter){
  const needle=filter.search.trim().toLowerCase();
  return items.filter(item=>(filter.state==='all'||item.status===filter.state)&&(!filter.vehicle||String(item.vehicle_id)===filter.vehicle)
    &&(!needle||item.plate.toLowerCase().includes(needle)||(item.make_model||'').toLowerCase().includes(needle)||item.name_en.toLowerCase().includes(needle)||item.name_ar.includes(needle)||(item.program_name||'').toLowerCase().includes(needle)));
}

export type Draft = {service_type:string;custom_name:string;interval_km:string;interval_months:string};
// Why this reminder or program line cannot be saved, or ''. The same limits as the server's.
export function intervalProblem(draft:Draft,core:boolean,lang:Lang){
  const en=lang==='en';
  const km=draft.interval_km.trim()===''?null:Number(draft.interval_km), months=draft.interval_months.trim()===''?null:Number(draft.interval_months);
  if(!draft.service_type)return en?'Choose the service.':'اختر الخدمة.';
  if(draft.service_type==='CUSTOM'&&!draft.custom_name.trim())return en?'Give the service a name.':'أدخل اسم الخدمة.';
  if((km!==null&&!Number.isFinite(km))||(months!==null&&!Number.isFinite(months)))return en?'Intervals must be numbers.':'الفواصل يجب أن تكون أرقاماً.';
  if(!(km&&km>0)&&!(months&&months>0))return en?'Set an interval in km, in months, or both.':'حدد الفاصل بالكيلومتر أو بالأشهر أو بكليهما.';
  if(core&&!(km&&km>0))return en?'This service needs an interval in km (the driver app follows it by distance).':'هذه الخدمة تحتاج فاصلاً بالكيلومتر (تطبيق السائق يتابعها بالمسافة).';
  if(km&&(km<100||km>500000))return en?'The km interval must be between 100 and 500,000.':'فاصل الكيلومتر بين 100 و500,000.';
  if(months&&(months<1||months>120||!Number.isInteger(months)))return en?'The months interval must be a whole number from 1 to 120.':'فاصل الأشهر عدد صحيح من 1 إلى 120.';
  return '';
}
export const numberOrNull = (text:string)=>text.trim()===''||!(Number(text)>0)?null:Number(text);
