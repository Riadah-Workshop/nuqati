// Share a vehicle's live location (the owner, 17 December 2026): the words and sums of the link's page (SharedLocation.tsx) and of
// the manager's dialog (LocationShareDialog.tsx). Pure: tested in tests/locationShare.test.ts.
export type Lang = 'en' | 'ar';
export type SharedPosition = { latitude: number; longitude: number; accuracy_m: number; recorded_at: string; age_seconds: number; speed_kmh: number | null };
export type SharedView = { state: string; plate: string; make_model: string; company: string; expires_at: string; poll_seconds: number;
  driver_name: string | null; position: SharedPosition | null; motion: string; privacy: boolean };
export type ShareRow = { id: number; vehicle_id: number; created_at: string; expires_at: string; until_trip_end: boolean; show_driver: boolean;
  show_speed: boolean; note: string; state: string; opens: number; last_opened_at: string | null; created_by: string | null; secret?: string; path?: string };

export const DURATIONS = [
  { key: '1', hours: 1, en: '1 hour', ar: 'ساعة' },
  { key: '4', hours: 4, en: '4 hours', ar: '4 ساعات' },
  { key: '24', hours: 24, en: '24 hours', ar: '24 ساعة' },
  { key: 'trip', hours: null, en: 'Until the trip ends', ar: 'حتى نهاية الرحلة' },
] as const;

/** The secret of a link page's address, /share/<secret>, or null. */
export function shareSecretFrom(pathname: string): string | null {
  const m = /^\/share\/([A-Za-z0-9_-]{20,64})\/?$/.exec(pathname || '');
  return m ? m[1] : null;
}

export function createBody(duration: string, showDriver: boolean, showSpeed: boolean, note: string, vehicleId: number) {
  const d = DURATIONS.find(x => x.key === duration) || DURATIONS[0];
  return { vehicle_id: vehicleId, hours: d.hours, until_trip_end: d.key === 'trip', show_driver: showDriver, show_speed: showSpeed, note: note.trim() || null };
}

/** Metres between two places (haversine). */
export function distanceM(a: { latitude: number; longitude: number }, b: { latitude: number; longitude: number }): number {
  const r = 6371000, rad = Math.PI / 180;
  const dLat = (b.latitude - a.latitude) * rad, dLon = (b.longitude - a.longitude) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.latitude * rad) * Math.cos(b.latitude * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function distanceText(metres: number, lang: Lang): string {
  if (metres < 1000) return lang === 'en' ? `${Math.round(metres / 10) * 10} m away` : `على بعد ${Math.round(metres / 10) * 10} م`;
  const km = metres < 10000 ? (metres / 1000).toFixed(1) : String(Math.round(metres / 1000));
  return lang === 'en' ? `${km} km away` : `على بعد ${km} كم`;
}

export function ageText(seconds: number, lang: Lang): string {
  if (seconds < 60) return lang === 'en' ? 'updated just now' : 'محدث الآن';
  const min = Math.round(seconds / 60);
  if (min < 60) return lang === 'en' ? `updated ${min} min ago` : `محدث قبل ${min} دقيقة`;
  const h = Math.round(min / 60);
  return lang === 'en' ? `updated ${h} h ago` : `محدث قبل ${h} ساعة`;
}

export function motionText(motion: string, lang: Lang): string {
  const words: Record<string, [string, string]> = { moving: ['Moving', 'تتحرك'], stopped: ['Stopped', 'واقفة'], stale: ['Last known place', 'آخر موقع معروف'], unknown: ['Position', 'الموقع'] };
  const w = words[motion] || words.unknown;
  return lang === 'en' ? w[0] : w[1];
}

export function stateText(state: string, lang: Lang): string {
  const words: Record<string, [string, string]> = { live: ['Live', 'يعمل'], stopped: ['Stopped', 'أوقف'], ended: ['Trip ended', 'انتهت الرحلة'], expired: ['Expired', 'منتهي'] };
  const w = words[state] || [state, state];
  return lang === 'en' ? w[0] : w[1];
}

export type Platform = 'ios' | 'android' | 'other';
export function platformOf(userAgent: string): Platform {
  if (/iPhone|iPad|iPod/i.test(userAgent)) return 'ios';
  if (/Android/i.test(userAgent)) return 'android';
  return 'other';
}

/** Links that open the vehicle's place in a map app (the owner: Google Maps, Hudhud or any map app). On Android the geo: link lets
 *  the phone offer every map app it has (Hudhud included when installed); on iPhone, Apple Maps. Google Maps works everywhere. */
export function mapAppLinks(latitude: number, longitude: number, label: string, platform: Platform, lang: Lang) {
  const at = `${latitude.toFixed(6)},${longitude.toFixed(6)}`;
  const links = [{ key: 'google', label: 'Google Maps', href: `https://www.google.com/maps/dir/?api=1&destination=${at}` }];
  if (platform === 'ios') links.push({ key: 'apple', label: lang === 'en' ? 'Apple Maps' : 'خرائط Apple', href: `https://maps.apple.com/?daddr=${at}&q=${encodeURIComponent(label)}` });
  if (platform === 'android') links.push({ key: 'geo', label: lang === 'en' ? 'Other map apps (Hudhud…)' : 'تطبيقات خرائط أخرى (هدهد…)', href: `geo:${at}?q=${at}(${encodeURIComponent(label)})` });
  return links;
}

export function coordinatesText(latitude: number, longitude: number): string {
  return `${latitude.toFixed(6)}, ${longitude.toFixed(6)}`;
}

export function shareMessage(url: string, plate: string, until: string, lang: Lang): string {
  return lang === 'en' ? `Live location of vehicle ${plate} until ${until}: ${url}` : `الموقع المباشر للمركبة ${plate} حتى ${until}: ${url}`;
}

export function whatsappUrl(text: string): string {
  return `https://wa.me/?text=${encodeURIComponent(text)}`;
}

export function untilText(iso: string, lang: Lang): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleString(lang === 'en' ? 'en-GB' : 'ar-SA', { timeZone: 'Asia/Riyadh', weekday: 'short', hour: '2-digit', minute: '2-digit' });
}
