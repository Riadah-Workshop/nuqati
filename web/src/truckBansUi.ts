// Truck ban times (the owner, 20 December 2026): the hours trucks may not enter a city or use a road. The rules are checked and kept
// on the server (backend/app/truck_bans_logic.py); this file decides what the dashboard shows and turns the editor's fields into a
// rule (tests/truckBans.test.ts).
export type Lang = 'en' | 'ar';
export type Area = { kind: 'polygon' | 'road'; points: number[][]; width_m?: number };
export type Rule = {
  id?: number; national?: boolean; opted_out?: boolean; vehicle_class?: 'HV' | 'MT' | null; country?: string; cities?: string[];
  name_en: string; name_ar: string; group: string; area: Area; days: number[]; windows: string[][];
  audience: 'normal' | 'service' | 'all'; valid_from: string | null; valid_to: string | null; seasonal: boolean; enabled: boolean; note: string;
};
export type Draft = {
  name_en: string; name_ar: string; group: string; kind: 'polygon' | 'road'; points: string; width_m: string; days: number[];
  windows: string; audience: Rule['audience']; valid_from: string; valid_to: string; seasonal: boolean; enabled: boolean; note: string;
};

export const ROLES = ['normal', 'service', 'exempt'] as const;
const DAYS: [string, string][] = [['Sun', 'الأحد'], ['Mon', 'الاثنين'], ['Tue', 'الثلاثاء'], ['Wed', 'الأربعاء'], ['Thu', 'الخميس'], ['Fri', 'الجمعة'], ['Sat', 'السبت']];
const ROLE_WORDS: Record<string, [string, string]> = {
  normal: ['Normal truck', 'شاحنة عادية'], service: ['Service truck', 'شاحنة خدمية'], exempt: ['Exempt (permit)', 'مستثناة (تصريح)'],
};
const AUDIENCE_WORDS: Record<Rule['audience'], [string, string]> = {
  normal: ['Normal trucks', 'الشاحنات العادية'], service: ['Service trucks', 'الشاحنات الخدمية'], all: ['All trucks', 'كل الشاحنات'],
};

const pick = (lang: Lang, [en, ar]: [string, string]) => (lang === 'en' ? en : ar);
export const dayName = (d: number, lang: Lang) => pick(lang, DAYS[d] ?? ['?', '?']);
export const roleText = (role: string, lang: Lang) => pick(lang, ROLE_WORDS[role] ?? [role, role]);
export const audienceText = (a: Rule['audience'], lang: Lang) => pick(lang, AUDIENCE_WORDS[a] ?? [a, a]);

/** "Sun–Thu" for a run of days, otherwise the days listed. */
export function daysText(days: number[], lang: Lang): string {
  const list = [...new Set(days)].sort((a, b) => a - b);
  if (list.length === 7) return lang === 'en' ? 'Every day' : 'كل الأيام';
  const run = list.length > 2 && list.every((d, i) => i === 0 || d === list[i - 1] + 1);
  if (run) return `${dayName(list[0], lang)}–${dayName(list[list.length - 1], lang)}`;
  return list.map(d => dayName(d, lang)).join(lang === 'en' ? ', ' : '، ');
}

/** "06:00–23:00, 14:00–02:00 (next day)". */
export function windowsText(windows: string[][], lang: Lang): string {
  return windows.map(([a, b]) => `${a}–${b}${b <= a ? (lang === 'en' ? ' (next day)' : ' (اليوم التالي)') : ''}`).join(lang === 'en' ? ', ' : '، ');
}

export function ruleSummary(rule: Rule, lang: Lang): string {
  const parts = [daysText(rule.days, lang), windowsText(rule.windows, lang), audienceText(rule.audience, lang)];
  if (rule.valid_from || rule.valid_to) parts.push(`${rule.valid_from ?? '…'} → ${rule.valid_to ?? '…'}`);
  return parts.join(' · ');
}

/** Ban on at this moment (Riyadh time, as the server and the phone work it out). */
export function bannedNow(rule: Rule, now: Date): boolean {
  const local = new Date(now.getTime() + 3 * 3600_000);
  const minute = local.getUTCHours() * 60 + local.getUTCMinutes();
  const day = local.getUTCDay(), yesterday = (day + 6) % 7;
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  const inDates = (d: string) => (!rule.valid_from || d >= rule.valid_from) && (!rule.valid_to || d <= rule.valid_to);
  const today = iso(local), before = iso(new Date(local.getTime() - 86400_000));
  const clock = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
  return rule.enabled && rule.windows.some(([a, b]) => {
    const start = clock(a), end = clock(b), overnight = end <= start;
    if (rule.days.includes(day) && inDates(today) && minute >= start && minute < (overnight ? 1440 : end)) return true;
    return overnight && rule.days.includes(yesterday) && inDates(before) && minute < end;
  });
}

