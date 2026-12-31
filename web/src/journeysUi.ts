// Journey management, step 1 (31 December 2026): a journey is asked for before the vehicle moves, the server works out its risk,
// and the risk decides who approves it. No imports, so web/tests/journeys.test.ts runs it with plain Node.
// The server decides everything (backend/app/journey_logic.py); this reads its answers, builds what the page sends and says
// which buttons a person gets.
export type Lang = 'en' | 'ar';
export const LEVELS = ['low', 'medium', 'high'] as const;
export type Level = typeof LEVELS[number];
export const ROUTES = ['auto', 'one', 'admin', 'two'] as const;
export type Route = typeof ROUTES[number];
export const GATES = ['documents', 'maintenance', 'driving_hours'] as const;
export type Gate = typeof GATES[number];
export const GATE_MODES = ['block', 'warn', 'off'] as const;
export const ROADS = ['paved', 'unpaved', 'offroad'] as const;
export const WEATHER = ['clear', 'dust', 'fog', 'rain'] as const;
export const CARGO = ['none', 'general', 'hazardous', 'oversize'] as const;
export const GROUPS = ['driver', 'journey', 'vehicle'] as const;
export const STATUSES = ['requested', 'approved', 'in_progress', 'completed', 'rejected', 'cancelled'] as const;
export type Status = typeof STATUSES[number];

export type FactorSetting = { on: boolean; points: number };
export type Settings = { enabled: boolean; self_approval: boolean; night_from_min: number; night_to_min: number; low_score_below: number;
  bands: { medium: number; high: number }; routes: Record<Level, Route>; gates: Record<Gate, string>; factors: Record<string, FactorSetting> };
export type FactorName = { id: string; group: string; en: string; ar: string };
export type SettingsAnswer = { settings: Settings; factors: FactorName[]; maxPoints: number; maxHours: number; maxPassengers: number };
export type Finding = { id: string; detail: unknown };
export type FactorRow = { id: string; group: string; points: number };
export type Assessment = { blocks: Finding[]; warnings: Finding[]; score: number; level: Level; route: Route; steps: number; factors: FactorRow[]; duration_min: number };
export type Approval = { step: number; decision: string; user_id: number | null; user_name: string; user_role: string; note: string; created_at: string };
export type Journey = { id: number; vehicle_id: number; driver_id: number; requested_by: number | null; requested_by_name: string; origin: string;
  destination: string; purpose: string; planned_start: string; planned_end: string; road: string; weather: string; no_coverage: boolean;
  passengers: number; cargo: string; risk_score: number; risk_level: Level; approval_route: Route; steps_needed: number; steps_done: number;
  status: Status; decided_at: string | null; started_at: string | null; completed_at: string | null; closing_note: string; created_at: string;
  plate_number: string; vehicle_class: string; driver_name: string; factors: FactorRow[]; warnings: Finding[]; approvals?: Approval[] };
export type List = { enabled: boolean; selfApproval: boolean; waiting: number; journeys: Journey[] };
export type Form = { vehicle_id: string; driver_id: string; origin: string; destination: string; purpose: string; start: string; end: string;
  road: string; weather: string; no_coverage: boolean; passengers: string; cargo: string };

export const LEVEL_TEXT: Record<Level, [string, string]> = { low: ['Low', 'منخفض'], medium: ['Medium', 'متوسط'], high: ['High', 'مرتفع'] };
export const ROUTE_TEXT: Record<Route, [string, string]> = { auto: ['Approved automatically', 'اعتماد تلقائي'], one: ['One manager', 'مدير واحد'],
  admin: ['The company admin', 'مدير الشركة'], two: ['A manager, then the company admin', 'مدير ثم مدير الشركة'] };
export const STATUS_TEXT: Record<Status, [string, string]> = { requested: ['Waiting for approval', 'بانتظار الاعتماد'], approved: ['Approved', 'معتمدة'],
  in_progress: ['In progress', 'في الطريق'], completed: ['Completed', 'مكتملة'], rejected: ['Rejected', 'مرفوضة'], cancelled: ['Cancelled', 'ملغاة'] };
