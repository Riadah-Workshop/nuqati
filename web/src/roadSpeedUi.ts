// Speeding by the road's own limit (December 2026): what the Road Speed page reads and shows. No imports, so
// web/tests/roadSpeed.test.ts runs it with plain Node. The server: backend/app/features/road_speed.py.
export type Lang = 'en' | 'ar';
export type Finding = { id: number; trip_id: number; kind: string; started_at: string; seconds: number; peak_kmh: number; limit_kmh: number;
  source: 'sign' | 'road' | 'residential' | 'street'; category: RoadClass; latitude: number | null; longitude: number | null;
  phone_flagged: boolean; mode: string; counted: boolean; review: 'correct' | 'wrong' | null; driver: string; plate_number: string; vehicle_class: string };
export type Report = { mode: 'off' | 'trial' | 'on'; loaded: boolean; builtAt: string; trips: number;
  km: { sign: number; road: number; residential: number; street: number; unknown: number }; findings: Finding[]; reviewed: { correct: number; wrong: number };
  rules: Rules };

// The road classes as the map colours them (15 December 2026; backend/app/road_speed_logic.py CLASSES), each with the company's
// number and name. `colour` is the swatch beside the number, as the map draws the road.
export const CLASSES = ['intercity', 'highway', 'trunk', 'main', 'ramp', 'loop', 'divided', 'oneway', 'street'] as const;
export type RoadClass = typeof CLASSES[number];
export type Names = Record<RoadClass, { en: string; ar: string }>;
export const DEFAULT_NAMES: Names = {
  intercity: { en: 'Between cities', ar: 'بين المدن' },
  ramp: { en: 'Turn (half)', ar: 'منعطف (نصف انعطاف)' },
  loop: { en: 'Sharp turn (full)', ar: 'منعطف خطر (انعطاف كامل)' },
  highway: { en: 'Highway', ar: 'طريق سريع' }, trunk: { en: 'Expressway', ar: 'طريق شرياني' }, main: { en: 'Main road', ar: 'طريق رئيسي' },
  divided: { en: 'Divided street', ar: 'شارع مزدوج' }, oneway: { en: 'One-way street', ar: 'شارع باتجاه واحد' }, street: { en: 'Street', ar: 'شارع' },
};
export const CLASS_LOOK: Record<RoadClass, { colour: string; arrows: boolean; map: [string, string] }> = {
  intercity: { colour: '#c77d0a', arrows: false, map: ['Any yellow road after leaving a city, until the next city or town', 'أي طريق أصفر بعد الخروج من المدينة وحتى المدينة أو البلدة التالية'] },
  ramp: { colour: '#e0a526', arrows: true, map: ['A ramp from one road to another (a half turn)', 'مخرج من طريق إلى طريق آخر (نصف انعطاف)'] },
  loop: { colour: '#d9534f', arrows: true, map: ['A ramp that turns right round, down from a bridge to the road below (a full turn)', 'مخرج يلتف بالكامل، من أعلى الجسر إلى الطريق أسفله (انعطاف كامل)'] },
  highway: { colour: '#e8a317', arrows: false, map: ['Dark yellow on the map (motorway)', 'أصفر داكن على الخريطة (طريق سريع)'] },
  trunk: { colour: '#f2c443', arrows: false, map: ['Less dark yellow (trunk road)', 'أصفر أقل دكانة (طريق شرياني)'] },
  main: { colour: '#f8e08a', arrows: false, map: ['Yellow (primary and secondary roads)', 'أصفر (طرق رئيسية وثانوية)'] },
  divided: { colour: '#ffffff', arrows: true, map: ['White, arrows both sides (a one-way street with its way back beside it, or up to 150 m away when it has the same name)', 'أبيض بأسهم في الجهتين (شارع باتجاه واحد وعكسه بجانبه، أو على بعد حتى 150 م إذا كان بنفس الاسم)'] },
  oneway: { colour: '#ffffff', arrows: true, map: ['White with arrows, alone (one-way street)', 'أبيض بأسهم، وحده (شارع باتجاه واحد)'] },
  street: { colour: '#ffffff', arrows: false, map: ['White without arrows (streets both ways, and roads not on the map)', 'أبيض بدون أسهم (شوارع باتجاهين وطرق غير مرسومة)'] },
};
export const NAME_MAX = 40;

