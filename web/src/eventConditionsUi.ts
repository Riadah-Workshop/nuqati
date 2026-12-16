// Events on or off, with each event's GPS conditions on the same row (December 2026, the owner: "make the GPS conditions more
// organised and link them with Events on or off (company default) as a drop list"). No React here: tested in tests/eventConditions.test.ts.
export type Lang = 'en' | 'ar';
export type Condition = { event_type: string; max_gps_age_seconds: number | string | null; max_hdop: number | string | null; min_satellites: number | string | null;
  max_accuracy_m: number | string | null; gps_age_operator?: string; hdop_operator?: string; satellites_operator?: string; accuracy_operator?: string };

const NAMES: Record<string, [string, string]> = {
  speeding: ['Speeding', 'تجاوز السرعة'], excessive_speeding: ['Aggressive speeding', 'تجاوز السرعة الشديد'],
  harsh_acceleration: ['Harsh acceleration', 'التسارع العنيف'], excessive_harsh_acceleration: ['Aggressive acceleration', 'التسارع الشديد جداً'],
  harsh_braking: ['Harsh braking', 'الفرملة العنيفة'], excessive_harsh_braking: ['Aggressive braking', 'الفرملة الشديدة جداً'],
  harsh_cornering: ['Harsh cornering', 'الانعطاف الحاد'], geofence_entry: ['Geofence entry', 'دخول المنطقة'],
  geofence_exit: ['Geofence exit', 'الخروج من المنطقة'], geofence_restricted: ['Restricted geofence', 'منطقة محظورة'],
};
export const eventName = (kind: string, lang: Lang) => NAMES[kind]?.[lang === 'en' ? 0 : 1] ?? kind;

const blank = (v: unknown) => v === null || v === undefined || v === '';

/** The conditions in one short line: "age < 5 s · accuracy < 25 m · HDOP < 3 · satellites > 4"; a blank check is left out. */
export function conditionSummary(c: Condition | undefined, enforced: boolean, lang: Lang): string {
  const en = lang === 'en';
  if (!enforced) return en ? 'Not checked (GPS conditions off)' : 'غير مفحوصة (شروط GPS متوقفة)';
  if (!c) return en ? 'Default' : 'افتراضي';
  const parts = [
    !blank(c.max_gps_age_seconds) && `${en ? 'age' : 'العمر'} ${c.gps_age_operator || '<'} ${c.max_gps_age_seconds} ${en ? 's' : 'ث'}`,
    !blank(c.max_accuracy_m) && `${en ? 'accuracy' : 'الدقة'} ${c.accuracy_operator || '<'} ${c.max_accuracy_m} ${en ? 'm' : 'م'}`,
    !blank(c.max_hdop) && `HDOP ${c.hdop_operator || '<'} ${c.max_hdop}`,
    !blank(c.min_satellites) && `${en ? 'satellites' : 'الأقمار'} ${c.satellites_operator || '>'} ${c.min_satellites}`,
  ].filter(Boolean);
  return parts.length ? parts.join(' · ') : (en ? 'No checks' : 'لا شروط');
}
