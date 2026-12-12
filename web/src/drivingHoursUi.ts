// Driving hours (December 2026): how long each driver drove since his last break, today and this week, and what was broken,
// with the company's own checks and values per vehicle class. No imports, so web/tests/drivingHours.test.ts runs it with plain Node.
// The server works it all out from the trips (backend/app/driving_hours_logic.py); this only reads and shows it.
export type Lang = 'en' | 'ar';
export const CHECKS = ['continuous', 'daily', 'rest', 'weekly', 'fortnight'] as const;
export type Check = typeof CHECKS[number];
export const CLASSES = ['MC', 'LV', 'MT', 'HV', 'BU'] as const;
export const FIELDS = ['continuous_min', 'break_min', 'daily_min', 'extended_daily_min', 'extended_days', 'rest_min', 'weekly_min', 'fortnight_min'] as const;
export type Field = typeof FIELDS[number];
export type Values = Record<Field, number>;
export type Settings = { enabled: boolean; checks: Record<Check, boolean>; classes: Record<string, Values> };
export type Finding = { check: Check; at: string; over_min: number };
export type Row = { driver_id: number; name: string; vehicle_class: string; driving_now: boolean; since_break_min: number; today_min: number;
  week_min: number; break_due_in_min: number | null; findings: Finding[] };
export type Report = { enabled: boolean; days: number; rows: Row[] };

export const TGA: Values = { continuous_min: 270, break_min: 45, daily_min: 540, extended_daily_min: 600, extended_days: 2, rest_min: 660, weekly_min: 3360, fortnight_min: 5400 };
export const LIMITS: Record<Field, [number, number]> = { continuous_min: [60, 600], break_min: [15, 120], daily_min: [120, 900], extended_daily_min: [120, 900],
  extended_days: [0, 7], rest_min: [360, 900], weekly_min: [600, 5040], fortnight_min: [1200, 8640] };

export const CHECK_TEXT: Record<Check, [string, string, string, string]> = {
  continuous: ['Break overdue', 'تجاوز وقت الاستراحة', 'Driving before a break, and how long a break is', 'القيادة قبل الاستراحة ومدة الاستراحة'],
  daily: ['Daily driving', 'القيادة اليومية', 'Driving in one day, with a few longer days a week', 'القيادة في اليوم مع أيام أطول محددة في الأسبوع'],
  rest: ['Daily rest', 'الراحة اليومية', 'An unbroken rest every 24 hours', 'راحة متصلة كل 24 ساعة'],
  weekly: ['Weekly limit', 'الحد الأسبوعي', 'Driving from Sunday to Saturday', 'القيادة من الأحد إلى السبت'],
  fortnight: ['Two-week limit', 'حد الأسبوعين', 'Driving in any two weeks in a row', 'القيادة في أي أسبوعين متتاليين'],
};
export const FIELD_TEXT: Record<Field, [string, string, Check]> = {
  continuous_min: ['Drive before a break', 'القيادة قبل الاستراحة', 'continuous'],
  break_min: ['Break length', 'مدة الاستراحة', 'continuous'],
  daily_min: ['Driving a day', 'القيادة في اليوم', 'daily'],
  extended_daily_min: ['Longer day', 'اليوم الأطول', 'daily'],
  extended_days: ['Longer days a week', 'أيام أطول في الأسبوع', 'daily'],
  rest_min: ['Daily rest', 'الراحة اليومية', 'rest'],
  weekly_min: ['Driving a week', 'القيادة في الأسبوع', 'weekly'],
  fortnight_min: ['Driving in two weeks', 'القيادة في أسبوعين', 'fortnight'],
};
export const CLASS_TEXT: Record<string, [string, string]> = { MC: ['Motorcycle', 'دراجة نارية'], LV: ['Light vehicle', 'مركبة خفيفة'],
  MT: ['Medium truck', 'شاحنة متوسطة'], HV: ['Heavy truck', 'شاحنة ثقيلة'], BU: ['Bus', 'حافلة'] };