// The vehicle categories (15 December 2026; backend/app/road_speed_logic.py GROUPS): each has its own number for every road colour and
// its own "over the limit by more than" and "for at least". Medium trucks go with heavy vehicles. Map speed signs are not used.
export const GROUPS = ['lv', 'hv', 'bu', 'mc'] as const;
export type Group = typeof GROUPS[number];
export const GROUP_TEXT: Record<Group, [string, string]> = {
  lv: ['Light vehicles', 'المركبات الخفيفة'], hv: ['Heavy vehicles', 'المركبات الثقيلة'], bu: ['Buses', 'الحافلات'], mc: ['Motorcycles', 'الدراجات النارية'],
};
export const GROUP_ROADS: Record<Group, Record<RoadClass, number>> = {
  lv: { intercity: 120, highway: 110, trunk: 80, main: 60, ramp: 60, loop: 40, divided: 60, oneway: 40, street: 30 },
  hv: { intercity: 80, highway: 80, trunk: 80, main: 60, ramp: 60, loop: 40, divided: 60, oneway: 40, street: 30 },
  bu: { intercity: 100, highway: 100, trunk: 80, main: 60, ramp: 60, loop: 40, divided: 60, oneway: 40, street: 30 },
  mc: { intercity: 120, highway: 110, trunk: 80, main: 60, ramp: 60, loop: 40, divided: 60, oneway: 40, street: 30 },
};
export type Field = `${Group}_${RoadClass}_kmh` | `${Group}_margin_kmh` | `${Group}_hold_seconds`;
// The company's own numbers (backend/app/road_speed_logic.py FIELDS): [default, smallest, largest].
export const FIELDS = Object.fromEntries(GROUPS.flatMap(g => [
  ...CLASSES.map(c => [`${g}_${c}_kmh`, [GROUP_ROADS[g][c], 10, 160]]),
  [`${g}_margin_kmh`, [10, 0, 40]], [`${g}_hold_seconds`, [10, 3, 60]],
])) as Record<Field, readonly [number, number, number]>;
export type Rules = Record<Field, number> & { scheme: 4; names: Names };
const copyNames = (n: Names): Names => Object.fromEntries(CLASSES.map(c => [c, { ...n[c] }])) as Names;
export const DEFAULT_RULES: Rules = { ...Object.fromEntries(Object.entries(FIELDS).map(([k, v]) => [k, v[0]])) as Record<Field, number>,
  scheme: 4, names: copyNames(DEFAULT_NAMES) };
export const STEP: Record<'kmh' | 'seconds', number> = { kmh: 5, seconds: 1 };

/** What a number is, for an error message: "Buses · Main road" or "Heavy vehicles · over the limit by more than". */
export function fieldText(k: Field, lang: Lang, names: Names = DEFAULT_NAMES): string {
  const en = lang === 'en';
  const [g, ...rest] = k.split('_') as [Group, ...string[]];
  const what = rest[0] === 'margin' ? (en ? 'over the limit by more than' : 'تجاوز الحد بأكثر من')
    : rest[0] === 'hold' ? (en ? 'for at least' : 'لمدة لا تقل عن') : names[rest[0] as RoadClass]?.[en ? 'en' : 'ar'] ?? rest[0];
  return `${GROUP_TEXT[g][en ? 0 : 1]} · ${what}`;
}

export function readRules(value: unknown): Rules {
  const v = (value && typeof value === 'object' ? value : {}) as any;
  const out = { ...DEFAULT_RULES };
  for (const k of Object.keys(FIELDS) as Field[]) {
    const n = Number(v[k]); const [, lo, hi] = FIELDS[k];
    if (v[k] !== null && v[k] !== '' && v[k] !== undefined && Number.isInteger(n) && n >= lo && n <= hi) out[k] = n;
  }
  out.names = copyNames(DEFAULT_NAMES);
  for (const c of CLASSES) for (const l of ['en', 'ar'] as const) {
    const t = cleanName(v.names?.[c]?.[l]);
    if (t) out.names[c][l] = t;
  }
  return out;
}

