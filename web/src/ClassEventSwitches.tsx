// Events on or off for one vehicle class (20 December 2026, the owner: inside each class). Each driving event either follows the
// company's switch or is set on or off for the class; a group's or a vehicle's own switches still win (backend: company_class_switches,
// features/event_rules.py). Geofence events stay with the company: they are a matter of places, not of vehicles.
import { useEffect, useRef, useState } from 'react';
import { DRIVING_KINDS, kindText, type Lang } from './eventRulesUi';
import { classSwitchesBody, type Choice } from './rulesByClassUi';

type Data = {company:{enabled:Record<string,boolean>};classes:Record<string,{switches:Record<string,boolean>|null}>};
type Props = {lang:Lang;companyId:string;vehicleClass:string;className:string;load:(path:string,options?:RequestInit)=>Promise<unknown>;onSaved?:()=>void};

export default function ClassEventSwitches({lang,companyId,vehicleClass,className,load,onSaved}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Data|null>(null);
  const [draft,setDraft] = useState<Record<string,Choice>>({});
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';

  useEffect(()=>{
    let alive=true;
    loader.current(`/api/v1/fleet/event-rules${query}`).then(reply=>{
      if(!alive)return;
      const d=reply as Data;setData(d);
      const own=d.classes?.[vehicleClass]?.switches||{};
      setDraft(Object.fromEntries(DRIVING_KINDS.map(kind=>[kind,kind in own?(own[kind]?'on':'off'):'follow'])));
    }).catch(e=>{if(alive)setMessage(String(e));});
    return ()=>{alive=false;};
  },[query,reload,vehicleClass]);

  const save = async()=>{
    const body=classSwitchesBody(draft);
    setBusy(true);setMessage('');
    try{
      const path=`/api/v1/fleet/event-rules/classes/${vehicleClass}/switches`;
      if(body)await loader.current(path,{method:'PUT',body:JSON.stringify({enabled:body,...(companyId?{company_id:Number(companyId)}:{})})});
      else await loader.current(path+query,{method:'DELETE'});
      setMessage(en?'Saved. Phones receive it within a few minutes.':'تم الحفظ. تصل إلى الجوالات خلال دقائق.');
      setReload(n=>n+1);onSaved?.();
    }catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };

  if(!data)return <p className="nq-er-help">{message||(en?'Loading…':'جارٍ التحميل…')}</p>;
  const company=data.company.enabled;
  return <div className="nq-er-block nq-ev nq-class-ev">
    <header className="nq-ev-head"><h3>{en?`Events on or off · ${className}`:`تفعيل الأحداث أو إيقافها · ${className}`}</h3></header>
    <p className="nq-er-help">{en?'Each event follows the company unless you set it for this class. A group\'s or a vehicle\'s own switches still win. GPS conditions and geofence events are set in Company default.'
      :'كل حدث يتبع الشركة ما لم تضبطه لهذه الفئة. إعدادات المجموعة أو المركبة الخاصة لها الأولوية. شروط GPS وأحداث النطاقات الجغرافية تُضبط في قيم الشركة.'}</p>
    <div className="nq-ev-table" role="table">
      <div className="nq-ev-row is-head" role="row"><span role="columnheader">{en?'Event':'الحدث'}</span><span role="columnheader">{en?'This class':'هذه الفئة'}</span><span role="columnheader">{en?'Result':'النتيجة'}</span><span/></div>
      {DRIVING_KINDS.map(kind=>{const choice=draft[kind]||'follow';const on=choice==='follow'?company[kind]!==false:choice==='on';const label=kindText(kind,lang);
        return <div key={kind} className={'nq-ev-row'+(on?'':' is-off')} role="row">
          <span role="cell"><b>{label}</b></span>
          <span role="cell"><select aria-label={label} value={choice} onChange={e=>setDraft(d=>({...d,[kind]:e.target.value as Choice}))}>
            <option value="follow">{en?`Company (${company[kind]!==false?'On':'Off'})`:`الشركة (${company[kind]!==false?'مفعّل':'متوقف'})`}</option>
            <option value="on">{en?'On':'مفعّل'}</option><option value="off">{en?'Off':'متوقف'}</option></select></span>
          <span role="cell" className="nq-ev-summary">{on?(en?'Recorded':'يُسجَّل'):(en?'Not recorded':'لا يُسجَّل')}</span><span/>
        </div>;})}
    </div>
    <div className="nq-config-savebar"><button type="button" className="primary" disabled={busy} onClick={()=>void save()}>{en?'Save class switches':'حفظ إعدادات الفئة'}</button></div>
    {message&&<p className="nq-er-help" role="status">{message}</p>}
  </div>;
}