function num(value: unknown, fallback = 0): number { const n = Number(value); return value !== null && value !== '' && Number.isFinite(n) ? n : fallback; }
function isCheck(value: unknown): value is Check { return (CHECKS as readonly string[]).includes(String(value)); }

export function readSettings(value: unknown): Settings {
  const v = (value && typeof value === 'object' ? (value as any).settings ?? value : {}) as any;
  const checks = Object.fromEntries(CHECKS.map(c => [c, v?.checks?.[c] !== false])) as Record<Check, boolean>;
  const classes = Object.fromEntries(CLASSES.map(k => [k, Object.fromEntries(FIELDS.map(f => {
    const n = num(v?.classes?.[k]?.[f], TGA[f]);
    return [f, Number.isInteger(n) && n >= LIMITS[f][0] && n <= LIMITS[f][1] ? n : TGA[f]];
  })) as Values]));
  return { enabled: v?.enabled !== false, checks, classes };
}

export function readReport(value: unknown): Report {
  const v = (value && typeof value === 'object' ? value : {}) as any;
  const rows = (Array.isArray(v.drivers) ? v.drivers : []).filter((d: any) => d && Number.isInteger(Number(d.driver_id))).map((d: any) => {
    const s = d.state && typeof d.state === 'object' ? d.state : {};
    const due = s.break_due_in_min;
    return { driver_id: Number(d.driver_id), name: String(d.name || ''), vehicle_class: String(d.vehicle_class || 'LV'), driving_now: s.driving_now === true,
      since_break_min: num(s.since_break_min), today_min: num(s.today_min), week_min: num(s.week_min),
      break_due_in_min: due === null || due === undefined || !Number.isFinite(Number(due)) ? null : Number(due),
      findings: (Array.isArray(s.findings) ? s.findings : []).filter((f: any) => f && isCheck(f.check) && typeof f.at === 'string')
        .map((f: any) => ({ check: f.check as Check, at: f.at, over_min: num(f.over_min) })) };
  });
  return { enabled: v.enabled !== false, days: num(v.days, 7), rows };
}

/** 95 -> "1 h 35", 40 -> "40 min" */
export function hm(minutes: number, lang: Lang): string {
  const m = Math.max(0, Math.round(minutes));
  const h = Math.floor(m / 60), rest = m % 60;
  if (lang === 'en') return h ? `${h} h${rest ? ' ' + String(rest).padStart(2, '0') : ''}` : `${rest} min`;
  return h ? `${h} س${rest ? ' ' + String(rest).padStart(2, '0') + ' د' : ''}` : `${rest} د`;
}

export type Status = { tone: 'ok' | 'soon' | 'over' | 'idle'; text: string };
/** What the row says about the driver now. */
export function status(row: Row, lang: Lang): Status {
  const en = lang === 'en';
  if (!row.driving_now || row.break_due_in_min === null) return { tone: 'idle', text: en ? 'Not driving' : 'لا يقود' };
  if (row.break_due_in_min <= 0) return { tone: 'over', text: en ? `Break overdue by ${hm(-row.break_due_in_min, lang)}` : `متأخر عن الاستراحة ${hm(-row.break_due_in_min, lang)}` };
  if (row.break_due_in_min <= 30) return { tone: 'soon', text: en ? `Break in ${hm(row.break_due_in_min, lang)}` : `استراحة بعد ${hm(row.break_due_in_min, lang)}` };
  return { tone: 'ok', text: en ? `Break in ${hm(row.break_due_in_min, lang)}` : `استراحة بعد ${hm(row.break_due_in_min, lang)}` };
}

export function summary(report: Report) {
  return { driving: report.rows.filter(r => r.driving_now).length, overdue: report.rows.filter(r => r.driving_now && r.break_due_in_min !== null && r.break_due_in_min <= 0).length,
    findings: report.rows.reduce((n, r) => n + r.findings.length, 0), drivers: report.rows.filter(r => r.findings.length).length };
}

/** Drivers with something to look at first (overdue now, then the most findings), then by name. */
export function sorted(rows: Row[], search: string): Row[] {
  const s = search.trim().toLowerCase();
  const weight = (r: Row) => (r.driving_now && r.break_due_in_min !== null && r.break_due_in_min <= 0 ? 1000 : 0) + r.findings.length;
  return rows.filter(r => !s || r.name.toLowerCase().includes(s)).sort((a, b) => weight(b) - weight(a) || a.name.localeCompare(b.name));
}

