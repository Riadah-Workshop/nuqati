import { test } from 'node:test';
import assert from 'node:assert/strict';
import { classSwitchesBody, keepTab, tabText, tabsFor, tileLine } from '../src/rulesByClassUi.ts';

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
