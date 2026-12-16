import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { conditionSummary, eventName } from '../src/eventConditionsUi.ts';

test('each event row shows its GPS conditions in one line, and the on/off is a drop list', () => {
  const c = { event_type: 'speeding', max_gps_age_seconds: 5, max_hdop: null, min_satellites: 4, max_accuracy_m: 25, satellites_operator: '>=' };
  assert.equal(conditionSummary(c, true, 'en'), 'age < 5 s · accuracy < 25 m · satellites >= 4');
  assert.equal(conditionSummary(c, false, 'en'), 'Not checked (GPS conditions off)');
  assert.equal(conditionSummary(undefined, true, 'ar'), 'افتراضي');
  assert.equal(eventName('harsh_braking', 'ar'), 'الفرملة العنيفة');
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /value=\{on\?'on':'off'\} onChange=\{e=>setEventPolicy\(old=>\(\{\.\.\.old,enabled:\{\.\.\.old\.enabled,\[kind\]:e\.target\.value==='on'\}\}\)\)\}/);
  assert.match(app, /value=\{eventPolicy\.enforce_gps_conditions\?'on':'off'\}/);
  assert.doesNotMatch(app, /Load event conditions/);
});