/** A road's name as kept: spaces tidied, 1 to 40 characters, no line breaks; '' when it cannot be kept. */
export function cleanName(value: unknown): string {
  if (typeof value !== 'string' || /[\u0000-\u001f\u007f]/.test(value)) return '';
  const t = value.split(/\s+/).filter(Boolean).join(' ');
  return t.length <= NAME_MAX ? t : '';
}

/** Why typed rules cannot be saved, or ''. The server checks the same. */
export function rulesProblem(r: Rules, lang: Lang): string {
  for (const k of Object.keys(FIELDS) as Field[]) {
    const [, lo, hi] = FIELDS[k];
    if (!Number.isInteger(r[k]) || r[k] < lo || r[k] > hi) return lang === 'en' ? `${fieldText(k, lang, r.names)}: a whole number from ${lo} to ${hi}` : `${fieldText(k, lang, r.names)}: رقم صحيح من ${lo} إلى ${hi}`;
  }
  for (const c of CLASSES) for (const l of ['en', 'ar'] as const) {
    if (!cleanName(r.names[c][l])) return lang === 'en' ? `Each road needs a name of 1 to ${NAME_MAX} characters, in English and Arabic` : `لكل طريق اسم من 1 إلى ${NAME_MAX} حرفاً بالعربية والإنجليزية`;
  }
  return '';
}

/** One category's rule in one line, with the company's numbers. */
export function ruleText(r: Rules, lang: Lang, g: Group = 'lv'): string {
  const en = lang === 'en';
  const roads = CLASSES.map(c => `${r.names[c][en ? 'en' : 'ar']} ${r[`${g}_${c}_kmh` as Field]}`).join(' · ');
  return en ? `${GROUP_TEXT[g][0]}: ${roads} · a violation is more than ${r[`${g}_margin_kmh`]} km/h over for at least ${r[`${g}_hold_seconds`]} seconds.`
    : `${GROUP_TEXT[g][1]}: ${roads} · المخالفة تجاوز بأكثر من ${r[`${g}_margin_kmh`]} كم/س لمدة ${r[`${g}_hold_seconds`]} ثانية على الأقل.`;
}

/** The example under a category: the speed that becomes a violation on a road. */
export function example(r: Rules, lang: Lang, g: Group, c: RoadClass = 'main'): string {
  const limit = r[`${g}_${c}_kmh` as Field], over = limit + r[`${g}_margin_kmh`] + 1, secs = r[`${g}_hold_seconds`];
  const name = r.names[c][lang === 'en' ? 'en' : 'ar'];
  return lang === 'en' ? `Example: ${over} km/h on a ${limit} ${name} for ${secs} seconds is a violation.`
    : `مثال: ${over} كم/س على ${name} حده ${limit} لمدة ${secs} ثانية تُعد مخالفة.`;
}

const num = (v: unknown, d = 0) => { const n = Number(v); return v !== null && v !== '' && Number.isFinite(n) ? n : d; };

