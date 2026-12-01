// Browser-side half of scripts/check-billing.mjs (CI only, never part of the production bundle).
// It mounts the REAL Subscription pages (Billing for a manager and for the super administrator, and the banner) against a small in-memory
// fake of the server, drives them the way a person does (clicking, typing, confirming), and writes every check as JSON into <pre id="out">.
// Opened with "#paid" or "#layout" ONE thing is broken on purpose (the server does not record a payment / a line of text is far too wide):
// the matching checks must then FAIL, which proves they can tell good from bad.
import { createRoot } from 'react-dom/client';
import Billing from '../src/Billing';
import BillingBanner from '../src/BillingBanner';

const BREAK = window.location.hash.slice(1); // '' = the real behaviour
const CONTROL = BREAK !== '' && BREAK !== 'shots';
const PAUSE = BREAK === 'shots'; // "#shots": the runner takes a picture at every stage (NQ_SCREENSHOT_DIR); nothing is broken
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
if (BREAK === 'layout') {
  const style = document.createElement('style');
  style.textContent = '.nq-bill-hint{max-width:none;width:2600px;white-space:nowrap}';
  document.head.appendChild(style);
}

// ---------------------------------------------------------------- the fake server

const LOCKED_EN = "The subscription of this company has ended, so changes are paused. Viewing still works and the drivers' apps keep recording. Open Billing to renew.";
const two = (n) => (Math.round(n * 100) / 100).toFixed(2);
const state = {
  config: { enabled: true, enabled_since: '2026-11-01T00:00:00+00:00', currency: 'SAR', trial_days: 30, price: 20, dq: 5, dy: 15, tax: 15, grace: 7, lead: 7 },
  companies: {
    1: { name: 'Gulf Logistics', status: 'trialing', trial: '2026-12-04T09:00:00+00:00', paid_until: '2026-12-04T09:00:00+00:00', grace: null, days_left: 3, period: 'monthly', cancel: false, vehicles: 10, own_price: null, note: '' },
    2: { name: 'Desert Haulage', status: 'locked', trial: '2026-10-01T09:00:00+00:00', paid_until: '2026-10-31T09:00:00+00:00', grace: '2026-11-07T09:00:00+00:00', days_left: null, period: 'monthly', cancel: false, vehicles: 4, own_price: null, note: 'Pays by cheque' },
    3: { name: 'Palm Transport', status: 'exempt', trial: '2026-12-01T09:00:00+00:00', paid_until: null, grace: null, days_left: null, period: 'monthly', cancel: false, vehicles: 2, own_price: null, note: '' },
  },
  invoices: [],
};
const requests = [];
const lastRequest = (method, pattern) => [...requests].reverse().find((r) => r.method === method && pattern.test(r.path));
const countRequests = (method, pattern) => requests.filter((r) => r.method === method && pattern.test(r.path)).length;
const invoice = (patch) => ({
  id: 1, company_id: 1, number: 'NQ-2026-000001', status: 'open', period_start: '2026-12-31T21:00:00+00:00', period_end: '2027-01-31T21:00:00+00:00',
  billing_period: 'monthly', vehicles: 10, unit_price: '20.00', months: 1, discount_pct: '0.00', subtotal: '200.00', tax_pct: '15.00', tax: '30.00',
  total: '230.00', currency: 'SAR', issued_at: '2026-12-25T09:00:00+00:00', due_at: '2026-12-31T21:00:00+00:00', paid_at: null, paid_method: null,
  paid_reference: null, void_reason: null, overdue: false, ...patch,
});
const quoteOf = (company, period) => {
  const months = { monthly: 1, quarterly: 3, yearly: 12 }[period];
  const discount = { monthly: 0, quarterly: state.config.dq, yearly: state.config.dy }[period];
  const unit = company.own_price == null ? state.config.price : company.own_price;
  const subtotal = Math.round(unit * company.vehicles * months * (100 - discount)) / 100;
  const tax = Math.round(subtotal * state.config.tax) / 100;
  return { billing_period: period, months, vehicles: company.vehicles, unit_price: two(unit), discount_pct: two(discount), subtotal: two(subtotal), tax_pct: two(state.config.tax), tax: two(tax), total: two(subtotal + tax), currency: state.config.currency };
};
function viewOf(id) {
  const company = state.companies[id];
  if (!state.config.enabled) return { enabled: false, status: 'disabled', locked: false, currency: state.config.currency };
  const open = state.invoices.find((i) => i.company_id === id && i.status === 'open') || null;
  const unit = company.own_price == null ? state.config.price : company.own_price;
  return {
    enabled: true, status: company.status, locked: company.status === 'locked' || company.status === 'canceled', trial_ends_at: company.trial, paid_until: company.paid_until,
    grace_ends_at: company.grace, days_left: company.days_left, billing_period: company.period, cancel_at_period_end: company.cancel, exempt: company.status === 'exempt',
    vehicles: company.vehicles, currency: state.config.currency, unit_price: two(unit), has_own_price: company.own_price != null, tax_pct: two(state.config.tax),
    grace_days: state.config.grace, quotes: Object.fromEntries(['monthly', 'quarterly', 'yearly'].map((p) => [p, quoteOf(company, p)])), open_invoice: open,
  };
}
const configJson = () => ({
  enabled: state.config.enabled, enabled_since: state.config.enabled_since, currency: state.config.currency, trial_days: state.config.trial_days,
  price_per_vehicle_month: two(state.config.price), discount_quarterly_pct: two(state.config.dq), discount_yearly_pct: two(state.config.dy),
  tax_pct: two(state.config.tax), grace_days: state.config.grace, invoice_lead_days: state.config.lead,
});
function rowOf(id) {
  const company = state.companies[id];
  const view = viewOf(id);
  if (!view.enabled) return { company_id: id, name: company.name, status: 'disabled', locked: false, vehicles: company.vehicles };
  return {
    company_id: id, name: company.name, status: view.status, locked: view.locked, trial_ends_at: view.trial_ends_at, paid_until: view.paid_until, grace_ends_at: view.grace_ends_at,
    days_left: view.days_left, billing_period: view.billing_period, cancel_at_period_end: view.cancel_at_period_end, exempt: view.exempt, vehicles: view.vehicles,
    unit_price: view.unit_price, has_own_price: view.has_own_price, note: company.note, open_invoice: view.open_invoice,
  };
}
const idOf = (url, body, role) => (role === 'super_admin' ? Number(url.searchParams.get('company_id') || (body && body.company_id)) : 1);
let role = 'company_admin';
async function fakeRequest(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const body = options.body ? JSON.parse(options.body) : null;
  requests.push({ method, path, body });
  const url = new URL(path, 'http://fake.invalid');
  const p = url.pathname;
  // a slow answer for one company: proves that an old answer never replaces the page of the company chosen afterwards
  await sleep(method === 'GET' && p === '/api/v1/billing/status' && window.__slowCompany && Number(url.searchParams.get('company_id')) === window.__slowCompany ? 250 : 5);
  if (window.__refuse && method !== 'GET') throw new Error(window.__refuse);
  if (method === 'GET' && p === '/api/v1/billing/status') return viewOf(idOf(url, null, role));
  if (method === 'GET' && p === '/api/v1/billing/invoices') {
    if (role === 'representative') throw new Error('Not allowed');
    return state.invoices.filter((i) => i.company_id === idOf(url, null, role));
  }
  if (method === 'PUT' && p === '/api/v1/billing/plan') {
    state.companies[idOf(url, body, role)].period = body.billing_period;
    return viewOf(idOf(url, body, role));
  }
  if (method === 'POST' && p === '/api/v1/billing/cancel') { state.companies[idOf(url, body, role)].cancel = true; return viewOf(idOf(url, body, role)); }
  if (method === 'POST' && p === '/api/v1/billing/resume') { state.companies[idOf(url, body, role)].cancel = false; return viewOf(idOf(url, body, role)); }
  if (method === 'GET' && p === '/api/v1/billing/config') return configJson();
  if (method === 'PUT' && p === '/api/v1/billing/config') {
    const c = state.config;
    const map = { enabled: 'enabled', currency: 'currency', trial_days: 'trial_days', price_per_vehicle_month: 'price', discount_quarterly_pct: 'dq', discount_yearly_pct: 'dy', tax_pct: 'tax', grace_days: 'grace', invoice_lead_days: 'lead' };
    for (const [key, value] of Object.entries(body)) {
      if (!map[key]) throw new Error('That setting does not exist.');
      c[map[key]] = ['enabled', 'currency'].includes(key) ? value : Number(value);
    }
    return configJson();
  }
  if (method === 'GET' && p === '/api/v1/billing/companies') return { enabled: state.config.enabled, currency: state.config.currency, companies: [1, 2, 3].map(rowOf) };
  let m = /^\/api\/v1\/billing\/companies\/(\d+)$/.exec(p);
  if (m && method === 'PUT') {
    const company = state.companies[Number(m[1])];
    if ('exempt' in body) company.status = body.exempt ? 'exempt' : 'trialing';
    if (body.clear_price) company.own_price = null;
    if ('price_per_vehicle_month' in body) company.own_price = Number(body.price_per_vehicle_month);
    if ('trial_extend_days' in body) company.days_left += body.trial_extend_days;
    if (body.restart) { company.status = 'past_due'; company.days_left = 7; }
    if ('note' in body) company.note = body.note;
    return viewOf(Number(m[1]));
  }
  m = /^\/api\/v1\/billing\/invoices\/(\d+)\/mark-paid$/.exec(p);
  if (m && method === 'POST') {
    const found = state.invoices.find((i) => i.id === Number(m[1]));
    if (!found) throw new Error('Invoice not found');
    if (found.status !== 'open') throw new Error('This invoice is already paid.');
    if (BREAK !== 'paid') Object.assign(found, { status: 'paid', paid_at: '2026-12-01T10:00:00+00:00', paid_method: body.method, paid_reference: body.reference || null, overdue: false });
    return viewOf(found.company_id);
  }
  m = /^\/api\/v1\/billing\/invoices\/(\d+)\/void$/.exec(p);
  if (m && method === 'POST') {
    const found = state.invoices.find((i) => i.id === Number(m[1]));
    if (!found || found.status !== 'open') throw new Error('Only an invoice that is still open can be cancelled.');
    Object.assign(found, { status: 'void', void_reason: body.reason, overdue: false });
    return viewOf(found.company_id);
  }
  throw new Error(`unexpected request ${method} ${path}`);
}

