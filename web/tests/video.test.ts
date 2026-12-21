// Video Gallery and Live Video: the wording and arithmetic of the two pages (src/videoUi.ts), and how the pages are wired into the
// dashboard. Run with:  node --experimental-strip-types --test tests/video.test.ts
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { cameraLabel, clock, counts, dayRange, daysLeft, deletedIn, grouped, lengthText, liveEndText, liveMime, liveSeek, requestProblem, riyadhInstant, sizeText,
  sourceText, videoState, videoTitle, type Video } from '../src/videoUi.ts';
import { sourceLabel, totals } from '../src/vehicleTripsUi.ts';

const NOW = Date.parse('2026-12-21T12:00:00Z');
const video = (over: Partial<Video>): Video => ({ id: 1, vehicle_id: 7, camera: 'road', kind: 'event', event_type: 'harsh_braking', started_at: '2026-12-21T09:00:00+00:00',
  ended_at: '2026-12-21T09:00:20+00:00', seconds: 20, status: 'ready', failure: null, requested_at: null, requested_by_name: null, received_at: '2026-12-21T09:01:00+00:00',
  delete_after: '2027-01-05T09:01:00+00:00', size_bytes: 1500000, ...over });

test('a video is named by its event, or as a time that was asked for', () => {
  assert.equal(videoTitle(video({}), 'en'), 'Harsh braking');
  assert.equal(videoTitle(video({}), 'ar'), 'فرملة حادة');
  assert.equal(videoTitle(video({ kind: 'requested', event_type: null }), 'en'), 'Asked by time');
  assert.equal(videoTitle(video({ event_type: 'door_open' }), 'en'), 'Door open', 'an event the page does not know is shown as the camera named it');
  assert.equal(videoTitle(video({ event_type: 'event' }), 'en'), 'Event');
  assert.equal(cameraLabel('road', 'en'), 'Road camera');
  assert.equal(cameraLabel('cabin', 'ar'), 'كاميرا المقصورة');
});

test('the state of a video says whether it can be played and why not', () => {
  assert.deepEqual(videoState(video({}), true, 'en'), { text: 'Ready', tone: 'ok', playable: true });
  assert.deepEqual(videoState(video({ status: 'requested' }), true, 'en'), { text: 'Waiting for the camera', tone: 'wait', playable: false });
  assert.equal(videoState(video({ status: 'requested' }), false, 'en').text, 'Waiting: the camera is not connected now');
  assert.equal(videoState(video({ status: 'sent' }), true, 'en').text, 'The camera is sending it');
  assert.deepEqual(videoState(video({ status: 'failed', failure: 'no_answer' }), true, 'en'), { text: 'The camera did not answer within a day', tone: 'bad', playable: false });
  assert.equal(videoState(video({ status: 'failed', failure: 'not_recorded' }), true, 'en').text, 'The camera has no recording of that time');
  assert.equal(videoState(video({ status: 'failed', failure: 'card_error' }), true, 'en').text, 'The camera could not send it');
});

test('a stored video says how long it has left of its 15 days', () => {
  assert.equal(daysLeft('2027-01-05T09:01:00+00:00', NOW), 14);
  assert.equal(deletedIn('2027-01-05T09:01:00+00:00', NOW, 'en'), 'Deleted in 14 days');
  assert.equal(deletedIn('2026-12-22T13:00:00+00:00', NOW, 'en'), 'Deleted in 1 day');
  assert.equal(deletedIn('2026-12-21T18:00:00+00:00', NOW, 'en'), 'Deleted today');
  assert.equal(deletedIn('2026-12-20T18:00:00+00:00', NOW, 'en'), 'Deleted today', 'never a negative number');
  assert.equal(deletedIn(null, NOW, 'en'), '');
  assert.equal(sizeText(1500000), '1.4 MB');
  assert.equal(sizeText(580000), '566 KB');
  assert.equal(sizeText(null), '');
  assert.equal(lengthText(20, 'en'), '20 s');
  assert.equal(lengthText(60, 'en'), '1 min');
  assert.equal(lengthText(90, 'en'), '1 min 30 s');
  assert.equal(lengthText(180, 'ar'), '3 د');
});

