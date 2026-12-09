// Event rules at three levels (December 2026): what the "Event rules" tab shows and checks. No React here (tests/eventRules.test.ts).
// The server decides which rule judges a vehicle (backend/app/event_rules_logic.py): the vehicle's own exception, else its group's
// rule, else its class (motorcycle, light vehicle, medium truck, heavy truck, bus), else the company's default.
import type { VehicleClass } from './vehicleClasses.ts';
export type Lang = 'en'|'ar';
export type Source = 'vehicle'|'group'|'class'|'company';
export type RuleValues = {speeding_kmh:number;harsh_accel_ms2:number;harsh_brake_ms2:number;aggressive_accel_ms2:number;aggressive_brake_ms2:number};
export type Rule = RuleValues&{enabled:Record<string,boolean>|null};
export type Group = {id:number;name:string;vehicles:number;rule:Rule|null};
export type RuleVehicle = {id:number;plate:string;make_model:string;vehicle_class:VehicleClass;group_id:number|null;source:Source;values:RuleValues;enabled:Record<string,boolean>;rule:Rule|null};
export type VehicleType = 'motorcycle'|'light'|'medium'|'heavy'|'bus';
export const VEHICLE_TYPES:VehicleType[] = ['motorcycle','light','medium','heavy','bus'];
export type Sensitivity = 'low'|'normal'|'high';

export const DRIVING_KINDS = ['speeding','excessive_speeding','harsh_acceleration','excessive_harsh_acceleration','harsh_braking','excessive_harsh_braking','harsh_cornering'] as const;
const KIND_WORDS:Record<string,[string,string]> = {
  speeding:['Speeding','تجاوز السرعة'],excessive_speeding:['Aggressive speeding','تجاوز السرعة الشديد'],
  harsh_acceleration:['Harsh acceleration','التسارع العنيف'],excessive_harsh_acceleration:['Aggressive acceleration','التسارع الشديد جداً'],
  harsh_braking:['Harsh braking','الفرملة العنيفة'],excessive_harsh_braking:['Aggressive braking','الفرملة الشديدة جداً'],
  harsh_cornering:['Harsh cornering','الانعطاف الحاد'],
};
export const kindText = (kind:string,lang:Lang)=>KIND_WORDS[kind]?.[lang==='en'?0:1]||kind;

// Ready-made sensitivity. Harsh acceleration and braking in m/s2; "aggressive" is one and a half times the harsh value, as the server
// does when none is given. A heavier vehicle is judged at a lower value: it needs longer to stop and rolls sooner. Normal for a
// light vehicle is the value the company default started with (3.0 m/s2, about 0.31 g). Higher sensitivity = lower value = more events.
// The speed limit is the company's policy, so a preset never changes it.
// A medium truck sits between light and heavy. A bus is judged gentlest (standing passengers). A motorcycle speeds up and stops
// faster than a car in normal riding, so its values are higher. These are Nuqati's own starting points: tune them after a week or two
// of real trips.
const HARSH:Record<VehicleType,Record<Sensitivity,number>> = {motorcycle:{low:4.0,normal:3.4,high:2.8},light:{low:3.6,normal:3.0,high:2.5},
  medium:{low:3.2,normal:2.7,high:2.2},heavy:{low:2.9,normal:2.4,high:2.0},bus:{low:2.5,normal:2.1,high:1.8}};
export const SENSITIVITIES:Sensitivity[] = ['low','normal','high'];
const round1 = (n:number)=>Math.round(n*10)/10;
export function presetValues(type:VehicleType,level:Sensitivity){
  const harsh=HARSH[type][level];
  return {harsh_accel_ms2:harsh,harsh_brake_ms2:harsh,aggressive_accel_ms2:round1(harsh*1.5),aggressive_brake_ms2:round1(harsh*1.5)};
}
// Which preset these values are, or 'custom' when they are someone's own numbers.
export function matchPreset(type:VehicleType,v:Pick<RuleValues,'harsh_accel_ms2'|'harsh_brake_ms2'|'aggressive_accel_ms2'|'aggressive_brake_ms2'>):Sensitivity|'custom'{
  const near=(a:number,b:number)=>Math.abs(a-b)<0.03;
  for(const level of SENSITIVITIES){
    const p=presetValues(type,level);
    if(near(v.harsh_accel_ms2,p.harsh_accel_ms2)&&near(v.harsh_brake_ms2,p.harsh_brake_ms2)&&near(v.aggressive_accel_ms2,p.aggressive_accel_ms2)&&near(v.aggressive_brake_ms2,p.aggressive_brake_ms2))return level;
  }
  return 'custom';
}
export const sensitivityText = (level:Sensitivity|'custom',lang:Lang)=>(({low:['Low','منخفضة'],normal:['Normal','عادية'],high:['High','عالية'],custom:['Custom','مخصصة']} as const)[level][lang==='en'?0:1]);
export const typeOfClass = (cls:string):VehicleType=>(({MC:'motorcycle',LV:'light',MT:'medium',HV:'heavy',BU:'bus'} as Record<string,VehicleType>)[cls]||'light');
export const typeText = (type:VehicleType,lang:Lang)=>(({motorcycle:['Motorcycle','دراجة نارية'],light:['Light','خفيفة'],medium:['Medium truck','شاحنة متوسطة'],heavy:['Heavy truck','شاحنة ثقيلة'],bus:['Bus','حافلة']} as const)[type][lang==='en'?0:1]);
// Which type's preset these values are (for a group's rule, which has no class of its own); light when they are someone's own numbers.
export const typeOfValues = (v:Pick<RuleValues,'harsh_accel_ms2'|'harsh_brake_ms2'|'aggressive_accel_ms2'|'aggressive_brake_ms2'>):VehicleType=>VEHICLE_TYPES.find(type=>matchPreset(type,v)!=='custom')||'light';

