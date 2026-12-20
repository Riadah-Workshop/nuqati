// Everything the driver editor decides, in one place, so the ONE form that adds a driver and edits a driver cannot drift apart:
// what is blank or filled at the start, what counts as a change, what is refused and in which words, what is sent to the server, and
// which vehicles can be chosen. No imports on purpose: web/tests/driver_form.test.ts runs it with plain Node.
// The server's side is backend/app/features/directory.py (DriverOnboarding, POST /api/v1/drivers/onboard) and
// backend/app/features/admin_records.py (DriverEdit, PATCH /api/v1/drivers/{id}); a contract test
// (backend/test_driver_one_form_contract.py) pins that the fields and limits here are the ones there.
// The server stays the authority: this only stops a request that is certain to be refused, in words, before it is sent.

export type Lang = 'en' | 'ar';
export type FormMode = 'create' | 'edit';

/** What the editor knows about an existing driver (the list row). */
export type DriverRecord = { full_name: string; phone: string; status: string; city?: string | null };
/** GET /api/v1/drivers/details for that driver. */
export type DriverDetailsRecord = { id_number: string; site_name: string; vehicle_id: number | null; kind?: string };

/** 'driver', or 'passenger': signs in to the app and rides the buses, never has a vehicle (backend/app/rider_rules.py). */
export const KINDS = ['driver', 'passenger'] as const;
export function kindOf(details: DriverDetailsRecord | null): string {
  return details && details.kind === 'passenger' ? 'passenger' : 'driver';
}

/** What is in the form's boxes: everything is text until it is sent. */
export type DriverForm = {
  name: string;
  phone: string;
  idNumber: string;
  site: string;
  vehicle: string;
  status: string;
  password: string;
  kind: string;
  /** a city of the company's country (20 December 2026); '' = none */
  city?: string;
};

/** PATCH /api/v1/drivers/{id}: only what changed. */
export type DriverUpdateBody = {
  full_name?: string;
  phone?: string;
  status?: string;
  id_number?: string;
  site_name?: string;
  vehicle_id?: number | null;
  kind?: string;
  city?: string;
};

/** POST /api/v1/drivers/onboard: the driver, the phone login and the vehicle link in one step. */
export type DriverCreateBody = {
  company_id: number;
  full_name: string;
  phone: string;
  id_number: string;
  site_name: string;
  vehicle_id: number | null;
  initial_password: string;
  kind: string;
  city?: string;
};

export const MIN_NAME = 2;
export const MAX_NAME = 160;
export const MAX_PHONE = 40;
export const MIN_ID_NUMBER = 4; // when adding; the PATCH accepts 1
export const MAX_ID_NUMBER = 40;
export const MIN_SITE = 2; // a company's driver; an individual's driver has no site
export const MAX_SITE = 160;
// a driver's password: 8 or more with letters and numbers (backend/app/driver_password.py)
export const MIN_PASSWORD = 8;
export const MAX_PASSWORD = 128;
/** Why this password cannot be a driver's, or '' when it can. The same rule as the server's and the app's. */
export function passwordProblem(password: string, lang: 'en' | 'ar'): string {
  const fits = password.length >= MIN_PASSWORD && password.length <= MAX_PASSWORD && /\p{L}/u.test(password) && /\p{Nd}/u.test(password);
  if (fits) return '';
  return lang === 'ar' ? 'كلمة المرور 8 أحرف أو أكثر وتجمع بين الحروف والأرقام.' : 'The password needs 8 or more characters, with letters and numbers.';
}
export const STATUSES = ['active', 'inactive', 'archived'] as const;

/** The server's normal form of a phone number (backend/app/features/auth_accounts.py normalize_phone). */
export function normalizePhone(value: string): string {
  let p = Array.from(value).filter((c) => c === '+' || /\p{Nd}/u.test(c)).join('');
  if (p.startsWith('00')) p = '+' + p.slice(2);
  if (p.startsWith('05') && p.length === 10) p = '+966' + p.slice(1);
  if (p.startsWith('966') && p.length === 12) p = '+' + p;
  return p;
}

/** True for what the server accepts as a new driver's number: international, 9 to 15 digits. */
export function phoneIsInternational(value: string): boolean {
  const p = normalizePhone(value);
  if (!p.startsWith('+')) return false;
  const digits = Array.from(p.slice(1));
  return digits.length >= 9 && digits.length <= 15 && digits.every((c) => /\p{Nd}/u.test(c));
}

