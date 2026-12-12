// Vehicle checks: reading the server's answer and the plain lines a manager reads.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { detail, readChecks, reviewText, title } from '../src/vehicleChecksUi.ts';

const answer = { checks: [
  { trip_id: 2, kind: 'far_start', started_at: '2026-12-13T08:00:00+00:00', driver: 'Ahmed', plate_number: 'ABC 1234', other_driver: 'Khalid', distance_m: 3820, review: null },
  { trip_id: 3, kind: 'two_phones', started_at: '2026-12-13T09:00:00+00:00', driver: 'Khalid', plate_number: 'ABC 1234', other_driver: 'Ahmed', overlap_min: 30,
    review: { state: 'investigate', note: 'Called', by: 'Sara', at: '2026-12-13T10:00:00+00:00' } },
  { trip_id: 4, kind: 'strange' }, null,
] };

test('the checks are read safely and counted', () => {
  const r = readChecks(answer);
  assert.equal(r.checks.length, 2); assert.equal(r.open, 1);
  assert.deepEqual(readChecks(null), { checks: [], open: 0 });
});

test('each check reads plainly', () => {
  const [far, two] = readChecks(answer).checks;
  assert.equal(title(far, 'en'), 'Started away from the vehicle');
  assert.equal(detail(far, 'en'), 'The trip began 3.8 km from where ABC 1234 was last parked (by Khalid).');
  assert.equal(detail(two, 'en'), 'Ahmed was driving ABC 1234 at the same time for 30 min.');
  assert.equal(title(two, 'ar'), 'هاتفان على مركبة واحدة');
  assert.equal(reviewText(two.review, 'en'), 'Look into it · Sara · Called');
  assert.equal(reviewText(null, 'en'), 'Not reviewed');
});

test('the view is the third one on the Vehicle Handover page', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /onClick=\{\(\)=>setHandoverView\('checks'\)\}>\{lang==='en'\?'Right vehicle\?':'المركبة الصحيحة؟'\}/);
  assert.match(app, /\{tab==='handover'&&handoverView==='checks'&&<VehicleChecks key=\{activeCompanyId\}/);
});
