// Browser-side half of scripts/check-driver-form.mjs (CI only, never part of the production bundle).
// It mounts the REAL DriverEditPage, the ONE page that adds a driver (no driver given) and edits a driver, drives it the way a manager
// does (typing, choosing, clicking Save and Cancel) against stand-ins for the server calls, and writes every check as JSON into <pre id="out">.
// Opened with "#wide" or "#vehicles" ONE thing is broken on purpose (a box far too wide / the free-vehicle rule ignored): the matching
// checks must then FAIL, which proves they can tell good from bad.
import { createRoot } from 'react-dom/client';
import '../src/vehicle-editor.css';
import DriverEditPage from '../src/DriverEditPage';

const BREAK = window.location.hash.slice(1); // '' = the real behaviour
const CONTROL = BREAK !== '';
const results = [];
const errors = [];
window.addEventListener('error', (event) => errors.push(String(event.message)));
window.addEventListener('unhandledrejection', (event) => errors.push(String(event.reason && event.reason.message ? event.reason.message : event.reason)));
const check = (name, ok, detail = '') => results.push({ name, ok: Boolean(ok), detail: String(detail) });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const text = (el) => (el ? el.textContent.replace(/\s+/g, ' ').trim() : '');
async function waitFor(fn, ms = 4000) {
  const end = Date.now() + ms;
  while (Date.now() < end) { const value = fn(); if (value) return value; await sleep(20); }
  return null;
}

// ---------------------------------------------------------------- what the page is given

const DRIVER = { id: 3, company_id: 1, full_name: 'Ali Hassan', phone: '+966501234567', status: 'active' };
const DETAILS = { id_number: '1234567890', site_name: 'Riyadh depot', vehicle_id: 1 };
const VEHICLES = [
  { id: 1, company_id: 1, plate_number: 'ABC 1234', make_model: 'Toyota Hilux', assigned_driver_id: 3 },
  { id: 2, company_id: 1, plate_number: 'DEF 5678', make_model: 'Hyundai Staria', assigned_driver_id: null },
  { id: 3, company_id: 1, plate_number: 'GHI 9012', make_model: 'Kia Sportage', assigned_driver_id: 9 },
  { id: 4, company_id: 2, plate_number: 'JKL 3456', make_model: 'Nissan Patrol', assigned_driver_id: null },
  { id: 5, company_id: 1, plate_number: 'MNO 7777', make_model: 'Ford Transit' },
];
const COMPANY = 'Al Riadah Transport';

// ---------------------------------------------------------------- driving the page

function setValue(el, value) {
  const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }));
}
const label = (start) => $$('.nq-vehicle-editor label').find((l) => text(l).startsWith(start));
const box = (start) => $('input,select,textarea', label(start));
const saveButtons = () => $$('.nq-vehicle-editor button.nq-ve-save');
const cancelButton = () => $('.nq-vehicle-editor .nq-ve-footer .nq-ve-cancel');
const alertText = () => text($('.nq-vehicle-editor .nq-ve-main > [role="alert"]'));
const footerText = () => text($('.nq-ve-footer > span'));
const optionTexts = (select) => $$('option', select).map((o) => text(o));
const buttonWith = (start) => $$('.nq-vehicle-editor button').find((b) => text(b).startsWith(start));
const root = createRoot(document.getElementById('root'));

// every call the page makes to its owner, and every confirm() it raises
const calls = { created: [], photos: [], saved: [], closed: 0 };
const confirms = [];
let confirmAnswer = true;
window.confirm = (message) => { confirms.push(message); return confirmAnswer; };

