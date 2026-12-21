// Which parts of the driver app a company uses: the list, the words, and what is sent. The server's list is
// backend/app/company_features_logic.py; a contract test keeps the two the same. No imports: web/tests run this with plain Node.
type Lang = 'en' | 'ar';

// key: [English, Arabic, what the driver no longer sees (English), (Arabic)]
const WORDS = {
  passenger_mode: ['Passenger Mode', 'وضع الراكب', 'The Passenger Mode button on Home.', 'زر وضع الراكب في الصفحة الرئيسية.'],
  workshop_help: ['Request workshop help', 'طلب مساعدة الورشة', 'The "Request workshop help" button and the workshop phone numbers.', 'زر «طلب مساعدة الورشة» وأرقام الورشة.'],
  vehicle_cleaning: ['Vehicle cleaning photos', 'صور تنظيف المركبة', 'The daily cleaning photos button.', 'زر صور التنظيف اليومية.'],
  vehicle_handover: ['Vehicle handover', 'استلام وتسليم المركبة', 'Receiving and returning a vehicle from the app. A manager links the vehicle to the driver instead.', 'استلام المركبة وتسليمها من التطبيق. يربط المدير المركبة بالسائق بدلاً من ذلك.'],
  maintenance: ['Periodic maintenance', 'الصيانة الدورية', 'Service reminders, the oil estimate and the odometer prompts.', 'تذكيرات الصيانة وتقدير الزيت وطلبات قراءة العداد.'],
  documents: ['My digital documents', 'وثائقي الرقمية', "The driver's and the vehicle's documents and their reminders.", 'مستندات السائق والمركبة وتذكيراتها.'],
  messages: ['Messages', 'الرسائل', 'The Messages button. Announcements are kept for when it is turned on again.', 'زر الرسائل. تبقى الإعلانات محفوظة إلى أن يُفعّل من جديد.'],
  awards: ['My awards', 'جوائزي', 'Awards, challenges and the leaderboard.', 'الجوائز والتحديات ولوحة الصدارة.'],
  driving_coach: ['Driving coach', 'مدرب القيادة', 'The "Your driving coach" card on Home.', 'بطاقة «مدرب قيادتك» في الصفحة الرئيسية.'],
  emergency_numbers: ['Emergency numbers', 'أرقام الطوارئ', 'The emergency numbers button at the top of the app (police, ambulance, civil defence, traffic, road security, Najm).', 'زر أرقام الطوارئ أعلى التطبيق (الشرطة، الإسعاف، الدفاع المدني، المرور، أمن الطرق، نجم).'],
} as const;

export type FeatureKey = keyof typeof WORDS;
export type Features = Record<FeatureKey, boolean>;
export const FEATURE_KEYS = Object.keys(WORDS) as FeatureKey[];

export const featureName = (key: FeatureKey, lang: Lang): string => WORDS[key][lang === 'en' ? 0 : 1];
export const featureHides = (key: FeatureKey, lang: Lang): string => WORDS[key][lang === 'en' ? 2 : 3];

/** Every feature on: a new company, or one that was never set up. */
export const allOn = (): Features => Object.fromEntries(FEATURE_KEYS.map(key => [key, true])) as Features;

/** What the server sent, as a full list. Only a real `false` is off, so a feature this page does not know yet is not lost. */
export function readFeatures(value: unknown): Features {
  const result = allOn();
  if (value && typeof value === 'object') for (const key of FEATURE_KEYS) if ((value as Record<string, unknown>)[key] === false) result[key] = false;
  return result;
}

export const withFeature = (features: Features, key: FeatureKey, on: boolean): Features => ({ ...features, [key]: on });
export const offKeys = (features: Features): FeatureKey[] => FEATURE_KEYS.filter(key => !features[key]);
export const sameFeatures = (a: Features, b: Features): boolean => FEATURE_KEYS.every(key => a[key] === b[key]);

/** "All 10 features on" / "8 of 10 on · off: Messages, My awards" */
export function featuresSummary(features: Features, lang: Lang): string {
  const off = offKeys(features), total = FEATURE_KEYS.length;
  if (!off.length) return lang === 'en' ? `All ${total} features on` : `كل الميزات (${total}) مفعّلة`;
  const names = off.map(key => featureName(key, lang)).join(lang === 'en' ? ', ' : '، ');
  return lang === 'en' ? `${total - off.length} of ${total} on · off: ${names}` : `${total - off.length} من ${total} مفعّلة · المعطّلة: ${names}`;
}

// The score the company's drivers see on the phone's home screen widgets and on the wallet card.
export type ScorePeriod = 'weekly' | 'monthly';
export const SCORE_PERIODS: ScorePeriod[] = ['weekly', 'monthly'];
export const readScorePeriod = (value: unknown): ScorePeriod => (value === 'monthly' ? 'monthly' : 'weekly');
export const scorePeriodName = (period: ScorePeriod, lang: Lang): string =>
  period === 'monthly' ? (lang === 'en' ? 'This month' : 'هذا الشهر') : (lang === 'en' ? 'Last 7 days' : 'آخر 7 أيام');
export const scorePeriodLabel = (lang: Lang): string => (lang === 'en' ? 'Score on the widgets and the wallet card' : 'الدرجة في الودجت وبطاقة المحفظة');

/** The body of PUT /api/v1/companies/{id}/app-features. The period is sent only when it is given. */
export const featuresBody = (features: Features, scorePeriod?: ScorePeriod) =>
  (scorePeriod ? { features: { ...features }, score_period: scorePeriod } : { features: { ...features } });

// The switches the company's own admin changes himself (the owner, 2026-12-21: the emergency numbers). The server names them in
// `company_admin_keys` and refuses anything else from a company admin; a key this page does not know is left out.
export const ownKeys = (value: unknown): FeatureKey[] =>
  (Array.isArray(value) ? FEATURE_KEYS.filter(key => value.includes(key)) : []);

/** The body that changes one switch and leaves every other as it is. */
export const oneFeatureBody = (key: FeatureKey, on: boolean) => ({ features: { [key]: on } });

export const ownSwitchesTitle = (lang: Lang): string => (lang === 'en' ? 'Driver app: your choices' : 'تطبيق السائق: اختياراتك');
export const ownSwitchesHelp = (lang: Lang): string => (lang === 'en'
  ? 'Turn off what your company does not want in the driver app. Drivers see the change within a few minutes, without a new app.'
  : 'عطّل ما لا تريده شركتك في تطبيق السائق. يرى السائقون التغيير خلال دقائق دون تحديث التطبيق.');
export const ownSwitchSaved = (key: FeatureKey, on: boolean, lang: Lang): string => (lang === 'en'
  ? `${featureName(key, 'en')}: ${on ? 'on' : 'off'}. Saved.`
  : `${featureName(key, 'ar')}: ${on ? 'مفعّلة' : 'معطّلة'}. تم الحفظ.`);

export function featuresHelp(lang: Lang): string {
  return lang === 'en'
    ? 'Turn off what this company does not use. It disappears from the driver app only; the dashboard keeps its pages and everything recorded so far. Drivers see the change within a few minutes, without a new app.'
    : 'عطّل ما لا تستخدمه هذه الشركة. يختفي من تطبيق السائق فقط؛ تبقى صفحات لوحة التحكم وكل ما سُجّل حتى الآن. يرى السائقون التغيير خلال دقائق دون تطبيق جديد.';
}
