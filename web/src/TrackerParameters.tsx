// Vehicles > GPS hardware devices > one tracker: everything the tracker sent, in a table cut into groups, and how its inputs are
// read: which signal is the ignition, which input is the panic button, and a check that finds the ignition from the stored records
// (22 December 2026). Server: backend/app/hardware.py (parameters, inputs, detect-ignition).
import { useEffect, useState } from 'react';
import { automaticMeans, checkVerdict, groupLabel, grouped, inputChoices, sourceLabel, valueText,
  type Candidate, type InputSettings, type InputState, type Parameter } from './trackerParamsUi';

type Lang = 'en'|'ar';
type Shown = {recorded_at:string|null;received_at:string|null;settings:InputSettings;parameters:Parameter[];inputs:InputState[]};
type Found = {choice:string|null;current:string;records:number;moving_records:number;candidates:Candidate[];applied:boolean};
type Props = {lang:Lang;deviceId:number;title:string;canManage:boolean;api:(path:string,init?:RequestInit)=>Promise<any>;onClose:()=>void;onChanged:()=>void};

export default function TrackerParameters({lang,deviceId,title,canManage,api,onClose,onChanged}:Props){
  const en = lang==='en';
  const t = (english:string,arabic:string)=>en?english:arabic;
  const [shown,setShown] = useState<Shown|null>(null);
  const [ignition,setIgnition] = useState('auto');
  const [panic,setPanic] = useState('auto');
  const [found,setFound] = useState<Found|null>(null);
  const [busy,setBusy] = useState('');
  const [error,setError] = useState('');
  const [notice,setNotice] = useState('');
  const load = async()=>{
    try{const r=await api(`/api/v1/hardware/devices/${deviceId}/parameters`) as Shown;setShown(r);setIgnition(r.settings.ignition_source);setPanic(r.settings.panic_input);setError('');}
    catch(e){setError(String(e));}
  };
  useEffect(()=>{setShown(null);setFound(null);setNotice('');void load();},[deviceId]);
  const when = (iso:string|null)=>iso?new Date(iso).toLocaleString(en?'en-GB':'ar-SA',{timeZone:'Asia/Riyadh',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit'}):'—';
  const save = async()=>{
    setBusy('save');setError('');setNotice('');
    try{
      const r=await api(`/api/v1/hardware/devices/${deviceId}/inputs`,{method:'PUT',body:JSON.stringify({ignition_source:ignition,panic_input:panic})});
      setNotice(r.redone?t(`Saved. The records of the last 30 days were read again: ${r.redone.trips_completed} trips made.`,`تم الحفظ. أُعيدت قراءة سجلات آخر ٣٠ يوماً: ${r.redone.trips_completed} رحلة.`):t('Saved.','تم الحفظ.'));
      await load();onChanged();
    }catch(e){setError(String(e));}finally{setBusy('');}
  };
  const check = async(apply:boolean)=>{
    setBusy(apply?'apply':'check');setError('');setNotice('');
    try{
      const r=await api(`/api/v1/hardware/devices/${deviceId}/detect-ignition?days=14${apply?'&apply=true':''}`,{method:'POST'}) as Found;
      setFound(r);
      if(r.applied){setNotice(t('The ignition was fixed for this device and its trips were made again.','ثُبِّت مصدر التشغيل لهذا الجهاز وأُعيد إنشاء رحلاته.'));await load();onChanged();}
    }catch(e){setError(String(e));}finally{setBusy('');}
  };
  const choices = shown?inputChoices(shown.settings,shown.inputs):[];
  const means = shown?automaticMeans(shown.settings,lang):null;
  const changed = shown&&(ignition!==shown.settings.ignition_source||panic!==shown.settings.panic_input);
  return <section className="panel nq-tracker-params" aria-label={t('Tracker parameters','معاملات جهاز التتبع')} style={{marginTop:14}}>
    <div style={{display:'flex',justifyContent:'space-between',gap:12,alignItems:'baseline',flexWrap:'wrap'}}>
      <h4 style={{margin:0}}>{title}</h4>
      <span><button type="button" className="refresh" onClick={()=>void load()}>{t('Refresh','تحديث')}</button> <button type="button" className="refresh" onClick={onClose}>{t('Close','إغلاق')}</button></span>
    </div>
    {error&&<p role="alert">{error}</p>}
    {notice&&<p role="status">{notice}</p>}
    {!shown&&!error&&<p>{t('Loading…','جار التحميل…')}</p>}
    {shown&&<>
      <p><small>{shown.recorded_at
        ?t(`Last record: ${when(shown.recorded_at)} · received ${when(shown.received_at)} (Saudi time)`,`آخر سجل: ${when(shown.recorded_at)} · استُلم ${when(shown.received_at)} (بتوقيت السعودية)`)
        :t('This tracker has not sent a record yet.','لم يرسل هذا الجهاز أي سجل بعد.')}</small></p>

      <h5>{t('How the inputs are read','كيف تُقرأ المداخل')}</h5>
      <div className="entry-form">
        <label>{t('Ignition','التشغيل')}
          <select value={ignition} disabled={!canManage} onChange={e=>setIgnition(e.target.value)}>
            <option value="auto">{t(`Automatic (now: ${means?.ignition})`,`تلقائي (الآن: ${means?.ignition})`)}</option>
            <option value="tracker">{sourceLabel('tracker',lang)}</option>
            {choices.map(n=><option key={n} value={`input:${n}`}>{sourceLabel(`input:${n}`,lang)}</option>)}
            <option value="power">{sourceLabel('power',lang)}</option>
            <option value="movement">{sourceLabel('movement',lang)}</option>
          </select></label>
        <label>{t('Panic button','زر الطوارئ')}
          <select value={panic} disabled={!canManage} onChange={e=>setPanic(e.target.value)}>
            <option value="auto">{t(`Automatic (now: ${means?.panic})`,`تلقائي (الآن: ${means?.panic})`)}</option>
            <option value="none">{t('None','لا يوجد')}</option>
            {choices.filter(n=>`input:${n}`!==ignition).map(n=><option key={n} value={String(n)}>{t(`Input ${n}`,`المدخل ${n}`)}</option>)}
          </select></label>
        {canManage&&<button type="button" className="primary" disabled={!changed||busy!==''} onClick={()=>void save()}>{busy==='save'?t('Saving…','جار الحفظ…'):t('Save','حفظ')}</button>}
        {canManage&&<button type="button" className="refresh" disabled={busy!==''} onClick={()=>void check(false)}>{busy==='check'?t('Checking…','جار الفحص…'):t('Check the ignition from the data','فحص التشغيل من البيانات')}</button>}
      </div>
      <small>{t('By default the first input is the ignition and the next one is the panic button. A press of the panic button raises an SOS alert. Changing the ignition reads the stored records of the last 30 days again and makes the trips again.',
        'افتراضياً المدخل الأول هو التشغيل والذي يليه هو زر الطوارئ. الضغط على زر الطوارئ يُنشئ تنبيه SOS. تغيير مصدر التشغيل يعيد قراءة سجلات آخر ٣٠ يوماً ويعيد إنشاء الرحلات.')}</small>

      {found&&<div style={{marginTop:10}}>
        <p role="status"><strong>{checkVerdict(found,lang)}</strong></p>
        {found.candidates.length>0&&<div className="table-wrap"><table><thead><tr><th>{t('Signal','الإشارة')}</th><th>{t('On while driving','تعمل أثناء القيادة')}</th>
          <th>{t('Records while driving','سجلات أثناء القيادة')}</th><th>{t('Seen off','شوهدت متوقفة')}</th><th>{t('Follows the driving','تتبع القيادة')}</th></tr></thead>
          <tbody>{found.candidates.map(c=><tr key={c.source}><td>{sourceLabel(c.source,lang)}</td><td>{c.on_while_moving_pct===null?'—':`${c.on_while_moving_pct}%`}</td>
            <td>{c.moving_records}</td><td>{c.off_records}</td><td>{c.qualifies?t('Yes','نعم'):t('No','لا')}</td></tr>)}</tbody></table></div>}
        {canManage&&found.choice&&found.choice!==found.current&&!found.applied&&<button type="button" className="primary" disabled={busy!==''} onClick={()=>void check(true)}>
          {busy==='apply'?t('Saving…','جار الحفظ…'):t(`Fix it as the ignition: ${sourceLabel(found.choice,lang)}`,`تثبيته كمصدر للتشغيل: ${sourceLabel(found.choice,lang)}`)}</button>}
      </div>}

      <h5>{t('Parameters received from the tracker','المعاملات المستلمة من الجهاز')}</h5>
      {shown.parameters.length===0&&<p>{t('Nothing received yet.','لم يُستلم شيء بعد.')}</p>}
      {grouped(shown.parameters).map(g=><div key={g.group} className="table-wrap" style={{marginBottom:10}}>
        <table><thead><tr><th style={{width:'40%'}}>{groupLabel(g.group,lang)}</th><th>{t('Value','القيمة')}</th><th>{t('Last sent','آخر إرسال')}</th></tr></thead>
          <tbody>{g.items.map(p=>{
            const input=g.group==='io'&&p.kind==='bool'?shown.inputs.find(i=>p.name_en===`Digital input ${i.number}`):undefined;
            return <tr key={p.key}><td>{en?p.name_en:p.name_ar}{input?.role==='ignition'?<small> · {t('ignition','التشغيل')}</small>:input?.role==='panic'?<small> · {t('panic button','زر الطوارئ')}</small>:null}</td>
              <td dir="ltr" style={{textAlign:en?'left':'right'}}>{valueText(p,lang)}</td><td>{when(p.recorded_at)}</td></tr>;})}</tbody></table></div>)}
    </>}
  </section>;
}
