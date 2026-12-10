// The wallet card on the Workshop Requests page: what a company shows on its drivers' cards, and the list of scans of the card's
// QR code. The server's side is backend/app/features/wallet_card_scan.py. No imports: web/tests run this with plain Node.
type Lang = 'en' | 'ar';

export const CARD_PARTS = ['score', 'vehicle', 'service', 'awards', 'qr'] as const;
export type CardPart = typeof CARD_PARTS[number];
export type CardShow = Record<CardPart, boolean>;

const NAMES: Record<CardPart, [string, string, string, string]> = {
  score: ['Score', 'الدرجة', 'The driver\'s score and its period, at the top of the card.', 'درجة السائق وفترتها أعلى البطاقة.'],
  vehicle: ['Vehicle', 'المركبة', 'The plate, the model and the year of the vehicle he drives.', 'اللوحة والطراز وسنة المركبة التي يقودها.'],
  service: ['Service reminders', 'تذكيرات الصيانة', 'The next service on the front, and the list of reminders on the back.', 'الصيانة القادمة في الوجه وقائمة التذكيرات في الخلف.'],
  awards: ['Awards', 'الجوائز', 'How many awards he has, and their names on the back.', 'عدد جوائزه وأسماؤها في الخلف.'],
  qr: ['QR code for the workshop', 'رمز QR للورشة', 'Scanning it records the visit and opens WhatsApp to the workshop with the vehicle\'s details.', 'مسحه يسجّل الزيارة ويفتح واتساب للورشة ببيانات المركبة.'],
};

export function partName(part: CardPart, lang: Lang): string { return NAMES[part][lang === 'en' ? 0 : 1]; }
export function partHelp(part: CardPart, lang: Lang): string { return NAMES[part][lang === 'en' ? 2 : 3]; }

/** Everything is shown unless the server says a real `false`. */
export function readShow(value: unknown): CardShow {
  const v = (value && typeof value === 'object' ? value : {}) as Record<string, unknown>;
  return Object.fromEntries(CARD_PARTS.map(part => [part, v[part] !== false])) as CardShow;
}
export function withPart(show: CardShow, part: CardPart, on: boolean): CardShow { return { ...show, [part]: on }; }
export function sameShow(a: CardShow, b: CardShow): boolean { return CARD_PARTS.every(part => a[part] === b[part]); }
export function showBody(show: CardShow): { show: CardShow } { return { show: readShow(show) }; }
export function canChoose(role: string): boolean { return role === 'super_admin' || role === 'company_admin'; }

export function showSummary(show: CardShow, lang: Lang): string {
  const hidden = CARD_PARTS.filter(part => !show[part]);
  if (!hidden.length) return lang === 'en' ? 'The card shows everything.' : 'البطاقة تعرض كل شيء.';
  return (lang === 'en' ? 'Hidden: ' : 'مخفي: ') + hidden.map(part => partName(part, lang)).join(lang === 'en' ? ', ' : '، ');
}

export type Scan = {
  id: number; scanned_at: string; company: string; plate: string; vehicle: string; odometer_km: number | null;
  last_service: { kind: string; serviced_on: string } | null; whatsapp: boolean;
};

export function readScans(value: unknown): Scan[] {
  const list = value && typeof value === 'object' && Array.isArray((value as any).scans) ? (value as any).scans : [];
  return list.filter((row: any) => row && typeof row === 'object' && Number.isFinite(Number(row.id))).map((row: any) => {
    const service = row.last_service && typeof row.last_service === 'object' ? row.last_service : null;
    const km = row.odometer_km === null || row.odometer_km === undefined || !Number.isFinite(Number(row.odometer_km)) ? null : Number(row.odometer_km);
    return { id: Number(row.id), scanned_at: String(row.scanned_at || ''), company: String(row.company || ''), plate: String(row.plate || ''),
      vehicle: String(row.vehicle || ''), odometer_km: km,
      last_service: service ? { kind: String(service.kind || ''), serviced_on: String(service.serviced_on || '') } : null, whatsapp: row.whatsapp === true };
  });
}

/** Riyadh time (UTC+3, no summer time), as `2026-12-10 14:05`. */
export function scanTime(iso: string): string {
  const at = Date.parse(iso);
  if (!Number.isFinite(at)) return '';
  return new Date(at + 3 * 3600000).toISOString().slice(0, 16).replace('T', ' ');
}
export function odometerText(km: number | null): string { return km === null ? '—' : Math.round(km).toLocaleString('en-US') + ' km'; }
export function serviceText(scan: Scan): string {
  if (!scan.last_service || !scan.last_service.kind) return '—';
  const name = scan.last_service.kind.replace(/_/g, ' ').toLowerCase();
  return name.charAt(0).toUpperCase() + name.slice(1) + (scan.last_service.serviced_on ? ' · ' + scan.last_service.serviced_on : '');
}

export function numberWarning(numberSet: boolean, lang: Lang): string {
  if (numberSet) return '';
  return lang === 'en' ? 'No workshop WhatsApp number is set (Workshop contacts > Manager). Scans are recorded, but WhatsApp does not open.'
    : 'لم يُضبط رقم واتساب الورشة (أرقام اتصال الورشة > المدير). تُسجَّل المسحات لكن واتساب لا يفتح.';
}
