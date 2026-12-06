// Run with plain Node 22, from the web folder:  node --experimental-strip-types --test tests/*.test.ts
import test from 'node:test';
import assert from 'node:assert/strict';
import { MARKS, MARK_GROUPS, countByGroup, isSessionEvent, markOf, markSvg, markTable, speedingStretches } from '../src/eventMarks.ts';

test('every event type the server stores gets a look, and the severe forms are marked', () => {
  const expected: Record<string, [string, boolean]> = {
    speeding: ['speeding', false], excessive_speeding: ['speeding', true], speeding_session: ['speeding', false], excessive_speeding_session: ['speeding', true],
    harsh_acceleration: ['acceleration', false], excessive_harsh_acceleration: ['acceleration', true],
    harsh_braking: ['braking', false], excessive_harsh_braking: ['braking', true], harsh_cornering: ['cornering', false],
    geofence_entry: ['geofence', false], geofence_exit: ['geofence', false], geofence_restricted: ['geofence', true],
    possible_camera_use_driving: ['phone', false], call_active_driving: ['phone', false], something_new: ['other', false],
  };
  for (const [type, [group, severe]] of Object.entries(expected)) assert.deepEqual(markOf(type), { group, severe }, type);
});

test('no two kinds share a colour or a shape', () => {
  const colours = MARK_GROUPS.map(g => MARKS[g].color), shapes = MARK_GROUPS.filter(g => g !== 'other').map(g => MARKS[g].shape.replace(/COLOR/g, ''));
  assert.equal(new Set(colours).size, colours.length);
  assert.equal(new Set(shapes).size, shapes.length);
});

test('a severe mark is larger and has a ring; no placeholder is left in the drawing', () => {
  const normal = markSvg('braking', false, 24), severe = markSvg('braking', true, 24);
  assert.ok(normal.includes('width="24"') && severe.includes('width="30"'));
  assert.ok(!normal.includes('r="15.5"') && severe.includes('r="15.5"'));
  for (const g of MARK_GROUPS) for (const s of [false, true]) { const svg = markSvg(g, s); assert.ok(!svg.includes('COLOR') && svg.startsWith('<svg') && svg.endsWith('</svg>'), g); }
  const table = markTable(22);
  assert.deepEqual(Object.keys(table), MARK_GROUPS);
  assert.equal(table.braking.severeSize, 28);
});

const pts = (speeds: number[]) => speeds.map((speed_kmh, i) => ({ latitude: 24 + i / 1000, longitude: 46, speed_kmh, recorded_at: new Date(Date.UTC(2026, 11, 6, 8, 0, i * 10)).toISOString() }));
const at = (i: number) => new Date(Date.UTC(2026, 11, 6, 8, 0, i * 10)).toISOString();

test('speeding is the stretch of road driven at about the speed of the event', () => {
  const stretches = speedingStretches(pts([80, 90, 126, 131, 128, 124, 95, 80]), [{ type: 'speeding', value: 130, recorded_at: at(3) }]);
  assert.equal(stretches.length, 1);
  assert.deepEqual(stretches[0].path.map(p => p[0]), [24.002, 24.003, 24.004, 24.005]);   // 126, 131, 128, 124 are at 123.5 or more
  assert.equal(stretches[0].top, 131);
  assert.equal(stretches[0].severe, false);
});

test('two speeding events on the same stretch are one stretch, severe if either is; a session event adds nothing', () => {
  const stretches = speedingStretches(pts([80, 125, 130, 140, 150, 145, 80]), [
    { type: 'speeding', value: 126, recorded_at: at(1) }, { type: 'excessive_speeding', value: 148, recorded_at: at(4) }, { type: 'speeding_session', value: 40, recorded_at: at(5) }]);
  assert.equal(stretches.length, 1);
  assert.equal(stretches[0].path.length, 5);
  assert.equal(stretches[0].top, 150);
  assert.equal(stretches[0].severe, true);
});

test('an event with no route point near it, or of another kind, draws no stretch; a lone fast point still draws a piece', () => {
  assert.deepEqual(speedingStretches(pts([80, 130, 80]), [{ type: 'speeding', value: 130, recorded_at: '2026-12-06T10:00:00Z' }]), []);
  assert.deepEqual(speedingStretches(pts([80, 130, 80]), [{ type: 'harsh_braking', value: 12, recorded_at: at(1) }]), []);
  assert.deepEqual(speedingStretches([], [{ type: 'speeding', value: 130, recorded_at: at(1) }]), []);
  assert.deepEqual(speedingStretches(pts([40, 42, 44]), [{ type: 'speeding', value: 120, recorded_at: at(1) }]), [], 'the route was slow there');
  assert.equal(speedingStretches(pts([80, 130, 80]), [{ type: 'speeding', value: 130, recorded_at: at(1) }])[0].path.length, 2);
});

test('the legend counts events by kind and leaves the session events out', () => {
  const counts = countByGroup(['speeding', 'speeding_session', 'excessive_harsh_braking', 'harsh_braking', 'geofence_exit']);
  assert.deepEqual([counts.speeding, counts.braking, counts.geofence, counts.cornering], [1, 2, 1, 0]);
  assert.ok(isSessionEvent('excessive_speeding_session') && !isSessionEvent('speeding'));
});
