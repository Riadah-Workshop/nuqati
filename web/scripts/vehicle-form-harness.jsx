// Browser-side half of scripts/check-vehicle-form.mjs (CI only, never part of the production bundle).
// It mounts the REAL VehicleEditPage, the ONE page that adds a vehicle (no vehicle given) and edits a vehicle, drives it the way a manager
// does (typing, choosing, clicking Save and Cancel) against stand-ins for the server calls, and writes every check as JSON into <pre id="out">.
// Opened with "#wide" or "#drivers" ONE thing is broken on purpose (a box far too wide / the free-driver rule ignored): the matching
// checks must then FAIL, which proves they can tell good from bad.
import { createRoot } from 'react-dom/client';
import '../src/vehicle-editor.css';
import VehicleEditPage from '../src/VehicleEditPage';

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

const DRIVERS = [
  { id: 3, company_id: 1, full_name: 'Ali Hassan' },
  { id: 4, company_id: 1, full_name: 'Omar Saleh' },
  { id: 5, company_id: 2, full_name: 'Driver Of Another Company' },
  { id: 7, company_id: 1, full_name: 'Sami Nasser' },
];
const VEHICLES = [
  { id: 1, company_id: 1, plate_number: 'ABC 1234', make_model: 'Toyota Hilux', year: 2022, door_number: '014', odometer_km: 85000.5, assigned_driver_id: 7, vehicle_class: 'HV' },
  { id: 2, company_id: 1, plate_number: 'DEF 5678', make_model: 'Hyundai Staria', year: null, door_number: null, odometer_km: null, assigned_driver_id: 3, vehicle_class: 'LV' },
];
const COMPANY = 'Al Riadah Transport';
const OTHER = '__other__'; // the value of "Other (not in the list)" in the make and model drop lists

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
const alertText = () => text($('.nq-vehicle-editor [role="alert"]'));
const footerText = () => text($('.nq-ve-footer > span'));
const optionTexts = (select) => $$('option', select).map((o) => text(o));
// choosing in a drop list changes the lists that depend on it: give React time to draw them before the next step
async function pick(el, value) { setValue(el, value); await sleep(40); }
const root = createRoot(document.getElementById('root'));

// every call the page makes to its owner, and every confirm() it raises
const calls = { created: [], saved: [], closed: 0 };
const confirms = [];
let confirmAnswer = true;
window.confirm = (message) => { confirms.push(message); return confirmAnswer; };

async function show(props) {
  const free = BREAK === 'drivers' ? VEHICLES.map((v) => ({ ...v, assigned_driver_id: null })) : VEHICLES;
  root.render(<div id="host" data-scene={props.k} style={{ padding: 8 }}><VehicleEditPage key={props.k} companyId={1} companyName={COMPANY} drivers={DRIVERS} vehicles={free}
    canEdit canCorrectOdometer={false} lang="en"
    onClose={() => { calls.closed += 1; }}
    onSave={async (changes) => { await sleep(120); if (props.failSave) throw new Error(props.failSave); calls.saved.push(changes); }}
    onCreate={async (vehicle) => { await sleep(120); if (props.failCreate) throw new Error(props.failCreate); calls.created.push(vehicle); }}
    {...props} /></div>);
  // React draws on its own schedule: wait until THIS scene is on the screen, not the one before it
  await waitFor(() => $(`#host[data-scene="${props.k}"] .nq-vehicle-editor`));
}
const click = (el) => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
// the form is submitted the way a click on Save does; "validity" is read from the real boxes first, then the page's own rule is tried
function submit() { $('.nq-vehicle-editor form').requestSubmit(); }
function submitWithoutBrowserChecks() { const form = $('.nq-vehicle-editor form'); form.noValidate = true; form.requestSubmit(); form.noValidate = false; }

function layout(name) {
  const page = $('.nq-vehicle-editor');
  const pr = page.getBoundingClientRect();
  check(`layout (${name}): the page is inside the window`, pr.left >= -0.5 && pr.right <= window.innerWidth + 0.5, `${Math.round(pr.left)}..${Math.round(pr.right)} of ${window.innerWidth}`);
  check(`layout (${name}): no sideways scroll`, document.documentElement.scrollWidth <= window.innerWidth + 1, `${document.documentElement.scrollWidth} > ${window.innerWidth}`);
  const wide = $$('input,select,textarea,button', page).filter((el) => el.getBoundingClientRect().right > pr.right + 1);
  check(`layout (${name}): every box and button is inside the page`, wide.length === 0, wide.map((el) => el.name || el.className || el.tagName).join(', '));
}

