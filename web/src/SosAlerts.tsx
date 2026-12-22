// SOS alerts (December 2026): a passenger (or a driver) held the SOS circle in the app. Each alert carries who, when, the bus he was
// on and the place the phone had, if it had one. A manager acknowledges it here; until then it stays at the top and the red strip
// shows on every page. What is shown is decided in attendanceUi.ts; the server's side is backend/app/features/passenger_accounts.py.
import { useEffect, useMemo, useRef, useState } from 'react';
import LiveFleetMap from './LiveFleetMap';
import { agoText, crashCheckText, crashText, hasPlace, sortAlerts, type CrashCheck, type SosAlert } from './attendanceUi';

type Lang = 'en'|'ar';
type Props = {lang:Lang;companyId:string;canAcknowledge:boolean;load:(path:string,options?:RequestInit)=>Promise<unknown>;onChanged?:()=>void};

export default function SosAlerts({lang,companyId,canAcknowledge,load,onChanged}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [alerts,setAlerts] = useState<SosAlert[]|null>(null);
  const [selected,setSelected] = useState<number|null>(null);
  const [note,setNote] = useState('');
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [now,setNow] = useState(()=>Date.now());
  // crash detection (December 2026): what the phones found in the last 30 days, trial findings included (features/crash_checks.py)
  const [crash,setCrash] = useState<{mode:string;checks:CrashCheck[]}|null>(null);
  useEffect(()=>{
    let alive=true;
    const q=new URLSearchParams();if(companyId)q.set('company_id',companyId);
    loader.current(`/api/v1/fleet/crash-checks?${q}`).then(r=>{if(alive){const v=r as {mode?:string;checks?:CrashCheck[]};setCrash({mode:String(v.mode||'trial'),checks:Array.isArray(v.checks)?v.checks:[]});}}).catch(()=>{if(alive)setCrash(null);});
    return ()=>{alive=false;};
  },[companyId]);
  const when = (iso:string)=>new Date(iso).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'});

  useEffect(()=>{
    let alive=true;
    const read=()=>{
      if(document.hidden)return;
      const q=new URLSearchParams();if(companyId)q.set('company_id',companyId);
      loader.current(`/api/v1/fleet/sos-alerts?${q}`).then(result=>{
        if(!alive)return;
        const list=sortAlerts((result as {alerts?:SosAlert[]}).alerts||[]);
        setAlerts(list);setNow(Date.now());
        // the newest open alert opens by itself, once
        setSelected(current=>current!==null?current:(list.find(a=>!a.acknowledged_at)?.id??null));
      }).catch(e=>{if(alive){setAlerts(current=>current||[]);setMessage(String(e));}});
    };
    read();
    const timer=window.setInterval(read,15000);
    return ()=>{alive=false;window.clearInterval(timer);};
  },[companyId]);

  const open = alerts?.find(a=>a.id===selected)||null;
  const pin = useMemo(()=>open&&hasPlace(open)?[open.latitude as number,open.longitude as number] as [number,number]:null,[open]);
  const focus = useMemo(()=>open&&hasPlace(open)?{latitude:open.latitude as number,longitude:open.longitude as number,key:`sos-${open.id}`}:null,[open]);
  const openCount = (alerts||[]).filter(a=>!a.acknowledged_at).length;

  const acknowledge = async(alert:SosAlert)=>{
    setBusy(true);setMessage('');
    try{
      await loader.current(`/api/v1/fleet/sos-alerts/${alert.id}/acknowledge`,{method:'POST',body:JSON.stringify({note:note.trim()})});
      const at=new Date().toISOString();
      setAlerts(list=>list?sortAlerts(list.map(a=>a.id===alert.id?{...a,acknowledged_at:at,note:note.trim()}:a)):list);
      setNote('');onChanged?.();
    }catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };

  return <section className="panel nq-lt nq-pt nq-sos" dir={en?'ltr':'rtl'}>
    <div className="nq-lt-top">
      <strong className={openCount?'nq-sos-count is-open':'nq-sos-count'}>{alerts===null?'…':openCount?(en?`${openCount} open SOS`:`${openCount} نداء استغاثة مفتوح`):(en?'No open SOS':'لا نداءات مفتوحة')}</strong>
      <div className="nq-lt-fresh"><span className="nq-lt-pulse">{en?'Checked every 15 seconds':'يُفحص كل ١٥ ثانية'}</span></div>
    </div>
    {message&&<div className="notice" role="status">{message}</div>}
    <div className="nq-lt-stage">
      <aside className="nq-lt-list" aria-label={en?'SOS alerts':'نداءات الاستغاثة'}>
        <div className="nq-lt-rows">
          {(alerts||[]).map(a=><button key={a.id} type="button" className={'nq-lt-feed-row '+(selected===a.id?'is-chosen':'')} aria-pressed={selected===a.id} onClick={()=>{setSelected(a.id);setNote('');}}>
            <span className={a.acknowledged_at?'nq-pt-badge nq-sos-badge is-done':'nq-pt-badge nq-sos-badge'} aria-hidden="true">!</span>
            <span className="nq-lt-row-text"><span className="nq-lt-row-line"><strong dir="auto">{a.name||(en?`Vehicle ${a.plate_number}`:`المركبة ${a.plate_number}`)}</strong><span className="nq-lt-age">{agoText(a.raised_at,now,lang)}</span></span>
              <span className="nq-lt-row-line nq-lt-row-sub"><span dir="auto">{crashText(a,lang)||a.plate_number||(en?'Not on a bus':'ليس في حافلة')}</span><span className="nq-lt-age">{a.acknowledged_at?(en?'Acknowledged':'تم الاطلاع'):(en?'OPEN':'مفتوح')}</span></span></span>
          </button>)}
          {alerts&&alerts.length===0&&<div className="nq-lt-none"><strong>{en?'No SOS alerts':'لا نداءات استغاثة'}</strong><span>{en?'An alert appears here when someone holds the SOS circle in the app for three seconds.':'يظهر النداء هنا عندما يضغط شخص دائرة الاستغاثة في التطبيق ثلاث ثوانٍ.'}</span></div>}
        </div>
      </aside>
      <div className="nq-lt-map">
        <LiveFleetMap lang={lang} positions={[]} zones={[]} events={[]} showZones={false} pin={pin} focus={focus} fitKey={`sos|${selected??0}`}/>
      </div>
      {open&&<aside className="nq-lt-panel" aria-label={en?`SOS alert ${open.id}`:`نداء استغاثة ${open.id}`}>
        <header className="nq-lt-panel-head"><div><strong>{open.crash?(en?'Possible crash':'احتمال حادث'):'SOS'} #{open.id}</strong>{open.acknowledged_at?<span className="nq-lt-pill">{en?'Acknowledged':'تم الاطلاع'}</span>:<span className="nq-lt-pill nq-sos-pill">{en?'Open':'مفتوح'}</span>}</div>
          <button type="button" className="nq-lt-panel-close" aria-label={en?'Close':'إغلاق'} onClick={()=>setSelected(null)}>×</button></header>
        <p className="nq-lt-panel-driver" dir="auto">{open.name||(en?'No driver is linked to the vehicle':'لا يوجد سائق مرتبط بالمركبة')}</p>
        {open.source==='tracker'&&<p><small>{en?'Panic button on the vehicle\u2019s tracker':'زر الطوارئ الموصول بجهاز تتبع المركبة'}</small></p>}
        {open.crash&&<p className="nq-sos-crash" data-crash>{crashText(open,lang)}. {en?'The phone felt a hard impact and the vehicle stopped. Call the driver first.':'رصد الهاتف صدمة قوية وتوقفت المركبة. اتصل بالسائق أولاً.'}</p>}
        <div className="nq-lt-panel-facts">
          <div><span>{en?'Raised':'وقت النداء'}</span><b>{when(open.raised_at)}</b></div>
          <div><span>{en?'Account':'الحساب'}</span><b>{open.source==='tracker'?(en?'Vehicle tracker':'جهاز تتبع المركبة'):open.kind==='passenger'?(en?'Passenger':'راكب'):(en?'Driver':'سائق')}</b></div>
          <div className="is-wide"><span>{en?'Phone':'الجوال'}</span><b dir="ltr">{open.phone?<a href={`tel:${open.phone}`}>{open.phone}</a>:'—'}</b></div>
          <div className="is-wide"><span>{en?'Bus':'الحافلة'}</span><b dir="auto">{open.plate_number||(en?'Not checked in to a bus':'غير مسجل في حافلة')}</b></div>
          <div className="is-wide"><span>{en?'Place':'المكان'}</span><b>{hasPlace(open)
            ?<a href={`https://maps.google.com/?q=${open.latitude},${open.longitude}`} target="_blank" rel="noreferrer">{en?'Open in Google Maps':'فتح في خرائط Google'}{open.accuracy_m!=null?` (±${Math.round(open.accuracy_m)} m)`:''}</a>
            :(en?'The phone sent no location':'لم يرسل الهاتف موقعاً')}</b></div>
          {open.acknowledged_at&&<div className="is-wide"><span>{en?'Acknowledged':'تم الاطلاع'}</span><b dir="auto">{when(open.acknowledged_at)}{open.acknowledged_by?` · ${open.acknowledged_by}`:''}{open.note?` · ${open.note}`:''}</b></div>}
        </div>
        {!open.acknowledged_at&&canAcknowledge&&<div className="nq-sos-ack">
          <label>{en?'Note (optional)':'ملاحظة (اختياري)'}<input value={note} maxLength={500} onChange={e=>setNote(e.target.value)} placeholder={en?'What was done':'ما الذي تم'}/></label>
          <div className="nq-lt-panel-actions"><button type="button" disabled={busy} onClick={()=>void acknowledge(open)}>{en?'Acknowledge':'تأكيد الاطلاع'}</button></div>
        </div>}
        <p className="nq-lt-panel-empty">{en?'The place is the one the phone had when the circle was held; it is not followed afterwards.':'المكان هو ما كان لدى الهاتف عند الضغط، ولا يُتابع بعد ذلك.'}</p>
      </aside>}
    </div>
    {crash&&<div className="nq-sos-crash-list" data-crash-checks>
      <strong>{en?'Crash detection':'رصد الحوادث'} · {crash.mode==='on'?(en?'On':'مفعّل'):crash.mode==='off'?(en?'Off':'متوقف'):(en?'Trial':'تجربة')}</strong>
      <span>{crash.checks.length?(en?`${crash.checks.length} found in the last 30 days`:`${crash.checks.length} خلال آخر 30 يوماً`):(en?'Nothing found in the last 30 days.':'لا شيء خلال آخر 30 يوماً.')} {en?'Change it in Configuration.':'غيّره من الإعدادات.'}</span>
      {crash.checks.length>0&&<ul>{crash.checks.slice(0,20).map((c,i)=><li key={i}><span className="nq-lt-age">{c.detected_at?when(c.detected_at):''}</span> <span dir="auto">{crashCheckText(c,lang)}</span></li>)}</ul>}
    </div>}
  </section>;
}
