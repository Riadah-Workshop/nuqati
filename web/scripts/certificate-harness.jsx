// Browser-side half of scripts/check-certificate.mjs (CI only, never part of the production bundle).
// It mounts the REAL certificate (src/Certificate.tsx) in headless Chrome and writes the outcome of every check as JSON into <pre id="out">.
// The URL hash picks the scene:
//   #sheets           four certificates (English, Arabic, a very long name, no logo) are measured
//   #screen           the dialog on screen: focus, Esc, fitting a narrow window
//   #print / #print-long / #print-control   the dialog for "print to PDF" (the runner counts the pages)
//   #sheets-control / #print-control        deliberately broken: the same checks must FAIL (a check that cannot fail proves nothing)
import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import CertificateDialog, { CertificateSheet } from '../src/Certificate';
import CertificateCheck from '../src/CertificateCheck';
import { encodeQr, qrPath } from '../src/qrEncoder';
import { verifyUrl } from '../src/recognitionUi';

const MODE = window.location.hash.slice(1);
const results = [];
const errors = [];
window.addEventListener('error', (event) => errors.push(String(event.message)));
const check = (name, ok, detail = '') => results.push({ name, ok: Boolean(ok), detail: String(detail) });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const $ = (selector, root = document) => root.querySelector(selector);

const LOGO = `data:image/svg+xml;charset=utf-8,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="160" height="80" viewBox="0 0 160 80"><rect width="160" height="80" rx="10" fill="#145aa0"/><circle cx="40" cy="40" r="22" fill="#fff"/></svg>')}`;
const NUMBER = 'NQ-7KQ2-M9XD-R4TN';
const SCENES = [
  { id: 'en-gold', award: { name: 'Ahmed Ali', kind: 'rank', rank: 1, score: 97, certificate_no: NUMBER }, month: '2026-10', direction: 'higher_is_better', company: 'Al-Riadah Transport Company', logo: LOGO },
  { id: 'ar-silver', award: { name: 'محمد عبدالله الغامدي', kind: 'rank', rank: 2, score: 95, certificate_no: NUMBER }, month: '2026-10', direction: 'higher_is_better', company: 'شركة الرياده للنقل والخدمات اللوجستية', logo: LOGO },
  { id: 'long-bronze', award: { name: 'عبدالرحمن بن محمد بن عبدالله بن سعد الدوسري القحطاني الشمري العنزي الحربي', kind: 'rank', rank: 3, score: 91, certificate_no: NUMBER }, month: '2026-12', direction: 'higher_is_better', company: 'A very long company name for a fleet operator that goes on and on in the header line', logo: LOGO },
  { id: 'improved-nologo', noVerify: true, award: { name: 'Mohammed Abdul Rahman Al-Qahtani', kind: 'most_improved', rank: null, score: 0.1234, certificate_no: NUMBER }, month: '2026-01', direction: 'lower_is_better', company: '', logo: '' },
];
// 2 December 2026 in Saudi time (UTC+3): 21:30 UTC on 1 December is already the next day there
const ISSUED = '2026-12-01T21:30:00Z';
const VERIFY = verifyUrl('https://fleet.example.com', NUMBER);
const props = (scene) => ({ award: scene.award, month: scene.month, direction: scene.direction, company: scene.company, logo: scene.logo,
  issuedAt: scene.noVerify ? null : ISSUED, verifyUrl: scene.noVerify ? null : VERIFY });

// The control: the classic wrong way to build the name line (one long line, no clipping, big type) on a sheet that lets things spill out.
const BROKEN = '.nq-cert-qr-code{width:70mm !important;height:70mm !important}.nq-cert-name{white-space:nowrap !important;max-height:none !important;overflow:visible !important;font-size:90px !important;overflow-wrap:normal !important}.nq-cert-sheet{overflow:visible !important}';

function finish() {
  $('#out').textContent = JSON.stringify({ width: window.innerWidth, height: window.innerHeight, results, errors });
}