// ---------------------------------------------------------------- scene 1: adding a vehicle

async function adding() {
  await show({ k: 'add', vehicle: null });
  const page = $('.nq-vehicle-editor');
  check('add: it is the vehicle editor page with the add wording', text($('h2', page)) === 'Add a vehicle' && text($('.nq-ve-kicker', page)).includes('NEW VEHICLE') && page.getAttribute('aria-label') === 'Add vehicle', text($('h2', page)));
  check('add: the breadcrumb says "New vehicle"', text($('.nq-ve-breadcrumb strong', page)) === 'New vehicle');
  check('add: there is no "Registered" badge and no Vehicle ID box (nothing exists yet)', !$('.nq-ve-availability', page) && !label('Vehicle ID'));
  check('add: the company is shown and cannot be changed', box('Company')?.readOnly === true && box('Company').value === COMPANY, box('Company') && box('Company').value);
  check('add: every box is empty, make, model and year say nothing is chosen, and the type is light',
    ['Plate number', 'Model year', 'Fleet / door number', 'Odometer at registration'].every((name) => box(name) && box(name).value === '') && box('Make').value === '' && box('Model *').value === '' && box('Vehicle type').value === 'LV');
  check('add: the order is vehicle type, make, model, model year', (() => {
    const order = ['Vehicle type', 'Make', 'Model *', 'Model year'].map((name) => label(name));
    return order.every((el, i) => el && (i === 0 || (order[i - 1].compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)));
  })());
  check('add: the odometer box can be typed in (it is the first reading, not a correction)', box('Odometer at registration').disabled === false);
  check('add: the odometer box says it is optional', text($('#nq-vehicle-odometer .nq-ve-info')).startsWith('Optional.'));
  check('add: "Add vehicle" is there but cannot be pressed while nothing is entered', saveButtons().length === 2 && saveButtons().every((b) => b.disabled && text(b) === 'Add vehicle'), saveButtons().map((b) => text(b)).join('|'));
  check('add: the footer says nothing is entered yet', footerText() === 'Nothing entered yet', footerText());
  const drivers = optionTexts(box('Assigned driver'));
  check('add: only free drivers of this company can be chosen', drivers.length === 2 && drivers[0].startsWith('Unassigned') && drivers[1].startsWith('Omar Saleh'), drivers.join(' | '));
  check('add: plate and door carry the server\'s limit of 40; make, model and year are drop lists', box('Plate number').maxLength === 40 && box('Fleet / door number').maxLength === 40 &&
    ['Make', 'Model *', 'Model year'].every((name) => box(name) instanceof HTMLSelectElement));
  check('add: only the plate is a required browser box; make and model are checked by the page in words', box('Plate number').required && !box('Make').required && !box('Model *').required && !box('Model year').required);
  const years = optionTexts(box('Model year'));
  check('add: the year list is "Not available / other", then 2040 down to 1990', years[0] === 'Not available / other' && years[1] === '2040' && years[years.length - 1] === '1990' && years.length === 1 + 2040 - 1990 + 1, `${years[0]} … ${years[years.length - 1]} (${years.length})`);
  const lightMakes = optionTexts(box('Make'));
  check('add: a light vehicle lists light makes, "Select make" first and "Other (not in the list)" last', lightMakes[0] === 'Select make' && lightMakes[lightMakes.length - 1] === 'Other (not in the list)' &&
    ['Toyota', 'Hyundai', 'Nissan', 'Chevrolet', 'Mercedes-Benz', 'Changan'].every((m) => lightMakes.includes(m)) && !lightMakes.includes('Scania') && !lightMakes.includes('Kenworth') && lightMakes.length > 100, `${lightMakes.length} entries`);
  check('add: the model list waits for the make', box('Model *').disabled === true && optionTexts(box('Model *')).join('|') === 'Select the make first|Other (not in the list)');
  await pick(box('Make'), 'Toyota');
  const toyotaModels = optionTexts(box('Model *'));
  check('add: choosing Toyota lists its light models, then Other', box('Model *').disabled === false && toyotaModels[0] === 'Select model' && ['Camry', 'Hilux', 'Land Cruiser'].every((m) => toyotaModels.includes(m)) &&
    !toyotaModels.includes('Coaster') && toyotaModels[toyotaModels.length - 1] === 'Other (not in the list)', `${toyotaModels.length} entries`);
  await pick(box('Vehicle type'), 'HV');
  const heavyMakes = optionTexts(box('Make'));
  const heavyToyota = optionTexts(box('Model *'));
  check('add: switching to heavy lists heavy makes; the make stays when it is in both lists, with that list\'s models', box('Make').value === 'Toyota' && ['Scania', 'Isuzu', 'Yutong', 'Sinotruk', 'Hino'].every((m) => heavyMakes.includes(m)) &&
    !heavyMakes.includes('Ferrari') && !heavyMakes.includes('Chery') && heavyToyota.includes('Coaster') && !heavyToyota.includes('Camry'), heavyToyota.join('|'));

  setValue(box('Plate number'), '  XYZ 987 ');
  await waitFor(() => !saveButtons()[0].disabled);
  check('add: typing the plate enables "Add vehicle" and the preview shows it', !saveButtons()[0].disabled && text($('.nq-ve-preview strong')) === 'XYZ 987', text($('.nq-ve-preview strong')));
  check('add: the footer says it is not saved yet', footerText() === 'Not saved yet', footerText());

  // refusals: the browser's own checks first, then the page's rule (the browser's check is skipped to reach it)
  submitWithoutBrowserChecks();
  await waitFor(() => alertText());
  check('add: a make without a model is refused in words, and nothing is sent', alertText() === 'Choose the model from the list, or choose Other and type it.' && calls.created.length === 0, alertText());
  await pick(box('Model *'), OTHER);
  check('add: choosing Other for the model shows a box to type it, up to 69 characters', box('Type the model')?.maxLength === 69 && box('Type the model').value === '');
  submitWithoutBrowserChecks();
  await waitFor(() => alertText() === 'Type the model.');
  check('add: Other without a typed model is refused in words', alertText() === 'Type the model.' && calls.created.length === 0, alertText());
  await pick(box('Make'), '');
  submitWithoutBrowserChecks();
  await waitFor(() => alertText().startsWith('Choose the make'));
  check('add: no make is refused in words', alertText() === 'Choose the make from the list, or choose Other and type it.' && calls.created.length === 0, alertText());
  await pick(box('Make'), OTHER);
  check('add: choosing Other for the make shows a box to type it (50 characters) and a box for the model (69), no model list', box('Type the make')?.maxLength === 50 && box('Type the model')?.maxLength === 69 && !label('Model *'));
  submitWithoutBrowserChecks();
  await waitFor(() => alertText().startsWith('Choose the make'));
  check('add: Other without a typed make is refused in words', alertText() === 'Choose the make from the list, or choose Other and type it.' && calls.created.length === 0, alertText());
  await pick(box('Make'), 'Isuzu');
  await pick(box('Model *'), 'NPR');
  await pick(box('Model year'), '2024');
  check('add: Isuzu NPR 2024 is chosen from the lists and shown in the preview', box('Make').value === 'Isuzu' && box('Model *').value === 'NPR' && box('Model year').value === '2024' && text($('.nq-ve-preview small')) === 'Isuzu NPR', text($('.nq-ve-preview small')));
  setValue(box('Odometer at registration'), '-5');
  check('add: the browser refuses a negative odometer', box('Odometer at registration').validity.rangeUnderflow === true);
  submitWithoutBrowserChecks();
  await waitFor(() => alertText().startsWith('Enter a valid odometer'));
  check('add: the page refuses a negative odometer in words, and nothing is sent', alertText() === 'Enter a valid odometer reading (0 or more).' && calls.created.length === 0, alertText());

  // a good vehicle, one press
  setValue(box('Fleet / door number'), ' 014 ');
  setValue(box('Assigned driver'), '4');
  setValue(box('Odometer at registration'), '85000.5');
  check('add: the choices are shown in the boxes', box('Vehicle type').value === 'HV' && box('Assigned driver').value === '4');
  submit();
  await waitFor(() => saveButtons()[0].disabled && text(saveButtons()[0]) === 'Adding…', 1500);
  check('add: while it is being added the button says so and cannot be pressed again', saveButtons().every((b) => b.disabled && text(b) === 'Adding…'), saveButtons().map((b) => text(b)).join('|'));
  submit();
  await waitFor(() => calls.created.length >= 1);
  await sleep(300);
  check('add: one press sends one request, with every field, empty ones as null', calls.created.length === 1 && JSON.stringify(calls.created[0]) === JSON.stringify({
    company_id: 1, plate_number: 'XYZ 987', make_model: 'Isuzu NPR', year: 2024, door_number: '014', assigned_driver_id: 4, odometer_km: 85000.5, vehicle_class: 'HV',
  }), JSON.stringify(calls.created[0]));
  check('add: the error that was shown is gone once it is sent', alertText() === '');
  layout('add');
}

