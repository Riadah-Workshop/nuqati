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
  assert.deepEqual(trail.events, [{ type: 'speeding', label: 'SPEEDING', detail: '130 km/h', latitude: 24.1, longitude: 46, recorded_at: '2026-12-06T08:10:00Z' }]);
});

test('a short route is sent whole and an empty one gives an empty trail', () => {
  const p = (i: number) => ({ latitude: 24 + i, longitude: 46, recorded_at: '', speed_kmh: null });
  assert.equal(toLiveTrail({ trip_id: 1, status: 'completed', points: [p(0), p(1), p(2)], violations: [] }, () => ({ label: '', detail: '' })).points.length, 3);
  assert.deepEqual(toLiveTrail({ trip_id: 1, status: 'completed', points: [], violations: [] }, () => ({ label: '', detail: '' })).points, []);
});

// ---- replay, nearest, day picker ----
import { distanceKm, distanceText, replayAt, riyadhDate, riyadhDateStart, timedPoints } from '../src/liveTrackingUi.ts';

const routeOf = (rows: [number, number, string, number | null][]) => ({ trip_id: 1, status: 'completed', violations: [],
  points: rows.map(([latitude, longitude, recorded_at, speed_kmh]) => ({ latitude, longitude, recorded_at, speed_kmh })) });

test('replay places the vehicle between two points in proportion to the time', () => {
  const points = timedPoints(routeOf([[24, 46, '2026-12-06T08:00:00Z', 40], [24.01, 46, '2026-12-06T08:00:10Z', 50], [24.01, 46.01, '2026-12-06T08:00:30Z', 60]]));
  const quarter = replayAt(points, 2500)!;
  assert.ok(Math.abs(quarter.latitude - 24.0025) < 1e-9 && quarter.longitude === 46);
  assert.equal(quarter.speed_kmh, 40);
  assert.ok(Math.abs(quarter.heading! - 0) < 0.01, 'north');
  const east = replayAt(points, 20000)!;
  assert.ok(Math.abs(east.longitude - 46.005) < 1e-9 && Math.abs(east.heading! - 90) < 0.1, 'east');
  assert.equal(east.ms, Date.parse('2026-12-06T08:00:20Z'));
});

test('replay stays on the first point before the start and on the last after the end', () => {
  const points = timedPoints(routeOf([[24, 46, '2026-12-06T08:00:00Z', 40], [24.01, 46, '2026-12-06T08:00:10Z', 50]]));
  assert.deepEqual([replayAt(points, -5)!.latitude, replayAt(points, 0)!.latitude, replayAt(points, 99999)!.latitude], [24, 24, 24.01]);
  assert.equal(replayAt(points, 99999)!.heading, null);
  assert.equal(replayAt([], 10), null);
  assert.equal(replayAt(timedPoints(routeOf([[24, 46, '2026-12-06T08:00:00Z', 1]])), 500)!.latitude, 24);
});

test('points without a time are left out, the rest are put in time order and thinned', () => {
  const points = timedPoints(routeOf([[24.02, 46, '2026-12-06T08:00:20Z', 1], [24, 46, '2026-12-06T08:00:00Z', 1], [24.5, 46, 'no time', 1], [24.01, 46, '2026-12-06T08:00:10Z', 1]]));
  assert.deepEqual(points.map(p => p.latitude), [24, 24.01, 24.02]);
  const many = timedPoints(routeOf(Array.from({ length: 5000 }, (_, i) => [24 + i / 1e5, 46, new Date(Date.UTC(2026, 11, 6, 8, 0, i)).toISOString(), 1] as [number, number, string, number])), 1500);
  assert.ok(many.length <= 1501 && many[many.length - 1].latitude === 24 + 4999 / 1e5);
});

test('distance: one degree of latitude is about 111 km, and it is written in metres below one kilometre', () => {
  assert.ok(Math.abs(distanceKm(24, 46, 25, 46) - 111.19) < 0.1);
  assert.equal(distanceKm(24.7, 46.7, 24.7, 46.7), 0);
  assert.equal(distanceText(0.234, 'en'), '230 m');
  assert.equal(distanceText(3.26, 'en'), '3.3 km');
  assert.equal(distanceText(42.6, 'ar'), '43 كم');
});

test('the calendar day is the Saudi one', () => {
  assert.equal(riyadhDate(Date.parse('2026-12-06T20:59:00Z')), '2026-12-06');
  assert.equal(riyadhDate(Date.parse('2026-12-06T21:00:00Z')), '2026-12-07');
  assert.equal(riyadhDateStart('2026-12-07'), Date.parse('2026-12-06T21:00:00Z'));
});