/** The form for an existing driver, or a blank one for a new driver (nothing filled in, status active). */
export function formFromDriver(driver: DriverRecord | null, details: DriverDetailsRecord | null): DriverForm {
  if (!driver || !details) return { name: '', phone: '', idNumber: '', site: '', vehicle: '', status: 'active', password: '', kind: 'driver' };
  return {
    name: driver.full_name,
    phone: driver.phone,
    idNumber: details.id_number,
    site: details.site_name,
    vehicle: details.vehicle_id == null ? '' : String(details.vehicle_id),
    status: driver.status,
    password: '',
    kind: kindOf(details),
    city: driver.city || '',
  };
}

/** The vehicle chosen; a passenger never has one, whatever the box still holds. */
export function parsedVehicle(form: DriverForm): number | null {
  return form.kind === 'passenger' || form.vehicle === '' ? null : Number(form.vehicle);
}

/** Whether there is anything to save: for an existing driver, a difference from the record; for a new one, anything typed or chosen. */
export function formChanged(driver: DriverRecord | null, details: DriverDetailsRecord | null, form: DriverForm, needsSite: boolean): boolean {
  if (!driver || !details) {
    return form.name.trim() !== '' || form.phone.trim() !== '' || form.idNumber.trim() !== '' || (needsSite && form.site.trim() !== '') ||
      form.vehicle !== '' || form.password !== '' || form.kind !== 'driver' || (form.city || '') !== '';
  }
  return form.name.trim() !== driver.full_name || form.phone.trim() !== driver.phone || form.status !== driver.status ||
    form.idNumber.trim() !== details.id_number || (needsSite && form.site.trim() !== details.site_name) ||
    parsedVehicle(form) !== details.vehicle_id || form.kind !== kindOf(details) || (form.city || '') !== (driver.city || '');
}

/** '' when the form can be sent, otherwise what to tell the person (the first problem only). */
export function formProblem(driver: DriverRecord | null, details: DriverDetailsRecord | null, form: DriverForm, needsSite: boolean, lang: Lang): string {
  const ar = lang === 'ar';
  const name = form.name.trim();
  const nameBad = name.length < MIN_NAME || name.length > MAX_NAME;
  if (!driver || !details) {
    if (nameBad) return ar ? 'أدخل اسماً صحيحاً (2–160 حرفاً).' : 'Enter a valid name (2–160 characters).';
    if (!phoneIsInternational(form.phone) || form.phone.trim().length > MAX_PHONE) {
      return ar ? 'أدخل رقم جوال دولياً، مثال: +9665XXXXXXXX' : 'Enter an international mobile number, e.g. +9665XXXXXXXX';
    }
    const id = form.idNumber.trim();
    if (id.length < MIN_ID_NUMBER || id.length > MAX_ID_NUMBER) {
      return ar ? 'أدخل رقم الهوية / الإقامة (4–40 حرفاً).' : 'Enter the ID / Iqama number (4–40 characters).';
    }
    if (needsSite && form.site.trim().length < MIN_SITE) return ar ? 'أدخل موقع / فرع السائق.' : 'Enter the site / branch of the driver.';
    const weak = passwordProblem(form.password, ar ? 'ar' : 'en');
    if (weak) return weak;
    return '';
  }
  const phone = form.phone.trim();
  if (nameBad || phone.length > MAX_PHONE || (phone !== driver.phone && !phone)) {
    return ar ? 'أدخل اسماً صحيحاً (2–160 حرفاً) ورقم جوال.' : 'Enter a valid name (2–160 characters) and mobile number.';
  }
  const id = form.idNumber.trim();
  const site = form.site.trim();
  const idOrSiteChanged = id !== details.id_number || (needsSite && site !== details.site_name);
  if (idOrSiteChanged) {
    if (needsSite && (!id || !site)) {
      return ar ? 'لتعديل بيانات الهوية يجب إدخال رقم الهوية والموقع معاً.' : 'ID/Iqama and site must both be filled to change identification details.';
    }
    if (!needsSite && !id) return ar ? 'أدخل رقم الهوية / الإقامة.' : 'Enter the ID / Iqama number.';
  }
  return '';
}