export const GROUP_TEXT: Record<string, [string, string]> = { driver: ['Driver', 'السائق'], journey: ['Journey', 'الرحلة'], vehicle: ['Vehicle and load', 'المركبة والحمولة'] };
export const GATE_TEXT: Record<Gate, [string, string]> = { documents: ['Expired documents', 'مستندات منتهية'], maintenance: ['Overdue service', 'صيانة متأخرة'],
  driving_hours: ['Longer than the daily driving limit', 'أطول من حد القيادة اليومي'] };
export const MODE_TEXT: Record<string, [string, string]> = { block: ['Block the journey', 'منع الرحلة'], warn: ['Warn the approver', 'تنبيه المعتمِد'], off: ['Off', 'متوقف'] };
export const ROAD_TEXT: Record<string, [string, string]> = { paved: ['Paved road', 'طريق معبد'], unpaved: ['Unpaved road', 'طريق غير معبد'], offroad: ['Off-road or desert', 'خارج الطرق أو صحراء'] };
export const WEATHER_TEXT: Record<string, [string, string]> = { clear: ['Clear', 'صافٍ'], dust: ['Dust', 'غبار'], fog: ['Fog', 'ضباب'], rain: ['Rain', 'مطر'] };
export const CARGO_TEXT: Record<string, [string, string]> = { none: ['No load', 'بلا حمولة'], general: ['General load', 'حمولة عامة'], hazardous: ['Hazardous load', 'حمولة خطرة'],
  oversize: ['Oversize load', 'حمولة زائدة الأبعاد'] };
export const DOCUMENT_TEXT: Record<string, [string, string]> = { mvpi: ['periodic inspection', 'الفحص الدوري'], insurance: ['insurance', 'التأمين'],
  registration: ['registration', 'الاستمارة'], licence: ['driving licence', 'رخصة القيادة'], iqama: ['Iqama', 'الإقامة'] };
const VEHICLE_STATUS_TEXT: Record<string, [string, string]> = { parked: ['Parked (no driver is linked to it)', 'متوقفة (لا سائق مرتبط بها)'], in_workshop: ['In the workshop', 'في الورشة'],
  accident: ['Accident', 'حادث'] };

const pick = (pair: [string, string] | undefined, lang: Lang, fallback: string) => pair ? pair[lang === 'en' ? 0 : 1] : fallback;

/** A block or a warning in words. */
export function findingText(f: Finding, lang: Lang): string {
  const en = lang === 'en';
  switch (f.id) {
    case 'driver_passenger': return en ? 'This account is a passenger, not a driver' : 'هذا الحساب راكب وليس سائقاً';
    case 'driver_inactive': return en ? 'The driver is not active' : 'السائق غير نشط';
    case 'vehicle_not_active': return (en ? 'The vehicle is not Active: ' : 'المركبة ليست نشطة: ') + pick(VEHICLE_STATUS_TEXT[String(f.detail)], lang, String(f.detail ?? ''));
    case 'driver_busy': return en ? 'The driver has another journey at this time' : 'للسائق رحلة أخرى في هذا الوقت';
    case 'vehicle_busy': return en ? 'The vehicle has another journey at this time' : 'للمركبة رحلة أخرى في هذا الوقت';
    case 'documents': {
      const kinds = Array.isArray(f.detail) ? f.detail.map(k => pick(DOCUMENT_TEXT[String(k)], lang, String(k))).join(en ? ', ' : '، ') : '';
      return (en ? 'Expired: ' : 'منتهية: ') + kinds;
    }
    case 'maintenance': return en ? 'The vehicle has an overdue service' : 'للمركبة صيانة متأخرة';
    case 'driving_hours': return en ? `Longer than the daily driving limit (${hm(Number(f.detail) || 0, lang)})` : `أطول من حد القيادة اليومي (${hm(Number(f.detail) || 0, lang)})`;
    case 'not_assigned': return en ? 'This driver is not the one linked to the vehicle' : 'هذا السائق ليس المرتبط بالمركبة';
    default: return f.id;
  }
}

