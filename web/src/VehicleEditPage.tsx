import { useState, type FormEvent } from 'react';
import { classOf, createBody, eligibleDrivers, formChanged, formFromVehicle, formProblem, makeModelText, modeText, readingChanged, updateBody, withVehicleClass, type VehicleCreateBody, type VehicleForm } from './vehicleFormUi';
import { VEHICLE_CLASSES, classCovers, className as vehicleClassName, type VehicleClass } from './vehicleClasses';
import { MAX_MAKE_OTHER, MAX_MODEL_OTHER, OTHER, makesFor, modelsFor, withMake, withModel, yearOptions } from './vehicleCatalog';
import { ArrowLeft, ArrowRight, BadgeCheck, CarFront, ClipboardList, Gauge, Save, UserRound, Wrench } from 'lucide-react';
import ProfilePhoto from './ProfilePhoto';
import SubjectDocuments from './SubjectDocuments';

export type EditableVehicle = {
  id:number;
  company_id:number;
  plate_number:string;
  make_model:string;
  year:number|null;
  door_number:string|null;
  odometer_km:number|null;
  assigned_driver_id?:number|null;
  vehicle_class:VehicleClass;
};
export type NewVehicle = VehicleCreateBody;
export type VehicleDriverOption = {id:number;company_id:number;full_name:string};
export type VehicleUpdate = {
  plate_number?:string;
  make_model?:string;
  year?:number|null;
  door_number?:string|null;
  assigned_driver_id?:number|null;
  vehicle_class?:VehicleClass;
  odometer_correction_km?:number;
  odometer_correction_reason?:string;
};

type Props = {
  /** The vehicle to edit, or null to add a new one (the same page, the same fields). */
  vehicle:EditableVehicle|null;
  /** The company a new vehicle is added to (for an existing vehicle it is the vehicle's own). */
  companyId:number;
  companyName:string;
  drivers:VehicleDriverOption[];
  vehicles:EditableVehicle[];
  canEdit:boolean;
  canCorrectOdometer:boolean;
  lang:'en'|'ar';
  onClose:()=>void;
  onSave:(changes:VehicleUpdate)=>Promise<void>;
  /** Adding: the page hands up the vehicle and the photo that was chosen (if any); the owner sends the photo once the vehicle exists. */
  onCreate?:(vehicle:NewVehicle,photo?:Blob|null)=>Promise<void>;
  /** Where and as whom the photo is fetched and sent; without it the page has no photo block. */
  photo?:{api:string;token:string};
};

