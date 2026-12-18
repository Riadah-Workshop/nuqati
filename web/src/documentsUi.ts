// Vehicle and driver documents, and daily cleaning: what the dashboard shows, decided in one place. No imports on purpose:
// web/tests/documents.test.ts runs it with plain Node. The server's side is backend/app/fleet_documents_logic.py.

export type Lang = 'en' | 'ar';
export type DocStatus = 'missing' | 'no_date' | 'expired' | 'expiring' | 'valid';
export type DocItem = { kind: string; status: DocStatus; expires_on: string | null; days_left: number | null; has_photo: boolean; by_driver: boolean; updated_at: string | null; number?: string | null;
  // scan only (18 December 2026): may the driver scan it now, did a manager ask him to, and is it his to scan at all (not the insurance)
  can_scan?: boolean; rescan_requested?: boolean; driver_scans?: boolean };
export type DocSubject = { id: number; name: string; note: string; items: DocItem[] };

export const KIND_WORDS: Record<string, [string, string]> = {
  mvpi: ['Periodic inspection (MVPI)', 'الفحص الدوري'],
  insurance: ['Insurance', 'التأمين'],
  registration: ['Vehicle registration', 'رخصة سير المركبة (الاستمارة)'],
  licence: ['Driving licence', 'رخصة القيادة'],
  iqama: ['Iqama / ID', 'الإقامة / الهوية'],
};

export function kindText(kind: string, lang: Lang): string {
  const words = KIND_WORDS[kind];
  return words ? words[lang === 'ar' ? 1 : 0] : kind;
}

export function statusText(item: DocItem, lang: Lang): string {
  const ar = lang === 'ar';
  switch (item.status) {
    case 'missing': return ar ? 'غير مضاف' : 'Missing';
    case 'no_date': return ar ? 'بلا تاريخ انتهاء' : 'No expiry date';
    case 'expired': return ar ? `منتهٍ منذ ${Math.abs(item.days_left ?? 0)} يوم` : `Expired ${Math.abs(item.days_left ?? 0)} days ago`;
    case 'expiring': return item.days_left === 0 ? (ar ? 'ينتهي اليوم' : 'Expires today') : ar ? `ينتهي خلال ${item.days_left} يوم` : `Expires in ${item.days_left} days`;
    default: return ar ? 'ساري' : 'Valid';
  }
}

/** Who keeps the document up to date, in a few words: the insurance is the manager's; the others the driver scans in the app. */
export function scanText(item: DocItem, lang: Lang): string {
  const ar = lang === 'ar';
  if (item.driver_scans === false) return ar ? 'يضيفه المدير' : 'added by a manager';
  if (item.rescan_requested) return ar ? 'بانتظار مسح السائق مرة أخرى' : 'waiting for the driver to scan again';
  if (item.status === 'no_date' && item.has_photo) return ar ? 'مسحه السائق: حدد تاريخ الانتهاء' : 'scanned by the driver: set the expiry date';
  if (item.can_scan) return ar ? 'السائق يستطيع مسحه الآن' : 'the driver can scan it now';
  return item.by_driver ? (ar ? 'مسحه السائق' : 'scanned by the driver') : (ar ? 'أضافه المدير' : 'added by a manager');
}

/** Worst first: expired, expiring, no date, missing, valid. */
const WEIGHT: Record<DocStatus, number> = { expired: 0, expiring: 1, no_date: 2, missing: 3, valid: 4 };

export function needsAttention(item: DocItem): boolean {
  return item.status !== 'valid';
}

export function worst(subject: DocSubject): number {
  return subject.items.reduce((least, item) => Math.min(least, WEIGHT[item.status]), 4);
}

/** The subjects to show: by what was typed (name or note), optionally only those with something to do, the most urgent first. */
export function visibleSubjects(subjects: DocSubject[], search: string, attentionOnly: boolean): DocSubject[] {
  const wanted = search.trim().toLowerCase();
  return subjects
    .filter((s) => !wanted || `${s.name} ${s.note}`.toLowerCase().includes(wanted))
    .filter((s) => !attentionOnly || s.items.some(needsAttention))
    .sort((a, b) => worst(a) - worst(b) || a.name.localeCompare(b.name));
}

export function countByStatus(subjects: DocSubject[]): Record<DocStatus, number> {
  const counts: Record<DocStatus, number> = { missing: 0, no_date: 0, expired: 0, expiring: 0, valid: 0 };
  for (const subject of subjects) for (const item of subject.items) counts[item.status] += 1;
  return counts;
}

/** A file a manager chose: '' when it can be sent, otherwise why not. Pictures are made smaller before sending; a PDF goes as it is. */
export function fileProblem(type: string, size: number, lang: Lang): string {
  const ar = lang === 'ar';
  if (!['image/jpeg', 'image/png', 'application/pdf'].includes(type)) return ar ? 'اختر صورة JPEG أو PNG أو ملف PDF.' : 'Choose a JPEG or PNG picture, or a PDF.';
  if (type === 'application/pdf' && size > 950 * 1024) return ar ? 'ملف PDF يجب أن يكون أقل من 950 كيلوبايت.' : 'A PDF must be under 950 KB.';
  if (size > 25 * 1024 * 1024) return ar ? 'الملف كبير جداً.' : 'The file is too large.';
  return '';
}

/** The size a picture is drawn at before sending: the longest side at most `limit`, never enlarged. */
export function fitSize(width: number, height: number, limit: number): { width: number; height: number } {
  const scale = Math.min(1, limit / Math.max(width, height, 1));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

export function rateText(rate: number | null, lang: Lang): string {
  if (rate === null) return lang === 'ar' ? 'لم يقُد' : 'No driving';
  return `${rate}%`;
}

export function rateClass(rate: number | null): string {
  if (rate === null) return 'is-none';
  return rate >= 90 ? 'is-good' : rate >= 60 ? 'is-mid' : 'is-low';
}
