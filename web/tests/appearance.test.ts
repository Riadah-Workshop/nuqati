// The dashboard's appearance: current style, Day, or Auto with the device.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { APPEARANCES, APPEARANCE_KEY, appearanceLabel, appearanceName, lookOf, nextAppearance, readAppearance } from '../src/appearanceUi.ts';

test('the current style is the default, and only a known choice is read', () => {
  assert.deepEqual(APPEARANCES, ['current', 'day', 'night', 'auto']);
  assert.deepEqual([undefined, null, '', 'dusk', 'current', 'day', 'night', 'auto'].map(readAppearance), ['current', 'current', 'current', 'current', 'current', 'day', 'night', 'auto']);
  assert.equal(APPEARANCE_KEY, 'nuqati.appearance');
});

test('Auto is Day while the device is light and Night while it is dark; the fixed styles never move', () => {
  assert.deepEqual([lookOf('auto', true), lookOf('auto', false)], ['day', 'night']);
  assert.deepEqual([lookOf('day', false), lookOf('current', true), lookOf('night', true)], ['day', 'current', 'night']);
});

test('the menu item moves through the four and says where it is, in both languages', () => {
  assert.deepEqual(['current', 'day', 'night', 'auto'].map(a => nextAppearance(a as any)), ['day', 'night', 'auto', 'current']);
  assert.equal(appearanceLabel('night', 'en'), 'Appearance: Night');
  assert.equal(appearanceLabel('current', 'en'), 'Appearance: Current style');
  assert.equal(appearanceLabel('auto', 'en'), 'Appearance: Auto (day and night)');
  for (const a of APPEARANCES) assert.notEqual(appearanceName(a, 'en'), appearanceName(a, 'ar'));
});

test('Day keeps photos, maps, emoji and QR codes in their true colours and never touches printing', () => {
  const css = readFileSync(new URL('../src/appearance.css', import.meta.url), 'utf8');
  assert.match(css, /^@media screen\{/m);
  for (const kept of [' img,', ' video,', ' canvas,', ' .leaflet-container,', ' .nq-nav-emoji,', ' svg[data-qr-version],']) assert.ok(css.includes('html[data-nq-appearance="day"]' + kept), kept);
  assert.ok(css.includes('html[data-nq-appearance="day"] .leaflet-container img,'));      // not turned twice
  const rules = css.replace(/\/\*[\s\S]*?\*\//g, '').split('\n').map(line => line.trim()).filter(line => line && line !== '@media screen{' && line !== '}');
  for (const rule of rules) assert.ok(/^html\[data-nq-appearance="(day|night)"\]/.test(rule), rule);       // nothing here touches the current style
  assert.ok(css.includes('html[data-nq-appearance="night"]{filter:brightness('));                          // Night: dimmer and warmer
});

test('the choice is in the account menu, is remembered, and is set before sign-in too', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.ok(app.includes("{id:'appearance',label:appearanceLabel(appearance,lang),"));
  assert.ok(app.includes('localStorage.setItem(APPEARANCE_KEY,next)'));
  assert.ok(app.includes("document.documentElement.dataset.nqAppearance=lookOf(appearance,"));
  assert.ok(app.includes("window.matchMedia('(prefers-color-scheme: light)')"));
  assert.ok(app.indexOf('dataset.nqAppearance=') < app.indexOf('if(!token || !me) return'));
  assert.ok(readFileSync(new URL('../src/main.tsx', import.meta.url), 'utf8').includes("import './appearance.css';"));
});
