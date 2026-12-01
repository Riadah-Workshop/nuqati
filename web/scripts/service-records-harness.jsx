// Browser-side half of scripts/check-service-records.mjs (CI only, never part of the production bundle).
// It mounts the REAL ServiceRecords component (the "Invoices and warranty" section of Maintenance) against a small in-memory fake of
// the server, drives it the way a manager does (typing, choosing a photo, clicking), and writes every check as JSON into <pre id="out">.
// Opened with "#photo", "#void" or "#layout" ONE thing is broken on purpose (photos are not made smaller / voiding does not change the
// record / a line of text is too wide): the matching checks must then FAIL, which proves they can tell good from bad.
import { createRoot } from 'react-dom/client';
import ServiceRecords from '../src/ServiceRecords';

const BREAK = window.location.hash.slice(1); // '' = the real behaviour
const CONTROL = BREAK !== '' && BREAK !== 'shots';
const PAUSE = BREAK === 'shots'; // "#shots": the runner takes a picture at every stage (NQ_SCREENSHOT_DIR); nothing is broken
const TODAY = '2026-11-30';
const results = [];
const errors = [];
window.addEventListener('error', (event) => errors.push(String(event.message)));
window.addEventListener('unhandledrejection', (event) => errors.push(String(event.reason && event.reason.message ? event.reason.message : event.reason)));
const check = (name, ok, detail = '') => results.push({ name, ok: Boolean(ok), detail: String(detail) });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const text = (el) => (el ? el.textContent.replace(/\s+/g, ' ').trim() : '');
async function waitFor(fn, ms = 6000) {
  const end = Date.now() + ms;
  while (Date.now() < end) { const value = fn(); if (value) return value; await sleep(25); }
  return null;
}

// ---------------------------------------------------------------- the fake server

