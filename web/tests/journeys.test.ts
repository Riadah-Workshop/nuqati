// Journeys page: reading the server's answers, the request form, the rules form, and who gets which button.
import test from 'node:test';
import assert from 'node:assert/strict';
import { actions, clock, decideProblem, emptyForm, findingText, formProblem, hm, minutesOf, planBody, readAssessment, readJourney, readList, readSettings,
  settingsBody, settingsProblem, stepText, summary } from '../src/journeysUi.ts';

const settingsAnswer = { settings: { enabled: true, self_approval: false, night_from_min: 1140, night_to_min: 300, low_score_below: 80, bands: { medium: 20, high: 45 },
  routes: { low: 'auto', medium: 'one', high: 'three' }, gates: { documents: 'block', maintenance: 'maybe', driving_hours: 'off' },
  factors: { night: { on: true, points: 15 }, passengers: { on: false, points: 5 }, gone: { on: true, points: 9 } } },
  factors: [{ id: 'night', group: 'journey', en: 'Driving at night', ar: 'قيادة ليلية' }, { id: 'passengers', group: 'vehicle', en: 'Carries passengers', ar: 'يحمل ركاباً' },
    { id: 'new_one', group: 'driver', en: 'New', ar: 'جديد' }, null], max_points: 100, max_hours: 72, max_passengers: 80 };
const journey = { id: 7, vehicle_id: 3, driver_id: 4, requested_by: 11, requested_by_name: 'Huda', origin: 'Dammam', destination: 'Jubail', purpose: '',
  planned_start: '2027-01-04T18:00:00+00:00', planned_end: '2027-01-04T20:00:00+00:00', road: 'paved', weather: 'fog', no_coverage: false, passengers: 0, cargo: 'none',
  risk_score: 30, risk_level: 'medium', approval_route: 'two', steps_needed: 2, steps_done: 0, status: 'requested', plate_number: 'ABC 123', vehicle_class: 'LV',
  driver_name: 'Sami', factors: [{ id: 'night', group: 'journey', points: 15 }, { points: 3 }], warnings: [{ id: 'not_assigned' }, 'x'] };

test('settings are read safely: unknown routes and modes fall back, factors follow the server list', () => {
  const a = readSettings(settingsAnswer);
  assert.equal(a.settings.enabled, true);
  assert.deepEqual(a.settings.routes, { low: 'auto', medium: 'one', high: 'two' });
  assert.deepEqual(a.settings.gates, { documents: 'block', maintenance: 'warn', driving_hours: 'off' });
  assert.deepEqual(Object.keys(a.settings.factors), ['night', 'passengers', 'new_one']);
  assert.deepEqual(a.settings.factors.passengers, { on: false, points: 5 });
  assert.deepEqual(a.settings.factors.new_one, { on: true, points: 0 });
  assert.equal(a.factors.length, 3);
  const empty = readSettings(null);
  assert.equal(empty.settings.enabled, false);
  assert.deepEqual(empty.settings.bands, { medium: 20, high: 45 });
  assert.equal(empty.maxHours, 72);
});

test('journeys and the list are read safely', () => {
  const j = readJourney(journey);
  assert.equal(j.risk_level, 'medium');
  assert.deepEqual(j.factors, [{ id: 'night', group: 'journey', points: 15 }]);
  assert.deepEqual(j.warnings, [{ id: 'not_assigned', detail: null }]);
  assert.equal(j.approvals, undefined);
  assert.equal(readJourney({ ...journey, status: 'flying', risk_level: 'huge' }).status, 'requested');
  const list = readList({ enabled: true, self_approval: true, waiting: 1, journeys: [journey, null, { ...journey, id: 8, status: 'approved' }, { ...journey, id: 9, status: 'in_progress' }, {}] });
  assert.equal(list.journeys.length, 3);
  assert.equal(list.selfApproval, true);
  assert.deepEqual(summary(list), { waiting: 1, approved: 1, moving: 1 });
  assert.deepEqual(readList(undefined), { enabled: false, selfApproval: false, waiting: 0, journeys: [] });
});

