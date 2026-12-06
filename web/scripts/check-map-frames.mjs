// CI check (not part of the production image's runtime): the two map frames must work with Leaflet taken from the
// locked npm package and with NO network access. Each frame is built by the real code (src/FleetPositionMap.tsx and
// src/TripLiveMap.tsx, loaded through Vite), opened in headless Chrome with every host name made unresolvable, and the
// resulting DOM is inspected. A control run with the Leaflet script removed must fail the same checks, so a pass means
// the library really ran. Usage (from web/):  node scripts/check-map-frames.mjs     (CHROME_BIN overrides "google-chrome")
import { createServer } from 'vite';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const chrome = process.env.CHROME_BIN || 'google-chrome';
console.log('browser:', execFileSync(chrome, ['--version'], { encoding: 'utf8' }).trim());

const server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' });
let fleetHtml, tripHtml, liveHtml, liveFarHtml, liveTrailHtml, liveReplayHtml, historyHtml, leafletTag;
try {
  const fleet = await server.ssrLoadModule('/src/FleetPositionMap.tsx');
  const trip = await server.ssrLoadModule('/src/TripLiveMap.tsx');
  const live = await server.ssrLoadModule('/src/LiveFleetMap.tsx');
  const inline = await server.ssrLoadModule('/src/leafletInline.ts');
  leafletTag = inline.leafletScriptTag;

  const position = (id, lat, lon, state, driver) => ({
    vehicle_id: id, plate: `ABC ${id}00`, driver_name: `Driver ${id}`, driver_id: driver, latitude: lat, longitude: lon,
    recorded_at: '2026-11-26T10:00:00Z', speed_kmh: 42, accuracy_m: 8, age_seconds: 5, state, trip_active: true,
    geofences: [{ id: 'z1', name: 'Yard', status: 'inside' }],
  });
  fleetHtml = fleet.buildFleetMapHtml({
    lang: 'en', showPassive: true,
    positions: [position(1, 26.31, 50.2, 'moving', 11), position(2, 26.32, 50.21, 'stationary', 12), position(3, null, null, 'stale', 13)],
    zones: [
      { id: 'z1', name: 'Yard', latitude: 26.3, longitude: 50.2, radius_m: 300, mode: 'allowed', shape: 'circle' },
      { id: 'z2', name: 'Restricted', latitude: 26.4, longitude: 50.3, radius_m: 200, mode: 'restricted', shape: 'polygon', polygon_points: [[26.4, 50.3], [26.41, 50.31], [26.39, 50.32]] },
    ],
    events: [
      { id: 1, driver_id: 11, type: 'speeding', latitude: 26.305, longitude: 50.205, recorded_at: '2026-11-26T10:01:00Z', value: 130, layer: 'active' },
      { id: 2, driver_id: 12, type: 'harsh_braking', latitude: 26.306, longitude: 50.206, recorded_at: '2026-11-26T10:02:00Z', value: 9, layer: 'passive' },
    ],
  });
  // The Live Tracking frame normally gets its data by message from the page; here the same payload is put inside the frame.
  const liveData = {
    showPassive: true,
    zones: [
      { id: 'z1', name: 'Yard', latitude: 26.3, longitude: 50.2, radius_m: 300, mode: 'allowed', shape: 'circle' },
      { id: 'z2', name: 'Restricted', latitude: 26.4, longitude: 50.3, radius_m: 200, mode: 'restricted', shape: 'polygon', polygon_points: [[26.4, 50.3], [26.41, 50.31], [26.39, 50.32]] },
    ],
    events: [
      { id: 1, driver_id: 11, type: 'speeding', latitude: 26.305, longitude: 50.205, recorded_at: '2026-11-26T10:01:00Z', value: 130, layer: 'active' },
      { id: 2, driver_id: 12, type: 'excessive_harsh_braking', latitude: 26.325, longitude: 50.215, recorded_at: '2026-11-26T10:02:00Z', value: 9, layer: 'passive' },
      { id: 3, driver_id: 12, type: 'speeding_session', latitude: 26.326, longitude: 50.216, recorded_at: '2026-11-26T10:02:00Z', value: 40, layer: 'active' },
    ],
  };
  liveHtml = live.buildLiveMapHtml({ lang: 'en', initial: live.liveMapPayload({ ...liveData,
    positions: [position(1, 26.31, 50.2, 'moving', 11), position(2, 26.32, 50.21, 'stationary', 12), position(3, null, null, 'stale', 13)] }) });
  // Two vehicles 100 m apart and a third 300 km away: zoomed out to show all three, the two become one counted bubble.
  liveFarHtml = live.buildLiveMapHtml({ lang: 'en', initial: live.liveMapPayload({ zones: [],
    // three events within 60 m of each other: zoomed out they are one disc split in the colours of their kinds
    events: [{ id: 1, driver_id: 11, type: 'speeding', latitude: 26.31, longitude: 50.2, recorded_at: '2026-11-26T10:01:00Z', value: 130, layer: 'active' },
      { id: 2, driver_id: 11, type: 'harsh_braking', latitude: 26.3102, longitude: 50.2002, recorded_at: '2026-11-26T10:01:30Z', value: 3, layer: 'active' },
      { id: 3, driver_id: 11, type: 'harsh_braking', latitude: 26.3104, longitude: 50.2004, recorded_at: '2026-11-26T10:02:00Z', value: 3, layer: 'active' }],
    positions: [position(1, 26.31, 50.2, 'moving', 11), position(2, 26.3105, 50.2008, 'stationary', 12), position(4, 24.7, 46.7, 'moving', 14)] }) });
  // A selected vehicle with the route of its trip behind it: slow, then fast, then slow again (three coloured stretches) and one event.
  liveTrailHtml = live.buildLiveMapHtml({ lang: 'en', initial: live.liveMapPayload({ zones: [], events: [], selectedVehicleId: 1, follow: true,
    positions: [position(1, 26.31, 50.2, 'moving', 11)],
    trail: { tripId: 7, points: [[26.3, 50.19, 20], [26.302, 50.192, 30], [26.304, 50.194, 95], [26.306, 50.196, 100], [26.308, 50.198, 35], [26.31, 50.2, 30]],
      stretches: [{ path: [[26.304, 50.194], [26.306, 50.196]], top: 100, severe: false }],
      events: [{ type: 'speeding', label: 'Speeding', detail: '100 km/h', latitude: 26.306, longitude: 50.196, recorded_at: '2026-11-26T10:01:00Z' },
        { type: 'harsh_cornering', label: 'Harsh cornering', detail: '14 km/h/s', latitude: 26.308, longitude: 50.198, recorded_at: '2026-11-26T10:02:00Z' }] } }) });
  // A past trip being replayed (the blue arrow) and the point "nearest vehicles" are measured from, with plates always shown.
  liveReplayHtml = live.buildLiveMapHtml({ lang: 'en', initialReplay: { latitude: 26.305, longitude: 50.195, heading: 45 },
    initial: live.liveMapPayload({ zones: [], events: [], labels: true, pin: [26.32, 50.21], picking: true,
      positions: [position(1, 26.31, 50.2, 'moving', 11), position(2, 26.33, 50.22, 'stationary', 12)] }) });
  // Historical Tracking uses the same frame with no vehicles: a day's route, its numbered stops and a search area.
  historyHtml = live.buildLiveMapHtml({ lang: 'en', initial: live.liveMapPayload({ zones: [], events: [], positions: [],
    trail: { tripId: 9, points: [[26.3, 50.19, 30], [26.302, 50.192, 35], [26.31, 50.2, 30]], events: [] },
    stops: [{ n: 1, latitude: 26.3, longitude: 50.19, label: '1 · Parked', parked: true }, { n: 2, latitude: 26.302, longitude: 50.192, label: '2 · Idle', parked: false }],
    area: { latitude: 26.31, longitude: 50.2, radius_m: 250 } }) });
  const points = [0, 1, 2, 3, 4, 5].map(i => ({ latitude: 26.3 + i * 0.002, longitude: 50.2 + i * 0.002, recorded_at: new Date(Date.UTC(2026, 10, 26, 10, i)).toISOString(), speed_kmh: 40 + i }));
  tripHtml = trip.buildTripMapHtml({
    isAr: false, maptilerKey: 'ci-placeholder', autoPlay: false, overlayRoutes: [],
    layers: { route: true, events: true, labels: true, direction: true },
    route: {
      trip_id: 7, status: 'completed', started_at: points[0].recorded_at, ended_at: points[5].recorded_at, distance_km: 3.2, points,
      violations: [{ id: 1, type: 'speeding', value: 120, latitude: points[2].latitude, longitude: points[2].longitude, recorded_at: points[2].recorded_at }],
      start: points[0], end: points[5],
    },
  });
} finally {
  await server.close();
}

