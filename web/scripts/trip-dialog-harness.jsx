// Browser-side half of scripts/check-trip-dialog.mjs (CI only, never part of the production bundle).
// It mounts the REAL trips table (src/TripsTable.tsx) and the REAL trip dialog (src/TripDialog.tsx), wired the way App.tsx wires them,
// against eleven made-up trips, drives them the way a manager does (clicks, typing, keys) and writes every check as JSON into <pre id="out">.
// The hash chooses the run:  "#ar" Arabic (right-to-left), "#viewer" a person who may not delete, and the CONTROL runs "#escape",
// "#stack", "#overflow" where ONE thing is broken on purpose (Esc is swallowed / the map is put under the details / a tile is too wide):
// the matching checks must then FAIL, which proves they can tell good from bad.
import { useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import TripsTable from '../src/TripsTable';
import TripDialog from '../src/TripDialog';
import { DEFAULT_SORT, canAddCompare, chronologicalIds, neighbour, sortTrips } from '../src/tripDialogUi';

const FLAGS = new Set(window.location.hash.slice(1).split(',').filter(Boolean));
const LANG = FLAGS.has('ar') ? 'ar' : 'en';
const VIEWER = FLAGS.has('viewer');
const BREAK = ['escape', 'stack', 'overflow'].find((flag) => FLAGS.has(flag)) || '';
const PICTURES = FLAGS.has('shots'); // the runner takes a picture at every stage (NQ_SCREENSHOT_DIR); nothing is broken
const results = [];
const errors = [];
window.addEventListener('error', (event) => errors.push(String(event.message)));
window.addEventListener('unhandledrejection', (event) => errors.push(String(event.reason && event.reason.message ? event.reason.message : event.reason)));
const check = (name, ok, detail = '') => results.push({ name, ok: Boolean(ok), detail: String(detail) });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const text = (el) => (el ? el.textContent.replace(/\s+/g, ' ').trim() : '');
const L = (en, ar) => (LANG === 'ar' ? ar : en);
const digits = (value) => String(value).replace(/[٠-٩]/g, (d) => '٠١٢٣٤٥٦٧٨٩'.indexOf(d));
async function waitFor(fn, ms = 4000) {
  const end = Date.now() + ms;
  while (Date.now() < end) { const value = fn(); if (value) return value; await sleep(20); }
  return null;
}
async function pause(stage) { // picture mode only: wait until the runner has taken the picture
  if (!PICTURES) return;
  window.__stage = stage;
  await waitFor(() => window.__resume === stage, 15000);
}

if (BREAK === 'stack') document.head.insertAdjacentHTML('beforeend', '<style>.nq-trip-body{display:block !important}</style>');
if (BREAK === 'overflow') document.head.insertAdjacentHTML('beforeend', '<style>.nq-trip-tiles dd{white-space:nowrap;min-width:900px}</style>');
if (BREAK === 'escape') document.addEventListener('keydown', (event) => { if (event.key === 'Escape') event.stopImmediatePropagation(); }, true);

// ---------------------------------------------------------------- the made-up data

const VEHICLES = [
  { id: 1, plate_number: '1234 ABC', make_model: 'Toyota Hilux', vehicle_class: 'LV' },
  { id: 2, plate_number: '5678 XYZ', make_model: 'Volvo FH', vehicle_class: 'HV' },
];
const START_1 = Date.parse('2026-11-30T05:00:00Z');
// [id, vehicle, driver, minutes (null = still running), km, max km/h, events]
const ROWS = [
  [1, 1, 'Ali Hassan', 90, 42.5, 138, 2], [2, 2, 'Omar Saleh', 20, 8.2, 64, 0], [3, 1, 'Ali Hassan', null, 15.1, 71, 0], [4, 2, 'Omar Saleh', 35, 22.0, 80, 1],
  [5, 1, 'Ali Hassan', 5, 0.4, null, 0], [6, 2, 'Omar Saleh', 12, 3.3, 40, 0], [7, 1, 'Ali Hassan', 50, 31.7, 95, 0], [8, 2, 'Omar Saleh', 60, 44.9, 101, 1],
  [9, 1, 'Ali Hassan', 120, 120.45, 122, 0], [10, 2, 'Omar Saleh', 25, 12.0, 70, 0], [11, 1, 'Ali Hassan', 30, 18.6, 88, 0],
];
const TRIPS = ROWS.map(([id, vehicle, driver, minutes, km, max, events]) => {
  const started = START_1 - (id - 1) * 3 * 3600e3; // trip 1 is the newest, so the default order is 1, 2, 3 ...
  return {
    id, vehicle_id: vehicle, driver_id: vehicle, driver_name: driver, started_at: new Date(started).toISOString(),
    ended_at: minutes == null ? null : new Date(started + minutes * 60e3).toISOString(), status: minutes == null ? 'active' : 'completed',
    distance_km: km, max_speed_kmh: max, event_count: events,
  };
});
function routeFor(id) {
  const trip = TRIPS.find((item) => item.id === id);
  const from = Date.parse(trip.started_at);
  const to = trip.ended_at ? Date.parse(trip.ended_at) : from + 20 * 60e3;
  const count = id === 6 ? 0 : 12; // trip 6 has no GPS points at all
  const points = Array.from({ length: count }, (_, i) => ({
    latitude: 24.7 + i * 0.01 + id * 0.002, longitude: 46.7 + i * 0.012, recorded_at: new Date(from + ((to - from) * i) / (count - 1)).toISOString(), speed_kmh: 40 + i * 3, accuracy_m: 5,
  }));
  const violations = id === 1
    ? [
      { id: 102, type: 'harsh_braking', value: 4.5, latitude: 24.75, longitude: 46.75, recorded_at: '2026-11-30T05:40:00+00:00' },
      { id: 101, type: 'speeding', value: 132, latitude: 24.72, longitude: 46.72, recorded_at: '2026-11-30T05:20:00+00:00' },
    ]
    : id === 4 ? [{ id: 103, type: 'geofence_exit', value: 0, latitude: 24.7, longitude: 46.7, recorded_at: new Date(from + 600e3).toISOString() }] : [];
  return {
    trip_id: id, status: trip.status, started_at: trip.started_at, ended_at: trip.ended_at, distance_km: trip.distance_km, max_speed_kmh: trip.max_speed_kmh,
    points, start: points[0] || null, end: points[count - 1] || null, violations, truncated: false,
  };
}
const fetchRoute = (id) => new Promise((resolve, reject) => {
  if (id === 4) { window.__release4 = () => resolve(routeFor(4)); return; } // trip 4 loads slowly: the page can look at the loading state
  if (id === 5) { setTimeout(() => reject(new Error('The server could not be reached')), 20); return; } // trip 5 fails
  setTimeout(() => resolve(routeFor(id)), 30);
});
const log = { deletedEvents: [], deletedTrips: [], kml: 0, errors: [] };

// ---------------------------------------------------------------- the page: the same wiring as App.tsx

function Host() {
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState(DEFAULT_SORT);
  const [openId, setOpenId] = useState(null);
  const [route, setRoute] = useState(null);
  const [loading, setLoading] = useState(false);
  const [layers, setLayers] = useState({ route: true, events: true, labels: true, direction: true });
  const [compare, setCompare] = useState({});
  const [busy, setBusy] = useState([]);
  const [playing, setPlaying] = useState(false);
  const [queue, setQueue] = useState([]);
  const [cursor, setCursor] = useState(0);
  const request = useRef(0);
  window.__layers = layers;

  const vehicleFor = (trip) => VEHICLES.find((v) => v.id === trip.vehicle_id);
  const needle = search.trim().toLowerCase();
  const filtered = TRIPS.filter((t) => !needle || `${t.id} ${t.driver_name} ${vehicleFor(t)?.plate_number} ${vehicleFor(t)?.make_model}`.toLowerCase().includes(needle));
  const shown = sortTrips(filtered, sort.key, sort.dir, (t) => vehicleFor(t)?.plate_number || '', Date.now());
  const canDelete = !VIEWER;

  async function view(id) {
    const mine = ++request.current;
    setOpenId(id); setLoading(true);
    try { const r = await fetchRoute(id); if (mine === request.current) setRoute(r); } catch (e) { if (mine === request.current) log.errors.push(String(e)); } finally { if (mine === request.current) setLoading(false); }
  }
  const stopQueue = () => { setPlaying(false); setQueue([]); setCursor(0); };
  async function startQueue(ids) { if (!ids.length) return; setQueue(ids); setCursor(0); setPlaying(true); await view(ids[0]); }
  async function nextInQueue() { const next = cursor + 1; if (next >= queue.length) { stopQueue(); return; } setCursor(next); await view(queue[next]); }
  async function toggleCompare(id) {
    if (!compare[id] && Object.keys(compare).length >= 8) return;
    if (compare[id]) { setCompare((old) => { const copy = { ...old }; delete copy[id]; return copy; }); return; }
    setBusy((old) => [...old, id]);
    try { const r = await fetchRoute(id); setCompare((old) => ({ ...old, [id]: r })); } catch (e) { log.errors.push(String(e)); } finally { setBusy((old) => old.filter((x) => x !== id)); }
  }
  const close = () => { request.current += 1; setOpenId(null); setRoute(null); setLoading(false); setCompare({}); stopQueue(); };

  const open = shown.find((t) => t.id === openId);
  const ids = shown.map((t) => t.id);
  const move = (id) => () => { if (id === null) return; stopQueue(); void view(id); };
  const prevId = open ? neighbour(ids, open.id, -1) : null;
  const nextId = open ? neighbour(ids, open.id, 1) : null;
  const plotted = Object.keys(compare).map(Number);
  return (
    <div>
      <h1 style={{ margin: '0 0 12px', fontSize: 18 }}>Historical tracking</h1>
      <TripsTable lang={LANG} trips={shown} loaded={TRIPS.length} vehicleFor={vehicleFor} search={search} onSearch={setSearch} sort={sort} onSort={setSort}
        onOpen={(id) => void view(id)} onPlay={() => void startQueue(chronologicalIds(shown))} playDisabled={!shown.length || loading}
        onDelete={canDelete ? (id) => log.deletedTrips.push(id) : null} onResetFilters={() => { setSearch(''); setSort(DEFAULT_SORT); }} />
      {open && (
        <TripDialog lang={LANG} trip={open} vehicle={vehicleFor(open)} route={route && route.trip_id === open.id ? route : null} loading={loading}
          position={ids.indexOf(open.id) + 1} total={ids.length} onPrev={prevId === null ? null : move(prevId)} onNext={nextId === null ? null : move(nextId)}
          layers={layers} onLayers={setLayers} compareRoutes={Object.values(compare)} compareBusy={busy} onToggleCompare={(id) => void toggleCompare(id)}
          compareOptions={shown.filter((t) => canAddCompare(plotted, t.id, open.id)).map((t) => ({ id: t.id, label: `#${t.id} · ${vehicleFor(t)?.plate_number}` }))}
          queue={{ playing, position: cursor + 1, length: playing ? queue.length : shown.length, canStart: shown.length > 0 }}
          onPlayQueue={() => void startQueue(chronologicalIds(shown))} onStopQueue={stopQueue} onPlaybackEnded={() => void nextInQueue()}
          canDelete={canDelete} onDeleteTrip={() => { log.deletedTrips.push(open.id); close(); }} onDeleteEvent={(eventId) => log.deletedEvents.push(eventId)}
          onExportKml={() => { log.kml += 1; }} onClose={close} />
      )}
    </div>
  );
}

// ---------------------------------------------------------------- the checks

const rows = () => $$('.nq-trips-row');
const rowOf = (id) => rows().find((row) => text($('.nq-trips-open', row)) === `#${id}`);
const dialog = () => $('.nq-trip-dialog');
const titleText = () => text($('.nq-trip-title h2'));
const countText = () => text($('.nq-trip-count'));
const tiles = () => Object.fromEntries($$('.nq-trip-tiles > div').map((tile) => [text($('dt', tile)), text($('dd', tile))]));
const setValue = (el, value) => {
  const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }));
};
const keydown = (key, shiftKey = false) => { const target = document.activeElement || document.body; const event = new KeyboardEvent('keydown', { key, shiftKey, bubbles: true, cancelable: true }); target.dispatchEvent(event); return event; };
const buttonByLabel = (label) => $$('.nq-trip-dialog button').find((b) => (b.getAttribute('aria-label') || text(b)) === label || text(b).startsWith(label));
const focusables = () => $$('.nq-trip-dialog button:not([disabled]),.nq-trip-dialog select:not([disabled]),.nq-trip-dialog input:not([disabled]),.nq-trip-dialog iframe').filter((el) => el.getClientRects().length > 0);
const settled = () => dialog() && dialog().getAnimations().every((a) => a.playState === 'finished'); // the window slides in for a moment: measure after that
async function openTrip(id) { rowOf(id).querySelector('.nq-trips-open').focus(); rowOf(id).querySelector('.nq-trips-open').click(); return waitFor(() => dialog() && countText() && !text(dialog()).includes(L('Loading the recorded route…', 'جار تحميل المسار المسجل…')) && settled() ? dialog() : null); }
const closeDialog = async () => { (buttonByLabel(L('Close', 'إغلاق')) || {}).click?.(); await waitFor(() => !dialog()); };