// ---------------------------------------------------------------- driving the page

function setValue(el, value) {
  const proto = el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }));
}
const button = (label, root = document) => {
  if (!root) throw new Error(`the page has no place for the button "${label}"`);
  return $$('button', root).find((b) => text(b) === label);
};
const plan = (period) => $(`.nq-bill-plan[data-period="${period}"]`);
const inputOf = (labelStart, root = document) => { const label = $$('label', root).find((l) => text(l).startsWith(labelStart)); return label && $('input:not([type=checkbox]),select,textarea', label); };
const rowFor = (number) => $(`tr[data-invoice="${number}"]`);
// the note of the page of one company, or (scope 'settings') the note under the settings of the super administrator
const noteText = (scope = 'company') => text($(scope === 'settings' ? '.nq-bill[aria-label="Subscription settings"] [data-testid="note"]' : '.nq-bill[data-status] [data-testid="note"]'));
// the facts as "name value | name value" (the name and the value are separate elements without a space between them)
const factsText = () => $$('.nq-bill-facts div').map((d) => `${text($('dt', d))} ${text($('dd', d))}`).join(' | ');
const root = createRoot(document.getElementById('root'));
let confirmAnswer = true;
const confirms = [];
window.confirm = (message) => { confirms.push(String(message)); return confirmAnswer; };
let openedBilling = 0;
async function render(props) {
  role = props.role;
  const page = props.banner
    ? <BillingBanner request={fakeRequest} lang={props.lang} refreshKey={props.refreshKey || 0} onOpen={() => { openedBilling += 1; }} />
    : <Billing request={fakeRequest} lang={props.lang} role={props.role} />;
  root.render(<div id="host" dir={props.lang === 'ar' ? 'rtl' : 'ltr'} style={{ padding: 8 }}><div key={props.k} data-k={props.k}>{page}</div></div>);
  await waitFor(() => $(`[data-k="${props.k}"]`), 2000); // the new page is on the screen (an old one is never read by mistake)
}
async function stage(name) {
  window.__stage = name;
  if (PAUSE) await waitFor(() => window.__resume === name, 60000);
}
function layout(label, selector = '.nq-bill') {
  const panels = $$(selector);
  const bad = [];
  const loose = [];
  for (const panel of panels) {
    const pr = panel.getBoundingClientRect();
    const inside = (r) => r.left >= pr.left - 1 && r.right <= pr.right + 1;
    if (!(pr.left >= -0.5 && pr.right <= window.innerWidth + 0.5)) bad.push(`panel ${Math.round(pr.left)}..${Math.round(pr.right)}`);
    for (const el of $$('h3,h4,p,label,small,span,button,li,dt,dd,.nq-bill-note', panel)) {
      if (el.closest('.table-wrap') || !el.textContent.trim()) continue;
      const range = document.createRange(); range.selectNodeContents(el);
      const r = range.getBoundingClientRect();
      if (r.width > 0 && !inside(r)) bad.push(`${el.tagName.toLowerCase()} "${text(el).slice(0, 30)}" ${Math.round(r.left)}..${Math.round(r.right)}`);
    }
    for (const el of $$('input,select,textarea,button', panel)) {
      if (!el.closest('.table-wrap') && el.getBoundingClientRect().width > 0 && !inside(el.getBoundingClientRect())) loose.push(el.name || text(el) || el.tagName);
    }
  }
  check(`layout (${label}): the page has no sideways scroll`, document.documentElement.scrollWidth <= window.innerWidth + 1, `${document.documentElement.scrollWidth} > ${window.innerWidth}`);
  check(`layout (${label}): nothing sticks out of its panel`, bad.length === 0, bad.slice(0, 3).join(' | '));
  check(`layout (${label}): every field and button is inside its panel`, loose.length === 0, loose.slice(0, 3).join(', '));
}

