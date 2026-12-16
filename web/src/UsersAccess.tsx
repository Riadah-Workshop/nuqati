// Users & Access (December 2026 redesign, the owner: "drivers apart from company users, Add user instead of Send invitation or
// reminder, which go in the three dots; remove the old user picker"). Laid out like the user lists of the leading fleet products: one
// header with the Add user button, views as tabs (Company users | Drivers | Platform administrators), search and status chips,
// then one table whose rows open the editor and whose ⋮ holds every action. Rules: usersAccessUi.ts.
import { useMemo, useState, type ReactNode } from 'react';
import { Mail, Pencil, Plus, RefreshCw, Search, ShieldCheck, Trash2, UserCog, UserX } from 'lucide-react';
import RowMenu, { type RowMenuItem } from './RowMenu';
import { counts, initials, mailAction, roleLabel, rowsFor, hasRealEmail, type Lang, type StatusFilter, type UserRow, type View } from './usersAccessUi';
import './users-access.css';

type Viewer = { id: number; role: string };
type Props = {
  lang: Lang; me: Viewer; users: UserRow[]; companyId: string; companyName: string; isSuperAdmin: boolean;
  onAdd: () => void; onEdit: (u: UserRow) => void; onMail: (u: UserRow) => void; onSignInAs: (u: UserRow) => void;
  onReset: (u: UserRow) => void; onUnlock: (u: UserRow) => void; onDeactivate: (u: UserRow) => void; onDelete: (u: UserRow) => void;
  onRefresh: () => void; canReset: (u: UserRow) => boolean; canUnlock: (u: UserRow) => boolean; onViewChange?: (v: View) => void;
};