// The screen shows acceleration in km/h per second; the server keeps m/s2.
export const toKmhs = (ms2:number)=>round1(ms2*3.6);
export const fromKmhs = (kmhs:number)=>Math.round(kmhs/3.6*1000)/1000;

export function sourceText(source:Source,lang:Lang,groupName='',cls=''){
  const en=lang==='en';
  if(source==='vehicle')return en?'Its own exception':'استثناء خاص بها';
  if(source==='group')return en?`Group: ${groupName}`:`المجموعة: ${groupName}`;
  if(source==='class')return en?`Class ${cls}`:`الفئة ${cls}`;
  return en?'Company default':'قيم الشركة';
}

// Why this rule cannot be saved, or '' when it can. The same limits as the server's.
export function ruleProblem(v:RuleValues,lang:Lang){
  const en=lang==='en';
  const all=[v.speeding_kmh,v.harsh_accel_ms2,v.harsh_brake_ms2,v.aggressive_accel_ms2,v.aggressive_brake_ms2];
  if(all.some(n=>!Number.isFinite(n)))return en?'Fill in all five values.':'أدخل القيم الخمس كلها.';
  if(v.speeding_kmh<20||v.speeding_kmh>200)return en?'Speed limit: 20 to 200 km/h.':'حد السرعة: من 20 إلى 200 كم/س.';
  if(v.harsh_accel_ms2<1||v.harsh_accel_ms2>10||v.harsh_brake_ms2<1||v.harsh_brake_ms2>10)return en?'Harsh acceleration and braking: 3.6 to 36 km/h/s.':'التسارع والفرملة العنيفان: من 3.6 إلى 36 كم/س/ث.';
  if(v.aggressive_accel_ms2>20||v.aggressive_brake_ms2>20)return en?'Aggressive values: at most 72 km/h/s.':'القيم الشديدة: 72 كم/س/ث كحد أقصى.';
  if(v.aggressive_accel_ms2<=v.harsh_accel_ms2||v.aggressive_brake_ms2<=v.harsh_brake_ms2)return en?'An aggressive value must be higher than its harsh value.':'القيمة الشديدة يجب أن تكون أعلى من القيمة العنيفة.';
  return '';
}

// "80 km/h · 8.6 / 8.6 km/h/s": one line for a card or a table cell.
export function valuesLine(v:RuleValues,lang:Lang){
  return `${v.speeding_kmh} ${lang==='en'?'km/h':'كم/س'} · ${toKmhs(v.harsh_accel_ms2).toFixed(1)} / ${toKmhs(v.harsh_brake_ms2).toFixed(1)} ${lang==='en'?'km/h/s':'كم/س/ث'}`;
}
// The events a rule switches off, in words; '' when it switches none.
export function offLine(enabled:Record<string,boolean>|null|undefined,lang:Lang){
  const off=DRIVING_KINDS.filter(kind=>enabled?.[kind]===false).map(kind=>kindText(kind,lang));
  return off.length?`${lang==='en'?'Off':'متوقف'}: ${off.join(lang==='en'?', ':'، ')}`:'';
}
// How many vehicles each level judges.
export function countBySource(vehicles:Pick<RuleVehicle,'source'>[]){
  const out:Record<Source,number>={vehicle:0,group:0,class:0,company:0};
  for(const vehicle of vehicles)out[vehicle.source]+=1;
  return out;
}
// The vehicles a search box leaves: by plate, model or group name.
export function searchVehicles<T extends Pick<RuleVehicle,'plate'|'make_model'|'group_id'>>(vehicles:T[],text:string,groups:Pick<Group,'id'|'name'>[]){
  const needle=text.trim().toLowerCase();
  if(!needle)return vehicles;
  const names=new Map(groups.map(group=>[group.id,group.name.toLowerCase()]));
  return vehicles.filter(v=>v.plate.toLowerCase().includes(needle)||(v.make_model||'').toLowerCase().includes(needle)||(v.group_id!==null&&(names.get(v.group_id)||'').includes(needle)));
}