export function hm(minutes: number, lang: Lang): string {
  const whole = Math.max(0, Math.round(minutes)), h = Math.floor(whole / 60), m = whole % 60;
  if (lang === 'en') return h ? (m ? `${h} h ${m} min` : `${h} h`) : `${m} min`;
  return h ? (m ? `${h} س ${m} د` : `${h} س`) : `${m} د`;
}

/** Minutes of the day as the text of a time input, and back (null when the text is not a time). */
export function clock(minutes: number): string {
  const whole = ((Math.round(minutes) % 1440) + 1440) % 1440;
  return String(Math.floor(whole / 60)).padStart(2, '0') + ':' + String(whole % 60).padStart(2, '0');
}
export function minutesOf(text: string): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec(text.trim());
  if (!m) return null;
  const h = Number(m[1]), min = Number(m[2]);
  return h < 24 && min < 60 ? h * 60 + min : null;
}

export function when(iso: string | null, lang: Lang): string {
  if (!iso) return '–';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '–';
  return d.toLocaleString(lang === 'en' ? 'en-GB' : 'ar-SA-u-ca-gregory-nu-latn', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Riyadh' });
}

const num = (v: unknown, fallback = 0) => typeof v === 'number' && Number.isFinite(v) ? v : fallback;
const str = (v: unknown) => typeof v === 'string' ? v : '';
const oneOf = <T extends string>(v: unknown, all: readonly T[], fallback: T): T => all.includes(v as T) ? v as T : fallback;
const findings = (v: unknown): Finding[] => Array.isArray(v) ? v.filter(f => f && typeof f.id === 'string').map(f => ({ id: f.id, detail: f.detail ?? null })) : [];
const factorRows = (v: unknown): FactorRow[] => Array.isArray(v) ? v.filter(f => f && typeof f.id === 'string').map(f => ({ id: f.id, group: str(f.group), points: num(f.points) })) : [];

export function readSettings(raw: any): SettingsAnswer {
  const s = raw?.settings ?? {};
  const names: FactorName[] = Array.isArray(raw?.factors) ? raw.factors.filter((f: any) => f && typeof f.id === 'string').map((f: any) => ({ id: f.id, group: str(f.group), en: str(f.en) || f.id, ar: str(f.ar) || f.id })) : [];
  const factors: Record<string, FactorSetting> = {};
  for (const f of names) factors[f.id] = { on: s.factors?.[f.id]?.on !== false, points: num(s.factors?.[f.id]?.points) };
  return {
    settings: { enabled: s.enabled === true, self_approval: s.self_approval === true, night_from_min: num(s.night_from_min, 1140), night_to_min: num(s.night_to_min, 300),
      low_score_below: num(s.low_score_below, 80), bands: { medium: num(s.bands?.medium, 20), high: num(s.bands?.high, 45) },
      routes: { low: oneOf(s.routes?.low, ROUTES, 'auto'), medium: oneOf(s.routes?.medium, ROUTES, 'one'), high: oneOf(s.routes?.high, ROUTES, 'two') },
      gates: { documents: oneOf(s.gates?.documents, GATE_MODES, 'block'), maintenance: oneOf(s.gates?.maintenance, GATE_MODES, 'warn'), driving_hours: oneOf(s.gates?.driving_hours, GATE_MODES, 'warn') },
      factors },
    factors: names, maxPoints: num(raw?.max_points, 100), maxHours: num(raw?.max_hours, 72), maxPassengers: num(raw?.max_passengers, 80),
  };
}

export function readJourney(j: any): Journey {
  return { id: num(j?.id), vehicle_id: num(j?.vehicle_id), driver_id: num(j?.driver_id), requested_by: typeof j?.requested_by === 'number' ? j.requested_by : null,
    requested_by_name: str(j?.requested_by_name), origin: str(j?.origin), destination: str(j?.destination), purpose: str(j?.purpose),
    planned_start: str(j?.planned_start), planned_end: str(j?.planned_end), road: str(j?.road), weather: str(j?.weather), no_coverage: j?.no_coverage === true,
    passengers: num(j?.passengers), cargo: str(j?.cargo), risk_score: num(j?.risk_score), risk_level: oneOf(j?.risk_level, LEVELS, 'low'),
    approval_route: oneOf(j?.approval_route, ROUTES, 'auto'), steps_needed: num(j?.steps_needed), steps_done: num(j?.steps_done),
    status: oneOf(j?.status, STATUSES, 'requested'), decided_at: j?.decided_at || null, started_at: j?.started_at || null, completed_at: j?.completed_at || null,
    closing_note: str(j?.closing_note), created_at: str(j?.created_at), plate_number: str(j?.plate_number), vehicle_class: str(j?.vehicle_class),
    driver_name: str(j?.driver_name), factors: factorRows(j?.factors), warnings: findings(j?.warnings),
    approvals: Array.isArray(j?.approvals) ? j.approvals.map((a: any) => ({ step: num(a?.step), decision: str(a?.decision), user_id: typeof a?.user_id === 'number' ? a.user_id : null,
      user_name: str(a?.user_name), user_role: str(a?.user_role), note: str(a?.note), created_at: str(a?.created_at) })) : undefined };
}

export function readList(raw: any): List {
  return { enabled: raw?.enabled === true, selfApproval: raw?.self_approval === true, waiting: num(raw?.waiting),
    journeys: Array.isArray(raw?.journeys) ? raw.journeys.filter((j: any) => j && typeof j.id === 'number').map(readJourney) : [] };
}

export function readAssessment(raw: any): Assessment {
  return { blocks: findings(raw?.blocks), warnings: findings(raw?.warnings), score: num(raw?.score), level: oneOf(raw?.level, LEVELS, 'low'),
    route: oneOf(raw?.route, ROUTES, 'auto'), steps: num(raw?.steps), factors: factorRows(raw?.factors), duration_min: num(raw?.duration_min) };
}

export function summary(list: List) {
  const count = (s: Status) => list.journeys.filter(j => j.status === s).length;
  return { waiting: count('requested'), approved: count('approved'), moving: count('in_progress') };
}

// ---- the request form ---------------------------------------------------------------------------------------------------------

export function emptyForm(): Form {
  return { vehicle_id: '', driver_id: '', origin: '', destination: '', purpose: '', start: '', end: '', road: 'paved', weather: 'clear', no_coverage: false, passengers: '0', cargo: 'none' };
}

/** What stops the form from being sent, in words, or '' . `now` and the two times are in milliseconds. */
export function formProblem(form: Form, lang: Lang, now: number, maxHours = 72, maxPassengers = 80): string {
  const en = lang === 'en';
  if (!form.vehicle_id) return en ? 'Choose a vehicle' : 'اختر المركبة';
  if (!form.driver_id) return en ? 'Choose a driver' : 'اختر السائق';
  if (!form.origin.trim()) return en ? 'Write where the journey starts' : 'اكتب مكان الانطلاق';
  if (!form.destination.trim()) return en ? 'Write where the journey ends' : 'اكتب الوجهة';
  const start = Date.parse(form.start), end = Date.parse(form.end);
  if (Number.isNaN(start)) return en ? 'Choose the departure time' : 'اختر وقت الانطلاق';
  if (Number.isNaN(end)) return en ? 'Choose the arrival time' : 'اختر وقت الوصول';
  if (end <= start) return en ? 'The arrival must be after the departure' : 'يجب أن يكون الوصول بعد الانطلاق';
  if (end - start > maxHours * 3_600_000) return en ? `A journey is at most ${maxHours} hours` : `أقصى مدة للرحلة ${maxHours} ساعة`;
  if (start < now - 15 * 60_000) return en ? 'The departure time has passed' : 'وقت الانطلاق مضى';
  const passengers = Number(form.passengers);
  if (!/^\d+$/.test(form.passengers.trim()) || passengers > maxPassengers) return en ? `Passengers: a whole number up to ${maxPassengers}` : `الركاب: عدد صحيح حتى ${maxPassengers}`;
  return '';
}

export function planBody(companyId: string, form: Form) {
  return { ...(companyId ? { company_id: Number(companyId) } : {}), vehicle_id: Number(form.vehicle_id), driver_id: Number(form.driver_id),
    origin: form.origin.trim(), destination: form.destination.trim(), purpose: form.purpose.trim(),
    planned_start: new Date(form.start).toISOString(), planned_end: new Date(form.end).toISOString(),
    road: form.road, weather: form.weather, no_coverage: form.no_coverage, passengers: Number(form.passengers), cargo: form.cargo };
}

// ---- the rules ----------------------------------------------------------------------------------------------------------------

export function settingsProblem(s: Settings, lang: Lang, maxPoints = 100): string {
  const en = lang === 'en';
  const whole = (v: number, low: number, high: number) => Number.isInteger(v) && v >= low && v <= high;
  if (!whole(s.bands.medium, 1, 1000) || !whole(s.bands.high, 1, 1000)) return en ? 'Risk limits are whole numbers from 1 to 1000' : 'حدود الخطر أعداد صحيحة من 1 إلى 1000';
  if (s.bands.high <= s.bands.medium) return en ? 'The high limit must be above the medium limit' : 'يجب أن يكون حد المرتفع أعلى من حد المتوسط';
  if (!whole(s.low_score_below, 0, 100)) return en ? 'The low score limit is 0 to 100' : 'حد الدرجة المنخفضة من 0 إلى 100';
  if (s.night_from_min === s.night_to_min) return en ? 'Night must have a start and a different end' : 'يجب أن يكون لليل بداية ونهاية مختلفتان';
  for (const f of Object.values(s.factors)) if (!whole(f.points, 0, maxPoints)) return en ? `Points are whole numbers from 0 to ${maxPoints}` : `النقاط أعداد صحيحة من 0 إلى ${maxPoints}`;
  return '';
}

export function settingsBody(companyId: string, s: Settings) {
  return { ...(companyId ? { company_id: Number(companyId) } : {}), settings: s };
}

// ---- who gets which button ----------------------------------------------------------------------------------------------------

export type Person = { role: string; id: number; canManage: boolean };
const MANAGERS = ['super_admin', 'company_admin', 'fleet_manager'], ADMINS = ['super_admin', 'company_admin'];

/** Why this person cannot decide the journey's next step, or '' (the same rule as the server's `decide_problem`). */
export function decideProblem(j: Journey, who: Person, selfApproval: boolean, lang: Lang, approvedBy: (number | null)[] = []): string {
  const en = lang === 'en';
  if (j.status !== 'requested') return en ? 'This journey is not waiting for approval' : 'هذه الرحلة ليست بانتظار الاعتماد';
  const needsAdmin = j.approval_route === 'admin' || (j.approval_route === 'two' && j.steps_done + 1 === 2);
  if (!who.canManage || !(needsAdmin ? ADMINS : MANAGERS).includes(who.role)) return needsAdmin ? (en ? 'This step is for the company admin' : 'هذه الخطوة لمدير الشركة') : (en ? 'Only a manager approves a journey' : 'المدير فقط يعتمد الرحلة');
  if (who.role !== 'super_admin' && !selfApproval && j.requested_by !== null && j.requested_by === who.id) return en ? 'You asked for this journey. Someone else approves it.' : 'أنت من طلب هذه الرحلة، ويعتمدها شخص آخر.';
  if (approvedBy.includes(who.id)) return en ? 'You approved the first step. Someone else approves the second.' : 'اعتمدتَ الخطوة الأولى، ويعتمد الثانية شخص آخر.';
  return '';
}

export function actions(j: Journey, who: Person): { cancel: boolean; start: boolean; complete: boolean } {
  const manager = who.canManage && MANAGERS.includes(who.role);
  return { cancel: manager && (j.status === 'requested' || j.status === 'approved'), start: manager && j.status === 'approved', complete: manager && j.status === 'in_progress' };
}

export function stepText(j: Journey, lang: Lang): string {
  if (j.steps_needed === 0) return ROUTE_TEXT.auto[lang === 'en' ? 0 : 1];
  return lang === 'en' ? `${j.steps_done} of ${j.steps_needed} approvals` : `${j.steps_done} من ${j.steps_needed} اعتمادات`;
}
