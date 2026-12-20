import { test } from 'node:test';
import assert from 'node:assert/strict';
import { classSwitchesBody, countLine, keepTab, tabText, tabsFor, tileLine, vehiclesByClass } from '../src/rulesByClassUi.ts';

test('trucks get a fourth tab, the others three', () => {
  assert.deepEqual(tabsFor('HV'), ['sensitivity', 'events', 'alerts', 'trucks']);
  assert.deepEqual(tabsFor('MT'), ['sensitivity', 'events', 'alerts', 'trucks']);
  for (const scope of ['all', 'LV', 'BU', 'MC'] as const) assert.equal(tabsFor(scope).includes('trucks'), false);
  assert.equal(keepTab('trucks', 'LV'), 'sensitivity');
  assert.equal(keepTab('alerts', 'BU'), 'alerts');
  assert.equal(tabText('trucks', 'ar'), 'أوقات منع الشاحنات');
});

test('class switches: only what differs from the company is saved', () => {
  assert.equal(classSwitchesBody({ speeding: 'follow', harsh_cornering: 'follow' }), null);
  assert.deepEqual(classSwitchesBody({ speeding: 'on', harsh_cornering: 'off', harsh_braking: 'follow' }), { speeding: true, harsh_cornering: false });
});

test('the line under a class tile', () => {
  assert.equal(tileLine({}, 'en'), 'Follows the company');
  assert.equal(tileLine({ values: true, alerts: true }, 'en'), 'Own: values, alerts');
  assert.equal(tileLine({ switches: true }, 'ar'), 'خاص: الأحداث');
});

test('how many vehicles each class holds', () => {
  const counts = vehiclesByClass([{ vehicle_class: 'LV' }, { vehicle_class: 'LV' }, { vehicle_class: 'HV' }, { vehicle_class: null }]);
  assert.deepEqual(counts, { all: 4, LV: 2, HV: 1 });
  assert.equal(countLine(1, 'en'), '1 vehicle');
  assert.equal(countLine(12, 'en'), '12 vehicles');
  assert.equal(countLine(0, 'ar'), 'لا مركبات');
  assert.equal(countLine(2, 'ar'), 'مركبتان');
  assert.equal(countLine(5, 'ar'), '5 مركبات');
  assert.equal(countLine(25, 'ar'), '25 مركبة');
});