const VEHICLES = [
  { id: 1, company_id: 1, plate_number: '1234 ABC', make_model: 'Toyota Hilux', odometer_km: 84000 },
  { id: 2, company_id: 1, plate_number: '5678 XYZ', make_model: 'Hyundai Staria', odometer_km: 120000 },
];
const DRIVERS = [{ id: 3, company_id: 1, full_name: 'Ali Hassan' }, { id: 4, company_id: 1, full_name: 'Omar Saleh' }];
const base = { warranty_months: null, warranty_until: null, detail: '', recorded_by_role: 'manager', driver_id: null, driver_name: null, voided: false, void_reason: null, voided_at: null, created_at: '2026-11-01T08:00:00Z' };
const store = {
  records: [
    { ...base, id: 1, vehicle_id: 1, kind: 'BATTERY', odometer_km: 83000, serviced_on: '2026-11-01', warranty_months: 12, warranty_until: '2027-11-01', detail: 'Amaron 70Ah', recorded_by_role: 'driver', driver_id: 3, driver_name: 'Ali Hassan' },
    { ...base, id: 2, vehicle_id: 1, kind: 'TYRES', odometer_km: 82000, serviced_on: '2026-10-20', recorded_by_role: 'driver', driver_id: 3, driver_name: 'Ali Hassan' },
    { ...base, id: 3, vehicle_id: 2, kind: 'BATTERY', odometer_km: 100000, serviced_on: '2025-12-20', warranty_months: 12, warranty_until: '2026-12-20' },
    { ...base, id: 4, vehicle_id: 2, kind: 'ENGINE_OIL', odometer_km: 118000, serviced_on: '2026-09-01' },
    { ...base, id: 5, vehicle_id: 2, kind: 'TYRES', odometer_km: 70000, serviced_on: '2024-01-10', warranty_until: '2025-01-10', voided: true, void_reason: 'Entered on the wrong vehicle', voided_at: '2026-11-02T08:00:00Z' },
  ],
  files: {
    1: [{ id: 11, category: 'invoice', mime_type: 'image/png', size_bytes: 120, created_at: '2026-11-01T08:00:00Z' }],
    3: [{ id: 31, category: 'invoice', mime_type: 'application/pdf', size_bytes: 50000, created_at: '2026-11-01T08:00:00Z' }],
  },
};
const requests = [];
let nextRecord = 100;
let nextFile = 500;
const magic = (b64) => Array.from(Uint8Array.from(atob(b64.slice(0, 16)), (c) => c.charCodeAt(0)).slice(0, 4)).map((x) => x.toString(16).padStart(2, '0')).join('');
const bytesOf = (b64) => Math.floor((b64.length * 3) / 4) - (b64.endsWith('==') ? 2 : b64.endsWith('=') ? 1 : 0);
const days = (iso) => Math.round(Date.UTC(...iso.split('-').map((x, i) => (i === 1 ? Number(x) - 1 : Number(x)))) / 86400000);
function view(record) {
  const list = store.files[record.id] || [];
  const invoices = list.filter((f) => f.category === 'invoice').length;
  const left = record.warranty_until ? days(record.warranty_until) - days(TODAY) : null;
  return {
    ...record, files: list.length, invoices, needs_invoice: ['BATTERY', 'TYRES'].includes(record.kind) && invoices === 0 && !record.voided,
    warranty_status: left == null ? 'none' : left < 0 ? 'expired' : left <= 30 ? 'expiring' : 'active',
  };
}
function addMonths(iso, months) {
  const [y, m, d] = iso.split('-').map(Number);
  const date = new Date(Date.UTC(y, m - 1 + months, d));
  return date.toISOString().slice(0, 10);
}
function takeFiles(recordId, attachments) {
  const list = (store.files[recordId] = store.files[recordId] || []);
  if (list.length + attachments.length > 6) throw new Error('A record can hold 6 files at most');
  const ids = [];
  for (const item of attachments) {
    const hex = magic(item.data_base64);
    const real = hex.startsWith('ffd8ff') ? 'image/jpeg' : hex.startsWith('89504e47') ? 'image/png' : hex.startsWith('25504446') ? 'application/pdf' : '';
    if (real !== item.mime_type) throw new Error('This file is not what it says it is');
    if (bytesOf(item.data_base64) > 950000) throw new Error('This file is larger than 950 KB');
    const id = nextFile++;
    list.push({ id, category: item.category, mime_type: item.mime_type, size_bytes: bytesOf(item.data_base64), created_at: '2026-11-30T09:00:00Z' });
    ids.push(id);
  }
  return ids;
}
async function fakeRequest(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const body = options.body ? JSON.parse(options.body) : null;
  requests.push({ method, path, body });
  const url = new URL(path, 'http://fake.invalid');
  const p = url.pathname;
  // a slow answer for vehicle 1: proves that an old answer never replaces the one for the vehicle chosen afterwards
  await sleep(method === 'GET' && url.searchParams.get('vehicle_id') === '1' && window.__slowVehicleOne ? 250 : 5);
  if (method === 'GET' && p === '/api/v1/service-records') {
    const vid = url.searchParams.get('vehicle_id');
    const items = store.records.filter((r) => (vid ? String(r.vehicle_id) === vid : true)).map(view).sort((a, b) => (a.serviced_on < b.serviced_on ? 1 : -1));
    return { company_id: 1, items };
  }
  if (method === 'POST' && p === '/api/v1/service-records') {
    const vehicle = VEHICLES.find((v) => v.id === body.vehicle_id);
    if (!vehicle) throw new Error('Vehicle not found');
    if (body.odometer_km > vehicle.odometer_km) throw new Error("The odometer at the service is higher than the vehicle's recorded odometer");
    const id = nextRecord++;
    const months = body.warranty_months ?? null;
    const until = body.warranty_until || (months ? addMonths(body.serviced_on, months) : null);
    store.records.push({ ...base, id, vehicle_id: body.vehicle_id, kind: body.kind, odometer_km: body.odometer_km, serviced_on: body.serviced_on, warranty_months: months, warranty_until: until, detail: body.detail || '', created_at: '2026-11-30T09:00:00Z' });
    takeFiles(id, body.attachments || []);
    return { id, kind: body.kind, odometer_km: body.odometer_km, schedule_updated: body.kind === 'TYRES', warranty_until: until };
  }
  let m = /^\/api\/v1\/service-records\/(\d+)\/attachments$/.exec(p);
  if (m && method === 'GET') return { record_id: Number(m[1]), items: store.files[Number(m[1])] || [] };
  if (m && method === 'POST') {
    const ids = takeFiles(Number(m[1]), body.attachments);
    return { id: Number(m[1]), attachment_ids: ids, files: (store.files[Number(m[1])] || []).length };
  }
  m = /^\/api\/v1\/service-records\/(\d+)\/void$/.exec(p);
  if (m && method === 'POST') {
    const record = store.records.find((r) => r.id === Number(m[1]));
    if (!record) throw new Error('Record not found');
    if (BREAK !== 'void') { record.voided = true; record.void_reason = body.reason; record.voided_at = '2026-11-30T09:00:00Z'; }
    return { id: record.id, voided: true };
  }
  throw new Error(`unexpected request ${method} ${path}`);
}

