// One look for each kind of violation, everywhere it is shown: on the Live and Historical maps, in lists and on timelines (December
// 2026). Each kind has its own SHAPE as well as its own colour, so it is recognised without relying on colour, and a severe event is
// larger with a second ring. No imports on purpose: the map frames embed these strings and web/tests/event_marks.test.ts runs it in Node.

export type MarkGroup = 'speeding' | 'braking' | 'acceleration' | 'cornering' | 'geofence' | 'phone' | 'other';

export const MARK_GROUPS: MarkGroup[] = ['speeding', 'braking', 'acceleration', 'cornering', 'geofence', 'phone', 'other'];

// shape: the outline, in a 28 x 28 box. glyph: what is drawn in white on it.
export const MARKS: Record<MarkGroup, { color: string; en: string; ar: string; shape: string; glyph: string }> = {
  // a speed-limit sign: white disc with a thick ring
  speeding: { color: '#ea580c', en: 'Speeding', ar: 'تجاوز السرعة',
    shape: '<circle cx="14" cy="14" r="11" fill="#fff" stroke="COLOR" stroke-width="4.5"/>',
    glyph: '<path d="M14 14 L18.5 9.5" stroke="COLOR" stroke-width="2.6" stroke-linecap="round"/><circle cx="14" cy="14" r="2" fill="COLOR"/>' },
  // a stop sign
  braking: { color: '#dc2626', en: 'Harsh braking', ar: 'فرملة حادة',
    shape: '<polygon points="9,2 19,2 26,9 26,19 19,26 9,26 2,19 2,9" fill="COLOR" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>',
    glyph: '<rect x="8" y="12" width="12" height="4" rx="1" fill="#fff"/>' },
  // a triangle pointing forward, with a double arrow
  acceleration: { color: '#7c3aed', en: 'Harsh acceleration', ar: 'تسارع حاد',
    shape: '<polygon points="14,2 26.5,25 1.5,25" fill="COLOR" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>',
    glyph: '<path d="M10 17 L14 13 L18 17 M10 22 L14 18 L18 22" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>' },
  // a diamond road sign with a bend
  cornering: { color: '#d97706', en: 'Harsh cornering', ar: 'انعطاف حاد',
    shape: '<polygon points="14,1.5 26.5,14 14,26.5 1.5,14" fill="COLOR" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>',
    glyph: '<path d="M10 19 V14 a4 4 0 0 1 4 -4 H18 M15.5 7.5 L18 10 L15.5 12.5" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>' },
  // a hexagon with a boundary line
  geofence: { color: '#0d9488', en: 'Geofence', ar: 'منطقة جغرافية',
    shape: '<polygon points="8,2.5 20,2.5 26.5,14 20,25.5 8,25.5 1.5,14" fill="COLOR" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>',
    glyph: '<circle cx="14" cy="14" r="5" fill="none" stroke="#fff" stroke-width="2.2" stroke-dasharray="3 2.2"/>' },
  // a rounded square with a handset
  phone: { color: '#2563eb', en: 'Phone use', ar: 'استخدام الهاتف',
    shape: '<rect x="2.5" y="2.5" width="23" height="23" rx="6" fill="COLOR" stroke="#fff" stroke-width="2"/>',
    glyph: '<rect x="10" y="7" width="8" height="14" rx="2" fill="none" stroke="#fff" stroke-width="2.2"/><circle cx="14" cy="18" r="1" fill="#fff"/>' },
  other: { color: '#64748b', en: 'Other event', ar: 'حدث آخر',
    shape: '<circle cx="14" cy="14" r="11" fill="COLOR" stroke="#fff" stroke-width="2"/>',
    glyph: '<rect x="12.8" y="8" width="2.4" height="8" rx="1" fill="#fff"/><circle cx="14" cy="19.5" r="1.5" fill="#fff"/>' },
};

// Which look an event type gets, and whether it is the severe form ("excessive ...", a restricted zone).
export function markOf(type: string): { group: MarkGroup; severe: boolean } {
  const t = String(type || '').toLowerCase();
  const severe = t.startsWith('excessive_') || t === 'geofence_restricted';
  const base = t.replace(/^excessive_/, '');
  const group: MarkGroup = base.startsWith('speeding') ? 'speeding'
    : base === 'harsh_braking' ? 'braking'
    : base === 'harsh_acceleration' ? 'acceleration'
    : base === 'harsh_cornering' ? 'cornering'
    : base.startsWith('geofence') ? 'geofence'
    : (base.includes('camera') || base.includes('call') || base.includes('phone')) ? 'phone'
    : 'other';
  return { group, severe };
}

