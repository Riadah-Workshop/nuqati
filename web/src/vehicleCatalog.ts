// The make / model / year choices of the vehicle page, and the rules that turn them into the one text the server stores
// ("Toyota Hilux" in `make_model`) and back. The lists are generated data (vehicleCatalogData.ts, built from ops/vehicle_catalog/); this
// file only reads them. The one import has a .ts ending on purpose: web/tests/vehicle_catalog.test.ts runs it with plain Node.
import { VEHICLE_CATALOG, type CatalogSide } from './vehicleCatalogData.ts';

import type { VehicleClass } from './vehicleClasses.ts';

export type CatalogClass = VehicleClass;

// Motorcycles are not in the generated lists (they come from car and truck data). The makes seen in delivery fleets, written by hand;
// the model is typed ("Other"), since bike model names change by market.
const MOTORCYCLE_MAKES = ['Bajaj', 'Benelli', 'BMW', 'CFMoto', 'Ducati', 'Haojue', 'Harley-Davidson', 'Hero', 'Honda', 'Kawasaki', 'KTM', 'Kymco',
  'Lifan', 'Piaggio', 'Royal Enfield', 'Suzuki', 'SYM', 'TVS', 'Vespa', 'Yamaha'];
const MOTORCYCLES: CatalogSide = Object.fromEntries(MOTORCYCLE_MAKES.map(make => [make, [] as string[]]));

/** The value of the "Other (not in the list)" choice of the make and model drop lists. Never a real make or model. */
export const OTHER = '__other__';
/** The model years in the drop list (the server accepts 1900 to 2100: an older or newer year already stored is kept as one more choice). */
export const MIN_CATALOG_YEAR = 1990;
export const MAX_CATALOG_YEAR = 2040;
/** The server stores "make model" in one text of at most 120 characters, so the two typed parts together may not pass it. */
export const MAX_MAKE_MODEL = 120;
export const MAX_MAKE_OTHER = 50;
export const MAX_MODEL_OTHER = 69; // 50 + 1 space + 69 = 120

/** What the make and model boxes hold. `make` and `model` are a choice from the lists, '' (nothing chosen yet) or OTHER; with OTHER the
 *  typed text is in `makeOther` / `modelOther`. With make = OTHER the model is only ever typed (`modelOther`). */
export type MakeModelParts = { make: string; makeOther: string; model: string; modelOther: string };

export function sideOf(vehicleClass: CatalogClass): CatalogSide {
  // medium trucks, heavy trucks and buses share the list of heavy makes; a make or model that is missing is typed ("Other")
  if (vehicleClass === 'MC') return MOTORCYCLES;
  return vehicleClass === 'LV' ? VEHICLE_CATALOG.light : VEHICLE_CATALOG.heavy;
}

/** The makes listed for a class, A to Z. */
export function makesFor(vehicleClass: CatalogClass): string[] {
  return Object.keys(sideOf(vehicleClass));
}

/** The models of one make for that class; [] for a make that is not in the list. */
export function modelsFor(vehicleClass: CatalogClass, make: string): string[] {
  const models = Object.prototype.hasOwnProperty.call(sideOf(vehicleClass), make) ? sideOf(vehicleClass)[make] : undefined;
  return models ?? [];
}

/** Model years, newest first. [current] is added when it lies outside 1990–2040 so that an older or newer record keeps its year. */
export function yearOptions(current: number | null | undefined): number[] {
  const years: number[] = [];
  for (let year = MAX_CATALOG_YEAR; year >= MIN_CATALOG_YEAR; year -= 1) years.push(year);
  if (typeof current === 'number' && Number.isInteger(current) && !years.includes(current)) {
    years.push(current);
    years.sort((a, b) => b - a);
  }
  return years;
}

/** Collapses runs of spaces: "Toyota  Hilux " and "Toyota Hilux" are the same vehicle name. */
export function tidy(text: string): string {
  return text.trim().replace(/\s+/g, ' ');
}

/** The text stored for the vehicle: make and model with one space between them. Nothing chosen gives ''. */
export function joinMakeModel(parts: MakeModelParts): string {
  const make = parts.make === OTHER ? parts.makeOther : parts.make;
  const model = parts.make === OTHER || parts.model === OTHER ? parts.modelOther : parts.model;
  return tidy([make, model].filter((piece) => piece && piece.trim()).join(' '));
}

/** The boxes for a stored "make model" text. A text that is exactly "Make" or "Make Model" of the class's lists is shown as those choices;
 *  anything else (an older free-text name, another spelling) is shown as typed text, so what was stored is never changed by opening it. */
export function splitMakeModel(vehicleClass: CatalogClass, stored: string | null | undefined): MakeModelParts {
  const text = (stored ?? '').trim();
  if (!text) return { make: '', makeOther: '', model: '', modelOther: '' };
  const side = sideOf(vehicleClass);
  const makes = Object.keys(side).sort((a, b) => b.length - a.length); // "Land Rover" before "Land"
  for (const make of makes) {
    if (text !== make && !text.startsWith(`${make} `)) continue;
    const rest = text.slice(make.length).trim();
    if (!rest) return { make, makeOther: '', model: '', modelOther: '' };
    if (side[make].includes(rest) && text === `${make} ${rest}`) return { make, makeOther: '', model: rest, modelOther: '' };
    return { make, makeOther: '', model: OTHER, modelOther: rest };
  }
  return { make: OTHER, makeOther: text, model: '', modelOther: '' };
}

/** The boxes after the person picks another make: the model starts again, a typed make stays what was typed. */
export function withMake(parts: MakeModelParts, make: string): MakeModelParts {
  return { make, makeOther: make === OTHER ? parts.makeOther : '', model: '', modelOther: '' };
}

/** The boxes after the person picks another model of the same make. */
export function withModel(parts: MakeModelParts, model: string): MakeModelParts {
  return { ...parts, model, modelOther: model === OTHER ? parts.modelOther : '' };
}

/** The boxes after the vehicle type changes from light to heavy or back. The text never changes: what the new lists do not contain is kept
 *  as typed text under "Other", so switching the type loses nothing. */
export function reclass(parts: MakeModelParts, to: CatalogClass): MakeModelParts {
  if (parts.make === '' || parts.make === OTHER) return parts;
  const models = modelsFor(to, parts.make);
  const makeKnown = Object.prototype.hasOwnProperty.call(sideOf(to), parts.make);
  const modelText = parts.model === OTHER ? parts.modelOther : parts.model;
  if (!makeKnown) return { make: OTHER, makeOther: parts.make, model: '', modelOther: modelText };
  if (parts.model === '' || parts.model === OTHER || models.includes(parts.model)) return parts;
  return { ...parts, model: OTHER, modelOther: modelText };
}