async function show(props) {
  const all = BREAK === 'vehicles' ? VEHICLES.map((v) => ({ ...v, assigned_driver_id: null })) : VEHICLES;
  root.render(<div id="host" data-scene={props.k} style={{ padding: 8 }}><DriverEditPage key={props.k} driver={null} details={null} companyId={1} companyName={COMPANY}
    needsSite vehicles={all} lang="en" lastLogin="2026-11-20T08:30:00Z"
    onClose={() => { calls.closed += 1; }}
    onSave={async (changes) => { await sleep(120); if (props.failSave) throw new Error(props.failSave); calls.saved.push(changes); }}
    onCreate={async (driver, photo) => { await sleep(120); if (props.failCreate) throw new Error(props.failCreate); calls.created.push(driver); calls.photos.push(photo ?? null); }}
    {...props} /></div>);
  // React draws on its own schedule: wait until THIS scene is on the screen, not the one before it
  await waitFor(() => $(`#host[data-scene="${props.k}"] .nq-vehicle-editor`));
}
const click = (el) => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
function submit() { $('.nq-vehicle-editor form').requestSubmit(); }
// the browser's own checks (required, length) are skipped to reach the page's own rule in words
function submitWithoutBrowserChecks() { const form = $('.nq-vehicle-editor form'); form.noValidate = true; form.requestSubmit(); form.noValidate = false; }

function layout(name) {
  const page = $('.nq-vehicle-editor');
  const pr = page.getBoundingClientRect();
  check(`layout (${name}): the page is inside the window`, pr.left >= -0.5 && pr.right <= window.innerWidth + 0.5, `${Math.round(pr.left)}..${Math.round(pr.right)} of ${window.innerWidth}`);
  check(`layout (${name}): no sideways scroll`, document.documentElement.scrollWidth <= window.innerWidth + 1, `${document.documentElement.scrollWidth} > ${window.innerWidth}`);
  const wide = $$('input,select,textarea,button', page).filter((el) => el.getBoundingClientRect().right > pr.right + 1);
  check(`layout (${name}): every box and button is inside the page`, wide.length === 0, wide.map((el) => el.name || el.className || el.tagName).join(', '));
}

// ---------------------------------------------------------------- scene 1: adding a driver of a company

