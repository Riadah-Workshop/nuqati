// Browser-side half of scripts/check-photo-field.mjs (CI only, never part of the production bundle).
// It mounts the REAL ProfilePhoto (the photo block of the driver page and of the vehicle page) and drives it the way a manager does: choosing
// real pictures from a file box (made here with a canvas, a 4000 x 3000 phone-size one among them), looking at what is shown and at every
// request that goes to the server, which is a stand-in kept in memory. Every check is written as JSON into <pre id="out">.
// Opened with "#wide" or "#toobig" ONE thing is broken on purpose (a frame far too wide for the page / a browser that can only produce huge
// pictures): the matching checks must then FAIL, which proves they can tell good from bad.
import { createRoot } from 'react-dom/client';
import '../src/photo-field.css';
import '../src/vehicle-editor.css';
import ProfilePhoto from '../src/ProfilePhoto';
import VehicleEditPage from '../src/VehicleEditPage';
import DriverEditPage from '../src/DriverEditPage';

const BREAK = window.location.hash.slice(1); // '' = the real behaviour
const CONTROL = BREAK !== '';
const TOKEN = 'secret-token-8f3a91';
const API = 'https://nuqati.test';
const results = [];
const errors = [];
window.addEventListener('error', (event) => errors.push(String(event.message)));
window.addEventListener('unhandledrejection', (event) => errors.push(String(event.reason && event.reason.message ? event.reason.message : event.reason)));
const check = (name, ok, detail = '') => results.push({ name, ok: Boolean(ok), detail: String(detail) });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const text = (el) => (el ? el.textContent.replace(/\s+/g, ' ').trim() : '');
async function waitFor(fn, ms = CONTROL ? 1200 : 6000) {   // a broken control run must not wait long for what it will never get
  const end = Date.now() + ms;
  while (Date.now() < end) { const value = fn(); if (value) return value; await sleep(25); }
  return null;
}

// ---------------------------------------------------------------- real pictures

function paint(canvas, noise) {
  const g = canvas.getContext('2d');
  const { width: w, height: h } = canvas;
  const sky = g.createLinearGradient(0, 0, 0, h); sky.addColorStop(0, '#6aa9e8'); sky.addColorStop(1, '#e8d9b0');
  g.fillStyle = sky; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 260; i += 1) {   // something to compress, like a photo of a street
    g.fillStyle = `hsl(${(i * 37) % 360} 55% ${25 + ((i * 11) % 50)}%)`;
    g.fillRect(Math.random() * w, Math.random() * h, 10 + Math.random() * w / 7, 10 + Math.random() * h / 7);
  }
  if (noise) {                          // grain, which a JPEG cannot squeeze: a picture that needs several smaller tries
    const step = Math.max(1, Math.floor(w / 900));
    for (let y = 0; y < h; y += step) for (let x = 0; x < w; x += step) {
      g.fillStyle = `rgba(${Math.random() * 255 | 0},${Math.random() * 255 | 0},${Math.random() * 255 | 0},0.55)`;
      g.fillRect(x, y, step, step);
    }
  }
}
async function makeFile(width, height, { type = 'image/jpeg', name = 'photo.jpg', noise = false } = {}) {
  const canvas = document.createElement('canvas'); canvas.width = width; canvas.height = height;
  canvas.dataset.own = '1';             // made by the check itself, not by the component (the broken control leaves these alone)
  paint(canvas, noise);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, type, 0.97));
  return new File([blob], name, { type });
}
async function sizeOf(blob) {
  const bitmap = await createImageBitmap(blob);
  const size = { width: bitmap.width, height: bitmap.height }; bitmap.close(); return size;
}

// ---------------------------------------------------------------- the stand-in server