// ---------------------------------------------------------------- scene: the four sheets
async function sheets(control) {
  if (control) document.head.appendChild(Object.assign(document.createElement('style'), { textContent: BROKEN }));
  createRoot($('#root')).render(<div>{SCENES.map((scene) => <section key={scene.id} data-scene={scene.id}><CertificateSheet {...props(scene)} /></section>)}</div>);
  await sleep(150);
  if (document.fonts && document.fonts.ready) await document.fonts.ready;

  for (const scene of SCENES) {
    const tag = `[${scene.id}]`;
    const sheet = $(`[data-scene="${scene.id}"] .nq-cert-sheet`);
    if (!sheet) { check(`${tag} the certificate is drawn`, false); continue; }
    const box = sheet.getBoundingClientRect();
    const name = $('.nq-cert-name', sheet);
    const nameLine = parseFloat(getComputedStyle(name).lineHeight) || 1;
    // an element's box AND the text inside it (text that overflows its box is not part of the box)
    const extent = (el) => {
      const range = document.createRange();
      range.selectNodeContents(el);
      const text = range.getBoundingClientRect();
      const own = el.getBoundingClientRect();
      return text.width > 0 ? { left: Math.min(own.left, text.left), right: Math.max(own.right, text.right), top: Math.min(own.top, text.top), bottom: Math.max(own.bottom, text.bottom), width: own.width } : own;
    };
    const strays = [...sheet.querySelectorAll('*')].filter((el) => {
      const r = extent(el);
      return r.width > 0 && (r.left < box.left - 1 || r.right > box.right + 1 || r.top < box.top - 1 || r.bottom > box.bottom + 1);
    });

    check(`${tag} the sheet has the proportions of A4 landscape`, Math.abs(box.width / box.height - 297 / 209.5) < 0.01, `${Math.round(box.width)} x ${Math.round(box.height)} px`);
    check(`${tag} nothing sticks out of the sheet`, strays.length === 0, strays.map((el) => el.className || el.tagName).join(', '));
    check(`${tag} the driver's name is not cut off`, name.scrollWidth <= name.clientWidth + 1 && name.scrollHeight <= name.clientHeight + 1, `scroll ${name.scrollWidth}x${name.scrollHeight}, box ${name.clientWidth}x${name.clientHeight}`);
    check(`${tag} the driver's name takes at most two lines`, name.clientHeight / nameLine <= 2.3, `${(name.clientHeight / nameLine).toFixed(1)} lines`);
    check(`${tag} the driver's name is shown exactly as stored`, name.textContent === scene.award.name);
    check(`${tag} the text sits above the footer`, $('.nq-cert-score', sheet).getBoundingClientRect().bottom <= $('.nq-cert-foot', sheet).getBoundingClientRect().top + 0.5);
    check(`${tag} the certificate number is printed`, $('.nq-cert-number strong', sheet).textContent === NUMBER);
    check(`${tag} Arabic and English are both there`, /[؀-ۿ]/.test($('.nq-cert-heading', sheet).textContent) && /[A-Za-z]/.test($('.nq-cert-heading', sheet).textContent));
    check(`${tag} Arabic lines run right to left`, [...sheet.querySelectorAll('[lang="ar"]')].every((el) => getComputedStyle(el).direction === 'rtl') && sheet.querySelectorAll('[lang="ar"]').length >= 5);
    check(`${tag} English lines run left to right`, [...sheet.querySelectorAll('[lang="en"]')].every((el) => getComputedStyle(el).direction === 'ltr'));
    check(`${tag} the seal shows ${scene.award.kind === 'most_improved' ? 'a star' : `rank ${scene.award.rank}`}`, $('.nq-cert-seal', sheet).textContent === (scene.award.kind === 'most_improved' ? '★' : String(scene.award.rank)));
    const logo = $('.nq-cert-logo', sheet);
    if (scene.logo) check(`${tag} the company logo is loaded and not larger than 20 mm`, logo && logo.complete && logo.naturalWidth > 0 && logo.getBoundingClientRect().height <= 20 * 3.7795 + 1, logo ? `${logo.naturalWidth} px, shown ${Math.round(logo.getBoundingClientRect().height)} px high` : 'no image');
    else check(`${tag} without a logo there is no broken image`, !logo);
    if (scene.company) check(`${tag} the company name is printed`, $('.nq-cert-company', sheet).textContent === scene.company);

    // the QR code and the issue date (a certificate without an address or a date shows neither, and still looks right)
    const qr = $('.nq-cert-qr-code', sheet);
    if (scene.noVerify) {
      check(`${tag} without an address there is no QR code and no issue date`, !qr && !$('.nq-cert-issued', sheet) && !$('.nq-cert-qr', sheet));
    } else {
      const r = qr ? qr.getBoundingClientRect() : null;
      const modules = qr ? Number(qr.getAttribute('data-qr-size')) : 0;
      check(`${tag} the QR code is about 25 mm square`, r && Math.abs(r.width - 25 * 3.7795) < 2 && Math.abs(r.height - r.width) < 1, r ? `${Math.round(r.width)} x ${Math.round(r.height)} px` : 'no QR code');
      check(`${tag} the QR code carries the check address of this certificate`, qr && $('path', qr).getAttribute('d') === qrPath(encodeQr(VERIFY), 4));
      check(`${tag} the QR code is black on white with its quiet zone`, qr && getComputedStyle($('path', qr)).fill === 'rgb(0, 0, 0)' && $('rect', qr).getAttribute('fill') === '#ffffff' && qr.getAttribute('viewBox') === `0 0 ${modules + 8} ${modules + 8}`);
      check(`${tag} each module is at least 0.4 mm on paper (a phone can read it)`, r && modules > 0 && (r.width / (modules + 8)) / 3.7795 >= 0.4, r && modules ? `${((r.width / (modules + 8)) / 3.7795).toFixed(2)} mm` : '');
      check(`${tag} the QR code sits on the right of the footer, level with the number`, qr && r.left > $('.nq-cert-number', sheet).getBoundingClientRect().right - 1 && r.bottom <= box.bottom && r.top > $('.nq-cert-score', sheet).getBoundingClientRect().bottom);
      const issued = $('.nq-cert-issued', sheet);
      check(`${tag} the issue date is printed in both languages, in Saudi time`, issued && issued.textContent.includes('Issued on 2 December 2026') && issued.textContent.includes('تاريخ الإصدار 2 ديسمبر 2026'), issued ? issued.textContent : 'no date');
      check(`${tag} the line under the QR code says what it is for`, $('.nq-cert-qr small', sheet) && /Scan to check this certificate/.test($('.nq-cert-qr small', sheet).textContent) && /امسح الرمز/.test($('.nq-cert-qr small', sheet).textContent));
    }
  }

  // print rules: a page rule for A4 landscape, and a print rule that hides the toolbar and the page behind
  const sheetsList = [...document.styleSheets];
  const rules = sheetsList.flatMap((sheet) => { try { return [...sheet.cssRules]; } catch { return []; } });
  const pageRule = rules.find((rule) => rule.constructor.name === 'CSSPageRule');
  check('print: the page rule asks for A4 landscape without margins', pageRule && /A4 landscape/i.test(pageRule.cssText) && /margin:\s*0/.test(pageRule.cssText), pageRule ? pageRule.cssText : 'no @page rule');
  const printRule = rules.find((rule) => rule.constructor.name === 'CSSMediaRule' && /print/.test(rule.conditionText || rule.media.mediaText) && /nq-cert-toolbar/.test(rule.cssText));
  check('print: the toolbar and the page behind the certificate are hidden when printing', printRule && /nq-cert-toolbar[^}]*display:\s*none/.test(printRule.cssText) && /nq-cert-overlay\)[^}]*display:\s*none/.test(printRule.cssText));
  finish();
}

