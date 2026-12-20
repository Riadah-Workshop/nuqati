import { useEffect, useState, type FormEvent } from 'react';
import { ArrowLeft, ArrowRight, BadgeCheck, CarFront, Check, ClipboardList, Copy, IdCard, KeyRound, LogOut, MapPin, Save, ShieldCheck, Smartphone, UserRound, Users } from 'lucide-react';
import ProfilePhoto from './ProfilePhoto';
import SubjectDocuments from './SubjectDocuments';
import RowMenu from './RowMenu';
import { MAX_ID_NUMBER, MAX_NAME, MAX_PASSWORD, MAX_PHONE, MAX_SITE, MIN_ID_NUMBER, MIN_NAME, MIN_PASSWORD, createBody, eligibleVehicles, formChanged, formFromDriver, formProblem, modeText, passwordProblem, updateBody, type DriverCreateBody, type DriverUpdateBody } from './driverFormUi';

export type EditableDriver = {id:number;company_id:number;full_name:string;phone:string;status:string};
export type DriverDetails = {id_number:string;site_name:string;vehicle_id:number|null;kind?:string};
export type DriverDeviceSession = {linked:boolean;active:boolean;since:string|null;last_login_at:string|null};
export type DriverPasswordResult = {status:string;released_device:boolean;temporary_password?:string};
export type DriverUpdate = DriverUpdateBody;
export type NewDriver = DriverCreateBody;
// ONE page adds a driver (driver and details are null) and edits a driver. The rules are in driverFormUi.ts.
type Props = {
  driver:EditableDriver|null; details:DriverDetails|null; companyId:number; companyName:string;
  // A company's driver has a site / department; an individual's driver has none.
  needsSite:boolean;
  vehicles:{id:number;company_id:number;plate_number:string;make_model:string;assigned_driver_id?:number|null}[];
  lastLogin?:string; lang:'en'|'ar';onClose:()=>void;onSave:(changes:DriverUpdate)=>Promise<void>;onCreate?:(driver:NewDriver,photo?:Blob|null)=>Promise<void>;
  // Where and as whom the photo is fetched and sent; without it the page has no photo block. Adding hands the chosen photo up with the new driver.
  photo?:{api:string;token:string};
  /** a company admin (20 December 2026): sees the driver and changes only his city (the rest is the Super Admin's) */
  cityOnly?:boolean;
  // Adding from the Passengers page starts the form as a passenger.
  initialKind?:'driver'|'passenger';
  // Sign-in controls: only passed for super admins and company admins (the server enforces the same rule).
  canManageAccess?:boolean; deviceSession?:DriverDeviceSession|null;
  onReleaseDevice?:()=>Promise<void>; onResetPassword?:(options:{newPassword?:string;releaseDevice:boolean})=>Promise<DriverPasswordResult>;
  // Lifts the block that too many sign-in attempts set (backend: POST /api/v1/drivers/{id}/unlock-sign-in); answers how many were removed.
  onUnlockSignIn?:()=>Promise<number>;
};
export default function DriverEditPage({driver,details,companyId,companyName,needsSite,vehicles,lastLogin,lang,onClose,onSave,onCreate,photo,initialKind,canManageAccess,deviceSession,onReleaseDevice,onResetPassword,onUnlockSignIn,cityOnly=false}:Props){
  const ar=lang==='ar';const t=(en:string,arabic:string)=>ar?arabic:en;
  const creating=driver===null||details===null;
  const words=modeText(creating?'create':'edit',lang);
  const [form,setForm]=useState(()=>driver===null&&initialKind==='passenger'?{...formFromDriver(driver,details),kind:'passenger'}:formFromDriver(driver,details));
  const set=(key:keyof typeof form,value:string)=>setForm(current=>({...current,[key]:value}));
  const [error,setError]=useState('');const [busy,setBusy]=useState(false);const [pendingPhoto,setPendingPhoto]=useState<Blob|null>(null);
  // the company's country and its cities (20 December 2026): the country is set by the Super Admin; the driver's city is one of its cities
  const [place,setPlace]=useState<{country_en:string;country_ar:string;cities:{code:string;en:string;ar:string}[]}|null>(null);
  useEffect(()=>{
    if(!photo)return;
    let alive=true;
    fetch(`${photo.api}/api/v1/fleet/company-place?company_id=${companyId}`,{headers:{Authorization:`Bearer ${photo.token}`}})
      .then(r=>r.ok?r.json():null).then(d=>{if(alive&&d&&Array.isArray(d.cities))setPlace(d);}).catch(()=>{});
    return ()=>{alive=false;};
  },[photo?.api,photo?.token,companyId]);
  const changed=formChanged(driver,details,form,needsSite);
  const passenger=form.kind==='passenger';
  const currentVehicle=details?.vehicle_id??null;
  const eligible=eligibleVehicles(vehicles,companyId,driver?driver.id:null,currentVehicle);
  const shownName=form.name.trim()||(driver?driver.full_name:words.crumb);
  const [accessBusy,setAccessBusy]=useState(false);const [accessError,setAccessError]=useState('');const [accessNote,setAccessNote]=useState('');
  const [resetOpen,setResetOpen]=useState(false);const [resetMode,setResetMode]=useState<'generate'|'type'>('generate');
  const [typedPassword,setTypedPassword]=useState('');const [alsoRelease,setAlsoRelease]=useState(true);
  const [issued,setIssued]=useState('');const [copied,setCopied]=useState(false);
  const sessionLinked=Boolean(deviceSession?.linked);const sessionActive=Boolean(deviceSession?.active);
  const fmt=(value:string)=>new Date(value).toLocaleString(ar?'ar-SA':'en-GB');
  const sessionText=!deviceSession?t('Checking the sign-in status…','جارٍ فحص حالة الدخول…')
    :!deviceSession.linked?t('This driver has no app login yet.','لا يوجد حساب دخول للتطبيق لهذا السائق بعد.')
    :deviceSession.active?t('A phone is signed in','هاتف مسجّل الدخول حالياً')+(deviceSession.since?' · '+t('since','منذ')+' '+fmt(deviceSession.since):'')
    :t('No phone is signed in. The driver can sign in on any phone.','لا يوجد هاتف مسجّل الدخول. يستطيع السائق الدخول من أي هاتف.');
  async function releasePhone(){
    if(!onReleaseDevice||accessBusy)return;
    if(!window.confirm(t("Sign out this driver's phone? The driver is signed out of the app and can sign in again on any phone.",'تسجيل خروج هاتف السائق؟ سيتم إنهاء جلسته في التطبيق ويمكنه تسجيل الدخول من أي هاتف.')))return;
    setAccessBusy(true);setAccessError('');setAccessNote('');
    try{await onReleaseDevice();setAccessNote(t('Done. The driver can now sign in on a new or reinstalled phone.','تم. يستطيع السائق الآن تسجيل الدخول من هاتف جديد أو بعد إعادة تثبيت التطبيق.'));}
    catch(err){setAccessError(err instanceof Error?err.message:String(err));}finally{setAccessBusy(false);}
  }
  async function resetPassword(){
    if(!onResetPassword||accessBusy)return;
    if(resetMode==='type'&&passwordProblem(typedPassword,lang)){setAccessError(passwordProblem(typedPassword,lang));return;}
    if(!window.confirm(t("Set a new password for this driver? The driver's current sign-in ends immediately.",'تعيين كلمة مرور جديدة للسائق؟ ستنتهي جلسته الحالية فوراً.')))return;
    setAccessBusy(true);setAccessError('');setAccessNote('');setIssued('');setCopied(false);
    try{
      const result=await onResetPassword({newPassword:resetMode==='type'?typedPassword:undefined,releaseDevice:alsoRelease});
      setTypedPassword('');setResetOpen(false);
      if(result.temporary_password)setIssued(result.temporary_password);
      setAccessNote(result.temporary_password?t('New temporary password created. It is shown once, below.','تم إنشاء كلمة مرور مؤقتة جديدة. تظهر مرة واحدة فقط أدناه.'):t('Password changed. Tell the driver the new password privately.','تم تغيير كلمة المرور. أبلغ السائق بها بشكل خاص.'));
    }catch(err){setAccessError(err instanceof Error?err.message:String(err));}finally{setAccessBusy(false);}
  }
  async function unlockSignIn(){
    if(!onUnlockSignIn||accessBusy)return;
    setAccessBusy(true);setAccessError('');setAccessNote('');
    try{const cleared=await onUnlockSignIn();setAccessNote(cleared>0?t('Sign-in unlocked. The driver can try again now.','تم فك حظر الدخول. يستطيع السائق المحاولة الآن.'):t('Nothing was blocking this driver\'s sign-in.','لم يكن هناك حظر على دخول السائق.'));}
    catch(err){setAccessError(err instanceof Error?err.message:String(err));}finally{setAccessBusy(false);}
  }
  async function copyIssued(){try{await navigator.clipboard.writeText(issued);setCopied(true);}catch{setCopied(false);}}
  function close(){if(busy)return;if(changed&&!window.confirm(words.discard))return;onClose();}
  async function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault();if(!changed||busy)return;setError('');
    const problem=formProblem(driver,details,form,needsSite,lang);
    if(problem){setError(problem);return;}
    setBusy(true);
    try{
      if(driver&&details)await onSave(updateBody(driver,details,form,needsSite));
      else if(onCreate)await onCreate(createBody(companyId,form,needsSite),pendingPhoto);
    }catch(err){setError(err instanceof Error?err.message:String(err));}finally{setBusy(false);}
  }
  return <section className="nq-vehicle-editor nq-entity-editor" dir={ar?'rtl':'ltr'} aria-label={words.aria}>
    <div className="nq-ve-breadcrumb"><button type="button" className="nq-ve-back" onClick={close}>{ar?<ArrowRight size={16}/>:<ArrowLeft size={16}/>} {t('All drivers','كل السائقين')}</button><span>/</span><strong>{creating?words.crumb:driver.full_name}</strong></div>
    <form onSubmit={save}><header className="nq-ve-header"><div className="nq-ve-header-title"><div className="nq-ve-title-icon"><UserRound size={25}/></div><div><span className="nq-ve-kicker">{words.kicker}</span><h2>{words.heading}{!creating&&<> <span>{driver.full_name}</span></>}</h2><p>{words.intro}</p></div></div><div className="nq-ve-header-actions">{!creating&&<span className="nq-ve-availability"><BadgeCheck size={16}/>{t('Registered','مسجل')}</span>}<button type="button" className="nq-ve-cancel" onClick={close} disabled={busy}>{t('Cancel','إلغاء')}</button><button type="submit" className="nq-ve-save" disabled={!changed||busy}><Save size={17}/>{busy?words.saving:words.save}</button></div></header>
      <div className="nq-ve-workspace"><aside className="nq-ve-aside"><div className="nq-ve-preview"><div className="nq-ve-car"><UserRound size={54} strokeWidth={1.5}/></div><strong>{shownName}</strong><small>{creating?t('New driver','سائق جديد'):<>{t('Driver','سائق')} #{driver.id}</>}</small><div className="nq-ve-preview-company">{companyName}</div></div><nav className="nq-ve-sections"><a href="#nq-driver-personal"><IdCard size={17}/>{t('Personal details','البيانات الشخصية')}</a>{!passenger&&<a href="#nq-driver-assignment"><CarFront size={17}/>{t('Vehicle assignment','تعيين المركبة')}</a>}{!creating&&<a href="#nq-driver-access"><ShieldCheck size={17}/>{t('Status & app activity','الحالة ونشاط التطبيق')}</a>}{(creating||canManageAccess)&&<a href="#nq-driver-signin"><Smartphone size={17}/>{t('Phone sign-in & password','دخول الهاتف وكلمة المرور')}</a>}</nav><div className="nq-ve-aside-tip"><ShieldCheck size={18}/><p>{creating?t("The driver's mobile number is the login. Write it in international form, e.g. +9665XXXXXXXX.",'رقم جوال السائق هو اسم الدخول، ويُكتب بالصيغة الدولية.'):t('Company transfer remains a separate protected workflow. Active handover rules are enforced when changing vehicles.','نقل الشركة عملية آمنة منفصلة؛ وتطبق قواعد تسليم المركبات عند تغيير التعيين.')}</p></div></aside>
      <div className="nq-ve-main"><fieldset className="nq-ve-locked" disabled={cityOnly}><section className="nq-ve-section" id="nq-driver-personal"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><ClipboardList size={19}/></span><div><h3>{t('Personal details','البيانات الشخصية')}</h3></div></div><div className="nq-ve-fields"><label>{t('Account type','نوع الحساب')}<select value={form.kind} onChange={e=>set('kind',e.target.value)} data-testid="driver-kind"><option value="driver">{t('Driver','سائق')}</option><option value="passenger">{t('Passenger (bus rider)','راكب (حافلات)')}</option></select></label><label>{t('Full name','الاسم الكامل')} <span className="nq-ve-required">*</span><input autoFocus required minLength={MIN_NAME} maxLength={MAX_NAME} value={form.name} onChange={e=>set('name',e.target.value)}/></label><label>{t('Mobile number','رقم الجوال')} <span className="nq-ve-required">*</span><input type="tel" required={creating||Boolean(driver.phone)} maxLength={MAX_PHONE} value={form.phone} onChange={e=>set('phone',e.target.value)} placeholder="+9665XXXXXXXX"/></label><label>{t('ID / Iqama number','رقم الهوية / الإقامة')}{creating&&<> <span className="nq-ve-required">*</span></>}<input required={creating} minLength={creating?MIN_ID_NUMBER:undefined} maxLength={MAX_ID_NUMBER} value={form.idNumber} onChange={e=>set('idNumber',e.target.value)}/></label>{needsSite&&<label>{t('Site / Branch','الموقع / الفرع')}{creating&&<> <span className="nq-ve-required">*</span></>}<input required={creating} maxLength={MAX_SITE} value={form.site} onChange={e=>set('site',e.target.value)}/></label>}<label>{t('Company','الشركة')}<input readOnly value={companyName}/></label>{!creating&&<label>{t('Driver ID','معرّف السائق')}<input readOnly value={driver.id}/></label>}</div></section>
        {passenger?<section className="nq-ve-section" id="nq-driver-assignment"><div className="nq-ve-info"><MapPin size={17}/>{details?.vehicle_id!=null?t('Passenger account: saving unlinks the current vehicle. In the app he sees the passenger home only: SOS, check in and out, his bus, his attendance.','حساب راكب: عند الحفظ يُفك ربط المركبة الحالية. يرى في التطبيق صفحة الراكب فقط: الاستغاثة، تسجيل الصعود والنزول، حافلته، حضوره.'):t('Passenger account: no vehicle is linked. In the app he sees the passenger home only: SOS, check in and out, his bus, his attendance.','حساب راكب: لا تُربط به مركبة. يرى في التطبيق صفحة الراكب فقط: الاستغاثة، تسجيل الصعود والنزول، حافلته، حضوره.')}</div></section>:<section className="nq-ve-section" id="nq-driver-assignment"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><CarFront size={19}/></span><div><h3>{t('Vehicle assignment','تعيين المركبة')}</h3></div></div><div className="nq-ve-fields"><label>{creating?t('Assign available vehicle','تعيين سيارة متاحة'):t('Assigned vehicle','المركبة المخصصة')}<select value={form.vehicle} onChange={e=>set('vehicle',e.target.value)}><option value="">{words.noVehicle}</option>{eligible.map(v=><option key={v.id} value={v.id}>{v.plate_number} — {v.make_model}</option>)}{form.vehicle!==''&&!eligible.some(v=>String(v.id)===form.vehicle)&&<option value={form.vehicle}>{t('Current vehicle','المركبة الحالية')} #{form.vehicle}</option>}</select></label><div className="nq-ve-info"><MapPin size={17}/>{creating?t('Leave it empty and the driver chooses a company plate in the app after signing in.','اتركه فارغاً ليختار السائق لوحة الشركة من التطبيق بعد تسجيل الدخول.'):t('Changing an active handover assignment may require a documented online return. Existing vehicle-assignment safeguards are preserved.','قد يتطلب تغيير مركبة مسلّمة إرجاعاً إلكترونياً موثقاً. تبقى ضوابط تعيين المركبات مفعّلة.')}</div></div></section>}
        </fieldset>
        {place&&<section className="nq-ve-section" id="nq-driver-city"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><MapPin size={19}/></span><div><h3>{t('City','المدينة')}</h3><p>{t(`A city of ${place.country_en}, the company's country (set by Nuqati). Saved with the other changes.`,`مدينة من ${place.country_ar}، دولة الشركة (تضبطها نقاطي). تُحفظ مع باقي التغييرات.`)}</p></div></div>
          <div className="nq-ve-fields"><label>{t('City','المدينة')}<select value={form.city||''} onChange={e=>set('city',e.target.value)}>
          <option value="">{t('Not set','غير محددة')}</option>
          {place.cities.map(c=><option key={c.code} value={c.code}>{ar?c.ar:c.en}</option>)}</select></label></div></section>}
        {photo&&<section className="nq-ve-section" id="nq-driver-photo"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><UserRound size={19}/></span><div><h3>{t('Driver photo','صورة السائق')}</h3><p>{t('Seen by managers only; it is never shown in lists, reports or certificates','تظهر للمديرين فقط ولا تظهر في القوائم أو التقارير أو الشهادات')}</p></div></div>
          <ProfilePhoto kind="drivers" ownerId={driver?driver.id:null} api={photo.api} token={photo.token} lang={lang} canEdit subject={shownName} onPending={creating?setPendingPhoto:undefined}/>
        </section>}
        {creating&&<section className="nq-ve-section" id="nq-driver-signin"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><Smartphone size={19}/></span><div><h3>{t('Phone sign-in & password','دخول الهاتف وكلمة المرور')}</h3><p>{t('The password the driver signs in with the first time','كلمة المرور التي يدخل بها السائق أول مرة')}</p></div></div><div className="nq-ve-fields"><label>{t('Private temporary password (8+ characters, letters and numbers)','كلمة مرور مؤقتة خاصة (٨ أحرف على الأقل، حروف وأرقام)')} <span className="nq-ve-required">*</span><input type="password" required minLength={MIN_PASSWORD} maxLength={MAX_PASSWORD} autoComplete="new-password" value={form.password} onChange={e=>set('password',e.target.value)}/></label><div className="nq-ve-info"><KeyRound size={17}/>{t('Use a private temporary password (12+ characters) and give it to the driver privately. The plate is visible publicly and must not be used as a permanent password.','استخدم كلمة مرور مؤقتة خاصة لا تقل عن ١٢ حرفًا وسلّمها للسائق بشكل خاص، ولا تستخدم رقم اللوحة كلمة مرور.')}</div></div></section>}
        {!creating&&<fieldset className="nq-ve-locked" disabled={cityOnly}><section className="nq-ve-section" id="nq-driver-access"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><Users size={19}/></span><div><h3>{t('Status & app activity','الحالة ونشاط التطبيق')}</h3></div></div><div className="nq-ve-fields"><label>{t('Driver status','حالة السائق')}<select value={form.status} onChange={e=>set('status',e.target.value)}><option value="active">{t('Active','نشط')}</option><option value="inactive">{t('Inactive','غير نشط')}</option><option value="archived">{t('Archived','مؤرشف')}</option></select></label><label>{t('Last app login acknowledgment (UTC)','آخر تأكيد دخول للتطبيق (UTC)')}<input readOnly value={lastLogin?new Date(lastLogin).toLocaleString(ar?'ar-SA':'en-GB'):(t('Never acknowledged','لم يتم تأكيد الدخول'))}/></label></div></section></fieldset>}
        {!creating&&canManageAccess&&<section className="nq-ve-section" id="nq-driver-signin"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><Smartphone size={19}/></span><div><h3>{t('Phone sign-in & password','دخول الهاتف وكلمة المرور')}</h3><p>{t("Free the driver's phone after a lost phone or a reinstall, or set a new password.",'حرّر هاتف السائق بعد فقدانه أو إعادة تثبيت التطبيق، أو عيّن كلمة مرور جديدة.')}</p></div></div>
          <div className="nq-da-status" role="status"><span className={`nq-da-dot${sessionActive?' on':''}`} aria-hidden="true"/><span>{sessionText}</span></div>
          <div className="nq-da-actions">
            <RowMenu lang={lang} label={t('Phone sign-in actions','إجراءات دخول الهاتف')} items={[
              {id:'release',label:t("Sign out driver's phone",'تسجيل خروج هاتف السائق'),icon:<LogOut size={16}/>,danger:true,disabled:!sessionActive||accessBusy,onSelect:()=>void releasePhone()},
              {id:'reset',label:t('Reset password','إعادة تعيين كلمة المرور'),icon:<KeyRound size={16}/>,disabled:!sessionLinked||accessBusy,onSelect:()=>{setResetOpen(open=>!open);setAccessError('');}},
              ...(onUnlockSignIn?[{id:'unlock',label:t('Unlock sign-in (after wrong attempts)','فك حظر الدخول (بعد محاولات خاطئة)'),disabled:!sessionLinked||accessBusy,onSelect:()=>void unlockSignIn()}]:[])]}/>
          </div>
          {resetOpen&&<div className="nq-da-panel">
            <label className="nq-da-choice"><input type="radio" name="nq-da-mode" checked={resetMode==='generate'} onChange={()=>setResetMode('generate')}/><span><strong>{t('Create a temporary password (recommended)','إنشاء كلمة مرور مؤقتة (موصى به)')}</strong><small>{t('You see it once and give it to the driver; the app asks the driver to choose their own at the next sign-in.','تظهر لك مرة واحدة وتسلّمها للسائق؛ ويطلب التطبيق منه اختيار كلمة مرور خاصة به عند الدخول التالي.')}</small></span></label>
            <label className="nq-da-choice"><input type="radio" name="nq-da-mode" checked={resetMode==='type'} onChange={()=>setResetMode('type')}/><span><strong>{t('I will type a password','سأكتب كلمة المرور بنفسي')}</strong><small>{t('8 or more characters, with letters and numbers.','8 أحرف أو أكثر، حروف وأرقام.')}</small></span></label>
            {resetMode==='type'&&<div className="nq-ve-fields nq-da-one"><label>{t('New password','كلمة المرور الجديدة')}<input type="password" autoComplete="new-password" minLength={MIN_PASSWORD} maxLength={MAX_PASSWORD} value={typedPassword} onChange={e=>setTypedPassword(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')e.preventDefault();}}/></label></div>}
            <label className="nq-da-choice"><input type="checkbox" checked={alsoRelease} onChange={e=>setAlsoRelease(e.target.checked)}/><span><strong>{t("Also sign out the driver's phone",'تسجيل خروج هاتف السائق أيضاً')}</strong><small>{t('Needed when the phone was lost or the app was reinstalled.','مطلوب عند فقدان الهاتف أو إعادة تثبيت التطبيق.')}</small></span></label>
            <div><button type="button" className="nq-ve-save" disabled={accessBusy} onClick={resetPassword}><KeyRound size={16}/>{accessBusy?t('Working…','جارٍ التنفيذ…'):t('Set new password','تعيين كلمة المرور الجديدة')}</button></div>
          </div>}
          {issued&&<div className="nq-da-secret" role="status"><div><small>{t('Temporary password · shown only once','كلمة المرور المؤقتة · تظهر مرة واحدة فقط')}</small><code>{issued}</code></div><button type="button" className="nq-ve-cancel" onClick={copyIssued}>{copied?<Check size={16}/>:<Copy size={16}/>}{copied?t('Copied','تم النسخ'):t('Copy','نسخ')}</button><button type="button" className="nq-ve-cancel" onClick={()=>{setIssued('');setCopied(false);}}>{t('Hide','إخفاء')}</button><p>{t('Give it to the driver privately (a call or in person), not in a group chat.','سلّمها للسائق بشكل خاص (اتصال أو مباشرة) وليس في مجموعة محادثة.')}</p></div>}
          {accessNote&&<div className="nq-da-ok" role="status">{accessNote}</div>}
          {accessError&&<div role="alert" className="nq-ve-error">{accessError}</div>}
        </section>}
        {photo&&<section className="nq-ve-section" id="nq-driver-documents"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><ClipboardList size={19}/></span><div><h3>{t('Documents','المستندات')}</h3><p>{passenger?t('Iqama / ID: a photo and the expiry date.','الإقامة / الهوية: صورة وتاريخ الانتهاء.'):t('Driving licence and Iqama / ID: a photo and the expiry date. The driver can add them from the app too.','رخصة القيادة والإقامة / الهوية: صورة وتاريخ الانتهاء. يمكن للسائق إضافتها من التطبيق أيضاً.')}</p></div></div>
          {driver?<SubjectDocuments subject="driver" subjectId={driver.id} companyId={companyId} api={photo.api} token={photo.token} lang={lang} canEdit name={driver.full_name}/>
            :<div className="nq-ve-info">{t('Save first, then open the record to add the documents.','احفظ أولاً ثم افتح السجل لإضافة المستندات.')}</div>}
        </section>}
        {error&&<div role="alert" className="nq-ve-error">{error}</div>}
        <footer className="nq-ve-footer"><span>{changed?words.pending:words.clean}</span><div><button type="button" className="nq-ve-cancel" onClick={close} disabled={busy}>{t('Cancel','إلغاء')}</button><button type="submit" className="nq-ve-save" disabled={!changed||busy}><Save size={17}/>{busy?words.saving:words.save}</button></div></footer>
      </div></div>
    </form>
  </section>;
}