const store = { drivers: new Map(), vehicles: new Map() };       // id -> Blob
const requests = [];                                              // every call the component made
let failNextPut = null;                                           // { status, detail } for the next PUT
let infoStatus = 200;
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
window.fetch = async (url, init = {}) => {
  const address = String(url);
  const method = (init.method || 'GET').toUpperCase();
  const headers = init.headers || {};
  const entry = { method, address, authorization: headers.Authorization || '', contentType: headers['Content-Type'] || '', bytes: 0, body: null };
  requests.push(entry);
  const found = /^https:\/\/nuqati\.test\/api\/v1\/(drivers|vehicles)\/(\d+)\/photo(\/info)?$/.exec(address);
  if (!found) return json({ detail: 'no such address' }, 404);
  const [, kind, idText, info] = found; const id = Number(idText);
  if (entry.authorization !== `Bearer ${TOKEN}`) return json({ detail: 'Login required' }, 401);
  if (info) return infoStatus !== 200 ? json({ detail: 'broken' }, infoStatus) : json(store[kind].has(id) ? { has_photo: true } : { has_photo: false });
  if (method === 'GET') return store[kind].has(id) ? new Response(store[kind].get(id), { status: 200, headers: { 'Content-Type': 'image/jpeg' } }) : json({ detail: 'No photo' }, 404);
  if (method === 'PUT') {
    const body = JSON.parse(init.body); entry.body = body;
    if (failNextPut) { const fail = failNextPut; failNextPut = null; return json({ detail: fail.detail }, fail.status); }
    const raw = Uint8Array.from(atob(body.data_base64), (c) => c.charCodeAt(0));
    entry.bytes = raw.length;
    store[kind].set(id, new Blob([raw], { type: body.mime_type }));
    return json({ has_photo: true, size_bytes: raw.length });
  }
  if (method === 'DELETE') { store[kind].delete(id); return json({ has_photo: false }); }
  return json({ detail: 'method' }, 405);
};
const callsFor = (method) => requests.filter((r) => r.method === method);

// every address handed to the browser must be given back (nothing leaks)
let made = 0; let revoked = 0;
const realCreate = URL.createObjectURL.bind(URL); const realRevoke = URL.revokeObjectURL.bind(URL);
URL.createObjectURL = (blob) => { made += 1; return realCreate(blob); };
URL.revokeObjectURL = (url) => { revoked += 1; return realRevoke(url); };
// confirm() is answered by the check and every question is kept
const confirms = []; let confirmAnswer = true;
window.confirm = (message) => { confirms.push(String(message)); return confirmAnswer; };

if (BREAK === 'toobig') {   // a browser that can only make 900 KB pictures, whatever quality or size is asked for
  const real = HTMLCanvasElement.prototype.toBlob;
  HTMLCanvasElement.prototype.toBlob = function huge(callback, type, quality) {
    if (this.dataset.own) return real.call(this, callback, type, quality);
    return real.call(this, () => callback(new Blob([new Uint8Array(900_000)], { type })), type);
  };
}

// ---------------------------------------------------------------- driving a block

function scene(id, title, props) {
  const holder = document.createElement('section');
  holder.id = id; holder.style.cssText = 'margin:0 0 14px;padding:12px;border:1px solid #2b4256;border-radius:12px;max-width:100%;box-sizing:border-box';
  const heading = document.createElement('h4'); heading.textContent = title; heading.style.cssText = 'margin:0 0 8px;font-size:11px;color:#8fb1c4';
  const mount = document.createElement('div');
  holder.append(heading, mount); document.getElementById('root').append(holder);
  const root = createRoot(mount);
  const pending = { value: undefined, calls: 0 };
  root.render(<ProfilePhoto token={TOKEN} api={API} lang="en" canEdit {...props} onPending={props.ownerId === null ? (blob) => { pending.value = blob; pending.calls += 1; } : undefined}/>);
  return { id, holder, root, pending, q: (selector) => $(selector, holder), qa: (selector) => $$(selector, holder), text: () => text(holder) };
}
async function choose(view, file) {
  const input = view.q('input[type="file"]');
  const transfer = new DataTransfer(); transfer.items.add(file); input.files = transfer.files;
  input.dispatchEvent(new Event('change', { bubbles: true }));
}
const buttons = (view) => view.qa('button').map((b) => text(b));
const press = (view, words) => { const found = view.qa('button').find((b) => text(b) === words); if (found) found.click(); return Boolean(found); };
const shown = (view) => view.q('img.nq-photo-img');
// the picture is on screen only once the browser has really decoded it (the <img> exists a moment earlier)
const decoded = (view) => waitFor(() => { const image = shown(view); return image && image.complete && image.naturalWidth > 0 ? image : null; });
const alertOf = (view) => text(view.q('[role="alert"]'));
const statusOf = (view) => text(view.q('[role="status"]'));
const inside = (el, box) => { const r = el.getBoundingClientRect(); return r.left >= box.left - 1 && r.right <= box.right + 1; };