// ---------------------------------------------------------------- scenes

async function managerScenes() {
  // billing switched off: nothing to pay, said plainly
  state.config.enabled = false;
  await render({ k: 'off', lang: 'en', role: 'company_admin' });
  await waitFor(() => $('[data-testid="off"]'));
  check('off: the page says subscriptions are not switched on yet', text($('[data-testid="off"]')).includes('not switched on yet'), text($('#host')));
  check('off: no plans, no invoices and no buttons', !$('.nq-bill-plan') && !$('tr[data-invoice]') && $$('button').length === 0);
  state.config.enabled = true;

  // a company in its free trial
  await render({ k: 'trial', lang: 'en', role: 'company_admin' });
  await waitFor(() => $('[data-testid="status"]'));
  const facts = factsText();
  check('trial: the status says free trial', text($('[data-testid="status"]')) === 'Free trial', text($('[data-testid="status"]')));
  check('trial: the facts show the end of the trial with the days left, the vehicles, the price and the plan',
    facts.includes('Free trial ends 2026-12-04 · 3 days') && facts.includes('Vehicles 10') && facts.includes('Price per vehicle per month 20.00 SAR') && facts.includes('Plan Monthly'), facts);
  check('trial: three plans are on offer', $$('.nq-bill-plan').length === 3);
  check('trial: monthly costs 230.00 SAR with tax, quarterly 655.50 SAR, yearly 2,346.00 SAR',
    text($('.nq-bill-total', plan('monthly'))) === '230.00 SAR' && text($('.nq-bill-total', plan('quarterly'))) === '655.50 SAR' && text($('.nq-bill-total', plan('yearly'))) === '2,346.00 SAR',
    $$('.nq-bill-total').map(text).join(' | '));
  check('trial: the longer plans show what they save, monthly shows none',
    text($('.nq-bill-save', plan('quarterly'))) === 'Save 5% (30.00 SAR)' && text($('.nq-bill-save', plan('yearly'))) === 'Save 15% (360.00 SAR)' && !$('.nq-bill-save', plan('monthly')));
  check('trial: the current plan is marked and the other two can be chosen', text($('.nq-bill-current', plan('monthly'))) === 'Your plan' && !!button('Choose', plan('quarterly')) && !!button('Choose', plan('yearly')) && !button('Choose', plan('monthly')));
  check('trial: no invoices yet, said in words', text($('[data-testid="no-invoices"]')).startsWith('No invoices yet'));
  check('trial: a payment request is not a tax invoice, said in words', text($('.nq-bill')).includes('not tax invoices'));
  layout('trial');
  await stage('1-trial');

  // choosing a plan
  button('Choose', plan('quarterly')).click();
  await waitFor(() => $('.nq-bill-current', plan('quarterly')));
  const planCall = lastRequest('PUT', /\/billing\/plan/);
  check('plan: one request, with the period and without a company number (the server knows the manager\'s company)', countRequests('PUT', /\/billing\/plan/) === 1 && planCall && JSON.stringify(planCall.body) === '{"billing_period":"quarterly"}', JSON.stringify(planCall && planCall.body));
  check('plan: the chosen plan is marked and the note says so', text($('.nq-bill-current', plan('quarterly'))) === 'Your plan' && noteText() === 'Plan chosen.' && !$('.nq-bill-current', plan('monthly')));

  // ending the subscription asks first
  confirmAnswer = false;
  button('End the subscription at the end of the period').click();
  await sleep(60);
  check('cancel: asking first, and "No" sends nothing', confirms.length === 1 && countRequests('POST', /\/billing\/cancel/) === 0 && confirms[0].includes('End the subscription'), confirms.join(' | '));
  confirmAnswer = true;
  button('End the subscription at the end of the period').click();
  await waitFor(() => button('Continue the subscription'));
  check('cancel: "Yes" sends one request and the button turns into "Continue the subscription"', countRequests('POST', /\/billing\/cancel/) === 1 && !!button('Continue the subscription') && !button('End the subscription at the end of the period'));
  button('Continue the subscription').click();
  await waitFor(() => button('End the subscription at the end of the period'));
  check('resume: one request and the button is back', countRequests('POST', /\/billing\/resume/) === 1 && !!button('End the subscription at the end of the period'));

  // the server refuses: shown in words, and nothing changes on the page
  window.__refuse = 'Billing is not switched on.';
  button('Choose', plan('yearly')).click();
  await waitFor(() => $('[role="alert"]'));
  check('refusal: the server\'s sentence is shown as an alert and the plan stays as it was', text($('[role="alert"]')) === 'Billing is not switched on.' && !!$('.nq-bill-current', plan('quarterly')) && !$('.nq-bill-current', plan('yearly')), text($('[role="alert"]')));
  window.__refuse = '';

  // a company with invoices: paid, open for the next period, cancelled
  state.companies[1] = { ...state.companies[1], status: 'active', paid_until: '2027-01-31T21:00:00+00:00', days_left: 56, period: 'monthly' };
  state.invoices = [
    invoice({ id: 2, number: 'NQ-2026-000002' }),
    invoice({ id: 1, number: 'NQ-2026-000001', status: 'paid', period_start: '2026-11-30T21:00:00+00:00', period_end: '2026-12-31T21:00:00+00:00', paid_at: '2026-12-01T09:00:00+00:00', paid_method: 'bank_transfer', paid_reference: 'TR-1001', due_at: '2026-11-30T21:00:00+00:00' }),
    invoice({ id: 3, number: 'NQ-2026-000000', status: 'void', void_reason: 'billing period changed', total: '100.00', due_at: '2026-10-01T09:00:00+00:00' }),
  ];
  await render({ k: 'invoices', lang: 'en', role: 'company_admin' });
  await waitFor(() => rowFor('NQ-2026-000002'));
  check('invoices: three rows, newest first as the server sent them', $$('tr[data-invoice]').map((tr) => tr.dataset.invoice).join(',') === 'NQ-2026-000002,NQ-2026-000001,NQ-2026-000000');
  check('invoices: the open one waits for payment, the paid one shows the day, the method and the reference, the cancelled one its reason',
    text(rowFor('NQ-2026-000002')).includes('Waiting for payment') && text(rowFor('NQ-2026-000001')).includes('Paid') && text(rowFor('NQ-2026-000001')).includes('2026-12-01') &&
    text(rowFor('NQ-2026-000001')).includes('Bank transfer · TR-1001') && text(rowFor('NQ-2026-000000')).includes('Cancelled') && text(rowFor('NQ-2026-000000')).includes('billing period changed'));
  check('invoices: amounts show the total and the tax', text(rowFor('NQ-2026-000002')).includes('230.00 SAR') && text(rowFor('NQ-2026-000002')).includes('tax 30.00 SAR'));
  check('invoices: the status says active and paid until, a manager has no payment buttons',
    text($('[data-testid="status"]')) === 'Active' && factsText().includes('Paid until 2027-02-01 · 56 days') && !button('Record payment') && !button('Cancel invoice') && !$$('th').some((th) => text(th) === 'Action'));
  layout('invoices');
  await stage('2-invoices');

  // the other manager roles
  await render({ k: 'fleet', lang: 'en', role: 'fleet_manager' });
  await waitFor(() => rowFor('NQ-2026-000002'));
  check('fleet manager: sees the invoices but cannot choose or end anything, and is told who can',
    !!$('tr[data-invoice]') && $$('button').length === 0 && text($('.nq-bill')).includes('Only the company administrator can change the plan.'), $$('button').map(text).join(', '));
  const invoiceGets = countRequests('GET', /\/billing\/invoices/);
  await render({ k: 'rep', lang: 'en', role: 'representative' });
  await waitFor(() => $('[data-testid="open-invoice"]'));
  check('representative: no invoice list is asked for, only the open invoice is mentioned', countRequests('GET', /\/billing\/invoices/) === invoiceGets && !$('tr[data-invoice]') && text($('[data-testid="open-invoice"]')) === 'Open invoice: NQ-2026-000002, 230.00 SAR, due 2027-01-01.', text($('[data-testid="open-invoice"]')));

  // paused for non-payment
  state.companies[1] = { ...state.companies[1], status: 'locked', paid_until: '2026-10-31T21:00:00+00:00', days_left: null, grace: '2026-11-07T21:00:00+00:00' };
  state.invoices = [invoice({ id: 5, number: 'NQ-2026-000005', overdue: true, due_at: '2026-10-31T21:00:00+00:00' })];
  await render({ k: 'locked', lang: 'en', role: 'company_admin' });
  await waitFor(() => rowFor('NQ-2026-000005'));
  check('paused: the status says paused until payment and the page is marked locked', text($('[data-testid="status"]')) === 'Paused until payment' && $('.nq-bill').dataset.locked === 'yes');
  check('paused: the facts say when it ended and the invoice is overdue', factsText().includes('Ended on 2026-11-01') && text(rowFor('NQ-2026-000005')).includes('Overdue'));
  await stage('3-paused');

  // free of charge
  state.companies[1] = { ...state.companies[1], status: 'exempt' };
  await render({ k: 'exempt', lang: 'en', role: 'company_admin' });
  await waitFor(() => $('[data-testid="exempt"]'));
  check('free of charge: said in words, no plans and no invoices', text($('[data-testid="status"]')) === 'Free of charge' && !$('.nq-bill-plan') && !$('tr[data-invoice]'));
}