export function when(iso: string, lang: Lang): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleString(lang === 'en' ? 'en-GB' : 'ar-SA', { timeZone: 'Asia/Riyadh', weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

function cell(value: string): string { return /[",\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value; }
export function reportCsv(report: Report, lang: Lang): string {
  const en = lang === 'en';
  const head = en ? ['Driver', 'Vehicle class', 'Today', 'This week', 'Check', 'When (Riyadh)', 'Minutes over'] : ['السائق', 'فئة المركبة', 'اليوم', 'هذا الأسبوع', 'المخالفة', 'الوقت (الرياض)', 'دقائق التجاوز'];
  const lines = [head];
  for (const r of report.rows) {
    const base = [r.name, r.vehicle_class, hm(r.today_min, lang), hm(r.week_min, lang)];
    if (!r.findings.length) lines.push([...base, '', '', '']);
    for (const f of r.findings) lines.push([...base, CHECK_TEXT[f.check][en ? 0 : 1], when(f.at, lang), String(f.over_min)]);
  }
  return lines.map(l => l.map(cell).join(',')).join('\n') + '\n';
}

/** Why the values typed on the page cannot be saved, or ''. The server checks the same. */
export function settingsProblem(s: Settings, lang: Lang): string {
  const en = lang === 'en';
  for (const k of CLASSES) {
    const v = s.classes[k];
    for (const f of FIELDS) {
      const [low, high] = LIMITS[f];
      if (!Number.isInteger(v[f]) || v[f] < low || v[f] > high) return en ? `${CLASS_TEXT[k][0]}: ${FIELD_TEXT[f][0]} must be from ${low} to ${high}` : `${CLASS_TEXT[k][1]}: ${FIELD_TEXT[f][1]} من ${low} إلى ${high}`;
    }
    if (v.extended_daily_min < v.daily_min) return en ? `${CLASS_TEXT[k][0]}: the longer day cannot be shorter than the normal day` : `${CLASS_TEXT[k][1]}: اليوم الأطول لا يكون أقصر من اليوم العادي`;
    if (v.continuous_min > v.daily_min) return en ? `${CLASS_TEXT[k][0]}: driving before a break cannot be longer than the day` : `${CLASS_TEXT[k][1]}: القيادة قبل الاستراحة لا تزيد على اليوم`;
    if (v.fortnight_min < v.weekly_min) return en ? `${CLASS_TEXT[k][0]}: two weeks cannot allow less than one week` : `${CLASS_TEXT[k][1]}: الأسبوعان لا يقلان عن أسبوع`;
    if (v.break_min >= v.rest_min) return en ? `${CLASS_TEXT[k][0]}: the break must be shorter than the daily rest` : `${CLASS_TEXT[k][1]}: الاستراحة أقصر من الراحة اليومية`;
  }
  return '';
}

export function settingsBody(companyId: string, s: Settings) {
  return { ...(companyId ? { company_id: Number(companyId) } : {}), settings: { enabled: s.enabled, checks: s.checks, classes: s.classes } };
}

export function withTga(s: Settings): Settings {
  return { ...s, classes: Object.fromEntries(CLASSES.map(k => [k, { ...TGA }])) };
}

/** The unit a value is typed in: the break in minutes, the longer days as a number of days, everything else in hours. The server keeps minutes. */
export function unit(field: Field): 'min' | 'days' | 'h' { return field === 'break_min' ? 'min' : field === 'extended_days' ? 'days' : 'h'; }
export function shown(field: Field, minutes: number): string { return unit(field) === 'h' ? String(Math.round(minutes / 0.6) / 100) : String(minutes); }
export function typed(field: Field, text: string): number {
  const n = Number(String(text).trim().replace(',', '.'));
  if (!String(text).trim() || !Number.isFinite(n)) return NaN;
  return unit(field) === 'h' ? Math.round(n * 60) : Math.round(n);
}
