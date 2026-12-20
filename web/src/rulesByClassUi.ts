// Event rules by vehicle class (20 December 2026, the owner): pick Company default or a class, then edit it in tabs. Trucks (MT, HV)
// get a fourth tab for their ban times; light vehicles, buses and motorcycles have no bans (tests/rulesByClass.test.ts).
export type Lang = 'en' | 'ar';
export type Choice = 'follow' | 'on' | 'off';
export type RuleTab = 'sensitivity' | 'events' | 'alerts' | 'trucks';
export type Scope = 'all' | 'MC' | 'LV' | 'MT' | 'HV' | 'BU';

export const TRUCK_CLASSES = ['MT', 'HV'] as const;
export const isTruck = (scope: Scope): scope is 'MT' | 'HV' => scope === 'MT' || scope === 'HV';

export function tabsFor(scope: Scope): RuleTab[] {
  return isTruck(scope) ? ['sensitivity', 'events', 'alerts', 'trucks'] : ['sensitivity', 'events', 'alerts'];
}

/** The tab to show after the scope changes: the same one, unless the new scope has no such tab. */
export function keepTab(tab: RuleTab, scope: Scope): RuleTab {
  return tabsFor(scope).includes(tab) ? tab : 'sensitivity';
}

const TAB_WORDS: Record<RuleTab, [string, string]> = {
  sensitivity: ['Sensitivity', 'الحساسية'], events: ['Events on/off', 'تفعيل الأحداث'], alerts: ['In-vehicle alerts', 'التنبيه داخل المركبة'],
  trucks: ['Truck ban times', 'أوقات منع الشاحنات'],
};
export const tabText = (tab: RuleTab, lang: Lang) => TAB_WORDS[tab][lang === 'en' ? 0 : 1];

/** The class's own switches to save; null when every event follows the company (the class switches are then removed). */
export function classSwitchesBody(draft: Record<string, Choice>): Record<string, boolean> | null {
  const out: Record<string, boolean> = {};
  for (const [kind, choice] of Object.entries(draft)) if (choice !== 'follow') out[kind] = choice === 'on';
  return Object.keys(out).length ? out : null;
}

/** The line under a class tile: what the class has of its own. */
export function tileLine(own: { values?: boolean; switches?: boolean; alerts?: boolean }, lang: Lang): string {
  const parts = [own.values && (lang === 'en' ? 'values' : 'القيم'), own.switches && (lang === 'en' ? 'events' : 'الأحداث'),
    own.alerts && (lang === 'en' ? 'alerts' : 'التنبيهات')].filter(Boolean) as string[];
  if (!parts.length) return lang === 'en' ? 'Follows the company' : 'يتبع الشركة';
  return (lang === 'en' ? 'Own: ' : 'خاص: ') + parts.join(lang === 'en' ? ', ' : '، ');
}

/** How many vehicles each class holds, and all of them ('all'). A vehicle with no class is counted in 'all' only. */
export function vehiclesByClass(vehicles: { vehicle_class?: string | null }[]): Record<string, number> {
  const out: Record<string, number> = { all: vehicles.length };
  for (const v of vehicles) if (v.vehicle_class) out[v.vehicle_class] = (out[v.vehicle_class] || 0) + 1;
  return out;
}

/** "12 vehicles", "1 vehicle", "لا مركبات". */
export function countLine(n: number, lang: Lang): string {
  if (lang === 'en') return n === 1 ? '1 vehicle' : `${n} vehicles`;
  if (n === 0) return 'لا مركبات';
  if (n === 1) return 'مركبة واحدة';
  if (n === 2) return 'مركبتان';
  return n <= 10 ? `${n} مركبات` : `${n} مركبة`;
}
