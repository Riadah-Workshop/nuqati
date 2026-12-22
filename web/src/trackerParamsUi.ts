// A tracker's parameters and inputs (Vehicles > GPS hardware devices): wording and small rules, kept apart from the screen so they
// are tested on their own (web/tests/trackerParams.test.ts). No imports on purpose. The server side is backend/app/tracker_params.py.
type Lang = 'en'|'ar';
export type Parameter = {key:string;group:string;name_en:string;name_ar:string;kind:string;value:unknown;text:string;recorded_at:string};
export type InputState = {number:number;on:boolean;recorded_at:string;role:string};
export type InputSettings = {ignition_source:string;ignition_resolved:string;panic_input:string;panic_resolved:number|null;first_input:number};
export type Candidate = {source:string;records:number;moving_records:number;on_while_moving_pct:number|null;off_records:number;qualifies:boolean};

const GROUPS:Record<string,[string,string]> = {
  position:['Position','الموقع'], power:['Power and battery','الكهرباء والبطارية'], io:['Inputs and outputs','المداخل والمخارج'],
  status:['Status','الحالة'], network:['Network','الشبكة'], counters:['Counters','العدادات'], driving:['Driving and alarms','القيادة والإنذارات'],
  other:['Other parameters','معاملات أخرى'],
};
export function groupLabel(group:string,lang:Lang):string{ const g=GROUPS[group]||GROUPS.other; return lang==='en'?g[0]:g[1]; }

/** The parameters in the order the server sent them, cut into their groups. */
export function grouped(parameters:Parameter[]):{group:string;items:Parameter[]}[]{
  const out:{group:string;items:Parameter[]}[]=[];
  for(const p of parameters){
    const last=out[out.length-1];
    if(last&&last.group===p.group)last.items.push(p); else out.push({group:p.group,items:[p]});
  }
  return out;
}

/** A value in the reader's language: the server sends 'on', 'off', 'unknown' and 'no fix' in English. */
export function valueText(p:{kind:string;text:string},lang:Lang):string{
  if(lang==='en')return p.text;
  const words:Record<string,string>={on:'يعمل',off:'متوقف',unknown:'غير معروف','no fix':'لا يوجد تحديد موقع'};
  return words[p.text]??p.text;
}

/** How an ignition source is called: 'tracker', 'power', 'movement', 'auto' or 'input:<n>'. */
export function sourceLabel(source:string,lang:Lang):string{
  const en=lang==='en';
  if(source.startsWith('input:'))return en?`Input ${source.slice(6)}`:`المدخل ${source.slice(6)}`;
  if(source==='tracker')return en?'Tracker\u2019s own ignition signal':'إشارة التشغيل من الجهاز نفسه';
  if(source==='power')return en?'Vehicle voltage':'جهد المركبة';
  if(source==='movement')return en?'Movement (no ignition signal)':'الحركة (بلا إشارة تشغيل)';
  return en?'Automatic':'تلقائي';
}

/** The inputs to offer in the two lists: the tracker's first four, and any other it has sent or that is chosen now. */
export function inputChoices(settings:InputSettings,inputs:InputState[]):number[]{
  const all=new Set<number>();
  for(let n=settings.first_input;n<settings.first_input+4;n++)all.add(n);
  inputs.forEach(i=>all.add(i.number));
  if(settings.ignition_source.startsWith('input:'))all.add(Number(settings.ignition_source.slice(6)));
  if(/^\d+$/.test(settings.panic_input))all.add(Number(settings.panic_input));
  return [...all].sort((a,b)=>a-b);
}

/** What "automatic" means for this device now, said in words beside the list. */
export function automaticMeans(settings:InputSettings,lang:Lang):{ignition:string;panic:string}{
  const en=lang==='en';
  return {ignition:sourceLabel(settings.ignition_resolved,lang),
    panic:settings.panic_resolved===null?(en?'none':'لا يوجد'):(en?`Input ${settings.panic_resolved}`:`المدخل ${settings.panic_resolved}`)};
}

/** What the ignition check found, in a sentence. */
export function checkVerdict(found:{choice:string|null;moving_records:number;current:string},lang:Lang):string{
  const en=lang==='en';
  if(found.choice===null)return en
    ?`Not enough driving yet to judge (${found.moving_records} records while moving; at least 20 are needed). Drive the vehicle and check again.`
    :`لا توجد قيادة كافية للحكم بعد (${found.moving_records} سجل أثناء الحركة، والمطلوب ٢٠ على الأقل). قُد المركبة ثم أعد الفحص.`;
  if(found.choice==='movement')return en
    ?'No signal follows the driving: the ignition wire is not connected to this tracker. Trips are made from movement.'
    :'لا توجد إشارة تتبع القيادة: سلك التشغيل غير موصول بهذا الجهاز. تُنشأ الرحلات من الحركة.';
  return en?`The ignition is: ${sourceLabel(found.choice,lang)}.`:`التشغيل هو: ${sourceLabel(found.choice,lang)}.`;
}

/** An input or output that changed during a trip (Historical Tracking). */
export function inputEventLabel(e:{kind:string;number:number;on:boolean;role:string},lang:Lang):string{
  const en=lang==='en';
  const what=e.role==='panic'?(en?'Panic button':'زر الطوارئ'):e.role==='ignition'?(en?'Ignition':'التشغيل')
    :e.kind==='output'?(en?`Output ${e.number}`:`المخرج ${e.number}`):(en?`Input ${e.number}`:`المدخل ${e.number}`);
  return `${what}: ${e.on?(en?'on':'يعمل'):(en?'off':'متوقف')}`;
}