async function run() {
  const phone = window.innerWidth < 720;
  const shape = (name) => `${phone ? 'phone' : 'desktop'}: ${name}`;
  await waitFor(() => rows().length === 11, 8000); // React draws the page after this function starts

  // ---- the table
  check('table: one row for each of the eleven trips', rows().length === 11, rows().length);
  const startHead = $$('.nq-trips-table th').find((th) => th.getAttribute('aria-sort'));
  check('table: it starts newest first and says so on the Start column', startHead && startHead.getAttribute('aria-sort') === 'descending' && text(startHead).startsWith(L('Start', 'البداية')), startHead && text(startHead));
  check('table: the first row is the newest trip (#1) and shows plate, class and driver', text(rows()[0]).includes('#1') && text(rows()[0]).includes('1234 ABC') && text(rows()[0]).includes('LV') && text(rows()[0]).includes('Ali Hassan'), text(rows()[0]));
  check('table: a heavy vehicle is marked HV', text(rowOf(2)).includes('HV'), text(rowOf(2)));
  check('table: a trip still running says "in progress" and "active"', text(rowOf(3)).includes(L('In progress', 'جارية')) && text(rowOf(3)).includes(L('Active', 'جارية')), text(rowOf(3)));
  if (phone) {
    const row = rows()[0];
    const head = $('.nq-trips-table thead').getBoundingClientRect();
    check(shape('each trip is a card, the column titles are hidden'), getComputedStyle(row).display === 'grid' && head.width <= 2 && head.height <= 2, `${getComputedStyle(row).display} ${head.width}x${head.height}`);
    check(shape('every card has its labels (data-label) and nothing is wider than the screen'), $$('td', row).every((td) => td.getAttribute('data-label') || td.querySelector('[aria-haspopup]')) && document.documentElement.scrollWidth <= window.innerWidth + 1, `${document.documentElement.scrollWidth} > ${window.innerWidth}`);
  } else {
    const head = $('.nq-trips-table thead').getBoundingClientRect();
    check(shape('the column titles are shown above the rows'), head.height > 20 && head.width > 600, `${head.width}x${head.height}`);
  }
  await pause('table');

  // sorting
  $$('.nq-trips-table th button').find((b) => text(b).startsWith(L('Distance', 'المسافة'))).click();
  await waitFor(() => $$('.nq-trips-table th').some((th) => th.getAttribute('aria-sort') === 'descending' && text(th).startsWith(L('Distance', 'المسافة'))));
  check('sort: Distance, biggest first (trip 9, 120.45)', text(rows()[0]).includes('#9') && text(rows()[0]).includes('120.45'), text(rows()[0]));
  $$('.nq-trips-table th button').find((b) => text(b).startsWith(L('Distance', 'المسافة'))).click();
  await waitFor(() => $$('.nq-trips-table th').some((th) => th.getAttribute('aria-sort') === 'ascending'));
  check('sort: pressed again, smallest first (trip 5, 0.40)', text(rows()[0]).includes('#5') && text(rows()[0]).includes('0.40'), text(rows()[0]));
  check('sort: only one column is marked at a time', $$('.nq-trips-table th[aria-sort]').length === 1, $$('.nq-trips-table th[aria-sort]').length);
  $$('.nq-trips-table th button').find((b) => text(b).startsWith(L('Start', 'البداية'))).click();
  await waitFor(() => text(rows()[0]).includes('#1'));
  check('sort: the Start column brings the newest trip back first', text(rows()[0]).includes('#1'));

  // search
  const search = $('.nq-trips-search input');
  setValue(search, 'omar');
  await waitFor(() => rows().length === 5);
  check('search: a driver\'s name keeps only that driver\'s five trips', rows().length === 5 && rows().every((r) => text(r).includes('Omar')), rows().length);
  setValue(search, 'zzzz');
  await waitFor(() => $('.nq-trips-empty'));
  check('search: nothing found shows a clear message and a way back', $('.nq-trips-empty') && text($('.nq-trips-empty')).includes(L('No matching trips', 'لا توجد رحلات مطابقة')) && $('.nq-trips-empty button'));
  check('search: "Play filtered trips" is off when there is nothing to play', $('.nq-trips-play').disabled);
  $('.nq-trips-empty button').click();
  await waitFor(() => rows().length === 11);
  check('search: the way back brings all eleven trips back', rows().length === 11 && search.value === '', `${rows().length} rows, search "${search.value}"`);

  // the three-dot menu
  const menuButton = (id) => $('[aria-haspopup="menu"]', rowOf(id));
  menuButton(1).click();
  const menu = await waitFor(() => $('[role="menu"]'));
  const items = $$('[role="menuitem"]').map(text);
  check('menu: the row has a three-dot menu that does not open the trip by itself', menu && !dialog(), `${items.length} items`);
  check('menu: an administrator sees Open and Delete for a finished trip', items.length === (VIEWER ? 1 : 2) && items[0] === L('Open details and route', 'فتح التفاصيل والمسار') && (VIEWER || items[1] === L('Delete trip', 'حذف الرحلة')), items.join(' | '));
  await pause('menu');
  keydown('Escape');
  await waitFor(() => !$('[role="menu"]'));
  menuButton(3).click();
  await waitFor(() => $('[role="menu"]'));
  check('menu: a trip still running can be opened but not deleted', $$('[role="menuitem"]').length === 1, $$('[role="menuitem"]').map(text).join(' | '));
  keydown('Escape');
  await waitFor(() => !$('[role="menu"]'));
  if (!VIEWER) {
    menuButton(2).click();
    await waitFor(() => $('[role="menu"]'));
    $$('[role="menuitem"]').find((el) => text(el) === L('Delete trip', 'حذف الرحلة')).click();
    await waitFor(() => log.deletedTrips.includes(2));
    check('menu: Delete trip asks for trip 2 to be deleted and does not open the dialog', log.deletedTrips.includes(2) && !dialog(), `${log.deletedTrips}`);
  }
  menuButton(1).click();
  await waitFor(() => $('[role="menu"]'));
  $$('[role="menuitem"]')[0].click();
  const viaMenu = await waitFor(() => dialog());
  check('menu: "Open details and route" opens the dialog', viaMenu && titleText().includes('1234 ABC'), titleText());
  await closeDialog();

  // ---- the dialog, trip 1 (finished, two events)
  if (!await openTrip(1)) { check('dialog: it opens for trip 1', false, 'no dialog'); return; }
  const box = dialog();
  const opener = rowOf(1).querySelector('.nq-trips-open');
  check('dialog: it is a modal dialog named after the vehicle', box.getAttribute('role') === 'dialog' && box.getAttribute('aria-modal') === 'true' && $('#' + CSS.escape(box.getAttribute('aria-labelledby'))).textContent.includes('1234 ABC'), box.getAttribute('aria-labelledby'));
  check('dialog: the title has the plate and the driver', titleText().includes('1234 ABC') && titleText().includes('Ali Hassan'), titleText());
  check('dialog: the chips say completed, trip number, class and model', [L('Completed', 'مكتملة'), '#1', L('LV · Light vehicle', 'LV · مركبة خفيفة'), 'Toyota Hilux'].every((s) => text($('.nq-trip-chips')).includes(s)), text($('.nq-trip-chips')));
  check('dialog: the language sets the direction', box.getAttribute('dir') === (LANG === 'ar' ? 'rtl' : 'ltr'), box.getAttribute('dir'));
  check('dialog: focus is on the Close button', document.activeElement && document.activeElement.getAttribute('aria-label') === L('Close', 'إغلاق'), document.activeElement && document.activeElement.outerHTML.slice(0, 60));
  check('dialog: the page behind cannot be reached or scrolled', $('#root').hasAttribute('inert') && document.body.style.overflow === 'hidden', `inert=${$('#root').hasAttribute('inert')} overflow=${document.body.style.overflow}`);
  check('dialog: it says where this trip is in the list', digits(countText()) === '1 / 11', countText());

  const tile = tiles();
  const values = Object.values(tile);
  check('tiles: start in Saudi time (08:00)', digits(values[0]).includes('08:00'), values[0]);
  check('tiles: stop in Saudi time (09:30)', digits(values[1]).includes('09:30'), values[1]);
  check('tiles: duration 1 h 30 m', values[2] === L('1h 30m', '1س 30د'), values[2]);
  check('tiles: distance 42.50 km', values[3] === `42.50 ${L('km', 'كم')}`, values[3]);
  check('tiles: max speed 138 km/h and average 28 km/h', values[4] === `138 ${L('km/h', 'كم/س')}` && values[5] === `28 ${L('km/h', 'كم/س')}`, `${values[4]} / ${values[5]}`);
  check('tiles: two safety events (shown as an alert) and twelve GPS points', values[6] === '2' && $$('.nq-trip-tiles .is-alert').length === 1 && values[7] === '12', `${values[6]} / ${values[7]}`);

  const labels = $$('.nq-trip-timeline li strong').map(text);
  check('timeline: start, the speeding event, the braking event, the stop - in time order',
    JSON.stringify(labels) === JSON.stringify([L('Trip started', 'بداية الرحلة'), `${L('Speeding', 'تجاوز السرعة')} · 132 ${L('km/h', 'كم/س')}`, `${L('Harsh braking', 'فرملة حادة')} · 16.2 ${L('km/h/s', 'كم/س/ث')}`, L('Trip ended', 'نهاية الرحلة')]), labels.join(' | '));
  const clocks = $$('.nq-trip-timeline li small').map((el) => digits(text(el)).slice(0, 8));
  check('timeline: each line has its Saudi clock time', JSON.stringify(clocks) === JSON.stringify(['08:00:00', '08:20:00', '08:40:00', '09:30:00']), clocks.join(' | '));
  check('timeline: the start shows where the trip began', digits(text($$('.nq-trip-timeline li small')[0])).includes('24.70200, 46.70000'), text($$('.nq-trip-timeline li small')[0]));

  // layout
  const D = $('.nq-trip-details').getBoundingClientRect();
  const frame = $('.nq-trip-map-frame');
  const M = frame ? frame.getBoundingClientRect() : { left: 0, right: 0, top: 0, bottom: 0, width: 0, height: 0 };
  const R = box.getBoundingClientRect();
  check('map: the route is drawn in a frame that runs scripts only inside its sandbox', frame && (frame.getAttribute('sandbox') || '') === 'allow-scripts', frame && frame.getAttribute('sandbox'));
  if (phone) {
    check(shape('the map is on top and the details are under it'), M.bottom <= D.top + 2 && M.height >= 190 && M.width >= R.width - 2, `map ${Math.round(M.top)}-${Math.round(M.bottom)} details from ${Math.round(D.top)}`);
    check(shape('the window fills the screen'), R.width >= window.innerWidth - 1 && R.height >= window.innerHeight - 1, `${R.width}x${R.height} in ${window.innerWidth}x${window.innerHeight}`);
    const icon = $('.nq-trip-icon').getBoundingClientRect();
    check(shape('buttons are big enough to touch (at least 32 px)'), icon.width >= 32 && icon.height >= 32, `${icon.width}x${icon.height}`);
  } else {
    const beside = Math.abs(D.top - M.top) < 3 && (LANG === 'ar' ? M.right <= D.left + 1 : M.left >= D.right - 1);
    check(shape('the map is beside the details (on the ' + (LANG === 'ar' ? 'left' : 'right') + ')'), beside, `details ${Math.round(D.left)}-${Math.round(D.right)}, map ${Math.round(M.left)}-${Math.round(M.right)}`);
    check(shape('the map is the wider part and tall'), M.width > D.width && M.height >= 420, `${Math.round(M.width)}x${Math.round(M.height)} vs details ${Math.round(D.width)}`);
  }
  check(shape('the whole window is inside the screen'), R.left >= -1 && R.right <= window.innerWidth + 1 && R.top >= -1 && R.bottom <= window.innerHeight + 1, `${Math.round(R.left)},${Math.round(R.top)} ${Math.round(R.right)},${Math.round(R.bottom)}`);
  const header = $('.nq-trip-head');
  const loose = $$('.nq-trip-tiles > div, .nq-trip-timeline li, .nq-trip-chip', box).filter((el) => { const r = el.getBoundingClientRect(); return r.right > R.right + 1 || r.left < R.left - 1; });
  check('layout: nothing sticks out of the window sideways', $('.nq-trip-details').scrollWidth <= $('.nq-trip-details').clientWidth + 1 && header.scrollWidth <= header.clientWidth + 1 && loose.length === 0, `details ${$('.nq-trip-details').scrollWidth}/${$('.nq-trip-details').clientWidth}, loose ${loose.length}`);
  await pause('dialog');

  // layers, export, delete controls
  const events = $$('.nq-trip-layers input').find((input) => text(input.parentElement) === L('Events', 'الأحداث'));
  events.click();
  await waitFor(() => window.__layers.events === false);
  check('layers: switching Events off reaches the map and the box shows it', window.__layers.events === false && window.__layers.route === true && !events.checked, JSON.stringify(window.__layers));
  events.click();
  await waitFor(() => window.__layers.events === true);
  const exportButton = buttonByLabel(L('Export KML', 'تصدير KML'));
  exportButton.click();
  check('export: Export KML is on for a trip with GPS points and runs', !exportButton.disabled && log.kml === 1, `kml=${log.kml}`);
  const eventDeletes = $$('.nq-trip-timeline .is-danger');
  check(VIEWER ? 'permissions: a person who may not delete sees no delete buttons at all' : 'permissions: an administrator can delete each event and the trip',
    VIEWER ? eventDeletes.length === 0 && !$('.nq-trip-danger-zone') : eventDeletes.length === 2 && Boolean($('.nq-trip-danger-zone .danger')), `${eventDeletes.length} event buttons`);
  if (!VIEWER) {
    eventDeletes[0].click();
    check('permissions: deleting the first event asks for event 101 (the speeding one, first in time)', JSON.stringify(log.deletedEvents) === '[101]', JSON.stringify(log.deletedEvents));
  }

  // comparing trips
  const select = $('.nq-trip-compare select');
  setValue(select, '2');
  await waitFor(() => $$('.nq-trip-chiplist li').length === 1);
  check('compare: choosing a trip adds it as a chip and takes it out of the choices', text($('.nq-trip-chiplist')).includes('#2') && ![...select.options].some((o) => o.value === '2'), text($('.nq-trip-chiplist') || {}));
  $('.nq-trip-chiplist li button').click();
  await waitFor(() => !$('.nq-trip-chiplist'));
  check('compare: the little x removes it again', !$('.nq-trip-chiplist') && [...select.options].some((o) => o.value === '2'));
  for (const id of [2, 3, 6, 7, 8, 9, 10, 11]) { setValue($('.nq-trip-compare select'), String(id)); await waitFor(() => $$('.nq-trip-chiplist li').length === [2, 3, 6, 7, 8, 9, 10, 11].indexOf(id) + 1); }
  check('compare: eight extra trips can be on the map, no more', $$('.nq-trip-chiplist li').length === 8 && $('.nq-trip-compare select').disabled && text($('.nq-trip-compare select').options[0]) === L('Maximum 8 reached', 'بلغت الحد الأقصى 8'), `${$$('.nq-trip-chiplist li').length} chips`);
  $$('.nq-trip-chiplist li button')[0].click();
  await waitFor(() => $$('.nq-trip-chiplist li').length === 7);
  check('compare: removing one makes room for another', !$('.nq-trip-compare select').disabled);
  for (const b of $$('.nq-trip-chiplist li button').reverse()) b.click();
  await waitFor(() => !$('.nq-trip-chiplist'));

  // moving between trips
  check('trips: there is no trip before the first one', buttonByLabel(L('Previous trip', 'الرحلة السابقة')).disabled && !buttonByLabel(L('Next trip', 'الرحلة التالية')).disabled);
  buttonByLabel(L('Next trip', 'الرحلة التالية')).click();
  await waitFor(() => titleText().includes('5678 XYZ') && $('.nq-trip-map-frame'));
  check('trips: Next shows trip 2 (a heavy vehicle) with its own facts', digits(countText()) === '2 / 11' && text($('.nq-trip-chips')).includes(L('HV · Heavy truck', 'HV · شاحنة ثقيلة')) && tiles()[L('Distance', 'المسافة')] === `8.20 ${L('km', 'كم')}` && $$('.nq-trip-timeline .is-danger').length === 0, `${countText()} ${titleText()}`);
  check('trips: a trip without events says so', text($('.nq-trip-block')).length > 0 && text(dialog()).includes(L('No safety events were recorded for this trip.', 'لم تُسجَّل أحداث سلامة لهذه الرحلة.')));
  buttonByLabel(L('Next trip', 'الرحلة التالية')).click();
  await waitFor(() => digits(countText()) === '3 / 11' && $('.nq-trip-map-frame'));
  check('trips: a trip still running shows "in progress", cannot be deleted and has no stop line', tiles()[L('Stop', 'النهاية')] === L('In progress', 'جارية') && text($('.nq-trip-chips')).includes(L('Active', 'جارية')) && !$('.nq-trip-danger-zone') && $$('.nq-trip-timeline li').pop().classList.contains('is-running'), text($('.nq-trip-chips')));
  await pause('active');
  buttonByLabel(L('Next trip', 'الرحلة التالية')).click();
  const loadingNote = await waitFor(() => digits(countText()) === '4 / 11' && $('.nq-trip-map-note[role="status"]'));
  check('loading: a slow route shows a loading note, no map yet and the facts that are already known', loadingNote && !$('.nq-trip-map-frame') && tiles()[L('Distance', 'المسافة')] === `22.00 ${L('km', 'كم')}` && text($('.nq-trip-timeline') || $('.nq-trip-block')).length > 0, text(loadingNote || {}));
  check('loading: nothing from the trip before is shown while waiting', !text(dialog()).includes('132'), text($('.nq-trip-details')).slice(0, 80));
  await pause('loading');
  window.__release4();
  await waitFor(() => $('.nq-trip-map-frame'));
  check('loading: when it arrives the map and the geofence event appear', $('.nq-trip-map-frame') && $$('.nq-trip-timeline li strong').map(text).includes(L('Left a geofence', 'خروج من منطقة جغرافية')), $$('.nq-trip-timeline li strong').map(text).join(' | '));
  buttonByLabel(L('Next trip', 'الرحلة التالية')).click();
  await waitFor(() => digits(countText()) === '5 / 11' && !$('.nq-trip-map-note[role="status"]') && $('.nq-trip-map-note'));
  check('error: a route that cannot be loaded says so, shows no map and Export KML is off', text($('.nq-trip-map-note')) === L('The route could not be loaded.', 'تعذر تحميل المسار.') && !$('.nq-trip-map-frame') && buttonByLabel(L('Export KML', 'تصدير KML')).disabled, text($('.nq-trip-map-note') || {}));
  buttonByLabel(L('Next trip', 'الرحلة التالية')).click();
  await waitFor(() => digits(countText()) === '6 / 11' && $('.nq-trip-map-note') && !$('.nq-trip-map-note[role="status"]'));
  check('no GPS: a trip without points says so instead of drawing an empty map', text($('.nq-trip-map-note')) === L('No GPS readings were recorded for this trip.', 'لم تُسجَّل قراءات GPS لهذه الرحلة.') && !$('.nq-trip-map-frame') && tiles()[L('GPS points', 'نقاط GPS')] === '0', text($('.nq-trip-map-note') || {}));
  for (let i = 0; i < 5; i += 1) { buttonByLabel(L('Next trip', 'الرحلة التالية')).click(); await waitFor(() => digits(countText()) === `${7 + i} / 11`); }
  check('trips: the last trip has no Next', digits(countText()) === '11 / 11' && buttonByLabel(L('Next trip', 'الرحلة التالية')).disabled);
  await waitFor(() => $('.nq-trip-map-frame'));

  // keyboard
  const stops = focusables();
  stops[stops.length - 1].focus();
  const forward = keydown('Tab');
  check('keyboard: Tab on the last control goes back to the first, not to the page behind', forward.defaultPrevented && document.activeElement === stops[0], document.activeElement && document.activeElement.outerHTML.slice(0, 70));
  const backward = keydown('Tab', true);
  check('keyboard: Shift+Tab on the first control goes to the last', backward.defaultPrevented && document.activeElement === stops[stops.length - 1]);

  // play all (started from trip 10, so it is clear the series begins with the OLDEST trip, #11, not with the one on screen)
  buttonByLabel(L('Previous trip', 'الرحلة السابقة')).click();
  await waitFor(() => digits(countText()) === '10 / 11' && $('.nq-trip-map-frame'));
  const playAll = buttonByLabel(L('Play all 11 trips', 'تشغيل كل الرحلات (11)'));
  check('replay: the series can be started from the dialog', playAll && !playAll.disabled, playAll && text(playAll));
  playAll.click();
  const stopButton = await waitFor(() => buttonByLabel(L('Stop', 'إيقاف')));
  await waitFor(() => digits(countText()) === '11 / 11');
  check('replay: it starts with the oldest trip (#11) and shows how far it is', stopButton && digits(text(stopButton)).includes('1 / 11') && digits(countText()) === '11 / 11', `${stopButton && text(stopButton)} / ${countText()}`);
  stopButton.click();
  await waitFor(() => buttonByLabel(L('Play all 11 trips', 'تشغيل كل الرحلات (11)')));
  check('replay: Stop ends the series', Boolean(buttonByLabel(L('Play all 11 trips', 'تشغيل كل الرحلات (11)'))));

  // closing
  keydown('Escape');
  const closed = await waitFor(() => !dialog(), 1500);
  check('close: Esc closes the window', closed, 'the window is still open');
  if (!closed) { await closeDialog(); }
  check('close: the page is usable again (not inert, can scroll)', !$('#root').hasAttribute('inert') && document.body.style.overflow !== 'hidden', `inert=${$('#root').hasAttribute('inert')} overflow="${document.body.style.overflow}"`);
  check('close: focus goes back to the trip that was opened', document.activeElement === opener, document.activeElement && document.activeElement.outerHTML.slice(0, 70));
  await openTrip(1);
  const overlay = $('.nq-trip-overlay');
  $('.nq-trip-details').dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
  await sleep(60);
  check('close: pressing inside the window does not close it', Boolean(dialog()));
  overlay.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
  const outside = await waitFor(() => !dialog(), 1500);
  check('close: pressing on the dark area around it closes it', outside, 'still open');
  if (!outside) await closeDialog();
  if (!VIEWER) {
    await openTrip(1);
    $('.nq-trip-danger-zone .danger').click();
    await waitFor(() => !dialog());
    check('delete: "Permanently delete this trip" asks for trip 1 and closes the window', log.deletedTrips.includes(1) && !dialog(), `${log.deletedTrips}`);
  }
  check('no error was raised by the page', errors.length === 0 && log.errors.length === 1, `page: ${errors.join(' | ')} / route errors: ${log.errors.join(' | ')}`); // trip 5 is the one route that fails on purpose
}

createRoot(document.getElementById('root')).render(<Host />);
run().catch((error) => check('the checks ran to the end', false, error && error.stack ? error.stack : error)).then(() => {
  document.getElementById('out').textContent = JSON.stringify({ width: window.innerWidth, height: window.innerHeight, results });
});
