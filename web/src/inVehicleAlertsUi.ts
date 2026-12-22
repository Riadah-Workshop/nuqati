// In-vehicle alerts (the owner, 19 December 2026): a buzzer or a spoken warning on the driver's phone, chosen per event, beside
// it: how, after how many seconds, for how long, repeated or not, and for speeding from which speed. The server checks and keeps
// them (backend/app/in_vehicle_alerts_logic.py); this file decides what the screen shows (tests/inVehicleAlerts.test.ts).
export type Lang = 'en' | 'ar';
export type Mode = 'off' | 'buzzer' | 'voice' | 'both';
export type AlertOne = { mode: Mode; delay_s: number; duration_s: number; repeat: boolean; repeat_every_s: number; min_speed_kmh: number | null };
export type AlertList = Record<string, AlertOne>;

export const KINDS = ['speeding', 'excessive_speeding', 'road_speeding', 'road_limit_change', 'phone_use', 'harsh_braking', 'harsh_acceleration', 'harsh_cornering'] as const;
export const LASTING = ['speeding', 'excessive_speeding', 'road_speeding', 'phone_use'];
export const SPEED_KINDS = ['speeding', 'excessive_speeding', 'road_speeding'];
export const MODES: Mode[] = ['off', 'buzzer', 'voice', 'both'];
export const DEFAULT: AlertOne = { mode: 'off', delay_s: 10, duration_s: 5, repeat: true, repeat_every_s: 10, min_speed_kmh: null };
// Entering a slower road or a turn (the owner, 23 December 2026): a reminder, so it sounds at once unless changed.
export const KIND_DEFAULT: Record<string, Partial<AlertOne>> = { road_limit_change: { delay_s: 0 } };
/** The sentence as the driver hears it, with an example number where the phone puts the road's limit. */
export const spoken = (words: string, exampleKmh = 80) => words.replace('{limit}', String(exampleKmh));

const KIND_WORDS: Record<string, [string, string]> = {
  speeding: ['Speeding', 'تجاوز السرعة'],
  excessive_speeding: ['Excessive speeding', 'تجاوز السرعة الشديد'],
  road_speeding: ["Over the road's limit", 'تجاوز حد سرعة الطريق'],
  road_limit_change: ['Entering a slower road or a turn', 'دخول شارع أقل سرعة أو منعطف'],
  phone_use: ['Phone use while driving', 'استخدام الجوال أثناء القيادة'],
  harsh_braking: ['Harsh braking', 'فرملة حادة'],
  harsh_acceleration: ['Harsh acceleration', 'تسارع حاد'],
  harsh_cornering: ['Harsh cornering', 'انعطاف حاد'],
};
const MODE_WORDS: Record<Mode, [string, string]> = {
  off: ['Off', 'مطفأ'], buzzer: ['Buzzer', 'بزر'], voice: ['Voice', 'صوت يتكلم'], both: ['Buzzer + voice', 'بزر + صوت'],
};

export const kindText = (kind: string, lang: Lang) => (KIND_WORDS[kind] || [kind, kind])[lang === 'ar' ? 1 : 0];
export const modeText = (mode: Mode, lang: Lang) => MODE_WORDS[mode][lang === 'ar' ? 1 : 0];

/** The whole list for the editor: what is saved, every other event off with the owner's defaults. */
export function fullList(saved: Partial<AlertList> | null | undefined): AlertList {
  const out: AlertList = {};
  for (const kind of KINDS) out[kind] = { ...DEFAULT, ...(KIND_DEFAULT[kind] || {}), repeat: LASTING.includes(kind), ...(saved?.[kind] || {}) };
  return out;
}

/** One line for a level's card: what sounds. */
export function summary(list: Partial<AlertList> | null | undefined, lang: Lang): string {
  const on = KINDS.filter(kind => list?.[kind] && list[kind]!.mode !== 'off');
  if (!on.length) return lang === 'ar' ? 'لا شيء يصدر صوتاً' : 'Nothing sounds';
  return on.map(kind => `${kindText(kind, lang)}: ${modeText(list![kind]!.mode, lang)}`).join(' · ');
}

/** Why this list cannot be saved, or ''. The same limits as the server. */
export function listProblem(list: AlertList, lang: Lang): string {
  const ar = lang === 'ar';
  for (const kind of KINDS) {
    const one = list[kind];
    if (one.mode === 'off') continue;
    const name = kindText(kind, lang);
    if (!Number.isFinite(one.delay_s) || one.delay_s < 0 || one.delay_s > 120) return ar ? `${name}: التأخير من 0 إلى 120 ثانية` : `${name}: delay 0 to 120 seconds`;
    if (!Number.isFinite(one.duration_s) || one.duration_s < 1 || one.duration_s > 30) return ar ? `${name}: المدة من 1 إلى 30 ثانية` : `${name}: duration 1 to 30 seconds`;
    if (LASTING.includes(kind) && one.repeat) {
      if (!Number.isFinite(one.repeat_every_s) || one.repeat_every_s < 5 || one.repeat_every_s > 300) return ar ? `${name}: التكرار كل 5 إلى 300 ثانية` : `${name}: repeat every 5 to 300 seconds`;
      if (one.repeat_every_s < one.duration_s) return ar ? `${name}: التكرار يجب ألا يقل عن المدة` : `${name}: repeat every must be at least the duration`;
    }
    if (one.min_speed_kmh !== null && (!Number.isFinite(one.min_speed_kmh) || one.min_speed_kmh < 20 || one.min_speed_kmh > 250))
      return ar ? `${name}: السرعة من 20 إلى 250 كم/س` : `${name}: speed 20 to 250 km/h`;
  }
  return '';
}

/** What is sent: the events that sound with their settings (the server keeps the rest off). */
export function toSave(list: AlertList): Record<string, AlertOne> {
  const out: Record<string, AlertOne> = {};
  for (const kind of KINDS) {
    const one = list[kind];
    out[kind] = { ...one, repeat: LASTING.includes(kind) ? one.repeat : false, min_speed_kmh: SPEED_KINDS.includes(kind) ? one.min_speed_kmh : null };
  }
  return out;
}

export const sourceText = (source: string, lang: Lang) => ({
  vehicle: ['Its own', 'خاص بها'], group: ['Its group', 'مجموعتها'], class: ['Its class', 'فئتها'], company: ['Company', 'الشركة'], none: ['Nothing chosen', 'لم يُختر شيء'],
} as Record<string, [string, string]>)[source]?.[lang === 'ar' ? 1 : 0] ?? source;
