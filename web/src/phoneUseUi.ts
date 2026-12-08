// Phone use while driving (December 2026): two events, how they are named and counted. No React here, so it is tested directly
// (tests/phoneUse.test.ts). The server accepts them in backend/app/features/mobile_audit.py (PHONE_USE_KINDS).
export type Lang = 'en'|'ar';
export type PhoneUseKind = 'call'|'text'|'camera';

/** The event a stored type belongs to. The two older names are from phones that have not updated. */
export function phoneUseKind(eventType:string):PhoneUseKind{
  if(eventType==='phone_call_driving'||eventType==='call_active_driving')return 'call';
  if(eventType==='phone_text_driving')return 'text';
  return 'camera';
}
const KIND_WORDS:Record<PhoneUseKind,[string,string]> = {
  call:['Phone call while driving','مكالمة هاتفية أثناء القيادة'],
  text:['Phone text while driving (typing or using an app)','استخدام الهاتف للكتابة أو التطبيقات أثناء القيادة'],
  camera:['Possible camera use (video call)','احتمال استخدام الكاميرا (مكالمة فيديو)'],
};
export const phoneUseKindText = (kind:PhoneUseKind,lang:Lang)=>lang==='en'?KIND_WORDS[kind][0]:KIND_WORDS[kind][1];
export const phoneUseText = (eventType:string,lang:Lang)=>phoneUseKindText(phoneUseKind(eventType),lang);

/** How many of each event, always call then text; the older camera observation only when there is one. */
export function phoneUseCounts(rows:{event_type:string}[]):{kind:PhoneUseKind;count:number}[]{
  const count=(kind:PhoneUseKind)=>rows.filter(row=>phoneUseKind(row.event_type)===kind).length;
  const out:{kind:PhoneUseKind;count:number}[]=[{kind:'call',count:count('call')},{kind:'text',count:count('text')}];
  if(count('camera')>0)out.push({kind:'camera',count:count('camera')});
  return out;
}
export const phoneUseHelp = (lang:Lang)=>lang==='en'
  ?'Recorded above the speed set in Configuration (20 km/h unless changed). A phone call is any call in progress. Phone text is the phone in use for something that is not a call or a map: on Android an app other than a map is open with the screen unlocked; on iPhone the screen is unlocked and the phone is being held and moved, because iPhone does not tell an app which other app is open. Each event during a trip takes 2 points off the 100-point safety score (not in the Flexible RAG model).'
  :'تُسجَّل فوق السرعة المحددة في الإعدادات (20 كم/س ما لم تُغيَّر). المكالمة الهاتفية هي أي مكالمة جارية. استخدام الهاتف هو استعماله لغير مكالمة أو خريطة: في أندرويد تطبيق غير الخرائط مفتوح والشاشة غير مقفلة؛ في آيفون الشاشة غير مقفلة والهاتف محمول ويتحرك، لأن آيفون لا يخبر التطبيق بأي تطبيق آخر مفتوح. كل حدث أثناء الرحلة يخصم نقطتين من درجة السلامة (من 100)، وليس في نموذج RAG المرن.';
