import test from 'node:test';
import assert from 'node:assert/strict';
import { phoneUseCounts, phoneUseHelp, phoneUseKind, phoneUseKindText, phoneUseText } from '../src/phoneUseUi.ts';

test('there are two events, and the older names fall into them', () => {
  assert.equal(phoneUseKind('phone_call_driving'), 'call');
  assert.equal(phoneUseKind('call_active_driving'), 'call', 'an iPhone that has not updated');
  assert.equal(phoneUseKind('phone_text_driving'), 'text');
  assert.equal(phoneUseKind('possible_camera_use_driving'), 'camera');
});

test('each event has its own name in both languages', () => {
  assert.equal(phoneUseText('phone_call_driving','en'), 'Phone call while driving');
  assert.equal(phoneUseText('phone_text_driving','en'), 'Phone text while driving (typing or using an app)');
  assert.notEqual(phoneUseKindText('call','ar'), phoneUseKindText('text','ar'));
  assert.notEqual(phoneUseKindText('call','ar'), phoneUseKindText('call','en'));
});

test('the counts always show call and text, and the camera only when there is one', () => {
  const rows=[{event_type:'phone_call_driving'},{event_type:'call_active_driving'},{event_type:'phone_text_driving'}];
  assert.deepEqual(phoneUseCounts(rows), [{kind:'call',count:2},{kind:'text',count:1}]);
  assert.deepEqual(phoneUseCounts([]), [{kind:'call',count:0},{kind:'text',count:0}]);
  assert.deepEqual(phoneUseCounts([{event_type:'possible_camera_use_driving'}]).map(r=>r.kind), ['call','text','camera']);
});

test('the explanation says what cannot be seen on iPhone and what each event costs', () => {
  assert.match(phoneUseHelp('en'), /iPhone does not tell an app which other app is open/);
  assert.match(phoneUseHelp('en'), /takes 2 points off the 100-point safety score/);
  assert.notEqual(phoneUseHelp('ar'), phoneUseHelp('en'));
});

test('phone use: nothing until a period is chosen and shown; then only that period (one driver or all)', async () => {
  const { phoneUseInPeriod, periodProblem, quickPeriod, emptyPhonePeriod } = await import('../src/phoneUseUi.ts');
  const rows = [
    { event_id: 'a', driver_id: 1, observed_at: '2026-12-15T08:00:00Z', event_type: 'phone_call_driving' },
    { event_id: 'b', driver_id: 2, observed_at: '2026-12-15T10:00:00Z', event_type: 'phone_text_driving' },
    { event_id: 'c', driver_id: 1, observed_at: '2026-12-10T10:00:00Z', event_type: 'phone_text_driving' },
  ];
  assert.deepEqual(phoneUseInPeriod(rows, null), []);
  assert.deepEqual(phoneUseInPeriod(rows, { ...emptyPhonePeriod }), []);
  const day = { from: '2026-12-15T00:00:00Z', to: '2026-12-15T23:59:00Z', driver: '' };
  assert.deepEqual(phoneUseInPeriod(rows, day).map(r => r.event_id), ['b', 'a']);
  assert.deepEqual(phoneUseInPeriod(rows, { ...day, driver: '1' }).map(r => r.event_id), ['a']);
  assert.match(periodProblem({ from: '', to: '', driver: '' }, 'en'), /start and the end/);
  assert.match(periodProblem({ from: '2026-12-16T00:00', to: '2026-12-15T00:00', driver: '' }, 'en'), /before the end/);
  const q = quickPeriod('7d', new Date(2026, 11, 16, 9, 30));
  assert.deepEqual(q, { from: '2026-12-09T09:30', to: '2026-12-16T09:30' });
  assert.equal(quickPeriod('today', new Date(2026, 11, 16, 9, 30)).from, '2026-12-16T00:00');
});