async function adding() {
  await show({ k: 'add', driver: null, details: null });
  const page = $('.nq-vehicle-editor');
  check('add: it is the driver editor page with the add wording', text($('h2', page)) === 'Add a driver' && text($('.nq-ve-kicker', page)).includes('NEW DRIVER') && page.getAttribute('aria-label') === 'Add driver', text($('h2', page)));
  check('add: the breadcrumb says "New driver"', text($('.nq-ve-breadcrumb strong', page)) === 'New driver');
  check('add: there is no "Registered" badge, no Driver ID, no status box and no last-login box (nothing exists yet)',
    !$('.nq-ve-availability', page) && !label('Driver ID') && !label('Driver status') && !label('Last app login'));
  check('add: there is no sign out / reset password control (the driver has no phone yet)', !buttonWith('Sign out') && !buttonWith('Reset password'));
  check('add: the company is shown and cannot be changed', box('Company')?.readOnly === true && box('Company').value === COMPANY);
  check('add: every box is empty', ['Full name', 'Mobile number', 'ID / Iqama number', 'Site / Branch', 'Private temporary password'].every((name) => box(name) && box(name).value === '') && box('Assign available vehicle').value === '');
  check('add: the password box hides what is typed and does not let the browser fill an old password in', box('Private temporary password').type === 'password' && box('Private temporary password').autocomplete === 'new-password');
  check('add: name, mobile, ID, site and password are required', ['Full name', 'Mobile number', 'ID / Iqama number', 'Site / Branch', 'Private temporary password'].every((name) => box(name).required));
  check('add: "Create driver & enable login" is there but cannot be pressed while nothing is entered', saveButtons().length === 2 && saveButtons().every((b) => b.disabled && text(b) === 'Create driver & enable login'), saveButtons().map((b) => text(b)).join('|'));
  check('add: the footer says nothing is entered yet', footerText() === 'Nothing entered yet', footerText());
  const vehicles = optionTexts(box('Assign available vehicle'));
  check('add: only free vehicles of this company can be chosen', vehicles.length === 3 && vehicles[0].startsWith('No vehicle') && vehicles[1].startsWith('DEF 5678') && vehicles[2].startsWith('MNO 7777'), vehicles.join(' | '));
  check('add: the browser boxes carry the same limits as the server (name 160, mobile 40, ID 40, site 160, password 8 to 128)',
    box('Full name').maxLength === 160 && box('Mobile number').maxLength === 40 && box('ID / Iqama number').maxLength === 40 && box('Site / Branch').maxLength === 160 &&
    box('Private temporary password').minLength === 8 && box('Private temporary password').maxLength === 128 && box('ID / Iqama number').minLength === 4);

  setValue(box('Full name'), '  Omar Saleh ');
  await waitFor(() => !saveButtons()[0].disabled);
  check('add: typing the name enables the button and the preview shows it', !saveButtons()[0].disabled && text($('.nq-ve-preview strong')) === 'Omar Saleh', text($('.nq-ve-preview strong')));
  check('add: the footer says it is not saved yet', footerText() === 'Not saved yet', footerText());

  // refusals in words, one at a time, in the order a person fills the page (the browser's own checks are skipped to reach the page's rule)
  const refusal = async (expected, name) => {
    submitWithoutBrowserChecks();
    await waitFor(() => alertText() === expected, 800);
    check(`add: ${name}, and nothing is sent`, alertText() === expected && calls.created.length === 0, alertText());
  };
  setValue(box('Mobile number'), '501234567');
  await refusal('Enter an international mobile number, e.g. +9665XXXXXXXX', 'a number that is not international is refused in words');
  setValue(box('Mobile number'), '0501112233');
  setValue(box('ID / Iqama number'), '123');
  await refusal('Enter the ID / Iqama number (4–40 characters).', 'an ID of 3 characters is refused in words');
  setValue(box('ID / Iqama number'), '2345678901');
  await refusal('Enter the site / branch of the driver.', 'an empty site is refused in words');
  setValue(box('Site / Branch'), ' Jeddah ');
  setValue(box('Private temporary password'), 'short');
  await refusal('The password needs 8 or more characters, with letters and numbers.', 'a short password is refused in words');

  // a good driver, one press
  setValue(box('Private temporary password'), 'a-long-private-1');
  setValue(box('Assign available vehicle'), '5');
  check('add: the choices are shown in the boxes', box('Assign available vehicle').value === '5');
  submit();
  await waitFor(() => saveButtons()[0].disabled && text(saveButtons()[0]) === 'Creating…', 1500);
  check('add: while it is being created the button says so and cannot be pressed again', saveButtons().every((b) => b.disabled && text(b) === 'Creating…'), saveButtons().map((b) => text(b)).join('|'));
  submit();
  await waitFor(() => calls.created.length >= 1);
  await sleep(300);
  check('add: one press sends one request, with every field, trimmed, the password as typed', calls.created.length === 1 && JSON.stringify(calls.created[0]) === JSON.stringify({
    company_id: 1, full_name: 'Omar Saleh', phone: '0501112233', id_number: '2345678901', site_name: 'Jeddah', vehicle_id: 5, initial_password: 'a-long-private-1', kind: 'driver',
  }), JSON.stringify(calls.created[0]));
  check('add: the error that was shown is gone once it is sent', alertText() === '');
  layout('add');
}

async function addingWithoutVehicle() {
  await show({ k: 'add-novehicle', driver: null, details: null });
  setValue(box('Full name'), 'Sami Nasser');
  setValue(box('Mobile number'), '+966 55 000 1122');
  setValue(box('ID / Iqama number'), '9988776655');
  setValue(box('Site / Branch'), 'Dammam');
  setValue(box('Private temporary password'), 'twelve chars 12');
  const before = calls.created.length;
  submit();
  await waitFor(() => calls.created.length === before + 1);
  check('add without a vehicle: no vehicle is sent as null', calls.created.length === before + 1 && calls.created[before].vehicle_id === null, JSON.stringify(calls.created[before]));
}

// a passenger (rides the buses): the vehicle box gives way to a note, and no vehicle is sent even if one was chosen first
async function addingAPassenger() {
  await show({ k: 'add-passenger', driver: null, details: null });
  setValue(box('Full name'), 'Sara Ali');
  setValue(box('Mobile number'), '+966 55 111 2233');
  setValue(box('ID / Iqama number'), '5566778899');
  setValue(box('Site / Branch'), 'Riyadh');
  setValue(box('Private temporary password'), 'twelve chars 12');
  setValue(box('Assign available vehicle'), '5');
  check('add a passenger: the account type starts as driver', box('Account type').value === 'driver');
  setValue(box('Account type'), 'passenger');
  await waitFor(() => !label('Assign available vehicle'), 1500);
  check('add a passenger: the vehicle box is gone', !label('Assign available vehicle'));
  const before = calls.created.length;
  submit();
  await waitFor(() => calls.created.length === before + 1);
  check('add a passenger: the type is sent and no vehicle', calls.created.length === before + 1 && calls.created[before].kind === 'passenger' && calls.created[before].vehicle_id === null, JSON.stringify(calls.created[before]));
}

