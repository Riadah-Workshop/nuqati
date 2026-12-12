// The dashboard's appearance: the current dark style, a light Day style, a dimmer Night style, or Auto (Day or Night with the
// device's own light and dark setting).
// Each person chooses for himself; the choice is remembered in his browser. No imports: web/tests/appearance.test.ts runs this with
// plain Node. The colours are in appearance.css.
export type Appearance = 'current' | 'day' | 'night' | 'auto';
export type Look = 'current' | 'day' | 'night';
type Lang = 'en' | 'ar';

export const APPEARANCES: Appearance[] = ['current', 'day', 'night', 'auto'];
export const APPEARANCE_KEY = 'nuqati.appearance';

export function readAppearance(stored: unknown): Appearance { return stored === 'day' || stored === 'night' || stored === 'auto' ? stored : 'current'; }

/** What is drawn: Auto is Day while the device is in its light mode and Night while it is in its dark mode. */
export function lookOf(appearance: Appearance, deviceIsLight: boolean): Look {
  if (appearance === 'auto') return deviceIsLight ? 'day' : 'night';
  return appearance;
}

/** The choice after this one: the account menu's item moves through the four with each press. */
export function nextAppearance(appearance: Appearance): Appearance { return APPEARANCES[(APPEARANCES.indexOf(appearance) + 1) % APPEARANCES.length]; }

export function appearanceName(appearance: Appearance, lang: Lang): string {
  if (appearance === 'day') return lang === 'en' ? 'Day' : 'نهاري';
  if (appearance === 'night') return lang === 'en' ? 'Night' : 'ليلي';
  if (appearance === 'auto') return lang === 'en' ? 'Auto (day and night)' : 'تلقائي (نهار وليل)';
  return lang === 'en' ? 'Current style' : 'النمط الحالي';
}
export function appearanceLabel(appearance: Appearance, lang: Lang): string {
  return (lang === 'en' ? 'Appearance: ' : 'المظهر: ') + appearanceName(appearance, lang);
}
