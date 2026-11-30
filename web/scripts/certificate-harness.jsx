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
  { id: 'improved-nologo', award: { name: 'Mohammed Abdul Rahman Al-Qahtani', kind: 'most_improved', rank: null, score: 0.1234, certificate_no: NUMBER }, month: '2026-01', direction: 'lower_is_better', company: '', logo: '' },
];
const props = (scene) => ({ award: scene.award, month: scene.month, direction: scene.direction, company: scene.company, logo: scene.logo });

// The control: the classic wrong way to build the name line (one long line, no clipping, big type) on a sheet that lets things spill out.
const BROKEN = '.nq-cert-name{white-space:nowrap !important;max-height:none !important;overflow:visible !important;font-size:90px !important;overflow-wrap:normal !important}.nq-cert-sheet{overflow:visible !important}';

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

const run = { sheets: () => sheets(false), 'sheets-control': () => sheets(true), screen, print: () => print(SCENES[0], false), 'print-long': () => print(SCENES[2], false), 'print-control': () => print(SCENES[0], true) }[MODE];
if (run) run().catch((error) => { errors.push(String(error && error.stack ? error.stack : error)); finish(); });
else { errors.push(`unknown scene "${MODE}"`); finish(); }
