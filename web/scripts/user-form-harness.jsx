// Browser-side half of scripts/check-user-form.mjs (CI only, never part of the production bundle).
// It mounts the REAL UserEditPage, the ONE page that adds a user and sends the invitation (no user given) and edits a user, drives it the way
// an administrator does (typing, choosing, clicking Create/Save and Cancel) against stand-ins for the server calls, and writes every check as JSON
// into <pre id="out">.
// Opened with "#wide" or "#company" ONE thing is broken on purpose (a box far too wide / the wrong company handed to the page): the matching
// checks must then FAIL, which proves they can tell good from bad.
import { createRoot } from 'react-dom/client';
import '../src/vehicle-editor.css';
import UserEditPage from '../src/UserEditPage';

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

const COMPANIES = [{ id: 1, name: 'Al Riadah Transport' }, { id: 2, name: 'Second Company' }];
const USER = { id: 7, email: 'huda@example.com', full_name: 'Huda Saleh', role: 'fleet_manager', company_id: 1, is_active: true };
const OWNER = { id: 1, email: 'owner@example.com', full_name: 'Platform Owner', role: 'super_admin', company_id: null, is_active: true };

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
const root = createRoot(document.getElementById('root'));

// every call the page makes to its owner, and every confirm() it raises
const calls = { created: [], saved: [], closed: 0 };
const confirms = [];
let confirmAnswer = true;
window.confirm = (message) => { confirms.push(message); return confirmAnswer; };

async function show(props) {
  root.render(<div id="host" data-scene={props.k} style={{ padding: 8 }}><UserEditPage key={props.k} user={null} companyId={BREAK === 'company' ? 2 : 1} companies={COMPANIES}
    currentUserId={1} lang="en"
    onClose={() => { calls.closed += 1; }}
    onSave={async (changes) => { await sleep(120); if (props.failSave) throw new Error(props.failSave); calls.saved.push(changes); }}
    onCreate={async (user) => { await sleep(120); if (props.failCreate) throw new Error(props.failCreate); calls.created.push(user); }}
    {...props} /></div>);
  // React draws on its own schedule: wait until THIS scene is on the screen, not the one before it
  await waitFor(() => $(`#host[data-scene="${props.k}"] .nq-vehicle-editor`));
}
const click = (el) => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
function submit() { $('.nq-vehicle-editor form').requestSubmit(); }
// the browser's own checks (required, length, e-mail shape) are skipped to reach the page's own rule in words
function submitWithoutBrowserChecks() { const form = $('.nq-vehicle-editor form'); form.noValidate = true; form.requestSubmit(); form.noValidate = false; }

function layout(name) {
  const page = $('.nq-vehicle-editor');
  const pr = page.getBoundingClientRect();
  check(`layout (${name}): the page is inside the window`, pr.left >= -0.5 && pr.right <= window.innerWidth + 0.5, `${Math.round(pr.left)}..${Math.round(pr.right)} of ${window.innerWidth}`);
  check(`layout (${name}): no sideways scroll`, document.documentElement.scrollWidth <= window.innerWidth + 1, `${document.documentElement.scrollWidth} > ${window.innerWidth}`);
  const wide = $$('input,select,textarea,button', page).filter((el) => el.getBoundingClientRect().right > pr.right + 1);
  check(`layout (${name}): every box and button is inside the page`, wide.length === 0, wide.map((el) => el.name || el.className || el.tagName).join(', '));
}

// ---------------------------------------------------------------- scene 1: adding a user

