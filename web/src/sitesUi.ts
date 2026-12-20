// Sites & countries (20 December 2026): names and checks for the Sites screen and the truck ban filter (tests/sites.test.ts).
export type Lang = 'en' | 'ar';
export type Catalog = { countries: { code: string; en: string; ar: string; timezone: string }[]; cities: { code: string; country: string; en: string; ar: string }[] };
export type Site = { id: number; name: string; country: string; city: string | null; timezone: string; drivers: number; vehicle_ids: number[] };
export type SiteDraft = { id?: number; name: string; country: string; city: string; timezone: string };

export const emptySite = (country: string, timezone: string): SiteDraft => ({ name: '', country, city: '', timezone });

export function countryName(c: Catalog, code: string, lang: Lang): string {
  const found = c.countries.find(x => x.code === code);
  return found ? (lang === 'en' ? found.en : found.ar) : code;
}

export function cityName(c: Catalog, code: string, lang: Lang): string {
  const found = c.cities.find(x => x.code === code);
  return found ? (lang === 'en' ? found.en : found.ar) : code;
}

export function siteProblem(d: SiteDraft, lang: Lang): string {
  const en = lang === 'en';
  const name = d.name.trim().replace(/\s+/g, ' ');
  if (name.length < 2 || name.length > 120) return en ? 'Give the site a name (2 to 120 letters).' : 'اكتب اسم الموقع (من 2 إلى 120 حرفاً).';
  if (!/^[A-Za-z_]+(\/[A-Za-z_+\-0-9]+){1,2}$/.test(d.timezone)) return en ? 'Time zone is like Asia/Riyadh.' : 'المنطقة الزمنية مثل Asia/Riyadh.';
  return '';
}

/** Truck ban rules a company is shown: its own always; national ones of its sites' cities, unless it asks to see all. A company with
 *  no site city yet sees them all (nothing is hidden before its sites are set up). */
export function bansShown<T extends { national?: boolean; cities?: string[] }>(rules: T[], siteCities: string[], showAll: boolean): T[] {
  if (showAll || siteCities.length === 0) return rules;
  return rules.filter(r => !r.national || !r.cities?.length || r.cities.some(c => siteCities.includes(c)));
}
