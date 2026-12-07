// The speed colours of a route (src/speedBands.ts): run with `node --experimental-strip-types --test tests/*.test.ts`.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { SPEED_BANDS, bandColor, speedRuns } from '../src/speedBands.ts';

const p = (i: number, speed: number | null | undefined) => ({ latitude: 24 + i / 1000, longitude: 46, speed_kmh: speed });

test('four bands: under 40, 40 to 80, 80 to 120, 120 and more', () => {
  assert.equal(bandColor(0), '#38bdf8');
  assert.equal(bandColor(39.9), '#38bdf8');
  assert.equal(bandColor(40), '#22a565');
  assert.equal(bandColor(79.9), '#22a565');
  assert.equal(bandColor(80), '#f59e0b');
  assert.equal(bandColor(120), '#e11d48');
  assert.equal(bandColor(180), '#e11d48');
  assert.equal(bandColor(null), '#38bdf8');
  assert.equal(bandColor(undefined), '#38bdf8');
  assert.equal(bandColor(Number.NaN), '#38bdf8');
});

test('a route is cut into runs of one colour with no gap between them', () => {
  const runs = speedRuns([p(0, 20), p(1, 30), p(2, 60), p(3, 70), p(4, 130), p(5, 10)]);
  assert.deepEqual(runs.map((r) => r.color), ['#38bdf8', '#22a565', '#e11d48', '#38bdf8']);
  assert.deepEqual(runs.map((r) => r.path.length), [2, 3, 2, 2]);
  for (let i = 1; i < runs.length; i++) assert.deepEqual(runs[i].path[0], runs[i - 1].path[runs[i - 1].path.length - 1], 'a run starts where the one before ended');
  // every point is on the line, once per joint
  assert.equal(runs.reduce((n, r) => n + r.path.length, 0), 6 + (runs.length - 1));
});

test('one speed gives one run; fewer than two points give none; unknown speeds are the slowest colour', () => {
  assert.deepEqual(speedRuns([p(0, 50), p(1, 55), p(2, 60)]).map((r) => [r.color, r.path.length]), [['#22a565', 3]]);
  assert.deepEqual(speedRuns([]), []);
  assert.deepEqual(speedRuns([p(0, 50)]), []);
  assert.deepEqual(speedRuns([p(0, null), p(1, undefined)]).map((r) => r.color), ['#38bdf8']);
});

test('the live map in its frame uses the same numbers and colours', () => {
  const frame = readFileSync(new URL('../src/LiveFleetMap.tsx', import.meta.url), 'utf8');
  assert.ok(frame.includes("function band(kmh){return !num(kmh)||kmh<40?'#38bdf8':kmh<80?'#22a565':kmh<120?'#f59e0b':'#e11d48'}"));
  assert.deepEqual(SPEED_BANDS.map((b) => [b.below, b.color]), [[40, '#38bdf8'], [80, '#22a565'], [120, '#f59e0b'], [Infinity, '#e11d48']]);
  for (const band of SPEED_BANDS) assert.ok(frame.includes(`<b style="background:${band.color}"></b>${band.label}`), band.label);
});
