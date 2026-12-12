// The dashboard's appearance: the current dark style, a light Day style, or Auto (day or night with the device's own setting).
// Each person chooses for himself; the choice is remembered in his browser. No imports: web/tests/appearance.test.ts runs this with
// plain Node. The colours are in appearance.css.
export type Appearance = 'current' | 'day' | 'auto';
export type Look = 'current' | 'day';
type Lang = 'en' | 'ar';

export const APPEARANCES: Appearance[] = ['current', 'day', 'auto'];
export const APPEARANCE_KEY = 'nuqati.appearance';

export function readAppearance(stored: unknown): Appearance { return stored === 'day' || stored === 'auto' ? stored : 'current'; }

/** What is drawn: Auto is Day while the device is in its light mode and the current dark style otherwise. */
export function lookOf(appearance: Appearance, deviceIsLight: boolean): Look {
  if (appearance === 'auto') return deviceIsLight ? 'day' : 'current';
  return appearance;
}

/** The choice after this one: the account menu's item moves through the three with each press. */
export function nextAppearance(appearance: Appearance): Appearance { return APPEARANCES[(APPEARANCES.indexOf(appearance) + 1) % APPEARANCES.length]; }

export function appearanceName(appearance: Appearance, lang: Lang): string {
  if (appearance === 'day') return lang === 'en' ? 'Day' : 'نهاري';
  if (appearance === 'auto') return lang === 'en' ? 'Auto (day and night)' : 'تلقائي (نهار وليل)';
  return lang === 'en' ? 'Current style' : 'النمط الحالي';
}
export function appearanceLabel(appearance: Appearance, lang: Lang): string {
  return (lang === 'en' ? 'Appearance: ' : 'المظهر: ') + appearanceName(appearance, lang);
}
