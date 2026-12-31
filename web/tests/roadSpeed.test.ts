// Road Speed page: reading the server's answer and the lines a manager reads.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DEFAULT_RULES, FIELDS, GROUPS, example, fieldText, knownShare, line, mapLink, readReport, readRules, roadName, ruleText, rulesProblem, shown, sourceName, status, wrongShare } from '../src/roadSpeedUi.ts';

const answer = { mode: 'trial', trips: 12, road_data: { loaded: true, built_at: '2026-12-13T02:00:00Z' }, km: { sign: 40, road: 100, street: 50, unknown: 10 },
  reviewed: { correct: 19, wrong: 1 }, findings: [
    { id: 1, trip_id: 9, kind: 'speeding', started_at: '2026-12-13T08:00:00+00:00', seconds: 14, peak_kmh: 104.6, limit_kmh: 90, source: 'sign', category: 'main',
      latitude: 24.71, longitude: 46.67, phone_flagged: false, mode: 'trial', counted: false, review: null, driver: 'Ahmed', plate_number: 'ABC 1234', vehicle_class: 'LV' },
    { id: 2, trip_id: 9, kind: 'speeding', started_at: '2026-12-13T09:00:00+00:00', seconds: 20, peak_kmh: 96, limit_kmh: 80, source: 'road', category: 'highway',
      latitude: null, longitude: null, phone_flagged: true, mode: 'on', counted: false, review: 'wrong', driver: 'Khalid', plate_number: 'XYZ 1', vehicle_class: 'HV' },
    { id: 'x' }, null] };

test('the answer is read safely and summed up', () => {
  const r = readReport(answer);
  assert.equal(r.findings.length, 2); assert.equal(r.mode, 'trial'); assert.equal(r.loaded, true);
  assert.equal(knownShare(r.km), 95); assert.equal(wrongShare(r.reviewed), 5); assert.equal(wrongShare({ correct: 0, wrong: 0 }), null);
  assert.equal(readReport(null).mode, 'off');
});

test('each finding reads plainly', () => {
  const [a, b] = readReport(answer).findings;
  assert.equal(line(a, 'en'), '105 in 90 km/h · Main road (sign on the map) · 14 s');
  assert.equal(line(b, 'ar'), '96 في 80 كم/س · طريق سريع (حد الشركة) · 20 ث');
  assert.equal(status(a, 'en'), 'Not in the score (Trial)'); assert.equal(status(b, 'en'), 'Already flagged by the company rule');
  assert.equal(mapLink(a), 'https://www.openstreetmap.org/?mlat=24.71000&mlon=46.67000#map=17/24.71000/46.67000'); assert.equal(mapLink(b), '');
});

