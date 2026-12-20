// Country and city (20 December 2026, the owner): the company has a country (set by the Super Admin), each driver a city of it. Names
// for the screens, and which truck bans a company is shown (tests/places.test.ts).
export type Lang = 'en' | 'ar';
export type Catalog = { countries: { code: string; en: string; ar: string; timezone: string }[]; cities: { code: string; country: string; en: string; ar: string }[] };

export function countryName(c: Catalog, code: string, lang: Lang): string {
  const found = c.countries.find(x => x.code === code);
  return found ? (lang === 'en' ? found.en : found.ar) : code;
}

export function cityName(c: Catalog, code: string, lang: Lang): string {
  const found = c.cities.find(x => x.code === code);
  return found ? (lang === 'en' ? found.en : found.ar) : code;
}

/** Truck ban rules a company is shown: its own always; national ones of its drivers' cities, unless it asks to see all. A company whose
 *  drivers have no city yet sees them all (nothing is hidden before the cities are set). */
export function bansShown<T extends { national?: boolean; cities?: string[] }>(rules: T[], driverCities: string[], showAll: boolean): T[] {
  if (showAll || driverCities.length === 0) return rules;
  return rules.filter(r => !r.national || !r.cities?.length || r.cities.some(c => driverCities.includes(c)));
}
