// CI check (never part of the production image): the trips table and the trip dialog of Historical tracking (src/TripsTable.tsx and
// src/TripDialog.tsx) must work in a real browser: sorting, search, the three-dot menu, the dialog with the trip's facts beside the map
// (stacked on a phone), the timeline in time order, moving between trips, loading / failed / no-GPS states, comparing trips, the
// replay series, permissions, Esc / Tab / click-outside, focus going back, Arabic (right-to-left) and nothing sticking out.
// A page mounts the REAL components (scripts/trip-dialog-harness.jsx, bundled with the project's own Vite) against made-up trips,
// headless Chrome opens it, the page clicks and types, and every check is read back as JSON over Chrome's DevTools socket.
// CONTROL runs break ONE thing each (Esc swallowed / the map under the details / a tile too wide): the matching checks must FAIL
// there, so a pass means the checks can tell good from bad.
// Usage (from web/):  node scripts/check-trip-dialog.mjs     (CHROME_BIN overrides "google-chrome"; needs Node 22 for the built-in WebSocket)
// Local fallback when node_modules is not installed:  NQ_CHECK_BUNDLER=esbuild NQ_NODE_PATH=/dir/with/react-and-esbuild node scripts/check-trip-dialog.mjs
// Pictures for looking at the screen (not a check):    NQ_SCREENSHOT_DIR=/some/folder node scripts/check-trip-dialog.mjs
import { execFileSync, spawn } from 'node:child_process';
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const chrome = process.env.CHROME_BIN || 'google-chrome';
console.log('browser:', execFileSync(chrome, ['--version'], { encoding: 'utf8' }).trim());

const out = mkdtempSync(join(tmpdir(), 'trip-check-'));
const entry = resolve('scripts/trip-dialog-harness.jsx');