// the file download goes through fetch() with the token, like in the app
const fileFetches = [];
let tinyPng = null;
window.fetch = async (url, init) => {
  fileFetches.push({ url: String(url), auth: init && init.headers && init.headers.Authorization });
  return new Response(tinyPng, { status: 200, headers: { 'Content-Type': 'image/png' } });
};

// ---------------------------------------------------------------- test files

async function makeFile(width, height, type, name, noise) {
  const canvas = document.createElement('canvas'); canvas.width = width; canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (noise) {
    const image = ctx.createImageData(width, height);
    for (let at = 0; at < image.data.length; at += 65536) crypto.getRandomValues(image.data.subarray(at, Math.min(at + 65536, image.data.length)));
    for (let a = 3; a < image.data.length; a += 4) image.data[a] = 255; // opaque, so the PNG keeps all the noise
    ctx.putImageData(image, 0, 0);
  } else { ctx.fillStyle = '#c3ec61'; ctx.fillRect(0, 0, width, height); }
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, type));
  return new File([blob], name, { type });
}
let bigPhoto = null;
let smallPng = null;
const notAnInvoice = new File(['hello'], 'notes.txt', { type: 'text/plain' });
async function makeFixtures() {
  bigPhoto = await makeFile(1400, 1000, 'image/png', 'invoice-photo.png', true);
  smallPng = await makeFile(40, 30, 'image/png', 'warranty.png', false);
  tinyPng = smallPng;
  if (BREAK === 'photo') {
    // the control: a "shrinker" that ignores the size and sends the photo as a PNG again
    const original = HTMLCanvasElement.prototype.toBlob;
    HTMLCanvasElement.prototype.toBlob = function toBlob(callback) { return original.call(this, callback, 'image/png'); };
  }
}

// ---------------------------------------------------------------- driving the page

function setValue(el, value) {
  const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }));
}
function setFiles(input, files) {
  const transfer = new DataTransfer();
  files.forEach((file) => transfer.items.add(file));
  input.files = transfer.files;
  input.dispatchEvent(new Event('change', { bubbles: true }));
}
const field = (name) => $(`.nq-svc [name="${name}"]`);
const rows = () => $$('.nq-svc-table tbody tr');
const rowOf = (id) => $(`.nq-svc-table tr[data-record="${id}"]`);
const chip = (start) => $$('.nq-svc-chip').find((c) => text(c).startsWith(start));
const button = (label) => $$('.nq-svc button').find((b) => text(b) === label);
const note = () => text($('.nq-svc .notice'));
const root = createRoot(document.getElementById('root'));
function render(props) {
  root.render(<div id="host" style={{ padding: 8 }}><ServiceRecords key={props.k} request={fakeRequest} token="tok-1" api="http://api.invalid" vehicles={VEHICLES} drivers={DRIVERS} companyId="1" today={TODAY} lang={props.lang} vehicleId={props.vehicleId} /></div>);
}
async function pickMenu(recordId, label) {
  $('.nq-rowmenu-trigger', rowOf(recordId)).click();
  const item = await waitFor(() => $$('.nq-rowmenu-item').find((i) => text(i).includes(label)));
  if (!item) throw new Error(`the menu item "${label}" did not open`);
  item.click();
}