async function arabic() {
  state.companies[1] = { ...state.companies[1], status: 'trialing', trial: '2026-12-04T09:00:00+00:00', days_left: 2, period: 'monthly', cancel: false, grace: null };
  state.invoices = [];
  await render({ k: 'ar', lang: 'ar', role: 'company_admin' });
  await waitFor(() => $('[data-testid="status"]'));
  const panel = $('.nq-bill');
  check('Arabic: the page is right-to-left', getComputedStyle($('#host')).direction === 'rtl');
  check('Arabic: heading, status and plans are in Arabic', text($('h3', panel)) === 'الاشتراك' && text($('[data-testid="status"]')) === 'فترة تجريبية' && text($('strong', plan('quarterly'))) === 'كل ٣ أشهر' && text($('strong', plan('yearly'))) === 'سنوي',
    `${text($('h3', panel))} | ${text($('[data-testid="status"]'))}`);
  check('Arabic: the facts are in Arabic with the days counted properly', factsText().includes('تنتهي التجربة 2026-12-04 · يومان') && factsText().includes('المركبات 10'), factsText());
  check('Arabic: the saving and the buttons are in Arabic', text($('.nq-bill-save', plan('yearly'))).startsWith('وفّر 15%') && !!button('اختيار', plan('yearly')) && text($('.nq-bill-current', plan('monthly'))) === 'خطتك الحالية');
  check('Arabic: amounts and dates stay left-to-right', $('.nq-bill-total', plan('monthly')).getAttribute('dir') === 'ltr');
  window.__refuse = LOCKED_EN;
  button('اختيار', plan('yearly')).click();
  await waitFor(() => $('[role="alert"]'));
  check('Arabic: the server\'s English "paused" refusal is shown in Arabic', text($('[role="alert"]')).includes('انتهى اشتراك هذه الشركة'), text($('[role="alert"]')));
  window.__refuse = '';
  layout('Arabic');
  await stage('4-arabic');
}