if (process.env.NQ_CHECK_BUNDLER === 'esbuild') {
  // local only: esbuild instead of Vite, lucide-react replaced by a stub with every icon the components import
  const base = process.env.NQ_NODE_PATH;
  if (!base) throw new Error('NQ_NODE_PATH must point to a node_modules folder with react, react-dom and esbuild');
  const { build } = await import(pathToFileURL(join(base, 'esbuild', 'lib', 'main.js')).href);
  const names = new Set();
  for (const file of ['TripDialog.tsx', 'TripsTable.tsx', 'RowMenu.tsx']) {
    for (const found of readFileSync(join('src', file), 'utf8').matchAll(/import\s*\{([^}]*)\}\s*from\s*'lucide-react'/g)) found[1].split(',').map((s) => s.trim()).filter(Boolean).forEach((n) => names.add(n));
  }
  const stub = join(out, 'lucide-stub.js');
  writeFileSync(stub, [...names].map((n) => `export const ${n} = () => null;`).join('\n'));
  await build({
    entryPoints: [entry], bundle: true, format: 'iife', outfile: join(out, 'harness.js'), jsx: 'automatic', loader: { '.tsx': 'tsx', '.ts': 'ts', '.jsx': 'jsx' },
    nodePaths: [base], alias: { 'lucide-react': stub }, define: { 'process.env.NODE_ENV': '"production"', 'import.meta.env': '{}' }, logLevel: 'warning',
  });
} else {
  const { build } = await import('vite');
  const react = (await import('@vitejs/plugin-react')).default;
  await build({
    configFile: false, logLevel: 'warn', plugins: [react()], define: { 'process.env.NODE_ENV': '"production"' },
    build: { outDir: out, emptyOutDir: true, minify: false, cssCodeSplit: false, lib: { entry, name: 'NuqatiTripDialogHarness', formats: ['iife'], fileName: () => 'harness.js' } },
  });
}
const files = readdirSync(out);
const styles = files.filter((name) => name.endsWith('.css'));
if (!files.includes('harness.js') || !styles.length) throw new Error(`the harness bundle is incomplete: ${files.join(', ')}`);
// The few rules of the dashboard that the screens rely on (buttons, table wrap): the harness has no other global CSS.
writeFileSync(join(out, 'index.html'), `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
${styles.map((name) => `<style>${readFileSync(join(out, name), 'utf8')}</style>`).join('\n')}
<style>
*{box-sizing:border-box}
html,body{margin:0;background:#0b1620;color:#eaf4fa;font:14px system-ui,sans-serif}
#root{padding:16px}
button{font:inherit;color:inherit;background:#1b3548;border:1px solid #365060;border-radius:8px;padding:8px 12px;cursor:pointer}
button.primary{background:#c3ec61;color:#0d1d2c}
button:disabled{opacity:.45;cursor:default}
.nuqati-violation-count{display:inline-block;min-width:22px;text-align:center;border-radius:999px;background:#22394a;padding:1px 7px}
.nuqati-violation-count.is-alert{background:#5a2328;color:#ffd0d0}
.nuqati-trip-status{border-radius:999px;padding:2px 8px;background:#22394a;font-size:12px}
</style></head>
<body><div id="root"></div><pre id="out" hidden></pre><script src="harness.js"></script></body></html>`);
const pageUrl = (hash) => `${pathToFileURL(join(out, 'index.html')).href}${hash ? `#${hash}` : ''}`;
const flags = ['--headless=new', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--no-first-run', '--no-default-browser-check', '--disable-extensions'];

async function run(label, size, hash = '', shotsDir = '') {
  const profile = mkdtempSync(join(tmpdir(), 'trip-chrome-'));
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
    const send = (method, params = {}) => new Promise((r) => { counter += 1; waiting.set(counter, r); socket.send(JSON.stringify({ id: counter, method, params })); });
    const evaluate = (expression) => send('Runtime.evaluate', { expression, returnByValue: true });
    const deadline = Date.now() + 240000;
    let lastStage = '';
    while (Date.now() < deadline) {
      if (shotsDir) {
        // picture mode: at every named stage of the page, save a screenshot, then let the page go on
        const stage = ((await evaluate('window.__stage || ""')).result || {}).result;
        if (stage && stage.value && stage.value !== lastStage) {
          lastStage = stage.value;
          const shot = await send('Page.captureScreenshot', { format: 'png' });
          writeFileSync(join(shotsDir, `${label}-${lastStage}.png`), Buffer.from(shot.result.data, 'base64'));
          console.log(`picture: ${label}-${lastStage}.png`);
          await evaluate(`window.__resume = ${JSON.stringify(lastStage)}`);
        }
      }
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

const RUNS = [
  ['desktop', '1280,800', ''], ['phone', '480,900', ''],
  ['desktop-arabic', '1280,800', 'ar'], ['phone-arabic', '480,900', 'ar'],
  ['desktop-viewer', '1280,800', 'viewer'],
];

// NQ_SCREENSHOT_DIR=/some/folder: only take the pictures (one per stage) and stop. For looking at the screen, not a check.
if (process.env.NQ_SCREENSHOT_DIR) {
  const dir = resolve(process.env.NQ_SCREENSHOT_DIR);
  mkdirSync(dir, { recursive: true });
  for (const [label, size, hash] of RUNS.slice(0, 4)) await run(label, size, hash ? `${hash},shots` : 'shots', dir);
  process.exit(0);
}

let failures = 0;
const expect = (label, ok, detail = '') => {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}${detail ? ` (${detail})` : ''}`);
  if (!ok) failures += 1;
};

for (const [label, size, hash] of RUNS) {
  console.log(`\n== ${label} ==`);
  const result = await run(label, size, hash);
  if (!result) { failures += 1; continue; }
  console.log(`window ${result.width} x ${result.height}`);
  if (label.startsWith('phone')) expect('the window is narrow enough for the phone layout (< 720 px)', result.width < 720, `${result.width} px`);
  else expect('the window is wide enough for the desktop layout (>= 720 px)', result.width >= 720, `${result.width} px`);
  for (const item of result.results) expect(`[${label}] ${item.name}`, item.ok, item.ok ? '' : item.detail);
  expect(`[${label}] at least 55 checks ran`, result.results.length >= 55, `${result.results.length} checks`);
}

const controls = [
  ['escape', 'Esc swallowed before the window sees it', ['close: Esc closes the window']],
  ['stack', 'the map put under the details instead of beside them', ['desktop: the map is beside the details (on the right)', 'desktop: the map is the wider part and tall']],
  ['overflow', 'a tile that is too wide', ['layout: nothing sticks out of the window sideways']],
];
for (const [hash, what, mustFail] of controls) {
  console.log(`\n== control: ${what} (these checks must fail) ==`);
  const control = await run(`control ${hash}`, '1280,800', hash);
  if (!control) { failures += 1; continue; }
  const failed = new Set(control.results.filter((item) => !item.ok).map((item) => item.name));
  for (const name of mustFail) expect(`control catches: ${name}`, failed.has(name));
  expect('control: the checks that do not depend on the broken part still pass', control.results.some((item) => item.ok && item.name.startsWith('tiles: duration')) && control.results.some((item) => item.ok && item.name.startsWith('sort: Distance')));
}

console.log(failures ? `\n${failures} check(s) failed` : '\nall checks passed');
process.exit(failures ? 1 : 0);
