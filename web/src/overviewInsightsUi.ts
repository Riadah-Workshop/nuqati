// The Overview's "needs attention" strip and safety picture (December 2026): what is shown and how it is worded. No React here
// (tests/overviewInsights.test.ts). The numbers are the server's (backend/app/features/overview_insights.py).
export type Lang = 'en'|'ar';
export type AttentionItem = {key:string;count:number;page:string;serious:boolean};
export type TrendPoint = {from:string;score:number|null;distance_km:number};
export type DriverRow = {driver_id:number;driver_name:string;score:number;risk:string;distance_km:number;events:number};
export type Behaviour = {kind:string;events:number;points:number|null};
export type Safety = {score:number|null;previous:number|null;change:number|null;risk:string;distance_km:number;events:number;trips:number;target:number|null;trend:TrendPoint[];
  behaviours:Behaviour[];drivers:{best:DriverRow[];weakest:DriverRow[];scored:number;unscored:number}};

const ATTENTION_WORDS:Record<string,[string,string,string,string]> = {
  // key: [English one, English many, Arabic, icon]
  sos_open:['open SOS alert','open SOS alerts','تنبيه استغاثة مفتوح','🆘'],
  tickets_overdue:['overdue workshop ticket','overdue workshop tickets','تذكرة ورشة متأخرة','🛠️'],
  services_overdue:['overdue service','overdue services','خدمة صيانة متأخرة','🔧'],
  documents_expired:['expired document','expired documents','مستند منتهٍ','📄'],
  visits_too_long:['vehicle inside a zone too long','vehicles inside a zone too long','مركبة تجاوزت مدة الزيارة في منطقة','⏱️'],
  driven_not_active:['vehicle driven while not Active (7 days)','vehicles driven while not Active (7 days)','مركبة قِيدت وهي غير نشطة (7 أيام)','🚧'],
  services_due_soon:['service due soon','services due soon','خدمة صيانة قريبة','🔧'],
  documents_expiring:['document expiring within 30 days','documents expiring within 30 days','مستند ينتهي خلال 30 يوماً','📄'],
  tickets_open:['other open workshop ticket','other open workshop tickets','تذكرة ورشة مفتوحة أخرى','🛠️'],
};
export const attentionIcon = (key:string)=>ATTENTION_WORDS[key]?.[3]||'•';
export function attentionText(item:Pick<AttentionItem,'key'|'count'>,lang:Lang){
  const words=ATTENTION_WORDS[item.key];
  if(!words)return `${item.count} ${item.key}`;
  return lang==='en'?`${item.count} ${item.count===1?words[0]:words[1]}`:`${item.count} ${words[2]}`;
}

const BEHAVIOUR_WORDS:Record<string,[string,string]> = {speeding:['Speeding','تجاوز السرعة'],excessive_speeding:['Aggressive speeding','تجاوز السرعة الشديد'],
  harsh_braking:['Harsh braking','الفرملة العنيفة'],excessive_harsh_braking:['Aggressive braking','الفرملة الشديدة جداً'],harsh_acceleration:['Harsh acceleration','التسارع العنيف'],
  excessive_harsh_acceleration:['Aggressive acceleration','التسارع الشديد جداً'],harsh_cornering:['Harsh cornering','الانعطاف الحاد'],
  phone_use:['Phone use','استخدام الهاتف']};
export const behaviourText = (kind:string,lang:Lang)=>BEHAVIOUR_WORDS[kind]?.[lang==='en'?0:1]||kind;

// "+4 against the 28 days before", "-6.5 …", "the same as …"; '' when it cannot be said.
export function changeText(change:number|null,lang:Lang){
  if(change===null)return '';
  const en=lang==='en';
  if(change===0)return en?'the same as the 28 days before':'كما في الـ 28 يوماً السابقة';
  const amount=`${change>0?'+':'−'}${Math.abs(change)}`;
  return en?`${amount} against the 28 days before`:`${amount} مقارنة بالـ 28 يوماً السابقة`;
}
export const changeTone = (change:number|null):'up'|'down'|'flat'=>change===null||change===0?'flat':change>0?'up':'down';

// Where the score stands against the target.
export function targetText(score:number|null,target:number|null,lang:Lang){
  const en=lang==='en';
  if(target===null)return en?'No target set':'لا هدف محدد';
  if(score===null)return en?`Target ${target}`:`الهدف ${target}`;
  if(score>=target)return en?`Target ${target} met`:`تحقق الهدف ${target}`;
  const gap=target-score;
  return en?`${gap} ${gap===1?'point':'points'} below the target of ${target}`:`أقل من الهدف ${target} بـ ${gap} نقطة`;
}
export function targetProblem(text:string,lang:Lang){
  if(text.trim()==='')return '';
  const value=Number(text);
  if(!Number.isInteger(value)||value<50||value>100)return lang==='en'?'The target is a whole number from 50 to 100.':'الهدف عدد صحيح من 50 إلى 100.';
  return '';
}
export const scoreTone = (score:number|null):'none'|'good'|'fair'|'low'=>score===null?'none':score>=90?'good':score>=75?'fair':'low';

// The weekly line: points for an SVG polyline in a box of `width` x `height`. The scale ends at 100 and starts a little under the
// lowest score shown (never above 60), so small changes show without a good fleet looking flat.
// A week without a score leaves a gap: each run of weeks with scores is its own line.
export function trendLines(trend:TrendPoint[],width:number,height:number,target:number|null=null){
  const shown=[...trend.map(point=>point.score).filter((score):score is number=>score!==null),...(target===null?[]:[target])];
  const low=Math.max(0,Math.min(60,Math.floor((Math.min(100,...shown)-5)/10)*10)), high=100;
  const x=(index:number)=>trend.length<2?width/2:Math.round(index*(width/(trend.length-1))*10)/10;
  const y=(score:number)=>Math.round((height-(Math.max(low,Math.min(high,score))-low)/(high-low)*height)*10)/10;
  const lines:string[]=[]; let run:string[]=[];
  const dots:{x:number;y:number;score:number;from:string}[]=[];
  trend.forEach((point,index)=>{
    if(point.score===null){if(run.length)lines.push(run.join(' '));run=[];return;}
    run.push(`${x(index)},${y(point.score)}`);
    dots.push({x:x(index),y:y(point.score),score:point.score,from:point.from});
  });
  if(run.length)lines.push(run.join(' '));
  return {lines,dots,targetY:(target:number)=>y(target)};
}