async function bannerScenes() {
  const cases = [
    ['off', () => { state.config.enabled = false; }, null],
    ['exempt', () => { state.config.enabled = true; state.companies[1] = { ...state.companies[1], status: 'exempt' }; }, null],
    ['long trial', () => { state.companies[1] = { ...state.companies[1], status: 'trialing', days_left: 20 }; }, null],
    ['trial ending', () => { state.companies[1] = { ...state.companies[1], status: 'trialing', days_left: 3, trial: '2026-12-04T09:00:00+00:00' }; }, ['info', 'free trial ends in 3 days (2026-12-04)']],
    ['overdue', () => { state.companies[1] = { ...state.companies[1], status: 'past_due', days_left: 4 }; state.invoices = [invoice({ id: 7, number: 'NQ-2026-000007', overdue: true })]; }, ['warn', 'overdue (invoice NQ-2026-000007)']],
    ['paused', () => { state.companies[1] = { ...state.companies[1], status: 'locked', days_left: null }; }, ['bad', 'changes are paused']],
  ];
  for (const [name, setup, expected] of cases) {
    setup();
    openedBilling = 0;
    await render({ k: `banner-${name}`, lang: 'en', role: 'company_admin', banner: true });
    await sleep(120);
    const shown = $('[data-testid="billing-banner"]');
    if (!expected) { check(`banner (${name}): nothing is shown`, !shown && text($('#host')) === '', text($('#host'))); continue; }
    check(`banner (${name}): shown as ${expected[0]} with the right words`, !!shown && shown.classList.contains(`nq-bill-banner-${expected[0]}`) && text(shown).includes(expected[1]), text(shown));
  }
  const shown = $('[data-testid="billing-banner"]');
  check('banner: a paused company gets an alert, a late payment only a status', shown.getAttribute('role') === 'alert');
  button('Open subscription', shown).click();
  check('banner: the button opens the Subscription page', openedBilling === 1);
  layout('banner', '.nq-bill-banner');
  await stage('5-banner');
  // asking again when told to
  const before = countRequests('GET', /\/billing\/status/);
  await render({ k: 'banner-paused', lang: 'ar', role: 'company_admin', banner: true, refreshKey: 1 });
  await waitFor(() => countRequests('GET', /\/billing\/status/) > before);
  await sleep(60);
  check('banner: shown in Arabic when the person uses Arabic', text($('[data-testid="billing-banner"]')).includes('انتهى الاشتراك') && text($('[data-testid="billing-banner"]')).includes('فتح الاشتراك'), text($('[data-testid="billing-banner"]')));
  // a role that cannot read the status shows nothing and no error
  const failing = async (path, options) => { if (path.includes('/billing/status')) throw new Error('Forbidden'); return fakeRequest(path, options); };
  root.render(<div id="host"><BillingBanner request={failing} lang="en" refreshKey={0} onOpen={() => {}} /></div>);
  await sleep(100);
  check('banner: when the status cannot be read nothing is shown', !$('[data-testid="billing-banner"]') && text($('#host')) === '');
}