// an individual's account has no site / department at all
async function addingForAnIndividual() {
  await show({ k: 'add-individual', driver: null, details: null, needsSite: false });
  check('add (individual): there is no site box', !label('Site / Branch'));
  setValue(box('Full name'), 'Khaled Person');
  setValue(box('Mobile number'), '+966500000001');
  setValue(box('ID / Iqama number'), '1000000001');
  setValue(box('Private temporary password'), 'twelve chars 12');
  const before = calls.created.length;
  submit();
  await waitFor(() => calls.created.length === before + 1);
  check('add (individual): no site is asked for and an empty one is sent', calls.created.length === before + 1 && calls.created[before].site_name === '', JSON.stringify(calls.created[before]));
}

async function addingRefused() {
  await show({ k: 'add-refused', driver: null, details: null, failCreate: 'Phone number already registered in this company' });
  setValue(box('Full name'), 'Omar Saleh');
  setValue(box('Mobile number'), '+966501112233');
  setValue(box('ID / Iqama number'), '2345678901');
  setValue(box('Site / Branch'), 'Jeddah');
  setValue(box('Private temporary password'), 'a-long-private-1');
  const before = calls.created.length;
  submit();
  await waitFor(() => alertText());
  await sleep(60);
  check('add refused: the server\'s reason is shown on the page', alertText() === 'Phone number already registered in this company', alertText());
  check('add refused: what was typed is still there and the page can be tried again', box('Mobile number').value === '+966501112233' && box('Private temporary password').value === 'a-long-private-1' && !saveButtons()[0].disabled && calls.created.length === before);
}

async function addingNothingToSave() {
  await show({ k: 'add-clean', driver: null, details: null });
  const confirmsBefore = confirms.length;
  const closedBefore = calls.closed;
  click(cancelButton());
  await sleep(50);
  check('add: Cancel with nothing entered closes at once, without asking', calls.closed === closedBefore + 1 && confirms.length === confirmsBefore);
}

async function addingCancel() {
  await show({ k: 'add-cancel', driver: null, details: null });
  setValue(box('Full name'), 'TYPED ONE');
  const closedBefore = calls.closed;
  confirmAnswer = false;
  click(cancelButton());
  await sleep(50);
  check('add: Cancel after typing asks first, and "no" keeps the page open', confirms[confirms.length - 1] === 'Discard this new driver?' && calls.closed === closedBefore && box('Full name').value === 'TYPED ONE', confirms[confirms.length - 1]);
  confirmAnswer = true;
  click(cancelButton());
  await sleep(50);
  check('add: "yes" closes it', calls.closed === closedBefore + 1);
}

// ---------------------------------------------------------------- scene 1b: the photo block of the add page