// ---------------------------------------------------------------- scene: the dialog on screen
const closed = [];
function Host() {
  const [open, setOpen] = useState(false);
  return <>
    <button id="opener" type="button" onClick={() => setOpen(true)}>Open</button>
    {open && <CertificateDialog lang="en" onClose={() => { closed.push('closed'); setOpen(false); }} {...props(SCENES[1])} />}
  </>;
}

async function screen() {
  createRoot($('#root')).render(<Host />);
  await sleep(100);
  const opener = $('#opener');
  opener.focus();
  opener.click();
  await sleep(200);
  const dialog = $('[role="dialog"]');
  check('dialog: it opens as a modal dialog with a name', dialog && dialog.getAttribute('aria-modal') === 'true' && dialog.getAttribute('aria-label'));
  check('dialog: it is drawn straight in the page body, above everything', dialog && dialog.parentElement === document.body && getComputedStyle(dialog).position === 'fixed');
  check('dialog: the print button has the focus', document.activeElement && /Print/.test(document.activeElement.textContent), document.activeElement && document.activeElement.textContent);
  const stage = $('.nq-cert-stage');
  const toolbar = $('.nq-cert-toolbar');
  if (stage) {
    const r = stage.getBoundingClientRect();
    check('dialog: the certificate fits the window width', r.left >= -0.5 && r.right <= window.innerWidth + 0.5, `stage ${Math.round(r.left)}..${Math.round(r.right)} in a window ${window.innerWidth} px wide`);
    check('dialog: the certificate keeps the A4 landscape proportions after scaling', Math.abs(r.width / r.height - 1123 / 794) < 0.01, `${Math.round(r.width)} x ${Math.round(r.height)}`);
  }
  const buttons = toolbar ? [...toolbar.querySelectorAll('button')] : [];
  check('dialog: Print and Close are both reachable in the window', buttons.length === 2 && buttons.every((button) => { const r = button.getBoundingClientRect(); return r.right <= window.innerWidth + 0.5 && r.left >= -0.5; }));
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }));
  await sleep(200);
  check('dialog: Esc closes it', closed.length === 1 && !$('[role="dialog"]'));
  check('dialog: the focus goes back to the button that opened it', document.activeElement && document.activeElement.id === 'opener');
  finish();
}

