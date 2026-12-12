// Vehicle checks (December 2026): trips that started away from where the vehicle was parked, and two phones driving one vehicle at
// once. No imports, so web/tests/vehicleChecks.test.ts runs it with plain Node. The server: backend/app/features/vehicle_checks.py.
export type Lang = 'en' | 'ar';
export type Review = { state: 'fine' | 'investigate'; note: string; by: string; at: string | null } | null;
export type Check = { trip_id: number; kind: 'far_start' | 'two_phones'; started_at: string; driver: string; plate_number: string; other_driver: string;
  distance_m: number | null; overlap_min: number | null; review: Review };

export function readChecks(value: unknown): { checks: Check[]; open: number } {
  const v = (value && typeof value === 'object' ? value : {}) as any;
  const checks = (Array.isArray(v.checks) ? v.checks : []).filter((c: any) => c && Number.isInteger(Number(c.trip_id)) && (c.kind === 'far_start' || c.kind === 'two_phones'))
    .map((c: any) => ({ trip_id: Number(c.trip_id), kind: c.kind, started_at: String(c.started_at || ''), driver: String(c.driver || ''), plate_number: String(c.plate_number || ''),
      other_driver: String(c.other_driver || ''), distance_m: Number.isFinite(Number(c.distance_m)) && c.distance_m !== null ? Number(c.distance_m) : null,
      overlap_min: Number.isFinite(Number(c.overlap_min)) && c.overlap_min !== null ? Number(c.overlap_min) : null,
      review: c.review && (c.review.state === 'fine' || c.review.state === 'investigate') ? { state: c.review.state, note: String(c.review.note || ''), by: String(c.review.by || ''), at: c.review.at || null } : null }));
  return { checks, open: checks.filter((c: Check) => c.review === null).length };
}

function km(m: number, lang: Lang): string { return m >= 1000 ? `${(m / 1000).toFixed(1)} ${lang === 'en' ? 'km' : 'كم'}` : `${m} ${lang === 'en' ? 'm' : 'م'}`; }

export function title(c: Check, lang: Lang): string {
  const en = lang === 'en';
  return c.kind === 'far_start' ? (en ? 'Started away from the vehicle' : 'بدأ بعيداً عن المركبة') : (en ? 'Two phones on one vehicle' : 'هاتفان على مركبة واحدة');
}

export function detail(c: Check, lang: Lang): string {
  const en = lang === 'en';
  if (c.kind === 'far_start') {
    const far = c.distance_m !== null ? km(c.distance_m, lang) : '';
    return en ? `The trip began ${far} from where ${c.plate_number} was last parked${c.other_driver ? ` (by ${c.other_driver})` : ''}.`
      : `بدأت الرحلة على بعد ${far} من آخر مكان وقفت فيه ${c.plate_number}${c.other_driver ? ` (بواسطة ${c.other_driver})` : ''}.`;
  }
  return en ? `${c.other_driver || 'Another driver'} was driving ${c.plate_number} at the same time for ${c.overlap_min ?? '?'} min.`
    : `${c.other_driver || 'سائق آخر'} كان يقود ${c.plate_number} في الوقت نفسه لمدة ${c.overlap_min ?? '?'} دقيقة.`;
}

export function reviewText(r: Review, lang: Lang): string {
  if (!r) return lang === 'en' ? 'Not reviewed' : 'لم تُراجع';
  const what = r.state === 'fine' ? (lang === 'en' ? 'Fine' : 'سليم') : (lang === 'en' ? 'Look into it' : 'يحتاج متابعة');
  return [what, r.by, r.note].filter(Boolean).join(' · ');
}
