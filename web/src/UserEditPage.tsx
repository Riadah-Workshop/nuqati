import { useState, type FormEvent } from 'react';
import { TwoStepAdminReset } from './TwoStep';
import { ArrowLeft, ArrowRight, BadgeCheck, Building2, ClipboardList, IdCard, KeyRound, LockKeyhole, Mail, Save, ShieldCheck, UserCog, UserRound } from 'lucide-react';
import { CREATE_ROLES, MAX_EMAIL, MAX_NAME, MIN_NAME, ROLES, companyRequired, createBody, formChanged, formFromUser, formProblem, modeText, roleName as roleLabel, updateBody, type UserCreateBody, type UserUpdateBody } from './userFormUi';

export type EditableUser = {
  id: number;
  email: string;
  full_name: string;
  role: string;
  company_id: number | null;
  is_active: boolean;
  /** The platform owner: keeps its role, company and access (app/root_account.py). */
  is_root?: boolean;
};
export type UserUpdate = UserUpdateBody;
export type NewUser = UserCreateBody;
// ONE page adds a user and sends the invitation (user is null) and edits a user. The rules are in userFormUi.ts.
type Props = {
  user: EditableUser | null;
  /** Adding: the company the top bar has selected (the new user belongs to it). */
  companyId?: number | null;
  companies: {id:number;name:string}[];
  currentUserId: number;
  lang: 'en' | 'ar';
  onClose: () => void;
  onSave: (changes:UserUpdate) => Promise<void>;
  onCreate?: (user:NewUser) => Promise<void>;
  /** With these two the page shows the two-step sign-in status and the reset button (super admin only; the server enforces it). */
  api?: string;
  token?: string;
};