test('an assessment is read safely and its findings are said in words', () => {
  const a = readAssessment({ blocks: [{ id: 'documents', detail: ['insurance', 'licence'] }], warnings: [{ id: 'driving_hours', detail: 540 }], score: 70, level: 'high', route: 'two', steps: 2,
    factors: [{ id: 'night', group: 'journey', points: 15 }], duration_min: 600 });
  assert.equal(findingText(a.blocks[0], 'en'), 'Expired: insurance, driving licence');
  assert.equal(findingText(a.blocks[0], 'ar'), 'منتهية: التأمين، رخصة القيادة');
  assert.equal(findingText(a.warnings[0], 'en'), 'Longer than the daily driving limit (9 h)');
  assert.equal(findingText({ id: 'vehicle_not_active', detail: 'parked' }, 'en'), 'The vehicle is not Active: Parked (no driver is linked to it)');
  assert.equal(findingText({ id: 'vehicle_not_active', detail: 'towed' }, 'en'), 'The vehicle is not Active: towed');
  for (const id of ['driver_passenger', 'driver_inactive', 'driver_busy', 'vehicle_busy', 'maintenance', 'not_assigned'])
    for (const lang of ['en', 'ar'] as const) assert.notEqual(findingText({ id, detail: null }, lang), id);
  assert.equal(findingText({ id: 'something_new', detail: null }, 'en'), 'something_new');
  assert.deepEqual(readAssessment(null), { blocks: [], warnings: [], score: 0, level: 'low', route: 'auto', steps: 0, factors: [], duration_min: 0 });
});

test('times and durations', () => {
  assert.equal(hm(125, 'en'), '2 h 5 min');
  assert.equal(hm(120, 'ar'), '2 س');
  assert.equal(hm(40, 'en'), '40 min');
  assert.equal(clock(1140), '19:00');
  assert.equal(clock(5), '00:05');
  assert.equal(minutesOf('19:30'), 1170);
  assert.equal(minutesOf('24:00'), null);
  assert.equal(minutesOf('soon'), null);
});

test('the request form says what is missing and builds what the server expects', () => {
  const now = Date.parse('2027-01-04T06:00:00Z');
  const form = { ...emptyForm(), vehicle_id: '3', driver_id: '4', origin: ' Dammam ', destination: 'Jubail', start: '2027-01-04T09:00:00Z', end: '2027-01-04T11:00:00Z', passengers: '2' };
  assert.equal(formProblem(form, 'en', now), '');
  assert.equal(formProblem({ ...form, vehicle_id: '' }, 'en', now), 'Choose a vehicle');
  assert.equal(formProblem({ ...form, driver_id: '' }, 'en', now), 'Choose a driver');
  assert.equal(formProblem({ ...form, origin: '  ' }, 'en', now), 'Write where the journey starts');
  assert.equal(formProblem({ ...form, destination: '' }, 'ar', now), 'اكتب الوجهة');
  assert.equal(formProblem({ ...form, start: '' }, 'en', now), 'Choose the departure time');
  assert.equal(formProblem({ ...form, end: form.start }, 'en', now), 'The arrival must be after the departure');
  assert.equal(formProblem({ ...form, end: '2027-01-08T09:00:01Z' }, 'en', now), 'A journey is at most 72 hours');
  assert.equal(formProblem(form, 'en', Date.parse('2027-01-04T09:16:00Z')), 'The departure time has passed');
  assert.equal(formProblem(form, 'en', Date.parse('2027-01-04T09:10:00Z')), '');
  assert.equal(formProblem({ ...form, passengers: '2.5' }, 'en', now), 'Passengers: a whole number up to 80');
  assert.equal(formProblem({ ...form, passengers: '81' }, 'en', now), 'Passengers: a whole number up to 80');
  assert.deepEqual(planBody('', form), { vehicle_id: 3, driver_id: 4, origin: 'Dammam', destination: 'Jubail', purpose: '', planned_start: '2027-01-04T09:00:00.000Z',
    planned_end: '2027-01-04T11:00:00.000Z', road: 'paved', weather: 'clear', no_coverage: false, passengers: 2, cargo: 'none' });
  assert.equal(planBody('12', form).company_id, 12);
});

