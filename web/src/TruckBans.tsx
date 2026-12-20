// Truck ban times (the owner, 20 December 2026): the hours trucks may not enter a city or use a road, the truck's role (normal,
// service, exempt), whether an entry during a ban counts in the driver's score, and the entries of the last 30 days. National rules
// are kept by the Super Admin for every company; a company turns one off for itself and adds its own. The server checks and keeps
// them (backend/app/features/truck_bans.py); what is shown is decided in truckBansUi.ts.
import { useEffect, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import TruckBanUpdates from './TruckBanUpdates';
import { bansShown, cityName, type Catalog } from './placesUi';
import { ROLES, bannedNow, dayName, emptyDraft, fromDraft, outline, roleText, ruleSummary, toDraft, type Draft, type Lang, type Rule } from './truckBansUi';

type Truck = {vehicle_id:number;plate_number:string;vehicle_class:string;truck_role:string};
type Entry = {id:number;entered_at:string;rule_name:string;plate_number:string|null;full_name:string|null;lat:number;lon:number};
type Data = {rules:Rule[];trucks:Truck[];entries:Entry[];scores:boolean;points:number;can_edit:boolean;can_edit_national:boolean;driver_cities?:string[];countries?:string[]};
type Editing = {id:number|null;national:boolean;country:string;cities:string[]};
type Props = {lang:Lang;companyId:string;load:(path:string,options?:RequestInit)=>Promise<unknown>;
  // each truck class has its own list (20 December 2026): the rules, trucks and entries of this class only
  vehicleClass:'HV'|'MT'};

export default function TruckBans({lang,companyId,load,vehicleClass}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Data|null>(null);
  const [editing,setEditing] = useState<Editing|null>(null);
  const [draft,setDraft] = useState<Draft>(emptyDraft());
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const [showAll,setShowAll] = useState(false);   // every city, not only those of the company's drivers
  const [places,setPlaces] = useState<Catalog|null>(null);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';
  const company = companyId?{company_id:Number(companyId)}:{};

  useEffect(()=>{
    let alive=true;
    loader.current(`/api/v1/fleet/truck-bans${query}`).then(reply=>{if(alive)setData(reply as Data);}).catch(e=>{if(alive)setMessage(String(e));});
    return ()=>{alive=false;};
  },[query,reload]);

  useEffect(()=>{loader.current('/api/v1/fleet/places').then(r=>setPlaces(r as Catalog)).catch(()=>{});},[]);
  const run = async(work:()=>Promise<unknown>,done:string)=>{
    setBusy(true);setMessage('');
    try{await work();setEditing(null);setReload(n=>n+1);setMessage(done);}
    catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };
  const saved = en?'Saved. Truck phones receive it within a few minutes.':'تم الحفظ. تصل إلى جوالات الشاحنات خلال دقائق.';
  const open = (rule:Rule|null,national:boolean)=>{setEditing({id:rule?.id??null,national,country:rule?.country||data?.countries?.[0]||'SA',cities:rule?.cities||[]});setDraft(rule?toDraft(rule):emptyDraft());setMessage('');};
  const save = ()=>{
    if(!editing)return;
    const {rule,problem}=fromDraft(draft,lang);
    if(!rule){setMessage(problem||'');return;}
    const body=JSON.stringify({rule:{...rule,vehicle_class:vehicleClass,country:editing.country,cities:editing.cities},...company,national:editing.national});
    void run(()=>loader.current(editing.id?`/api/v1/fleet/truck-bans/${editing.id}`:'/api/v1/fleet/truck-bans',{method:editing.id?'PUT':'POST',body}),saved);
  };
  const remove = (rule:Rule)=>{
    if(typeof window!=='undefined'&&!window.confirm(en?`Remove "${rule.name_en}"?`:`حذف "${rule.name_ar}"؟`))return;
    void run(()=>loader.current(`/api/v1/fleet/truck-bans/${rule.id}`,{method:'DELETE'}),en?'Removed.':'تم الحذف.');
  };
  const optOut = (rule:Rule,off:boolean)=>void run(()=>loader.current(`/api/v1/fleet/truck-bans/${rule.id}/opt-out`,{method:'PUT',body:JSON.stringify({...company,opted_out:off})}),saved);
  const setScores = (on:boolean)=>void run(()=>loader.current('/api/v1/fleet/truck-bans-settings',{method:'PUT',body:JSON.stringify({...company,scores:on})}),saved);
  const setRole = (truck:Truck,role:string)=>void run(()=>loader.current(`/api/v1/fleet/truck-bans-vehicles/${truck.vehicle_id}`,{method:'PUT',body:JSON.stringify({truck_role:role})}),saved);
  const set = (patch:Partial<Draft>)=>setDraft(d=>({...d,...patch}));

  if(!data)return <div className="nq-iva"><p className="nq-er-help">{message||(en?'Loading truck ban times…':'جارٍ تحميل أوقات منع الشاحنات…')}</p></div>;
  const now=new Date();
  const name=(r:Rule)=>en?r.name_en:r.name_ar;
  const siteCities=data.driver_cities||[];   // the cities of the company's drivers
  const mine=bansShown(data.rules.filter(r=>!r.vehicle_class||r.vehicle_class===vehicleClass),siteCities,showAll);
  const national=mine.filter(r=>r.national), own=mine.filter(r=>!r.national);
  const trucks=data.trucks.filter(t=>t.vehicle_class===vehicleClass);
  const plates=new Set(trucks.map(t=>t.plate_number));
  const entries=data.entries.filter(x=>x.plate_number!==null&&plates.has(x.plate_number));
  const row=(r:Rule)=>{
    const on=!r.opted_out&&bannedNow(r,now);
    const mayEdit=r.national?data.can_edit_national:data.can_edit;
    return <tr key={r.id} className={r.opted_out||!r.enabled?'is-off':''}>
      <td><strong>{name(r)}</strong>{r.seasonal&&<small className="nq-tb-tag">{en?'Seasonal':'موسمي'}</small>}{!r.enabled&&<small className="nq-tb-tag">{en?'Off':'متوقف'}</small>}
        {r.note&&<div><small className="nq-tb-note">{r.note}</small></div>}</td>
      <td>{ruleSummary(r,lang)}</td>
      <td>{on?<span className="nq-tb-now is-on">{en?'Ban on now':'المنع سارٍ الآن'}</span>:<span className="nq-tb-now">{en?'Allowed now':'مسموح الآن'}</span>}</td>
      <td><div className="nq-tb-actions">
        {r.national&&data.can_edit&&<label className="nq-tb-switch"><input type="checkbox" checked={!r.opted_out} disabled={busy} onChange={e=>optOut(r,!e.target.checked)}/>{en?'Applies to us':'تنطبق علينا'}</label>}
        {mayEdit&&<RowMenu lang={lang} label={en?`Actions for ${r.name_en}`:`إجراءات ${r.name_ar}`} items={[
          {id:'edit',label:en?'Edit':'تعديل',disabled:busy,onSelect:()=>open(r,!!r.national)},
          {id:'remove',label:en?'Remove':'حذف',danger:true,disabled:busy,onSelect:()=>remove(r)}]}/>}
      </div></td></tr>;
  };
  const table=(rules:Rule[])=><table><thead><tr><th>{en?'Rule':'القاعدة'}</th><th>{en?'When':'متى'}</th><th>{en?'Now':'الآن'}</th><th></th></tr></thead>
    <tbody>{rules.map(row)}</tbody></table>;
  const shape=outline(fromDraft({...draft,name_en:'xx',name_ar:'xx',group:draft.group||'xx'},lang).rule?.area.points??[]);

  return <div className="nq-iva nq-tb" dir={en?'ltr':'rtl'}>
    <div className="nq-er-head"><div><h4>{en?`Truck ban times · ${vehicleClass}`:`أوقات منع الشاحنات · ${vehicleClass}`}</h4>
      <small>{en?'This class\'s own list. The driver hears a buzzer and a voice before entering a city or road under ban, 30 and 10 minutes before a ban starts while inside, and when inside during the ban. Entries are listed below.'
        :'قائمة هذه الفئة الخاصة. يسمع السائق بزراً وصوتاً قبل دخول مدينة أو طريق وقت المنع، وقبل بدء المنع بـ30 و10 دقائق وهو بالداخل، وعند وجوده داخلها وقت المنع. حالات الدخول في الأسفل.'}</small></div></div>
    {data.can_edit_national&&<TruckBanUpdates lang={lang} rules={data.rules} load={load} onApplied={()=>setReload(n=>n+1)}/>}
    <p className="nq-tb-warning">{en?'National times come from Muroor announcements. Check them against the latest announcement before relying on them; road lines are approximate and start off.'
      :'الأوقات الوطنية مأخوذة من إعلانات المرور. راجعها مع آخر إعلان قبل الاعتماد عليها؛ خطوط الطرق تقريبية وتبدأ متوقفة.'}</p>

    <label className="nq-tb-switch nq-tb-cities"><input type="checkbox" checked={showAll||siteCities.length===0} disabled={siteCities.length===0} onChange={e=>setShowAll(e.target.checked)}/>
      {siteCities.length?(en?`Show every city (now: ${siteCities.map(c=>places?cityName(places,c,lang):c).join(', ')})`:`عرض كل المدن (الآن: ${siteCities.map(c=>places?cityName(places,c,lang):c).join('، ')})`)
        :(en?'Showing every city: set your drivers\' city to see only theirs.':'تُعرض كل المدن: حدّد مدن سائقيك لترى مدنهم فقط.')}</label>
    <h5>{en?'National rules':'القواعد الوطنية'}{data.can_edit_national&&<button type="button" className="nq-tb-add" disabled={busy} onClick={()=>open(null,true)}>{en?'+ National rule':'+ قاعدة وطنية'}</button>}</h5>
    {table(national)}
    <h5>{en?'Our own rules':'قواعدنا الخاصة'}{data.can_edit&&<button type="button" className="nq-tb-add" disabled={busy} onClick={()=>open(null,false)}>{en?'+ Rule':'+ قاعدة'}</button>}</h5>
    {own.length?table(own):<p className="nq-er-help">{en?'None yet. Add a site, a road or a city with your own hours.':'لا توجد بعد. أضف موقعاً أو طريقاً أو مدينة بأوقاتك الخاصة.'}</p>}

    {editing&&<div className="nq-iva-editor nq-tb-editor">
      <h5>{editing.national?(en?'National rule (all companies)':'قاعدة وطنية (كل الشركات)'):(en?'Our rule':'قاعدتنا')}</h5>
      <div className="nq-tb-grid">
        <label>{en?'Name (English)':'الاسم (إنجليزي)'}<input value={draft.name_en} onChange={e=>set({name_en:e.target.value})} dir="ltr" placeholder="Riyadh: truck ban"/></label>
        <label>{en?'Name (Arabic)':'الاسم (عربي)'}<input value={draft.name_ar} onChange={e=>set({name_ar:e.target.value})} dir="rtl" placeholder="الرياض: منع الشاحنات"/></label>
        <label>{en?'City or group':'المدينة أو المجموعة'}<input value={draft.group} onChange={e=>set({group:e.target.value})} dir="ltr" placeholder="riyadh"/>
          <small>{en?'A seasonal rule pauses the ordinary rules of the same group.':'القاعدة الموسمية توقف القواعد العادية في المجموعة نفسها.'}</small></label>
        <label>{en?'Applies to':'تنطبق على'}<select value={draft.audience} onChange={e=>set({audience:e.target.value as Draft['audience']})}>
          <option value="normal">{en?'Normal trucks':'الشاحنات العادية'}</option><option value="service">{en?'Service trucks':'الشاحنات الخدمية'}</option><option value="all">{en?'All trucks':'كل الشاحنات'}</option></select></label>
      </div>
      <fieldset className="nq-tb-days"><legend>{en?'Days':'الأيام'}</legend>
        {[0,1,2,3,4,5,6].map(d=><label key={d}><input type="checkbox" checked={draft.days.includes(d)} onChange={e=>set({days:e.target.checked?[...draft.days,d]:draft.days.filter(x=>x!==d)})}/>{dayName(d,lang)}</label>)}</fieldset>
      <div className="nq-tb-grid">
        <label>{en?'Ban hours (Riyadh time)':'ساعات المنع (بتوقيت الرياض)'}<input value={draft.windows} onChange={e=>set({windows:e.target.value})} dir="ltr" placeholder="06:00-09:00, 15:00-18:00"/>
          <small>{en?'An end before the start runs past midnight (14:00-02:00).':'النهاية قبل البداية تعني بعد منتصف الليل (14:00-02:00).'}</small></label>
        <label>{en?'From (optional)':'من (اختياري)'}<input type="date" value={draft.valid_from} onChange={e=>set({valid_from:e.target.value})}/></label>
        <label>{en?'To (optional)':'إلى (اختياري)'}<input type="date" value={draft.valid_to} onChange={e=>set({valid_to:e.target.value})}/></label>
        <label className="nq-tb-check"><input type="checkbox" checked={draft.seasonal} onChange={e=>set({seasonal:e.target.checked})}/>{en?'Seasonal (Ramadan, Hajj…)':'موسمية (رمضان، الحج…)'}</label>
        <label className="nq-tb-check"><input type="checkbox" checked={draft.enabled} onChange={e=>set({enabled:e.target.checked})}/>{en?'On':'مفعّلة'}</label>
      </div>
      {places&&<fieldset className="nq-tb-days"><legend>{en?'Cities it covers (who sees it)':'المدن التي تشملها (من يراها)'}</legend>
        <select aria-label={en?'Country':'الدولة'} value={editing.country} onChange={e=>setEditing({...editing,country:e.target.value,cities:[]})}>
          {places.countries.map(c=><option key={c.code} value={c.code}>{en?c.en:c.ar}</option>)}</select>
        {places.cities.filter(c=>c.country===editing.country).map(c=><label key={c.code}><input type="checkbox" checked={editing.cities.includes(c.code)}
          onChange={e=>setEditing({...editing,cities:e.target.checked?[...editing.cities,c.code]:editing.cities.filter(x=>x!==c.code)})}/>{en?c.en:c.ar}</label>)}</fieldset>}
      <div className="nq-tb-area">
        <div>
          <label>{en?'Place':'المكان'}<select value={draft.kind} onChange={e=>set({kind:e.target.value as Draft['kind']})}>
            <option value="polygon">{en?'Area (city, site)':'منطقة (مدينة، موقع)'}</option><option value="road">{en?'Road (a line)':'طريق (خط)'}</option></select></label>
          {draft.kind==='road'&&<label>{en?'Road width (m)':'عرض الطريق (م)'}<input type="number" min={20} max={500} value={draft.width_m} onChange={e=>set({width_m:e.target.value})}/></label>}
          <label>{en?'Points: latitude, longitude, one per line':'النقاط: خط العرض، خط الطول، نقطة في كل سطر'}
            <textarea rows={6} value={draft.points} onChange={e=>set({points:e.target.value})} dir="ltr" placeholder={'24.40, 46.40\n24.40, 47.05\n25.05, 47.05\n25.05, 46.40'}/></label>
          <small>{en?'Copy a point from Google Maps (right-click → the numbers).':'انسخ النقطة من خرائط Google (زر الفأرة الأيمن ← الأرقام).'}</small>
        </div>
        <svg className="nq-tb-shape" viewBox="0 0 120 120" role="img" aria-label={en?'Shape preview':'معاينة الشكل'}>
          {shape&&(draft.kind==='polygon'?<polygon points={shape}/>:<polyline points={shape}/>)}</svg>
      </div>
      <label>{en?'Note (source)':'ملاحظة (المصدر)'}<input value={draft.note} onChange={e=>set({note:e.target.value})}/></label>
      <div className="nq-iva-actions"><button type="button" className="primary" disabled={busy} onClick={save}>{en?'Save':'حفظ'}</button>
        <button type="button" disabled={busy} onClick={()=>setEditing(null)}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}

    <h5>{en?'Trucks':'الشاحنات'}</h5>
    {trucks.length?<table><thead><tr><th>{en?'Vehicle':'المركبة'}</th><th>{en?'Class':'الفئة'}</th><th>{en?'Role':'الدور'}</th></tr></thead><tbody>
      {trucks.map(t=><tr key={t.vehicle_id}><td dir="ltr">{t.plate_number}</td><td>{t.vehicle_class}</td>
        <td>{data.can_edit?<select value={t.truck_role} disabled={busy} onChange={e=>setRole(t,e.target.value)}>{ROLES.map(r=><option key={r} value={r}>{roleText(r,lang)}</option>)}</select>:roleText(t.truck_role,lang)}</td></tr>)}
    </tbody></table>:<p className="nq-er-help">{en?`No ${vehicleClass} vehicles. Set a vehicle\'s class on its page.`:`لا توجد مركبات ${vehicleClass}. حدّد فئة المركبة من صفحتها.`}</p>}
    <p className="nq-er-help">{en?'Service: trucks with a municipal service permit (their own hours). Exempt: a permit to enter at any time — no warnings.':'خدمية: شاحنات بتصريح خدمات (لها أوقاتها). مستثناة: تصريح دخول في أي وقت — بلا تنبيهات.'}</p>

    <label className="nq-tb-switch nq-tb-score"><input type="checkbox" checked={data.scores} disabled={!data.can_edit||busy} onChange={e=>setScores(e.target.checked)}/>
      {en?`Count an entry during a ban in the driver's score (−${data.points} points each)`:`احتساب الدخول وقت المنع في تقييم السائق (−${data.points} نقاط لكل مرة)`}</label>

    <h5>{en?'Entries during a ban (30 days)':'الدخول وقت المنع (30 يوماً)'}</h5>
    {entries.length?<table><thead><tr><th>{en?'When':'متى'}</th><th>{en?'Vehicle':'المركبة'}</th><th>{en?'Driver':'السائق'}</th><th>{en?'Rule':'القاعدة'}</th><th></th></tr></thead><tbody>
      {entries.map(x=><tr key={x.id}><td dir="ltr">{new Date(x.entered_at).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',dateStyle:'medium',timeStyle:'short'})}</td>
        <td dir="ltr">{x.plate_number??'—'}</td><td>{x.full_name??'—'}</td><td>{x.rule_name}</td>
        <td><a href={`https://www.google.com/maps?q=${x.lat},${x.lon}`} target="_blank" rel="noreferrer">{en?'Map':'الخريطة'}</a></td></tr>)}
    </tbody></table>:<p className="nq-er-help">{en?'None.':'لا يوجد.'}</p>}
    {message&&<p className="nq-er-help" role="status">{message}</p>}
  </div>;
}
