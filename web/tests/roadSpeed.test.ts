// Road Speed page: reading the server's answer and the lines a manager reads.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { knownShare, line, mapLink, readReport, status, wrongShare } from '../src/roadSpeedUi.ts';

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
  assert.equal(line(b, 'ar'), '96 في 80 كم/س · طريق سريع (نوع الطريق) · 20 ث');
  assert.equal(status(a, 'en'), 'Trial only'); assert.equal(status(b, 'en'), 'Already flagged by the company rule');
  assert.equal(mapLink(a), 'https://www.openstreetmap.org/?mlat=24.71000&mlon=46.67000#map=17/24.71000/46.67000'); assert.equal(mapLink(b), '');
});

test('the page is in the menu and the choice is on Configuration', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /\{id:'road-speed',emoji:'🛣️',label:lang==='en'\?'Road Speed':'سرعة الطرق'/);
  assert.match(app, /\['safety','driving-hours','road-speed','configuration','privacy-audit','recognition'\]/);
  assert.match(app, /<select data-road-speed value=\{phase4Settings\.road_speed\|\|'off'\}/);
  assert.match(app, /crash_detection:'trial' as 'off'\|'trial'\|'on',road_speed:'off'/);
});
