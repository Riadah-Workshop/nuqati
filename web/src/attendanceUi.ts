// The attendance sheet and the SOS list: what is shown and exported, decided in one place. No imports on purpose:
// web/tests/attendance.test.ts runs it with plain Node. The server's side is backend/app/features/passenger_accounts.py.

export type Lang = 'en' | 'ar';

/** One boarding, as GET /api/v1/fleet/attendance returns it. */
export type AttendanceLine = {
  id: number; driver_id: number; passenger_name: string; vehicle_id: number; plate_number: string; door_number: string;
  checked_in_at: string; checked_out_at: string | null; system_closed: boolean; arrived_safe_at: string | null;
  state: 'on_board' | 'done' | 'no_check_out'; minutes: number | null;
  in_latitude?: number | null; in_longitude?: number | null; out_latitude?: number | null; out_longitude?: number | null;
};

/** One SOS, as GET /api/v1/fleet/sos-alerts returns it. */
export type SosAlert = {source?:'app'|'tracker';
  id: number; driver_id: number; name: string; phone: string; kind: string; vehicle_id: number | null; plate_number: string;
  raised_at: string; latitude: number | null; longitude: number | null; accuracy_m: number | null;
  acknowledged_at: string | null; acknowledged_by: string; note: string;
  crash?: 'help' | 'no_answer' | null;     // raised by crash detection: the driver asked for help, or did not answer "Are you OK?"
};

export type CrashCheck = { detected_at: string | null; reported_at: string | null; name: string; plate_number: string; outcome: string;
  peak_g: number | null; speed_before_kmh: number | null; sos_alert_id: number | null };

/** What an SOS alert raised by crash detection says, or '' for an ordinary SOS. */
export function crashText(alert: Pick<SosAlert, 'crash'>, lang: 'en' | 'ar'): string {
  if (alert.crash === 'no_answer') return lang === 'en' ? 'Possible crash · no answer' : 'احتمال حادث · لم يرد';
  if (alert.crash === 'help') return lang === 'en' ? 'Possible crash · asked for help' : 'احتمال حادث · طلب المساعدة';
  return '';
}

/** One line per finding of crash detection, for the list under the SOS map. */
export function crashCheckText(check: CrashCheck, lang: 'en' | 'ar'): string {
  const en = lang === 'en';
  const outcome: Record<string, [string, string]> = { trial: ['Trial, nobody was asked', 'تجربة، لم يُسأل أحد'], ok: ['Driver answered "I\'m OK"', 'أجاب السائق «أنا بخير»'],
    help: ['Asked for help', 'طلب المساعدة'], no_answer: ['No answer', 'لم يرد'] };
  const what = outcome[check.outcome]?.[en ? 0 : 1] || check.outcome;
  const jolt = check.peak_g != null ? `${check.peak_g} g` : '';
  const speed = check.speed_before_kmh != null ? (en ? `from ${check.speed_before_kmh} km/h` : `من ${check.speed_before_kmh} كم/س`) : '';
  return [check.name || (en ? 'Driver' : 'سائق'), check.plate_number, what, jolt, speed].filter(Boolean).join(' · ');
}

export const DAY_MS = 86400000;
const ZONE = 'Asia/Riyadh';

export function stateText(state: AttendanceLine['state'], lang: Lang): string {
  if (state === 'on_board') return lang === 'ar' ? 'على متن الحافلة' : 'On board';
  if (state === 'no_check_out') return lang === 'ar' ? 'بدون تسجيل نزول' : 'No check-out';
  return lang === 'ar' ? 'مكتملة' : 'Completed';
}

/** The day of a time in Riyadh, as 2026-12-06 (the sheet is grouped and exported by it). */
export function dayOf(iso: string): string {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: ZONE, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date(iso));
  const get = (type: string) => parts.find((p) => p.type === type)?.value || '';
  return `${get('year')}-${get('month')}-${get('day')}`;
}

