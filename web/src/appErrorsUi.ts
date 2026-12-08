// Errors the two apps report (December 2026): what support sees and how it is worded. No React here, so it is tested directly
// (tests/appErrors.test.ts). The server rules are backend/app/app_errors_logic.py.
export type Lang = 'en'|'ar';
export type ErrorReport = {id:number;app:string;platform:string;app_version:string;os_version:string;kind:string;message:string;stack:string;screen:string;
  reference:string;occurrences:number;first_seen:string;last_seen:string;resolved_at:string|null;resolution_note:string;
  user_name:string|null;user_role:string|null;company_name:string|null};

export const appText = (app:string,lang:Lang)=>app==='manager'?(lang==='en'?'Manager app':'تطبيق المدير'):(lang==='en'?'Driver app':'تطبيق السائق');
const KIND_WORDS:Record<string,[string,string]> = {
  flutter:['Screen error','خطأ في الشاشة'], widget:['A part of a screen failed','تعطل جزء من الشاشة'],
  unhandled:['Unexpected error','خطأ غير متوقع'], handled:['Action failed','تعذر تنفيذ إجراء'],
};
export const kindText = (kind:string,lang:Lang)=>{const w=KIND_WORDS[kind];return w?(lang==='en'?w[0]:w[1]):kind;};

/** "Android 15 · 1.0.0+412" (what is known, in a fixed order). */
export function deviceText(report:Pick<ErrorReport,'platform'|'os_version'|'app_version'>){
  const system=report.os_version||(report.platform?report.platform.charAt(0).toUpperCase()+report.platform.slice(1):'');
  return [system,report.app_version].filter(Boolean).join(' · ')||'—';
}
/** Who it happened to, without more than support needs: the name, the role and the company. */
export function whoText(report:Pick<ErrorReport,'user_name'|'user_role'|'company_name'>,lang:Lang){
  const name=report.user_name||(lang==='en'?'Removed account':'حساب محذوف');
  return [name,report.company_name].filter(Boolean).join(' · ');
}
/** "just now", "12 min ago", "3 h ago", "5 d ago". */
export function agoText(iso:string,now:Date,lang:Lang){
  const minutes=Math.max(0,Math.floor((now.getTime()-Date.parse(iso))/60000));
  const en=lang==='en';
  if(!Number.isFinite(minutes))return '—';
  if(minutes<1)return en?'just now':'الآن';
  if(minutes<60)return en?`${minutes} min ago`:`قبل ${minutes} د`;
  if(minutes<1440)return en?`${Math.floor(minutes/60)} h ago`:`قبل ${Math.floor(minutes/60)} س`;
  return en?`${Math.floor(minutes/1440)} d ago`:`قبل ${Math.floor(minutes/1440)} ي`;
}
/** A typed reference in the form the server keeps: "e-7kq2m9 " -> "E-7KQ2M9". Other text is searched as words of the message. */
export function searchText(typed:string){
  const text=typed.trim();
  return /^e-[a-z0-9]{6}$/i.test(text)?text.toUpperCase():text;
}
/** The first line of the code path that belongs to the app itself, for the list; the whole path is shown when a report is opened. */
export function whereText(stack:string){
  const lines=stack.split('\n').map(line=>line.trim()).filter(Boolean);
  const own=lines.find(line=>/package:nuqati_/.test(line))||lines[0]||'';
  return own.replace(/^#\d+\s+/,'').slice(0,140);
}
