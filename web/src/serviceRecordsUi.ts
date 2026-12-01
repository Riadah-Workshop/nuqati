// Pure helpers for the "Invoices and warranty" section of Maintenance (src/ServiceRecords.tsx). No imports on purpose:
// web/tests/ui_logic.test.ts runs this file with plain Node, so the rules a manager meets in the form (and that the server
// repeats) are tested in CI. The server is always the judge; these only stop an obvious mistake before the request is sent.

export type Lang = 'en' | 'ar';

/** Battery and tyres first: they are the two the driver can add himself. */
export const KINDS = ['BATTERY', 'TYRES', 'ENGINE_OIL', 'SPARK_PLUGS', 'TRANSMISSION_OIL'] as const;
export type Kind = (typeof KINDS)[number];

const KIND_TEXT: Record<Kind, { en: string; ar: string }> = {
  BATTERY: { en: 'Battery', ar: 'البطارية' },
  TYRES: { en: 'Tyres', ar: 'الإطارات' },
  ENGINE_OIL: { en: 'Engine oil', ar: 'زيت المحرك' },
  SPARK_PLUGS: { en: 'Spark plugs', ar: 'البواجي' },
  TRANSMISSION_OIL: { en: 'Gear oil', ar: 'زيت القير' },
};

export function kindText(kind: string, lang: Lang): string {
  const found = KIND_TEXT[kind as Kind];
  return found ? found[lang] : kind;
}

export const CATEGORIES = ['invoice', 'warranty', 'other'] as const;
export type Category = (typeof CATEGORIES)[number];
const CATEGORY_TEXT: Record<Category, { en: string; ar: string }> = {
  invoice: { en: 'Invoice', ar: 'فاتورة' },
  warranty: { en: 'Warranty card', ar: 'بطاقة الضمان' },
  other: { en: 'Other', ar: 'أخرى' },
};
export function categoryText(category: string, lang: Lang): string {
  const found = CATEGORY_TEXT[category as Category];
  return found ? found[lang] : category;
}

const WARRANTY_TEXT: Record<string, { en: string; ar: string }> = {
  none: { en: 'No warranty', ar: 'بلا ضمان' },
  active: { en: 'Active', ar: 'ساري' },
  expiring: { en: 'Ends within 30 days', ar: 'ينتهي خلال ٣٠ يومًا' },
  expired: { en: 'Expired', ar: 'منتهٍ' },
};
export function warrantyText(status: string, lang: Lang): string {
  const found = WARRANTY_TEXT[status];
  return found ? found[lang] : status;
}

// ---- files ---------------------------------------------------------------------------------------------------------------

export const MAX_FILE_BYTES = 950_000; // the server's limit for one stored file
export const MAX_FILES_PER_REQUEST = 3;
export const MAX_FILES_PER_RECORD = 6;
/** A phone photo is often 3 to 8 MB. It is shrunk in the browser, so the photo that is accepted can be bigger than what is sent. */
export const MAX_PHOTO_INPUT_BYTES = 30_000_000;
export const ACCEPT = 'image/jpeg,image/png,application/pdf';

export type FileInfo = { name: string; type: string; size: number };

export function isImage(type: string): boolean {
  return type === 'image/jpeg' || type === 'image/png';
}

export function formatSize(bytes: number): string {
  if (bytes < 1000) return `${bytes} B`;
  if (bytes < 1_000_000) return `${Math.round(bytes / 1000)} KB`;
  return `${(bytes / 1_000_000).toFixed(1)} MB`;
}

/** '' when the file can be sent, otherwise why not. A photo is shrunk, a PDF cannot be, so a big PDF is refused here. */
export function fileProblem(file: FileInfo, lang: Lang): string {
  const ar = lang === 'ar';
  if (!(isImage(file.type) || file.type === 'application/pdf')) {
    return ar ? `«${file.name}»: النوع غير مقبول. ارفع صورة JPEG أو PNG أو ملف PDF.` : `"${file.name}": this type is not accepted. Use a JPEG or PNG photo, or a PDF.`;
  }
  if (file.size <= 0) return ar ? `«${file.name}»: الملف فارغ.` : `"${file.name}": the file is empty.`;
  if (file.type === 'application/pdf' && file.size > MAX_FILE_BYTES) {
    return ar ? `«${file.name}»: ملف PDF أكبر من ${formatSize(MAX_FILE_BYTES)}. صوّر الصفحات بدلًا منه أو صغّر الملف.`
      : `"${file.name}": the PDF is larger than ${formatSize(MAX_FILE_BYTES)}. Photograph the pages instead, or make the file smaller.`;
  }
  if (isImage(file.type) && file.size > MAX_PHOTO_INPUT_BYTES) {
    return ar ? `«${file.name}»: الصورة كبيرة جدًا.` : `"${file.name}": the photo is too large.`;
  }
  return '';
}