async function adding() {
  await show({ k: 'add', user: null });
  const page = $('.nq-vehicle-editor');
  check('add: it is the user editor page with the add wording', text($('h2', page)) === 'Add a user' && text($('.nq-ve-kicker', page)).includes('NEW USER') && page.getAttribute('aria-label') === 'Add user', text($('h2', page)));
  check('add: the breadcrumb says "New user"', text($('.nq-ve-breadcrumb strong', page)) === 'New user');
  check('add: there is no active/pending badge, no User ID, no account status box and no two-step section (nothing exists yet)',
    !$('.nq-ve-availability', page) && !label('User ID') && !label('Account status') && !$('#nq-user-mfa') && !$('#nq-user-status'));
  check('add: the full name and the e-mail are empty and required, the e-mail box is an e-mail box with the server\'s length limit',
    box('Full name').value === '' && box('Full name').required && box('Full name').maxLength === 160 && box('Email').value === '' && box('Email').required && box('Email').type === 'email' && box('Email').maxLength === 255 && box('Email').autocomplete === 'off');
  const roles = optionTexts(box('Access role'));
  check('add: only the two roles the invitation form always offered can be chosen, company admin first', roles.length === 2 && roles[0] === 'Company Admin' && roles[1] === 'Fleet Manager' && box('Access role').value === 'company_admin', roles.join(' | '));
  check('add: the company is the one the top bar selected and it is the one sent', box('Assigned company').readOnly === true && box('Assigned company').value === 'Al Riadah Transport', box('Assigned company') && box('Assigned company').value);
  check('add: "Create user + Send invitation" is there but cannot be pressed while nothing is entered', saveButtons().length === 2 && saveButtons().every((b) => b.disabled && text(b) === 'Create user + Send invitation'), saveButtons().map((b) => text(b)).join('|'));
  check('add: the footer says nothing is entered yet', footerText() === 'Nothing entered yet', footerText());

  setValue(box('Full name'), ' N ');
  await waitFor(() => !saveButtons()[0].disabled);
  check('add: typing enables the button and the preview shows what is typed', !saveButtons()[0].disabled && text($('.nq-ve-preview strong')) === 'N', text($('.nq-ve-preview strong')));
  check('add: the footer says it is not saved yet', footerText() === 'Not saved yet', footerText());

  const refusal = async (expected, name) => {
    submitWithoutBrowserChecks();
    await waitFor(() => alertText() === expected, 800);
    check(`add: ${name}, and nothing is sent`, alertText() === expected && calls.created.length === 0, alertText());
  };
  await refusal('Full name must contain 2–160 characters.', 'a one-letter name is refused in words');
  setValue(box('Full name'), ' New Person ');
  setValue(box('Email'), 'nobody');
  await refusal('Enter a valid email address.', 'an e-mail without an @ and a dot is refused in words');

  setValue(box('Email'), ' New.Person@Example.com ');
  setValue(box('Access role'), 'fleet_manager');
  check('add: the choice is shown in the box', box('Access role').value === 'fleet_manager');
  submit();
  await waitFor(() => saveButtons()[0].disabled && text(saveButtons()[0]) === 'Creating…', 1500);
  check('add: while it is being created the button says so and cannot be pressed again', saveButtons().every((b) => b.disabled && text(b) === 'Creating…'), saveButtons().map((b) => text(b)).join('|'));
  submit();
  await waitFor(() => calls.created.length >= 1);
  await sleep(300);
  check('add: one press sends one request with the four fields, trimmed, for the selected company', calls.created.length === 1 && JSON.stringify(calls.created[0]) === JSON.stringify({
    email: 'New.Person@Example.com', full_name: 'New Person', role: 'fleet_manager', company_id: 1,
  }), JSON.stringify(calls.created[0]));
  check('add: the error that was shown is gone once it is sent', alertText() === '');
  layout('add');
}

async function addingWithoutACompany() {
  await show({ k: 'add-nocompany', user: null, companyId: null });
  setValue(box('Full name'), 'New Person');
  setValue(box('Email'), 'new.person@example.com');
  const before = calls.created.length;
  submit();
  await waitFor(() => alertText());
  check('add without a company selected: the page says so in words and nothing is sent', alertText() === 'Select a company in the top bar first.' && calls.created.length === before, alertText());
}

async function addingRefused() {
  await show({ k: 'add-refused', user: null, failCreate: 'Email already exists' });
  setValue(box('Full name'), 'New Person');
  setValue(box('Email'), 'huda@example.com');
  const before = calls.created.length;
  submit();
  await waitFor(() => alertText());
  await sleep(60);
  check('add refused: the server\'s reason is shown on the page', alertText() === 'Email already exists', alertText());
  check('add refused: what was typed is still there and the page can be tried again', box('Email').value === 'huda@example.com' && box('Full name').value === 'New Person' && !saveButtons()[0].disabled && calls.created.length === before);
}

async function addingNothingToSave() {
  await show({ k: 'add-clean', user: null });
  const confirmsBefore = confirms.length;
  const closedBefore = calls.closed;
  click(cancelButton());
  await sleep(50);
  check('add: Cancel with nothing entered closes at once, without asking', calls.closed === closedBefore + 1 && confirms.length === confirmsBefore);
}

