// The tiles at the top of Event rules (20 December 2026, the owner): Company default and the five vehicle classes. Each tile says
// what the class has of its own (values, events, in-vehicle alerts) and how many vehicles it holds (the owner, 20 December 2026);
// tapping it opens the class in the tabs below.
import { useEffect, useRef, useState } from 'react';
import { countLine, tileLine, vehiclesByClass, type Lang, type Scope } from './rulesByClassUi';

type Props = {lang:Lang;companyId:string;scope:Scope;classes:readonly Exclude<Scope,'all'>[];ownValues:Record<string,boolean>;
  name:(cls:Exclude<Scope,'all'>)=>string;covers:(cls:Exclude<Scope,'all'>)=>string;refreshKey:number;
  load:(path:string,options?:RequestInit)=>Promise<unknown>;onPick:(scope:Scope)=>void};

export default function ClassTiles({lang,companyId,scope,classes,ownValues,name,covers,refreshKey,load,onPick}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [own,setOwn] = useState<{switches:Record<string,boolean>;alerts:Record<string,boolean>}>({switches:{},alerts:{}});
  const [counts,setCounts] = useState<Record<string,number>|null>(null);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';
  useEffect(()=>{
    let alive=true;
    Promise.all([loader.current(`/api/v1/fleet/event-rules${query}`).catch(()=>null),loader.current(`/api/v1/fleet/in-vehicle-alerts${query}`).catch(()=>null)])
      .then(([rules,alerts])=>{
        if(!alive)return;
        const r=(rules as {classes?:Record<string,{switches?:unknown}>}|null)?.classes||{};
        const list=(rules as {vehicles?:{vehicle_class?:string|null}[]}|null)?.vehicles;
        setCounts(Array.isArray(list)?vehiclesByClass(list):null);
        const a=(alerts as {classes?:Record<string,unknown>}|null)?.classes||{};
        setOwn({switches:Object.fromEntries(Object.entries(r).map(([k,v])=>[k,!!v?.switches])),alerts:Object.fromEntries(Object.entries(a).map(([k,v])=>[k,!!v]))});
      });
    return ()=>{alive=false;};
  },[query,refreshKey]);
  return <div className="nq-class-tiles" role="group" aria-label={en?'Company default and vehicle classes':'قيم الشركة وفئات المركبات'}>
    <button type="button" className={'nq-class-tile'+(scope==='all'?' is-active':'')} aria-pressed={scope==='all'} onClick={()=>onPick('all')}>
      <b>{en?'Company default':'قيم الشركة'}</b><small>{en?'All vehicles':'كل المركبات'}</small>
      {counts&&<span className="nq-class-count">{countLine(counts.all,lang)}</span>}</button>
    {classes.map(cls=><button key={cls} type="button" title={covers(cls)} className={'nq-class-tile'+(scope===cls?' is-active':'')} aria-pressed={scope===cls} onClick={()=>onPick(cls)}>
      <b><span className={'nq-vclass nq-vclass-'+cls.toLowerCase()}>{cls}</span> {name(cls)}</b>
      <small>{tileLine({values:ownValues[cls],switches:own.switches[cls],alerts:own.alerts[cls]},lang)}</small>
      {counts&&<span className={'nq-class-count'+(counts[cls]?'':' is-zero')}>{countLine(counts[cls]||0,lang)}</span>}</button>)}
  </div>;
}