function layout(label) {
  const panel = $('.nq-svc');
  const pr = panel.getBoundingClientRect();
  const inside = (r) => r.left >= pr.left - 1 && r.right <= pr.right + 1;
  check(`layout (${label}): the panel is inside the window`, pr.left >= -0.5 && pr.right <= window.innerWidth + 0.5, `${Math.round(pr.left)}..${Math.round(pr.right)} of ${window.innerWidth}`);
  check(`layout (${label}): the page has no sideways scroll`, document.documentElement.scrollWidth <= window.innerWidth + 1, `${document.documentElement.scrollWidth} > ${window.innerWidth}`);
  const out = [];
  for (const el of $$('h3,h4,h5,p,label,small,span,button,li,.notice,summary', panel)) {
    if (el.closest('.table-wrap') || !el.textContent.trim()) continue;
    const range = document.createRange(); range.selectNodeContents(el);
    const r = range.getBoundingClientRect();
    if (r.width > 0 && !inside(r)) out.push(`${el.tagName.toLowerCase()} "${text(el).slice(0, 30)}" ${Math.round(r.left)}..${Math.round(r.right)}`);
  }
  check(`layout (${label}): nothing sticks out of the panel`, out.length === 0, out.slice(0, 3).join(' | '));
  const loose = $$('input,select,textarea,button', panel).filter((el) => !el.closest('.table-wrap') && el.getBoundingClientRect().width > 0 && !inside(el.getBoundingClientRect()));
  check(`layout (${label}): every field and button is inside the panel`, loose.length === 0, loose.slice(0, 3).map((el) => el.name || text(el)).join(', '));
}

// ---------------------------------------------------------------- scenes

/** A named moment of the page. Normally it only notes the name; with "#shots" it waits until the runner has taken its picture. */
async function stage(name) {
  window.__stage = name;
  if (PAUSE) await waitFor(() => window.__resume === name, 60000);
}

async function companyList() {
  render({ k: 'company-en', lang: 'en', vehicleId: '' });
  await waitFor(() => rows().length === 4);
  if (BREAK === 'layout') { const p = $('.nq-svc-heading p'); p.style.whiteSpace = 'nowrap'; p.textContent = 'x'.repeat(400); }
  check('company list: the heading is shown', text($('.nq-svc h3')) === 'Invoices, warranty and service history', text($('.nq-svc h3')));
  check('company list: four records are shown, the voided one is hidden', rows().length === 4 && !rowOf(5), `${rows().length} rows`);
  check('company list: the vehicle column is shown when no vehicle is chosen', $$('.nq-svc-table th').some((th) => text(th) === 'Vehicle'));
  check('company list: the list asked for the whole company', requests.some((r) => r.path === '/api/v1/service-records?company_id=1'));
  check('company list: the plate numbers are shown', text(rowOf(1)).includes('1234 ABC') && text(rowOf(3)).includes('5678 XYZ'));
  check('company list: the chips count what needs action', text(chip('Records')).endsWith('4') && text(chip('Need an invoice')).endsWith('1') && text(chip('Warranty ending soon')).endsWith('1') && text(chip('Warranty expired')).endsWith('0'),
    $$('.nq-svc-chip').map(text).join(' | '));
  check('company list: a battery with an invoice is "Recorded" and its warranty is Active', text(rowOf(1)).includes('Recorded') && text(rowOf(1)).includes('Active') && text(rowOf(1)).includes('2027-11-01'));
  check('company list: tyres without an invoice are flagged "Needs invoice"', text(rowOf(2)).includes('Needs invoice'));
  check('company list: a warranty ending within 30 days is flagged', text(rowOf(3)).includes('Ends within 30 days'));
  check('company list: who recorded it is shown', text(rowOf(1)).includes('Driver: Ali Hassan') && text(rowOf(3)).includes('Manager'));
  check('company list: the note is shown', text(rowOf(1)).includes('Amaron 70Ah'));
  layout('company list');
  await stage('1-company-list');

  chip('Need an invoice').click(); await waitFor(() => rows().length === 1);
  check('filter: "Need an invoice" keeps only the record without an invoice', rows().length === 1 && !!rowOf(2) && chip('Need an invoice').getAttribute('aria-pressed') === 'true');
  chip('Need an invoice').click(); await waitFor(() => rows().length === 4);
  check('filter: pressing it again shows everything', rows().length === 4 && chip('Need an invoice').getAttribute('aria-pressed') === 'false');
  setValue(field('filterKind'), 'ENGINE_OIL'); await waitFor(() => rows().length === 1);
  check('filter: by service', rows().length === 1 && !!rowOf(4));
  setValue(field('filterKind'), ''); await waitFor(() => rows().length === 4);
  field('showVoided').click(); await waitFor(() => rows().length === 5);
  check('filter: "Show voided" adds the voided record, marked and dimmed', rows().length === 5 && rowOf(5).classList.contains('nq-svc-void') && text(rowOf(5)).includes('Voided'));
  field('showVoided').click(); await waitFor(() => rows().length === 4);
  check('filter: unchecking hides it again', rows().length === 4);
}

