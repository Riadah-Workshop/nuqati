// Roles and Access (December 2026): a company admin decides, page by page, what each of his users may see and change.
// Top: the company's roles (a name and None / View / Manage for every page). Bottom: the company's users, the role each one holds,
// and a short form to add a fleet manager or a representative. A role only reduces what the user's account type allows; the
// server enforces it on every request (backend/app/access_control.py). What is shown is decided in accessUi.ts.
import { useEffect, useRef, useState } from 'react';
import RowMenu from './RowMenu';
import { ROLE_PAGES, blankPermissions, can, levelText, roleProblem, summary, userProblem, type Level, type Permissions, type Role } from './accessUi';

type Lang = 'en'|'ar';
type Person = {id:number;full_name:string;email:string;role:string;company_id:number|null;is_active:boolean;custom_role_id?:number|null};
type Props = {lang:Lang;companyId:string;meId:number;meRole:string;myPermissions:Permissions|null;load:(path:string,options?:RequestInit)=>Promise<unknown>};
const LEVELS:Level[] = ['none','view','manage'];
const TYPE_WORDS:Record<string,[string,string]> = {company_admin:['Company admin','مدير الشركة'],fleet_manager:['Fleet manager','مدير الأسطول'],representative:['Representative','مندوب'],workshop_staff:['Workshop staff','موظف الورشة'],driver:['Driver login','دخول سائق'],super_admin:['Super Admin','مدير عام']};