async function addingRefused() {
  await show({ k: 'add-refused', vehicle: null, failCreate: 'Plate number already exists' });
  setValue(box('Plate number'), 'ABC 1234');
  await pick(box('Make'), 'Toyota');
  await pick(box('Model *'), 'Camry');
  const before = calls.created.length;
  submit();
  await waitFor(() => alertText());
  await sleep(60);
  check('add refused: the server\'s reason is shown on the page', alertText() === 'Plate number already exists', alertText());
  check('add refused: what was typed is still there and the page can be tried again', box('Plate number').value === 'ABC 1234' && box('Make').value === 'Toyota' && box('Model *').value === 'Camry' && !saveButtons()[0].disabled && calls.created.length === before);
}

async function addingNothingToSave() {
  await show({ k: 'add-clean', vehicle: null });
  const confirmsBefore = confirms.length;
  const closedBefore = calls.closed;
  click(cancelButton());
  await sleep(50);
  check('add: Cancel with nothing entered closes at once, without asking', calls.closed === closedBefore + 1 && confirms.length === confirmsBefore);
}

async function addingCancel() {
  await show({ k: 'add-cancel', vehicle: null });
  setValue(box('Plate number'), 'TYPED 1');
  const closedBefore = calls.closed;
  confirmAnswer = false;
  click(cancelButton());
  await sleep(50);
  check('add: Cancel after typing asks first, and "no" keeps the page open', confirms[confirms.length - 1] === 'Discard this new vehicle?' && calls.closed === closedBefore && box('Plate number').value === 'TYPED 1', confirms[confirms.length - 1]);
  confirmAnswer = true;
  click(cancelButton());
  await sleep(50);
  check('add: "yes" closes it', calls.closed === closedBefore + 1);
}

