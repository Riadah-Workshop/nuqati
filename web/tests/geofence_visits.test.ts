// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/geofenceVisitsUi.ts (how long a vehicle stayed inside a geofence, in English and Arabic).
import test from 'node:test';
import assert from 'node:assert/strict';
import { visitDuration } from '../src/geofenceVisitsUi.ts';

test('a stay reads like a stay', () => {
  assert.equal(visitDuration(20, 'en'), 'under 1 min');
  assert.equal(visitDuration(45 * 60, 'en'), '45 min');
  assert.equal(visitDuration(2 * 3600 + 5 * 60, 'en'), '2 h 05 min');
  assert.equal(visitDuration(26 * 3600, 'en'), '1 d 2 h');
  assert.equal(visitDuration(2 * 3600 + 5 * 60, 'ar'), '2 س 05 د');
  assert.equal(visitDuration(-5, 'en'), 'under 1 min');
});