// ---------------------------------------------------------------- scene: print to PDF
async function print(scene, control) {
  createRoot($('#root')).render(<CertificateDialog lang="en" onClose={() => {}} {...props(scene)} />);
  await sleep(200);
  if (control) {
    // the classic wrong way: something tall inside the printed area, so the certificate spills onto a second page
    const spill = document.createElement('div');
    spill.style.height = '300mm';
    spill.textContent = 'spill';
    $('.nq-cert-overlay').appendChild(spill);
    await sleep(50);
  }
  finish();
}

// ---------------------------------------------------------------- scene: the public check page (the page the QR code opens)
const N = { first: 'NQ-7KQ2-M9XD-R4TN', improved: 'NQ-3MWD-8KPX-ZT2R', revoked: 'NQ-9HGX-4JQN-V2BC', missing: 'NQ-2222-3333-4444', busy: 'NQ-5555-6666-7777', broken: 'NQ-8888-9999-AAAA', offline: 'NQ-BBBB-CCCC-DDDD' };
const REPLIES = {
  [N.first]: { status: 200, body: { status: 'valid', kind: 'rank', rank: 1, month: '2026-10' } },
  [N.improved]: { status: 200, body: { status: 'valid', kind: 'most_improved', rank: null, month: '2026-01' } },
  [N.revoked]: { status: 200, body: { status: 'revoked', kind: 'rank', rank: 3, month: '2026-10' } },
  [N.missing]: { status: 404, body: { detail: 'Certificate not found' } },
  [N.busy]: { status: 429, body: { detail: 'Too many attempts. Please try again later.' } },
  [N.broken]: { status: 500, body: { detail: 'oops' } },
};
async function checkPage() {
  const calls = [];
  window.fetch = (url, options) => {
    calls.push({ url: String(url), options });
    const number = decodeURIComponent(String(url).split('/').pop());
    if (number === N.offline) return Promise.reject(new TypeError('network down'));
    const reply = REPLIES[number];
    return Promise.resolve({ ok: reply.status >= 200 && reply.status < 300, status: reply.status, json: () => Promise.resolve(reply.body) });
  };
  const cases = [['valid-first', N.first], ['valid-improved', N.improved], ['revoked', N.revoked], ['missing', N.missing], ['busy', N.busy], ['broken', N.broken], ['offline', N.offline], ['no-number', null]];
  createRoot($('#root')).render(<div>{cases.map(([id, number]) => <section key={id} data-case={id}><CertificateCheck number={number} /></section>)}</div>);
  await sleep(400);
  const text = (id) => ($(`[data-case="${id}"]`) || { textContent: '' }).textContent;
  const section = (id) => $(`[data-case="${id}"]`);

  check('check page: a valid certificate says valid, the award and the month in both languages',
    /Valid certificate/.test(text('valid-first')) && /شهادة صحيحة/.test(text('valid-first')) && /Best Driver/.test(text('valid-first')) && /أفضل سائق/.test(text('valid-first')) && /October 2026/.test(text('valid-first')) && /أكتوبر 2026/.test(text('valid-first')), text('valid-first'));
  check('check page: most improved is named as such', /Most Improved Driver/.test(text('valid-improved')) && /January 2026/.test(text('valid-improved')));
  check('check page: a revoked certificate says revoked and not valid', /revoked/.test(text('revoked')) && /تم إلغاء/.test(text('revoked')) && !/Valid certificate/.test(text('revoked')) && section('revoked').querySelector('[data-status="revoked"]'));
  check('check page: a valid result is marked valid for assistive technology and the screen', section('valid-first').querySelector('[role="status"][data-status="valid"]') && section('valid-first').querySelector('.is-valid'));
  check('check page: an unknown number is told so, and it is not shown as valid', /No certificate with this number was found/.test(text('missing')) && /لم يتم العثور/.test(text('missing')) && !/Valid certificate/.test(text('missing')) && section('missing').querySelector('[role="alert"]'));
  check('check page: too many attempts has its own message', /Too many checks/.test(text('busy')) && /عدد كبير/.test(text('busy')));
  check('check page: a server error is not shown as "not found"', /could not be completed/.test(text('broken')) && !/No certificate with this number/.test(text('broken')));
  check('check page: no connection is not shown as "not found"', /could not be completed/.test(text('offline')) && !/No certificate with this number/.test(text('offline')));
  check('check page: no number (or one that is not a number) asks nothing of the server and says so', /not a certificate number/.test(text('no-number')) && calls.every((call) => !/\/null|\/undefined|\/$/.test(call.url)) && calls.length === cases.length - 1, `${calls.length} requests`);
  check('check page: each number is asked once, from the public route, without a cache and without credentials',
    calls.length === cases.length - 1 && calls.every((call) => /\/api\/v1\/public\/certificates\/NQ-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(call.url) && call.options && call.options.cache === 'no-store' && !call.options.headers && !call.options.credentials), calls.map((call) => call.url).join(' '));
  check('check page: the number is shown', text('valid-first').includes(N.first) && text('revoked').includes(N.revoked));
  check('check page: every answer carries the note that no name is shown', ['valid-first', 'revoked', 'missing', 'busy'].every((id) => /does not show who received it/.test(text(id)) && /ولا تعرض اسم صاحبها/.test(text(id))));
  check('check page: nothing about a driver or a score is on the page', !/driver\s*:|score|النتيجة|الدرجة/i.test(text('valid-first').replace(/Best Driver|أفضل سائق/g, '')));
  check('check page: a robots "noindex" tag is added and the title says what the page is', document.querySelector('meta[name="robots"][content*="noindex"]') && /Certificate check/.test(document.title));
  check('check page: the Arabic lines run right to left and the English left to right', [...document.querySelectorAll('.nq-check [lang="ar"]')].every((el) => getComputedStyle(el).direction === 'rtl') && [...document.querySelectorAll('.nq-check [lang="en"]')].every((el) => getComputedStyle(el).direction === 'ltr'));
  const page = document.documentElement;
  check('check page: nothing is wider than the window', page.scrollWidth <= window.innerWidth + 1 && [...document.querySelectorAll('.nq-check-card')].every((card) => { const r = card.getBoundingClientRect(); return r.left >= -0.5 && r.right <= window.innerWidth + 0.5; }), `${page.scrollWidth} px in a ${window.innerWidth} px window`);
  check('check page: the result is readable (large type, high contrast)', (() => { const el = section('valid-first').querySelector('.nq-check-status'); const style = getComputedStyle(el); return parseFloat(style.fontSize) >= 18 && style.color !== style.backgroundColor; })());
  finish();
}

const run = { 'check-page': checkPage, sheets: () => sheets(false), 'sheets-control': () => sheets(true), screen, print: () => print(SCENES[0], false), 'print-long': () => print(SCENES[2], false), 'print-control': () => print(SCENES[0], true) }[MODE];
if (run) run().catch((error) => { errors.push(String(error && error.stack ? error.stack : error)); finish(); });
else { errors.push(`unknown scene "${MODE}"`); finish(); }
