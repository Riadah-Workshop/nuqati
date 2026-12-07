import { test } from 'node:test';
import assert from 'node:assert/strict';
import { attentionIcon, attentionText, behaviourText, changeText, changeTone, scoreTone, targetProblem, targetText, trendLines } from '../src/overviewInsightsUi.ts';

test('what needs attention is said with its number, one or many', () => {
  assert.equal(attentionText({key:'sos_open',count:1},'en'), '1 open SOS alert');
  assert.equal(attentionText({key:'sos_open',count:3},'en'), '3 open SOS alerts');
  assert.equal(attentionText({key:'documents_expiring',count:2},'en'), '2 documents expiring within 30 days');
  assert.equal(attentionText({key:'services_overdue',count:4},'ar'), '4 خدمة صيانة متأخرة');
  assert.equal(attentionText({key:'made_up',count:2},'en'), '2 made_up');
  for (const key of ['sos_open','tickets_overdue','services_overdue','documents_expired','services_due_soon','documents_expiring','tickets_open']) assert.notEqual(attentionIcon(key), '•', key);
});

test('the change against the 28 days before', () => {
  assert.equal(changeText(4,'en'), '+4 against the 28 days before');
  assert.equal(changeText(-6.5,'en'), '−6.5 against the 28 days before');
  assert.equal(changeText(0,'en'), 'the same as the 28 days before');
  assert.equal(changeText(null,'en'), '');
  assert.deepEqual([changeTone(3),changeTone(-1),changeTone(0),changeTone(null)], ['up','down','flat','flat']);
});

test('the score against the target', () => {
  assert.equal(targetText(88,null,'en'), 'No target set');
  assert.equal(targetText(88,90,'en'), '2 points below the target of 90');
  assert.equal(targetText(89,90,'en'), '1 point below the target of 90');
  assert.equal(targetText(92,90,'en'), 'Target 90 met');
  assert.equal(targetText(null,90,'en'), 'Target 90');
  assert.match(targetText(88,90,'ar'), /90/);
});

test('a target is a whole number from 50 to 100, or empty for none', () => {
  assert.equal(targetProblem('',  'en'), '');
  assert.equal(targetProblem('90','en'), '');
  for (const bad of ['49','101','85.5','high']) assert.notEqual(targetProblem(bad,'en'), '', bad);
});

test('score colours and behaviour names', () => {
  assert.deepEqual([scoreTone(95),scoreTone(80),scoreTone(60),scoreTone(null)], ['good','fair','low','none']);
  assert.equal(behaviourText('harsh_braking','en'), 'Harsh braking');
  assert.equal(behaviourText('excessive_harsh_acceleration','ar'), 'التسارع الشديد جداً');
  assert.equal(behaviourText('new_kind','en'), 'new_kind');
});

test('the weekly line: a week without a score leaves a gap', () => {
  const trend = [90,null,80,100,40,null,null,70].map((score,i)=>({from:`w${i}`,score,distance_km:10}));
  const drawn = trendLines(trend,140,60);
  // lowest score 40: the scale runs from 30 to 100
  assert.deepEqual(drawn.lines, ['0,8.6','40,17.1 60,0 80,51.4','140,25.7']);
  assert.equal(drawn.dots.length, 5);
  assert.equal(drawn.targetY(90), 8.6);
  assert.equal(drawn.targetY(20), 60, 'below the scale sits on the floor');
  // a good fleet is not drawn flat: with scores of 88 to 96 and a target of 90 the scale starts at 60
  const good = trendLines([88,92,96].map((score,i)=>({from:`g${i}`,score,distance_km:10})),100,40,90);
  assert.deepEqual(good.lines, ['0,12 50,8 100,4']);
  assert.equal(good.targetY(90), 10);
  assert.deepEqual(trendLines([],140,60).lines, []);
  assert.deepEqual(trendLines([{from:'w',score:70,distance_km:1}],140,60).dots[0].x, 70);
});
