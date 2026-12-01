// Everything the user editor decides, in one place, so the ONE form that adds a user (and sends the invitation) and edits a user cannot
// drift apart: what is blank or filled at the start, what counts as a change, what is refused and in which words, and what is sent.
// No imports on purpose: web/tests/user_form.test.ts runs it with plain Node.
// The server's side is backend/app/features/invitations.py (InvitationIn, POST /api/v1/invitations) and
// backend/app/features/admin_records.py (UserEdit, PATCH /api/v1/users/{id}); a contract test (backend/test_user_one_form_contract.py)
// pins that the fields and limits here are the ones there. The server stays the authority: this only stops a request that is certain
// to be refused, in words, before it is sent.

export type Lang = 'en' | 'ar';
export type FormMode = 'create' | 'edit';

/** What the editor knows about an existing user. */
export type UserRecord = { full_name: string; role: string; company_id: number | null; is_active: boolean };

/** What is in the form's boxes: everything is text until it is sent. */
export type UserForm = { name: string; email: string; role: string; companyId: string; active: boolean };

/** PATCH /api/v1/users/{id}: only what changed. */
export type UserUpdateBody = { full_name?: string; role?: string; company_id?: number | null; is_active?: boolean };

/** POST /api/v1/invitations: the account is created waiting (inactive) and the invitation e-mail is sent. */
export type UserCreateBody = { email: string; full_name: string; role: string; company_id: number };

export const MIN_NAME = 2;
export const MAX_NAME = 160;
export const MAX_EMAIL = 255;
/** Every role the editor can give an existing user. */
export const ROLES = ['super_admin', 'company_admin', 'fleet_manager', 'representative', 'driver', 'workshop_staff'] as const;
/** The roles the add form offers: the ones the invitation can carry for a company. */
export const CREATE_ROLES = ['company_admin', 'fleet_manager'] as const;
export const DEFAULT_CREATE_ROLE = 'company_admin';

export const ROLE_NAMES: Record<string, [string, string]> = {
  super_admin: ['Super Admin', 'المدير العام'],
  company_admin: ['Company Admin', 'مدير الشركة'],
  fleet_manager: ['Fleet Manager', 'مدير الأسطول'],
  representative: ['Representative', 'ممثل'],
  driver: ['Driver', 'سائق'],
  workshop_staff: ['Workshop Staff', 'موظف الورشة'],
};

export function roleName(role: string, lang: Lang): string {
  return ROLE_NAMES[role]?.[lang === 'ar' ? 1 : 0] || role;
}

/** The form for an existing user, or a blank one for a new user (company admin, the company the top bar has selected). */
export function formFromUser(user: UserRecord | null, newUserCompanyId: number | null = null): UserForm {
  if (!user) return { name: '', email: '', role: DEFAULT_CREATE_ROLE, companyId: newUserCompanyId === null ? '' : String(newUserCompanyId), active: true };
  return { name: user.full_name, email: '', role: user.role, companyId: user.company_id === null ? '' : String(user.company_id), active: user.is_active };
}

/** Every role except a platform administrator belongs to a company. */
export function companyRequired(role: string): boolean {
  return role !== 'super_admin';
}

/** The company the form would send: none for a platform administrator. */
export function nextCompany(form: UserForm): number | null {
  return companyRequired(form.role) ? (form.companyId ? Number(form.companyId) : null) : null;
}