// ---------------------------------------------------------------- scene 2: editing a vehicle

async function editing(canCorrectOdometer, name) {
  await show({ k: `edit-${name}`, vehicle: VEHICLES[0], canCorrectOdometer });
  const page = $('.nq-vehicle-editor');
  const n = (what) => `edit (${name}): ${what}`;
  check(n('it is the same page with the edit wording and the vehicle'), text($('h2', page)).startsWith('Edit vehicle') && text($('h2', page)).includes('ABC 1234') && text($('.nq-ve-breadcrumb strong', page)) === 'ABC 1234', text($('h2', page)));
  check(n('the "Registered" badge and the Vehicle ID are shown'), !!$('.nq-ve-availability', page) && box('Vehicle ID')?.value === '1');
  check(n('the boxes hold the vehicle as it is recorded: Toyota, and "Hilux" typed under Other because the heavy list has no Hilux'),
    box('Plate number').value === 'ABC 1234' && box('Vehicle type').value === 'HV' && box('Make').value === 'Toyota' && box('Model *').value === OTHER && box('Type the model').value === 'Hilux' &&
    box('Model year').value === '2022' && box('Fleet / door number').value === '014' && box('Assigned driver').value === '7' && box('Current odometer').value === '85000.5');
  check(n('there is nothing to save yet'), saveButtons().every((b) => b.disabled && text(b) === 'Save all changes') && footerText() === 'All fields are up to date', footerText());
  check(n('the odometer box is open only for a super administrator'), box('Current odometer').disabled === !canCorrectOdometer);
  const drivers = optionTexts(box('Assigned driver'));
  check(n('the drivers offered are the free ones and the driver already assigned'), drivers.length === 3 && drivers.some((d) => d.startsWith('Sami Nasser')) && drivers.some((d) => d.startsWith('Omar Saleh')) && !drivers.some((d) => d.startsWith('Ali Hassan')) && !drivers.some((d) => d.includes('Another Company')), drivers.join(' | '));

  setValue(box('Type the model'), 'Land Cruiser');
  await waitFor(() => !saveButtons()[0].disabled);
  check(n('a change enables Save and the footer says so'), !saveButtons()[0].disabled && footerText() === 'Unsaved changes', footerText());
  const savedBefore = calls.saved.length;
  submit();
  await waitFor(() => text(saveButtons()[0]) === 'Saving…', 1500);
  check(n('while saving the button says so'), saveButtons().every((b) => b.disabled && text(b) === 'Saving…'));
  await waitFor(() => calls.saved.length === savedBefore + 1);
  check(n('only the changed field is sent'), JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ make_model: 'Toyota Land Cruiser' }), JSON.stringify(calls.saved[calls.saved.length - 1]));

  if (canCorrectOdometer) {
    await show({ k: 'edit-odometer', vehicle: VEHICLES[0], canCorrectOdometer });
    check(n('no reason box until the odometer is changed'), !$('textarea'));
    setValue(box('Current odometer'), '90000');
    await waitFor(() => $('textarea'));
    check(n('changing the odometer asks for a reason'), !!$('textarea') && $('textarea').required && /^Reason for odometer correction/.test(text($('textarea').closest('label'))));
    submitWithoutBrowserChecks();
    await waitFor(() => alertText());
    check(n('a correction without a reason is refused in words'), alertText() === 'Enter a non-negative odometer and a correction reason (at least 5 characters).', alertText());
    setValue($('textarea'), ' meter was replaced ');
    const before = calls.saved.length;
    submit();
    await waitFor(() => calls.saved.length === before + 1);
    check(n('the correction is sent with its reason, and nothing else'), JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ odometer_correction_km: 90000, odometer_correction_reason: 'meter was replaced' }), JSON.stringify(calls.saved[calls.saved.length - 1]));
  }

  await show({ k: `edit-class-${name}`, vehicle: VEHICLES[0], canCorrectOdometer });
  await pick(box('Vehicle type'), 'LV');
  check(n('switching the type keeps the name: it is still Toyota Hilux and nothing about it is pending'), box('Make').value === 'Toyota' && text($('.nq-ve-preview small')) === 'Toyota Hilux', text($('.nq-ve-preview small')));
  setValue(box('Assigned driver'), '');
  const before = calls.saved.length;
  submit();
  await waitFor(() => calls.saved.length === before + 1);
  check(n('a new class and no driver are sent as such'), JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ assigned_driver_id: null, vehicle_class: 'LV' }), JSON.stringify(calls.saved[calls.saved.length - 1]));

  const confirmsBefore = confirms.length;
  confirmAnswer = true;
  click(cancelButton());
  await sleep(50);
  check(n('Cancel with a change asks with the edit wording'), confirms.length === confirmsBefore + 1 && confirms[confirms.length - 1] === 'Discard unsaved vehicle changes?', confirms[confirms.length - 1]);
  layout(`edit ${name}`);
}

