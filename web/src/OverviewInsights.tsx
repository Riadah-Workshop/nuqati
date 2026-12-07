// The Overview's "needs attention" strip and safety picture (December 2026). The strip is what a manager should look at today;
// each line opens its page. Under it, the fleet's safety score over the last 28 days: the change, a target, eight weeks of trend,
// the behaviours behind it, and the best and the weakest drivers. The date range of the page does not change these: they are
// always "now". The server is backend/app/features/overview_insights.py; what is shown is decided in overviewInsightsUi.ts.
import { useEffect, useRef, useState } from 'react';
import { attentionIcon, attentionText, behaviourText, changeText, changeTone, scoreTone, targetProblem, targetText, trendLines,
  type AttentionItem, type DriverRow, type Lang, type Safety } from './overviewInsightsUi';

type Data = {today:string;window_days:number;attention:AttentionItem[];safety:Safety;can_set_target:boolean};
type Props = {lang:Lang;companyId:string;load:(path:string,options?:RequestInit)=>Promise<unknown>;openPage:(page:string)=>void;canOpen:(page:string)=>boolean};

export default function OverviewInsights({lang,companyId,load,openPage,canOpen}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [data,setData] = useState<Data|null>(null);
  const [problem,setProblem] = useState('');
  const [editing,setEditing] = useState<string|null>(null);
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';

  useEffect(()=>{
    let alive=true;
    const read=()=>loader.current(`/api/v1/fleet/overview/insights${query}`).then(reply=>{if(alive){setData(reply as Data);setProblem('');}}).catch(e=>{if(alive)setProblem(String(e));});
    void read();
    const timer=window.setInterval(()=>void read(),120000);
    return ()=>{alive=false;window.clearInterval(timer);};
  },[query,reload]);

  const saveTarget = async()=>{
    if(editing===null)return;
    const wrong=targetProblem(editing,lang);
    if(wrong){setProblem(wrong);return;}
    setBusy(true);setProblem('');
    try{
      await loader.current('/api/v1/fleet/overview/safety-target',{method:'PUT',body:JSON.stringify({target:editing.trim()===''?null:Number(editing),company_id:companyId?Number(companyId):null})});
      setEditing(null);setReload(n=>n+1);
    }catch(e){setProblem(String(e));}
    finally{setBusy(false);}
  };

  if(!data)return problem?<section className="panel nq-oi"><p className="nq-oi-help">{problem}</p></section>:null;
  const safety=data.safety;
  const drawn=trendLines(safety.trend,280,70,safety.target);
  const mostEvents=Math.max(1,...safety.behaviours.map(b=>b.events));
  const driverList = (title:string,rows:DriverRow[],empty:string)=><div className="nq-oi-drivers"><h4>{title}</h4>
    {rows.length?<ol>{rows.map(row=><li key={row.driver_id}><span dir="auto">{row.driver_name}</span><small>{Math.round(row.distance_km).toLocaleString('en-US')} {en?'km':'كم'} · {row.events} {en?'events':'حدث'}</small><strong className={`is-${scoreTone(row.score)}`}>{row.score}</strong></li>)}</ol>
      :<p className="nq-oi-help">{empty}</p>}</div>;

  return <section className="panel nq-oi" dir={en?'ltr':'rtl'} aria-label={en?'Needs attention and safety':'ما يحتاج متابعة والسلامة'}>
    <div className="nq-oi-strip" role="list" aria-label={en?'Needs attention today':'يحتاج متابعة اليوم'}>
      <strong>{en?'Needs attention today':'يحتاج متابعة اليوم'}</strong>
      {data.attention.map(item=>canOpen(item.page)
        ?<button key={item.key} role="listitem" type="button" className={item.serious?'is-serious':''} onClick={()=>openPage(item.page)}><span aria-hidden="true">{attentionIcon(item.key)}</span>{attentionText(item,lang)}</button>
        :<span key={item.key} role="listitem" className={`nq-oi-chip${item.serious?' is-serious':''}`}><span aria-hidden="true">{attentionIcon(item.key)}</span>{attentionText(item,lang)}</span>)}
      {data.attention.length===0&&<span role="listitem" className="nq-oi-chip is-clear">✓ {en?'Nothing needs attention right now':'لا شيء يحتاج متابعة الآن'}</span>}
    </div>

    <div className="nq-oi-safety">
      <div className="nq-oi-score">
        <small>{en?`Fleet safety score · last ${data.window_days} days`:`نقاط سلامة الأسطول · آخر ${data.window_days} يوماً`}</small>
        <strong className={`is-${scoreTone(safety.score)}`}>{safety.score??'—'}</strong>
        {safety.score===null
          ?<span className="nq-oi-help">{en?'Not enough driving in this period to give a score.':'لا توجد قيادة كافية في هذه الفترة لإعطاء نقاط.'}</span>
          :<span className={`nq-oi-change is-${changeTone(safety.change)}`}>{changeText(safety.change,lang)}</span>}
        <span className="nq-oi-help">{Math.round(safety.distance_km).toLocaleString('en-US')} {en?'km':'كم'} · {safety.trips} {en?'trips':'رحلة'} · {safety.events} {en?'events':'حدث'}</span>
        <div className="nq-oi-target">
          {editing===null?<><span className={safety.target!==null&&safety.score!==null&&safety.score>=safety.target?'is-met':''}>{targetText(safety.score,safety.target,lang)}</span>
            {data.can_set_target&&<button type="button" className="refresh" onClick={()=>{setEditing(safety.target===null?'':String(safety.target));setProblem('');}}>{safety.target===null?(en?'Set a target':'حدد هدفاً'):(en?'Change':'تغيير')}</button>}</>
          :<><label>{en?'Target (50 to 100; empty for none)':'الهدف (50 إلى 100؛ فارغ لإلغائه)'}<input type="number" min="50" max="100" value={editing} onChange={e=>setEditing(e.target.value)}/></label>
            <button type="button" className="primary" disabled={busy} onClick={()=>void saveTarget()}>{en?'Save':'حفظ'}</button>
            <button type="button" className="refresh" disabled={busy} onClick={()=>{setEditing(null);setProblem('');}}>{en?'Cancel':'إلغاء'}</button></>}
        </div>
        {problem&&<span className="nq-oi-problem" role="alert">{problem}</span>}
      </div>

      <div className="nq-oi-trend"><h4>{en?'Eight weeks':'ثمانية أسابيع'}</h4>
        <svg viewBox="-6 -8 292 92" role="img" aria-label={en?`Weekly safety score: ${safety.trend.map(p=>p.score??'none').join(', ')}`:`نقاط السلامة الأسبوعية: ${safety.trend.map(p=>p.score??'لا يوجد').join('، ')}`}>
          {safety.target!==null&&<line className="nq-oi-target-line" x1="0" x2="280" y1={drawn.targetY(safety.target)} y2={drawn.targetY(safety.target)}/>}
          {drawn.lines.map((points,index)=><polyline key={index} points={points}/>)}
          {drawn.dots.map(dot=><circle key={dot.from} cx={dot.x} cy={dot.y} r="3.2"><title>{`${dot.from}: ${dot.score}`}</title></circle>)}
          {drawn.dots.length>0&&<text x={drawn.dots[drawn.dots.length-1].x} y={drawn.dots[drawn.dots.length-1].y-8} textAnchor="end">{drawn.dots[drawn.dots.length-1].score}</text>}
        </svg>
        <small className="nq-oi-help">{safety.target!==null?(en?`The dashed line is the target of ${safety.target}.`:`الخط المتقطع هو الهدف ${safety.target}.`):(en?'One point for each week; a week with too little driving is left out.':'نقطة لكل أسبوع؛ يُستثنى الأسبوع قليل القيادة.')}</small>
      </div>

      <div className="nq-oi-behaviours"><h4>{en?'What lowers the score':'ما يخفض النقاط'}</h4>
        {safety.behaviours.length?<ul>{safety.behaviours.map(row=><li key={row.kind}><span>{behaviourText(row.kind,lang)}</span>
          <i aria-hidden="true"><b style={{width:`${Math.round(row.events/mostEvents*100)}%`}}/></i>
          <small>{row.events} {en?'events':'حدث'}{row.points?` · −${row.points} ${en?'pts':'نقطة'}`:''}</small></li>)}</ul>
          :<p className="nq-oi-help">{en?'No driving-behaviour events in this period.':'لا أحداث سلوك قيادة في هذه الفترة.'}</p>}
      </div>

      {driverList(en?'Best drivers':'أفضل السائقين',safety.drivers.best,en?'No driver has a score yet.':'لا سائق لديه نقاط بعد.')}
      {driverList(en?'Need coaching':'يحتاجون توجيهاً',safety.drivers.weakest,en?'Nobody outside the best list.':'لا أحد خارج قائمة الأفضل.')}
    </div>
  </section>;
}