/** Problems with a batch of files for one record: how many it already has, how many it adds, then each file. First problem only. */
export function filesProblem(files: FileInfo[], alreadyThere: number, lang: Lang): string {
  const ar = lang === 'ar';
  if (files.length === 0) return ar ? 'اختر ملفًا واحدًا على الأقل.' : 'Choose at least one file.';
  if (files.length > MAX_FILES_PER_REQUEST) {
    return ar ? `يمكن رفع ${MAX_FILES_PER_REQUEST} ملفات في المرة الواحدة.` : `Up to ${MAX_FILES_PER_REQUEST} files at a time.`;
  }
  if (alreadyThere + files.length > MAX_FILES_PER_RECORD) {
    return ar ? `السجل يحتوي ${alreadyThere} ملفات، والحد الأقصى ${MAX_FILES_PER_RECORD}.` : `This record has ${alreadyThere} file(s); the limit is ${MAX_FILES_PER_RECORD}.`;
  }
  for (const file of files) {
    const problem = fileProblem(file, lang);
    if (problem) return problem;
  }
  return '';
}

/**
 * The size to try for a photo that is too big, step by step: the long side is capped, then every failed step makes the photo
 * smaller and the JPEG lighter. Deterministic so it can be tested; the browser code only draws it and measures the result.
 */
export function shrinkPlan(width: number, height: number, attempt: number): { width: number; height: number; quality: number } {
  const longSide = Math.max(width, height, 1);
  const cap = [2000, 1700, 1400, 1150, 950, 760, 600][Math.min(Math.max(attempt, 0), 6)];
  const scale = Math.min(1, cap / longSide);
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
    quality: [0.82, 0.76, 0.7, 0.64, 0.58, 0.5, 0.42][Math.min(Math.max(attempt, 0), 6)],
  };
}
export const SHRINK_ATTEMPTS = 7;

// ---- dates and the form --------------------------------------------------------------------------------------------------

const DAY = /^(\d{4})-(\d{2})-(\d{2})$/;

/** Whole days since 1970-01-01 for 'YYYY-MM-DD', or null when it is not a real calendar day. */
export function dayNumber(value: string): number | null {
  const m = DAY.exec(value);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const ms = Date.UTC(y, mo - 1, d);
  const back = new Date(ms);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== mo - 1 || back.getUTCDate() !== d) return null;
  return Math.round(ms / 86_400_000);
}