/** One edit surface; all vehicle edits are submitted through a single Save action. With no vehicle it is the page that adds one. */
export default function VehicleEditPage({vehicle,companyId,companyName,drivers,vehicles,canEdit,canCorrectOdometer,lang,onClose,onSave,onCreate,photo}:Props){
  const ar=lang==='ar';
  const creating=vehicle===null;
  const editable=creating||canEdit;
  const mayCorrect=!creating&&canCorrectOdometer;
  const [form,setForm]=useState<VehicleForm>(()=>formFromVehicle(vehicle));
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [pendingPhoto,setPendingPhoto]=useState<Blob|null>(null);
  const set=<K extends keyof VehicleForm>(key:K,value:VehicleForm[K])=>setForm(current=>({...current,[key]:value}));
  const setClass=(value:string)=>setForm(current=>withVehicleClass(current,classOf(value)));
  const setMake=(value:string)=>setForm(current=>({...current,...withMake(current,value)}));
  const setModel=(value:string)=>setForm(current=>({...current,...withModel(current,value)}));

  const hasChanges=formChanged(vehicle,form,mayCorrect);
  const correcting=readingChanged(vehicle,form,mayCorrect);
  const ownCompany=vehicle?vehicle.company_id:companyId;
  const assigned=drivers.find(d=>d.id===vehicle?.assigned_driver_id);
  const choices=eligibleDrivers(drivers,ownCompany,vehicles,vehicle?vehicle.id:null,vehicle?.assigned_driver_id);
  const t=(en:string,arabic:string)=>ar?arabic:en;
  const words=modeText(creating?'create':'edit',canEdit,lang);
  const shownPlate=vehicle?vehicle.plate_number:form.plate.trim();
  const shownModel=makeModelText(form);
  const makes=makesFor(form.vehicleClass);
  const models=modelsFor(form.vehicleClass,form.make);
  const years=yearOptions(vehicle?vehicle.year:null);
  const other=t('Other (not in the list)','أخرى (غير موجودة في القائمة)');

  function close(){
    if(busy)return;
    if(hasChanges&&!window.confirm(words.discard))return;
    onClose();
  }
  async function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(!editable||busy||!hasChanges)return;
    setError('');
    const problem=formProblem(vehicle,form,mayCorrect,lang);
    if(problem){setError(problem);return;}
    setBusy(true);
    try{
      if(vehicle)await onSave(updateBody(vehicle,form,mayCorrect));
      else if(onCreate)await onCreate(createBody(companyId,form),pendingPhoto);
    }catch(err){setError(err instanceof Error?err.message:String(err));}
    finally{setBusy(false);}
  }

  return <section className="nq-vehicle-editor" dir={ar?'rtl':'ltr'} aria-label={words.aria}>
    <div className="nq-ve-breadcrumb"><button type="button" onClick={close} className="nq-ve-back">{ar?<ArrowRight size={16}/>:<ArrowLeft size={16}/>} {t('All vehicles','كل المركبات')}</button><span>/</span><strong>{vehicle?vehicle.plate_number:words.crumb}</strong></div>
    <form onSubmit={save}>
      <header className="nq-ve-header">
        <div className="nq-ve-header-title"><div className="nq-ve-title-icon"><CarFront size={25}/></div><div><span className="nq-ve-kicker">{words.kicker}</span><h2>{words.heading} {vehicle&&<span>{vehicle.plate_number}</span>}</h2><p>{words.intro}</p></div></div>
        <div className="nq-ve-header-actions">{!creating&&<span className="nq-ve-availability"><BadgeCheck size={16}/>{t('Registered','مسجلة')}</span>}<button type="button" className="nq-ve-cancel" onClick={close} disabled={busy}>{t('Cancel','إلغاء')}</button>{editable&&<button className="nq-ve-save" type="submit" disabled={busy||!hasChanges}><Save size={17}/>{busy?words.saving:words.save}</button>}</div>
      </header>
      <div className="nq-ve-workspace">
        <aside className="nq-ve-aside" aria-label={t('Vehicle sections','أقسام المركبة')}>
          <div className="nq-ve-preview"><div className="nq-ve-car"><CarFront size={54} strokeWidth={1.45}/></div><strong>{shownPlate||'—'}</strong><small>{shownModel||'—'}</small><div className="nq-ve-preview-company">{companyName}</div></div>
          <nav className="nq-ve-sections"><a href="#nq-vehicle-details"><ClipboardList size={17}/>{t('Asset details','تفاصيل المركبة')}</a><a href="#nq-vehicle-assignment"><UserRound size={17}/>{t('Driver assignment','تعيين السائق')}</a><a href="#nq-vehicle-documents"><ClipboardList size={17}/>{t('Documents','المستندات')}</a><a href="#nq-vehicle-odometer"><Gauge size={17}/>{t('Meter readings','قراءة العداد')}</a></nav>
          <div className="nq-ve-aside-tip"><Wrench size={18}/><p>{t('Maintenance, hardware and trip records remain on their existing pages.','تبقى الصيانة وأجهزة التتبع والرحلات في صفحاتها الحالية.')}</p></div>
        </aside>
        <div className="nq-ve-main">
          <section id="nq-vehicle-details" className="nq-ve-section"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><ClipboardList size={19}/></span><div><h3>{t('Asset details','تفاصيل المركبة')}</h3></div></div>
            <div className="nq-ve-fields">
              <label>{t('Plate number','رقم اللوحة')} <span className="nq-ve-required">*</span><input required maxLength={40} value={form.plate} onChange={e=>set('plate',e.target.value)} disabled={!editable}/></label>
              <label>{t('Company / fleet','الشركة / الأسطول')}<input value={companyName} readOnly aria-readonly="true" title={t('Company cannot be changed here','لا يمكن تغيير الشركة هنا')}/></label>
              <label>{t('Vehicle type','نوع المركبة')} <span className="nq-ve-required">*</span><select value={form.vehicleClass} onChange={e=>setClass(e.target.value)} disabled={!editable}>{VEHICLE_CLASSES.map(cls=><option key={cls} value={cls}>{t(`${vehicleClassName(cls,'en')} (${cls}): ${classCovers(cls,'en')}`,`${vehicleClassName(cls,'ar')} (${cls}): ${classCovers(cls,'ar')}`)}</option>)}</select><small>{t('Choose this first: it decides which makes and models are listed, and which event values (speeding, harsh braking …) apply to this vehicle.','اختر هذا أولاً: يحدد الشركات والموديلات المعروضة، وقيم الأحداث (السرعة، الفرملة الشديدة …) التي تنطبق على هذه المركبة.')}</small></label>
              <label>{t('Make','الشركة المصنعة')} <span className="nq-ve-required">*</span><select value={form.make} onChange={e=>setMake(e.target.value)} disabled={!editable}><option value="">{t('Select make','اختر الشركة المصنعة')}</option>{makes.map(make=><option key={make} value={make}>{make}</option>)}<option value={OTHER}>{other}</option></select></label>
              {form.make===OTHER&&<label>{t('Type the make','اكتب الشركة المصنعة')} <span className="nq-ve-required">*</span><input maxLength={MAX_MAKE_OTHER} value={form.makeOther} onChange={e=>set('makeOther',e.target.value)} disabled={!editable} placeholder="Toyota"/></label>}
              {form.make===OTHER
                ?<label>{t('Type the model','اكتب الموديل')}<input maxLength={MAX_MODEL_OTHER} value={form.modelOther} onChange={e=>set('modelOther',e.target.value)} disabled={!editable} placeholder="Camry"/></label>
                :<label>{t('Model','الموديل')} <span className="nq-ve-required">*</span><select value={form.model} onChange={e=>setModel(e.target.value)} disabled={!editable||form.make===''}><option value="">{form.make===''?t('Select the make first','اختر الشركة المصنعة أولاً'):t('Select model','اختر الموديل')}</option>{models.map(model=><option key={model} value={model}>{model}</option>)}<option value={OTHER}>{other}</option></select></label>}
              {form.make!==OTHER&&form.model===OTHER&&<label>{t('Type the model','اكتب الموديل')} <span className="nq-ve-required">*</span><input maxLength={MAX_MODEL_OTHER} value={form.modelOther} onChange={e=>set('modelOther',e.target.value)} disabled={!editable} placeholder="Camry"/></label>}
              <label>{t('Model year','سنة الموديل')}<select value={form.year} onChange={e=>set('year',e.target.value)} disabled={!editable}><option value="">{t('Not available / other','غير متوفرة / أخرى')}</option>{years.map(year=><option key={year} value={String(year)}>{year}</option>)}</select></label>
              <label>{t('Fleet / door number','رقم الأسطول / الباب')}<input maxLength={40} value={form.door} onChange={e=>set('door',e.target.value)} disabled={!editable} placeholder="014"/></label>
              {vehicle&&<label>{t('Vehicle ID','معرّف المركبة')}<input value={String(vehicle.id)} readOnly aria-readonly="true"/></label>}
            </div>
          </section>
          <section id="nq-vehicle-assignment" className="nq-ve-section"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><UserRound size={19}/></span><div><h3>{t('Driver assignment','تعيين السائق')}</h3></div></div>
            <div className="nq-ve-fields"><label>{t('Assigned driver','السائق المعيّن')}<select value={form.driver} onChange={e=>set('driver',e.target.value)} disabled={!editable}><option value="">{t('Unassigned — no driver','غير معيّن — بدون سائق')}</option>{choices.map(d=><option key={d.id} value={d.id}>{d.full_name} (#{d.id})</option>)}{form.driver!==''&&!choices.some(d=>String(d.id)===form.driver)&&<option value={form.driver}>{assigned?.full_name||`#${form.driver}`}</option>}</select></label><div className="nq-ve-info"><BadgeCheck size={17}/>{t('Existing vehicle / driver assignment rules remain enforced by Nuqati.','تبقى قواعد الربط والتسليم بين المركبة والسائق مفعّلة في نقاطي.')}</div></div>
          </section>
          {photo&&<section id="nq-vehicle-photo" className="nq-ve-section"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><CarFront size={19}/></span><div><h3>{t('Vehicle photo','صورة المركبة')}</h3></div></div>
            <ProfilePhoto kind="vehicles" ownerId={vehicle?vehicle.id:null} api={photo.api} token={photo.token} lang={lang} canEdit={editable} subject={shownPlate} onPending={creating?setPendingPhoto:undefined}/>
          </section>}
          {photo&&<section id="nq-vehicle-documents" className="nq-ve-section"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><ClipboardList size={19}/></span><div><h3>{t('Documents','المستندات')}</h3><p>{t('Periodic inspection (MVPI), insurance and registration: a photo and the expiry date. They stay with the vehicle when its driver changes.','الفحص الدوري والتأمين والاستمارة: صورة وتاريخ الانتهاء. تبقى مع المركبة عند تغيير سائقها.')}</p></div></div>
            {vehicle?<SubjectDocuments subject="vehicle" subjectId={vehicle.id} companyId={vehicle.company_id} api={photo.api} token={photo.token} lang={lang} canEdit name={vehicle.plate_number}/>
              :<div className="nq-ve-info">{t('Save the vehicle first, then open it to add its documents.','احفظ المركبة أولاً ثم افتحها لإضافة مستنداتها.')}</div>}
          </section>}
          <section id="nq-vehicle-odometer" className="nq-ve-section"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><Gauge size={19}/></span><div><h3>{t('Meter readings','قراءة العداد')}</h3><p>{words.meterSub}</p></div></div>
            <div className="nq-ve-fields"><label>{words.odometerLabel}<input type="number" step="0.1" min="0" value={form.odometer} onChange={e=>set('odometer',e.target.value)} disabled={!editable||(!creating&&!canCorrectOdometer)} placeholder={creating?'85000':t('Not recorded','غير مسجّل')}/></label><div className="nq-ve-info"><Gauge size={17}/>{creating?words.odometerNote:canCorrectOdometer?t('Changing this value creates a dated correction in odometer history.','تغيير هذا الرقم يسجل تصحيحاً مؤرخاً في سجل العداد.'):t('Only the Super Admin may correct the odometer. Record normal readings on the Odometer page.','تصحيح العداد للمدير العام فقط. يمكن تسجيل القراءات العادية من صفحة العداد.')}</div>
              {correcting&&<label className="nq-ve-wide">{t('Reason for odometer correction','سبب تصحيح العداد')} <span className="nq-ve-required">*</span><textarea required minLength={5} maxLength={500} rows={3} value={form.reason} onChange={e=>set('reason',e.target.value)} placeholder={t('Explain why the reading is being corrected','اشرح سبب تصحيح قراءة العداد')}/></label>}
            </div>
          </section>
          {error&&<div className="nq-ve-error" role="alert">{error}</div>}
          <footer className="nq-ve-footer"><span>{hasChanges?words.pending:words.clean}</span><div><button type="button" className="nq-ve-cancel" onClick={close} disabled={busy}>{t('Cancel','إلغاء')}</button>{editable&&<button type="submit" className="nq-ve-save" disabled={busy||!hasChanges}><Save size={17}/>{busy?words.saving:words.save}</button>}</div></footer>
        </div>
      </div>
    </form>
  </section>;
}
