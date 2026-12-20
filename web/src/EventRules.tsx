// Event rules, levels two and three (December 2026): groups of vehicles and single-vehicle exceptions. Level one, the company's
// default with the values of its vehicle classes, is edited above this in App.tsx. The server decides which rule judges a vehicle
// (backend/app/event_rules_logic.py); this screen shows that answer for every vehicle. What is shown is decided in eventRulesUi.ts.
import { useEffect, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import { DRIVING_KINDS, SENSITIVITIES, countBySource, fromKmhs, kindText, matchPreset, offLine, presetValues, ruleProblem, searchVehicles, sensitivityText, sourceText, toKmhs, typeOfClass, typeOfValues, typeText, valuesLine,
  type Group, type Lang, type Rule, type RuleValues, type RuleVehicle, type VehicleType, VEHICLE_TYPES } from './eventRulesUi';
import type { VehicleClass } from './vehicleClasses';

type Data = {company:RuleValues&{enabled:Record<string,boolean>};classes:Record<VehicleClass,RuleValues&{own:boolean}>;groups:Group[];vehicles:RuleVehicle[]};
type Props = {lang:Lang;companyId:string;refreshKey:number;load:(path:string,options?:RequestInit)=>Promise<unknown>;
  // inside a vehicle class (20 December 2026): only that class's vehicles, and the groups that hold some of them
  vehicleClass?:VehicleClass|null};
type RuleDraft = {target:{kind:'group'|'vehicle';id:number;label:string};type:VehicleType;speed:string;accel:string;brake:string;aggressiveAccel:string;aggressiveBrake:string;ownSwitches:boolean;enabled:Record<string,boolean>};
type GroupDraft = {id:number|null;name:string;members:Set<number>;search:string};

export default function EventRules({lang,companyId,refreshKey,load,vehicleClass=null}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Data|null>(null);
  const [rule,setRule] = useState<RuleDraft|null>(null);
  const [groupDraft,setGroupDraft] = useState<GroupDraft|null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const [search,setSearch] = useState('');
  const [onlyExceptions,setOnlyExceptions] = useState(false);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';

  useEffect(()=>{
    let alive=true;
    loader.current(`/api/v1/fleet/event-rules${query}`).then(reply=>{if(alive)setData(reply as Data);}).catch(e=>{if(alive)setMessage(String(e));});
    return ()=>{alive=false;};
  },[query,reload,refreshKey]);

  const groupName = (id:number|null)=>data?.groups.find(group=>group.id===id)?.name||'';
  const openRule = (target:RuleDraft['target'],from:RuleValues,own:Rule|null,type:VehicleType)=>{
    setRule({target,type,speed:String(from.speeding_kmh),accel:String(toKmhs(from.harsh_accel_ms2)),brake:String(toKmhs(from.harsh_brake_ms2)),
      aggressiveAccel:String(toKmhs(from.aggressive_accel_ms2)),aggressiveBrake:String(toKmhs(from.aggressive_brake_ms2)),
      ownSwitches:Boolean(own?.enabled),enabled:Object.fromEntries(DRIVING_KINDS.map(kind=>[kind,own?.enabled?.[kind]??data?.company.enabled[kind]??true]))});
    setGroupDraft(null);setMessage('');
    // the editor sits above the folded sections: bring it into view when opened from the vehicles table
    window.setTimeout(()=>document.querySelector('.nq-er-editor')?.scrollIntoView({behavior:'smooth',block:'center'}),0);
  };
  const draftValues = (draft:RuleDraft):RuleValues=>({speeding_kmh:Number(draft.speed),harsh_accel_ms2:fromKmhs(Number(draft.accel)),harsh_brake_ms2:fromKmhs(Number(draft.brake)),
    aggressive_accel_ms2:fromKmhs(Number(draft.aggressiveAccel)),aggressive_brake_ms2:fromKmhs(Number(draft.aggressiveBrake))});
  const usePreset = (level:(typeof SENSITIVITIES)[number],type:VehicleType)=>{
    if(!rule)return;
    const p=presetValues(type,level);
    setRule({...rule,type,accel:String(toKmhs(p.harsh_accel_ms2)),brake:String(toKmhs(p.harsh_brake_ms2)),aggressiveAccel:String(toKmhs(p.aggressive_accel_ms2)),aggressiveBrake:String(toKmhs(p.aggressive_brake_ms2))});
  };
  const run = async(work:()=>Promise<unknown>,done:string)=>{
    setBusy(true);setMessage('');
    try{await work();setRule(null);setGroupDraft(null);setReload(n=>n+1);setMessage(done);}
    catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };
  const saveRule = ()=>{
    if(!rule)return;
    const values=draftValues(rule);
    const problem=ruleProblem(values,lang);
    if(problem){setMessage(problem);return;}
    const path=rule.target.kind==='group'?`/api/v1/fleet/event-rules/groups/${rule.target.id}/rule`:`/api/v1/fleet/event-rules/vehicles/${rule.target.id}/rule`;
    void run(()=>loader.current(path,{method:'PUT',body:JSON.stringify({...values,enabled:rule.ownSwitches?rule.enabled:null})}),
      en?'Rule saved. Each driver\'s phone picks it up at its next policy check.':'تم حفظ القاعدة. يستلمها هاتف كل سائق عند الفحص التالي للسياسة.');
  };
  const clearRule = (kind:'group'|'vehicle',id:number,label:string)=>{
    if(!window.confirm(en?`Remove the rule of ${label}? It will follow the level above it.`:`إزالة قاعدة ${label}؟ ستتبع المستوى الأعلى منها.`))return;
    void run(()=>loader.current(kind==='group'?`/api/v1/fleet/event-rules/groups/${id}/rule`:`/api/v1/fleet/event-rules/vehicles/${id}/rule`,{method:'DELETE'}),en?'Rule removed.':'تمت إزالة القاعدة.');
  };
  const saveGroup = ()=>{
    if(!groupDraft)return;
    if(!groupDraft.name.trim()){setMessage(en?'Give the group a name.':'أدخل اسم المجموعة.');return;}
    const body=JSON.stringify({name:groupDraft.name,vehicle_ids:[...groupDraft.members],company_id:companyId?Number(companyId):null});
    void run(()=>groupDraft.id===null?loader.current('/api/v1/fleet/event-rules/groups',{method:'POST',body}):loader.current(`/api/v1/fleet/event-rules/groups/${groupDraft.id}`,{method:'PUT',body}),
      en?'Group saved.':'تم حفظ المجموعة.');
  };
  const deleteGroup = (group:Group)=>{
    if(!window.confirm(en?`Delete the group "${group.name}"? Its ${group.vehicles} vehicles go back to their class or the company default.`:`حذف المجموعة «${group.name}»؟ ستعود مركباتها (${group.vehicles}) إلى فئتها أو قيم الشركة.`))return;
    void run(()=>loader.current(`/api/v1/fleet/event-rules/groups/${group.id}`,{method:'DELETE'}),en?'Group deleted.':'تم حذف المجموعة.');
  };

  if(!data)return <div className="nq-er"><p className="nq-er-help">{message||(en?'Loading the rules…':'جارٍ تحميل القواعد…')}</p></div>;
  // the lists shown; a group's members are always edited from the full list, so no vehicle of another class is dropped from it
  const classVehicles=vehicleClass?data.vehicles.filter(vehicle=>vehicle.vehicle_class===vehicleClass):data.vehicles;
  const classGroups=vehicleClass?data.groups.filter(group=>classVehicles.some(vehicle=>vehicle.group_id===group.id)):data.groups;
  const counts=countBySource(classVehicles);
  const shown=searchVehicles(classVehicles,search,data.groups).filter(vehicle=>!onlyExceptions||vehicle.source==='vehicle');
  const preset=rule?matchPreset(rule.type,draftValues(rule)):'custom';

  return <div className="nq-er" dir={en?'ltr':'rtl'}>
    {message&&<div className="notice" role="status">{message}</div>}

    {rule&&<div className="nq-er-editor" role="group" aria-label={en?`Rule of ${rule.target.label}`:`قاعدة ${rule.target.label}`}>
      <h4>{rule.target.kind==='group'?(en?`Rule of the group: ${rule.target.label}`:`قاعدة المجموعة: ${rule.target.label}`):(en?`Exception for vehicle ${rule.target.label}`:`استثناء للمركبة ${rule.target.label}`)}</h4>
      <div className="nq-er-presets">
        <span>{en?'Vehicle type':'نوع المركبة'}</span>
        {VEHICLE_TYPES.map(type=><button key={type} type="button" className={rule.type===type?'is-active':''} aria-pressed={rule.type===type} onClick={()=>setRule({...rule,type})}>{typeText(type,lang)}</button>)}
        <span>{en?'Sensitivity':'الحساسية'}</span>
        {SENSITIVITIES.map(level=><button key={level} type="button" className={preset===level?'is-active':''} aria-pressed={preset===level} onClick={()=>usePreset(level,rule.type)}>{sensitivityText(level,lang)}</button>)}
        <em>{preset==='custom'?sensitivityText('custom',lang):''}</em>
      </div>
      <small className="nq-er-help">{en?'Higher sensitivity records gentler events. A preset sets acceleration and braking only; the speed limit is yours to set.':'الحساسية الأعلى تسجّل أحداثاً أخف. الإعداد الجاهز يضبط التسارع والفرملة فقط، وحد السرعة تحدده أنت.'}</small>
      <div className="nq-er-fields">
        {([['speed',en?'Speed limit':'حد السرعة',en?'km/h':'كم/س',1],['accel',en?'Harsh acceleration':'التسارع العنيف',en?'km/h/s':'كم/س/ث',0.1],['brake',en?'Harsh braking':'الفرملة العنيفة',en?'km/h/s':'كم/س/ث',0.1],
           ['aggressiveAccel',en?'Aggressive acceleration':'التسارع الشديد جداً',en?'km/h/s':'كم/س/ث',0.1],['aggressiveBrake',en?'Aggressive braking':'الفرملة الشديدة جداً',en?'km/h/s':'كم/س/ث',0.1]] as const)
          .map(([key,title,unit,step])=><label key={key}>{title}<span><input type="number" step={step} value={rule[key]} onChange={e=>setRule({...rule,[key]:e.target.value})}/><i>{unit}</i></span></label>)}
      </div>
      <label className="nq-er-own"><input type="checkbox" checked={rule.ownSwitches} onChange={e=>setRule({...rule,ownSwitches:e.target.checked})}/><span>{en?'Choose which events are on for these vehicles (otherwise the company\'s switches apply)':'تحديد الأحداث المفعّلة لهذه المركبات (وإلا تُطبَّق إعدادات الشركة)'}</span></label>
      {rule.ownSwitches&&<div className="nq-er-switches">{DRIVING_KINDS.map(kind=><label key={kind}><input type="checkbox" checked={rule.enabled[kind]!==false} onChange={e=>setRule({...rule,enabled:{...rule.enabled,[kind]:e.target.checked}})}/><span>{kindText(kind,lang)}</span></label>)}</div>}
      <div className="nq-er-actions"><button type="button" className="primary" disabled={busy} onClick={saveRule}>{busy?(en?'Saving…':'جارٍ الحفظ…'):(en?'Save rule':'حفظ القاعدة')}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>{setRule(null);setMessage('');}}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}

    <details className="nq-er-fold" open={groupDraft?true:undefined}><summary><b>2</b>{en?`Vehicle groups (${classGroups.length})`:`مجموعات المركبات (${classGroups.length})`}</summary>
    <div className="nq-er-head"><div><h4><b>2</b>{en?'Vehicle groups':'مجموعات المركبات'}</h4><small>{en?'Buses, pickups, tankers: one rule for all the vehicles in the group.':'حافلات، بيك أب، صهاريج: قاعدة واحدة لكل مركبات المجموعة.'}</small></div>
      {!groupDraft&&<button type="button" className="primary" onClick={()=>{setGroupDraft({id:null,name:'',members:new Set(),search:''});setRule(null);setMessage('');}}>{en?'New group':'مجموعة جديدة'}</button>}</div>
    {groupDraft&&<div className="nq-er-editor">
      <label className="nq-er-name">{en?'Group name':'اسم المجموعة'}<input value={groupDraft.name} maxLength={60} placeholder={en?'Buses':'الحافلات'} onChange={e=>setGroupDraft({...groupDraft,name:e.target.value})}/></label>
      <div className="nq-er-pick-head"><strong>{en?`Vehicles in the group (${groupDraft.members.size})`:`مركبات المجموعة (${groupDraft.members.size})`}</strong>
        <input type="search" value={groupDraft.search} placeholder={en?'Search plate or model':'ابحث باللوحة أو الطراز'} onChange={e=>setGroupDraft({...groupDraft,search:e.target.value})}/></div>
      <div className="nq-er-pick">{searchVehicles(data.vehicles,groupDraft.search,data.groups).map(vehicle=>{
        const elsewhere=vehicle.group_id!==null&&vehicle.group_id!==groupDraft.id;
        return <label key={vehicle.id}><input type="checkbox" checked={groupDraft.members.has(vehicle.id)} onChange={e=>{const members=new Set(groupDraft.members);if(e.target.checked)members.add(vehicle.id);else members.delete(vehicle.id);setGroupDraft({...groupDraft,members});}}/>
          <span dir="ltr">{vehicle.plate}</span><small>{vehicle.make_model} · {vehicle.vehicle_class}{elsewhere?` · ${en?'now in':'حالياً في'} ${groupName(vehicle.group_id)}`:''}</small></label>;})}</div>
      <small className="nq-er-help">{en?'A vehicle is in one group. Ticking a vehicle of another group moves it here.':'المركبة تكون في مجموعة واحدة. اختيار مركبة من مجموعة أخرى ينقلها إلى هنا.'}</small>
      <div className="nq-er-actions"><button type="button" className="primary" disabled={busy} onClick={saveGroup}>{en?'Save group':'حفظ المجموعة'}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>{setGroupDraft(null);setMessage('');}}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}
    {!groupDraft&&<div className="nq-er-groups">
      {classGroups.map(group=><article key={group.id} className={group.rule?'has-rule':''}>
        <header><strong dir="auto">{group.name}</strong><span>{group.vehicles} {en?'vehicles':'مركبة'}</span></header>
        {group.rule?<p>{valuesLine(group.rule,lang)}<small>{offLine(group.rule.enabled,lang)}</small></p>:<p className="is-follow">{en?'No rule of its own: its vehicles follow their class or the company default.':'بلا قاعدة خاصة: مركباتها تتبع فئتها أو قيم الشركة.'}</p>}
        <footer>
          <RowMenu lang={lang} label={en?`Actions for ${group.name}`:`إجراءات ${group.name}`} items={[
            {id:'rule',label:group.rule?(en?'Edit rule':'تعديل القاعدة'):(en?'Set a rule':'ضبط قاعدة'),onSelect:()=>openRule({kind:'group',id:group.id,label:group.name},group.rule||data.company,group.rule,group.rule?typeOfValues(group.rule):'light')},
            {id:'members',label:en?'Name & vehicles':'الاسم والمركبات',onSelect:()=>{setGroupDraft({id:group.id,name:group.name,members:new Set(data.vehicles.filter(v=>v.group_id===group.id).map(v=>v.id)),search:''});setRule(null);setMessage('');}},
            ...(group.rule?[{id:'clear',label:en?'Remove rule':'إزالة القاعدة',onSelect:()=>void clearRule('group',group.id,group.name)}]:[]),
            {id:'delete',label:en?'Delete group':'حذف المجموعة',danger:true,onSelect:()=>void deleteGroup(group)}]}/>
        </footer>
      </article>)}
      {classGroups.length===0&&<p className="nq-er-help">{en?'No groups yet. Each vehicle class can already have its own values above; make a group when some vehicles need a different rule.':'لا مجموعات بعد. لكل فئة مركبات قيمها الخاصة أعلاه إن أردت؛ أنشئ مجموعة عندما تحتاج بعض المركبات إلى قاعدة مختلفة.'}</p>}
    </div>}
    </details>

    <details className="nq-er-fold"><summary><b>3</b>{en?`Vehicles and their rules (${classVehicles.length} · ${counts.vehicle} exceptions)`:`المركبات وقواعدها (${classVehicles.length} · ${counts.vehicle} استثناء)`}</summary>
    <div className="nq-er-head"><div><h4><b>3</b>{en?'Vehicles: which rule judges each one':'المركبات: أي قاعدة تحكم كل مركبة'}</h4>
      <small>{en?`${counts.vehicle} by their own exception · ${counts.group} by a group · ${counts.class} by their class · ${counts.company} by the company default`:`${counts.vehicle} باستثناء خاص · ${counts.group} بمجموعة · ${counts.class} بفئتها · ${counts.company} بقيم الشركة`}</small></div></div>
    <div className="nq-er-filter"><input type="search" value={search} placeholder={en?'Search plate, model or group':'ابحث باللوحة أو الطراز أو المجموعة'} onChange={e=>setSearch(e.target.value)}/>
      <label><input type="checkbox" checked={onlyExceptions} onChange={e=>setOnlyExceptions(e.target.checked)}/><span>{en?'Only exceptions':'الاستثناءات فقط'}</span></label></div>
    <div className="table-wrap"><table className="nq-er-table">
      <thead><tr><th>{en?'Vehicle':'المركبة'}</th><th>{en?'Class':'الفئة'}</th><th>{en?'Group':'المجموعة'}</th><th>{en?'Judged by':'تُحكم بـ'}</th><th>{en?'Speed · harsh acc. / braking':'السرعة · تسارع / فرملة'}</th><th>{en?'Exception':'استثناء'}</th></tr></thead>
      <tbody>
        {shown.map(vehicle=><tr key={vehicle.id}>
          <td><strong dir="ltr">{vehicle.plate}</strong><small>{vehicle.make_model}</small></td>
          <td><span className={'nq-vclass nq-vclass-'+vehicle.vehicle_class.toLowerCase()}>{vehicle.vehicle_class}</span></td>
          <td dir="auto">{groupName(vehicle.group_id)||'—'}</td>
          <td><span className={'nq-er-source is-'+vehicle.source}>{sourceText(vehicle.source,lang,groupName(vehicle.group_id),vehicle.vehicle_class)}</span></td>
          <td>{valuesLine(vehicle.values,lang)}<small>{offLine(vehicle.enabled,lang)}</small></td>
          <td><RowMenu lang={lang} label={en?`Actions for ${vehicle.plate}`:`إجراءات ${vehicle.plate}`} items={[
            {id:'rule',label:vehicle.rule?(en?'Edit exception':'تعديل الاستثناء'):(en?'Add an exception':'إضافة استثناء'),onSelect:()=>openRule({kind:'vehicle',id:vehicle.id,label:vehicle.plate},vehicle.rule||vehicle.values,vehicle.rule,typeOfClass(vehicle.vehicle_class))},
            ...(vehicle.rule?[{id:'clear',label:en?'Remove exception':'إزالة الاستثناء',danger:true,onSelect:()=>void clearRule('vehicle',vehicle.id,vehicle.plate)}]:[])]}/></td>
        </tr>)}
        {shown.length===0&&<tr><td colSpan={6}>{en?'No vehicles match.':'لا مركبات مطابقة.'}</td></tr>}
      </tbody></table></div>
    </details>
  </div>;
}
