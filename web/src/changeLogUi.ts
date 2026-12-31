// The words of the change log page, without any import, so plain Node can test them (web/tests/change_log.test.ts).

export type Lang = 'en' | 'ar';
export type ChangeRow = {
  id: number; changed_at: string; table_name: string; row_id: string | null; action: 'INSERT' | 'UPDATE' | 'DELETE';
  company_id: number | null; company_name: string | null; actor_user_id: number | null; actor_label: string | null; db_role: string;
  changes: Record<string, unknown>;
};


// A table in the words of the dashboard. A table that is not listed is shown by its own name, with spaces.
export const TABLES: Record<string, [string, string]> = {
  companies: ['Company', 'شركة'], users: ['User account', 'حساب مستخدم'], drivers: ['Driver', 'سائق'], driver_metadata: ['Driver details', 'بيانات السائق'],
  driver_accounts: ['Driver app account', 'حساب تطبيق السائق'], vehicles: ['Vehicle', 'مركبة'], vehicle_status_events: ['Vehicle status', 'حالة المركبة'], location_shares: ['Shared location link', 'رابط مشاركة الموقع'], maintenance_schedules: ['Service reminder', 'تذكير صيانة'],
  odometer_readings: ['Odometer reading', 'قراءة العداد'], app_settings: ['Setting', 'إعداد'], company_driving_settings: ['Driving thresholds', 'حدود القيادة'],
  company_class_thresholds: ['Thresholds per vehicle class', 'حدود حسب فئة المركبة'], company_event_conditions: ['Event conditions', 'شروط الأحداث'],
  company_subscriptions: ['Subscription', 'اشتراك'], billing_config: ['Subscription settings', 'إعدادات الاشتراك'], billing_invoices: ['Invoice', 'فاتورة'],
  account_invitations: ['Invitation', 'دعوة'], announcements: ['Message', 'رسالة'], recognition_periods: ['Recognition month', 'شهر التكريم'],
  recognition_awards: ['Award', 'جائزة'], recognition_exclusions: ['Recognition exclusion', 'استثناء من التكريم'],
  driver_recognition_prefs: ['Driver award preference', 'تفضيل السائق للتكريم'], driver_privacy_requests: ['Privacy request', 'طلب خصوصية'],
  driver_service_history: ['Driver service history', 'سجل صيانة السائق'], vehicle_service_records: ['Service record', 'سجل صيانة'],
  vehicle_service_attachments: ['Service invoice file', 'ملف فاتورة الصيانة'], driver_photos: ['Driver photo', 'صورة السائق'],
  vehicle_photos: ['Vehicle photo', 'صورة المركبة'], handover_assignments: ['Vehicle handover', 'تسليم مركبة'],
  handover_inspections: ['Handover inspection', 'فحص التسليم'], handover_photos: ['Handover photo', 'صورة التسليم'],
  report_email_subscriptions: ['Scheduled report', 'تقرير مجدول'], telematics_devices: ['Tracking device', 'جهاز تتبع'],
  workshop_assistance_requests: ['Workshop request', 'طلب ورشة'],
  company_roles: ['Custom role', 'دور مخصص'],
  workshop_ticket_events: ['Workshop ticket event', 'حدث في تذكرة الورشة'],
  app_error_reports: ['App error report', 'بلاغ خطأ من التطبيق'],
  recognition_challenges: ['Driver challenge', 'تحدي السائقين'], recognition_challenge_results: ['Challenge result', 'نتيجة تحدٍّ'],
  service_programs: ['Service program', 'برنامج صيانة'], service_program_items: ['Program service', 'خدمة في برنامج'],
  vehicle_groups: ['Vehicle group', 'مجموعة مركبات'], event_rule_overrides: ['Event rule', 'قاعدة أحداث'],
  journeys: ['Journey', 'رحلة'], journey_approvals: ['Journey approval', 'اعتماد رحلة'],
  fleet_documents: ['Document', 'مستند'], document_admin_reminders: ['Document reminder e-mail', 'بريد تذكير المستندات'], in_vehicle_alerts: ['In-vehicle alerts', 'تنبيهات داخل المركبة'], truck_ban_rules: ['Truck ban time', 'وقت منع الشاحنات'], truck_ban_opt_outs: ['Truck ban turned off', 'إيقاف منع شاحنات'], truck_ban_violations: ['Truck ban entry', 'دخول وقت المنع'], truck_ban_updates: ['Truck ban update', 'تحديث منع الشاحنات'], company_class_switches: ['Class event switches', 'تفعيل أحداث الفئة'], company_sites: ['Site (removed)', 'موقع (أُزيل)'], vehicle_cleaning: ['Vehicle cleaning', 'تنظيف المركبة'], vehicle_cleaning_photos: ['Cleaning photo', 'صورة تنظيف'],
  passenger_attendance: ['Passenger boarding', 'صعود راكب'], sos_alerts: ['SOS alert', 'نداء استغاثة'],
};

