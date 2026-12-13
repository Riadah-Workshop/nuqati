// Speeding by the road's own limit (December 2026): what the Road Speed page reads and shows. No imports, so
// web/tests/roadSpeed.test.ts runs it with plain Node. The server: backend/app/features/road_speed.py.
export type Lang = 'en' | 'ar';
export type Finding = { id: number; trip_id: number; kind: string; started_at: string; seconds: number; peak_kmh: number; limit_kmh: number;
  source: 'sign' | 'road' | 'street'; category: 'street' | 'main' | 'highway'; latitude: number | null; longitude: number | null;
  phone_flagged: boolean; mode: string; counted: boolean; review: 'correct' | 'wrong' | null; driver: string; plate_number: string; vehicle_class: string };
export type Report = { mode: 'off' | 'trial' | 'on'; loaded: boolean; builtAt: string; trips: number;
  km: { sign: number; road: number; street: number; unknown: number }; findings: Finding[]; reviewed: { correct: number; wrong: number } };

const num = (v: unknown, d = 0) => { const n = Number(v); return v !== null && v !== '' && Number.isFinite(n) ? n : d; };

export function readReport(value: unknown): Report {
  const v = (value && typeof value === 'object' ? value : {}) as any;
  const findings = (Array.isArray(v.findings) ? v.findings : []).filter((f: any) => f && Number.isInteger(Number(f.id)) && typeof f.started_at === 'string')
    .map((f: any) => ({ id: Number(f.id), trip_id: num(f.trip_id), kind: String(f.kind || 'speeding'), started_at: f.started_at, seconds: num(f.seconds),
      peak_kmh: num(f.peak_kmh), limit_kmh: num(f.limit_kmh), source: ['sign', 'road', 'street'].includes(f.source) ? f.source : 'road',
      category: ['street', 'main', 'highway'].includes(f.category) ? f.category : 'street', latitude: Number.isFinite(Number(f.latitude)) && f.latitude !== null ? Number(f.latitude) : null,
      longitude: Number.isFinite(Number(f.longitude)) && f.longitude !== null ? Number(f.longitude) : null, phone_flagged: f.phone_flagged === true,
      mode: String(f.mode || ''), counted: f.counted === true, review: f.review === 'correct' || f.review === 'wrong' ? f.review : null,
      driver: String(f.driver || ''), plate_number: String(f.plate_number || ''), vehicle_class: String(f.vehicle_class || '') }));
  const km = v.km && typeof v.km === 'object' ? v.km : {};
  return { mode: v.mode === 'trial' || v.mode === 'on' ? v.mode : 'off', loaded: v.road_data?.loaded === true, builtAt: String(v.road_data?.built_at || ''),
    trips: num(v.trips), km: { sign: num(km.sign), road: num(km.road), street: num(km.street), unknown: num(km.unknown) }, findings,
    reviewed: { correct: num(v.reviewed?.correct), wrong: num(v.reviewed?.wrong) } };
}

/** Share of the driven kilometres whose limit is known (a sign, a road type or a street), as a whole percent. */
export function knownShare(km: Report['km']): number {
  const all = km.sign + km.road + km.street + km.unknown;
  return all > 0 ? Math.round(100 * (km.sign + km.road + km.street) / all) : 0;
}

/** Of the findings a manager checked, the share marked wrong (whole percent), or null before any check. */
export function wrongShare(r: Report['reviewed']): number | null {
  const all = r.correct + r.wrong;
  return all ? Math.round(100 * r.wrong / all) : null;
}

const ROAD: Record<string, [string, string]> = { street: ['Street', 'شارع'], main: ['Main road', 'طريق رئيسي'], highway: ['Highway', 'طريق سريع'] };
const SOURCE: Record<string, [string, string]> = { sign: ['sign on the map', 'لوحة على الخريطة'], road: ['road type', 'نوع الطريق'], street: ['street', 'شارع'] };

export function line(f: Finding, lang: Lang): string {
  const en = lang === 'en';
  const what = `${Math.round(f.peak_kmh)} ${en ? 'in' : 'في'} ${f.limit_kmh} ${en ? 'km/h' : 'كم/س'}`;
  return [what, `${ROAD[f.category][en ? 0 : 1]} (${SOURCE[f.source][en ? 0 : 1]})`, en ? `${f.seconds} s` : `${f.seconds} ث`].join(' · ');
}

export function status(f: Finding, lang: Lang): string {
  const en = lang === 'en';
  if (f.counted) return en ? 'Counted in the score' : 'محسوبة في النقاط';
  if (f.phone_flagged) return en ? 'Already flagged by the company rule' : 'مسجلة بقاعدة الشركة';
  return en ? 'Trial only' : 'تجربة فقط';
}

export function mapLink(f: Finding): string {
  return f.latitude !== null && f.longitude !== null ? `https://www.openstreetmap.org/?mlat=${f.latitude.toFixed(5)}&mlon=${f.longitude.toFixed(5)}#map=17/${f.latitude.toFixed(5)}/${f.longitude.toFixed(5)}` : '';
}