test('a time is asked for in Saudi time and checked before it is sent', () => {
  assert.equal(riyadhInstant('2026-12-21', '14:35'), '2026-12-21T11:35:00.000Z');
  assert.equal(riyadhInstant('2026-12-21', '14:35:20'), '2026-12-21T11:35:20.000Z');
  assert.equal(riyadhInstant('2026-12-21', ''), null);
  assert.equal(riyadhInstant('21/12/2026', '14:35'), null);
  const limits = { request_seconds: [10, 180] as [number, number], request_back_days: 30 };
  const ask = { vehicleId: '7', cameras: ['road'], day: '2026-12-21', time: '12:00', seconds: 60 };      // 09:00 UTC, three hours ago
  assert.equal(requestProblem(ask, limits, NOW, 'en'), '');
  assert.match(requestProblem({ ...ask, vehicleId: '' }, limits, NOW, 'en'), /Choose a vehicle/);
  assert.match(requestProblem({ ...ask, cameras: [] }, limits, NOW, 'en'), /road camera, the cabin camera or both/);
  assert.match(requestProblem({ ...ask, time: '' }, limits, NOW, 'en'), /day and the time/);
  assert.match(requestProblem({ ...ask, seconds: 600 }, limits, NOW, 'en'), /10 to 180 seconds/);
  assert.match(requestProblem({ ...ask, time: '14:59:30' }, limits, NOW, 'en'), /has not passed yet/, 'the end of the time asked for is in the future');
  assert.match(requestProblem({ ...ask, day: '2026-11-01' }, limits, NOW, 'en'), /older than 30 days/);
  assert.match(requestProblem({ ...ask, cameras: [] }, limits, NOW, 'ar'), /كاميرا الطريق/);
  assert.deepEqual(dayRange('2026-12-15', '2026-12-21'), { start: '2026-12-14T21:00:00.000Z', end: '2026-12-21T20:59:59.000Z' });
  assert.equal(dayRange('2026-12-21', '2026-12-15'), null);
  assert.equal(dayRange('2026-01-01', '2026-12-21'), null, 'at most 92 days');
});

test('road and cabin of the same moment are one card, road first', () => {
  const list = [video({ id: 2, camera: 'cabin' }), video({ id: 1, camera: 'road' }), video({ id: 3, started_at: '2026-12-20T09:00:00+00:00', ended_at: '2026-12-20T09:00:20+00:00' }),
    video({ id: 4, kind: 'requested', event_type: null, status: 'requested' }), video({ id: 5, vehicle_id: 8 })];
  assert.deepEqual(grouped(list).map(group => group.map(v => `${v.id}:${v.camera}`)), [['1:road', '2:cabin'], ['3:road'], ['4:road'], ['5:road']]);
  assert.deepEqual(counts([...list, video({ id: 6, status: 'failed' }), video({ id: 7, status: 'sent' })]), { ready: 4, waiting: 2, failed: 1 });
});

test('the page says where the trips and mileage of a vehicle with a camera come from', () => {
  assert.match(sourceText('tracker', 'en'), /from the tracker\. The camera gives video only/);
  assert.match(sourceText('dashcam', 'en'), /from this dashcam/);
  assert.match(sourceText('phone', 'en'), /driver’s phone/);
  assert.equal(sourceLabel('dashcam', 'en'), 'Dashcam');
  assert.equal(sourceLabel('dashcam', 'ar'), 'كاميرا المركبة');
  const trips = (['tracker', 'dashcam', 'dashcam', 'phone'] as const).map((source, id) => ({ id, source, vehicle_id: 1, driver_name: null, started_at: '2026-12-21T09:00:00Z',
    ended_at: '2026-12-21T09:30:00Z', status: 'completed', distance_km: 10, max_speed_kmh: 60, event_count: 0, end_reason: null, route_path: '' }));
  const sum = totals(trips, NOW);
  assert.deepEqual([sum.tracker, sum.dashcam, sum.phone, sum.trips], [1, 2, 1, 4]);
});