const ROLES: Record<string, [string, string]> = {
  super_admin: ['Super admin', 'مشرف عام'], company_admin: ['Company admin', 'مدير الشركة'], fleet_manager: ['Fleet manager', 'مدير الأسطول'],
  representative: ['Representative', 'مندوب'], workshop_staff: ['Workshop staff', 'فريق الورشة'], driver: ['Driver', 'سائق'],
};

export function tableLabel(name: string, lang: Lang): string {
  const known = TABLES[name];
  if (known) return known[lang === 'en' ? 0 : 1];
  return name.replace(/_/g, ' ');
}

/** "odometer_km" → "odometer km": the column's own name, readable. */
export function fieldLabel(name: string): string {
  return name.replace(/_/g, ' ');
}

export function actionLabel(action: string, lang: Lang): string {
  if (action === 'INSERT') return lang === 'en' ? 'Added' : 'إضافة';
  if (action === 'DELETE') return lang === 'en' ? 'Removed' : 'حذف';
  return lang === 'en' ? 'Changed' : 'تعديل';
}

/** One stored value as text: nothing is "—", yes/no for true/false, the log's own "[hidden]" in words. */
export function valueText(value: unknown, lang: Lang): string {
  if (value === null || value === undefined || value === '') return '—';
  if (value === true) return lang === 'en' ? 'Yes' : 'نعم';
  if (value === false) return lang === 'en' ? 'No' : 'لا';
  if (value === '[hidden]') return lang === 'en' ? 'Hidden (secret or location)' : 'مخفي (سر أو موقع)';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

/** Who made the change: the account, or, when no account was signed in, the system (with the database role that ran it). */
export function whoText(row: Pick<ChangeRow, 'actor_label' | 'actor_user_id' | 'db_role'>, lang: Lang): string {
  if (row.actor_label) {
    // the log stores "name · role code"; the role is shown in words
    const at = row.actor_label.lastIndexOf(' · ');
    const role = at >= 0 ? ROLES[row.actor_label.slice(at + 3)] : undefined;
    return role ? `${row.actor_label.slice(0, at)} · ${role[lang === 'en' ? 0 : 1]}` : row.actor_label;
  }
  if (row.actor_user_id !== null && row.actor_user_id !== undefined) return (lang === 'en' ? 'Account #' : 'الحساب رقم ') + row.actor_user_id;
  return (lang === 'en' ? 'System or direct database access' : 'النظام أو وصول مباشر لقاعدة البيانات') + ` (${row.db_role})`;
}

/** The before and after of every field of a row, in the order the log holds them. */
export function fieldRows(row: Pick<ChangeRow, 'action' | 'changes'>): { field: string; before: unknown; after: unknown }[] {
  return Object.entries(row.changes || {}).map(([field, value]) => {
    if (row.action === 'UPDATE' && Array.isArray(value)) return { field, before: value[0], after: value[1] };
    return row.action === 'DELETE' ? { field, before: value, after: null } : { field, before: null, after: value };
  });
}

/** A short line for the list: the fields that changed, by name ("odometer km, make model" / "+2 more"). */
export function summary(row: Pick<ChangeRow, 'action' | 'changes'>, lang: Lang): string {
  const fields = Object.keys(row.changes || {}).filter((f) => f !== 'id');
  const shown = fields.slice(0, 3).map(fieldLabel).join(lang === 'en' ? ', ' : '، ');
  const rest = fields.length - 3;
  return rest > 0 ? `${shown} ${lang === 'en' ? `+${rest} more` : `+${rest} أخرى`}` : shown;
}
