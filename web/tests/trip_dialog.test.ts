// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/tripDialogUi.ts, which has no imports on purpose: the timeline, units, order and neighbours of the trip dialog.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEFAULT_SORT, MAX_COMPARE, averageSpeedKmh, buildTimeline, canAddCompare, chronologicalIds, eventCountOf, eventLabel, eventValueText, formatDuration,
  minutesBetween, neighbour, nextSort, riyadhClock, riyadhDate, riyadhDay, riyadhHourMinute, sortTrips, type RouteLike, type TripLike,
} from '../src/tripDialogUi.ts';

const point = (at: string, lat = 24.7, lon = 46.7) => ({ latitude: lat, longitude: lon, recorded_at: at, speed_kmh: 50 });
const route = (over: Partial<RouteLike> = {}): RouteLike => ({
  trip_id: 7, status: 'completed', started_at: '2026-11-30T05:00:00+00:00', ended_at: '2026-11-30T06:30:00+00:00',
  points: [point('2026-11-30T05:00:00+00:00'), point('2026-11-30T06:30:00+00:00', 24.8, 46.8)],
  start: point('2026-11-30T05:00:00+00:00'), end: point('2026-11-30T06:30:00+00:00', 24.8, 46.8), violations: [], ...over,
});

test('every kind of event the server records has an English and an Arabic name', () => {
  // the ten EVENT_KINDS of backend/app/features/fleet_settings.py and the two "session" kinds the phone sends (backend/test_web_trip_dialog_contract.py checks the lists)
  const kinds = ['speeding', 'excessive_speeding', 'harsh_acceleration', 'excessive_harsh_acceleration', 'harsh_braking', 'excessive_harsh_braking', 'harsh_cornering', 'geofence_entry', 'geofence_exit', 'geofence_restricted', 'speeding_session', 'excessive_speeding_session'];
  for (const kind of kinds) {
    assert.notEqual(eventLabel(kind, 'en'), kind.replaceAll('_', ' '), kind);
    assert.match(eventLabel(kind, 'ar'), /[؀-ۿ]/, kind);
  }
  assert.equal(eventLabel('something_new', 'en'), 'something new', 'an unknown kind is still readable');
});

test('values come with the right unit, and geofence events show no number', () => {
  assert.equal(eventValueText('speeding', 132.4, 'en'), '132 km/h');
  assert.equal(eventValueText('excessive_speeding', 151, 'ar'), '151 كم/س');
  assert.equal(eventValueText('harsh_braking', 4.26, 'en'), '15.3 km/h/s', 'the server keeps m/s²; the manager reads km/h/s like on the configuration screen');
  assert.equal(eventValueText('harsh_cornering', 3, 'ar'), '10.8 كم/س/ث');
  assert.equal(eventValueText('excessive_harsh_acceleration', 5, 'en'), '18.0 km/h/s');
  assert.equal(eventValueText('speeding_session', 45, 'en'), '45s', 'a speeding session is a length of time');
  assert.equal(eventValueText('excessive_speeding_session', 125, 'en'), '2m 05s');
  assert.equal(eventValueText('speeding_session', 125, 'ar'), '2د 05ث');
  assert.equal(eventValueText('speeding_session', 0, 'en'), '0s');
  assert.equal(eventValueText('geofence_entry', 1, 'en'), '');
  assert.equal(eventValueText('speeding', null, 'en'), '');
  assert.equal(eventValueText('speeding', undefined, 'en'), '');
});

test('durations: whole minutes, a running trip ends now, nothing negative, unreadable times give 0', () => {
  assert.equal(minutesBetween('2026-11-30T05:00:00Z', '2026-11-30T06:30:59Z', 0), 90);
  assert.equal(minutesBetween('2026-11-30T05:00:00Z', null, Date.parse('2026-11-30T05:45:00Z')), 45);
  assert.equal(minutesBetween('2026-11-30T06:00:00Z', '2026-11-30T05:00:00Z', 0), 0);
  assert.equal(minutesBetween('not a time', null, 5), 0);
  assert.equal(formatDuration(90, 'en'), '1h 30m');
  assert.equal(formatDuration(5, 'en'), '0h 05m');
  assert.equal(formatDuration(125, 'ar'), '2س 05د');
  assert.equal(formatDuration(-4, 'en'), '0h 00m');
});