/** The PATCH: only the fields that differ from the record. A site is never sent for an individual's driver. */
export function updateBody(driver: DriverRecord, details: DriverDetailsRecord, form: DriverForm, needsSite: boolean): DriverUpdateBody {
  const changes: DriverUpdateBody = {};
  if (form.name.trim() !== driver.full_name) changes.full_name = form.name.trim();
  if (form.phone.trim() !== driver.phone) changes.phone = form.phone.trim();
  if (form.status !== driver.status) changes.status = form.status;
  if (form.idNumber.trim() !== details.id_number) changes.id_number = form.idNumber.trim();
  if (needsSite && form.site.trim() !== details.site_name) changes.site_name = form.site.trim();
  const vehicle = parsedVehicle(form);
  if (vehicle !== details.vehicle_id) changes.vehicle_id = vehicle;
  if (form.kind !== kindOf(details)) changes.kind = form.kind;
  if ((form.city || '') !== (driver.city || '')) changes.city = form.city || '';
  return changes;
}

/** The POST: every field, the text trimmed, no site for an individual, no vehicle as null. The password is sent as typed. */
export function createBody(companyId: number, form: DriverForm, needsSite: boolean): DriverCreateBody {
  return {
    company_id: companyId,
    full_name: form.name.trim(),
    phone: form.phone.trim(),
    id_number: form.idNumber.trim(),
    site_name: needsSite ? form.site.trim() : '',
    vehicle_id: parsedVehicle(form),
    initial_password: form.password,
    kind: form.kind,
    ...(form.city ? { city: form.city } : {}),
  };
}

export type VehicleChoice = { id: number; company_id: number; assigned_driver_id?: number | null };

/** Vehicles that can be chosen: this company's, not on another driver; for an existing driver also the one he already has. */
export function eligibleVehicles<T extends VehicleChoice>(vehicles: T[], companyId: number, driverId: number | null, currentVehicleId: number | null): T[] {
  return vehicles.filter((v) => v.company_id === companyId &&
    (!v.assigned_driver_id || (driverId !== null && v.assigned_driver_id === driverId) || (currentVehicleId !== null && v.id === currentVehicleId)));
}

/** The wording that differs between adding and editing; the rest of the page is the same words. */
export function modeText(mode: FormMode, lang: Lang) {
  const ar = lang === 'ar';
  if (mode === 'create') {
    return {
      aria: ar ? 'إضافة سائق' : 'Add driver',
      kicker: ar ? 'إدارة الأسطول · سائق جديد' : 'FLEET MANAGEMENT · NEW DRIVER',
      heading: ar ? 'إضافة سائق' : 'Add a driver',
      intro: ar ? 'إجراء واحد لإنشاء السائق وتفعيل الدخول بالهاتف وتعيين السيارة. لا يلزم بريد إلكتروني للسائق.'
        : 'One step creates the driver, the phone login and the vehicle assignment. No driver email is needed.',
      crumb: ar ? 'سائق جديد' : 'New driver',
      save: ar ? 'إنشاء سائق وتفعيل الدخول' : 'Create driver & enable login',
      saving: ar ? 'جارٍ الإنشاء…' : 'Creating…',
      discard: ar ? 'تجاهل هذا السائق الجديد؟' : 'Discard this new driver?',
      pending: ar ? 'لم يُحفظ بعد' : 'Not saved yet',
      clean: ar ? 'لم يُدخل شيء بعد' : 'Nothing entered yet',
      noVehicle: ar ? 'بدون مركبة — يختار السائق اللوحة من التطبيق' : 'No vehicle — driver selects plate in app',
    };
  }
  return {
    aria: ar ? 'تعديل السائق' : 'Edit driver',
    kicker: ar ? 'إدارة الأسطول · ملف السائق' : 'FLEET MANAGEMENT · DRIVER PROFILE',
    heading: ar ? 'تعديل السائق' : 'Edit driver',
    intro: ar ? 'تعديل بيانات السائق وحالته وتعيين المركبة في مكان واحد.' : 'Update driver profile, status and vehicle assignment together.',
    crumb: '',
    save: ar ? 'حفظ جميع التغييرات' : 'Save all changes',
    saving: ar ? 'جارٍ الحفظ…' : 'Saving…',
    discard: ar ? 'تجاهل التغييرات غير المحفوظة على السائق؟' : 'Discard unsaved driver changes?',
    pending: ar ? 'تغييرات غير محفوظة' : 'Unsaved changes',
    clean: ar ? 'البيانات محدثة' : 'All fields are up to date',
    noVehicle: ar ? 'غير معيّن — بدون مركبة' : 'Unassigned — no vehicle',
  };
}