// ---------------------------------------------------------------- the real pages that carry the block (only what does not depend on their other fields)

async function onThePages() {
  const host = document.createElement('div'); host.id = 'pages'; document.body.append(host);
  const root = createRoot(host);
  const access = { api: API, token: TOKEN };
  const vehicle = { id: 21, company_id: 1, plate_number: 'DEF 5678', make_model: 'Hyundai Staria', year: null, door_number: null, odometer_km: null, assigned_driver_id: null, vehicle_class: 'LV' };
  const vehiclePage = (extra) => <VehicleEditPage vehicle={vehicle} companyId={1} companyName="Al Riadah" drivers={[]} vehicles={[vehicle]} canEdit canCorrectOdometer={false} lang="en"
    onClose={() => {}} onSave={async () => {}} {...extra}/>;
  const driver = { id: 7, company_id: 1, full_name: 'Ali Hassan', phone: '+966501112233', status: 'active' };
  const driverPage = (extra) => <DriverEditPage driver={driver} details={{ id_number: '2345678901', site_name: 'Jeddah', vehicle_id: null }} companyId={1} companyName="Al Riadah"
    needsSite vehicles={[]} lang="en" onClose={() => {}} onSave={async () => {}} {...extra}/>;
  const at = (selector) => $(selector, host);
  const before = requests.length;

  root.render(vehiclePage({}));
  await sleep(200);
  check('vehicle page: without the access given there is no photo block and no request', !at('#nq-vehicle-photo') && requests.length === before);
  root.render(vehiclePage({ photo: access }));
  const car = await waitFor(() => at('#nq-vehicle-photo img.nq-photo-img'));
  check('vehicle page (edit): the photo block shows the vehicle\'s picture, described with the plate', Boolean(car) && car.alt === 'Vehicle photo: DEF 5678', car && car.alt);
  check('vehicle page (edit): the block is a section of the page, with Change and Remove', JSON.stringify($$('button', at('#nq-vehicle-photo')).map(text)) === JSON.stringify(['Change the photo', 'Remove the photo']) && at('#nq-vehicle-photo').classList.contains('nq-ve-section'));
  check('vehicle page (edit): it asked for this vehicle\'s photo with the sign-in in a header', requests.slice(before).some((r) => r.address.endsWith('/vehicles/21/photo') && r.authorization === `Bearer ${TOKEN}`));
  root.render(vehiclePage({ photo: access, canEdit: false }));
  await sleep(250);
  check('vehicle page (a viewer who may not edit): the picture stays and the buttons go', Boolean(at('#nq-vehicle-photo img.nq-photo-img')) && $$('button', at('#nq-vehicle-photo')).length === 0 && !$('input[type="file"]', at('#nq-vehicle-photo')));
  const addRequests = requests.length;
  root.render(vehiclePage({ vehicle: null, photo: access, canEdit: true }));
  await waitFor(() => at('#nq-vehicle-photo') && /saved when you add the vehicle/.test(text(at('#nq-vehicle-photo'))));
  check('vehicle page (add): the block says the photo is saved when the vehicle is added and asks the server nothing', Boolean(at('#nq-vehicle-photo')) && /saved when you add the vehicle/.test(text(at('#nq-vehicle-photo'))) && requests.length === addRequests, text(at('#nq-vehicle-photo')));

  root.render(driverPage({}));
  await sleep(200);
  check('driver page: without the access given there is no photo block', !at('#nq-driver-photo'));
  root.render(driverPage({ photo: access }));
  const face = await waitFor(() => at('#nq-driver-photo img.nq-photo-img'));
  check('driver page (edit): the photo block shows the driver\'s picture, described with the name', Boolean(face) && face.alt === 'Driver photo: Ali Hassan', face && face.alt);
  check('driver page (edit): it asked for this driver\'s photo with the sign-in in a header', requests.some((r) => r.address.endsWith('/drivers/7/photo') && r.authorization === `Bearer ${TOKEN}`));
  check('driver page (edit): the block says that managers only see it', /Seen by managers only/.test(text(at('#nq-driver-photo'))), text(at('#nq-driver-photo')));
  root.render(driverPage({ photo: access, lang: 'ar' }));
  await waitFor(() => at('#nq-driver-photo') && /صورة السائق/.test(text(at('#nq-driver-photo'))));
  check('driver page (Arabic): the block is in Arabic', /صورة السائق/.test(text(at('#nq-driver-photo'))) && /تظهر للمديرين فقط/.test(text(at('#nq-driver-photo'))), text(at('#nq-driver-photo')));
  root.unmount(); host.remove();
}