test('the rules form refuses what the server would refuse', () => {
  const s = readSettings(settingsAnswer).settings;
  assert.equal(settingsProblem(s, 'en'), '');
  assert.equal(settingsProblem({ ...s, bands: { medium: 45, high: 45 } }, 'en'), 'The high limit must be above the medium limit');
  assert.equal(settingsProblem({ ...s, bands: { medium: NaN, high: 45 } }, 'en'), 'Risk limits are whole numbers from 1 to 1000');
  assert.equal(settingsProblem({ ...s, low_score_below: 101 }, 'en'), 'The low score limit is 0 to 100');
  assert.equal(settingsProblem({ ...s, night_to_min: 1140 }, 'en'), 'Night must have a start and a different end');
  assert.equal(settingsProblem({ ...s, factors: { ...s.factors, night: { on: true, points: 101 } } }, 'en'), 'Points are whole numbers from 0 to 100');
  assert.notEqual(settingsProblem({ ...s, factors: { ...s.factors, night: { on: true, points: NaN } } }, 'ar'), '');
  assert.deepEqual(settingsBody('', s), { settings: s });
  assert.equal(settingsBody('5', s).company_id, 5);
});

test('who may decide a step is the server rule', () => {
  const j = readJourney(journey);
  const manager = { role: 'fleet_manager', id: 20, canManage: true }, admin = { role: 'company_admin', id: 30, canManage: true };
  assert.equal(decideProblem(j, manager, false, 'en'), '');                                              // first step of two: any manager
  assert.equal(decideProblem(j, { ...manager, id: 11 }, false, 'en'), 'You asked for this journey. Someone else approves it.');
  assert.equal(decideProblem(j, { ...manager, id: 11 }, true, 'en'), '');
  assert.equal(decideProblem(j, { role: 'super_admin', id: 11, canManage: true }, false, 'en'), '');
  assert.equal(decideProblem(j, { role: 'representative', id: 20, canManage: true }, false, 'en'), 'Only a manager approves a journey');
  assert.equal(decideProblem(j, { ...manager, canManage: false }, false, 'en'), 'Only a manager approves a journey');
  const second = { ...j, steps_done: 1 };
  assert.equal(decideProblem(second, manager, false, 'en'), 'This step is for the company admin');
  assert.equal(decideProblem(second, admin, false, 'en', [20]), '');
  assert.equal(decideProblem(second, admin, false, 'en', [30]), 'You approved the first step. Someone else approves the second.');
  assert.equal(decideProblem({ ...j, approval_route: 'admin' }, manager, false, 'ar'), 'هذه الخطوة لمدير الشركة');
  assert.equal(decideProblem({ ...j, status: 'approved' }, admin, false, 'en'), 'This journey is not waiting for approval');
});

test('the buttons follow the journey state', () => {
  const j = readJourney(journey), manager = { role: 'fleet_manager', id: 20, canManage: true };
  assert.deepEqual(actions(j, manager), { cancel: true, start: false, complete: false });
  assert.deepEqual(actions({ ...j, status: 'approved' }, manager), { cancel: true, start: true, complete: false });
  assert.deepEqual(actions({ ...j, status: 'in_progress' }, manager), { cancel: false, start: false, complete: true });
  assert.deepEqual(actions({ ...j, status: 'completed' }, manager), { cancel: false, start: false, complete: false });
  assert.deepEqual(actions({ ...j, status: 'approved' }, { role: 'representative', id: 1, canManage: true }), { cancel: false, start: false, complete: false });
  assert.deepEqual(actions({ ...j, status: 'approved' }, { ...manager, canManage: false }), { cancel: false, start: false, complete: false });
  assert.equal(stepText(j, 'en'), '0 of 2 approvals');
  assert.equal(stepText({ ...j, steps_needed: 0 }, 'en'), 'Approved automatically');
});

test('the page is in the menu after Driving Hours, for the managers, and custom roles can be given it', async () => {
  const { readFileSync } = await import('node:fs');
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /\{id:'journeys',emoji:'🧭',label:lang==='en'\?'Journeys':'إدارة الرحلات'/);
  assert.match(app, /\['safety','driving-hours','journeys','road-speed','configuration','privacy-audit','recognition'\]/);
  assert.match(app, /tab==='journeys'&&<Journeys key=\{activeCompanyId\}/);
  assert.match(app, /canChange=\{\(me\.role==='super_admin'\|\|me\.role==='company_admin'\)&&can\(me\.permissions,'journeys','manage'\)\}/);
  assert.match(readFileSync(new URL('../src/accessUi.ts', import.meta.url), 'utf8'), /\['journeys', 'Journeys', 'إدارة الرحلات'\]/);
});
