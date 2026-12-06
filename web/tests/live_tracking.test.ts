// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/liveTrackingUi.ts, which has no imports on purpose (except a type).
import test from 'node:test';
import assert from 'node:assert/strict';
import { DAY_MS, dayBars, riyadhDayStart, toLiveTrail } from '../src/liveTrackingUi.ts';

const at = (iso: string) => Date.parse(iso);

test('the day starts at midnight in Saudi time, which is 21:00 UTC of the day before', () => {
  assert.equal(riyadhDayStart(at('2026-12-06T12:26:00Z')), at('2026-12-05T21:00:00Z'));
  assert.equal(riyadhDayStart(at('2026-12-06T20:59:59Z')), at('2026-12-05T21:00:00Z'));
  assert.equal(riyadhDayStart(at('2026-12-06T21:00:00Z')), at('2026-12-06T21:00:00Z'));   // 00:00 on the 7th in Riyadh
});

test('trips sit on the 24-hour line where they happened; a running trip ends now', () => {
  const day = at('2026-12-05T21:00:00Z'), now = at('2026-12-06T09:00:00Z');   // 12:00 in Riyadh
  const trips = [
    { id: 1, started_at: '2026-12-06T00:00:00Z', ended_at: '2026-12-06T03:00:00Z', status: 'completed', distance_km: 80, event_count: 1 },   // 03:00 to 06:00
    { id: 2, started_at: '2026-12-06T08:00:00Z', ended_at: null, status: 'active', distance_km: 12, event_count: 0 },                         // 11:00 to now
  ];
  const bars = dayBars(trips, day, now);
  assert.deepEqual(bars.map(b => [b.id, Math.round(b.left * 10) / 10, Math.round(b.width * 10) / 10, b.active]), [[1, 12.5, 12.5, false], [2, 45.8, 4.2, true]]);
});

test('a trip that began yesterday is cut at midnight, a very short one is still visible, a broken date is left out', () => {
  const day = at('2026-12-05T21:00:00Z'), now = day + DAY_MS / 2;
  const bars = dayBars([
    { id: 1, started_at: '2026-12-05T20:00:00Z', ended_at: '2026-12-05T22:00:00Z', status: 'completed', distance_km: 5, event_count: 0 },
    { id: 2, started_at: '2026-12-06T01:00:00Z', ended_at: '2026-12-06T01:00:20Z', status: 'completed', distance_km: 0.1, event_count: 0 },
    { id: 3, started_at: 'not a date', ended_at: null, status: 'completed', distance_km: 0, event_count: 0 },
  ], day, now);
  assert.equal(bars.length, 2);
  assert.equal(bars[0].left, 0);
  assert.ok(Math.abs(bars[0].width - 100 / 24) < 0.01);
  assert.equal(bars[1].width, 0.5);
});

test('the trail keeps at most the asked number of points, always the last one, and words each event', () => {
  const points = Array.from({ length: 2000 }, (_, i) => ({ latitude: 24 + i / 1e4, longitude: 46, recorded_at: '2026-12-06T08:00:00Z', speed_kmh: i % 130 }));
  const route = { trip_id: 9, status: 'active', points, violations: [{ id: 1, type: 'speeding', value: 130, latitude: 24.1, longitude: 46, recorded_at: '2026-12-06T08:10:00Z' }] };
  const trail = toLiveTrail(route, (type, value) => ({ label: type.toUpperCase(), detail: `${value} km/h` }), 800);
  assert.equal(trail.tripId, 9);
  assert.ok(trail.points.length <= 800 + 1 && trail.points.length >= 600, String(trail.points.length));
  assert.deepEqual(trail.points[trail.points.length - 1], [24 + 1999 / 1e4, 46, 1999 % 130]);
  assert.deepEqual(trail.points[0], [24, 46, 0]);
  assert.deepEqual(trail.events, [{ label: 'SPEEDING', detail: '130 km/h', latitude: 24.1, longitude: 46, recorded_at: '2026-12-06T08:10:00Z' }]);
});

test('a short route is sent whole and an empty one gives an empty trail', () => {
  const p = (i: number) => ({ latitude: 24 + i, longitude: 46, recorded_at: '', speed_kmh: null });
  assert.equal(toLiveTrail({ trip_id: 1, status: 'completed', points: [p(0), p(1), p(2)], violations: [] }, () => ({ label: '', detail: '' })).points.length, 3);
  assert.deepEqual(toLiveTrail({ trip_id: 1, status: 'completed', points: [], violations: [] }, () => ({ label: '', detail: '' })).points, []);
});