async function main() {
  document.documentElement.lang = 'en';
  if (BREAK === 'wide') { const style = document.createElement('style'); style.textContent = '.nq-photo-vehicles .nq-photo-frame{width:2600px !important;max-width:none !important}'; document.head.append(style); }

  // a photo that is already there (made by the stand-in, as if saved before)
  store.drivers.set(7, await makeFile(300, 300));
  store.vehicles.set(21, await makeFile(640, 400));
  const BIG = await makeFile(4000, 3000, { name: 'IMG_0001.jpg' });
  check('setup: a 4000 x 3000 phone-size picture is real and big', BIG.size > 400_000, `${BIG.size} bytes`);

  // ------------------------------------------------ A. a driver who has a photo
  const a = scene('a', 'driver with a photo', { kind: 'drivers', ownerId: 7, canEdit: true, subject: 'Ali Hassan' });
  const aImg = await decoded(a);
  check('driver with a photo: the picture is shown', Boolean(aImg) && aImg.complete && aImg.naturalWidth === 300, aImg ? `${aImg.naturalWidth} wide` : 'no picture');
  check('driver with a photo: it is described for screen readers with the name', aImg && aImg.alt === 'Driver photo: Ali Hassan', aImg && aImg.alt);
  check('driver with a photo: it is a picture from memory, not an address on the server', aImg && aImg.src.startsWith('blob:'), aImg && aImg.src.slice(0, 30));
  check('driver with a photo: the buttons are Change and Remove', JSON.stringify(buttons(a)) === JSON.stringify(['Change the photo', 'Remove the photo']), buttons(a).join(' | '));
  check('driver with a photo: the hint says it is saved at once', /saved as soon as you choose it/.test(a.text()), a.text());
  check('driver with a photo: the first call asks whether there is a photo, the second fetches it', requests[0].address.endsWith('/drivers/7/photo/info') && requests[1].address.endsWith('/drivers/7/photo'), requests.slice(0, 2).map((r) => r.address).join(' , '));
  check('driver with a photo: nothing says "No photo yet" and there is no problem', !/No photo yet/.test(a.text()) && !alertOf(a));
  const frame = a.q('.nq-photo-frame').getBoundingClientRect();
  check('driver with a photo: the picture sits in a round frame', Math.abs(frame.width - frame.height) < 2 && getComputedStyle(a.q('.nq-photo-frame')).borderTopLeftRadius === '50%', `${frame.width} x ${frame.height}`);

  // ------------------------------------------------ B. a driver with none: choose a big phone picture
  const b = scene('b', 'driver without a photo', { kind: 'drivers', ownerId: 8, canEdit: true, subject: 'Omar Saleh' });
  await waitFor(() => /No photo yet/.test(b.text()));
  check('driver without a photo: it says so and shows no picture', /No photo yet/.test(b.text()) && !shown(b));
  check('driver without a photo: only "Add a photo" is offered', JSON.stringify(buttons(b)) === JSON.stringify(['Add a photo']), buttons(b).join(' | '));
  check('driver without a photo: asking found nothing and did not make a failed request', requests.filter((r) => r.address.includes('/drivers/8/')).length === 1 && !alertOf(b));
  await choose(b, BIG);
  await waitFor(() => callsFor('PUT').length === 1 && shown(b));
  await decoded(b);
  const put1 = callsFor('PUT')[0] || { address: '', authorization: '', contentType: '', bytes: 0, body: null };
  check('driver: one choice sends exactly one request', callsFor('PUT').length === 1);
  check('driver: it goes to this driver, with the sign-in in a header and not in the address', put1.address === `${API}/api/v1/drivers/8/photo` && put1.authorization === `Bearer ${TOKEN}` && !put1.address.includes(TOKEN), put1.address);
  check('driver: it is sent as JPEG, as the server expects', put1.body && put1.body.mime_type === 'image/jpeg' && put1.contentType === 'application/json');
  const sent1 = store.drivers.get(8);
  check('driver: the phone picture was made smaller before it was sent (under 450 KB)', put1.bytes > 1000 && put1.bytes <= 450_000, `${BIG.size} -> ${put1.bytes} bytes`);
  const size1 = sent1 ? await sizeOf(sent1) : { width: 0, height: 0 };
  check('driver: the sent picture is a square of at most 512 pixels (the centre of the picture)', size1.width === size1.height && size1.width > 0 && size1.width <= 512, `${size1.width} x ${size1.height}`);
  check('driver: it says the photo is saved and shows it', /The photo is saved/.test(statusOf(b)) && Boolean(shown(b)) && shown(b).naturalWidth === size1.width, statusOf(b));
  check('driver: the buttons are now Change and Remove', JSON.stringify(buttons(b)) === JSON.stringify(['Change the photo', 'Remove the photo']));
  check('driver: the file box can choose the same file again (it was emptied)', b.q('input[type="file"]').value === '');

  // ------------------------------------------------ C. replacing
  const putsBefore = callsFor('PUT').length;
  const grain = await makeFile(2400, 1800, { name: 'grain.jpg', noise: true });
  await choose(b, grain);
  await waitFor(() => callsFor('PUT').length === putsBefore + 1);
  await sleep(150);
  const put2 = callsFor('PUT').at(-1) || { address: '', bytes: 0 };
  check('driver: a grainy picture that is hard to squeeze is still made small enough', put2.bytes > 1000 && put2.bytes <= 450_000, `${grain.size} -> ${put2.bytes} bytes`);
  check('driver: replacing sends one more request to the same driver and still shows one picture', callsFor('PUT').length === putsBefore + 1 && put2.address.endsWith('/drivers/8/photo') && b.qa('img').length === 1);

  // ------------------------------------------------ D. removing: asks first
  confirmAnswer = false;
  press(b, 'Remove the photo');
  await sleep(150);
  check('driver: Remove asks first, in words about a driver', confirms.at(-1) === "Remove this driver's photo?", confirms.at(-1));
  check('driver: answering no keeps the photo and sends nothing', callsFor('DELETE').length === 0 && shown(b) && store.drivers.has(8));
  confirmAnswer = true;
  press(b, 'Remove the photo');
  await waitFor(() => callsFor('DELETE').length === 1 && !shown(b));
  check('driver: answering yes removes it with one request', callsFor('DELETE').length === 1 && callsFor('DELETE')[0].address.endsWith('/drivers/8/photo') && !store.drivers.has(8));
  check('driver: the block goes back to "No photo yet" and says it was removed', /No photo yet/.test(b.text()) && /The photo was removed/.test(statusOf(b)) && JSON.stringify(buttons(b)) === JSON.stringify(['Add a photo']), b.text());

  // ------------------------------------------------ E. refusals: nothing is sent, the person is told
  const refuse = async (what, file, words) => {
    const before = requests.length;
    await choose(b, file);
    await waitFor(() => alertOf(b));
    await sleep(60);
    check(`refused (${what}): the person is told why`, words.test(alertOf(b)), alertOf(b));
    check(`refused (${what}): nothing was sent`, requests.length === before && callsFor('PUT').length === putsBefore + 1);
  };
  await refuse('a GIF', new File([new Uint8Array(200)], 'cat.gif', { type: 'image/gif' }), /"cat\.gif": this type is not accepted/);
  await refuse('a PDF', new File([new Uint8Array(200)], 'scan.pdf', { type: 'application/pdf' }), /JPEG or PNG/);
  await refuse('an empty file', new File([], 'empty.jpg', { type: 'image/jpeg' }), /empty/);
  await refuse('a file that says JPEG but is not a picture', new File([new Uint8Array(500).fill(7)], 'fake.jpg', { type: 'image/jpeg' }), /could not be opened/);
  await refuse('a picture only 20 pixels wide', await makeFile(20, 200, { type: 'image/png', name: 'tiny.png' }), /at least 32 pixels/);
  await choose(b, await makeFile(640, 480, { name: 'ok.jpg' }));
  await waitFor(() => callsFor('PUT').length === putsBefore + 2);
  await sleep(100);
  check('after a refusal a good picture works and the old problem is cleared', callsFor('PUT').length === putsBefore + 2 && !alertOf(b) && /saved/.test(statusOf(b)), alertOf(b) || statusOf(b));

  // the server says no: its words are shown and the picture that was there stays
  const before = store.drivers.get(8);
  failNextPut = { status: 422, detail: 'The photo must be under 600 KB; choose a smaller picture' };
  await choose(b, await makeFile(500, 500, { name: 'again.jpg' }));
  await waitFor(() => alertOf(b));
  check('the server refuses: its words are shown to the person', alertOf(b) === 'The photo must be under 600 KB; choose a smaller picture', alertOf(b));
  check('the server refuses: the photo that was there is still shown and still stored', shown(b) && store.drivers.get(8) === before);
  failNextPut = { status: 500, detail: '' };
  await choose(b, await makeFile(500, 500, { name: 'again2.jpg' }));
  await waitFor(() => /could not be saved/.test(alertOf(b)));
  check('the server breaks: a plain sentence is shown, not a code', /The photo could not be saved\./.test(alertOf(b)), alertOf(b));

  // ------------------------------------------------ F. a vehicle keeps its whole picture
  const f = scene('f', 'vehicle without a photo', { kind: 'vehicles', ownerId: 20, canEdit: true, subject: 'ABC 1234' });
  await waitFor(() => /No photo yet/.test(f.text()));
  check('vehicle: the title and the hint are about a vehicle', /Vehicle photo/.test(f.text()) && /saved as soon as you choose it/.test(f.text()));
  await choose(f, await makeFile(3000, 2000, { name: 'IMG_9.jpg' }));
  await waitFor(() => store.vehicles.has(20) && shown(f));
  const size2 = store.vehicles.has(20) ? await sizeOf(store.vehicles.get(20)) : { width: 0, height: 0 };
  check('vehicle: the whole picture is kept, 1280 pixels on the long side', size2.width === 1280 && Math.abs(size2.height - 853) <= 1, `${size2.width} x ${size2.height}`);
  const lastPut = callsFor('PUT').at(-1) || { address: '', bytes: Infinity };
  check('vehicle: the sent file is under 450 KB', lastPut.bytes <= 450_000, `${lastPut.bytes} bytes`);
  check('vehicle: the address is the vehicle\'s', lastPut.address === `${API}/api/v1/vehicles/20/photo`);
  const wideFrame = f.q('.nq-photo-frame').getBoundingClientRect();
  check('vehicle: the frame is wider than tall (a rectangle, not a circle)', wideFrame.width > wideFrame.height * 1.3, `${wideFrame.width} x ${wideFrame.height}`);
  press(f, 'Remove the photo');
  await waitFor(() => !store.vehicles.has(20));
  check('vehicle: removing asks about a vehicle', confirms.at(-1) === "Remove this vehicle's photo?", confirms.at(-1));

  // ------------------------------------------------ G. adding a record: the picture waits
  const g = scene('g', 'adding a driver', { kind: 'drivers', ownerId: null, canEdit: true, subject: 'New driver' });
  await sleep(100);
  const requestsBefore = requests.length;
  check('adding: no request is made when the block opens (there is nothing on the server yet)', requests.length === requestsBefore && !/Loading/.test(g.text()));
  check('adding: the hint says it is saved when the driver is added', /saved when you add the driver/.test(g.text()), g.text());
  await choose(g, BIG);
  await waitFor(() => g.pending.value);
  // the page is handed the picture a moment before the block redraws with it: wait for the block too (this check failed once in CI
  // on a slow machine, with "Preparing the photo…" still on the screen)
  await waitFor(() => Boolean(shown(g)) && /will be saved when you add the driver/.test(statusOf(g)));
  check('adding: the prepared picture is handed up, a JPEG under 450 KB', g.pending.value && g.pending.value.type === 'image/jpeg' && g.pending.value.size <= 450_000 && g.pending.value.size > 1000, g.pending.value && `${g.pending.value.size} bytes`);
  check('adding: nothing was sent to the server', requests.length === requestsBefore);
  check('adding: it is shown and says it will be saved with the driver', Boolean(shown(g)) && /will be saved when you add the driver/.test(statusOf(g)), statusOf(g));
  press(g, 'Remove the photo');
  await sleep(100);
  check('adding: Remove just takes it back (no question, no request) and tells the page', g.pending.value === null && !shown(g) && requests.length === requestsBefore && confirms.length === 3, `pending=${g.pending.value}`);

  // ------------------------------------------------ H. read only, and a broken answer
  const h = scene('h', 'read only', { kind: 'vehicles', ownerId: 21, canEdit: false, subject: 'DEF 5678' });
  await decoded(h);
  check('read only: the picture is shown with no button, no file box and no hint', shown(h) && h.qa('button').length === 0 && !h.q('input') && !/saved/.test(h.text()));
  infoStatus = 500;
  const broken = scene('i', 'the server cannot answer', { kind: 'drivers', ownerId: 9, canEdit: true, subject: 'Sami' });
  await waitFor(() => alertOf(broken));
  check('a broken answer: the person reads "could not be loaded" and can still add a photo', /could not be loaded/.test(alertOf(broken)) && buttons(broken).includes('Add a photo'), alertOf(broken));
  infoStatus = 200;

  // ------------------------------------------------ I. Arabic
  const arabic = scene('j', 'Arabic', { kind: 'drivers', ownerId: 7, canEdit: true, subject: 'علي', lang: 'ar' });
  await waitFor(() => shown(arabic) && /صورة السائق/.test(arabic.text()));
  await decoded(arabic);
  check('Arabic: the block reads right to left and every text is Arabic', arabic.q('.nq-photo').dir === 'rtl' && /صورة السائق/.test(arabic.text()) && buttons(arabic).join('|') === 'تغيير الصورة|حذف الصورة', buttons(arabic).join('|'));
  check('Arabic: the picture is described in Arabic', Boolean(shown(arabic)) && shown(arabic).alt === 'صورة السائق: علي', shown(arabic) && shown(arabic).alt);
  await choose(arabic, new File([new Uint8Array(20)], 'x.gif', { type: 'image/gif' }));
  await waitFor(() => alertOf(arabic));
  check('Arabic: a refusal is in Arabic', /النوع غير مقبول/.test(alertOf(arabic)), alertOf(arabic));

  // ------------------------------------------------ J. layout, and nothing was lost
  const page = document.documentElement.getBoundingClientRect();
  const sections = $$('#root > section');
  const sticking = sections.filter((s) => !inside(s, page) || $$('.nq-photo-frame,.nq-photo-side,button', s).some((el) => !inside(el, s.getBoundingClientRect())));
  check('layout: every frame, text and button is inside the page and its own box', sticking.length === 0, sticking.map((s) => s.id).join(','));
  check('layout: the page does not scroll sideways', document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1, `${document.documentElement.scrollWidth} > ${document.documentElement.clientWidth}`);
  const everyAddress = requests.map((r) => r.address).join(' ');
  check('the sign-in token was never put in an address', !everyAddress.includes(TOKEN));
  check('every request carried the sign-in in a header', requests.every((r) => r.authorization === `Bearer ${TOKEN}`));
  check('no problem was raised by the page itself', errors.length === 0, errors.join(' | '));

  for (const view of [a, b, f, g, h, broken, arabic]) view.root.unmount();
  await onThePages();
  await sleep(100);
  check('nothing leaks: every picture address handed to the browser was given back', made > 0 && made === revoked, `${made} made, ${revoked} given back`);
}

main().then(() => finish(), (error) => { check('the harness itself ran to the end', false, error && error.stack ? error.stack : error); finish(); });
function finish() {
  document.getElementById('out').textContent = JSON.stringify({ width: window.innerWidth, height: window.innerHeight, control: CONTROL, results });
}
