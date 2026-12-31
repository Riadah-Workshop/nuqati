// Custom roles: what the dashboard shows and hides, decided in one place. No imports on purpose: web/tests/access.test.ts runs it
// with plain Node. The server decides what is allowed (backend/app/access_control.py); this only keeps the screen in step with it.

export type Lang = 'en' | 'ar';
export type Level = 'none' | 'view' | 'manage';
export type Permissions = Record<string, Level>;
export type Role = { id: number; name: string; permissions: Permissions; holders: number };

/** The pages a role speaks about, in menu order (the same list as the server's PAGES). */
export const ROLE_PAGES: [string, string, string][] = [
  ['overview', 'Overview', 'نظرة عامة'], ['vehicles', 'Vehicles', 'المركبات'], ['drivers', 'Drivers', 'السائقون'],
  ['passengers', 'Passengers', 'الركاب'], ['handover', 'Vehicle Handover', 'استلام وتسليم المركبات'], ['assignment-board', 'Assignment Board', 'لوحة ربط السائقين'],
  ['messages', 'Messages', 'الرسائل'], ['recognition', 'Driver Recognition', 'تكريم السائقين'],
  ['live-tracking', 'Live Tracking', 'التتبع المباشر'], ['live-video', 'Live Video', 'البث المباشر'], ['video-gallery', 'Video Gallery', 'معرض الفيديو'], ['historical-tracking', 'Historical Tracking', 'التتبع التاريخي'],
  ['passenger-trips', 'Passenger Trips', 'رحلات الراكب'], ['attendance', 'Attendance Sheet', 'كشف الحضور'], ['sos-alerts', 'SOS Alerts', 'نداءات الاستغاثة'],
  ['assistance', 'Workshop Requests', 'طلبات الورشة'], ['maintenance', 'Maintenance Alerts', 'تنبيهات الصيانة'], ['mobile-diagnostics', 'App Diagnostics', 'تشخيص التطبيق'],
  ['safety', 'Geofence Location', 'مواقع المناطق الجغرافية'], ['driving-hours', 'Driving Hours', 'ساعات القيادة'], ['journeys', 'Journeys', 'إدارة الرحلات'], ['road-speed', 'Road Speed', 'سرعة الطرق'], ['configuration', 'Configuration', 'الإعدادات'], ['privacy-audit', 'Privacy Audit', 'سجل وضع الخصوصية'],
  ['reports', 'Fleet Reports', 'تقارير الأسطول'], ['users', 'Users and roles', 'المستخدمون والأدوار'], ['change-log', 'Change Log', 'سجل التغييرات'],
];

export function levelText(level: Level, lang: Lang): string {
  if (level === 'manage') return lang === 'ar' ? 'إدارة' : 'Manage';
  if (level === 'view') return lang === 'ar' ? 'عرض' : 'View';
  return lang === 'ar' ? 'لا شيء' : 'None';
}

/** May this person see (or, with 'manage', change) a page? Someone without a custom role is not limited here; a page a role does
 *  not speak about (the account's own page, for example) is not limited either. */
export function can(permissions: Permissions | null | undefined, page: string, level: 'view' | 'manage' = 'view'): boolean {
  if (!permissions || !(page in permissions)) return true;
  return level === 'manage' ? permissions[page] === 'manage' : permissions[page] !== 'none';
}

/** A page he may open but not change. */
export function viewOnly(permissions: Permissions | null | undefined, page: string): boolean {
  return Boolean(permissions) && page in (permissions as Permissions) && (permissions as Permissions)[page] === 'view';
}

export function blankPermissions(): Permissions {
  return Object.fromEntries(ROLE_PAGES.map(([page]) => [page, 'none'])) as Permissions;
}

/** "5 pages: 3 manage, 2 view", for the list of roles. */
export function summary(permissions: Permissions, lang: Lang): string {
  const manage = ROLE_PAGES.filter(([page]) => permissions[page] === 'manage').length;
  const view = ROLE_PAGES.filter(([page]) => permissions[page] === 'view').length;
  if (lang === 'ar') return `${manage + view} صفحة: ${manage} إدارة، ${view} عرض`;
  return `${manage + view} pages: ${manage} manage, ${view} view`;
}

/** What is wrong with a role before it is sent; '' when it can be saved. */
export function roleProblem(name: string, permissions: Permissions, lang: Lang): string {
  if (!name.trim()) return lang === 'ar' ? 'اكتب اسم الدور.' : 'Give the role a name.';
  if (!ROLE_PAGES.some(([page]) => permissions[page] && permissions[page] !== 'none')) return lang === 'ar' ? 'اختر صفحة واحدة على الأقل.' : 'Give the role at least one page.';
  return '';
}

/** What is wrong with a new user before it is sent; '' when it can be saved. */
export function userProblem(name: string, email: string, password: string, lang: Lang): string {
  const ar = lang === 'ar';
  if (name.trim().length < 2) return ar ? 'اكتب الاسم الكامل.' : 'Write the full name.';
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) return ar ? 'اكتب بريداً إلكترونياً صحيحاً.' : 'Write a valid e-mail address.';
  if (password.length < 12) return ar ? 'كلمة المرور 12 حرفاً على الأقل.' : 'The password needs at least 12 characters.';
  return '';
}
