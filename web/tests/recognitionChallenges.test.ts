import test from 'node:test';
import assert from 'node:assert/strict';
import { RULES, blankChallenge, formProblem, medal, reasonText, ruleHelp, ruleText, sortChallenges, stateText, stateTone, timeText, valueText } from '../src/recognitionChallengesUi.ts';

test('every rule and state has words in both languages', () => {
  assert.deepEqual(RULES, ['safest_score','fewest_speeding','fewest_harsh','cleanest_vehicle']);
  for(const rule of RULES){ assert.notEqual(ruleText(rule,'en'), rule); assert.notEqual(ruleText(rule,'ar'), ruleText(rule,'en')); assert.ok(ruleHelp(rule,'en').length>10); }
  for(const state of ['upcoming','active','ended','closed','cancelled']){ assert.notEqual(stateText(state,'en'), state); assert.notEqual(stateTone(state), ''); }
  assert.equal(stateTone('ended'), 'warn');
});

test('the line under the name says how long is left', () => {
  const base={starts_on:'2026-12-10',ends_on:'2026-12-31'};
  assert.equal(timeText({...base,state:'active',days_left:6},'en'), '6 days left');
  assert.equal(timeText({...base,state:'active',days_left:1},'en'), 'Last day');
  assert.equal(timeText({...base,state:'upcoming',days_left:22},'en'), 'Starts 2026-12-10');
  assert.equal(timeText({...base,state:'closed',days_left:0},'en'), '2026-12-10 → 2026-12-31');
});

test('the figure carries its unit', () => {
  assert.equal(valueText('safest_score',96,'en'), '96');
  assert.equal(valueText('fewest_speeding',0.5,'en'), '0.50 per 100 km');
  assert.equal(valueText('cleanest_vehicle',1,'en'), '1 day');
  assert.equal(valueText('cleanest_vehicle',12,'en'), '12 days');
  assert.equal(valueText('fewest_harsh',null,'en'), '—');
  assert.equal(reasonText('distance',100,'en'), 'Under 100 km');
  assert.equal(reasonText(null,100,'en'), '');
  assert.deepEqual([1,2,3,4,null].map(medal), ['🥇','🥈','🥉','','']);
});

test('a new challenge starts today for 30 days and the form is checked', () => {
  const blank=blankChallenge(new Date(2026,11,8));
  assert.equal(blank.starts_on, '2026-12-08');
  assert.equal(blank.ends_on, '2027-01-06');
  assert.notEqual(formProblem(blank,'en'), '', 'the name is missing');
  const good={...blank,name:'Safe December'};
  assert.equal(formProblem(good,'en'), '');
  assert.notEqual(formProblem({...good,ends_on:'2026-12-01'},'en'), '');
  assert.notEqual(formProblem({...good,ends_on:'2027-06-01'},'en'), '');
  assert.notEqual(formProblem({...good,min_distance_km:''},'en'), '');
  assert.notEqual(formProblem({...good,min_distance_km:'9000'},'en'), '');
  assert.equal(formProblem({...good,min_distance_km:'0'},'en'), '');
});

test('running challenges come first, then those waiting to be closed', () => {
  const list=[{id:1,state:'closed',ends_on:'2026-11-30'},{id:2,state:'active',ends_on:'2026-12-31'},{id:3,state:'ended',ends_on:'2026-12-05'},
    {id:4,state:'active',ends_on:'2026-12-15'},{id:5,state:'upcoming',ends_on:'2027-01-31'},{id:6,state:'cancelled',ends_on:'2026-12-20'}] as const;
  assert.deepEqual(sortChallenges([...list]).map(c=>c.id), [4,2,3,5,1,6]);
});
