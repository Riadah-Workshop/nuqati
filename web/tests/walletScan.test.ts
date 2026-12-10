// The wallet card on the Workshop Requests page: what the card shows, and the list of scans.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CARD_PARTS, canChoose, numberWarning, odometerText, partHelp, partName, readScans, readShow, sameShow, scanTime, serviceText, showBody, showSummary, withPart } from '../src/walletScanUi.ts';

test('the parts are the server\'s parts, each with a name and a line of help in both languages', () => {
  const server = readFileSync(new URL('../../backend/app/wallet_card_logic.py', import.meta.url), 'utf8');
  for (const part of CARD_PARTS) {
    assert.ok(server.includes(`'${part}': (`), part);
    assert.notEqual(partName(part, 'en'), partName(part, 'ar'));
    assert.notEqual(partHelp(part, 'en'), partHelp(part, 'ar'));
  }
  const block = server.slice(server.indexOf('CARD_FIELDS = {'), server.indexOf('CARD_FIELD_KEYS ='));
  assert.equal((block.match(/^    '[a-z]+': \(/gm) || []).length, CARD_PARTS.length);
});

test('everything is shown unless the server says a real false', () => {
  for (const nothing of [undefined, null, 'x', {}]) assert.ok(CARD_PARTS.every(part => readShow(nothing)[part]));
  const show = readShow({ awards: false, qr: 0, score: 'no' });
  assert.deepEqual([show.awards, show.qr, show.score], [false, true, true]);
  const hidden = withPart(readShow(null), 'qr', false);
  assert.equal(sameShow(hidden, readShow(null)), false);
  assert.deepEqual(showBody(hidden), { show: { score: true, vehicle: true, service: true, awards: true, qr: false } });
  assert.equal(showSummary(readShow(null), 'en'), 'The card shows everything.');
  assert.equal(showSummary(hidden, 'en'), 'Hidden: QR code for the workshop');
});

test('the company admin and the Super Admin choose; the others only look', () => {
  assert.deepEqual(['super_admin', 'company_admin', 'fleet_manager', 'workshop_staff', 'representative'].map(canChoose), [true, true, false, false, false]);
});

test('a scan is read safely and shown in Riyadh time', () => {
  const scans = readScans({ scans: [{ id: 7, scanned_at: '2026-12-10T21:30:00+00:00', company: 'A', plate: 'ABC 1234', vehicle: 'Hilux 2022',
    odometer_km: 45210.4, last_service: { kind: 'ENGINE_OIL', serviced_on: '2026-11-02' }, whatsapp: true }, null, { id: 'x' }, { id: 8 }] });
  assert.equal(scans.length, 2);
  assert.equal(scanTime(scans[0].scanned_at), '2026-12-11 00:30');
  assert.equal(odometerText(scans[0].odometer_km), '45,210 km');
  assert.equal(serviceText(scans[0]), 'Engine oil · 2026-11-02');
  assert.deepEqual([scans[1].plate, odometerText(scans[1].odometer_km), serviceText(scans[1]), scans[1].whatsapp, scanTime(scans[1].scanned_at)], ['', '—', '—', false, '']);
  assert.deepEqual(readScans(null), []);
});

test('a missing workshop number is said plainly', () => {
  assert.equal(numberWarning(true, 'en'), '');
  assert.match(numberWarning(false, 'en'), /Scans are recorded, but WhatsApp does not open/);
});

test('the page is on Workshop Requests, for one company', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /\{id:'wallet',en:'Wallet card',ar:'بطاقة المحفظة'\}/);
  assert.match(app, /assistanceSection==='wallet'&&<WalletCardDesk key=\{assistCompany\}/);
});
