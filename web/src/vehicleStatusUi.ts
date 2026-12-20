// Vehicle status on the dashboard (December 2026, approved by the owner; automatic since 20 December 2026). The server's rules:
// backend/app/vehicle_status_logic.py. Active (a driver is linked) and Parked (none) are set by themselves; only the company admin
// chooses In workshop or Accident, and puts the vehicle back in service. Inactive was removed (old history may still show it).
// No React here: tested in tests/vehicleStatus.test.ts.
export type Lang = 'en' | 'ar';
export const VEHICLE_STATUSES = ['active', 'parked', 'in_workshop', 'accident'] as const;
export type VehicleStatus = typeof VEHICLE_STATUSES[number] | 'inactive';
/** What the company admin can choose (besides "Back in service" from one of them). */
export const CHOSEN_STATUSES = ['in_workshop', 'accident'] as const;
export const BACK_IN_SERVICE = 'in_service';
export type StatusChoice = typeof CHOSEN_STATUSES[number] | typeof BACK_IN_SERVICE;
export const isChosen = (s: VehicleStatus) => s === 'in_workshop' || s === 'accident';
/** The choices on a vehicle's page: the two chosen statuses, and Back in service when it is in one of them. */
export const choicesFor = (current: VehicleStatus): StatusChoice[] => isChosen(current) ? [...CHOSEN_STATUSES.filter(s => s !== current), BACK_IN_SERVICE] : [...CHOSEN_STATUSES];
export const choiceName = (c: StatusChoice, lang: Lang) => c === BACK_IN_SERVICE ? (lang === 'en' ? 'Back in service' : 'عودة للخدمة') : statusName(c, lang);
const NAMES: Record<VehicleStatus, [string, string]> = {
  active: ['Active', 'نشطة'], parked: ['Parked', 'متوقفة'], in_workshop: ['In workshop', 'في الورشة'], accident: ['Accident', 'حادث'], inactive: ['Inactive', 'خارج الخدمة'],
};
const HELP: Record<VehicleStatus, [string, string]> = {
  active: ['A driver is linked (set by itself)', 'مرتبطة بسائق (تلقائياً)'],
  parked: ['No driver linked (set by itself)', 'غير مرتبطة بسائق (تلقائياً)'],
  in_workshop: ['At the workshop', 'في الورشة'],
  accident: ['After an accident: needs the date and a note', 'بعد حادث: تحتاج التاريخ وملاحظة'],
  inactive: ['Out of service', 'خارج الخدمة'],
};
export const STATUS_COLOUR: Record<VehicleStatus, string> = { active: '#4ade80', parked: '#60a5fa', in_workshop: '#fb923c', accident: '#f87171', inactive: '#94a3b8' };

export const readStatus = (value: unknown): VehicleStatus => ([...VEHICLE_STATUSES, 'inactive'] as readonly string[]).includes(String(value)) ? value as VehicleStatus : 'active';
export const statusName = (s: unknown, lang: Lang) => NAMES[readStatus(s)][lang === 'en' ? 0 : 1];
export const statusHelp = (s: unknown, lang: Lang) => HELP[readStatus(s)][lang === 'en' ? 0 : 1];

/** Why a change cannot be sent yet, or ''. The server checks the same and more. */
export function changeProblem(current: VehicleStatus, next: VehicleStatus | StatusChoice, note: string, accidentOn: string, today: string, lang: Lang): string {
  const en = lang === 'en';
  if (next === current) return en ? 'Choose another status' : 'اختر حالة أخرى';
  if (next === BACK_IN_SERVICE) return isChosen(current) ? '' : (en ? 'It is already in service' : 'المركبة في الخدمة أصلاً');
  if (!isChosen(next as VehicleStatus)) return en ? 'Active and Parked follow the driver link by themselves' : 'نشطة ومتوقفة تتبعان ربط السائق تلقائياً';
  if (note.trim().length > 500) return en ? 'The note can be at most 500 characters' : 'الملاحظة 500 حرف كحد أقصى';
  if (next === 'accident') {
    if (!accidentOn) return en ? 'An accident needs its date' : 'الحادث يحتاج تاريخه';
    if (accidentOn > today) return en ? 'The accident date cannot be in the future' : 'تاريخ الحادث لا يكون في المستقبل';
    if (note.trim().length < 3) return en ? 'An accident needs a short note' : 'الحادث يحتاج ملاحظة قصيرة';
  }
  return '';
}

/** The body of PUT /api/v1/vehicles/{id}/status. */
export function statusBody(next: VehicleStatus | StatusChoice, note: string, accidentOn: string, confirmUnassign: boolean) {
  const body: Record<string, unknown> = { status: next, confirm_unassign: confirmUnassign };
  if (note.trim()) body.note = note.trim();
  if (next === 'accident' && accidentOn) body.accident_on = accidentOn;
  return body;
}

/** The server's answers that ask the manager first. */
export const asksToRemoveDriver = (message: string) => /Confirm to remove him/.test(message);
export const asksToActivateParked = (message: string) => /is Parked\. Make it Active/.test(message);

export type StatusEvent = { id: number; kind: 'change' | 'driven'; from: VehicleStatus | null; to: VehicleStatus; note: string | null; accident_on: string | null; at: string; by: string | null; driver: string | null };
export function readHistory(value: unknown): StatusEvent[] {
  const v = (value && typeof value === 'object' ? value : {}) as any;
  return (Array.isArray(v.events) ? v.events : []).filter((e: any) => e && Number.isInteger(e.id)).map((e: any) => ({
    id: e.id, kind: e.kind === 'driven' ? 'driven' : 'change', from: e.from ? readStatus(e.from) : null, to: readStatus(e.to),
    note: typeof e.note === 'string' ? e.note : null, accident_on: typeof e.accident_on === 'string' ? e.accident_on : null,
    at: String(e.at || ''), by: typeof e.by === 'string' ? e.by : null, driver: typeof e.driver === 'string' ? e.driver : null }));
}

/** One line of the history: "Active → In workshop · by Sara · Ahmed removed" or "Driven by Ahmed while In workshop". */
export function eventLine(e: StatusEvent, lang: Lang): string {
  const en = lang === 'en';
  if (e.kind === 'driven') return en ? `Driven by ${e.driver || 'a driver'} while ${statusName(e.to, lang)}` : `قادها ${e.driver || 'سائق'} وهي ${statusName(e.to, lang)}`;
  const parts = [`${e.from ? statusName(e.from, lang) + ' → ' : ''}${statusName(e.to, lang)}`];
  if (e.accident_on) parts.push((en ? 'accident on ' : 'حادث في ') + e.accident_on);
  if (e.by) parts.push((en ? 'by ' : 'بواسطة ') + e.by);
  if (e.driver) parts.push(en ? `${e.driver} removed` : `أُزيل ${e.driver}`);
  return parts.join(' · ');
}