/** The clock time in Riyadh, 24 hours, in Latin digits (a sheet that is exported is read by machines too). */
export function clockOf(iso: string | null): string {
  if (!iso) return '';
  return new Intl.DateTimeFormat('en-GB', { timeZone: ZONE, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(iso));
}

export function minutesText(minutes: number | null, lang: Lang): string {
  if (minutes === null) return '—';
  const h = Math.floor(minutes / 60), m = minutes % 60;
  if (lang === 'ar') return h ? `${h} س ${m} د` : `${m} د`;
  return h ? `${h} h ${m} min` : `${m} min`;
}

/** What the strip above the sheet says: boardings, people, buses, still on board, and never checked out. */
export function sheetSummary(lines: AttendanceLine[]) {
  return {
    boardings: lines.length,
    passengers: new Set(lines.map((l) => l.driver_id)).size,
    buses: new Set(lines.map((l) => l.vehicle_id)).size,
    onBoard: lines.filter((l) => l.state === 'on_board').length,
    noCheckOut: lines.filter((l) => l.state === 'no_check_out').length,
  };
}

/** The lines that match what was typed (a name, a plate or a door number), any letter case. */
export function filterLines(lines: AttendanceLine[], search: string): AttendanceLine[] {
  const wanted = search.trim().toLowerCase();
  if (!wanted) return lines;
  return lines.filter((l) => `${l.passenger_name} ${l.plate_number} ${l.door_number}`.toLowerCase().includes(wanted));
}

/** One cell of a CSV file. A value that a spreadsheet would run as a formula is made plain text. */
export function csvCell(value: unknown): string {
  let text = value === null || value === undefined ? '' : String(value);
  if (/^[=+\-@\t\r]/.test(text)) text = "'" + text;
  return /[",\r\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
}

/** The sheet as CSV text that Excel opens (the caller adds the byte-order mark): one row per boarding, oldest first. */
export function sheetCsv(lines: AttendanceLine[], lang: Lang): string {
  const ar = lang === 'ar';
  const head = ar
    ? ['التاريخ', 'الراكب', 'الحافلة', 'رقم الباب', 'الصعود', 'النزول', 'الدقائق', 'الحالة', 'وصل بسلام']
    : ['Date', 'Passenger', 'Bus', 'Door number', 'Check-in', 'Check-out', 'Minutes', 'Status', 'Arrived safely'];
  const rows = [...lines].sort((a, b) => a.checked_in_at.localeCompare(b.checked_in_at)).map((l) => [
    dayOf(l.checked_in_at), l.passenger_name, l.plate_number, l.door_number, clockOf(l.checked_in_at),
    l.state === 'done' ? clockOf(l.checked_out_at) : '', l.minutes === null ? '' : l.minutes, stateText(l.state, lang), clockOf(l.arrived_safe_at),
  ]);
  return [head, ...rows].map((row) => row.map(csvCell).join(',')).join('\r\n');
}

/** How long ago, in words short enough for a list. */
export function agoText(iso: string, now: number, lang: Lang): string {
  const minutes = Math.max(0, Math.round((now - Date.parse(iso)) / 60000));
  if (minutes < 1) return lang === 'ar' ? 'الآن' : 'just now';
  if (minutes < 60) return lang === 'ar' ? `قبل ${minutes} د` : `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return lang === 'ar' ? `قبل ${hours} س` : `${hours} h ago`;
  const days = Math.floor(hours / 24);
  return lang === 'ar' ? `قبل ${days} يوم` : `${days} days ago`;
}

/** Open alerts first (newest first), then the acknowledged ones (newest first). */
export function sortAlerts(alerts: SosAlert[]): SosAlert[] {
  return [...alerts].sort((a, b) => Number(Boolean(a.acknowledged_at)) - Number(Boolean(b.acknowledged_at)) || b.raised_at.localeCompare(a.raised_at));
}

export function hasPlace(alert: SosAlert): boolean {
  return typeof alert.latitude === 'number' && typeof alert.longitude === 'number';
}

/** What the red strip at the top of every page says while an SOS is open; '' when there is none. */
export function bannerText(open: SosAlert[], lang: Lang): string {
  if (!open.length) return '';
  const first = open[0];
  const who = first.name + (first.plate_number ? ` (${first.plate_number})` : '');
  if (open.length === 1) return lang === 'ar' ? `نداء استغاثة: ${who}` : `SOS: ${who}`;
  return lang === 'ar' ? `${open.length} نداءات استغاثة مفتوحة · الأحدث: ${who}` : `${open.length} open SOS alerts · latest: ${who}`;
}