test('the page is in the menu and the choice is on Configuration', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /\{id:'road-speed',emoji:'🛣️',label:lang==='en'\?'Road Speed':'سرعة الطرق'/);
  assert.match(app, /\['safety','driving-hours','journeys','road-speed','configuration','privacy-audit','recognition'\]/);
  // the Off / Trial / On control moved to the Road Speed page (December 2026); Configuration links there and never sends it
  assert.doesNotMatch(app, /data-road-speed/);
  assert.match(app, /const \{road_speed:_roadSpeed,\.\.\.settings\}=phase4Settings;/);
  const page = readFileSync(new URL('../src/RoadSpeed.tsx', import.meta.url), 'utf8');
  assert.match(page, /call\.current\('\/api\/v1\/fleet\/road-speed\/mode', \{ method: 'PUT'/);
  assert.match(page, /role="radiogroup" aria-label=\{en \? 'Speeding by road limit'/);
  assert.match(app, /crash_detection:'trial' as 'off'\|'trial'\|'on',road_speed:'off'/);
});

test('the company numbers: by road colour for each vehicle category, no map signs', () => {
  const lv = ['highway', 'trunk', 'main', 'divided', 'oneway', 'street'].map(c => (DEFAULT_RULES as any)[`lv_${c}_kmh`]);
  assert.deepEqual(lv, [110, 80, 60, 60, 40, 30]);
  assert.deepEqual([DEFAULT_RULES.hv_highway_kmh, DEFAULT_RULES.bu_highway_kmh, DEFAULT_RULES.mc_highway_kmh], [80, 100, 110]);
  assert.deepEqual(GROUPS.map(g => [DEFAULT_RULES[`${g}_margin_kmh`], DEFAULT_RULES[`${g}_hold_seconds`]]), [[10, 10], [10, 10], [10, 10], [10, 10]]);
  assert.equal(Object.keys(FIELDS).length, 44); assert.ok(!Object.keys(FIELDS).some(k => /sign|ceiling/.test(k)));
  assert.equal(DEFAULT_RULES.names.oneway.ar, 'شارع باتجاه واحد');
  const r = readRules({ lv_street_kmh: 25, lv_main_kmh: 5, bu_hold_seconds: '12', use_signs: false, names: { trunk: { en: '  Ring   road ', ar: 'الدائري' }, main: { en: 'a\nb' } } });
  assert.equal(r.lv_street_kmh, 25); assert.equal(r.lv_main_kmh, 60); assert.equal(r.bu_hold_seconds, 12); assert.equal((r as any).use_signs, undefined);
  assert.deepEqual(r.names.trunk, { en: 'Ring road', ar: 'الدائري' }); assert.equal(r.names.main.en, 'Main road');
  assert.equal(rulesProblem(DEFAULT_RULES, 'en'), '');
  assert.equal(rulesProblem({ ...DEFAULT_RULES, bu_main_kmh: 5 }, 'en'), 'Buses · Main road: a whole number from 10 to 160');
  assert.match(rulesProblem({ ...DEFAULT_RULES, hv_margin_kmh: 50 }, 'ar'), /^المركبات الثقيلة · تجاوز الحد بأكثر من: رقم صحيح من 0 إلى 40/);
  assert.match(rulesProblem({ ...DEFAULT_RULES, names: { ...DEFAULT_RULES.names, street: { en: '', ar: 'شارع' } } }, 'en'), /needs a name/);
  assert.equal(fieldText('mc_hold_seconds', 'en'), 'Motorcycles · for at least');
  assert.equal(ruleText(DEFAULT_RULES, 'en'), 'Light vehicles: Between cities 120 · Highway 110 · Expressway 80 · Main road 60 · Turn (half) 60 · Sharp turn (full) 40 · Divided street 60 · One-way street 40 · Street 30 · a violation is more than 10 km/h over for at least 10 seconds.');
  assert.match(ruleText(r, 'ar', 'bu'), /^الحافلات: بين المدن 100 · طريق سريع 100 · الدائري 80 · طريق رئيسي 60 · منعطف \(نصف انعطاف\) 60 · منعطف خطر \(انعطاف كامل\) 40/);
  assert.equal(example(DEFAULT_RULES, 'en', 'hv', 'highway'), 'Example: 91 km/h on a 80 Highway for 10 seconds is a violation.');
  assert.equal(readReport({ km: { residential: 5, unknown: 5 } }).km.residential, 5);
  const street = readReport({ findings: [{ id: 3, started_at: '2026-12-13T08:00:00Z', category: 'oneway', source: 'street', peak_kmh: 55, limit_kmh: 40, seconds: 12 }] }).findings[0];
  assert.equal(line(street, 'en'), '55 in 40 km/h · One-way street (company limit) · 12 s');
  assert.equal(line(street, 'ar', r.names), '55 في 40 كم/س · شارع باتجاه واحد (حد الشركة) · 12 ث');
  assert.equal(roadName({ ...street, category: 'divided' }, 'ar'), 'شارع مزدوج');
  const old = readReport({ findings: [{ id: 4, started_at: '2026-12-13T08:00:00Z', category: 'residential', source: 'residential', peak_kmh: 35, limit_kmh: 20, seconds: 12 }] }).findings[0];
  assert.equal(roadName(old, 'en'), 'Street');                                   // checked before the colours
  const page = readFileSync(new URL('../src/RoadSpeed.tsx', import.meta.url), 'utf8');
  assert.match(page, /role="tablist" aria-label=\{en \? 'Vehicle category' : 'فئة المركبة'\}/);
  assert.match(page, /const GROUP_ICON = \{ lv: CarFront, hv: Truck, bu: BusFront, mc: Bike \} as const;/);
  assert.match(page, /\{stepper\(`\$\{g\}_margin_kmh` as Field/); assert.match(page, /\{stepper\(`\$\{g\}_hold_seconds` as Field/);
  assert.doesNotMatch(page, /use_signs|sign_min|ceiling_/);
});

test('the list can show all, those to review, or those counted', () => {
  const r = readReport(answer);
  assert.deepEqual(shown(r.findings, 'all').map(f => f.id), [1, 2]);
  assert.deepEqual(shown(r.findings, 'review').map(f => f.id), [1]);
  assert.deepEqual(shown(r.findings, 'counted').map(f => f.id), []);
  assert.equal(roadName(r.findings[0], 'en'), 'Main road'); assert.equal(sourceName(r.findings[0], 'en'), 'speed sign on the map');
  assert.equal(sourceName(r.findings[1], 'ar'), 'حد الشركة');
  const page = readFileSync(new URL('../src/RoadSpeed.tsx', import.meta.url), 'utf8');
  assert.match(page, /<LiveFleetMap lang=\{lang\} positions=\{\[\]\} zones=\{\[\]\} events=\{marks\}/);
  assert.match(page, /className="nq-lt-stage"/); assert.match(page, /className="nq-lt-panel"/);
});