/** Today as 'YYYY-MM-DD' in the browser's own calendar (what the manager reads on his screen). */
export function isoToday(now: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

export type Draft = {
  vehicleId: string; kind: string; odometer: string; servicedOn: string;
  warrantyMonths: string; warrantyUntil: string; detail: string; driverId: string;
};

export const DETAIL_MAX = 240;
export const REASON_MAX = 300;
export const WARRANTY_MAX_MONTHS = 120;
export const OLDEST_YEARS = 15;
export const MAX_ODOMETER_KM = 3_000_000;

export function blankDraft(vehicleId: string, today: string): Draft {
  return { vehicleId, kind: 'BATTERY', odometer: '', servicedOn: today, warrantyMonths: '', warrantyUntil: '', detail: '', driverId: '' };
}

/**
 * '' when the draft can be sent, otherwise the first thing to fix. `currentKm` is the vehicle's recorded odometer: a manager
 * records a PAST service, so the reading may be lower, never higher (the server refuses it too).
 */
export function recordProblem(draft: Draft, currentKm: number | null, today: string, lang: Lang): string {
  const ar = lang === 'ar';
  if (!draft.vehicleId) return ar ? 'اختر السيارة.' : 'Choose the vehicle.';
  if (!(KINDS as readonly string[]).includes(draft.kind)) return ar ? 'اختر نوع الخدمة.' : 'Choose the service.';
  const km = draft.odometer.trim() === '' ? NaN : Number(draft.odometer);
  if (!Number.isFinite(km) || km < 0 || km > MAX_ODOMETER_KM) return ar ? 'اكتب قراءة العداد وقت الخدمة (بالكيلومتر).' : 'Enter the odometer at the service (km).';
  if (currentKm != null && km > currentKm) {
    return ar ? `القراءة أعلى من عداد السيارة المسجل (${Math.round(currentKm).toLocaleString('en-US')} كم). صحّح عداد السيارة أولًا.`
      : `That is higher than the vehicle's recorded odometer (${Math.round(currentKm).toLocaleString('en-US')} km). Correct the vehicle odometer first.`;
  }
  const on = dayNumber(draft.servicedOn);
  const todayNumber = dayNumber(today);
  if (on == null || todayNumber == null) return ar ? 'اكتب تاريخ الخدمة.' : 'Enter the service date.';
  if (on > todayNumber + 1) return ar ? 'تاريخ الخدمة لا يمكن أن يكون في المستقبل.' : 'The service date cannot be in the future.';
  if (on < todayNumber - 365.25 * OLDEST_YEARS) return ar ? `تاريخ الخدمة أقدم من ${OLDEST_YEARS} سنة.` : `The service date is more than ${OLDEST_YEARS} years ago.`;
  if (draft.warrantyMonths.trim() !== '') {
    const months = Number(draft.warrantyMonths);
    if (!Number.isInteger(months) || months < 0 || months > WARRANTY_MAX_MONTHS) {
      return ar ? `مدة الضمان بين 0 و${WARRANTY_MAX_MONTHS} شهرًا.` : `The warranty is between 0 and ${WARRANTY_MAX_MONTHS} months.`;
    }
  }
  if (draft.warrantyUntil.trim() !== '') {
    const until = dayNumber(draft.warrantyUntil);
    if (until == null) return ar ? 'تاريخ نهاية الضمان غير صحيح.' : 'The warranty end date is not valid.';
    if (until < on) return ar ? 'لا يمكن أن ينتهي الضمان قبل تاريخ الخدمة.' : 'The warranty cannot end before the service date.';
    if (until > on + 365.25 * (WARRANTY_MAX_MONTHS / 12)) return ar ? `الضمان لا يزيد على ${WARRANTY_MAX_MONTHS} شهرًا.` : `The warranty cannot be longer than ${WARRANTY_MAX_MONTHS} months.`;
  }
  if (draft.detail.trim().length > DETAIL_MAX) return ar ? `الملاحظة أطول من ${DETAIL_MAX} حرفًا.` : `The note is longer than ${DETAIL_MAX} characters.`;
  return '';
}

export type Attachment = { category: string; mime_type: string; data_base64: string };

/** The body of POST /api/v1/service-records. Empty optional fields are left out, like the server expects. */
export function recordPayload(draft: Draft, attachments: Attachment[]): Record<string, unknown> {
  const body: Record<string, unknown> = {
    vehicle_id: Number(draft.vehicleId), kind: draft.kind, odometer_km: Number(draft.odometer), serviced_on: draft.servicedOn,
    detail: draft.detail.trim(), attachments,
  };
  if (draft.warrantyMonths.trim() !== '') body.warranty_months = Number(draft.warrantyMonths);
  if (draft.warrantyUntil.trim() !== '') body.warranty_until = draft.warrantyUntil;
  if (draft.driverId) body.driver_id = Number(draft.driverId);
  return body;
}

export function voidProblem(reason: string, lang: Lang): string {
  const text = reason.trim();
  if (!text) return lang === 'ar' ? 'اكتب سبب الإلغاء.' : 'Write the reason.';
  if (text.length > REASON_MAX) return lang === 'ar' ? `السبب أطول من ${REASON_MAX} حرفًا.` : `The reason is longer than ${REASON_MAX} characters.`;
  return '';
}

// ---- the list ------------------------------------------------------------------------------------------------------------

export type RecordItem = {
  id: number; vehicle_id: number; kind: string; odometer_km: number; serviced_on: string; warranty_months: number | null;
  warranty_until: string | null; warranty_status: string; detail: string; files: number; invoices: number; needs_invoice: boolean;
  recorded_by_role: string; created_at: string; voided: boolean; driver_id?: number | null; driver_name?: string | null;
  void_reason?: string | null; voided_at?: string | null;
};

export type Summary = { total: number; needInvoice: number; expiring: number; expired: number; voided: number };

/** Counts for the chips above the table. A voided record counts only as voided. */
export function summarize(items: RecordItem[]): Summary {
  const out: Summary = { total: 0, needInvoice: 0, expiring: 0, expired: 0, voided: 0 };
  for (const item of items) {
    if (item.voided) { out.voided += 1; continue; }
    out.total += 1;
    if (item.needs_invoice) out.needInvoice += 1;
    if (item.warranty_status === 'expiring') out.expiring += 1;
    if (item.warranty_status === 'expired') out.expired += 1;
  }
  return out;
}

export type Filter = { kind: string; onlyNeedInvoice: boolean; showVoided: boolean };

export function filterRecords(items: RecordItem[], filter: Filter): RecordItem[] {
  return items.filter((item) => {
    if (item.voided && !filter.showVoided) return false;
    if (filter.kind && item.kind !== filter.kind) return false;
    if (filter.onlyNeedInvoice && !item.needs_invoice) return false;
    return true;
  });
}

/** Who recorded it, for the table. The driver's name is only known to managers. */
export function recordedByText(item: RecordItem, lang: Lang): string {
  const ar = lang === 'ar';
  if (item.recorded_by_role === 'driver') return item.driver_name ? `${ar ? 'السائق' : 'Driver'}: ${item.driver_name}` : ar ? 'السائق' : 'Driver';
  return item.driver_name ? `${ar ? 'المدير' : 'Manager'} · ${item.driver_name}` : ar ? 'المدير' : 'Manager';
}
