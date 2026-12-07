// Errors the driver app and the manager app report (December 2026), for support (a Super Admin). A person who sees "Something went
// wrong" in an app also sees a reference; typing it here finds the report: what went wrong, where in the code, on which phone and
// app version, and how often. The report carries no position, phone number, e-mail address or token: they are replaced on the phone
// and again on the server. The server is backend/app/features/app_errors.py; wording is in appErrorsUi.ts.
import { useEffect, useRef, useState } from 'react';
import { agoText, appText, deviceText, kindText, searchText, whereText, whoText, type ErrorReport, type Lang } from './appErrorsUi';

type Props = {lang:Lang;load:(path:string,options?:RequestInit)=>Promise<unknown>};

export default function AppErrors({lang,load}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [state,setState] = useState<'open'|'resolved'|'all'>('open');
  const [app,setApp] = useState('');
  const [typed,setTyped] = useState('');
  const [query,setQuery] = useState('');
  const [rows,setRows] = useState<ErrorReport[]>([]);
  const [openCount,setOpenCount] = useState(0);
  const [keepDays,setKeepDays] = useState(90);
  const [opened,setOpened] = useState<number|null>(null);
  const [note,setNote] = useState('');
  const [busy,setBusy] = useState(false);
  const [problem,setProblem] = useState('');
  const [reload,setReload] = useState(0);

  useEffect(()=>{
    let alive=true;
    const params=new URLSearchParams({state});
    if(app)params.set('app',app);
    if(query)params.set('q',query);
    loader.current(`/api/v1/maintenance/mobile-diagnostics/app-errors?${params}`).then(reply=>{
      if(!alive)return;
      const data=reply as {open:number;keep_days:number;reports:ErrorReport[]};
      setRows(data.reports||[]);setOpenCount(data.open||0);setKeepDays(data.keep_days||90);setProblem('');
    }).catch(e=>{if(alive)setProblem(String(e));});
    return ()=>{alive=false;};
  },[state,app,query,reload]);

  const resolve = async(report:ErrorReport,resolved:boolean)=>{
    setBusy(true);setProblem('');
    try{
      await loader.current(`/api/v1/maintenance/mobile-diagnostics/app-errors/${report.id}/resolve`,{method:'POST',body:JSON.stringify({resolved,note:resolved?note.trim():''})});
      setOpened(null);setNote('');setReload(n=>n+1);
    }catch(e){setProblem(String(e));}
    finally{setBusy(false);}
  };
  const now = new Date();

  return <section className="panel nq-ae" dir={en?'ltr':'rtl'} aria-label={en?'App error reports':'بلاغات أخطاء التطبيقات'}>
    <div className="nq-ae-head"><div><h3>🧯 {en?'App error reports':'بلاغات أخطاء التطبيقات'} {openCount>0&&<span className="nq-ae-count">{openCount}</span>}</h3>
      <p className="nq-ae-help">{en?`When something goes wrong in an app, the person sees a polite message with a reference and the app sends the report here. Type the reference to find it. Reports hold no position, phone number, e-mail address or token, and are kept ${keepDays} days.`
        :`عند حدوث خطأ في التطبيق يرى المستخدم رسالة مهذبة مع رقم مرجعي ويرسل التطبيق البلاغ إلى هنا. اكتب الرقم المرجعي للعثور عليه. لا تحتوي البلاغات على موقع أو رقم هاتف أو بريد أو رمز دخول، وتُحفظ ${keepDays} يوماً.`}</p></div></div>
    <form className="nq-ae-filters" onSubmit={e=>{e.preventDefault();setQuery(searchText(typed));}}>
      <label>{en?'Reference or words':'الرقم المرجعي أو كلمات'}<input value={typed} placeholder="E-7KQ2M9" maxLength={80} onChange={e=>setTyped(e.target.value)}/></label>
      <label>{en?'App':'التطبيق'}<select value={app} onChange={e=>setApp(e.target.value)}><option value="">{en?'Both':'كلاهما'}</option><option value="driver">{appText('driver',lang)}</option><option value="manager">{appText('manager',lang)}</option></select></label>
      <label>{en?'Show':'عرض'}<select value={state} onChange={e=>setState(e.target.value as typeof state)}><option value="open">{en?'Open':'المفتوحة'}</option><option value="resolved">{en?'Resolved':'المحلولة'}</option><option value="all">{en?'All':'الكل'}</option></select></label>
      <button className="primary">{en?'Find':'بحث'}</button>
      {query&&<button type="button" className="refresh" onClick={()=>{setTyped('');setQuery('');}}>{en?'Clear':'مسح'}</button>}
    </form>
    {problem&&<p className="nq-ae-problem" role="alert">{problem}</p>}
    {rows.length===0?<p className="nq-ae-help">{query?(en?'No report matches.':'لا يوجد بلاغ مطابق.'):(state==='open'?(en?'No open reports. The apps have nothing to complain about.':'لا توجد بلاغات مفتوحة.'):(en?'Nothing here.':'لا شيء هنا.'))}</p>
    :<ul className="nq-ae-list">{rows.map(report=><li key={report.id} className={report.resolved_at?'is-resolved':''}>
      <button type="button" className="nq-ae-row" aria-expanded={opened===report.id} onClick={()=>{setOpened(opened===report.id?null:report.id);setNote('');}}>
        <code>{report.reference}</code>
        <span className="nq-ae-main"><strong dir="ltr">{report.message}</strong><small dir="ltr">{whereText(report.stack)}</small></span>
        <span className="nq-ae-meta"><b>{appText(report.app,lang)}</b><small>{deviceText(report)}</small></span>
        <span className="nq-ae-meta"><b>×{report.occurrences}</b><small>{agoText(report.last_seen,now,lang)}</small></span>
      </button>
      {opened===report.id&&<div className="nq-ae-detail">
        <dl><dt>{en?'Who':'من'}</dt><dd dir="auto">{whoText(report,lang)}</dd>
          <dt>{en?'Kind':'النوع'}</dt><dd>{kindText(report.kind,lang)}{report.screen?` · ${report.screen}`:''}</dd>
          <dt>{en?'First seen':'أول مرة'}</dt><dd>{new Date(report.first_seen).toLocaleString(en?'en-GB':'ar-SA')}</dd>
          <dt>{en?'Last seen':'آخر مرة'}</dt><dd>{new Date(report.last_seen).toLocaleString(en?'en-GB':'ar-SA')}</dd>
          {report.resolved_at&&<><dt>{en?'Resolved':'حُل'}</dt><dd>{new Date(report.resolved_at).toLocaleString(en?'en-GB':'ar-SA')}{report.resolution_note?` · ${report.resolution_note}`:''}</dd></>}</dl>
        <pre dir="ltr">{report.stack||(en?'No code path was sent.':'لم يُرسل مسار الشيفرة.')}</pre>
        {report.resolved_at
          ?<button type="button" className="refresh" disabled={busy} onClick={()=>void resolve(report,false)}>{en?'Open again':'إعادة فتح'}</button>
          :<div className="nq-ae-resolve"><label>{en?'Note (optional): what fixed it':'ملاحظة (اختياري): ما الذي أصلحه'}<input maxLength={300} value={note} onChange={e=>setNote(e.target.value)}/></label>
            <button type="button" className="primary" disabled={busy} onClick={()=>void resolve(report,true)}>{en?'Mark resolved':'تم الحل'}</button></div>}
      </div>}
    </li>)}</ul>}
  </section>;
}