export default function RolesAccess({lang,companyId,meId,meRole,myPermissions,load}:Props){
  const en = lang==='en';
  const loader = useRef(load); loader.current = load;
  const [roles,setRoles] = useState<Role[]|null>(null);
  const [people,setPeople] = useState<Person[]>([]);
  const [editing,setEditing] = useState<{id:number|null;name:string;permissions:Permissions}|null>(null);
  const [adding,setAdding] = useState<{name:string;email:string;password:string;type:string}|null>(null);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  const [reload,setReload] = useState(0);
  const query = companyId?`?company_id=${encodeURIComponent(companyId)}`:'';
  const typeText = (role:string)=>TYPE_WORDS[role]?.[en?0:1]||role;

  useEffect(()=>{
    let alive=true;
    Promise.all([loader.current(`/api/v1/roles${query}`),loader.current('/api/v1/users')]).then(([r,u])=>{
      if(!alive)return;
      setRoles((r as {roles:Role[]}).roles||[]);
      setPeople((u as Person[]).filter(p=>p.role!=='driver'&&p.role!=='super_admin'&&(!companyId||String(p.company_id)===companyId)));
    }).catch(e=>{if(alive){setRoles(current=>current||[]);setMessage(String(e));}});
    return ()=>{alive=false;};
  },[query,companyId,reload]);

  const saveRole = async()=>{
    if(!editing)return;
    const problem=roleProblem(editing.name,editing.permissions,lang);
    if(problem){setMessage(problem);return;}
    setBusy(true);setMessage('');
    try{
      const body=JSON.stringify({name:editing.name,permissions:editing.permissions,company_id:companyId?Number(companyId):null});
      if(editing.id===null)await loader.current('/api/v1/roles',{method:'POST',body});
      else await loader.current(`/api/v1/roles/${editing.id}`,{method:'PUT',body});
      setEditing(null);setReload(n=>n+1);setMessage(en?'Role saved. It applies from each user\'s next click.':'تم حفظ الدور. يُطبَّق من النقرة التالية لكل مستخدم.');
    }catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };
  const deleteRole = async(role:Role)=>{
    if(!window.confirm(en?`Delete the role "${role.name}"?`:`حذف الدور «${role.name}»؟`))return;
    try{await loader.current(`/api/v1/roles/${role.id}`,{method:'DELETE'});setReload(n=>n+1);setMessage('');}
    catch(e){setMessage(String(e));}
  };
  const assign = async(person:Person,value:string)=>{
    const roleId=value===''?null:Number(value);
    if(roleId===null&&!window.confirm(en?`Remove the role from ${person.full_name}? He then sees everything a ${typeText(person.role)} can.`:`إزالة الدور عن ${person.full_name}؟ سيرى بعدها كل ما يتاح لـ ${typeText(person.role)}.`))return;
    try{await loader.current(`/api/v1/users/${person.id}/role`,{method:'PUT',body:JSON.stringify({role_id:roleId})});setReload(n=>n+1);setMessage('');}
    catch(e){setMessage(String(e));}
  };
  const addUser = async()=>{
    if(!adding)return;
    const problem=userProblem(adding.name,adding.email,adding.password,lang);
    if(problem){setMessage(problem);return;}
    setBusy(true);setMessage('');
    try{
      await loader.current('/api/v1/users',{method:'POST',body:JSON.stringify({full_name:adding.name.trim(),email:adding.email.trim(),password:adding.password,role:adding.type,company_id:companyId?Number(companyId):null})});
      setAdding(null);setReload(n=>n+1);setMessage(en?'User added. Give him the password privately, then choose his role below.':'تمت إضافة المستخدم. سلّمه كلمة المرور بشكل خاص ثم اختر دوره أدناه.');
    }catch(e){setMessage(String(e));}
    finally{setBusy(false);}
  };
  const setLevel = (page:string,level:Level)=>editing&&setEditing({...editing,permissions:{...editing.permissions,[page]:level}});
  const setAll = (level:Level)=>editing&&setEditing({...editing,permissions:Object.fromEntries(ROLE_PAGES.map(([page])=>[page,can(myPermissions,page,level==='manage'?'manage':'view')||level==='none'?level:'none'])) as Permissions});

  return <section className="panel nq-lt nq-roles" dir={en?'ltr':'rtl'}>
    <p className="nq-att-help">{en?'A role chooses, for each page, whether a user sees nothing, can view, or can manage (add, change and delete). A role can only reduce what the user\'s account type allows; it never gives more.':'الدور يحدد لكل صفحة: لا شيء، عرض، أو إدارة (إضافة وتعديل وحذف). الدور يقلّل فقط مما يتيحه نوع حساب المستخدم ولا يزيد عليه.'}</p>
    {message&&<div className="notice" role="status">{message}</div>}

    <div className="nq-roles-head"><h3>{en?'Roles':'الأدوار'}</h3>
      {!editing&&<button type="button" className="primary" onClick={()=>{setEditing({id:null,name:'',permissions:blankPermissions()});setMessage('');}}>{en?'New role':'دور جديد'}</button>}</div>
    {!editing&&<div className="table-wrap"><table>
      <thead><tr><th>{en?'Role':'الدور'}</th><th>{en?'Pages':'الصفحات'}</th><th>{en?'Users':'المستخدمون'}</th><th>{en?'Actions':'الإجراءات'}</th></tr></thead>
      <tbody>
        {(roles||[]).map(role=><tr key={role.id}><td dir="auto"><strong>{role.name}</strong></td><td>{summary(role.permissions,lang)}</td><td>{role.holders}</td>
          <td><RowMenu lang={lang} label={en?`Actions for ${role.name}`:`إجراءات ${role.name}`} items={[
            {id:'edit',label:en?'Edit':'تعديل',onSelect:()=>{setEditing({id:role.id,name:role.name,permissions:{...blankPermissions(),...role.permissions}});setMessage('');}},
            {id:'delete',label:role.holders>0?(en?'Delete (users hold this role)':'حذف (يوجد مستخدمون بهذا الدور)'):(en?'Delete':'حذف'),danger:true,disabled:role.holders>0,onSelect:()=>void deleteRole(role)}]}/></td></tr>)}
        {roles&&roles.length===0&&<tr><td colSpan={4}>{en?'No roles yet. Without a role, a user sees everything his account type allows.':'لا أدوار بعد. بدون دور يرى المستخدم كل ما يتيحه نوع حسابه.'}</td></tr>}
      </tbody></table></div>}

    {editing&&<div className="nq-roles-editor">
      <label>{en?'Role name':'اسم الدور'}<input value={editing.name} maxLength={60} onChange={e=>setEditing({...editing,name:e.target.value})} placeholder={en?'Night supervisor':'مشرف الوردية الليلية'}/></label>
      <div className="nq-roles-all">{en?'Set all pages to':'ضبط كل الصفحات على'}: {LEVELS.map(level=><button key={level} type="button" className="refresh" onClick={()=>setAll(level)}>{levelText(level,lang)}</button>)}</div>
      <div className="table-wrap"><table>
        <thead><tr><th>{en?'Page':'الصفحة'}</th>{LEVELS.map(level=><th key={level}>{levelText(level,lang)}</th>)}</tr></thead>
        <tbody>{ROLE_PAGES.map(([page,enName,arName])=><tr key={page}><td>{en?enName:arName}</td>
          {LEVELS.map(level=>{const allowed=level==='none'||can(myPermissions,page,level==='manage'?'manage':'view');
            return <td key={level}><input type="radio" name={`level-${page}`} aria-label={`${en?enName:arName}: ${levelText(level,lang)}`} checked={(editing.permissions[page]||'none')===level} disabled={!allowed} onChange={()=>setLevel(page,level)}/></td>;})}
        </tr>)}</tbody></table></div>
      <div className="nq-docs-actions"><button type="button" className="primary" disabled={busy} onClick={()=>void saveRole()}>{busy?(en?'Saving…':'جارٍ الحفظ…'):(en?'Save role':'حفظ الدور')}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>{setEditing(null);setMessage('');}}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}

    <div className="nq-roles-head"><h3>{en?'Users of the company':'مستخدمو الشركة'}</h3>
      {!adding&&<button type="button" className="primary" onClick={()=>{setAdding({name:'',email:'',password:'',type:'fleet_manager'});setMessage('');}}>{en?'Add a user':'إضافة مستخدم'}</button>}</div>
    {adding&&<div className="nq-roles-editor nq-roles-add">
      <label>{en?'Full name':'الاسم الكامل'}<input value={adding.name} onChange={e=>setAdding({...adding,name:e.target.value})}/></label>
      <label>{en?'E-mail':'البريد الإلكتروني'}<input type="email" dir="ltr" value={adding.email} onChange={e=>setAdding({...adding,email:e.target.value})}/></label>
      <label>{en?'Temporary password (12 or more characters)':'كلمة مرور مؤقتة (12 حرفاً أو أكثر)'}<input type="text" dir="ltr" autoComplete="off" value={adding.password} onChange={e=>setAdding({...adding,password:e.target.value})}/></label>
      <label>{en?'Account type':'نوع الحساب'}<select value={adding.type} onChange={e=>setAdding({...adding,type:e.target.value})}>
        <option value="fleet_manager">{typeText('fleet_manager')}</option><option value="representative">{typeText('representative')}</option></select></label>
      <div className="nq-docs-actions"><button type="button" className="primary" disabled={busy} onClick={()=>void addUser()}>{en?'Add':'إضافة'}</button>
        <button type="button" className="refresh" disabled={busy} onClick={()=>{setAdding(null);setMessage('');}}>{en?'Cancel':'إلغاء'}</button></div>
    </div>}
    <div className="table-wrap"><table>
      <thead><tr><th>{en?'Name':'الاسم'}</th><th>{en?'E-mail':'البريد'}</th><th>{en?'Account type':'نوع الحساب'}</th><th>{en?'Role':'الدور'}</th></tr></thead>
      <tbody>{people.map(person=>{
        const locked=person.id===meId||(person.role==='company_admin'&&meRole!=='super_admin');
        return <tr key={person.id}><td dir="auto">{person.full_name}{!person.is_active&&<small className="nq-docs-note"> · {en?'inactive':'غير نشط'}</small>}</td><td dir="ltr">{person.email}</td><td>{typeText(person.role)}</td>
          <td>{locked?<span className="nq-docs-note">{person.id===meId?(en?'You':'أنت'):(en?'Full access':'صلاحية كاملة')}</span>
            :<select aria-label={en?`Role of ${person.full_name}`:`دور ${person.full_name}`} value={person.custom_role_id??''} onChange={e=>void assign(person,e.target.value)}>
              <option value="">{en?'No role (everything the account type allows)':'بلا دور (كل ما يتيحه نوع الحساب)'}</option>
              {(roles||[]).map(role=><option key={role.id} value={role.id}>{role.name}</option>)}</select>}</td></tr>;})}
        {people.length===0&&<tr><td colSpan={4}>{en?'No users yet.':'لا مستخدمون بعد.'}</td></tr>}
      </tbody></table></div>
  </section>;
}
