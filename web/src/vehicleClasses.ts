// The vehicle classes, in one place for the dashboard (the server's list is backend/app/vehicle_classes.py; a contract test keeps
// the two the same). LV and HV are the two classes Nuqati started with; HV is now read as "heavy truck".
// No imports on purpose: web/tests run this with plain Node.
export const VEHICLE_CLASSES = ['MC', 'LV', 'MT', 'HV', 'BU'] as const;
export type VehicleClass = (typeof VEHICLE_CLASSES)[number];
type Lang = 'en' | 'ar';

// code: [English, Arabic, what it covers in English, in Arabic]
const WORDS: Record<VehicleClass, [string, string, string, string]> = {
  MC: ['Motorcycle', 'دراجة نارية', 'delivery bikes and scooters', 'دراجات التوصيل والسكوتر'],
  LV: ['Light vehicle', 'مركبة خفيفة', 'cars, SUVs, pickups and vans up to 3.5 t', 'السيارات والجيب والبيك أب والفان حتى 3.5 طن'],
  MT: ['Medium truck', 'شاحنة متوسطة', '3.5 to 12 t: box trucks, small tippers', 'من 3.5 إلى 12 طن: شاحنات الصندوق والقلابات الصغيرة'],
  HV: ['Heavy truck', 'شاحنة ثقيلة', 'above 12 t: tractor heads, trailers, tankers', 'أكثر من 12 طن: رؤوس الشاحنات والمقطورات والصهاريج'],
  BU: ['Bus', 'حافلة', 'minibuses and coaches', 'الحافلات الصغيرة والكبيرة'],
};

export const isVehicleClass = (value: unknown): value is VehicleClass => (VEHICLE_CLASSES as readonly unknown[]).includes(value);
/** The class of a record; anything unknown (an older client, an empty value) is a light vehicle, as the server's default. */
export const classOf = (value: unknown): VehicleClass => (isVehicleClass(value) ? value : 'LV');
/** "Heavy truck" */
export const className = (cls: unknown, lang: Lang): string => WORDS[classOf(cls)][lang === 'en' ? 0 : 1];
/** "HV · Heavy truck": the code stays, because lists and badges show the code alone. */
export const classLabel = (cls: unknown, lang: Lang): string => `${classOf(cls)} · ${className(cls, lang)}`;
/** "above 12 t: tractor heads, trailers, tankers" */
export const classCovers = (cls: unknown, lang: Lang): string => WORDS[classOf(cls)][lang === 'en' ? 2 : 3];
/** The larger vehicles share the amber badge in the trip lists. */
export const isLargeClass = (cls: unknown): boolean => cls === 'MT' || cls === 'HV' || cls === 'BU';
