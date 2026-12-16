// Users & Access (December 2026 redesign): the rules behind the page, kept apart so they can be tested.
// Drivers are listed apart from the company's own users; inviting or reminding is a row action, not a form.
export type Lang = 'en' | 'ar';
export type UserRow = { id: number; email: string; full_name: string; role: string; company_id: number | null; is_active: boolean; is_root?: boolean };
export type View = 'company' | 'drivers' | 'platform';
export type StatusFilter = 'all' | 'active' | 'pending';

const ROLE: Record<string, [string, string]> = {
  super_admin: ['Super Admin', 'المدير العام'], company_admin: ['Company Admin', 'مدير الشركة'], fleet_manager: ['Fleet Manager', 'مدير الأسطول'],
  driver: ['Driver', 'سائق'], representative: ['Representative', 'ممثل'], workshop_staff: ['Workshop staff', 'موظف الورشة'],
};

export function roleLabel(role: string, lang: Lang): string { return ROLE[role]?.[lang === 'en' ? 0 : 1] ?? role; }

/** Drivers sign in with a phone number; their account e-mail is a placeholder nobody reads. */
export const hasRealEmail = (u: UserRow) => !u.email.endsWith('@login.nuqati.invalid');

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? '') + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase() || '?';
}

/** The rows of a view: the chosen company's users (drivers apart), its drivers, or the platform's own administrators. */
export function rowsFor(users: UserRow[], view: View, companyId: string, search: string, status: StatusFilter, role: string): UserRow[] {
  const q = search.trim().toLowerCase();
  return users
    .filter(u => view === 'platform' ? u.company_id == null : String(u.company_id) === companyId && (view === 'drivers') === (u.role === 'driver'))
    .filter(u => status === 'all' || (status === 'active') === u.is_active)
    .filter(u => !role || role === 'all' || u.role === role)
    .filter(u => !q || u.full_name.toLowerCase().includes(q) || u.email.toLowerCase().includes(q))
    .sort((a, b) => Number(b.is_active === false) - Number(a.is_active === false) || a.full_name.localeCompare(b.full_name));
}

export function counts(users: UserRow[], companyId: string): { company: number; drivers: number; platform: number } {
  const mine = users.filter(u => String(u.company_id) === companyId);
  return { company: mine.filter(u => u.role !== 'driver').length, drivers: mine.filter(u => u.role === 'driver').length, platform: users.filter(u => u.company_id == null).length };
}

/** The e-mail a row can be sent from its menu: an invitation while the account waits, a sign-in reminder once it is active. */
export function mailAction(u: UserRow, lang: Lang): string | null {
  if (u.role === 'driver' || !hasRealEmail(u)) return null;
  if (!u.is_active) return lang === 'en' ? 'Send invitation' : 'إرسال دعوة';
  return lang === 'en' ? 'Send sign-in reminder' : 'إرسال تذكير بالدخول';
}
