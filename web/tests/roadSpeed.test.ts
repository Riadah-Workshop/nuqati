// Road Speed page: reading the server's answer and the lines a manager reads.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DEFAULT_RULES, knownShare, line, mapLink, readReport, readRules, roadName, ruleText, rulesProblem, shown, sourceName, status, wrongShare } from '../src/roadSpeedUi.ts';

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
  assert.match(app, /\['safety','driving-hours','road-speed','configuration','privacy-audit','recognition'\]/);
  assert.match(app, /<select data-road-speed value=\{phase4Settings\.road_speed\|\|'off'\}/);
  assert.match(app, /crash_detection:'trial' as 'off'\|'trial'\|'on',road_speed:'off'/);
});

test('the company numbers: the map colours, reading, checking and the one-line rule', () => {
  assert.deepEqual([DEFAULT_RULES.highway_kmh, DEFAULT_RULES.trunk_kmh, DEFAULT_RULES.main_kmh, DEFAULT_RULES.divided_kmh, DEFAULT_RULES.oneway_kmh, DEFAULT_RULES.street_kmh], [110, 80, 60, 60, 40, 30]);
  assert.equal(DEFAULT_RULES.use_signs, true); assert.equal(DEFAULT_RULES.names.oneway.ar, 'شارع باتجاه واحد');
  const r = readRules({ street_kmh: 25, main_kmh: 5, use_signs: false, hold_seconds: '12', names: { trunk: { en: '  Ring   road ', ar: 'الدائري' }, main: { en: 'a\nb' } } });
  assert.equal(r.street_kmh, 25); assert.equal(r.main_kmh, 60); assert.equal(r.use_signs, false); assert.equal(r.hold_seconds, 12);
  assert.deepEqual(r.names.trunk, { en: 'Ring road', ar: 'الدائري' }); assert.equal(r.names.main.en, 'Main road');
  assert.equal(rulesProblem(DEFAULT_RULES, 'en'), '');
  assert.match(rulesProblem({ ...DEFAULT_RULES, street_kmh: 5 }, 'en'), /Street: a whole number from 10 to 140/);
  assert.match(rulesProblem({ ...DEFAULT_RULES, sign_min_kmh: 150, sign_max_kmh: 100 }, 'en'), /lowest sign/);
  assert.match(rulesProblem({ ...DEFAULT_RULES, names: { ...DEFAULT_RULES.names, street: { en: '', ar: 'شارع' } } }, 'en'), /needs a name/);
  assert.match(ruleText(DEFAULT_RULES, 'en'), /^Highway 110 · Expressway 80 · Main road 60 · Divided street 60 · One-way street 40 · Street 30 \(map signs 80–140 used\)/);
  assert.match(ruleText(r, 'ar'), /^طريق سريع 110 · الدائري 80 · طريق رئيسي 60 · شارع مزدوج 60 · شارع باتجاه واحد 40 · شارع 25/);
  assert.equal(readReport({ km: { residential: 5, unknown: 5 } }).km.residential, 5);
  const street = readReport({ findings: [{ id: 3, started_at: '2026-12-13T08:00:00Z', category: 'oneway', source: 'street', peak_kmh: 55, limit_kmh: 40, seconds: 12 }] }).findings[0];
  assert.equal(line(street, 'en'), '55 in 40 km/h · One-way street (company limit) · 12 s');
  assert.equal(line(street, 'ar', r.names), '55 في 40 كم/س · شارع باتجاه واحد (حد الشركة) · 12 ث');
  assert.equal(roadName({ ...street, category: 'divided' }, 'ar'), 'شارع مزدوج');
  const old = readReport({ findings: [{ id: 4, started_at: '2026-12-13T08:00:00Z', category: 'residential', source: 'residential', peak_kmh: 35, limit_kmh: 20, seconds: 12 }] }).findings[0];
  assert.equal(roadName(old, 'en'), 'Street');                                   // checked before the colours
  const page = readFileSync(new URL('../src/RoadSpeed.tsx', import.meta.url), 'utf8');
  assert.match(page, /CLASSES\.map\(c => \{ const k = `\$\{c\}_kmh` as Field; const look = CLASS_LOOK\[c\];/);
  assert.match(page, /className="nq-rs-name" dir=\{l === 'ar' \? 'rtl' : 'ltr'\} maxLength=\{NAME_MAX\}/);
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