// The mark as an SVG string. A severe one is drawn a quarter larger with a ring of its colour around it.
export function markSvg(group: MarkGroup, severe = false, size = 24): string {
  const m = MARKS[group] || MARKS.other;
  const px = Math.round(severe ? size * 1.25 : size);
  const ring = severe ? `<circle cx="14" cy="14" r="15.5" fill="none" stroke="${m.color}" stroke-width="2"/>` : '';
  const box = severe ? '-3 -3 34 34' : '0 0 28 28';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${px}" height="${px}" viewBox="${box}" aria-hidden="true">${ring}${(m.shape + m.glyph).split('COLOR').join(m.color)}</svg>`;
}

// What the map frames embed: every mark ready-made, by group, normal and severe.
export function markTable(size = 24): Record<string, { color: string; normal: string; severe: string; size: number; severeSize: number }> {
  const table: Record<string, { color: string; normal: string; severe: string; size: number; severeSize: number }> = {};
  for (const g of MARK_GROUPS) table[g] = { color: MARKS[g].color, normal: markSvg(g, false, size), severe: markSvg(g, true, size), size, severeSize: Math.round(size * 1.25) };
  return table;
}

// A point event of a speeding session ("speeding for 40 s") repeats the speeding event beside it: it is counted, not pinned.
export function isSessionEvent(type: string): boolean { return /_session$/.test(String(type || '')); }

type RoutePointLike = { latitude: number; longitude: number; speed_kmh?: number | null; recorded_at?: string | null };
type ViolationLike = { type: string; value: number; recorded_at: string };

// Speeding is a stretch of road, not a place: for each speeding event, the run of route points around its time that were driven at
// 95 % of the event's speed or more (at most three minutes each way). Stretches that touch are joined. Each has its top speed.
export function speedingStretches(points: RoutePointLike[], violations: ViolationLike[]): { path: [number, number][]; top: number; severe: boolean }[] {
  const timed = points.map((p, i) => ({ i, ms: Date.parse(p.recorded_at || ''), speed: p.speed_kmh ?? null })).filter(p => Number.isFinite(p.ms));
  if (timed.length < 2) return [];
  const runs: { from: number; to: number; severe: boolean }[] = [];
  for (const v of violations) {
    const mark = markOf(v.type);
    if (mark.group !== 'speeding' || isSessionEvent(v.type) || !(v.value > 0)) continue;
    const at = Date.parse(v.recorded_at);
    if (!Number.isFinite(at)) continue;
    let near = 0;
    for (let k = 1; k < timed.length; k++) if (Math.abs(timed[k].ms - at) < Math.abs(timed[near].ms - at)) near = k;
    if (Math.abs(timed[near].ms - at) > 30000) continue;   // the trip has no point near this event
    if ((timed[near].speed ?? 0) < v.value * 0.8) continue;   // the route does not show that speed there: the event keeps its pin
    const fast = (k: number) => (timed[k].speed ?? 0) >= v.value * 0.95 && Math.abs(timed[k].ms - at) <= 180000;
    let from = near, to = near;
    while (from > 0 && fast(from - 1)) from--;
    while (to < timed.length - 1 && fast(to + 1)) to++;
    if (to === from) { if (to < timed.length - 1) to++; else from--; }   // one point: still a visible piece of road
    runs.push({ from, to, severe: mark.severe });
  }
  runs.sort((a, b) => a.from - b.from);
  const joined: { from: number; to: number; severe: boolean }[] = [];
  for (const r of runs) {
    const last = joined[joined.length - 1];
    if (last && r.from <= last.to) { last.to = Math.max(last.to, r.to); last.severe = last.severe || r.severe; } else joined.push({ ...r });
  }
  return joined.map(r => {
    const part = timed.slice(r.from, r.to + 1);
    return { path: part.map(p => [points[p.i].latitude, points[p.i].longitude] as [number, number]), top: Math.max(...part.map(p => p.speed ?? 0)), severe: r.severe };
  });
}

// How many events of each group, for the legend ("Braking 3"). Session events are left out.
export function countByGroup(types: string[]): Record<MarkGroup, number> {
  const counts = { speeding: 0, braking: 0, acceleration: 0, cornering: 0, geofence: 0, phone: 0, other: 0 } as Record<MarkGroup, number>;
  for (const t of types) if (!isSessionEvent(t)) counts[markOf(t).group]++;
  return counts;
}