async function addingWithAPhoto() {
  await show({ k: 'add-no-access', driver: null, details: null });
  check('photo (add): without the access given the page has no photo block', !$('#nq-driver-photo'));
  window.fetch = async () => { throw new Error('the add page must not ask the server about a photo that cannot exist yet'); };
  await show({ k: 'add-photo', driver: null, details: null, photo: { api: 'https://nuqati.test', token: 't' } });
  const block = $('#nq-driver-photo');
  check('photo (add): the block is there and says the photo is saved when the driver is added', Boolean(block) && /Driver photo/.test(text(block)) && /saved when you add the driver/.test(text(block)), text(block));
  check('photo (add): the block is a section of the page, between the vehicle and the sign-in sections', Boolean(block) && block.classList.contains('nq-ve-section') && block.previousElementSibling && (block.previousElementSibling.id === 'nq-driver-assignment' || block.previousElementSibling.id === 'nq-driver-city' || !!block.previousElementSibling.querySelector('#nq-driver-assignment')) && block.nextElementSibling && block.nextElementSibling.id === 'nq-driver-signin');
  setValue(box('Full name'), 'Omar Saleh'); setValue(box('Mobile number'), '0501112233'); setValue(box('ID / Iqama number'), '2345678901');
  setValue(box('Site / Branch'), 'Jeddah'); setValue(box('Private temporary password'), 'a-long-private-1');
  // a real picture is chosen in the photo block
  const canvas = document.createElement('canvas'); canvas.width = 900; canvas.height = 600;
  const g = canvas.getContext('2d'); g.fillStyle = '#3366aa'; g.fillRect(0, 0, 900, 600); g.fillStyle = '#ffcc00'; g.fillRect(200, 100, 300, 300);
  const file = new File([await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9))], 'me.jpg', { type: 'image/jpeg' });
  const transfer = new DataTransfer(); transfer.items.add(file);
  const input = $('input[type="file"]', block); input.files = transfer.files; input.dispatchEvent(new Event('change', { bubbles: true }));
  await waitFor(() => $('img.nq-photo-img', block));
  check('photo (add): the chosen picture is shown at once', Boolean($('img.nq-photo-img', block)));
  const before = calls.created.length;
  submit();
  await waitFor(() => calls.created.length === before + 1);
  check('photo (add): one press hands the driver AND the prepared photo to the page that sends them', calls.created.length === before + 1 && calls.photos[before] instanceof Blob && calls.photos[before].type === 'image/jpeg' && calls.photos[before].size > 500, String(calls.photos[before] && calls.photos[before].size));
  // a second driver without a picture: nothing is handed up
  await show({ k: 'add-photo-none', driver: null, details: null, photo: { api: 'https://nuqati.test', token: 't' } });
  setValue(box('Full name'), 'Sami Nasser'); setValue(box('Mobile number'), '0507778899'); setValue(box('ID / Iqama number'), '2345678902');
  setValue(box('Site / Branch'), 'Jeddah'); setValue(box('Private temporary password'), 'a-long-private-2');
  submit();
  await waitFor(() => calls.created.length === before + 2);
  check('photo (add): without a picture none is handed up', calls.photos[before + 1] === null, String(calls.photos[before + 1]));
}

// ---------------------------------------------------------------- scene 2: editing a driver