async function editingOlderName() {
  const older = { id: 3, company_id: 1, plate_number: 'OLD 111', make_model: 'toyota camry 2020 white', year: 1985, door_number: null, odometer_km: 1000, assigned_driver_id: null, vehicle_class: 'LV' };
  await show({ k: 'edit-older', vehicle: older });
  check('older name: a free-text name that is not a choice from the lists is shown as typed text under Other', box('Make').value === OTHER && box('Type the make').value === 'toyota camry 2020 white' && box('Type the model').value === '');
  check('older name: a year outside 1990-2040 is kept as one more choice and stays selected', box('Model year').value === '1985' && optionTexts(box('Model year')).includes('1985'));
  check('older name: opening it changes nothing, so there is nothing to save', saveButtons().every((b) => b.disabled) && footerText() === 'All fields are up to date', footerText());
  setValue(box('Fleet / door number'), '9');
  await waitFor(() => !saveButtons()[0].disabled);
  const before = calls.saved.length;
  submit();
  await waitFor(() => calls.saved.length === before + 1);
  check('older name: changing only the door sends only the door; the name and the year are not touched', JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ door_number: '9' }), JSON.stringify(calls.saved[calls.saved.length - 1]));
}

async function editingClassSwitch() {
  await show({ k: 'edit-switch', vehicle: VEHICLES[1] });
  check('class switch: Hyundai Staria is Hyundai and Staria from the light lists', box('Make').value === 'Hyundai' && box('Model *').value === 'Staria' && box('Vehicle type').value === 'LV');
  await pick(box('Vehicle type'), 'HV');
  check('class switch: heavy has Hyundai but not Staria, so Staria is kept as typed text under Other', box('Make').value === 'Hyundai' && box('Model *').value === OTHER && box('Type the model').value === 'Staria' && !saveButtons()[0].disabled);
  const before = calls.saved.length;
  submit();
  await waitFor(() => calls.saved.length === before + 1);
  check('class switch: only the type is sent; the name Hyundai Staria is not rewritten', JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ vehicle_class: 'HV' }), JSON.stringify(calls.saved[calls.saved.length - 1]));
  await show({ k: 'edit-switch-make', vehicle: VEHICLES[1] });
  await pick(box('Make'), 'Kia');
  check('class switch: choosing another make starts the model again', box('Make').value === 'Kia' && box('Model *').value === '' && !saveButtons()[0].disabled);
  submit();
  await waitFor(() => alertText());
  check('class switch: a make without a model is refused for an existing vehicle too', alertText() === 'Choose the model from the list, or choose Other and type it.', alertText());
}

