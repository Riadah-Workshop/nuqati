// Driver challenges with a live leaderboard, and the cleanest vehicle of the month (December 2026). A manager sets a challenge,
// watches the leaderboard, and closes it after its last day, which freezes the result and can tell the drivers. Drivers see the
// top three and their own place in the app. The server is backend/app/features/recognition_challenges.py; wording and checks
// are in recognitionChallengesUi.ts.
import { useEffect, useRef, useState } from 'react';
import { RULES, blankChallenge, formProblem, medal, reasonText, ruleHelp, ruleText, sortChallenges, stateText, stateTone, timeText, valueText,
  type Challenge, type Entry, type Lang } from './recognitionChallengesUi';

type Board = Challenge & {entries:Entry[];lower_is_better:boolean;can_close:boolean};
type CleanWinner = {driver_id:number;name:string;days:number;rank:number};
type Props = {lang:Lang;companyId:string;load:(path:string,options?:RequestInit)=>Promise<unknown>;view?:'challenges'|'cleanest'};

const lastMonth = ()=>{const day=new Date();day.setDate(1);day.setMonth(day.getMonth()-1);return `${day.getFullYear()}-${String(day.getMonth()+1).padStart(2,'0')}`;};

export default function RecognitionChallenges({lang,companyId,load,view}:Props){
  // Driver Recognition shows this in two tabs (App.tsx): 'challenges' (the list and leaderboard) and 'cleanest' (the cleaning award)
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';
  const [list,setList] = useState<Challenge[]>([]);
  const [chosen,setChosen] = useState<number|null>(null);
  const [board,setBoard] = useState<Board|null>(null);
  const [clean,setClean] = useState<{month:string;min_days:number;winners:CleanWinner[]}|null>(null);
  const [form,setForm] = useState<ReturnType<typeof blankChallenge>|null>(null);
  const [announce,setAnnounce] = useState(true);
  const [busy,setBusy] = useState(false);
  const [note,setNote] = useState('');
  const fail = (e:unknown)=>setNote(e instanceof Error?e.message:String(e));

  const readList = async()=>{
    const reply=await loader.current(`/api/v1/recognition/challenges/list${query}`) as {challenges:Challenge[]};
    const sorted=sortChallenges(reply.challenges||[]);
    setList(sorted);
    setChosen(old=>old!==null&&sorted.some(c=>c.id===old)?old:(sorted.find(c=>c.state==='active'||c.state==='ended')?.id??null));
  };
  useEffect(()=>{
    setList([]);setChosen(null);setBoard(null);setClean(null);setNote('');
    if(!companyId)return;
    readList().catch(fail);
    loader.current(`/api/v1/recognition/challenges/clean-award${query}${query?'&':'?'}month=${lastMonth()}`).then(reply=>setClean(reply as typeof clean)).catch(()=>setClean(null));
  },[companyId]);
  useEffect(()=>{
    setBoard(null);
    if(chosen===null)return;
    let alive=true;
    const read=()=>loader.current(`/api/v1/recognition/challenges/${chosen}/board${query}`).then(reply=>{if(alive)setBoard(reply as Board);}).catch(e=>{if(alive)fail(e);});
    void read();
    const timer=window.setInterval(()=>void read(),120000);
    return ()=>{alive=false;window.clearInterval(timer);};
  },[chosen,companyId]);

  const act = async(work:()=>Promise<void>)=>{setBusy(true);setNote('');try{await work();}catch(e){fail(e);}finally{setBusy(false);}};
  const create = ()=>act(async()=>{
    if(!form)return;
    const wrong=formProblem(form,lang);
    if(wrong){setNote(wrong);return;}
    const made=await loader.current(`/api/v1/recognition/challenges/create${query}`,{method:'POST',body:JSON.stringify({...form,name:form.name.trim(),reward:form.reward.trim(),min_distance_km:Number(form.min_distance_km)})}) as Challenge;
    setForm(null);await readList();setChosen(made.id);
  });
  const cancel = (id:number)=>act(async()=>{
    if(!window.confirm(en?'Cancel this challenge? Drivers will no longer see it.':'إلغاء هذا التحدي؟ لن يراه السائقون بعد ذلك.'))return;
    await loader.current(`/api/v1/recognition/challenges/${id}/cancel${query}`,{method:'POST'});
    await readList();setBoard(null);setChosen(null);
  });
  const close = (id:number)=>act(async()=>{
    const reply=await loader.current(`/api/v1/recognition/challenges/${id}/close${query}`,{method:'POST',body:JSON.stringify({announce})}) as {recipients:number};
    await readList();
    setBoard(await loader.current(`/api/v1/recognition/challenges/${id}/board${query}`) as Board);
    setNote(announce?(en?`Closed. ${reply.recipients} ${reply.recipients===1?'driver was':'drivers were'} told.`:`أُغلق التحدي وأُبلغ ${reply.recipients} سائق.`):(en?'Closed. The result is now fixed.':'أُغلق التحدي والنتيجة ثابتة الآن.'));
  });

  if(!companyId)return null;
  const cleanBox=clean&&<div className="nq-ch-clean"><h4>🧽 {en?`Cleanest vehicle of ${clean.month}`:`أنظف مركبة في ${clean.month}`}</h4>
      {clean.winners.length?<ol>{clean.winners.map(winner=><li key={winner.driver_id}>{medal(winner.rank)} <span dir="auto">{winner.name}</span><small>{en?`${winner.days} days cleaned`:`${winner.days} يوم تنظيف`}</small></li>)}</ol>
        :<p className="nq-ch-help">{en?`No driver sent a cleaning photo on ${clean.min_days} days or more last month.`:`لم يرسل أي سائق صورة تنظيف في ${clean.min_days} أيام أو أكثر الشهر الماضي.`}</p>}
      <p className="nq-ch-help">{en?'From the daily cleaning photos. It is an award of its own: cleaning is not part of the safety score.':'من صور التنظيف اليومية. جائزة مستقلة: التنظيف ليس جزءاً من نقاط السلامة.'}</p></div>;
  if(view==='cleanest')return <section className="panel nq-ch" dir={en?'ltr':'rtl'} aria-label={en?'Cleanest vehicle':'أنظف مركبة'}>{cleanBox||<p className="nq-ch-help">{en?'Loading…':'جارٍ التحميل…'}</p>}</section>;
  return <section className="panel nq-ch" dir={en?'ltr':'rtl'} aria-label={en?'Challenges':'التحديات'}>
    <div className="nq-ch-head">
      <div><h3>🏁 {en?'Challenges':'التحديات'}</h3>
        <p className="nq-ch-help">{en?'A contest over days you choose; drivers see the top three and their own place.':'مسابقة في أيام تختارها؛ يرى السائق الثلاثة الأوائل ومركزه.'}</p></div>
      {!form&&<button type="button" className="primary" onClick={()=>{setForm(blankChallenge(new Date()));setNote('');}}>+ {en?'New challenge':'تحدٍّ جديد'}</button>}
    </div>
    {note&&<p className="nq-ch-note" role="status">{note}</p>}

    {form&&<form className="nq-ch-form" onSubmit={e=>{e.preventDefault();void create();}}>
      <label className="is-wide">{en?'Name':'الاسم'}<input required maxLength={120} value={form.name} placeholder={en?'Safe December':'ديسمبر الآمن'} onChange={e=>setForm({...form,name:e.target.value})}/></label>
      <label className="is-wide">{en?'Rule':'القاعدة'}<select value={form.rule} onChange={e=>setForm({...form,rule:e.target.value as typeof form.rule})}>{RULES.map(rule=><option key={rule} value={rule}>{ruleText(rule,lang)}</option>)}</select>
        <small>{ruleHelp(form.rule,lang)}</small></label>
      <label>{en?'First day':'اليوم الأول'}<input type="date" required value={form.starts_on} onChange={e=>setForm({...form,starts_on:e.target.value})}/></label>
      <label>{en?'Last day':'اليوم الأخير'}<input type="date" required value={form.ends_on} onChange={e=>setForm({...form,ends_on:e.target.value})}/></label>
      {form.rule!=='cleanest_vehicle'&&<label>{en?'Least distance to be ranked (km)':'أقل مسافة للدخول في الترتيب (كم)'}<input type="number" min="0" max="5000" value={form.min_distance_km} onChange={e=>setForm({...form,min_distance_km:e.target.value})}/></label>}
      <label className="is-wide">{en?'Reward (optional, shown to drivers)':'المكافأة (اختياري، تظهر للسائقين)'}<input maxLength={300} value={form.reward} placeholder={en?'A paid day off for the winner':'يوم إجازة مدفوع للفائز'} onChange={e=>setForm({...form,reward:e.target.value})}/></label>
      <div className="nq-ch-actions"><button className="primary" disabled={busy}>{en?'Start the challenge':'ابدأ التحدي'}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>{setForm(null);setNote('');}}>{en?'Cancel':'إلغاء'}</button></div>
    </form>}

    <div className="nq-ch-body">
      <div className="nq-ch-list" role="list">
        {list.length===0&&<p className="nq-ch-help">{en?'No challenge yet. Start one to give drivers something to aim at this month.':'لا يوجد تحدٍّ بعد. ابدأ واحداً ليكون للسائقين هدف هذا الشهر.'}</p>}
        {list.map(item=><button key={item.id} type="button" role="listitem" className={item.id===chosen?'is-chosen':''} aria-pressed={item.id===chosen} onClick={()=>{setChosen(item.id);setNote('');}}>
          <strong dir="auto">{item.name}</strong><span className={`nq-ch-state is-${stateTone(item.state)}`}>{stateText(item.state,lang)}</span>
          <small>{ruleText(item.rule,lang)} · {timeText(item,lang)}</small></button>)}
      </div>

      <div className="nq-ch-board">
        {!board&&<p className="nq-ch-help">{chosen===null?(en?'Choose a challenge to see its leaderboard.':'اختر تحدياً لعرض ترتيبه.'):(en?'Loading…':'جارٍ التحميل…')}</p>}
        {board&&<>
          <div className="nq-ch-board-head"><div><h4 dir="auto">{board.name}</h4>
            <small>{ruleText(board.rule,lang)} · {board.starts_on} → {board.ends_on}{board.reward?<> · 🎁 <span dir="auto">{board.reward}</span></>:null}</small></div>
            <span className={`nq-ch-state is-${stateTone(board.state)}`}>{stateText(board.state,lang)}</span></div>
          <p className="nq-ch-help">{ruleHelp(board.rule,lang)} {board.state==='active'?(en?'Live: it changes as trips arrive.':'مباشر: يتغير مع وصول الرحلات.'):board.state==='closed'?(en?'Final result.':'النتيجة النهائية.'):''}</p>
          {board.entries.length===0?<p className="nq-ch-help">{board.state==='upcoming'?(en?'It has not started yet.':'لم يبدأ بعد.'):(en?'Nobody has driven in these days yet.':'لم يقد أحد في هذه الأيام بعد.')}</p>
          :<div className="table-wrap"><table><thead><tr><th>{en?'Place':'المركز'}</th><th>{en?'Driver':'السائق'}</th><th>{en?'Result':'النتيجة'}</th><th>{en?'Distance':'المسافة'}</th></tr></thead><tbody>
            {board.entries.map(entry=><tr key={entry.driver_id} className={entry.rank===null?'is-out':''}>
              <td>{entry.rank===null?'—':<>{medal(entry.rank)} {entry.rank}</>}</td><td dir="auto">{entry.name}</td>
              <td>{entry.rank===null?<small>{reasonText(entry.reason,board.min_distance_km,lang)}</small>:valueText(board.rule,entry.value,lang)}</td>
              <td>{Math.round(entry.distance_km).toLocaleString('en-US')} {en?'km':'كم'}</td></tr>)}
          </tbody></table></div>}
          {board.can_close&&<div className="nq-ch-close"><strong>{en?'The last day has passed.':'انتهى اليوم الأخير.'}</strong>
            <label><input type="checkbox" checked={announce} onChange={e=>setAnnounce(e.target.checked)}/>{en?'Tell all drivers the result (a winner who hid his name is not named)':'أبلغ جميع السائقين بالنتيجة (لا يُذكر اسم فائز أخفى اسمه)'}</label>
            <button type="button" className="primary" disabled={busy} onClick={()=>void close(board.id)}>{en?'Close and fix the result':'أغلق وثبّت النتيجة'}</button></div>}
          {(board.state==='active'||board.state==='upcoming'||board.state==='ended')&&<button type="button" className="refresh nq-ch-cancel" disabled={busy} onClick={()=>void cancel(board.id)}>{en?'Cancel this challenge':'إلغاء هذا التحدي'}</button>}
        </>}
      </div>
    </div>

    {view!=='challenges'&&cleanBox}
  </section>;
}
