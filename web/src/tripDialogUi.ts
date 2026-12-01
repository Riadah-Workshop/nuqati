// Pure helpers for the trip list and the trip dialog (src/TripDialog.tsx and the trips table of Historical tracking).
// No imports on purpose: web/tests/trip_dialog.test.ts runs this file with plain Node, so what a manager reads in the dialog
// (the timeline, the units, the order of trips, the next/previous trip) is tested in CI.

export type Lang = 'en' | 'ar';

export type TripLike = {
  id: number;
  started_at: string;
  ended_at?: string | null;
  status?: string;
  distance_km?: number | null;
  max_speed_kmh?: number | null;
  driver_name?: string | null;
  event_count?: number | null;
  violations?: unknown[] | null;
};

export type RoutePoint = { latitude: number; longitude: number; recorded_at: string; speed_kmh?: number | null };
export type RouteEvent = { id: number; type: string; value?: number | null; latitude?: number | null; longitude?: number | null; recorded_at: string };
export type RouteLike = {
  trip_id: number;
  status: string;
  started_at?: string;
  ended_at?: string | null;
  points: RoutePoint[];
  violations: RouteEvent[];
  start?: RoutePoint | null;
  end?: RoutePoint | null;
};

const finite = (value: unknown): boolean => value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value));

/**
 * Every kind of event the server stores on a trip, with the unit its value is in ('' = no value to show):
 * km/h for speeding, km/h/s for harsh braking, acceleration and cornering (the server keeps m/s²; the configuration screen and the map
 * have always shown it x 3.6 as km/h/s, so the manager reads the same number everywhere), seconds for the length of a speeding session.
 * backend/test_web_trip_dialog_contract.py keeps this list equal to the server's.
 */
const EVENTS: Record<string, { en: string; ar: string; unit: 'kmh' | 'kmhs' | 'sec' | '' }> = {
  speeding: { en: 'Speeding', ar: 'تجاوز السرعة', unit: 'kmh' },
  excessive_speeding: { en: 'Excessive speeding', ar: 'تجاوز مفرط للسرعة', unit: 'kmh' },
  speeding_session: { en: 'Speeding duration', ar: 'مدة تجاوز السرعة', unit: 'sec' },
  excessive_speeding_session: { en: 'Excessive speeding duration', ar: 'مدة التجاوز المفرط للسرعة', unit: 'sec' },
  harsh_acceleration: { en: 'Harsh acceleration', ar: 'تسارع حاد', unit: 'kmhs' },
  excessive_harsh_acceleration: { en: 'Excessive harsh acceleration', ar: 'تسارع حاد مفرط', unit: 'kmhs' },
  harsh_braking: { en: 'Harsh braking', ar: 'فرملة حادة', unit: 'kmhs' },
  excessive_harsh_braking: { en: 'Excessive harsh braking', ar: 'فرملة حادة مفرطة', unit: 'kmhs' },
  harsh_cornering: { en: 'Harsh cornering', ar: 'انعطاف حاد', unit: 'kmhs' },
  geofence_entry: { en: 'Entered a geofence', ar: 'دخول منطقة جغرافية', unit: '' },
  geofence_exit: { en: 'Left a geofence', ar: 'خروج من منطقة جغرافية', unit: '' },
  geofence_restricted: { en: 'Restricted zone', ar: 'منطقة محظورة', unit: '' },
};

export function eventLabel(type: string, lang: Lang): string {
  const found = EVENTS[type];
  return found ? found[lang] : String(type).replaceAll('_', ' ');
}

/** "132 km/h", "15.3 km/h/s", "2m 05s" or '' (geofence events and unknown kinds have no value worth showing). */
export function eventValueText(type: string, value: number | null | undefined, lang: Lang): string {
  const unit = EVENTS[type]?.unit ?? '';
  if (!unit || !finite(value)) return '';
  const number = Number(value);
  if (unit === 'kmh') return `${number.toFixed(0)} ${lang === 'ar' ? 'كم/س' : 'km/h'}`;
  if (unit === 'kmhs') return `${(number * 3.6).toFixed(1)} ${lang === 'ar' ? 'كم/س/ث' : 'km/h/s'}`;
  const total = Math.max(0, Math.round(number));
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  const [m, s] = lang === 'ar' ? ['د', 'ث'] : ['m', 's'];
  return minutes > 0 ? `${minutes}${m} ${String(seconds).padStart(2, '0')}${s}` : `${seconds}${s}`;
}