test('average speed needs a real duration', () => {
  assert.equal(averageSpeedKmh(90, 60), 90);
  assert.equal(averageSpeedKmh(45, 90), 30);
  assert.equal(averageSpeedKmh(5, 0), null);
  assert.equal(averageSpeedKmh(null, 60), null);
  assert.equal(averageSpeedKmh(undefined, 60), null);
});

test('times are shown in Saudi time (UTC+3) whatever the browser zone is', () => {
  assert.match(riyadhClock('2026-11-30T21:30:00Z', 'en'), /^00:30:00$/); // past midnight in Riyadh
  assert.match(riyadhDate('2026-11-30T21:30:00Z', 'en'), /01 Dec 2026/);
  assert.equal(riyadhDate('', 'en'), '—');
  assert.equal(riyadhClock('garbage', 'en'), '—');
});

test('a date and its time can be shown on two lines, both in Saudi time', () => {
  assert.equal(riyadhHourMinute('2026-11-30T21:30:00Z', 'en'), '00:30');
  assert.match(riyadhDay('2026-11-30T21:30:00Z', 'en'), /^01 Dec 2026$/);
  assert.equal(riyadhDay(null, 'en'), '—');
  assert.equal(riyadhHourMinute(undefined, 'ar'), '—');
});

test('the number of events: the list when the row has it, the count otherwise, 0 when neither', () => {
  assert.equal(eventCountOf({ violations: [{}, {}, {}], event_count: 1 }), 3);
  assert.equal(eventCountOf({ event_count: 4 }), 4);
  assert.equal(eventCountOf({ violations: null, event_count: null }), 0);
  assert.equal(eventCountOf({}), 0);
});

test('timeline: start, events in time order, then the stop', () => {
  const items = buildTimeline(route({
    violations: [
      { id: 12, type: 'harsh_braking', value: 4.5, latitude: 24.75, longitude: 46.75, recorded_at: '2026-11-30T05:40:00+00:00' },
      { id: 11, type: 'speeding', value: 132, latitude: 24.72, longitude: 46.72, recorded_at: '2026-11-30T05:20:00+00:00' },
    ],
  }), 'en');
  assert.deepEqual(items.map((i) => i.kind), ['start', 'event', 'event', 'end']);
  assert.deepEqual(items.filter((i) => i.kind === 'event').map((i) => i.eventId), [11, 12], 'events sorted by time, not by id order of arrival');
  assert.equal(items[1].label, 'Speeding');
  assert.equal(items[1].detail, '132 km/h');
  assert.equal(items[2].detail, '16.2 km/h/s', 'harsh values read in km/h/s');
  assert.equal(items[0].detail, '24.70000, 46.70000');
  assert.equal(items[3].detail, '24.80000, 46.80000');
  assert.equal(items[0].label, 'Trip started');
});

test('timeline of a trip still running ends with "in progress", not a stop', () => {
  const items = buildTimeline(route({ status: 'active', ended_at: null }), 'en');
  assert.deepEqual(items.map((i) => i.kind), ['start', 'running']);
  assert.equal(items[1].label, 'Trip in progress');
});

test('timeline copes with a trip that has no GPS points and no events', () => {
  const items = buildTimeline(route({ points: [], start: null, end: null }), 'ar');
  assert.deepEqual(items.map((i) => i.kind), ['start', 'end']);
  assert.equal(items[0].detail, '', 'no coordinates are invented');
  assert.equal(items[0].label, 'بداية الرحلة');
});

test('a missing coordinate is not shown as 0, 0', () => {
  const items = buildTimeline(route({ violations: [{ id: 1, type: 'speeding', value: 99, latitude: null, longitude: null, recorded_at: '2026-11-30T05:10:00+00:00' }] }), 'en');
  assert.equal(items[1].detail, '99 km/h');
  const none = buildTimeline(route({ start: { latitude: null as unknown as number, longitude: null as unknown as number, recorded_at: '2026-11-30T05:00:00+00:00' } }), 'en');
  assert.equal(none[0].detail, '');
});

