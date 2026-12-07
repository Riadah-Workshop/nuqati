// Driver challenges, the live leaderboard and the cleanest vehicle (December 2026): what is shown and how it is worded. No React
// here, so it is tested directly (tests/recognitionChallenges.test.ts). The server rules are
// backend/app/recognition_challenges_logic.py.
export type Lang = 'en'|'ar';
export type Rule = 'safest_score'|'fewest_speeding'|'fewest_harsh'|'cleanest_vehicle';
export type State = 'upcoming'|'active'|'ended'|'closed'|'cancelled';
export type Challenge = {id:number;name:string;rule:Rule;starts_on:string;ends_on:string;reward:string;min_distance_km:number;state:State;days_left:number};
export type Entry = {driver_id:number;name:string;rank:number|null;value:number|null;distance_km:number;reason:string|null};

// key: [English, Arabic, what is measured in English, in Arabic]
const RULE_WORDS:Record<Rule,[string,string,string,string]> = {
  safest_score:['Best safety score','أفضل نقاط سلامة','The company\'s own safety score over the days of the challenge.','نقاط السلامة المعتمدة في الشركة خلال أيام التحدي.'],
  fewest_speeding:['Fewest speeding events','أقل تجاوز للسرعة','Speeding events for each 100 km: fewer is better.','مرات تجاوز السرعة لكل 100 كم: الأقل أفضل.'],
  fewest_harsh:['Smoothest driving','أسلس قيادة','Harsh braking, acceleration and cornering for each 100 km: fewer is better.','الفرملة والتسارع والانعطاف العنيف لكل 100 كم: الأقل أفضل.'],
  cleanest_vehicle:['Cleanest vehicle','أنظف مركبة','Days with a cleaning photo: more is better. No least distance.','الأيام التي فيها صورة تنظيف: الأكثر أفضل. بلا حد أدنى للمسافة.'],
};
export const RULES = Object.keys(RULE_WORDS) as Rule[];
export const ruleText = (rule:string,lang:Lang)=>{const w=RULE_WORDS[rule as Rule];return w?(lang==='en'?w[0]:w[1]):rule;};
export const ruleHelp = (rule:string,lang:Lang)=>{const w=RULE_WORDS[rule as Rule];return w?(lang==='en'?w[2]:w[3]):'';};

const STATE_WORDS:Record<State,[string,string,string]> = {
  // key: [English, Arabic, tone]
  upcoming:['Not started','لم يبدأ','wait'], active:['Running','جارٍ','good'], ended:['Ended: close it','انتهى: أغلقه','warn'],
  closed:['Closed','مغلق','done'], cancelled:['Cancelled','ملغى','off'],
};
export const stateText = (state:string,lang:Lang)=>{const w=STATE_WORDS[state as State];return w?(lang==='en'?w[0]:w[1]):state;};
export const stateTone = (state:string)=>STATE_WORDS[state as State]?.[2]||'off';

/** "6 days left", "Last day", "Starts 10 Dec" … one short line under the name. */
export function timeText(challenge:Pick<Challenge,'state'|'days_left'|'starts_on'|'ends_on'>,lang:Lang){
  const en=lang==='en';
  if(challenge.state==='active')return challenge.days_left<=1?(en?'Last day':'اليوم الأخير'):(en?`${challenge.days_left} days left`:`بقي ${challenge.days_left} يوماً`);
  if(challenge.state==='upcoming')return en?`Starts ${challenge.starts_on}`:`يبدأ ${challenge.starts_on}`;
  return `${challenge.starts_on} → ${challenge.ends_on}`;
}

/** The figure in the leaderboard, with its unit. */
export function valueText(rule:string,value:number|null,lang:Lang){
  if(value===null||value===undefined)return '—';
  const en=lang==='en';
  if(rule==='cleanest_vehicle')return en?`${value} ${value===1?'day':'days'}`:`${value} يوم`;
  if(rule==='safest_score')return String(Math.round(value*10)/10);
  return en?`${value.toFixed(2)} per 100 km`:`${value.toFixed(2)} لكل 100 كم`;
}
export function reasonText(reason:string|null,minKm:number,lang:Lang){
  if(reason==='distance')return lang==='en'?`Under ${minKm} km`:`أقل من ${minKm} كم`;
  if(reason==='no_value')return lang==='en'?'Nothing to rank yet':'لا شيء للترتيب بعد';
  return '';
}
export const medal = (rank:number|null)=>rank===1?'🥇':rank===2?'🥈':rank===3?'🥉':'';

const iso = (day:Date)=>`${day.getFullYear()}-${String(day.getMonth()+1).padStart(2,'0')}-${String(day.getDate()).padStart(2,'0')}`;
/** A new challenge starts today and runs 30 days unless changed. */
export function blankChallenge(today:Date){
  const last=new Date(today);last.setDate(last.getDate()+29);
  return {name:'',rule:'safest_score' as Rule,starts_on:iso(today),ends_on:iso(last),reward:'',min_distance_km:'100'};
}
/** What is wrong with the form, or ''. The server checks again. */
export function formProblem(form:{name:string;starts_on:string;ends_on:string;min_distance_km:string;reward:string},lang:Lang){
  const en=lang==='en';
  if(!form.name.trim())return en?'Give the challenge a name.':'اكتب اسم التحدي.';
  if(!form.starts_on||!form.ends_on)return en?'Choose the first and the last day.':'اختر اليوم الأول والأخير.';
  if(form.ends_on<form.starts_on)return en?'The last day cannot be before the first day.':'اليوم الأخير لا يسبق اليوم الأول.';
  const days=Math.round((Date.parse(form.ends_on)-Date.parse(form.starts_on))/86400000)+1;
  if(days>92)return en?'A challenge lasts at most 92 days.':'مدة التحدي 92 يوماً على الأكثر.';
  const km=Number(form.min_distance_km);
  if(form.min_distance_km.trim()===''||!Number.isFinite(km)||km<0||km>5000)return en?'The least distance is from 0 to 5000 km.':'أقل مسافة من 0 إلى 5000 كم.';
  if(form.reward.length>300)return en?'The reward is at most 300 characters.':'المكافأة 300 حرف على الأكثر.';
  return '';
}
/** Running first, then those waiting to be closed, then not started, then the finished ones. */
export function sortChallenges<T extends Pick<Challenge,'state'|'ends_on'|'id'>>(list:T[]):T[]{
  const order:Record<string,number>={active:0,ended:1,upcoming:2,closed:3,cancelled:4};
  return [...list].sort((a,b)=>(order[a.state]-order[b.state])||(a.state==='active'||a.state==='upcoming'?a.ends_on.localeCompare(b.ends_on):b.ends_on.localeCompare(a.ends_on))||(b.id-a.id));
}