async function oneVehicle() {
  render({ k: 'vehicle-1', lang: 'en', vehicleId: '1' });
  await waitFor(() => rows().length === 2);
  check('vehicle: only its records are shown and the vehicle column is gone', rows().length === 2 && !$$('.nq-svc-table th').some((th) => text(th) === 'Vehicle'));
  check('vehicle: the list asked for that vehicle', requests.some((r) => r.path === '/api/v1/service-records?vehicle_id=1'));
  $('.nq-svc-new').open = true;
  check('form: the vehicle is already chosen', field('vehicle').value === '1');
  check('form: the recorded odometer is shown as a hint', text($('.nq-svc-form')).includes('Recorded odometer: 84,000 km'));
  const save = () => $('.nq-svc-form button[type="submit"]');
  check('form: Save is off until the odometer is given', save().disabled);
  setValue(field('odometer'), '90000'); await sleep(40);
  check('form: an odometer above the vehicle\'s recorded one is refused with the reason', save().disabled && text($('.nq-svc-form')).includes("higher than the vehicle's recorded odometer"));
  await stage('2-form-refused');
  setValue(field('odometer'), '84000'); await sleep(40);
  check('form: a reading equal to the recorded odometer is accepted', !save().disabled);
  setValue(field('servicedOn'), '2026-12-05'); await sleep(40);
  check('form: a service date in the future is refused', save().disabled && text($('.nq-svc-form')).includes('cannot be in the future'));
  setValue(field('servicedOn'), TODAY); await sleep(40);
  setValue(field('kind'), 'TYRES'); setValue(field('warrantyMonths'), '24'); setValue(field('detail'), 'Michelin 265/65R17');
  setValue(field('driver'), '3');
  setFiles(field('files'), [notAnInvoice]); await sleep(40);
  check('form: a text file is refused before anything is sent', save().disabled && text($('.nq-svc-form')).includes('not accepted'));
  setFiles(field('files'), [bigPhoto]); await sleep(40);
  check('form: a big photo is accepted (it is made smaller before it is sent)', !save().disabled, `${Math.round(bigPhoto.size / 1000)} KB`);
  const before = requests.length;
  save().click();
  const posted = await waitFor(() => requests.slice(before).find((r) => r.method === 'POST' && r.path === '/api/v1/service-records'), 20000);
  check('save: the record was sent', !!posted);
  const sent = posted ? posted.body : null;
  check('save: the fields reached the server as typed', !!sent && sent.vehicle_id === 1 && sent.kind === 'TYRES' && sent.odometer_km === 84000 && sent.warranty_months === 24 && sent.driver_id === 3 && sent.detail === 'Michelin 265/65R17' && sent.serviced_on === TODAY, JSON.stringify(sent && { ...sent, attachments: undefined }));
  const file = sent && sent.attachments && sent.attachments[0];
  check('photo: the request carries one JPEG, 950 KB or less', !!file && sent.attachments.length === 1 && file.mime_type === 'image/jpeg' && magic(file.data_base64).startsWith('ffd8ff') && bytesOf(file.data_base64) <= 950000,
    file ? `${file.mime_type} ${Math.round(bytesOf(file.data_base64) / 1000)} KB from ${Math.round(bigPhoto.size / 1000)} KB` : 'no file');
  check('photo: it is labelled as an invoice', !!file && file.category === 'invoice');
  await waitFor(() => note().startsWith('Saved') && rows().length === 3);
  check('save: the note says it was saved and that the reminder moved', note() === 'Saved. The maintenance reminder was moved up.', note());
  check('save: the new record is in the list and open', rows().length === 3 && !!$('.nq-svc-panel') && text($('.nq-svc-panel h4')).startsWith('Tyres'));
  check('save: the form is empty again', field('odometer').value === '' && field('warrantyMonths').value === '' && field('files').value === '');
  await waitFor(() => $$('.nq-svc-files li').length === 1);
  check('save: its file is listed as an invoice', $$('.nq-svc-files li').length === 1 && text($('.nq-svc-files li')).startsWith('Invoice · JPEG'), text($('.nq-svc-files')));

  const view1 = $$('.nq-svc-files li button')[0];
  if (view1) view1.click();
  const image = await waitFor(() => { const img = $('.nq-svc-preview img'); return img && img.complete && img.naturalWidth > 0 ? img : null; });
  check('file: viewing a photo shows it on the page', !!image && image.src.startsWith('blob:'));
  check('file: it was fetched with the login token from the right address', fileFetches.length === 1 && /\/api\/v1\/service-records\/100\/attachments\/\d+$/.test(fileFetches[0].url) && fileFetches[0].auth === 'Bearer tok-1', JSON.stringify(fileFetches));
  layout('vehicle with a record open');
  await stage('3-record-open');

  await pickMenu(2, 'Files and add an invoice');
  await waitFor(() => text($('.nq-svc-panel h4')).startsWith('Tyres') && text($('.nq-svc-panel')).includes('no invoice yet'));
  check('add later: a record without an invoice says so', text($('.nq-svc-panel')).includes('This record has no invoice yet.'));
  check('add later: the photo of the other record is closed', !$('.nq-svc-preview'));
  setFiles(field('moreFiles'), [notAnInvoice]); await sleep(40);
  const countBefore = requests.filter((r) => r.method === 'POST').length;
  button('Upload files').click(); await sleep(60);
  check('add later: a text file is refused and nothing is sent', requests.filter((r) => r.method === 'POST').length === countBefore && note().includes('not accepted'), note());
  setFiles(field('moreFiles'), [smallPng]); setValue(field('moreCategory'), 'invoice'); await sleep(40);
  const before2 = requests.length;
  button('Upload files').click();
  const upload = await waitFor(() => requests.slice(before2).find((r) => r.method === 'POST' && r.path === '/api/v1/service-records/2/attachments'), 10000);
  check('add later: the file went to that record, as it is (small photo)', !!upload && upload.body.attachments.length === 1 && upload.body.attachments[0].mime_type === 'image/png' && magic(upload.body.attachments[0].data_base64) === '89504e47' && upload.body.attachments[0].category === 'invoice');
  await waitFor(() => note() === 'Files added.' && !!rowOf(2) && text(rowOf(2)).includes('Recorded'));
  check('add later: the record is now complete and the chip drops to 0', text(rowOf(2)).includes('Recorded') && text(chip('Need an invoice')).endsWith('0') && chip('Need an invoice').disabled, $$('.nq-svc-chip').map(text).join(' | '));

  const voidButton = () => button('Void the record');
  check('void: the button is off until a reason is written', voidButton().disabled);
  setValue(field('reason'), 'Tyres were not changed, entered by mistake'); await sleep(40);
  check('void: with a reason it can be pressed', !voidButton().disabled);
  const before3 = requests.length;
  voidButton().click();
  const voided = await waitFor(() => requests.slice(before3).find((r) => r.method === 'POST' && r.path === '/api/v1/service-records/2/void'));
  check('void: the reason was sent', !!voided && voided.body.reason === 'Tyres were not changed, entered by mistake');
  await waitFor(() => note().startsWith('The record was voided') && $('.nq-svc-voidnote'));
  check('void: the record is shown as voided, with the reason', !!$('.nq-svc-voidnote') && text($('.nq-svc-voidnote')).includes('Tyres were not changed'), note());
  check('void: it is gone from the list unless "Show voided" is on', !rowOf(2) && rows().length === 2);
  check('void: a voided record offers no upload and no void', !button('Upload files') && !button('Void the record'));
}