export function emptyDraft(): Draft {
  return { name_en: '', name_ar: '', group: '', kind: 'polygon', points: '', width_m: '60', days: [0, 1, 2, 3, 4], windows: '06:00-23:00',
    audience: 'normal', valid_from: '', valid_to: '', seasonal: false, enabled: true, note: '' };
}

export function toDraft(rule: Rule): Draft {
  return { name_en: rule.name_en, name_ar: rule.name_ar, group: rule.group, kind: rule.area.kind,
    points: rule.area.points.map(p => `${p[0]}, ${p[1]}`).join('\n'), width_m: String(rule.area.width_m ?? 60), days: [...rule.days],
    windows: rule.windows.map(w => `${w[0]}-${w[1]}`).join(', '), audience: rule.audience, valid_from: rule.valid_from ?? '',
    valid_to: rule.valid_to ?? '', seasonal: rule.seasonal, enabled: rule.enabled, note: rule.note ?? '' };
}

const CLOCK = /^([01]\d|2[0-4]):([0-5]\d)$/;

/** The editor's fields as a rule, or the first problem in the manager's language. */
export function fromDraft(d: Draft, lang: Lang): { rule?: Omit<Rule, 'id' | 'national' | 'opted_out'>; problem?: string } {
  const en = lang === 'en';
  if (d.name_en.trim().length < 2 || d.name_ar.trim().length < 2) return { problem: en ? 'Give the rule an English and an Arabic name.' : 'اكتب اسماً بالعربية والإنجليزية.' };
  const group = d.group.trim().toLowerCase();
  if (!/^[a-z0-9_-]{2,40}$/.test(group)) return { problem: en ? 'City or group: a short name such as riyadh.' : 'المدينة أو المجموعة: اسم قصير مثل riyadh.' };
  const points: number[][] = [];
  for (const line of d.points.split(/\n|;/).map(s => s.trim()).filter(Boolean)) {
    const [lat, lon] = line.split(/[,\s]+/).map(Number);
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || lat < 15 || lat > 33 || lon < 34 || lon > 56) {
      return { problem: en ? `Not a point in Saudi Arabia: ${line}` : `ليست نقطة داخل المملكة: ${line}` };
    }
    points.push([lat, lon]);
  }
  if (points.length < (d.kind === 'polygon' ? 3 : 2)) {
    return { problem: d.kind === 'polygon' ? (en ? 'An area needs at least 3 points.' : 'المنطقة تحتاج 3 نقاط على الأقل.') : (en ? 'A road needs at least 2 points.' : 'الطريق يحتاج نقطتين على الأقل.') };
  }
  const width = Number(d.width_m);
  if (d.kind === 'road' && !(width >= 20 && width <= 500)) return { problem: en ? 'Road width: 20 to 500 m.' : 'عرض الطريق: من 20 إلى 500 م.' };
  if (!d.days.length) return { problem: en ? 'Choose at least one day.' : 'اختر يوماً واحداً على الأقل.' };
  const windows: string[][] = [];
  for (const part of d.windows.split(/[,،\n]/).map(s => s.trim()).filter(Boolean)) {
    const [a, b] = part.split(/\s*[-–]\s*/);
    if (!a || !b || !CLOCK.test(a) || !CLOCK.test(b) || a === b || a === '24:00') {
      return { problem: en ? `Times are like 06:00-23:00: ${part}` : `الأوقات مثل 06:00-23:00: ${part}` };
    }
    windows.push([a, b]);
  }
  if (!windows.length || windows.length > 6) return { problem: en ? '1 to 6 time windows.' : 'من 1 إلى 6 فترات.' };
  if (d.valid_from && d.valid_to && d.valid_from > d.valid_to) return { problem: en ? 'The start date is after the end date.' : 'تاريخ البداية بعد النهاية.' };
  const area: Area = d.kind === 'polygon' ? { kind: 'polygon', points } : { kind: 'road', points, width_m: Math.round(width) };
  return { rule: { name_en: d.name_en.trim(), name_ar: d.name_ar.trim(), group, area, days: [...new Set(d.days)].sort((a, b) => a - b), windows,
    audience: d.audience, valid_from: d.valid_from || null, valid_to: d.valid_to || null, seasonal: d.seasonal, enabled: d.enabled, note: d.note.trim() } };
}

/** The outline drawn in a small box (SVG points), north up. */
export function outline(points: number[][], size = 120): string {
  if (points.length < 2) return '';
  const lats = points.map(p => p[0]), lons = points.map(p => p[1]);
  const [s, n, w, e] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  const span = Math.max(n - s, e - w) || 1;
  return points.map(([lat, lon]) => `${(((lon - w) / span) * (size - 10) + 5).toFixed(1)},${(((n - lat) / span) * (size - 10) + 5).toFixed(1)}`).join(' ');
}