async function adminScenes() {
  state.config = { enabled: true, enabled_since: '2026-11-01T00:00:00+00:00', currency: 'SAR', trial_days: 30, price: 20, dq: 5, dy: 15, tax: 15, grace: 7, lead: 7 };
  state.companies[1] = { ...state.companies[1], status: 'active', paid_until: '2027-01-31T21:00:00+00:00', days_left: 56, period: 'monthly' };
  state.invoices = [
    invoice({ id: 2, number: 'NQ-2026-000002' }),
    invoice({ id: 9, company_id: 2, number: 'NQ-2026-000009', vehicles: 4, subtotal: '80.00', tax: '12.00', total: '92.00', overdue: true, due_at: '2026-10-31T21:00:00+00:00' }),
  ];
  requests.length = 0;
  await render({ k: 'admin', lang: 'en', role: 'super_admin' });
  await waitFor(() => $('.nq-bill-settings') && $$('tr[data-company]').length === 3);
  const settings = $('.nq-bill-settings');
  check('admin: the switch, the settings and the three companies are shown', text($('[data-testid="switch-state"]')) === 'On' && $('input[type=checkbox]', settings).checked && inputOf('Price of one vehicle').value === '20.00' &&
    inputOf('Free trial days').value === '30' && inputOf('Currency').value === 'SAR' && inputOf('Discount for paying 3 months').value === '5.00' && inputOf('Discount for paying a year').value === '15.00' &&
    inputOf('Tax added').value === '15.00' && inputOf('Grace days').value === '7' && inputOf('Issue the invoice').value === '7', $$('input', settings).map((i) => i.value).join(','));
  check('admin: an example in amounts is shown under the settings', text($('[data-testid="example"]')) === 'Example for a company with 10 vehicles (before tax): Monthly 200.00 SAR · Every 3 months 570.00 SAR · Yearly 2,040.00 SAR', text($('[data-testid="example"]')));
  check('admin: nothing to save yet', button('Save settings').disabled && button('Undo changes').disabled);
  check('admin: each company shows its status, vehicles, plan and open invoice',
    text($('tr[data-company="Gulf Logistics"]')).includes('Active') && text($('tr[data-company="Desert Haulage"]')).includes('Paused until payment') && text($('tr[data-company="Desert Haulage"]')).includes('Pays by cheque') &&
    text($('tr[data-company="Palm Transport"]')).includes('Free of charge') && text($('tr[data-company="Desert Haulage"]')).includes('NQ-2026-000009') && text($('tr[data-company="Gulf Logistics"]')).includes('NQ-2026-000002'));
  layout('admin');
  await stage('6-admin');

  // a wrong number is refused on the page and nothing is sent
  setValue(inputOf('Price of one vehicle'), 'abc');
  await sleep(30);
  check('settings: a wrong price is explained, the example goes away and Save is off', text($('[data-testid="settings-problem"]')).includes('Price of one vehicle for one month: enter a number from 0 to 100000') && !$('[data-testid="example"]') && button('Save settings').disabled, text($('[data-testid="settings-problem"]')));
  setValue(inputOf('Discount for paying a year'), '95');
  await sleep(30);
  setValue(inputOf('Price of one vehicle'), '25');
  await sleep(30);
  check('settings: the next wrong field is named', text($('[data-testid="settings-problem"]')).includes('Discount for a year'), text($('[data-testid="settings-problem"]')));
  setValue(inputOf('Discount for paying a year'), '15');
  await sleep(30);
  check('settings: a good change turns Save on and the example follows it', !button('Save settings').disabled && text($('[data-testid="example"]')).includes('Monthly 250.00 SAR'), text($('[data-testid="example"]')));
  const before = countRequests('PUT', /billing\/config/);
  button('Save settings').click();
  await waitFor(() => countRequests('PUT', /billing\/config/) > before && noteText('settings') === 'Settings saved.');
  const saved = lastRequest('PUT', /billing\/config/);
  check('settings: only the changed price was sent, as exact text', JSON.stringify(saved.body) === '{"price_per_vehicle_month":"25"}', JSON.stringify(saved.body));
  check('settings: the form shows the saved price in full and Save is off again', inputOf('Price of one vehicle').value === '25.00' && button('Save settings').disabled, inputOf('Price of one vehicle').value);

  // switching off asks first
  const box = $('input[type=checkbox]', $('.nq-bill-settings'));
  box.click();
  await sleep(30);
  confirmAnswer = false; confirms.length = 0;
  button('Save settings').click();
  await sleep(60);
  check('switch off: asks first and "No" sends nothing', confirms.length === 1 && confirms[0].includes('Switch subscriptions off') && countRequests('PUT', /billing\/config/) === before + 1, confirms.join(' | '));
  confirmAnswer = true;
  button('Save settings').click();
  await waitFor(() => text($('[data-testid="switch-state"]')) === 'Off');
  check('switch off: "Yes" sends just the switch and the page says Off', JSON.stringify(lastRequest('PUT', /billing\/config/).body) === '{"enabled":false}' && text($('[data-testid="switch-state"]')) === 'Off', JSON.stringify(lastRequest('PUT', /billing\/config/).body));
  check('switch off: the companies are listed without a standing', text($('tr[data-company="Gulf Logistics"]')).includes('Not switched on'));
  $('input[type=checkbox]', $('.nq-bill-settings')).click();
  await sleep(30);
  confirms.length = 0;
  button('Save settings').click();
  await waitFor(() => text($('[data-testid="switch-state"]')) === 'On');
  check('switch on: the question names the trial days and what a pause means', confirms.length === 1 && confirms[0].includes('free trial of 30 days') && confirms[0].includes('paused'), confirms.join(' | '));

  // choosing another company while the first is still loading: the old answer must never replace the page of the new one
  window.__slowCompany = 2;
  button('Manage', $('tr[data-company="Desert Haulage"]')).click();
  await sleep(40);
  button('Manage', $('tr[data-company="Palm Transport"]')).click();
  await sleep(450);
  window.__slowCompany = 0;
  check('stale answer: the page shows the company chosen last (free of charge), not the slow one chosen before', !!$('[data-testid="exempt"]') && text($('.nq-bill[data-status] [data-testid="status"]')) === 'Free of charge' && !$('tr[data-invoice]'), text($('.nq-bill[data-status]')));

  // one company: its invoices, payments, cancelling
  button('Manage', $('tr[data-company="Desert Haulage"]')).click();
  await waitFor(() => rowFor('NQ-2026-000009'));
  check('company: its own invoices are listed with the payment buttons only for the super administrator', !!button('Record payment') && !!button('Cancel invoice') && !rowFor('NQ-2026-000002') && lastRequest('GET', /billing\/status/).path.includes('company_id=2'), lastRequest('GET', /billing\/status/).path);
  check('company: the tools for this company are shown', text($('[data-testid="tools"] h3')) === 'Tools for Desert Haulage');
  button('Record payment').click();
  await waitFor(() => $('form[aria-label="Record payment"]'));
  const longRef = 'x'.repeat(121);
  const form = $('form[aria-label="Record payment"]');
  const ref = inputOf('Reference', form);
  ref.removeAttribute('maxlength');
  setValue(ref, longRef);
  button('Confirm payment', form).click();
  await sleep(40);
  check('payment: a reference that is too long is refused on the page and nothing is sent', text($('form[aria-label="Record payment"] [role="alert"]')).includes('longer than 120') && countRequests('POST', /mark-paid/) === 0, text(form));
  setValue(inputOf('Reference', form), 'TR-77');
  setValue(inputOf('How it was paid', form), 'bank_transfer');
  button('Confirm payment', form).click();
  await waitFor(() => countRequests('POST', /mark-paid/) === 1 && noteText().includes('recorded as paid'));
  check('payment: one request with the method and the reference', JSON.stringify(lastRequest('POST', /mark-paid/).body) === '{"method":"bank_transfer","reference":"TR-77"}', JSON.stringify(lastRequest('POST', /mark-paid/).body));
  check('payment: the invoice now shows as paid with its method, the form is gone and the note says which invoice',
    text(rowFor('NQ-2026-000009')).includes('Paid') && text(rowFor('NQ-2026-000009')).includes('Bank transfer · TR-77') && !$('form[aria-label="Record payment"]') && noteText() === 'Invoice NQ-2026-000009 is recorded as paid.', `${text(rowFor('NQ-2026-000009'))} | ${noteText()}`);
  check('payment: the table of companies was loaded again', countRequests('GET', /billing\/companies$/) >= 3);

  // cancelling an invoice needs a reason
  state.invoices.push(invoice({ id: 11, company_id: 2, number: 'NQ-2026-000011', total: '92.00', period_start: '2027-01-31T21:00:00+00:00', period_end: '2027-02-28T21:00:00+00:00' }));
  button('Manage', $('tr[data-company="Palm Transport"]')).click();
  await waitFor(() => $('[data-testid="exempt"]'));
  button('Manage', $('tr[data-company="Desert Haulage"]')).click();
  await waitFor(() => rowFor('NQ-2026-000011'));
  button('Cancel invoice', rowFor('NQ-2026-000011')).click();
  const voidForm = await waitFor(() => $('form[aria-label="Cancel invoice"]'));
  button('Cancel this invoice', voidForm).click();
  await sleep(40);
  check('cancel invoice: no reason is refused on the page and nothing is sent', text($('form[aria-label="Cancel invoice"] [role="alert"]')).includes('Give a reason') && countRequests('POST', /void/) === 0);
  setValue(inputOf('Reason', voidForm), 'Entered twice');
  button('Cancel this invoice', voidForm).click();
  await waitFor(() => countRequests('POST', /void/) === 1 && text(rowFor('NQ-2026-000011')).includes('Cancelled'));
  check('cancel invoice: one request with the reason, and the invoice shows as cancelled with it', JSON.stringify(lastRequest('POST', /void/).body) === '{"reason":"Entered twice"}' && text(rowFor('NQ-2026-000011')).includes('Entered twice'));

  // the tools of one company
  const tools = $('[data-testid="tools"]');
  const sentTo = () => lastRequest('PUT', /billing\/companies\/2$/);
  const callsBefore = () => countRequests('PUT', /billing\/companies\/2$/);
  // an action is finished when the tools say so (the next click would otherwise meet the page still busy with the last one)
  const toolsSay = (words) => waitFor(() => text($('[data-testid="tools-note"]')) === words, 3000);
  setValue(inputOf('Special price', tools), 'abc');
  button('Save price', tools).click();
  await sleep(40);
  check('tools: a wrong special price is refused on the page and nothing is sent', text($('[data-testid="tools-note"]')).includes('Price for this company') && callsBefore() === 0, text($('[data-testid="tools-note"]')));
  setValue(inputOf('Special price', tools), '12.5');
  button('Save price', tools).click();
  await toolsSay('The special price is saved.');
  check('tools: the special price is sent as exact text', callsBefore() === 1 && JSON.stringify(sentTo().body) === '{"price_per_vehicle_month":"12.5"}', JSON.stringify(sentTo().body));
  await waitFor(() => button('Use the general price', $('[data-testid="tools"]')));
  check('tools: the table shows the special price and the way back appears', text($('tr[data-company="Desert Haulage"]')).includes('special price'));
  button('Use the general price', $('[data-testid="tools"]')).click();
  await toolsSay('The company uses the general price again.');
  check('tools: going back to the general price sends only that', callsBefore() === 2 && JSON.stringify(sentTo().body) === '{"clear_price":true}', JSON.stringify(sentTo().body));
  setValue(inputOf('Extend the free trial', $('[data-testid="tools"]')), '0');
  button('Add the days', $('[data-testid="tools"]')).click();
  await sleep(40);
  check('tools: adding no days is refused on the page', text($('[data-testid="tools-note"]')).includes('Days to add') && callsBefore() === 2);
  setValue(inputOf('Extend the free trial', $('[data-testid="tools"]')), '14');
  button('Add the days', $('[data-testid="tools"]')).click();
  await toolsSay('The trial is extended.');
  check('tools: the days are sent as a number', callsBefore() === 3 && JSON.stringify(sentTo().body) === '{"trial_extend_days":14}', JSON.stringify(sentTo().body));
  confirmAnswer = false; confirms.length = 0;
  button('Start billing again from today', $('[data-testid="tools"]')).click();
  await sleep(40);
  check('tools: starting billing again asks first and "No" sends nothing', confirms.length === 1 && confirms[0].includes('cancelled') && callsBefore() === 3);
  confirmAnswer = true;
  button('Start billing again from today', $('[data-testid="tools"]')).click();
  await toolsSay('Billing starts again from today.');
  check('tools: "Yes" sends the restart', callsBefore() === 4 && JSON.stringify(sentTo().body) === '{"restart":true}', JSON.stringify(sentTo().body));
  const exemptBox = $('input[type=checkbox]', $('[data-testid="tools"]'));
  exemptBox.click();
  await toolsSay('The company is free of charge now.');
  check('tools: the exemption is sent on its own', callsBefore() === 5 && JSON.stringify(sentTo().body) === '{"exempt":true}', JSON.stringify(sentTo().body));
  await waitFor(() => text($('tr[data-company="Desert Haulage"]')).includes('Free of charge'));
  setValue($('textarea', $('[data-testid="tools"]')), 'Agreed with the owner');
  await sleep(30);
  button('Save note', $('[data-testid="tools"]')).click();
  await toolsSay('The note is saved.');
  check('tools: the note is sent and then shown in the table', callsBefore() === 6 && JSON.stringify(sentTo().body) === '{"note":"Agreed with the owner"}' && (await waitFor(() => text($('tr[data-company="Desert Haulage"]')).includes('Agreed with the owner'))) !== null);
  layout('admin, one company');
  await stage('7-admin-company');

  // everything off again: the company panel says so and the tools go away
  $('input[type=checkbox]', $('.nq-bill-settings')).click();
  await sleep(30);
  confirmAnswer = true;
  button('Save settings').click();
  await waitFor(() => $('[data-testid="off"]'));
  check('off again: the open company page says subscriptions are off and its tools are gone', !!$('[data-testid="off"]') && !$('[data-testid="tools"]'));
  state.config.enabled = true;

  // Arabic
  await render({ k: 'admin-ar', lang: 'ar', role: 'super_admin' });
  await waitFor(() => $('.nq-bill-settings') && $$('tr[data-company]').length === 3);
  check('Arabic: the settings and the table are in Arabic', text($('h3')) === 'إعدادات الاشتراكات' && !!button('حفظ الإعدادات') && $$('th').some((th) => text(th) === 'الشركة') && text($('[data-testid="switch-state"]')) === 'مفعّلة', text($('h3')));
  check('Arabic: the example is in Arabic', text($('[data-testid="example"]')).startsWith('مثال لشركة بـ 10 مركبات'), text($('[data-testid="example"]')));
  layout('admin, Arabic');
  await stage('8-admin-arabic');
}

(async () => {
  await sleep(100);
  for (const [name, run] of [['manager', managerScenes], ['Arabic manager', arabic], ['banner', bannerScenes], ['super administrator', adminScenes]]) {
    try { await run(); } catch (error) { check(`the ${name} checks ran to the end`, false, error && error.stack ? error.stack : error); }
  }
  check('no script error was raised on the page', errors.length === 0, errors.join(' | '));
  $('#out').textContent = JSON.stringify({ control: CONTROL, broken: BREAK, width: window.innerWidth, height: window.innerHeight, results });
})();