test('next and previous trip follow the list as shown', () => {
  const ids = [30, 20, 10];
  assert.equal(neighbour(ids, 20, 1), 10);
  assert.equal(neighbour(ids, 20, -1), 30);
  assert.equal(neighbour(ids, 30, -1), null, 'no trip before the first');
  assert.equal(neighbour(ids, 10, 1), null, 'no trip after the last');
  assert.equal(neighbour(ids, 99, 1), null, 'a trip that is not in the list has no neighbours');
});

const trip = (id: number, started: string, over: Partial<TripLike> = {}): TripLike => ({ id, started_at: started, ended_at: null, status: 'completed', ...over });

test('play-all order is oldest first, ties by number', () => {
  const trips = [trip(3, '2026-11-30T09:00:00Z'), trip(1, '2026-11-30T07:00:00Z'), trip(2, '2026-11-30T07:00:00Z')];
  assert.deepEqual(chronologicalIds(trips), [1, 2, 3]);
});

test('sorting: default is newest first; any column both ways; ties keep newest first', () => {
  const now = Date.parse('2026-12-01T00:00:00Z');
  const trips = [
    trip(1, '2026-11-30T07:00:00Z', { distance_km: 10, max_speed_kmh: 90, driver_name: 'Zaid', ended_at: '2026-11-30T07:30:00Z', event_count: 0 }),
    trip(2, '2026-11-30T09:00:00Z', { distance_km: 30, max_speed_kmh: null, driver_name: 'Ali', ended_at: '2026-11-30T09:10:00Z', event_count: 3 }),
    trip(3, '2026-11-30T08:00:00Z', { distance_km: 30, max_speed_kmh: 120, driver_name: 'omar', ended_at: '2026-11-30T09:00:00Z', violations: [{}, {}] }),
  ];
  const plate = (t: TripLike) => ({ 1: 'B 2', 2: 'A 1', 3: 'C 3' } as Record<number, string>)[t.id];
  const ids = (key: Parameters<typeof sortTrips>[1], dir: 'asc' | 'desc') => sortTrips(trips, key, dir, plate, now).map((t) => t.id);
  assert.deepEqual(ids(DEFAULT_SORT.key, DEFAULT_SORT.dir), [2, 3, 1]);
  assert.deepEqual(ids('started_at', 'asc'), [1, 3, 2]);
  assert.deepEqual(ids('distance_km', 'desc'), [2, 3, 1], 'a tie on distance falls back to newest first');
  assert.deepEqual(ids('max_speed_kmh', 'desc'), [3, 1, 2], 'a trip without a max speed goes last');
  assert.deepEqual(ids('driver', 'asc'), [2, 3, 1], 'names compare without caring about capitals');
  assert.deepEqual(ids('vehicle', 'asc'), [2, 1, 3]);
  assert.deepEqual(ids('duration', 'desc'), [3, 1, 2]);
  assert.deepEqual(ids('events', 'desc'), [2, 3, 1], 'events come from the list when present, from the count otherwise');
  assert.equal(trips[0].id, 1, 'the original list is not reordered');
});

test('pressing a column title: same column flips, a new column starts the natural way', () => {
  assert.deepEqual(nextSort({ key: 'started_at', dir: 'desc' }, 'started_at'), { key: 'started_at', dir: 'asc' });
  assert.deepEqual(nextSort({ key: 'started_at', dir: 'asc' }, 'started_at'), { key: 'started_at', dir: 'desc' });
  assert.deepEqual(nextSort(DEFAULT_SORT, 'driver'), { key: 'driver', dir: 'asc' });
  assert.deepEqual(nextSort(DEFAULT_SORT, 'distance_km'), { key: 'distance_km', dir: 'desc' });
});

test('comparison routes: at most eight, never the open trip, never twice', () => {
  assert.equal(MAX_COMPARE, 8);
  assert.equal(canAddCompare([], 5, 1), true);
  assert.equal(canAddCompare([5], 5, 1), false);
  assert.equal(canAddCompare([], 1, 1), false);
  assert.equal(canAddCompare([2, 3, 4, 5, 6, 7, 8, 9], 10, 1), false);
  assert.equal(canAddCompare([2, 3, 4, 5, 6, 7, 8], 10, 1), true);
});
