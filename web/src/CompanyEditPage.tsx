import { useEffect, useState, type FormEvent, type ChangeEvent } from 'react';
import { accountNameLabel, accountTypeHint, accountTypeLabel, accountTypeOf, ACCOUNT_TYPES, type AccountType } from './accountTypeUi';
import { ArrowLeft, ArrowRight, BadgeCheck, Building2, ClipboardList, ImagePlus, Save, ShieldCheck, Users, CarFront } from 'lucide-react';

export type EditableCompany = {id:number; name:string; account_type?:AccountType; country?:string};
export type CompanyUpdate = {name:string;logo_data?:string;account_type?:AccountType;country?:string};
type Props = {
  company:EditableCompany;
  initialLogo:string;
  driverCount:number;
  vehicleCount:number;
  userCount:number;
  lang:'en'|'ar';
  onClose:()=>void;
  onSave:(changes:CompanyUpdate)=>Promise<void>;
  /** the countries to choose from (GET /api/v1/fleet/places) */
  countriesSource?:()=>Promise<{code:string;en:string;ar:string}[]>;
};

export default function CompanyEditPage({company,initialLogo,driverCount,vehicleCount,userCount,lang,onClose,onSave,countriesSource}:Props){
  const ar=lang==='ar';
  const t=(en:string,arabic:string)=>ar?arabic:en;
  const [name,setName]=useState(company.name);
  const originalType=accountTypeOf(company);
  const [type,setType]=useState<AccountType>(originalType);
  const [logo,setLogo]=useState(initialLogo);
  // the company's country (20 December 2026): only the Super Admin edits a company, so only he sets it; its drivers' cities are its cities
  const originalCountry=company.country||'SA';
  const [country,setCountry]=useState(originalCountry);
  const [countries,setCountries]=useState<{code:string;en:string;ar:string}[]>([]);
  useEffect(()=>{if(!countriesSource)return;countriesSource().then(list=>setCountries(list)).catch(()=>{});},[countriesSource]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const changed=name.trim()!==company.name||logo!==initialLogo||type!==originalType||country!==originalCountry;
  function close(){if(busy)return;if(changed&&!window.confirm(t('Discard unsaved company changes?','تجاهل التغييرات غير المحفوظة على الشركة؟')))return;onClose();}
  function changeLogo(e:ChangeEvent<HTMLInputElement>){
    const file=e.target.files?.[0];if(!file)return;
    if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>220000){
      setError(t('Choose a PNG, JPEG or WebP image not exceeding 220 KB.','اختر صورة PNG أو JPEG أو WebP بحجم لا يتجاوز 220 كيلوبايت.'));e.target.value='';return;
    }
    const reader=new FileReader();reader.onload=()=>{setLogo(String(reader.result||''));setError('');};reader.onerror=()=>setError(t('Could not read the logo.','تعذرت قراءة الشعار.'));reader.readAsDataURL(file);
    e.target.value='';
  }
  async function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault();if(!changed||busy)return;setError('');
    if(name.trim().length<2||name.trim().length>160){setError(t('The name must contain 2–160 characters.','الاسم يجب أن يكون بين حرفين و160 حرفاً.'));return;}
    const changes:CompanyUpdate={name:name.trim()};
    if(logo!==initialLogo)changes.logo_data=logo;
    if(type!==originalType)changes.account_type=type;
    if(country!==originalCountry){
      if(!window.confirm(t("Changing the country clears the city of every driver of this company. Continue?",'تغيير الدولة يمسح مدينة كل سائقي هذه الشركة. هل تريد المتابعة؟')))return;
      changes.country=country;
    }
    setBusy(true);
    try{await onSave(changes);}catch(err){setError(err instanceof Error?err.message:String(err));}finally{setBusy(false);}
  }
  return <section className="nq-vehicle-editor nq-entity-editor" dir={ar?'rtl':'ltr'} aria-label={t('Edit company','تعديل الشركة')}>
    <div className="nq-ve-breadcrumb"><button type="button" className="nq-ve-back" onClick={close}>{ar?<ArrowRight size={16}/>:<ArrowLeft size={16}/>} {t('All companies','كل الشركات')}</button><span>/</span><strong>{company.name}</strong></div>
    <form onSubmit={save}>
      <header className="nq-ve-header"><div className="nq-ve-header-title"><div className="nq-ve-title-icon"><Building2 size={25}/></div><div><span className="nq-ve-kicker">{t('FLEET MANAGEMENT · COMPANY PROFILE','إدارة الأسطول · ملف الشركة')}</span><h2>{t('Edit company','تعديل الشركة')} <span>{company.name}</span></h2></div></div><div className="nq-ve-header-actions"><span className="nq-ve-availability"><BadgeCheck size={16}/>{t('Registered','مسجلة')}</span><button className="nq-ve-cancel" type="button" onClick={close} disabled={busy}>{t('Cancel','إلغاء')}</button><button type="submit" className="nq-ve-save" disabled={!changed||busy}><Save size={17}/>{busy?t('Saving…','جارٍ الحفظ…'):t('Save all changes','حفظ جميع التغييرات')}</button></div></header>
      <div className="nq-ve-workspace"><aside className="nq-ve-aside"><div className="nq-ve-preview"><div className="nq-ve-car">{logo?<img className="nq-entity-avatar" src={logo} alt={t('Company logo','شعار الشركة')}/>:<Building2 size={54} strokeWidth={1.5}/>}</div><strong>{company.name}</strong><small>{accountTypeLabel(type,lang)} #{company.id}</small><div className="nq-ve-preview-company">{t('Nuqati client fleet','أسطول عميل نقاطي')}</div></div><nav className="nq-ve-sections"><a href="#nq-company-details"><ClipboardList size={17}/>{t('Company details','بيانات الشركة')}</a><a href="#nq-company-logo"><ImagePlus size={17}/>{t('Driver-app logo','شعار تطبيق السائق')}</a><a href="#nq-company-fleet"><Users size={17}/>{t('Fleet summary','ملخص الأسطول')}</a></nav><div className="nq-ve-aside-tip"><ShieldCheck size={18}/><p>{t('Company ID and linked fleet ownership cannot be changed here.','لا يمكن تغيير معرف الشركة أو ملكية بيانات أسطولها من هنا.')}</p></div></aside>
        <div className="nq-ve-main"><section className="nq-ve-section" id="nq-company-details"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><Building2 size={19}/></span><div><h3>{t('Company details','بيانات الشركة')}</h3><p>{t('Main company identification','بيانات تعريف الشركة الأساسية')}</p></div></div><div className="nq-ve-fields"><label>{accountNameLabel(type,lang)} <span className="nq-ve-required">*</span><input autoFocus required minLength={2} maxLength={160} value={name} onChange={e=>setName(e.target.value)}/></label><label>{t('Account ID','معرف الحساب')}<input value={company.id} readOnly/></label><label>{t('Country','الدولة')}<select value={country} onChange={e=>setCountry(e.target.value)}>{(countries.length?countries:[{code:country,en:country,ar:country}]).map(c=><option key={c.code} value={c.code}>{ar?c.ar:c.en}</option>)}</select><small className="nq-entity-hint">{t("Only Nuqati's administrators set it; the company sees it and chooses its drivers' cities from it.",'يضبطها مسؤولو نقاطي فقط؛ تراها الشركة وتختار منها مدن سائقيها.')}</small></label><label>{t('Account type','نوع الحساب')}<select value={type} onChange={e=>setType(e.target.value as AccountType)}>{ACCOUNT_TYPES.map(item=><option key={item} value={item}>{accountTypeLabel(item,lang)}</option>)}</select><small className="nq-ve-hint">{accountTypeHint(type,lang)}</small></label></div></section>
          <section className="nq-ve-section" id="nq-company-logo"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><ImagePlus size={19}/></span><div><h3>{t('Android driver-app logo','شعار تطبيق السائق على أندرويد')}</h3></div></div><div className="nq-ve-fields"><label>{t('Upload or replace company logo','رفع أو استبدال شعار الشركة')}<input type="file" accept="image/png,image/jpeg,image/webp" onChange={changeLogo}/><small className="nq-entity-hint">{t('PNG, JPEG or WebP · maximum 220 KB','PNG أو JPEG أو WebP · الحد الأقصى 220 كيلوبايت')}</small></label><div className="nq-entity-logo-preview"><div>{logo?<img src={logo} alt={t('Selected logo preview','معاينة الشعار المختار')}/>:<ImagePlus size={36}/>}</div><span>{logo?t('Selected company logo','الشعار المختار'):t('No logo uploaded','لم يتم رفع شعار')}</span>{logo&&<button type="button" className="nq-ve-cancel" onClick={()=>setLogo('')}>{t('Remove logo','إزالة الشعار')}</button>}</div></div></section>
          <section className="nq-ve-section" id="nq-company-fleet"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><CarFront size={19}/></span><div><h3>{t('Company fleet summary','ملخص أسطول الشركة')}</h3></div></div><div className="nq-entity-stats"><div><Users size={18}/><strong>{driverCount}</strong><span>{t('Drivers','السائقون')}</span></div><div><CarFront size={18}/><strong>{vehicleCount}</strong><span>{t('Vehicles','السيارات')}</span></div><div><ShieldCheck size={18}/><strong>{userCount}</strong><span>{t('User accounts','حسابات المستخدمين')}</span></div></div></section>
          {error&&<div role="alert" className="nq-ve-error">{error}</div>}
          <footer className="nq-ve-footer"><span>{changed?t('Unsaved changes','تغييرات غير محفوظة'):t('All fields are up to date','البيانات محدثة')}</span><div><button type="button" className="nq-ve-cancel" onClick={close} disabled={busy}>{t('Cancel','إلغاء')}</button><button type="submit" className="nq-ve-save" disabled={!changed||busy}><Save size={17}/>{busy?t('Saving…','جارٍ الحفظ…'):t('Save all changes','حفظ جميع التغييرات')}</button></div></footer>
        </div></div>
    </form>
  </section>;
}