test('live video: the end is explained, the player is told what to play, and it stays near the newest picture', () => {
  assert.match(liveEndText('no_answer', 'en'), /did not answer/);
  assert.match(liveEndText('time_limit', 'en'), /Start again/);
  assert.match(liveEndText('not_watched', 'ar'), /أُغلقت/);
  assert.equal(liveEndText('something_new', 'en'), 'Live video ended.');
  assert.equal(liveMime('avc1.64001f'), 'video/mp4; codecs="avc1.64001f"');
  assert.equal(liveMime('avc1.64001f, mp4a.40.2'), 'video/mp4; codecs="avc1.64001f, mp4a.40.2"');
  assert.equal(liveMime(null), 'video/mp4; codecs="avc1.42e01e"');
  assert.equal(liveMime('avc1"; evil'), 'video/mp4; codecs="avc1.42e01e"', 'only codec names are passed to the browser');
  assert.equal(clock(294), '4:54');
  assert.equal(clock(5), '0:05');
  assert.equal(clock(-3), '0:00');
  assert.equal(liveSeek(0, 120, 123), 120, 'a late viewer starts where the picture starts');
  assert.equal(liveSeek(121, 120, 123), null);
  assert.equal(liveSeek(121, 120, 140), 138.5, 'fallen far behind: jump to the newest picture');
});

test('the two pages are in the Fleet menu, for managers, and a file is never shown by a public link', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /\{id:'live-video',emoji:'🎥',label:lang==='en'\?'Live Video':'البث المباشر'/);
  assert.match(app, /\{id:'video-gallery',emoji:'🎞️',label:lang==='en'\?'Video Gallery':'معرض الفيديو'/);
  assert.match(app, /'live-tracking','live-video','video-gallery','historical-tracking'/);
  assert.match(app, /\(n\.id!=='live-video'&&n\.id!=='video-gallery'\)\|\|\['super_admin','company_admin','fleet_manager'\]\.includes\(me\.role\)/);
  // refused when rendering too, not only hidden in the menu
  assert.match(app, /\{tab==='video-gallery'&&\['super_admin','company_admin','fleet_manager'\]\.includes\(me\.role\)&&<VideoGallery /);
  assert.match(app, /\{tab==='live-video'&&\['super_admin','company_admin','fleet_manager'\]\.includes\(me\.role\)&&<LiveVideo /);
  const access = readFileSync(new URL('../src/accessUi.ts', import.meta.url), 'utf8');
  assert.match(access, /\['live-video', 'Live Video', 'البث المباشر'\], \['video-gallery', 'Video Gallery', 'معرض الفيديو'\]/);
  const gallery = readFileSync(new URL('../src/VideoGallery.tsx', import.meta.url), 'utf8');
  assert.match(gallery, /fetch\(`\$\{api\}\/api\/v1\/fleet\/videos\/\$\{video\.id\}\/file`,\{headers:\{Authorization:`Bearer \$\{token\}`\}/);
  assert.match(gallery, /URL\.createObjectURL\(await reply\.blob\(\)\)/);
  assert.match(gallery, /URL\.revokeObjectURL/);
  const live = readFileSync(new URL('../src/LiveVideo.tsx', import.meta.url), 'utf8');
  assert.match(live, /fetch\(`\$\{api\}\$\{session\.stream_path\}`,\{headers:\{Authorization:`Bearer \$\{token\}`\}/);
  assert.match(live, /if\(open\.current!==null\)stopQuietly\(open\.current\);/, 'leaving the page ends the viewing');
  assert.match(live, /vehicle\.privacy\?/);
  const devices = readFileSync(new URL('../src/HardwareDevices.tsx', import.meta.url), 'utf8');
  assert.match(devices, /kind,vendor,model,imei,\.\.\.\(kind==='dashcam'\?\{cameras\}:\{\}\)/);
});
