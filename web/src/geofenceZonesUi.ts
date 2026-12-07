// Geofence types, the longest visit and the import sheet (December 2026): what is shown and how it is worded. No React here, so
// it is tested directly (tests/geofenceZones.test.ts). The server rules are backend/app/geofence_zone_logic.py.
export type Lang = 'en'|'ar';
export type ZoneKind = 'customer'|'depot'|'workshop'|'fuel'|'restricted'|'other'|'custom';
export type KindedZone = {kind?:string|null;kind_label?:string|null;mode:string;max_visit_minutes?:number|null};

// key: [English, Arabic, colour, icon]
const KIND_WORDS:Record<ZoneKind,[string,string,string,string]> = {
  customer:['Customer','عميل','#4da3ff','🏢'],
  depot:['Depot','مستودع','#3ac6a4','🏭'],
  workshop:['Workshop','ورشة','#f6ad55','🔧'],
  fuel:['Fuel','وقود','#c792ea','⛽'],
  restricted:['Restricted','محظورة','#ea654f','⛔'],
  other:['Other','أخرى','#9fb4c2','📍'],
  custom:['Own type','نوع خاص','#e5c07b','🏷️'],
};
export const ZONE_KINDS = Object.keys(KIND_WORDS) as ZoneKind[];

/** A zone saved before types existed is "restricted" when its mode is, otherwise "other" (the server says the same). */
export function zoneKind(zone:KindedZone):ZoneKind{
  if(zone.kind&&(ZONE_KINDS as string[]).includes(zone.kind))return zone.kind as ZoneKind;
  return zone.mode==='restricted'?'restricted':'other';
}
export const kindColour = (kind:string)=>(KIND_WORDS[kind as ZoneKind]||KIND_WORDS.other)[2];
export const kindIcon = (kind:string)=>(KIND_WORDS[kind as ZoneKind]||KIND_WORDS.other)[3];
export const zoneColour = (zone:KindedZone)=>kindColour(zoneKind(zone));
/** "Customer"; a company's own type shows the name it was given. */
export function kindText(kind:string,label:string|null|undefined,lang:Lang){
  if(kind==='custom'&&label&&label.trim())return label.trim();
  const words=KIND_WORDS[kind as ZoneKind]||KIND_WORDS.other;
  return lang==='en'?words[0]:words[1];
}
export const zoneKindText = (zone:KindedZone,lang:Lang)=>kindText(zoneKind(zone),zone.kind_label,lang);

/** The types in use with how many zones each has, in the fixed order; for the filter. */
export function kindCounts<T extends KindedZone>(zones:T[]):{kind:ZoneKind;count:number}[]{
  return ZONE_KINDS.map(kind=>({kind,count:zones.filter(zone=>zoneKind(zone)===kind).length})).filter(row=>row.count>0);
}
export function filterZones<T extends KindedZone>(zones:T[],kind:string):T[]{
  return kind?zones.filter(zone=>zoneKind(zone)===kind):zones;
}

/** "45 min", "2 h", "1 h 30 min", "2 d" (a limit, so no seconds). Empty when there is none. */
export function limitText(minutes:number|null|undefined,lang:Lang){
  if(!minutes)return '';
  const en=lang==='en', days=Math.floor(minutes/1440), hours=Math.floor((minutes%1440)/60), rest=minutes%60;
  const parts:string[]=[];
  if(days)parts.push(en?`${days} d`:`${days} ي`);
  if(hours)parts.push(en?`${hours} h`:`${hours} س`);
  if(rest)parts.push(en?`${rest} min`:`${rest} د`);
  return parts.join(' ');
}
/** What is wrong with a typed longest visit, or ''. Empty means no limit. */
export function limitProblem(value:string,lang:Lang){
  const text=value.trim();
  if(!text)return '';
  const number=Number(text);
  if(!Number.isInteger(number)||number<5||number>43200)return lang==='en'?'The longest visit is whole minutes from 5 to 43200 (30 days), or empty.':'أطول زيارة بالدقائق الكاملة من 5 إلى 43200 (30 يوماً) أو فارغة.';
  return '';
}

// The sheet to fill in. The titles are the ones the server reads; the two rows show what goes where and are to be replaced.
export const IMPORT_TITLES = ['Name','Latitude','Longitude','Radius (m)','Type','Mode','Speed limit','Longest visit (min)'];
export const IMPORT_TEMPLATE = [IMPORT_TITLES.join(','),'Example customer,24.713600,46.675300,300,Customer,Monitor,,45','Example depot,24.800000,46.700000,500,Depot,Monitor,40,'].join('\r\n')+'\r\n';
export function importFileProblem(name:string,size:number,lang:Lang){
  if(!/\.(xlsx|csv)$/i.test(name))return lang==='en'?'Choose an Excel (.xlsx) or CSV file.':'اختر ملف Excel (.xlsx) أو CSV.';
  if(size>1_000_000)return lang==='en'?'The file is larger than 1 MB.':'الملف أكبر من 1 ميجابايت.';
  if(size===0)return lang==='en'?'The file is empty.':'الملف فارغ.';
  return '';
}
/** The bytes of a file as base64, in pieces so a large file does not overflow the call stack. */
export function toBase64(bytes:Uint8Array){
  let text='';
  for(let start=0;start<bytes.length;start+=8192)text+=String.fromCharCode.apply(null,Array.from(bytes.subarray(start,start+8192)));
  return btoa(text);
}
export function importSummary(result:{rows:number;imported:number;problems:unknown[];zones:unknown[]},lang:Lang){
  const en=lang==='en';
  if(result.imported>0)return en?`${result.imported} ${result.imported===1?'zone':'zones'} added.`:`تمت إضافة ${result.imported} منطقة.`;
  if(result.problems.length)return en?`Nothing was added: ${result.problems.length} ${result.problems.length===1?'thing needs':'things need'} fixing in the sheet.`:`لم يُضف شيء: ${result.problems.length} ملاحظة تحتاج تصحيحاً في الملف.`;
  return en?`The sheet is good: ${result.zones.length} ${result.zones.length===1?'zone':'zones'} ready to add.`:`الملف سليم: ${result.zones.length} منطقة جاهزة للإضافة.`;
}