async function staleAnswer() {
  window.__slowVehicleOne = true;
  render({ k: 'stale', lang: 'en', vehicleId: '1' });
  await sleep(20);
  render({ k: 'stale', lang: 'en', vehicleId: '2' });
  await waitFor(() => rows().length >= 1, 3000);
  await sleep(450); // long enough for the slow answer for vehicle 1 to arrive
  window.__slowVehicleOne = false;
  const kinds = rows().map((r) => text(r));
  check('stale answer: an old answer for the previous vehicle never replaces the current list', rows().length === 2 && kinds.some((t) => t.includes('Engine oil')) && !kinds.some((t) => t.includes('Tyres')), kinds.join(' | '));
}

async function arabic() {
  render({ k: 'company-ar', lang: 'ar', vehicleId: '' });
  await waitFor(() => rows().length === 4);
  const panel = $('.nq-svc');
  check('Arabic: the panel is right-to-left', panel.getAttribute('dir') === 'rtl' && getComputedStyle(panel).direction === 'rtl');
  check('Arabic: the heading and the chips are in Arabic', text($('.nq-svc h3')) === 'الفواتير والضمان وسجل الصيانة' && !!chip('بلا فاتورة') && !!chip('السجلات'), $$('.nq-svc-chip').map(text).join(' | '));
  check('Arabic: the table headings are in Arabic', ['التاريخ', 'الخدمة', 'العداد', 'الضمان', 'الحالة'].every((word) => $$('.nq-svc-table th').some((th) => text(th) === word)), $$('.nq-svc-table th').map(text).join(' | '));
  // record 2 was voided in the scene before, so the tyres row shown now is the one saved there (it has its invoice)
  check('Arabic: services and statuses are in Arabic', !!rowOf(100) && text(rowOf(1)).includes('البطارية') && text(rowOf(100)).includes('الإطارات') && text(rowOf(100)).includes('مسجّلة') && text(rowOf(3)).includes('ينتهي خلال') && text(rowOf(1)).includes('ساري'), rows().map(text).join(' || '));
  const chips = $$('.nq-svc-chip');
  check('Arabic: the chips start on the right-hand side', chips[0].getBoundingClientRect().right >= chips[chips.length - 1].getBoundingClientRect().right - 0.5);
  check('Arabic: plate numbers and dates stay left-to-right', rowOf(1).querySelector('td[dir="ltr"]') !== null && $$('td', rowOf(1)).some((td) => td.getAttribute('dir') === 'ltr' && text(td).includes('2026-11-01')));
  $('.nq-svc-new').open = true;
  check('Arabic: the form is in Arabic', text($('.nq-svc-form')).includes('قراءة العداد وقت الخدمة') && text($('.nq-svc-new summary')).startsWith('تسجيل خدمة جديدة'));
  layout('Arabic, form open');
  await stage('4-arabic-form');
  await pickMenu(1, 'الملفات وإضافة فاتورة');
  await waitFor(() => $$('.nq-svc-files li').length === 1);
  check('Arabic: the files of a record are listed in Arabic', text($('.nq-svc-files li')).startsWith('فاتورة'), text($('.nq-svc-files')));
  layout('Arabic, record open');
  await stage('5-arabic-record');
}

(async () => {
  await sleep(100);
  await makeFixtures();
  for (const [name, run] of [['company list', companyList], ['one vehicle', oneVehicle], ['stale answer', staleAnswer], ['Arabic', arabic]]) {
    try { await run(); } catch (error) { check(`the ${name} checks ran to the end`, false, error && error.stack ? error.stack : error); }
  }
  layout('end of the page');
  check('no script error was raised on the page', errors.length === 0, errors.join(' | '));
  $('#out').textContent = JSON.stringify({ control: CONTROL, broken: BREAK, width: window.innerWidth, height: window.innerHeight, results });
})();