export function readReport(value: unknown): Report {
  const v = (value && typeof value === 'object' ? value : {}) as any;
  const findings = (Array.isArray(v.findings) ? v.findings : []).filter((f: any) => f && Number.isInteger(Number(f.id)) && typeof f.started_at === 'string')
    .map((f: any) => ({ id: Number(f.id), trip_id: num(f.trip_id), kind: String(f.kind || 'speeding'), started_at: f.started_at, seconds: num(f.seconds),
      peak_kmh: num(f.peak_kmh), limit_kmh: num(f.limit_kmh), source: ['sign', 'road', 'residential', 'street'].includes(f.source) ? f.source : 'road',
      // trips checked before the map colours said 'residential': a street now
      category: (CLASSES as readonly string[]).includes(f.category) ? f.category : 'street', latitude: Number.isFinite(Number(f.latitude)) && f.latitude !== null ? Number(f.latitude) : null,
      longitude: Number.isFinite(Number(f.longitude)) && f.longitude !== null ? Number(f.longitude) : null, phone_flagged: f.phone_flagged === true,
      mode: String(f.mode || ''), counted: f.counted === true, review: f.review === 'correct' || f.review === 'wrong' ? f.review : null,
      driver: String(f.driver || ''), plate_number: String(f.plate_number || ''), vehicle_class: String(f.vehicle_class || '') }));
  const km = v.km && typeof v.km === 'object' ? v.km : {};
  return { mode: v.mode === 'trial' || v.mode === 'on' ? v.mode : 'off', loaded: v.road_data?.loaded === true, builtAt: String(v.road_data?.built_at || ''),
    trips: num(v.trips), km: { sign: num(km.sign), road: num(km.road), residential: num(km.residential), street: num(km.street), unknown: num(km.unknown) }, findings,
    reviewed: { correct: num(v.reviewed?.correct), wrong: num(v.reviewed?.wrong) }, rules: readRules(v.rules) };
}

/** Share of the driven kilometres whose limit is known (a sign, a road type or a street), as a whole percent. */
export function knownShare(km: Report['km']): number {
  const known = km.sign + km.road + km.residential + km.street;
  const all = known + km.unknown;
  return all > 0 ? Math.round(100 * known / all) : 0;
}

/** Of the findings a manager checked, the share marked wrong (whole percent), or null before any check. */
export function wrongShare(r: Report['reviewed']): number | null {
  const all = r.correct + r.wrong;
  return all ? Math.round(100 * r.wrong / all) : null;
}

const SOURCE: Record<string, [string, string]> = { sign: ['sign on the map', 'لوحة على الخريطة'], road: ['company limit', 'حد الشركة'], residential: ['company limit', 'حد الشركة'], street: ['company limit', 'حد الشركة'] };

export function line(f: Finding, lang: Lang, names: Names = DEFAULT_NAMES): string {
  const en = lang === 'en';
  const what = `${Math.round(f.peak_kmh)} ${en ? 'in' : 'في'} ${f.limit_kmh} ${en ? 'km/h' : 'كم/س'}`;
  return [what, `${roadName(f, lang, names)} (${SOURCE[f.source][en ? 0 : 1]})`, en ? `${f.seconds} s` : `${f.seconds} ث`].join(' · ');
}

export function status(f: Finding, lang: Lang): string {
  const en = lang === 'en';
  if (f.counted) return en ? 'Counted in the score' : 'محسوبة في النقاط';
  if (f.phone_flagged) return en ? 'Already flagged by the company rule' : 'مسجلة بقاعدة الشركة';
  return en ? 'Not in the score (Trial)' : 'خارج النقاط (تجربة)';
}

export function mapLink(f: Finding): string {
  return f.latitude !== null && f.longitude !== null ? `https://www.openstreetmap.org/?mlat=${f.latitude.toFixed(5)}&mlon=${f.longitude.toFixed(5)}#map=17/${f.latitude.toFixed(5)}/${f.longitude.toFixed(5)}` : '';
}

export type Filter = 'all' | 'review' | 'counted';
/** The findings the list shows: all, those nobody has checked yet, or those counted in the score. */
export function shown(findings: Finding[], filter: Filter): Finding[] {
  if (filter === 'review') return findings.filter(f => !f.review);
  if (filter === 'counted') return findings.filter(f => f.counted);
  return findings;
}

/** The company's own name of the road class (Road Speed page, Rules). */
export function roadName(f: Finding, lang: Lang, names: Names = DEFAULT_NAMES): string { return (names[f.category] ?? DEFAULT_NAMES.street)[lang === 'en' ? 'en' : 'ar']; }
export function sourceName(f: Finding, lang: Lang): string {
  return f.source === 'sign' ? (lang === 'en' ? 'speed sign on the map' : 'لوحة سرعة على الخريطة') : (lang === 'en' ? 'company limit' : 'حد الشركة');
}