export default function UserEditPage({user,companyId=null,companies,currentUserId,lang,onClose,onSave,onCreate,api,token}:Props){
  const ar=lang==='ar';
  const t=(en:string,arabic:string)=>ar?arabic:en;
  const creating=user===null;
  const words=modeText(creating?'create':'edit',lang);
  const [form,setForm]=useState(()=>formFromUser(user,companyId));
  const set=(patch:Partial<typeof form>)=>setForm(current=>({...current,...patch}));
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const isSelf=user!==null&&user.id===currentUserId;
  const selectedCompany=companies.find(company=>String(company.id)===form.companyId)?.name;
  const needsCompany=companyRequired(form.role);
  const changed=formChanged(user,form);
  const shownName=form.name.trim()||(user?user.full_name:words.crumb);
  const close=()=>{
    if(busy)return;
    if(changed&&!window.confirm(words.discard))return;
    onClose();
  };
  async function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(busy||!changed)return;
    setError('');
    const problem=formProblem(user,form,companies.map(c=>c.id),isSelf,lang);
    if(problem){setError(problem);return;}
    setBusy(true);
    try{
      if(user)await onSave(updateBody(user,form));
      else if(onCreate)await onCreate(createBody(form));
    }
    catch(err){setError(err instanceof Error?err.message:String(err));}
    finally{setBusy(false);}
  }
  const roleName=(value:string)=>roleLabel(value,lang);
  return <section className="nq-vehicle-editor nq-entity-editor nq-user-editor" dir={ar?'rtl':'ltr'} aria-label={words.aria}>
    <div className="nq-ve-breadcrumb"><button type="button" className="nq-ve-back" onClick={close}>{ar?<ArrowRight size={16}/>:<ArrowLeft size={16}/>} {t('All users','كل المستخدمين')}</button><span>/</span><strong>{creating?words.crumb:user.full_name}</strong></div>
    <form onSubmit={save}>
      <header className="nq-ve-header">
        <div className="nq-ve-header-title"><div className="nq-ve-title-icon"><UserCog size={25}/></div><div><span className="nq-ve-kicker">{words.kicker}</span><h2>{words.heading}{!creating&&<> <span>{user.full_name}</span></>}</h2><p>{words.intro}</p></div></div>
        <div className="nq-ve-header-actions">{!creating&&<span className="nq-ve-availability"><BadgeCheck size={16}/>{form.active?t('Active account','حساب نشط'):t('Inactive / pending','غير نشط / بانتظار التفعيل')}</span>}<button type="button" className="nq-ve-cancel" onClick={close} disabled={busy}>{t('Cancel','إلغاء')}</button><button type="submit" className="nq-ve-save" disabled={!changed||busy}><Save size={17}/>{busy?words.saving:words.save}</button></div>
      </header>
      <div className="nq-ve-workspace">
        <aside className="nq-ve-aside"><div className="nq-ve-preview"><div className="nq-ve-car"><UserRound size={54} strokeWidth={1.5}/></div><strong>{shownName}</strong><small>{creating?t('New user','مستخدم جديد'):<>{t('User account','حساب المستخدم')} #{user.id}</>}</small><div className="nq-ve-preview-company">{roleName(form.role)}</div></div>
          <nav className="nq-ve-sections" aria-label={t('User editor sections','أقسام تعديل المستخدم')}><a href="#nq-user-profile"><IdCard size={17}/>{t('Account details','بيانات الحساب')}</a><a href="#nq-user-access"><ShieldCheck size={17}/>{t('Role & company','الدور والشركة')}</a>{!creating&&<a href="#nq-user-status"><KeyRound size={17}/>{t('Access status','حالة الوصول')}</a>}</nav>
          <div className="nq-ve-aside-tip"><LockKeyhole size={18}/><p>{creating?t('The new user gets an e-mail with a link to set a password; the link works for 24 hours. Until then the account stays pending.','يصل المستخدم الجديد بريد إلكتروني برابط لتعيين كلمة المرور، ويعمل الرابط 24 ساعة. يبقى الحساب بانتظار التفعيل حتى ذلك الحين.'):t('Email changes and password recovery use separate verified security processes. Existing invitation and account controls remain available in the users list.','تغيير البريد واستعادة كلمة المرور تتم عبر إجراءات أمان مستقلة. تبقى الدعوات وإدارة الحسابات متاحة من قائمة المستخدمين.')}</p></div>
        </aside>
        <div className="nq-ve-main">
          <section className="nq-ve-section" id="nq-user-profile"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><ClipboardList size={19}/></span><div><h3>{t('Account details','بيانات الحساب')}</h3><p>{creating?t('Who the user is and where the invitation is sent','من هو المستخدم وإلى أين تُرسل الدعوة'):t('User identity and registered sign-in address','هوية المستخدم وبريد تسجيل الدخول')}</p></div></div>
            <div className="nq-ve-fields"><label>{t('Full name','الاسم الكامل')} <span className="nq-ve-required">*</span><input autoFocus required minLength={MIN_NAME} maxLength={MAX_NAME} value={form.name} onChange={e=>set({name:e.target.value})}/></label>{creating
              ?<><label>{t('Email','البريد الإلكتروني')} <span className="nq-ve-required">*</span><input type="email" required maxLength={MAX_EMAIL} autoComplete="off" value={form.email} onChange={e=>set({email:e.target.value})}/></label><div className="nq-ve-info"><Mail size={17}/>{t('The activation link is sent to this address.','يُرسل رابط التفعيل إلى هذا البريد.')}</div></>
              :<><label>{t('User ID','معرّف المستخدم')}<input value={user.id} readOnly/></label>
              <label>{t('Account email','البريد الإلكتروني للحساب')}<input type="email" value={user.email} readOnly/></label><div className="nq-ve-info"><Mail size={17}/>{t('Email is read-only here. Use the verified email-change flow for your own account.','البريد للعرض فقط. استخدم إجراء تغيير البريد الموثق لحسابك الشخصي.')}</div></>}</div>
          </section>
          <section className="nq-ve-section" id="nq-user-access"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><Building2 size={19}/></span><div><h3>{t('Role & company assignment','الدور وربط الشركة')}</h3><p>{t('Select the user’s permission role and owning company','حدد صلاحيات المستخدم والشركة المرتبط بها')}</p></div></div>
            <div className="nq-ve-fields"><label>{t('Access role','الدور والصلاحية')} <span className="nq-ve-required">*</span><select required value={form.role} onChange={e=>set({role:e.target.value})} disabled={isSelf||!!user?.is_root}>{(creating?CREATE_ROLES:ROLES).map(r=><option key={r} value={r}>{roleName(r)}</option>)}</select>{user?.is_root?<small className="nq-entity-hint">{t('Root account: the platform owner. Its role and access cannot be changed here.','حساب المالك: مالك النظام. لا يمكن تغيير دوره أو صلاحياته من هنا.')}</small>:isSelf&&<small className="nq-entity-hint">{t('Your own Super Admin role cannot be changed.','لا يمكن تغيير صلاحية المدير العام لحسابك.')}</small>}</label>
              {creating?<label>{t('Assigned company','الشركة المرتبطة')}<input readOnly value={selectedCompany||''}/></label>
              :needsCompany?<label>{t('Assigned company','الشركة المرتبطة')} <span className="nq-ve-required">*</span><select required value={form.companyId} onChange={e=>set({companyId:e.target.value})}><option value="">{t('Choose company','اختر الشركة')}</option>{companies.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>:<label>{t('Assigned company','الشركة المرتبطة')}<input readOnly value={t('Platform-wide · all companies','النظام بالكامل · كل الشركات')}/></label>}
              <div className="nq-ve-info nq-ve-wide"><ShieldCheck size={17}/>{form.role==='super_admin'?t('Super Admin access spans the platform. Super Admin accounts cannot be assigned to a client company. Only the root account can create, change or remove a Super Admin.','صلاحية المدير العام تشمل المنصة كاملة، ولا يمكن ربط هذا الدور بشركة عميلة.'):t(`The selected role applies to ${selectedCompany||'the assigned company'} according to existing server access rules.`,`يسري الدور المختار على ${selectedCompany||'الشركة المحددة'} وفق ضوابط الصلاحيات المعتمدة في الخادم.`)}</div></div>
          </section>
          {!creating&&<section className="nq-ve-section" id="nq-user-status"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><KeyRound size={19}/></span><div><h3>{t('Access status','حالة الوصول')}</h3><p>{t('Manage whether the account can sign in','تحديد إمكانية تسجيل دخول المستخدم')}</p></div></div>
            <div className="nq-ve-fields"><label>{t('Account status','حالة الحساب')}<select value={form.active?'active':'inactive'} onChange={e=>set({active:e.target.value==='active'})} disabled={isSelf}><option value="active">{t('Active','نشط')}</option><option value="inactive">{t('Inactive / pending','غير نشط / بانتظار التفعيل')}</option></select></label><div className="nq-ve-info"><LockKeyhole size={17}/>{t('Activating an account does not set or change a password. Invitations, reminders and password resets stay separate.','تفعيل الحساب لا يُنشئ كلمة مرور ولا يغيرها؛ تبقى الدعوات والتذكيرات وإعادة التعيين عمليات منفصلة.')}</div></div>
          </section>}
          {api&&token&&user&&!isSelf&&user.role!=='driver'&&<section className="nq-ve-section" id="nq-user-mfa"><div className="nq-ve-section-heading"><span className="nq-ve-section-icon"><ShieldCheck size={19}/></span><div><h3>{t('Two-step sign-in','تسجيل الدخول بخطوتين')}</h3><p>{t('Authenticator-app code in addition to the password. Reset it if this person lost their phone and recovery codes.','رمز من تطبيق المصادقة إضافة إلى كلمة المرور. أعد تعيينه إذا فقد هذا الشخص هاتفه ورموز الاسترداد.')}</p></div></div>
            <TwoStepAdminReset lang={lang} api={api} token={token} userId={user.id}/>
          </section>}
          {error&&<div role="alert" className="nq-ve-error">{error}</div>}
          <footer className="nq-ve-footer"><span>{changed?words.pending:words.clean}</span><div><button type="button" className="nq-ve-cancel" disabled={busy} onClick={close}>{t('Cancel','إلغاء')}</button><button type="submit" className="nq-ve-save" disabled={!changed||busy}><Save size={17}/>{busy?words.saving:words.save}</button></div></footer>
        </div>
      </div>
    </form>
  </section>;
}