const dir = mkdtempSync(join(tmpdir(), 'map-frames-'));
function render(name, html) {
  const file = join(dir, `${name}.html`);
  writeFileSync(file, html);
  return rendered(execFileSync(chrome, [
    '--headless=new', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage',
    '--host-resolver-rules=MAP * ~NOTFOUND', // nothing can be fetched: no CDN, no tiles
    '--virtual-time-budget=10000', '--dump-dom', pathToFileURL(file).href,
  ], { encoding: 'utf8', timeout: 90000, maxBuffer: 64 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'] }));
}
// dump-dom also prints the page's own <script> and <style> text (Leaflet's code and stylesheet contain class names and message
// strings), so every check looks at the rendered markup only.
const rendered = dom => dom.replace(/<script\b[\s\S]*?<\/script>/g, '').replace(/<style\b[\s\S]*?<\/style>/g, '');
const count = (dom, pattern) => (dom.match(pattern) || []).length;
// Only the shapes Leaflet draws on the map (its overlay <svg>); the attribution control has a small flag icon with 3 <path>s of its own.
const paths = dom => count((dom.match(/<svg\b[^>]*leaflet-zoom-animated[\s\S]*?<\/svg>/) || [''])[0], /<path\b/g);
// Match the class attribute only: the inlined Leaflet stylesheet also contains these class names as text.
const hasClass = (dom, name) => new RegExp(`class="[^"]*\\b${name}\\b`).test(dom);
const markers = dom => count(dom, /class="[^"]*\bleaflet-marker-icon\b/g);

let failures = 0;
function expect(label, ok, detail = '') {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}${detail ? ` (${detail})` : ''}`);
  if (!ok) failures += 1;
}

for (const [name, html] of [['fleet', fleetHtml], ['trip', tripHtml], ['live', liveHtml]]) {
  expect(`${name}: the frame has no reference to a CDN`, !/unpkg\.com|cdn\./i.test(html));
  expect(`${name}: Leaflet is inline in the frame`, html.includes(leafletTag));
}

const fleetDom = render('fleet', fleetHtml);
expect('fleet: the map container exists', hasClass(fleetDom, 'leaflet-container'));
expect('fleet: 2 vehicles + 2 events + 2 geofences are drawn (6 shapes)', paths(fleetDom) === 6, `${paths(fleetDom)} shapes`);
expect('fleet: both geofence labels are markers', markers(fleetDom) === 2, `${markers(fleetDom)} markers`);
expect('fleet: the legend is there', fleetDom.includes('class="legend"'));

const liveDom = render('live', liveHtml);
const vehicleMarkers = dom => count(dom, /class="[^"]*\bveh\b/g);
const bubbles = dom => count(dom, /class="[^"]*\bcluster\b/g);
expect('live: the map container exists', hasClass(liveDom, 'leaflet-container'));
expect('live: 2 vehicles are markers, the one without a position is not', vehicleMarkers(liveDom) === 2, `${vehicleMarkers(liveDom)} vehicle markers`);
const eventMarks = dom => count(dom, /class="[^"]*\bev\b[^"]*"/g);
const eventDiscs = dom => count(dom, /class="evb"/g);
expect('live: 2 geofences are the only shapes; events are marks now', paths(liveDom) === 2, `${paths(liveDom)} shapes`);
expect('live: 2 events are 2 marks (the speeding-session event is not drawn), the reference one faded', eventMarks(liveDom) === 2 && count(liveDom, /class="[^"]*\bev faded\b/g) === 1, `${eventMarks(liveDom)} marks`);
expect('live: the excessive event is the larger mark with a ring', /<svg[^>]*width="30"[^>]*viewBox="-3 -3 34 34"/.test(liveDom) && /<svg[^>]*width="24"[^>]*viewBox="0 0 28 28"/.test(liveDom));
expect('live: 2 vehicles + 2 geofence labels + 2 event marks are the only markers, no bubble', markers(liveDom) === 6 && bubbles(liveDom) === 0 && eventDiscs(liveDom) === 0, `${markers(liveDom)} markers, ${bubbles(liveDom)} bubbles`);
expect('live: plates are written on the markers', liveDom.includes('<span class="plate">ABC 100</span>'));
expect('live: the legend and the fit button are there', liveDom.includes('class="legend"') && liveDom.includes('id="fit"'));
const liveFarDom = render('live-far', liveFarHtml);
expect('live: zoomed out, two close vehicles are one bubble with "2" and the far one stays a marker', bubbles(liveFarDom) === 1 && vehicleMarkers(liveFarDom) === 1 && /class="[^"]*\bcluster\b[^>]*><b>2<\/b>/.test(liveFarDom), `${bubbles(liveFarDom)} bubbles, ${vehicleMarkers(liveFarDom)} vehicle markers`);
expect('live: zoomed out, three events at one place are one disc with "3" in the colours of their kinds', eventDiscs(liveFarDom) === 1 && eventMarks(liveFarDom) === 0 && /conic-gradient/.test(liveFarDom) && /class="evb"[^>]*><b>3<\/b>/.test(liveFarDom), `${eventDiscs(liveFarDom)} discs, ${eventMarks(liveFarDom)} marks`);
const liveTrailDom = render('live-trail', liveTrailHtml);
expect('live: the trail is a white line, 3 coloured stretches, the start and the speeding stretch (6 shapes)', paths(liveTrailDom) === 6, `${paths(liveTrailDom)} shapes`);
expect('live: speeding is road with its top speed, not a pin; the cornering event is a mark', liveTrailDom.includes('<span class="spd">100</span>') && eventMarks(liveTrailDom) === 1, `${eventMarks(liveTrailDom)} marks`);
expect('live: with a trail the speed colours are explained and the vehicle is marked as selected', hasClass(liveTrailDom, 'has-trail') && /class="[^"]*\bveh\b[^"]*\bsel\b/.test(liveTrailDom));
expect('live: without a trail the speed colours are not shown', !hasClass(liveDom, 'has-trail'));
const liveReplayDom = render('live-replay', liveReplayHtml);
expect('live: the replayed vehicle is one blue arrow, apart from the 2 vehicles', count(liveReplayDom, /class="[^"]*\bghost\b/g) === 1 && vehicleMarkers(liveReplayDom) === 2, `${count(liveReplayDom, /class="[^"]*\bghost\b/g)} replay markers, ${vehicleMarkers(liveReplayDom)} vehicle markers`);
expect('live: the nearest-point pin is drawn and the map waits for a click', liveReplayDom.includes('<div class="pin"></div>') && /<body[^>]*class="[^"]*\bpicking\b/.test(liveReplayDom));
expect('live: "plates always" shows plates at any zoom', /<body[^>]*class="[^"]*\blabels\b/.test(liveReplayDom));
const historyDom = render('history', historyHtml);
expect('history: with no vehicles the route is still drawn (white line, 1 stretch, start) with the search area (4 shapes)', paths(historyDom) === 4 && vehicleMarkers(historyDom) === 0, `${paths(historyDom)} shapes`);
expect('history: 2 numbered stops, the idle one marked', count(historyDom, /<div class="stop[ "]/g) === 2 && historyDom.includes('<div class="stop idle">2</div>'));
expect('history: the vehicle status legend is not shown where there are no vehicles', /<body[^>]*class="[^"]*\bno-vehicles\b/.test(historyDom) && !/<body[^>]*class="[^"]*\bno-vehicles\b/.test(liveDom));

const tripDom = render('trip', tripHtml);
expect('trip: the map container exists', hasClass(tripDom, 'leaflet-container'));
expect('trip: route, travelled line, start, end and vehicle are drawn (5 shapes) and the event is a mark of its kind', paths(tripDom) === 5 && count(tripDom, /class="[^"]*\bev\b[^"]*"/g) === 1, `${paths(tripDom)} shapes`);
expect('trip: the library error message is absent', !/id="map"[^>]*>\s*Map library unavailable/.test(tripDom));
expect('trip: the playback bar has timed data', tripDom.includes('id="playback"') && !tripDom.includes('Not enough timed points') && !/<output id="progress"[^>]*>—/.test(tripDom));

// Control: without the Leaflet script the same checks must fail, otherwise a pass above would prove nothing.
const brokenFleet = render('fleet-without-leaflet', fleetHtml.split(leafletTag).join(''));
const brokenTrip = render('trip-without-leaflet', tripHtml.split(leafletTag).join(''));
const brokenLive = render('live-without-leaflet', liveHtml.split(leafletTag).join(''));
expect('control: live frame without Leaflet draws nothing', !hasClass(brokenLive, 'leaflet-container') && vehicleMarkers(brokenLive) === 0);
expect('control: fleet frame without Leaflet draws nothing', !hasClass(brokenFleet, 'leaflet-container') && paths(brokenFleet) === 0);
expect('control: trip frame without Leaflet shows the error', /id="map"[^>]*>\s*Map library unavailable/.test(brokenTrip) && paths(brokenTrip) === 0);

if (failures) {
  const svg = dom => (dom.match(/<svg\b[^>]*>[\s\S]*?<\/svg>/) || ['(no svg)'])[0].slice(0, 1500);
  console.error('--- fleet overlay svg:', svg(fleetDom));
  console.error('--- trip overlay svg:', svg(tripDom));
  console.error('--- live markers:', (liveDom.match(/<div class="leaflet-pane leaflet-marker-pane"[\s\S]{0,1500}/) || ['(none)'])[0]);
  console.error('--- live (far) markers:', (liveFarDom.match(/<div class="leaflet-pane leaflet-marker-pane"[\s\S]{0,1500}/) || ['(none)'])[0]);
  console.error(`${failures} map frame check(s) failed`);
  process.exit(1);
}
console.log('map frames: all checks passed');