/** Whole minutes between two ISO times; a trip still running ends "now". Never negative, 0 when a time cannot be read. */
export function minutesBetween(start: string, end: string | null | undefined, now: number): number {
  const from = Date.parse(start);
  const to = end ? Date.parse(end) : now;
  if (!Number.isFinite(from) || !Number.isFinite(to)) return 0;
  return Math.max(0, Math.floor((to - from) / 60000));
}

export function formatDuration(minutes: number, lang: Lang): string {
  const total = Math.max(0, Math.floor(minutes));
  return `${Math.floor(total / 60)}${lang === 'ar' ? 'س' : 'h'} ${String(total % 60).padStart(2, '0')}${lang === 'ar' ? 'د' : 'm'}`;
}

/** Average speed over the whole trip (stops included). Under one minute there is nothing meaningful to divide by. */
export function averageSpeedKmh(distanceKm: number | null | undefined, minutes: number): number | null {
  if (!finite(distanceKm) || minutes < 1) return null;
  return Number(distanceKm) / (minutes / 60);
}

const dateOptions = { timeZone: 'Asia/Riyadh', year: 'numeric', month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' } as const;
const clockOptions = { timeZone: 'Asia/Riyadh', hour: '2-digit', minute: '2-digit', second: '2-digit' } as const;
const localeOf = (lang: Lang) => (lang === 'ar' ? 'ar-SA' : 'en-GB');

/** Every time the screen shows is Saudi time, whatever the browser's own time zone is. */
export function riyadhDate(iso: string | null | undefined, lang: Lang): string {
  const date = new Date(iso ?? '');
  return Number.isFinite(date.getTime()) ? date.toLocaleString(localeOf(lang), dateOptions) : '—';
}
/** "30 Nov 2026" and "08:00": the two halves of a date-and-time, so a tile can show them on two lines instead of breaking "08:00 AM" apart. */
export function riyadhDay(iso: string | null | undefined, lang: Lang): string {
  const date = new Date(iso ?? '');
  return Number.isFinite(date.getTime()) ? date.toLocaleDateString(localeOf(lang), { timeZone: 'Asia/Riyadh', year: 'numeric', month: 'short', day: '2-digit' }) : '—';
}
export function riyadhHourMinute(iso: string | null | undefined, lang: Lang): string {
  const date = new Date(iso ?? '');
  return Number.isFinite(date.getTime()) ? date.toLocaleTimeString(localeOf(lang), { timeZone: 'Asia/Riyadh', hour: '2-digit', minute: '2-digit' }) : '—';
}
export function riyadhClock(iso: string | null | undefined, lang: Lang): string {
  const date = new Date(iso ?? '');
  return Number.isFinite(date.getTime()) ? date.toLocaleTimeString(localeOf(lang), clockOptions) : '—';
}

export type TimelineItem = {
  key: string;
  kind: 'start' | 'event' | 'end' | 'running';
  at: string;
  /** Present for events only: lets the dialog offer "delete this event". */
  eventId?: number;
  type?: string;
  label: string;
  /** The value of an event ("132 km/h") or the place of a start/end ("24.71234, 46.67123"). */
  detail: string;
};

const place = (point: { latitude?: number | null; longitude?: number | null } | null | undefined): string =>
  point && finite(point.latitude) && finite(point.longitude) ? `${Number(point.latitude).toFixed(5)}, ${Number(point.longitude).toFixed(5)}` : '';

/** Start, every safety event in time order, then the stop (or "still running"): the story of the trip in one list. */
export function buildTimeline(route: RouteLike, lang: Lang): TimelineItem[] {
  const items: TimelineItem[] = [];
  const startAt = route.start?.recorded_at ?? route.started_at ?? route.points[0]?.recorded_at ?? '';
  if (startAt) items.push({ key: 'start', kind: 'start', at: startAt, label: lang === 'ar' ? 'بداية الرحلة' : 'Trip started', detail: place(route.start ?? route.points[0]) });
  const events = [...route.violations].sort((a, b) => (Date.parse(a.recorded_at) || 0) - (Date.parse(b.recorded_at) || 0) || a.id - b.id);
  for (const event of events) {
    items.push({
      key: `event-${event.id}`, kind: 'event', at: event.recorded_at, eventId: event.id, type: event.type,
      label: eventLabel(event.type, lang), detail: eventValueText(event.type, event.value, lang),
    });
  }
  const last = route.end ?? route.points[route.points.length - 1];
  if (route.status === 'active') items.push({ key: 'running', kind: 'running', at: last?.recorded_at ?? '', label: lang === 'ar' ? 'الرحلة جارية' : 'Trip in progress', detail: place(last) });
  else if (route.ended_at) items.push({ key: 'end', kind: 'end', at: route.ended_at, label: lang === 'ar' ? 'نهاية الرحلة' : 'Trip ended', detail: place(last) });
  return items;
}

/** The trip before (-1) or after (+1) this one in the list as shown; null at either end or when the trip is not in the list. */
export function neighbour(ids: number[], current: number, step: 1 | -1): number | null {
  const at = ids.indexOf(current);
  if (at < 0) return null;
  const next = ids[at + step];
  return next === undefined ? null : next;
}

/** Oldest first: the order "play the filtered trips" follows. */
export function chronologicalIds(trips: Array<Pick<TripLike, 'id' | 'started_at'>>): number[] {
  return [...trips].sort((a, b) => (Date.parse(a.started_at) || 0) - (Date.parse(b.started_at) || 0) || a.id - b.id).map((trip) => trip.id);
}

export type SortKey = 'started_at' | 'driver' | 'vehicle' | 'duration' | 'distance_km' | 'max_speed_kmh' | 'events';
export type SortDir = 'asc' | 'desc';
export const DEFAULT_SORT: { key: SortKey; dir: SortDir } = { key: 'started_at', dir: 'desc' };

/** Events of a trip row: the list when the row carries it, the count the server sends otherwise. */
export function eventCountOf(trip: Pick<TripLike, 'violations' | 'event_count'>): number {
  return Array.isArray(trip.violations) ? trip.violations.length : Number(trip.event_count) || 0;
}

/** The list the table shows. Ties fall back to newest first, so the order never jumps around between two refreshes. */
export function sortTrips<T extends TripLike>(trips: T[], key: SortKey, dir: SortDir, plateOf: (trip: T) => string, now: number): T[] {
  const value = (trip: T): number | string => {
    switch (key) {
      case 'started_at': return Date.parse(trip.started_at) || 0;
      case 'driver': return (trip.driver_name || '').toLowerCase();
      case 'vehicle': return plateOf(trip).toLowerCase();
      case 'duration': return minutesBetween(trip.started_at, trip.ended_at, now);
      case 'distance_km': return Number(trip.distance_km) || 0;
      case 'max_speed_kmh': return trip.max_speed_kmh == null ? -1 : Number(trip.max_speed_kmh);
      case 'events': return eventCountOf(trip);
    }
  };
  const sign = dir === 'asc' ? 1 : -1;
  return [...trips].sort((a, b) => {
    const x = value(a);
    const y = value(b);
    const order = typeof x === 'string' || typeof y === 'string' ? String(x).localeCompare(String(y)) : x - y;
    if (order !== 0) return order * sign;
    return (Date.parse(b.started_at) || 0) - (Date.parse(a.started_at) || 0) || b.id - a.id;
  });
}

/** Pressing a column title: the same column flips the direction, a new column starts with its natural direction. */
export function nextSort(current: { key: SortKey; dir: SortDir }, key: SortKey): { key: SortKey; dir: SortDir } {
  if (current.key === key) return { key, dir: current.dir === 'asc' ? 'desc' : 'asc' };
  return { key, dir: key === 'driver' || key === 'vehicle' ? 'asc' : 'desc' };
}

/** Extra trips drawn on the map beside the open one (comparison). */
export const MAX_COMPARE = 8;
export function canAddCompare(plotted: number[], id: number, open: number): boolean {
  return id !== open && !plotted.includes(id) && plotted.length < MAX_COMPARE;
}