export function emailLooksValid(value: string): boolean {
  const email = value.trim();
  return email.length <= MAX_EMAIL && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

/** Whether there is anything to save: for an existing user, a difference from the record; for a new one, anything typed or chosen. */
export function formChanged(user: UserRecord | null, form: UserForm): boolean {
  if (!user) return form.name.trim() !== '' || form.email.trim() !== '' || form.role !== DEFAULT_CREATE_ROLE;
  return form.name.trim() !== user.full_name || form.role !== user.role || nextCompany(form) !== user.company_id || form.active !== user.is_active;
}

/** '' when the form can be sent, otherwise what to tell the person (the first problem only). */
export function formProblem(user: UserRecord | null, form: UserForm, companyIds: number[], isSelf: boolean, lang: Lang): string {
  const ar = lang === 'ar';
  const name = form.name.trim();
  if (name.length < MIN_NAME || name.length > MAX_NAME) {
    return ar ? 'يجب أن يتكون الاسم الكامل من 2 إلى 160 حرفاً.' : 'Full name must contain 2–160 characters.';
  }
  if (!user) {
    if (!emailLooksValid(form.email)) return ar ? 'أدخل بريداً إلكترونياً صحيحاً.' : 'Enter a valid email address.';
    if (!(CREATE_ROLES as readonly string[]).includes(form.role)) return ar ? 'اختر دوراً صحيحاً.' : 'Choose a valid role.';
    const company = nextCompany(form);
    if (company === null || !companyIds.includes(company)) {
      return ar ? 'اختر الشركة من الشريط العلوي أولاً.' : 'Select a company in the top bar first.';
    }
    return '';
  }
  const company = nextCompany(form);
  if (companyRequired(form.role) && (!form.companyId || company === null || !companyIds.includes(company))) {
    return ar ? 'اختر شركة صحيحة لهذا الدور.' : 'Select a valid company for this role.';
  }
  if (isSelf && (form.role !== 'super_admin' || !form.active)) {
    return ar ? 'لا يمكنك إزالة صلاحية المدير العام من حسابك.' : 'You cannot remove your own Super Admin access.';
  }
  return '';
}

/** The PATCH: only the fields that differ from the record. */
export function updateBody(user: UserRecord, form: UserForm): UserUpdateBody {
  const changes: UserUpdateBody = {};
  if (form.name.trim() !== user.full_name) changes.full_name = form.name.trim();
  if (form.role !== user.role) changes.role = form.role;
  if (nextCompany(form) !== user.company_id) changes.company_id = nextCompany(form);
  if (form.active !== user.is_active) changes.is_active = form.active;
  return changes;
}

/** The POST: the text trimmed, the company the top bar has selected. The server lower-cases the e-mail. */
export function createBody(form: UserForm): UserCreateBody {
  return { email: form.email.trim(), full_name: form.name.trim(), role: form.role, company_id: Number(form.companyId) };
}

/** The wording that differs between adding and editing; the rest of the page is the same words. */
export function modeText(mode: FormMode, lang: Lang) {
  const ar = lang === 'ar';
  if (mode === 'create') {
    return {
      aria: ar ? 'إضافة مستخدم' : 'Add user',
      kicker: ar ? 'الإدارة · مستخدم جديد' : 'ADMINISTRATION · NEW USER',
      heading: ar ? 'إضافة مستخدم' : 'Add a user',
      intro: ar ? 'يُنشأ الحساب وتُرسل دعوة تفعيل بالبريد الإلكتروني تلقائياً. يضع المستخدم كلمة المرور بنفسه عند التفعيل.'
        : 'The account is created and an activation invitation is e-mailed automatically. The user sets the password when activating.',
      crumb: ar ? 'مستخدم جديد' : 'New user',
      save: ar ? 'إنشاء مستخدم وإرسال الدعوة' : 'Create user + Send invitation',
      saving: ar ? 'جارٍ الإنشاء…' : 'Creating…',
      discard: ar ? 'تجاهل هذا المستخدم الجديد؟' : 'Discard this new user?',
      pending: ar ? 'لم يُحفظ بعد' : 'Not saved yet',
      clean: ar ? 'لم يُدخل شيء بعد' : 'Nothing entered yet',
    };
  }
  return {
    aria: ar ? 'تعديل المستخدم والصلاحيات' : 'Edit user and access',
    kicker: ar ? 'الإدارة · صلاحيات المستخدم' : 'ADMINISTRATION · USER ACCESS',
    heading: ar ? 'تعديل المستخدم' : 'Edit user',
    intro: ar ? 'تعديل الاسم والدور والشركة وحالة الحساب في صفحة واحدة.' : 'Update profile, role, company and access status in one place.',
    crumb: '',
    save: ar ? 'حفظ جميع التغييرات' : 'Save all changes',
    saving: ar ? 'جارٍ الحفظ…' : 'Saving…',
    discard: ar ? 'هل تريد تجاهل تغييرات المستخدم غير المحفوظة؟' : 'Discard unsaved user changes?',
    pending: ar ? 'تغييرات غير محفوظة' : 'Unsaved changes',
    clean: ar ? 'البيانات محدثة' : 'All fields are up to date',
  };
}