async function editing(canManageAccess, name) {
  await show({ k: `edit-${name}`, driver: DRIVER, details: DETAILS, canManageAccess, deviceSession: { linked: true, active: false, since: null, last_login_at: null }, onReleaseDevice: async () => {}, onResetPassword: async () => ({ status: 'ok', released_device: false }) });
  const page = $('.nq-vehicle-editor');
  const n = (what) => `edit (${name}): ${what}`;
  check(n('it is the same page with the edit wording and the driver'), text($('h2', page)) === 'Edit driver Ali Hassan' && text($('.nq-ve-breadcrumb strong', page)) === 'Ali Hassan' && page.getAttribute('aria-label') === 'Edit driver', text($('h2', page)));
  check(n('the "Registered" badge and the Driver ID are shown'), !!$('.nq-ve-availability', page) && box('Driver ID')?.value === '3');
  check(n('the boxes hold the driver as he is recorded'), box('Full name').value === 'Ali Hassan' && box('Mobile number').value === '+966501234567' && box('ID / Iqama number').value === '1234567890' && box('Site / Branch').value === 'Riyadh depot' && box('Assigned vehicle').value === '1' && box('Driver status').value === 'active');
  check(n('there is no password box (a password is reset in its own section)'), !label('Private temporary password'));
  check(n('there is nothing to save yet'), saveButtons().every((b) => b.disabled && text(b) === 'Save all changes') && footerText() === 'All fields are up to date', footerText());
  // 20 December 2026: sign out, reset password and unlock are in the ⋮ menu of the section
  const phoneMenu = page.querySelector('.nq-da-actions button[aria-label="Phone sign-in actions"]');
  check(n('the phone sign-in controls are shown only to who may use them'), canManageAccess ? !!phoneMenu : !phoneMenu);
  if (canManageAccess && phoneMenu) {
    phoneMenu.click();
    await new Promise((r) => setTimeout(r, 50));
    const items = [...document.querySelectorAll('[role="menuitem"]')].map((el) => text(el));
    check(n('its ⋮ menu holds sign out and reset password'), items.some((t) => t.includes("Sign out driver's phone")) && items.some((t) => t.includes('Reset password')), items.join(' | '));
    phoneMenu.click();   // closes it again
    await new Promise((r) => setTimeout(r, 50));
  }
  check(n('the last app login is shown'), !!label('Last app login') && box('Last app login').readOnly && !/Never/.test(box('Last app login').value), box('Last app login') && box('Last app login').value);
  const vehicles = optionTexts(box('Assigned vehicle'));
  check(n('the vehicles offered are the free ones and the driver\'s own'), vehicles.length === 4 && vehicles[0].startsWith('Unassigned') && vehicles.some((v) => v.startsWith('ABC 1234')) && vehicles.some((v) => v.startsWith('DEF 5678')) && vehicles.some((v) => v.startsWith('MNO 7777')) && !vehicles.some((v) => v.startsWith('GHI 9012')) && !vehicles.some((v) => v.startsWith('JKL 3456')), vehicles.join(' | '));

  setValue(box('Full name'), ' Ali Hassan Jr ');
  await waitFor(() => !saveButtons()[0].disabled);
  check(n('a change enables Save and the footer says so'), !saveButtons()[0].disabled && footerText() === 'Unsaved changes', footerText());
  const savedBefore = calls.saved.length;
  submit();
  await waitFor(() => text(saveButtons()[0]) === 'Saving…', 1500);
  check(n('while saving the button says so'), saveButtons().every((b) => b.disabled && text(b) === 'Saving…'));
  await waitFor(() => calls.saved.length === savedBefore + 1);
  check(n('only the changed field is sent'), JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ full_name: 'Ali Hassan Jr' }), JSON.stringify(calls.saved[calls.saved.length - 1]));

  await show({ k: `edit-more-${name}`, driver: DRIVER, details: DETAILS, canManageAccess });
  setValue(box('Driver status'), 'inactive');
  setValue(box('Assigned vehicle'), '');
  setValue(box('ID / Iqama number'), ' 5555555555 ');
  setValue(box('Site / Branch'), ' Dammam ');
  setValue(box('Mobile number'), '0509998877');
  let before = calls.saved.length;
  submit();
  await waitFor(() => calls.saved.length === before + 1);
  check(n('a new status, no vehicle, a new ID, site and number are sent as such, and nothing else'), JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ phone: '0509998877', status: 'inactive', id_number: '5555555555', site_name: 'Dammam', vehicle_id: null }), JSON.stringify(calls.saved[calls.saved.length - 1]));

  await show({ k: `edit-vehicle-${name}`, driver: DRIVER, details: DETAILS, canManageAccess });
  setValue(box('Assigned vehicle'), '2');
  before = calls.saved.length;
  submit();
  await waitFor(() => calls.saved.length === before + 1);
  check(n('choosing another free vehicle sends its id'), JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ vehicle_id: 2 }), JSON.stringify(calls.saved[calls.saved.length - 1]));

  await show({ k: `edit-refusal-${name}`, driver: DRIVER, details: DETAILS, canManageAccess });
  setValue(box('ID / Iqama number'), '');
  submitWithoutBrowserChecks();
  await waitFor(() => alertText());
  check(n('clearing the ID is refused in words, and nothing is sent'), alertText() === 'ID/Iqama and site must both be filled to change identification details.' && calls.saved.length === before + 1, alertText());
  setValue(box('Full name'), 'A');
  setValue(box('ID / Iqama number'), '1234567890');
  submitWithoutBrowserChecks();
  await waitFor(() => alertText().startsWith('Enter a valid name'));
  check(n('a one-letter name is refused in words'), alertText() === 'Enter a valid name (2–160 characters) and mobile number.', alertText());

  const confirmsBefore = confirms.length;
  confirmAnswer = true;
  click(cancelButton());
  await sleep(50);
  check(n('Cancel with a change asks with the edit wording'), confirms.length === confirmsBefore + 1 && confirms[confirms.length - 1] === 'Discard unsaved driver changes?', confirms[confirms.length - 1]);
  await show({ k: `edit-layout-${name}`, driver: DRIVER, details: DETAILS, canManageAccess, deviceSession: { linked: true, active: true, since: '2026-11-20T08:30:00Z', last_login_at: null } });
  layout(`edit ${name}`);
}

