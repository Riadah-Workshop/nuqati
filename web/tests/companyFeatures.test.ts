// Company features of the driver app: the list, the words and what is sent.
import test from 'node:test';
import assert from 'node:assert/strict';
import { SCORE_PERIODS, readScorePeriod, scorePeriodLabel, scorePeriodName, FEATURE_KEYS, allOn, featureHides, featureName, featuresBody, featuresHelp, featuresSummary, offKeys, oneFeatureBody, ownKeys, ownSwitchSaved, ownSwitchesHelp, ownSwitchesTitle, readFeatures, sameFeatures, withFeature } from '../src/companyFeaturesUi.ts';

test('ten features, each named and explained in both languages', () => {
  assert.deepEqual(FEATURE_KEYS, ['passenger_mode', 'workshop_help', 'vehicle_cleaning', 'vehicle_handover', 'maintenance', 'documents', 'messages', 'awards', 'driving_coach', 'emergency_numbers']);
  for (const key of FEATURE_KEYS) {
    assert.notEqual(featureName(key, 'ar'), featureName(key, 'en'));
    assert.notEqual(featureHides(key, 'ar'), featureHides(key, 'en'));
    assert.ok(featureHides(key, 'en').endsWith('.'));
  }
  assert.equal(featureName('vehicle_cleaning', 'en'), 'Vehicle cleaning photos');
  assert.match(featuresHelp('en'), /driver app only/);
});

test('everything is on until it is turned off; only a real false is off', () => {
  assert.ok(FEATURE_KEYS.every(key => allOn()[key]));
  assert.deepEqual(readFeatures(undefined), allOn());
  assert.deepEqual(readFeatures({}), allOn());
  assert.deepEqual(readFeatures({ messages: 0, awards: 'false', documents: null }), allOn());
  const some = readFeatures({ vehicle_cleaning: false, passenger_mode: false, a_new_feature: false });
  assert.deepEqual(offKeys(some), ['passenger_mode', 'vehicle_cleaning']);
  assert.ok(!('a_new_feature' in some));
});

test('a switch changes one feature and nothing else', () => {
  const start = allOn(), next = withFeature(start, 'workshop_help', false);
  assert.ok(start.workshop_help, 'the first list is not changed');
  assert.deepEqual(offKeys(next), ['workshop_help']);
  assert.ok(!sameFeatures(start, next) && sameFeatures(start, withFeature(next, 'workshop_help', true)));
  assert.deepEqual(featuresBody(next), { features: { ...allOn(), workshop_help: false } });
});

test('the summary says what is off', () => {
  assert.equal(featuresSummary(allOn(), 'en'), 'All 10 features on');
  const two = withFeature(withFeature(allOn(), 'messages', false), 'awards', false);
  assert.equal(featuresSummary(two, 'en'), '8 of 10 on · off: Messages, My awards');
  assert.match(featuresSummary(two, 'ar'), /8 من 10/);
});

test('the score period: the last 7 days until monthly is chosen, and sent only when given', () => {
  assert.deepEqual(SCORE_PERIODS, ['weekly', 'monthly']);
  for (const value of [undefined, null, '', 'yearly', 7]) assert.equal(readScorePeriod(value), 'weekly');
  assert.equal(readScorePeriod('monthly'), 'monthly');
  assert.equal(scorePeriodName('weekly', 'en'), 'Last 7 days');
  assert.equal(scorePeriodName('monthly', 'en'), 'This month');
  assert.notEqual(scorePeriodName('monthly', 'ar'), scorePeriodName('weekly', 'ar'));
  assert.notEqual(scorePeriodLabel('ar'), scorePeriodLabel('en'));
  assert.deepEqual(featuresBody(allOn(), 'monthly'), { features: allOn(), score_period: 'monthly' });
  assert.ok(!('score_period' in featuresBody(allOn())));
});

test('the company admin changes the emergency numbers himself: one switch is sent, the rest stay', () => {
  assert.deepEqual(ownKeys(['emergency_numbers']), ['emergency_numbers']);
  assert.deepEqual(ownKeys(['emergency_numbers', 'something_newer']), ['emergency_numbers'], 'a switch this page does not know is left out');
  for (const nothing of [undefined, null, 'emergency_numbers', {}, []]) assert.deepEqual(ownKeys(nothing), [], 'an older server: no panel');
  assert.deepEqual(oneFeatureBody('emergency_numbers', false), { features: { emergency_numbers: false } });
  assert.deepEqual(Object.keys(oneFeatureBody('emergency_numbers', true)), ['features'], 'the score period is the Super Admin\'s and is never sent');
  assert.equal(ownSwitchSaved('emergency_numbers', false, 'en'), 'Emergency numbers: off. Saved.');
  assert.match(ownSwitchSaved('emergency_numbers', true, 'ar'), /أرقام الطوارئ: مفعّلة/);
  for (const lang of ['en', 'ar'] as const) { assert.ok(ownSwitchesTitle(lang).length > 5); assert.ok(ownSwitchesHelp(lang).length > 20); }
});
