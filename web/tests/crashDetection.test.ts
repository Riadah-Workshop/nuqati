// Crash detection on the dashboard: the SOS list marks a possible crash, the findings list reads plainly, Configuration has the choice.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { crashCheckText, crashText } from '../src/attendanceUi.ts';

test('an SOS raised by crash detection says so', () => {
  assert.equal(crashText({ crash: 'no_answer' }, 'en'), 'Possible crash · no answer');
  assert.equal(crashText({ crash: 'help' }, 'ar'), 'احتمال حادث · طلب المساعدة');
  assert.equal(crashText({ crash: null }, 'en'), '');
  assert.equal(crashText({}, 'en'), '');
});

test('each finding is one plain line', () => {
  const base = { detected_at: null, reported_at: null, name: 'Ahmed', plate_number: 'ABC 1234', peak_g: 5.2, speed_before_kmh: 64, sos_alert_id: null };
  assert.equal(crashCheckText({ ...base, outcome: 'trial' }, 'en'), 'Ahmed · ABC 1234 · Trial, nobody was asked · 5.2 g · from 64 km/h');
  assert.equal(crashCheckText({ ...base, outcome: 'ok', plate_number: '' }, 'en'), 'Ahmed · Driver answered "I\'m OK" · 5.2 g · from 64 km/h');
  assert.match(crashCheckText({ ...base, outcome: 'no_answer' }, 'ar'), /لم يرد/);
});

test('the pages carry the crash parts', () => {
  const sos = readFileSync(new URL('../src/SosAlerts.tsx', import.meta.url), 'utf8');
  assert.match(sos, /\/api\/v1\/fleet\/crash-checks/);
  assert.match(sos, /open\.crash\?\(en\?'Possible crash':'احتمال حادث'\):'SOS'/);
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /motion_sensor_check:false,crash_detection:'trial'/);
  assert.match(app, /<select data-crash-detection value=\{phase4Settings\.crash_detection\|\|'trial'\}/);
  for (const v of ['off', 'trial', 'on']) assert.ok(app.includes(`<option value="${v}">`), v);
});
