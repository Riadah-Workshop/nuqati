// In-vehicle alerts (the owner, 19 December 2026): a buzzer like an alarm, or a voice that speaks ("You have exceeded the speed
// limit", "Do not use the phone while driving"…), on the driver's phone, chosen beside each event, at the company, a group of
// vehicles or one vehicle. Off unless chosen. The rules are on the server (backend/app/in_vehicle_alerts_logic.py); what is
// shown is decided in inVehicleAlertsUi.ts.
import { useEffect, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import { KINDS, LASTING, MODES, SPEED_KINDS, fullList, kindText, listProblem, modeText, sourceText, spoken, summary, toSave,
  type AlertList, type AlertOne, type Lang, type Mode } from './inVehicleAlertsUi';

type Level = {kind:'company'|'class'|'group'|'vehicle';id:number|string|null;label:string};
type Data = {company:AlertList|null;classes?:Record<string,AlertList|null>;words:Record<string,{en:string;ar:string;ur:string}>;
  groups:{group_id:number;name:string;settings:AlertList|null}[];
  vehicles:{vehicle_id:number;plate_number:string;group_id:number|null;vehicle_class?:string;settings:AlertList|null;source:string}[]};
type Props = {lang:Lang;companyId:string;canEdit:boolean;load:(path:string,options?:RequestInit)=>Promise<unknown>;
  // inside a vehicle class (20 December 2026): the class's own list, and only its vehicles and the groups that hold some
  vehicleClass?:string|null;className?:string};

export default function InVehicleAlerts({lang,companyId,canEdit,load,vehicleClass=null,className=''}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Data|null>(null);
  const [level,setLevel] = useState<Level|null>(null);
  const [draft,setDraft] = useState<AlertList|null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';
  const body = (settings:AlertList)=>JSON.stringify({settings:toSave(settings),...(companyId?{company_id:Number(companyId)}:{})});

  useEffect(()=>{
    let alive=true;
    loader.current(`/api/v1/fleet/in-vehicle-alerts${query}`).then(reply=>{if(alive)setData(reply as Data);}).catch(e=>{if(alive)setMessage(String(e));});
    return ()=>{alive=false;};
  },[query,reload]);

  const open = (next:Level,saved:AlertList|null|undefined)=>{setLevel(next);setDraft(fullList(saved));setMessage('');};
  const change = (kind:string,patch:Partial<AlertOne>)=>setDraft(d=>d?{...d,[kind]:{...d[kind],...patch}}:d);
  const path = (l:Level)=>l.kind==='company'?'/api/v1/fleet/in-vehicle-alerts/company':l.kind==='class'?`/api/v1/fleet/in-vehicle-alerts/classes/${l.id}`:l.kind==='group'?`/api/v1/fleet/in-vehicle-alerts/groups/${l.id}`:`/api/v1/fleet/in-vehicle-alerts/vehicles/${l.id}`;
  const run = async(work:()=>Promise<unknown>,done:string)=>{
    setBusy(true);setMessage('');
    try{await work();setLevel(null);setDraft(null);setReload(n=>n+1);setMessage(done);}
    catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };
  const save = ()=>{
    if(!level||!draft)return;
    const problem=listProblem(draft,lang);
    if(problem){setMessage(problem);return;}
    void run(()=>loader.current(path(level),{method:'PUT',body:body(draft)}),en?'Saved. Phones receive it within a few minutes.':'تم الحفظ. تصل إلى الجوالات خلال دقائق.');
  };
  const clear = (l:Level)=>void run(()=>loader.current(path(l)+(l.kind==='class'?query:''),{method:'DELETE'}),en?'Removed: it follows the level above again.':'تمت الإزالة: يتبع المستوى الأعلى مرة أخرى.');
  // the dashboard reads the sentence aloud in the browser, so the manager hears what the driver will hear
  const hear = (kind:string)=>{
    const words=data?.words?.[kind];
    if(!words||typeof window==='undefined'||!('speechSynthesis' in window))return;
    const u=new SpeechSynthesisUtterance(spoken(en?words.en:words.ar));u.lang=en?'en-US':'ar-SA';
    window.speechSynthesis.cancel();window.speechSynthesis.speak(u);
  };

  if(!data)return <div className="nq-iva"><p className="nq-er-help">{message||(en?'Loading in-vehicle alerts…':'جارٍ تحميل التنبيهات داخل المركبة…')}</p></div>;
  const classList=vehicleClass?(data.classes?.[vehicleClass]??null):null;
  const above=vehicleClass?(classList||data.company):data.company;   // what a group or vehicle of this view follows
  const vehicles=vehicleClass?data.vehicles.filter(v=>v.vehicle_class===vehicleClass):data.vehicles;
  const groups=vehicleClass?data.groups.filter(g=>vehicles.some(v=>v.group_id===g.group_id)):data.groups;
  const exceptions=vehicles.filter(v=>v.settings);
  return <div className="nq-iva" dir={en?'ltr':'rtl'}>
    <div className="nq-er-head"><div><h4>{en?'In-vehicle alerts: buzzer and voice':'التنبيه داخل المركبة: بزر وصوت'}</h4>
      <small>{en?'Optional, beside each event. The phone sounds it with the screen locked and on silent. The vehicle\'s own list wins, then its group\'s, then its class\'s, then the company\'s.'
        :'اختياري بجانب كل حدث. يصدر من الجوال والشاشة مقفلة وعلى الوضع الصامت. قائمة المركبة أولاً، ثم مجموعتها، ثم فئتها، ثم الشركة.'}</small></div></div>
    <div className="nq-iva-levels">
      {vehicleClass?<div className="nq-iva-card"><strong>{className||vehicleClass}</strong><span>{classList?summary(classList,lang):(en?`Follows the company: ${summary(data.company,lang)}`:`يتبع الشركة: ${summary(data.company,lang)}`)}</span>
        {canEdit&&<RowMenu lang={lang} label={en?`Actions for ${className||vehicleClass}`:`إجراءات ${className||vehicleClass}`} items={[
          {id:'edit',label:classList?(en?'Edit':'تعديل'):(en?'Set its own':'تخصيص'),disabled:busy,onSelect:()=>open({kind:'class',id:vehicleClass,label:className||vehicleClass},classList||data.company)},
          ...(classList?[{id:'remove',label:en?'Remove (follow the company)':'إزالة (اتباع الشركة)',danger:true,disabled:busy,onSelect:()=>clear({kind:'class',id:vehicleClass,label:className||vehicleClass})}]:[])]}/>}</div>
      :<div className="nq-iva-card"><strong>{en?'Company':'الشركة'}</strong><span>{summary(data.company,lang)}</span>
        {canEdit&&<RowMenu lang={lang} label={en?'Actions for the company':'إجراءات الشركة'} items={[{id:'edit',label:en?'Edit':'تعديل',disabled:busy,onSelect:()=>open({kind:'company',id:null,label:en?'Company':'الشركة'},data.company)}]}/>}</div>}
      {groups.map(g=><div key={g.group_id} className="nq-iva-card"><strong>{g.name}</strong><span>{g.settings?summary(g.settings,lang):(vehicleClass?(en?'Follows the class':'يتبع الفئة'):(en?'Follows the company':'يتبع الشركة'))}</span>
        {canEdit&&<RowMenu lang={lang} label={en?`Actions for ${g.name}`:`إجراءات ${g.name}`} items={[
          {id:'edit',label:g.settings?(en?'Edit':'تعديل'):(en?'Set its own':'تخصيص'),disabled:busy,onSelect:()=>open({kind:'group',id:g.group_id,label:g.name},g.settings||above)},
          ...(g.settings?[{id:'remove',label:en?'Remove its own list':'إزالة قائمتها الخاصة',danger:true,disabled:busy,onSelect:()=>clear({kind:'group',id:g.group_id,label:g.name})}]:[])]}/>}</div>)}
    </div>
    <details className="nq-iva-vehicles"><summary>{en?`Vehicles (${exceptions.length} with their own list)`:`المركبات (${exceptions.length} لها قائمة خاصة)`}</summary>
      <table><thead><tr><th>{en?'Vehicle':'المركبة'}</th><th>{en?'Follows':'يتبع'}</th><th>{en?'What sounds':'ما يصدر صوتاً'}</th><th></th></tr></thead><tbody>
      {vehicles.map(v=>{const own=v.settings, group=data.groups.find(g=>g.group_id===v.group_id);
        const applied=own||group?.settings||(v.vehicle_class&&data.classes?.[v.vehicle_class])||data.company;
        return <tr key={v.vehicle_id}><td dir="ltr">{v.plate_number}</td><td>{sourceText(v.source,lang)}</td><td>{summary(applied,lang)}</td>
          <td>{canEdit&&<RowMenu lang={lang} label={en?`Actions for ${v.plate_number}`:`إجراءات ${v.plate_number}`} items={[
            {id:'edit',label:own?(en?'Edit':'تعديل'):(en?'Set its own':'تخصيص'),disabled:busy,onSelect:()=>open({kind:'vehicle',id:v.vehicle_id,label:v.plate_number},applied)},
            ...(own?[{id:'remove',label:en?'Remove its own list':'إزالة قائمتها الخاصة',danger:true,disabled:busy,onSelect:()=>clear({kind:'vehicle',id:v.vehicle_id,label:v.plate_number})}]:[])]}/>}</td></tr>;})}
      </tbody></table></details>
    {level&&draft&&<div className="nq-iva-editor">
      <h5>{en?`In-vehicle alerts: ${level.label}`:`التنبيه داخل المركبة: ${level.label}`}</h5>
      <table><thead><tr><th>{en?'Event':'الحدث'}</th><th>{en?'Sound':'الصوت'}</th><th>{en?'Delay (s)':'التأخير (ث)'}</th><th>{en?'Duration (s)':'المدة (ث)'}</th>
        <th>{en?'Repeat every (s)':'التكرار كل (ث)'}</th><th>{en?'From speed (km/h)':'من سرعة (كم/س)'}</th><th></th></tr></thead><tbody>
      {KINDS.map(kind=>{const one=draft[kind], off=one.mode==='off', lasting=LASTING.includes(kind);
        return <tr key={kind} className={off?'is-off':''}><td>{kindText(kind,lang)}</td>
          <td><select aria-label={kindText(kind,lang)} value={one.mode} onChange={e=>change(kind,{mode:e.target.value as Mode})}>{MODES.map(m=><option key={m} value={m}>{modeText(m,lang)}</option>)}</select></td>
          <td><input type="number" min={0} max={120} value={one.delay_s} disabled={off} onChange={e=>change(kind,{delay_s:Number(e.target.value)})}/></td>
          <td><input type="number" min={1} max={30} value={one.duration_s} disabled={off||one.mode==='voice'} onChange={e=>change(kind,{duration_s:Number(e.target.value)})}/></td>
          <td>{lasting?<span className="nq-iva-repeat"><input type="checkbox" checked={one.repeat} disabled={off} onChange={e=>change(kind,{repeat:e.target.checked})}/>
            <input type="number" min={5} max={300} value={one.repeat_every_s} disabled={off||!one.repeat} onChange={e=>change(kind,{repeat_every_s:Number(e.target.value)})}/></span>:<small>{en?'once':'مرة'}</small>}</td>
          <td>{SPEED_KINDS.includes(kind)?<input type="number" min={20} max={250} placeholder={en?'any':'أي'} value={one.min_speed_kmh??''} disabled={off}
            onChange={e=>change(kind,{min_speed_kmh:e.target.value===''?null:Number(e.target.value)})}/>:null}</td>
          <td>{one.mode!=='off'&&one.mode!=='buzzer'&&<button type="button" className="nq-iva-hear" onClick={()=>hear(kind)}>{en?'Hear':'استمع'}</button>}</td></tr>;})}
      </tbody></table>
      <p className="nq-er-help">{en?'Delay: how long the event must last before it sounds (a moment\'s event: seconds after it). It stops as soon as the event is over. iPhone and Android, screen locked, ringer on silent. Entering a slower road or a turn: a reminder, not a violation. A driver who enters a road with a lower limit (110 to 80) or a turn, still faster than the new limit, hears "Please slow down. The speed limit on this road is 80." It needs "Speeding by road limit" on Trial or On.'
        :'التأخير: كم ثانية يستمر الحدث قبل أن يصدر الصوت (الحدث اللحظي: بعده بهذه الثواني). يتوقف فور انتهاء الحدث. آيفون وأندرويد، والشاشة مقفلة، وعلى الوضع الصامت. دخول شارع أقل سرعة أو منعطف: تذكير وليس مخالفة. السائق الذي يدخل شارعاً حدّه أقل (من 110 إلى 80) أو منعطفاً وهو ما زال أسرع من الحد الجديد يسمع «يرجى تخفيض السرعة. السرعة في هذا الشارع 80». يحتاج إلى «السرعة حسب حد الطريق» على تجربة أو مفعّل.'}</p>
      <div className="nq-iva-actions"><button type="button" className="primary" disabled={busy} onClick={save}>{en?'Save':'حفظ'}</button>
        <button type="button" disabled={busy} onClick={()=>{setLevel(null);setDraft(null);}}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}
    {message&&<p className="nq-er-help" role="status">{message}</p>}
  </div>;
}
