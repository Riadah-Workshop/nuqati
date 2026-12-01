// CI check (never part of the production image): the ONE driver page of the dashboard (src/DriverEditPage.tsx) that adds a driver and edits
// a driver must work in a real browser: the add wording and the blank boxes, who can be chosen as the vehicle, the browser's own limits and the
// page's refusals in words, one press = one request with every field, the server's refusal shown on the page, Cancel asking before work is thrown
// away, editing sending only what changed (a site never sent for an individual's driver), the sign-in controls only for an existing driver, Arabic (right-to-left),
// and nothing sticking out of the page on a phone. A page mounts the REAL component (scripts/driver-form-harness.jsx, bundled with the
// project's own Vite) against stand-ins for the calls it makes, headless Chrome opens it, the page types and clicks, and every check is read back
// as JSON over Chrome's DevTools socket.
// CONTROL runs break ONE thing each (a box far too wide / the free-vehicle rule ignored): the matching checks must FAIL there, so a pass means
// the checks can tell good from bad.
// Usage (from web/):  node scripts/check-driver-form.mjs     (CHROME_BIN overrides "google-chrome"; needs Node 22 for the built-in WebSocket)
// Local fallback when node_modules is not installed:  NQ_CHECK_BUNDLER=esbuild NQ_NODE_PATH=/dir/with/react-and-esbuild node scripts/check-driver-form.mjs
import { execFileSync, spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const chrome = process.env.CHROME_BIN || 'google-chrome';
console.log('browser:', execFileSync(chrome, ['--version'], { encoding: 'utf8' }).trim());

const out = mkdtempSync(join(tmpdir(), 'drv-check-'));
const entry = resolve('scripts/driver-form-harness.jsx');

if (process.env.NQ_CHECK_BUNDLER === 'esbuild') {
  // local only: esbuild instead of Vite, lucide-react replaced by a stub (only the icons the component draws)
  const base = process.env.NQ_NODE_PATH;
  if (!base) throw new Error('NQ_NODE_PATH must point to a node_modules folder with react, react-dom and esbuild');
  const { build } = await import(pathToFileURL(join(base, 'esbuild', 'lib', 'main.js')).href);
  const stub = join(out, 'lucide-stub.js');
  writeFileSync(stub, ['ArrowLeft', 'ArrowRight', 'BadgeCheck', 'Camera', 'CarFront', 'Check', 'ClipboardList', 'Copy', 'IdCard', 'KeyRound', 'LogOut', 'MapPin', 'Save', 'ShieldCheck', 'Smartphone', 'Trash2', 'UserRound', 'Users'].map((name) => `export const ${name} = () => null;`).join(' '));
  await build({
    entryPoints: [entry], bundle: true, format: 'iife', outfile: join(out, 'harness.js'), jsx: 'automatic', loader: { '.tsx': 'tsx', '.ts': 'ts', '.jsx': 'jsx' },
    nodePaths: [base], alias: { 'lucide-react': stub }, define: { 'process.env.NODE_ENV': '"production"' }, logLevel: 'warning',
  });
} else {
  const { build } = await import('vite');
  const react = (await import('@vitejs/plugin-react')).default;
  await build({
    configFile: false, logLevel: 'warn', plugins: [react()], define: { 'process.env.NODE_ENV': '"production"' },
    build: { outDir: out, emptyOutDir: true, minify: false, cssCodeSplit: false, lib: { entry, name: 'NuqatiDriverFormHarness', formats: ['iife'], fileName: () => 'harness.js' } },
  });
}
const files = readdirSync(out);
const styles = files.filter((name) => name.endsWith('.css'));
if (!files.includes('harness.js') || !styles.length) throw new Error(`the harness bundle is incomplete: ${files.join(', ')}`);
// The few rules of the dashboard that the page relies on (buttons, inputs): the harness has no other global CSS.
writeFileSync(join(out, 'index.html'), `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
${styles.map((name) => `<style>${readFileSync(join(out, name), 'utf8')}</style>`).join('\n')}
<style>
html,body{margin:0;background:#0b1620;color:#eaf4fa;font:14px system-ui,sans-serif}
.panel{border:1px solid #2b4256;border-radius:14px;padding:16px;background:#0f2233}
.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse}
th,td{padding:8px 10px;text-align:start;border-bottom:1px solid #22384a;vertical-align:top}
button{font:inherit;color:inherit;background:#1b3548;border:1px solid #365060;border-radius:8px;padding:8px 12px;cursor:pointer}
button.primary{background:#c3ec61;color:#0d1d2c}
.notice{border:1px solid #436f48;background:#213c30;border-radius:8px;padding:10px 12px;overflow-wrap:anywhere}
.empty{padding:20px;color:#aabfca}
</style></head>
<body><div id="root"></div><pre id="out" hidden></pre><script src="harness.js"></script></body></html>`);
const pageUrl = (hash) => `${pathToFileURL(join(out, 'index.html')).href}${hash ? `#${hash}` : ''}`;
const flags = ['--headless=new', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--no-first-run', '--no-default-browser-check', '--disable-extensions'];

async function run(label, size, hash = '') {
  const profile = mkdtempSync(join(tmpdir(), 'drv-chrome-'));
  const child = spawn(chrome, [...flags, `--window-size=${size}`, '--remote-debugging-port=0', `--user-data-dir=${profile}`, pageUrl(hash)], { stdio: ['ignore', 'ignore', 'pipe'] });
  let socket = null;
  try {
    const port = await new Promise((done, fail) => {
      const timer = setTimeout(() => fail(new Error('Chrome did not report its DevTools port')), 30000);
      child.stderr.on('data', (chunk) => { const found = /DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)\//.exec(String(chunk)); if (found) { clearTimeout(timer); done(Number(found[1])); } });
      child.on('exit', (code) => { clearTimeout(timer); fail(new Error(`Chrome stopped (${code})`)); });
    });
    let target = null;
    for (let i = 0; i < 100 && !target; i += 1) {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      target = list.find((item) => item.type === 'page' && item.url.startsWith('file:')) || null;
      if (!target) await new Promise((r) => setTimeout(r, 100));
    }
    if (!target) throw new Error('the page was not opened');
    socket = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((r, f) => { socket.addEventListener('open', r); socket.addEventListener('error', () => f(new Error('DevTools socket failed'))); });
    let counter = 0;
    const waiting = new Map();
    socket.addEventListener('message', (event) => { const msg = JSON.parse(event.data); if (msg.id && waiting.has(msg.id)) { waiting.get(msg.id)(msg); waiting.delete(msg.id); } });
    const evaluate = (expression) => new Promise((r) => { counter += 1; waiting.set(counter, r); socket.send(JSON.stringify({ id: counter, method: 'Runtime.evaluate', params: { expression, returnByValue: true } })); });
    const deadline = Date.now() + 120000;
    while (Date.now() < deadline) {
      const answer = await evaluate("(document.getElementById('out') || {}).textContent || ''");
      const value = answer.result && answer.result.result && answer.result.result.value;
      if (value) return JSON.parse(value);
      await new Promise((r) => setTimeout(r, 250));
    }
    const body = await evaluate('document.body.innerText.slice(0, 3000)');
    console.log(`FAIL [${label}] the page produced no result in time. Page text follows:`);
    console.log(body.result && body.result.result && body.result.result.value);
    return null;
  } finally {
    try { if (socket) socket.close(); } catch { /* already closed */ }
    child.kill('SIGKILL');
  }
}

let failures = 0;
const expect = (label, ok, detail = '') => {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}${detail ? ` (${detail})` : ''}`);
  if (!ok) failures += 1;
};

for (const [label, size] of [['desktop', '1280,800'], ['phone', '480,900']]) {
  console.log(`\n== ${label} ==`);
  const result = await run(label, size);
  if (!result) { failures += 1; continue; }
  console.log(`window ${result.width} x ${result.height}`);
  if (label === 'phone') expect('the window is narrow enough for the phone layout (< 720 px)', result.width < 720, `${result.width} px`);
  else expect('the window is wide enough for the desktop layout (>= 720 px)', result.width >= 720, `${result.width} px`);
  for (const item of result.results) expect(`[${label}] ${item.name}`, item.ok, item.ok ? '' : item.detail);
  expect(`[${label}] at least 60 checks ran`, result.results.length >= 60, `${result.results.length} checks`);
}

const controls = [
  ['wide', 'a box far too wide for the page', ['layout (add): every box and button is inside the page']],
  ['vehicles', 'the free-vehicle rule ignored (vehicles of other drivers can be chosen)', ['add: only free vehicles of this company can be chosen']],
];
for (const [hash, what, mustFail] of controls) {
  console.log(`\n== control: ${what} (these checks must fail) ==`);
  const control = await run(`control ${hash}`, '1280,800', hash);
  if (!control) { failures += 1; continue; }
  const failed = new Set(control.results.filter((item) => !item.ok).map((item) => item.name));
  for (const name of mustFail) expect(`control catches: ${name}`, failed.has(name));
  expect('control: the checks that do not depend on the broken part still pass', control.results.some((item) => item.ok && item.name.startsWith('add: one press sends one request')));
}

console.log(failures ? `\n${failures} check(s) failed` : '\nall checks passed');
process.exit(failures ? 1 : 0);
