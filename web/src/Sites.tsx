// Sites & countries (20 December 2026, the owner): to sell outside Saudi Arabia, and to show each company only the truck bans of the
// cities where it works. As the big fleet platforms do: the company has a country; drivers and vehicles belong to sites (depots,
// branches), each in a country and a city with its own time zone. A driver is in the site of his "Site / Branch". The server keeps
// them (backend/app/features/sites.py); what is shown is decided in sitesUi.ts.
import { useEffect, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import { cityName, countryName, emptySite, siteProblem, type Catalog, type Lang, type Site, type SiteDraft } from './sitesUi';

type Data = {country:string;can_edit:boolean;sites:Site[];site_names_without_site:{name:string;city:string|null}[]};
type Props = {lang:Lang;companyId:string;vehicles:{id:number;plate_number:string;company_id:number}[];load:(path:string,options?:RequestInit)=>Promise<unknown>};

export default function Sites({lang,companyId,vehicles,load}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Data|null>(null);
  const [places,setPlaces] = useState<Catalog|null>(null);
  const [draft,setDraft] = useState<SiteDraft|null>(null);
  const [picking,setPicking] = useState<{site:Site;ids:Set<number>}|null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';
  const company = companyId?{company_id:Number(companyId)}:{};

  useEffect(()=>{loader.current('/api/v1/fleet/places').then(r=>setPlaces(r as Catalog)).catch(()=>{});},[]);
  useEffect(()=>{
    let alive=true;
    loader.current(`/api/v1/fleet/sites${query}`).then(r=>{if(alive)setData(r as Data);}).catch(e=>{if(alive)setMessage(String(e));});
    return ()=>{alive=false;};
  },[query,reload]);

  const run = async(work:()=>Promise<unknown>,done:string)=>{
    setBusy(true);setMessage('');
    try{await work();setDraft(null);setPicking(null);setReload(n=>n+1);setMessage(done);}
    catch(e){setMessage(String(e).replace(/^Error: /,''));}
    finally{setBusy(false);}
  };
  const saved = en?'Saved.':'تم الحفظ.';
  const save = ()=>{
    if(!draft)return;
    const problem=siteProblem(draft,lang);
    if(problem){setMessage(problem);return;}
    const body=JSON.stringify({site:{name:draft.name,country:draft.country,city:draft.city||null,timezone:draft.timezone||null},...company});
    void run(()=>loader.current(draft.id?`/api/v1/fleet/sites/${draft.id}`:'/api/v1/fleet/sites',{method:draft.id?'PUT':'POST',body}),saved);
  };
  const remove = (site:Site)=>{
    if(typeof window!=='undefined'&&!window.confirm(en?`Remove the site "${site.name}"?`:`حذف الموقع «${site.name}»؟`))return;
    void run(()=>loader.current(`/api/v1/fleet/sites/${site.id}`,{method:'DELETE'}),en?'Removed.':'تم الحذف.');
  };
  const setCountry = (country:string)=>void run(()=>loader.current('/api/v1/fleet/sites-country',{method:'PUT',body:JSON.stringify({country,...company})}),saved);
  const saveVehicles = ()=>{
    if(!picking)return;
    void run(()=>loader.current(`/api/v1/fleet/sites/${picking.site.id}/vehicles`,{method:'PUT',body:JSON.stringify({vehicle_ids:[...picking.ids]})}),saved);
  };

  if(!data||!places)return <div className="nq-sites"><p className="nq-er-help">{message||(en?'Loading sites…':'جارٍ تحميل المواقع…')}</p></div>;
  const mine=vehicles.filter(v=>!companyId||String(v.company_id)===companyId);
  const cities=(country:string)=>places.cities.filter(c=>c.country===country);
  const zoneOf=(country:string)=>places.countries.find(c=>c.code===country)?.timezone||'Asia/Riyadh';

  return <div className="nq-sites" dir={en?'ltr':'rtl'}>
    <div className="nq-er-head"><div><h4>{en?'Sites & countries':'المواقع والدول'}</h4>
      <small>{en?'Each driver and vehicle belongs to a site in a country and a city. Truck ban times show the cities of your sites; a truck is still warned about bans wherever it drives in your countries.'
        :'كل سائق ومركبة ينتمي إلى موقع في دولة ومدينة. تعرض أوقات منع الشاحنات مدن مواقعك، وتبقى الشاحنة تُنبَّه أينما سارت في دولك.'}</small></div></div>

    <label className="nq-sites-country">{en?'Company country':'دولة الشركة'}
      <select value={data.country} disabled={!data.can_edit||busy} onChange={e=>setCountry(e.target.value)}>
        {places.countries.map(c=><option key={c.code} value={c.code}>{en?c.en:c.ar}</option>)}</select>
      <small>{en?'Sets the default for new sites (time zone).':'الافتراضي للمواقع الجديدة (المنطقة الزمنية).'}</small></label>

    {data.site_names_without_site.length>0&&<div className="nq-sites-note">
      <strong>{en?'Drivers are in sites that are not set up yet:':'سائقون في مواقع لم تُضبط بعد:'}</strong>
      {data.site_names_without_site.map(item=><span key={item.name} dir="auto">{item.name}{data.can_edit&&<button type="button" className="refresh" disabled={busy}
        onClick={()=>setDraft({...emptySite(data.country,zoneOf(data.country)),name:item.name,city:item.city||''})}>{en?'Set up':'ضبط'}</button>}</span>)}</div>}

    <div className="nq-sites-head"><h5>{en?`Sites (${data.sites.length})`:`المواقع (${data.sites.length})`}</h5>
      {data.can_edit&&<button type="button" className="primary" disabled={busy} onClick={()=>setDraft(emptySite(data.country,zoneOf(data.country)))}>{en?'+ Site':'+ موقع'}</button>}</div>
    {data.sites.length?<table><thead><tr><th>{en?'Site':'الموقع'}</th><th>{en?'City':'المدينة'}</th><th>{en?'Country':'الدولة'}</th><th>{en?'Time zone':'المنطقة الزمنية'}</th>
      <th>{en?'Drivers':'السائقون'}</th><th>{en?'Vehicles':'المركبات'}</th><th></th></tr></thead><tbody>
      {data.sites.map(site=><tr key={site.id}><td dir="auto"><strong>{site.name}</strong></td>
        <td>{site.city?cityName(places,site.city,lang):<span className="nq-sites-missing">{en?'Not set':'غير محددة'}</span>}</td>
        <td>{countryName(places,site.country,lang)}</td><td dir="ltr">{site.timezone}</td><td>{site.drivers}</td><td>{site.vehicle_ids.length}</td>
        <td>{data.can_edit&&<RowMenu lang={lang} label={en?`Actions for ${site.name}`:`إجراءات ${site.name}`} items={[
          {id:'edit',label:en?'Edit':'تعديل',onSelect:()=>setDraft({id:site.id,name:site.name,country:site.country,city:site.city||'',timezone:site.timezone})},
          {id:'vehicles',label:en?'Vehicles of this site':'مركبات هذا الموقع',onSelect:()=>setPicking({site,ids:new Set(site.vehicle_ids)})},
          {id:'delete',label:site.drivers?(en?`Remove (move its ${site.drivers} drivers first)`:`حذف (انقل سائقيه الـ${site.drivers} أولاً)`):(en?'Remove':'حذف'),danger:true,disabled:site.drivers>0,onSelect:()=>remove(site)}]}/>}</td></tr>)}
    </tbody></table>:<p className="nq-er-help">{en?'No sites yet.':'لا مواقع بعد.'}</p>}

    {draft&&<div className="nq-iva-editor nq-sites-editor">
      <h5>{draft.id?(en?'Edit site':'تعديل الموقع'):(en?'New site':'موقع جديد')}</h5>
      <div className="nq-tb-grid">
        <label>{en?'Name':'الاسم'}<input value={draft.name} onChange={e=>setDraft({...draft,name:e.target.value})} dir="auto"/>
          {draft.id&&<small>{en?'A new name is given to its drivers too.':'يُطبَّق الاسم الجديد على سائقيه أيضاً.'}</small>}</label>
        <label>{en?'Country':'الدولة'}<select value={draft.country} onChange={e=>setDraft({...draft,country:e.target.value,city:'',timezone:zoneOf(e.target.value)})}>
          {places.countries.map(c=><option key={c.code} value={c.code}>{en?c.en:c.ar}</option>)}</select></label>
        <label>{en?'City':'المدينة'}<select value={draft.city} onChange={e=>setDraft({...draft,city:e.target.value})}>
          <option value="">{en?'Not listed':'غير مدرجة'}</option>
          {cities(draft.country).map(c=><option key={c.code} value={c.code}>{en?c.en:c.ar}</option>)}</select></label>
        <label>{en?'Time zone':'المنطقة الزمنية'}<input value={draft.timezone} dir="ltr" onChange={e=>setDraft({...draft,timezone:e.target.value})}/></label>
      </div>
      <div className="nq-iva-actions"><button type="button" className="primary" disabled={busy} onClick={save}>{en?'Save':'حفظ'}</button>
        <button type="button" disabled={busy} onClick={()=>setDraft(null)}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}

    {picking&&<div className="nq-iva-editor nq-sites-editor">
      <h5>{en?`Vehicles of ${picking.site.name}`:`مركبات ${picking.site.name}`}</h5>
      <div className="nq-sites-pick">{mine.map(v=><label key={v.id}><input type="checkbox" checked={picking.ids.has(v.id)} onChange={e=>{const ids=new Set(picking.ids);if(e.target.checked)ids.add(v.id);else ids.delete(v.id);setPicking({...picking,ids});}}/>
        <span dir="ltr">{v.plate_number}</span></label>)}</div>
      <div className="nq-iva-actions"><button type="button" className="primary" disabled={busy} onClick={saveVehicles}>{en?'Save vehicles':'حفظ المركبات'}</button>
        <button type="button" disabled={busy} onClick={()=>setPicking(null)}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}
    {message&&<p className="nq-er-help" role="status">{message}</p>}
  </div>;
}
