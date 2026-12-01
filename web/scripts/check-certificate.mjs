// CI check (never part of the production image): the printable certificate (src/Certificate.tsx) must look right and print on exactly one
// A4 landscape page in a real browser. A page mounts the REAL component (scripts/certificate-harness.jsx, bundled with the project's own
// Vite), headless Chrome opens it, the page measures it, and the runner also prints it to PDF and reads the PDF back (pages, paper size,
// text). CONTROL runs (a broken name line, something tall in the printed area) must FAIL the same checks, so a pass means the checks can
// tell good from bad.
// Usage (from web/):  node scripts/check-certificate.mjs     (CHROME_BIN overrides "google-chrome")
// Local fallback when node_modules is not installed:  NQ_CHECK_BUNDLER=esbuild NQ_NODE_PATH=/dir/with/react-and-esbuild node scripts/check-certificate.mjs
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const chrome = process.env.CHROME_BIN || 'google-chrome';
console.log('browser:', execFileSync(chrome, ['--version'], { encoding: 'utf8' }).trim());

const out = mkdtempSync(join(tmpdir(), 'cert-check-'));
const entry = resolve('scripts/certificate-harness.jsx');

if (process.env.NQ_CHECK_BUNDLER === 'esbuild') {
  // local only: esbuild instead of Vite, lucide-react replaced by a stub (it is only the two icons on the toolbar)
  const base = process.env.NQ_NODE_PATH;
  if (!base) throw new Error('NQ_NODE_PATH must point to a node_modules folder with react, react-dom and esbuild');
  const { build } = await import(pathToFileURL(join(base, 'esbuild', 'lib', 'main.js')).href);
  const stub = join(out, 'lucide-stub.js');
  writeFileSync(stub, "export const Printer = () => null; export const X = () => null;");
  await build({
    entryPoints: [entry], bundle: true, format: 'iife', outfile: join(out, 'harness.js'), jsx: 'automatic', loader: { '.tsx': 'tsx', '.ts': 'ts', '.jsx': 'jsx' },
    nodePaths: [base], alias: { 'lucide-react': stub }, define: { 'process.env.NODE_ENV': '"production"', 'import.meta.env.VITE_API_BASE_URL': 'undefined' }, logLevel: 'warning',
  });
} else {
  const { build } = await import('vite');
  const react = (await import('@vitejs/plugin-react')).default;
  await build({
    configFile: false, logLevel: 'warn', plugins: [react()], define: { 'process.env.NODE_ENV': '"production"' },
    build: { outDir: out, emptyOutDir: true, minify: false, cssCodeSplit: false, lib: { entry, name: 'NuqatiCertificateHarness', formats: ['iife'], fileName: () => 'harness.js' } },
  });
}
const files = readdirSync(out);
const styles = files.filter((name) => name.endsWith('.css'));
if (!files.includes('harness.js') || !styles.length) throw new Error(`the harness bundle is incomplete: ${files.join(', ')}`);
// the CSS is inlined: Chrome does not let a page read the rules of a linked stylesheet from file:// (the page checks its @page and @media print rules)
writeFileSync(join(out, 'index.html'), `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
${styles.map((name) => `<style>${readFileSync(join(out, name), 'utf8')}</style>`).join('\n')}
<style>html,body{margin:0;background:#0b1620;color:#eaf4fa;font:14px system-ui,sans-serif}</style></head>
<body><div id="root"></div><pre id="out" hidden></pre><script src="harness.js"></script></body></html>`);
const page = (hash) => `${pathToFileURL(join(out, 'index.html')).href}#${hash}`;
const flags = ['--headless=new', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage'];
const decodeEntities = (text) => text.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&');

function measure(label, hash, size) {
  const dom = execFileSync(chrome, [...flags, `--window-size=${size}`, '--virtual-time-budget=30000', '--dump-dom', page(hash)],
    { encoding: 'utf8', timeout: 120000, maxBuffer: 64 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'] });
  const found = dom.match(/<pre id="out"[^>]*>([\s\S]*?)<\/pre>/);
  if (!found || !found[1].trim()) {
    console.log(`FAIL [${label}] the page produced no result (it did not run to the end). Page text follows:`);
    console.log(dom.replace(/<script\b[\s\S]*?<\/script>/g, '').replace(/<style\b[\s\S]*?<\/style>/g, '').slice(0, 3000));
    return null;
  }
  const result = JSON.parse(decodeEntities(found[1]));
  if (result.errors.length) console.log(`page errors [${label}]:`, result.errors.join(' | '));
  return result;
}

// Chrome prints the page to a PDF file; the pages are counted in the file itself (every page object is "/Type /Page", the tree is "/Type /Pages").
function printed(label, hash) {
  const file = join(out, `${hash}.pdf`);
  execFileSync(chrome, [...flags, '--no-pdf-header-footer', '--virtual-time-budget=30000', `--print-to-pdf=${file}`, page(hash)], { timeout: 120000, stdio: ['ignore', 'pipe', 'pipe'] });
  const raw = readFileSync(file).toString('latin1');
  const pages = (raw.match(/\/Type\s*\/Page(?![A-Za-z])/g) || []).length;
  const box = /\/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]/.exec(raw);
  let text = null;
  try { text = execFileSync('pdftotext', ['-layout', file, '-'], { encoding: 'utf8' }); } catch { /* pdftotext not installed */ }
  console.log(`${label}: ${pages} page(s), ${box ? `${box[1]} x ${box[2]} pt` : 'no MediaBox'}${text === null ? ', text not read' : ''}`);
  return { pages, width: box ? Number(box[1]) : 0, height: box ? Number(box[2]) : 0, text };
}

let failures = 0;
const expect = (label, ok, detail = '') => {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}${detail ? ` (${detail})` : ''}`);
  if (!ok) failures += 1;
};

console.log('\n== certificates on screen ==');
const sheets = measure('sheets', 'sheets', '1400,1000');
if (!sheets) failures += 1;
else {
  for (const item of sheets.results) expect(item.name, item.ok, item.ok ? '' : item.detail);
  expect('at least 40 checks ran', sheets.results.length >= 40, `${sheets.results.length} checks`);
}

for (const [label, size] of [['desktop', '1400,1000'], ['phone', '480,900']]) {
  console.log(`\n== the dialog, ${label} ==`);
  const result = measure(`screen ${label}`, 'screen', size);
  if (!result) { failures += 1; continue; }
  if (label === 'phone') expect('the window is narrow (phone)', result.width < 720, `${result.width} px`);
  for (const item of result.results) expect(`[${label}] ${item.name}`, item.ok, item.ok ? '' : item.detail);
  expect(`[${label}] at least 7 checks ran`, result.results.length >= 7, `${result.results.length} checks`);
}

for (const [label, size] of [['desktop', '1400,1000'], ['phone', '480,900']]) {
  console.log(`\n== the public check page (what the QR code opens), ${label} ==`);
  const result = measure(`check page ${label}`, 'check-page', size);
  if (!result) { failures += 1; continue; }
  if (label === 'phone') expect('the window is narrow (phone)', result.width < 720, `${result.width} px`);
  for (const item of result.results) expect(`[${label}] ${item.name}`, item.ok, item.ok ? '' : item.detail);
  expect(`[${label}] at least 15 checks ran`, result.results.length >= 15, `${result.results.length} checks`);
}

console.log('\n== printing to PDF ==');
const a4 = (pdf) => Math.abs(pdf.width - 841.89) < 3 && Math.abs(pdf.height - 595.28) < 3;
const english = printed('English certificate', 'print');
expect('print: exactly one page', english.pages === 1, `${english.pages} pages`);
expect('print: the paper is A4 landscape', a4(english), `${english.width} x ${english.height} pt`);
const long = printed('very long Arabic name', 'print-long');
expect('print (very long name): exactly one page', long.pages === 1, `${long.pages} pages`);
expect('print (very long name): the paper is A4 landscape', a4(long));
if (english.text === null) {
  if (process.env.CI) { expect('print: pdftotext is available to read the PDF text', false, 'install poppler-utils'); }
  else console.log('skip print: text checks (pdftotext is not installed here; CI installs it)');
} else {
  const collapse = english.text.replace(/\s+/g, ' ');
  expect('print: the driver, the number and the title are on the page', ['Ahmed Ali', 'NQ-7KQ2-M9XD-R4TN', 'Certificate of Appreciation', 'Best Driver', 'Al-Riadah Transport Company', 'Issued on 2 December 2026', 'Scan to check this certificate'].every((word) => collapse.includes(word)));
  expect('print: the toolbar is not printed', !/Print \/ Save as PDF|Close/.test(collapse));
  expect('print: the page behind the dialog is not printed', !/Open/.test(collapse));
}

console.log('\n== control (a broken name line, something tall in the printed area: these checks must fail) ==');
const controlSheets = measure('sheets control', 'sheets-control', '1400,1000');
if (!controlSheets) failures += 1;
else {
  const failed = new Set(controlSheets.results.filter((item) => !item.ok).map((item) => item.name));
  expect('control catches: a QR code that is the wrong size', [...failed].some((name) => name.includes('the QR code is about 25 mm square')));
  expect('control catches: a name that sticks out of the sheet', [...failed].some((name) => name.endsWith('nothing sticks out of the sheet')));
  expect('control catches: a name that is cut off or too long', [...failed].some((name) => name.endsWith("the driver's name is not cut off")));
  expect('control catches: a name on more than two lines or one line too long', [...failed].some((name) => name.includes('the driver\'s name')));
  expect('control: the checks that do not depend on the broken part still pass', controlSheets.results.some((item) => item.ok && item.name.includes('the certificate number is printed')));
}
const spill = printed('certificate with something tall beside it', 'print-control');
expect('control catches: a certificate that spills onto a second page', spill.pages >= 2, `${spill.pages} pages`);

console.log(failures ? `\n${failures} check(s) failed` : '\nall checks passed');
process.exit(failures ? 1 : 0);