async function editingRefused() {
  await show({ k: 'edit-refused', vehicle: VEHICLES[0], failSave: 'Plate number already exists' });
  setValue(box('Plate number'), 'DEF 5678');
  submit();
  await waitFor(() => alertText());
  check('edit refused: the server\'s reason is shown on the page and the typing stays', alertText() === 'Plate number already exists' && box('Plate number').value === 'DEF 5678');
}

// ---------------------------------------------------------------- scene 3: Arabic

async function arabic() {
  await show({ k: 'ar-add', vehicle: null, lang: 'ar' });
  const page = $('.nq-vehicle-editor');
  check('Arabic add: the page is right-to-left', page.getAttribute('dir') === 'rtl' && getComputedStyle(page).direction === 'rtl');
  check('Arabic add: the heading, the breadcrumb and the button are in Arabic', text($('h2', page)) === 'إضافة مركبة' && text($('.nq-ve-breadcrumb strong', page)) === 'مركبة جديدة' && saveButtons().every((b) => text(b) === 'إضافة المركبة'), text($('h2', page)));
  check('Arabic add: the footer is in Arabic', footerText() === 'لم يُدخل شيء بعد', footerText());
  check('Arabic add: type, make, model and year are in Arabic, with an Arabic "Other" and "not available"', box('نوع المركبة')?.value === 'LV' && optionTexts(box('الشركة المصنعة'))[0] === 'اختر الشركة المصنعة' &&
    optionTexts(box('الشركة المصنعة')).slice(-1)[0] === 'أخرى (غير موجودة في القائمة)' && optionTexts(box('سنة الموديل'))[0] === 'غير متوفرة / أخرى');
  setValue(box('رقم اللوحة'), 'Q');
  confirmAnswer = false;
  click(cancelButton());
  await sleep(50);
  check('Arabic add: the question before leaving is in Arabic', confirms[confirms.length - 1] === 'تجاهل هذه المركبة الجديدة؟', confirms[confirms.length - 1]);
  layout('Arabic add');
  await show({ k: 'ar-edit', vehicle: VEHICLES[0], lang: 'ar' });
  check('Arabic edit: the heading and the button are in Arabic', text($('h2')).startsWith('تعديل المركبة') && saveButtons().every((b) => text(b) === 'حفظ جميع التغييرات'), text($('h2')));
  layout('Arabic edit');
}

(async () => {
  await sleep(100);
  if (BREAK === 'wide') { const style = document.createElement('style'); style.textContent = '.nq-ve-fields input,.nq-ve-fields select{min-width:1400px !important}'; document.head.appendChild(style); }
  for (const [name, run] of [
    ['adding', adding], ['adding, refused', addingRefused], ['adding, nothing to save', addingNothingToSave], ['adding, cancel', addingCancel],
    ['editing as a manager', () => editing(false, 'manager')], ['editing as a super administrator', () => editing(true, 'super administrator')],
    ['editing, older name', editingOlderName], ['editing, class switch', editingClassSwitch], ['editing, refused', editingRefused], ['Arabic', arabic],
  ]) {
    try { await run(); } catch (error) { check(`the ${name} checks ran to the end`, false, error && error.stack ? error.stack : error); }
  }
  check('no script error was raised on the page', errors.length === 0, errors.join(' | '));
  $('#out').textContent = JSON.stringify({ control: CONTROL, broken: BREAK, width: window.innerWidth, height: window.innerHeight, results });
})();
