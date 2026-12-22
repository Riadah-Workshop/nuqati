import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DEFAULT, KINDS, fullList, kindText, listProblem, spoken, summary, toSave } from '../src/inVehicleAlertsUi.ts';

test('off unless chosen, with the owner\'s defaults: 10 s delay, 5 s buzzer, repeated', () => {
  const list = fullList(null);
  assert.deepEqual(Object.keys(list), [...KINDS]);
  assert.equal(list.speeding.mode, 'off');
  assert.deepEqual({ ...DEFAULT }, { mode: 'off', delay_s: 10, duration_s: 5, repeat: true, repeat_every_s: 10, min_speed_kmh: null });
  assert.equal(list.harsh_braking.repeat, false, 'a moment sounds once');
  assert.equal(summary(null, 'en'), 'Nothing sounds');
});

test('the summary names what sounds and how', () => {
  const list = fullList({ speeding: { ...DEFAULT, mode: 'buzzer' }, phone_use: { ...DEFAULT, mode: 'voice' } });
  assert.equal(summary(list, 'en'), 'Speeding: Buzzer · Phone use while driving: Voice');
  assert.equal(summary(list, 'ar'), 'تجاوز السرعة: بزر · استخدام الجوال أثناء القيادة: صوت يتكلم');
});

test('the same limits as the server', () => {
  const list = fullList({ speeding: { ...DEFAULT, mode: 'both', duration_s: 20, repeat_every_s: 10 } });
  assert.match(listProblem(list, 'en'), /at least the duration/);
  assert.match(listProblem(fullList({ speeding: { ...DEFAULT, mode: 'buzzer', delay_s: 500 } }), 'ar'), /التأخير/);
  assert.match(listProblem(fullList({ speeding: { ...DEFAULT, mode: 'buzzer', min_speed_kmh: 5 } }), 'en'), /speed 20 to 250/);
  assert.equal(listProblem(fullList({ speeding: { ...DEFAULT, mode: 'buzzer', delay_s: 500 }, harsh_braking: { ...DEFAULT, mode: 'off' } }).harsh_braking ? fullList(null) : fullList(null), 'en'), '');
  const saved = toSave(fullList({ harsh_cornering: { ...DEFAULT, mode: 'voice', repeat: true, min_speed_kmh: 90 } }));
  assert.equal(saved.harsh_cornering.repeat, false);
  assert.equal(saved.harsh_cornering.min_speed_kmh, null, 'a speed is for speeding only');
});

test('entering a slower road or a turn: a reminder that sounds at once, heard with a number', () => {
  const list = fullList(null);
  assert.ok((KINDS as readonly string[]).includes('road_limit_change'));
  assert.equal(list.road_limit_change.delay_s, 0);
  assert.equal(list.road_limit_change.repeat, false);
  assert.equal(list.speeding.delay_s, 10);
  assert.equal(fullList({ road_limit_change: { ...DEFAULT, mode: 'voice', delay_s: 2 } }).road_limit_change.delay_s, 2);
  assert.equal(kindText('road_limit_change', 'ar'), 'دخول شارع أقل سرعة أو منعطف');
  assert.equal(spoken('يرجى تخفيض السرعة. السرعة في هذا الشارع {limit}.'), 'يرجى تخفيض السرعة. السرعة في هذا الشارع 80.');
  assert.equal(toSave(list).road_limit_change.min_speed_kmh, null);
});