export default function UsersAccess(p: Props) {
  const en = p.lang === 'en';
  const [view, setView] = useState<View>('company');
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState<StatusFilter>('all');
  const [role, setRole] = useState('all');
  const n = useMemo(() => counts(p.users, p.companyId), [p.users, p.companyId]);
  const rows = useMemo(() => rowsFor(p.users, view, p.companyId, search, status, role), [p.users, view, p.companyId, search, status, role]);
  const roles = useMemo(() => [...new Set(rowsFor(p.users, view, p.companyId, '', 'all', 'all').map(u => u.role))], [p.users, view, p.companyId]);
  const needsCompany = view !== 'platform' && !p.companyId;
  const choose = (v: View) => { setView(v); setRole('all'); p.onViewChange?.(v); };

  const tabs: [View, string, number][] = [
    ['company', en ? 'Company users' : 'مستخدمو الشركة', n.company],
    ['drivers', en ? 'Drivers' : 'السائقون', n.drivers],
    ...(p.isSuperAdmin ? [['platform', en ? 'Platform administrators' : 'إدارة النظام', n.platform] as [View, string, number]] : []),
  ];

  function menu(u: UserRow): RowMenuItem[] {
    const mail = mailAction(u, p.lang);
    const items: (RowMenuItem | false)[] = [
      { id: 'edit', icon: <Pencil size={15}/>, label: en ? 'Edit' : 'تعديل', onSelect: () => p.onEdit(u) },
      !!mail && { id: 'mail', icon: <Mail size={15}/>, label: mail, onSelect: () => p.onMail(u) },
      p.canReset(u) && { id: 'send-reset', icon: <Mail size={15}/>, label: en ? 'Send password reset link' : 'إرسال رابط إعادة تعيين كلمة المرور', onSelect: () => p.onReset(u) },
      p.canUnlock(u) && { id: 'unlock', icon: <ShieldCheck size={15}/>, label: en ? 'Unlock sign-in' : 'فك حظر الدخول', onSelect: () => p.onUnlock(u) },
      p.isSuperAdmin && u.id !== p.me.id && u.is_active && u.role !== 'super_admin' && u.role !== 'driver' &&
        { id: 'sign-in-as', icon: <UserCog size={15}/>, label: en ? 'Sign in as this user' : 'الدخول باسم هذا المستخدم', onSelect: () => p.onSignInAs(u) },
      u.id !== p.me.id && !u.is_root && u.is_active && { id: 'deactivate', icon: <UserX size={15}/>, label: en ? 'Deactivate' : 'تعطيل', onSelect: () => p.onDeactivate(u) },
      p.isSuperAdmin && u.id !== p.me.id && !u.is_root && { id: 'delete', danger: true, icon: <Trash2 size={15}/>, label: en ? 'Delete' : 'حذف', onSelect: () => p.onDelete(u) },
    ];
    return items.filter(Boolean) as RowMenuItem[];
  }

  let body: ReactNode;
  if (needsCompany) body = <div className="nq-ua-empty">{en ? 'Choose a company at the top to see its accounts.' : 'اختر الشركة من الأعلى لعرض حساباتها.'}</div>;
  else if (!rows.length) body = <div className="nq-ua-empty">{search || status !== 'all' || role !== 'all' ? (en ? 'Nobody matches these filters.' : 'لا أحد يطابق هذا البحث.')
    : view === 'drivers' ? (en ? 'No driver accounts yet. Drivers get theirs from the Drivers page.' : 'لا حسابات سائقين بعد. تُنشأ من صفحة السائقين.')
    : (en ? 'No users yet. Use Add user.' : 'لا مستخدمين بعد. استخدم إضافة مستخدم.')}</div>;
  else body = <div className="nq-ua-table" role="table" aria-label={tabs.find(t => t[0] === view)?.[1]}>
    <div className="nq-ua-row is-head" role="row">
      <span role="columnheader">{en ? 'Name' : 'الاسم'}</span><span role="columnheader">{en ? 'Role' : 'الدور'}</span>
      <span role="columnheader">{en ? 'Status' : 'الحالة'}</span><span role="columnheader" className="nq-ua-actions-head">{en ? 'Actions' : 'الإجراءات'}</span>
    </div>
    {rows.map(u => <div key={u.id} role="row" className="nq-ua-row" onClick={() => p.onEdit(u)}>
      <span role="cell" className="nq-ua-who">
        <span className="nq-ua-avatar" aria-hidden="true">{initials(u.full_name)}</span>
        <span><button type="button" className="nq-ua-name" onClick={e => { e.stopPropagation(); p.onEdit(u); }}>{u.full_name}</button>
          <small>{hasRealEmail(u) ? u.email : (en ? 'Signs in with the phone number' : 'يدخل برقم الجوال')}</small></span>
      </span>
      <span role="cell">{u.is_root && <b className="nq-root-badge">{en ? 'Root' : 'المالك'} · </b>}<span className="nq-ua-role">{roleLabel(u.role, p.lang)}</span></span>
      <span role="cell"><span className={`nq-ua-status ${u.is_active ? 'is-active' : 'is-pending'}`}>{u.is_active ? (en ? 'Active' : 'نشط') : (en ? 'Pending / off' : 'بانتظار التفعيل / معطّل')}</span></span>
      <span role="cell" className="nq-ua-actions" onClick={e => e.stopPropagation()}>
        <RowMenu lang={p.lang} label={en ? `Actions for ${u.full_name}` : `إجراءات ${u.full_name}`} items={menu(u)}/>
      </span>
    </div>)}
  </div>;

  return <section className="panel nq-ua">
    <header className="nq-ua-head">
      <div><h3>{en ? 'Users & Access' : 'المستخدمون والصلاحيات'}</h3>
        <p>{view === 'platform' ? (en ? 'Root, Super Admins and workshop staff' : 'المالك والمديرون العامون وموظفو الورشة') : (p.companyName || (en ? 'No company chosen' : 'لم تُختر شركة'))}</p></div>
      <div className="nq-ua-head-actions">
        <button type="button" className="refresh" onClick={p.onRefresh} aria-label={en ? 'Refresh' : 'تحديث'}><RefreshCw size={16}/></button>
        <button type="button" className="primary" onClick={p.onAdd}><Plus size={16}/> {en ? 'Add user' : 'إضافة مستخدم'}</button>
      </div>
    </header>
    <div className="nq-ua-tabs" role="tablist" aria-label={en ? 'Accounts' : 'الحسابات'}>
      {tabs.map(([id, text, count]) => <button key={id} type="button" role="tab" aria-selected={view === id} className={view === id ? 'is-on' : ''} onClick={() => choose(id)}>
        {text}<span className="nq-ua-count">{id === 'platform' || p.companyId ? count : '–'}</span></button>)}
    </div>
    {!needsCompany && <div className="nq-ua-tools">
      <label className="nq-ua-search"><Search size={16} aria-hidden="true"/><input type="search" value={search} onChange={e => setSearch(e.target.value)}
        placeholder={en ? 'Search by name or e-mail' : 'ابحث بالاسم أو البريد'} aria-label={en ? 'Search users' : 'بحث المستخدمين'}/></label>
      <div className="nq-ua-chips" role="group" aria-label={en ? 'Status' : 'الحالة'}>
        {(['all', 'active', 'pending'] as StatusFilter[]).map(s => <button key={s} type="button" aria-pressed={status === s} className={status === s ? 'is-on' : ''} onClick={() => setStatus(s)}>
          {s === 'all' ? (en ? 'All' : 'الكل') : s === 'active' ? (en ? 'Active' : 'نشط') : (en ? 'Pending / off' : 'بانتظار / معطّل')}</button>)}
      </div>
      {view !== 'drivers' && roles.length > 1 && <select value={role} onChange={e => setRole(e.target.value)} aria-label={en ? 'Role' : 'الدور'}>
        <option value="all">{en ? 'All roles' : 'كل الأدوار'}</option>{roles.map(r => <option key={r} value={r}>{roleLabel(r, p.lang)}</option>)}</select>}
    </div>}
    {body}
  </section>;
}