async function addingCancel() {
  await show({ k: 'add-cancel', user: null });
  setValue(box('Full name'), 'TYPED ONE');
  const closedBefore = calls.closed;
  confirmAnswer = false;
  click(cancelButton());
  await sleep(50);
  check('add: Cancel after typing asks first, and "no" keeps the page open', confirms[confirms.length - 1] === 'Discard this new user?' && calls.closed === closedBefore && box('Full name').value === 'TYPED ONE', confirms[confirms.length - 1]);
  confirmAnswer = true;
  click(cancelButton());
  await sleep(50);
  check('add: "yes" closes it', calls.closed === closedBefore + 1);
}

// ---------------------------------------------------------------- scene 2: editing a user

async function editing() {
  await show({ k: 'edit', user: USER });
  const page = $('.nq-vehicle-editor');
  check('edit: it is the same page with the edit wording and the user', text($('h2', page)) === 'Edit user Huda Saleh' && text($('.nq-ve-breadcrumb strong', page)) === 'Huda Saleh' && page.getAttribute('aria-label') === 'Edit user and access', text($('h2', page)));
  check('edit: the badge, the User ID, the read-only e-mail and the status box are shown', text($('.nq-ve-availability', page)) === 'Active account' && box('User ID')?.value === '7' && box('Account email')?.readOnly === true && box('Account email').value === 'huda@example.com' && box('Account status')?.value === 'active');
  check('edit: the boxes hold the user as he is recorded', box('Full name').value === 'Huda Saleh' && box('Access role').value === 'fleet_manager' && box('Assigned company').value === '1');
  check('edit: there is no e-mail to type (it changes through the verified flow)', !label('Email') || label('Email') === label('Account email'));
  check('edit: there is nothing to save yet', saveButtons().every((b) => b.disabled && text(b) === 'Save all changes') && footerText() === 'All fields are up to date', footerText());
  const roles = optionTexts(box('Access role'));
  check('edit: all six roles can be given', roles.length === 6 && roles[0] === 'Super Admin' && roles.includes('Workshop Staff'), roles.join(' | '));
  const companies = optionTexts(box('Assigned company'));
  check('edit: every company can be chosen', companies.length === 3 && companies[1] === 'Al Riadah Transport' && companies[2] === 'Second Company', companies.join(' | '));

  setValue(box('Full name'), ' Huda S ');
  await waitFor(() => !saveButtons()[0].disabled);
  check('edit: a change enables Save and the footer says so', !saveButtons()[0].disabled && footerText() === 'Unsaved changes', footerText());
  let before = calls.saved.length;
  submit();
  await waitFor(() => text(saveButtons()[0]) === 'Saving…', 1500);
  check('edit: while saving the button says so', saveButtons().every((b) => b.disabled && text(b) === 'Saving…'));
  await waitFor(() => calls.saved.length === before + 1);
  check('edit: only the changed field is sent', JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ full_name: 'Huda S' }), JSON.stringify(calls.saved[calls.saved.length - 1]));

  await show({ k: 'edit-more', user: USER });
  setValue(box('Access role'), 'company_admin');
  setValue(box('Assigned company'), '2');
  setValue(box('Account status'), 'inactive');
  check('edit: the badge follows the status box', text($('.nq-ve-availability')) === 'Inactive / pending', text($('.nq-ve-availability')));
  before = calls.saved.length;
  submit();
  await waitFor(() => calls.saved.length === before + 1);
  check('edit: a new role, company and status are sent as such, and nothing else', JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ role: 'company_admin', company_id: 2, is_active: false }), JSON.stringify(calls.saved[calls.saved.length - 1]));

  await show({ k: 'edit-platform', user: USER });
  setValue(box('Access role'), 'super_admin');
  check('edit: a platform administrator has no company box to choose from', box('Assigned company').readOnly === true && /Platform-wide/.test(box('Assigned company').value), box('Assigned company').value);
  before = calls.saved.length;
  submit();
  await waitFor(() => calls.saved.length === before + 1);
  check('edit: a platform administrator is sent with no company', JSON.stringify(calls.saved[calls.saved.length - 1]) === JSON.stringify({ role: 'super_admin', company_id: null }), JSON.stringify(calls.saved[calls.saved.length - 1]));

  await show({ k: 'edit-refusal', user: USER });
  setValue(box('Assigned company'), '');
  submitWithoutBrowserChecks();
  await waitFor(() => alertText());
  check('edit: clearing the company is refused in words, and nothing is sent', alertText() === 'Select a valid company for this role.' && calls.saved.length === before + 1, alertText());
  setValue(box('Assigned company'), '1');
  setValue(box('Full name'), 'A');
  submitWithoutBrowserChecks();
  await waitFor(() => alertText().startsWith('Full name'));
  check('edit: a one-letter name is refused in words', alertText() === 'Full name must contain 2–160 characters.', alertText());

  const confirmsBefore = confirms.length;
  confirmAnswer = true;
  click(cancelButton());
  await sleep(50);
  check('edit: Cancel with a change asks with the edit wording', confirms.length === confirmsBefore + 1 && confirms[confirms.length - 1] === 'Discard unsaved user changes?', confirms[confirms.length - 1]);
  layout('edit');
}