async function editingRefused() {
  await show({ k: 'edit-refused', driver: DRIVER, details: DETAILS, failSave: 'Phone already in use' });
  setValue(box('Mobile number'), '+966501999999');
  submit();
  await waitFor(() => alertText());
  check('edit refused: the server\'s reason is shown on the page and the typing stays', alertText() === 'Phone already in use' && box('Mobile number').value === '+966501999999');
}

// an individual's driver: no site box, and the ID can be changed without one (it used to be refused)
async function editingForAnIndividual() {
  const details = { id_number: '1000000001', site_name: '', vehicle_id: null };
  await show({ k: 'edit-individual', driver: DRIVER, details, needsSite: false });
  check('edit (individual): there is no site box', !label('Site / Branch'));
  setValue(box('ID / Iqama number'), '1000000002');
  const before = calls.saved.length;
  submit();
  await waitFor(() => calls.saved.length === before + 1 || alertText());
  check('edit (individual): the ID can be changed without a site, and no site is sent', calls.saved.length === before + 1 && JSON.stringify(calls.saved[before]) === JSON.stringify({ id_number: '1000000002' }), alertText() || JSON.stringify(calls.saved[before]));
}

// ---------------------------------------------------------------- scene 3: Arabic

async function arabic() {
  await show({ k: 'ar-add', driver: null, details: null, lang: 'ar' });
  const page = $('.nq-vehicle-editor');
  check('Arabic add: the page is right-to-left', page.getAttribute('dir') === 'rtl' && getComputedStyle(page).direction === 'rtl');
  check('Arabic add: the heading, the breadcrumb and the button are in Arabic', text($('h2', page)) === 'إضافة سائق' && text($('.nq-ve-breadcrumb strong', page)) === 'سائق جديد' && saveButtons().every((b) => text(b) === 'إنشاء سائق وتفعيل الدخول'), text($('h2', page)));
  check('Arabic add: the footer is in Arabic', footerText() === 'لم يُدخل شيء بعد', footerText());
  setValue(box('الاسم الكامل'), 'Q');
  submitWithoutBrowserChecks();
  await waitFor(() => alertText());
  check('Arabic add: a refusal is in Arabic', alertText() === 'أدخل اسماً صحيحاً (2–160 حرفاً).', alertText());
  confirmAnswer = false;
  click(cancelButton());
  await sleep(50);
  check('Arabic add: the question before leaving is in Arabic', confirms[confirms.length - 1] === 'تجاهل هذا السائق الجديد؟', confirms[confirms.length - 1]);
  layout('Arabic add');
  await show({ k: 'ar-edit', driver: DRIVER, details: DETAILS, lang: 'ar' });
  check('Arabic edit: the heading and the button are in Arabic', text($('h2')).startsWith('تعديل السائق') && saveButtons().every((b) => text(b) === 'حفظ جميع التغييرات'), text($('h2')));
  layout('Arabic edit');
}

(async () => {
  await sleep(100);
  if (BREAK === 'wide') { const style = document.createElement('style'); style.textContent = '.nq-ve-fields input{min-width:1400px !important}'; document.head.appendChild(style); }
  for (const [name, run] of [
    ['adding', adding], ['adding with a photo', addingWithAPhoto], ['adding without a vehicle', addingWithoutVehicle], ['adding a passenger', addingAPassenger], ['adding for an individual', addingForAnIndividual],
    ['adding, refused', addingRefused], ['adding, nothing to save', addingNothingToSave], ['adding, cancel', addingCancel],
    ['editing with the sign-in controls', () => editing(true, 'administrator')], ['editing without them', () => editing(false, 'manager')],
    ['editing, refused', editingRefused], ['editing for an individual', editingForAnIndividual], ['Arabic', arabic],
  ]) {
    try { await run(); } catch (error) { check(`the ${name} checks ran to the end`, false, error && error.stack ? error.stack : error); }
  }
  check('no script error was raised on the page', errors.length === 0, errors.join(' | '));
  $('#out').textContent = JSON.stringify({ control: CONTROL, broken: BREAK, width: window.innerWidth, height: window.innerHeight, results });
})();