// ---- a vehicle's whole day, and where violations gather ----
import { dayPoints, daySegments, dayStops, durationText, hotspots, speedSeries } from '../src/liveTrackingUi.ts';

const D0 = Date.parse('2026-12-05T21:00:00Z');   // midnight in Riyadh
const min = (m: number) => new Date(D0 + m * 60000).toISOString();
// a trip from `start` (minutes after midnight): one point a minute with these speeds, moving north while it moves
const tripOf = (id: number, start: number, speeds: number[]) => { let lat = 24 + id; return { trip_id: id, status: 'completed', violations: [],
  points: speeds.map((speed_kmh, i) => { if (speed_kmh >= 3) lat += 0.001; return { latitude: lat, longitude: 46, recorded_at: min(start + i), speed_kmh }; }) }; };

test('the day is parked, driving, idle, driving, parked: a short standstill is traffic, a long one is idle', () => {
  const trip = tripOf(1, 480, [40, 50, 0, 45, 50, 0, 0, 0, 0, 55, 60]);   // 08:00; 1 min at a light; 3 min idle
  const segments = daySegments([trip], D0, D0 + 600 * 60000);
  assert.deepEqual(segments.map(s => [s.kind, (s.from - D0) / 60000, (s.to - D0) / 60000]),
    [['parked', 0, 480], ['driving', 480, 485], ['idle', 485, 488], ['driving', 488, 490], ['parked', 490, 600]]);
  assert.equal(segments[2].latitude, trip.points[5].latitude);
});

test('the gap between two trips is parked where the first one ended; stops are numbered in time order', () => {
  const a = tripOf(1, 60, [30, 30, 30]), b = tripOf(2, 120, [30, 0, 0, 0, 0, 0, 30]);
  const segments = daySegments([b, a], D0, D0 + 200 * 60000);   // given out of order on purpose
  assert.deepEqual(segments.map(s => s.kind), ['parked', 'driving', 'parked', 'driving', 'idle', 'driving', 'parked']);
  assert.equal(segments[2].latitude, a.points[2].latitude);
  const stops = dayStops(segments);
  assert.deepEqual(stops.map(s => [s.n, s.kind, s.minutes]), [[1, 'parked', 60], [2, 'parked', 58], [3, 'idle', 4], [4, 'parked', 74]]);
});

test('a day without trips has no pieces, and a stop shorter than the minimum is not pinned', () => {
  assert.deepEqual(daySegments([], D0, D0 + 1000), []);
  const segments = daySegments([tripOf(1, 0, [30, 0, 0, 0, 30])], D0, D0 + 4 * 60000 + 1);
  assert.deepEqual(dayStops(segments, 3).map(s => s.kind), []);          // idle for 2 min, parked for 1 ms
  assert.deepEqual(dayStops(segments, 2).map(s => s.kind), ['idle']);
});

test('the speed chart keeps the top speed of each slice and leaves empty slices empty', () => {
  const points = dayPoints([tripOf(1, 0, [10, 80, 30, 120])]);
  assert.deepEqual(speedSeries(points, D0, D0 + 4 * 60000, 4), [10, 80, 30, 120]);
  assert.deepEqual(speedSeries(points, D0, D0 + 8 * 60000, 4), [80, 120, null, null]);
  assert.deepEqual(speedSeries(points, D0, D0, 3), [null, null, null]);
  assert.equal(durationText(134, 'en'), '2 h 14 min');
  assert.equal(durationText(9, 'ar'), '9 د');
});

test('hotspots: the squares with the most events first, each with its mix of kinds; a lone event is not a hotspot', () => {
  const ev = (type: string, lat: number, lng: number) => ({ type, latitude: lat, longitude: lng });
  const spots = hotspots([ev('harsh_braking', 24.7001, 46.7001), ev('harsh_braking', 24.7002, 46.7002), ev('speeding', 24.7003, 46.7001),
    ev('speeding', 24.8001, 46.8001), ev('speeding', 24.8002, 46.8001), ev('harsh_cornering', 24.9, 46.9)], t => t.replace('harsh_', ''));
  assert.deepEqual(spots.map(s => [s.count, s.kinds]), [[3, { braking: 2, speeding: 1 }], [2, { speeding: 2 }]]);
  assert.ok(Math.abs(spots[0].latitude - 24.7002) < 1e-6);
});