async function editingYourself() {
  await show({ k: 'edit-self', user: OWNER });
  check('edit yourself: your role and status cannot be changed, and there is no company', box('Access role').disabled && box('Account status').disabled && /Platform-wide/.test(box('Assigned company').value));
  check('edit yourself: a hint says why', /cannot be changed/.test(text(label('Access role'))), text(label('Access role')));
}

async function editingRefused() {
  await show({ k: 'edit-refused', user: USER, failSave: 'Cannot remove your own admin access' });
  setValue(box('Full name'), 'Huda Saleh Jr');
  submit();
  await waitFor(() => alertText());
  check('edit refused: the server\'s reason is shown on the page and the typing stays', alertText() === 'Cannot remove your own admin access' && box('Full name').value === 'Huda Saleh Jr');
}

// ---------------------------------------------------------------- scene 3: Arabic

async function arabic() {
  await show({ k: 'ar-add', user: null, lang: 'ar' });
  const page = $('.nq-vehicle-editor');
  check('Arabic add: the page is right-to-left', page.getAttribute('dir') === 'rtl' && getComputedStyle(page).direction === 'rtl');
  check('Arabic add: the heading, the breadcrumb and the button are in Arabic', text($('h2', page)) === 'إضافة مستخدم' && text($('.nq-ve-breadcrumb strong', page)) === 'مستخدم جديد' && saveButtons().every((b) => text(b) === 'إنشاء مستخدم وإرسال الدعوة'), text($('h2', page)));
  check('Arabic add: the footer is in Arabic', footerText() === 'لم يُدخل شيء بعد', footerText());
  check('Arabic add: the roles are in Arabic', optionTexts(box('الدور والصلاحية')).join(' | ') === 'مدير الشركة | مدير الأسطول', optionTexts(box('الدور والصلاحية')).join(' | '));
  setValue(box('الاسم الكامل'), 'Q');
  submitWithoutBrowserChecks();
  await waitFor(() => alertText());
  check('Arabic add: a refusal is in Arabic', alertText() === 'يجب أن يتكون الاسم الكامل من 2 إلى 160 حرفاً.', alertText());
  confirmAnswer = false;
  click(cancelButton());
  await sleep(50);
  check('Arabic add: the question before leaving is in Arabic', confirms[confirms.length - 1] === 'تجاهل هذا المستخدم الجديد؟', confirms[confirms.length - 1]);
  layout('Arabic add');
  await show({ k: 'ar-edit', user: USER, lang: 'ar' });
  check('Arabic edit: the heading and the button are in Arabic', text($('h2')).startsWith('تعديل المستخدم') && saveButtons().every((b) => text(b) === 'حفظ جميع التغييرات'), text($('h2')));
  layout('Arabic edit');
}

(async () => {
  await sleep(100);
  if (BREAK === 'wide') { const style = document.createElement('style'); style.textContent = '.nq-ve-fields input{min-width:1400px !important}'; document.head.appendChild(style); }
  for (const [name, run] of [
    ['adding', adding], ['adding without a company', addingWithoutACompany], ['adding, refused', addingRefused],
    ['adding, nothing to save', addingNothingToSave], ['adding, cancel', addingCancel],
    ['editing', editing], ['editing yourself', editingYourself], ['editing, refused', editingRefused], ['Arabic', arabic],
  ]) {
    try { await run(); } catch (error) { check(`the ${name} checks ran to the end`, false, error && error.stack ? error.stack : error); }
  }
  check('no script error was raised on the page', errors.length === 0, errors.join(' | '));
  $('#out').textContent = JSON.stringify({ control: CONTROL, broken: BREAK, width: window.innerWidth, height: window.innerHeight, results });
})();
