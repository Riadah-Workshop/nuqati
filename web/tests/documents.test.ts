// Documents and cleaning (src/documentsUi.ts): run with `node --experimental-strip-types --test tests/*.test.ts`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { countByStatus, fileProblem, fitSize, kindText, needsAttention, rateClass, rateText, scanText, statusText, visibleSubjects, type DocItem, type DocSubject } from '../src/documentsUi.ts';

const item = (change: Partial<DocItem> = {}): DocItem => ({ kind: 'mvpi', status: 'valid', expires_on: '2027-06-01', days_left: 176, has_photo: true, by_driver: false, updated_at: '2026-12-07T08:00:00+00:00', ...change });
const subject = (id: number, name: string, items: DocItem[], note = ''): DocSubject => ({ id, name, note, items });

test('each document has a name in both languages', () => {
  assert.equal(kindText('mvpi', 'en'), 'Periodic inspection (MVPI)');
  assert.equal(kindText('registration', 'ar'), 'رخصة سير المركبة (الاستمارة)');
  assert.equal(kindText('licence', 'en'), 'Driving licence');
  assert.equal(kindText('iqama', 'en'), 'Iqama / ID');
  assert.equal(kindText('passport', 'en'), 'passport');
});

test('the state is said in days', () => {
  assert.equal(statusText(item(), 'en'), 'Valid');
  assert.equal(statusText(item({ status: 'missing', expires_on: null, days_left: null }), 'en'), 'Missing');
  assert.equal(statusText(item({ status: 'no_date', expires_on: null, days_left: null }), 'en'), 'No expiry date');
  assert.equal(statusText(item({ status: 'expired', days_left: -12 }), 'en'), 'Expired 12 days ago');
  assert.equal(statusText(item({ status: 'expiring', days_left: 9 }), 'en'), 'Expires in 9 days');
  assert.equal(statusText(item({ status: 'expiring', days_left: 0 }), 'en'), 'Expires today');
  assert.equal(statusText(item({ status: 'expired', days_left: -3 }), 'ar'), 'منتهٍ منذ 3 يوم');
});

test('the most urgent come first, and the list can be cut to what needs doing', () => {
  const list = [
    subject(1, 'ABC 100', [item(), item({ kind: 'insurance' })]),
    subject(2, 'ABC 200', [item({ status: 'expiring', days_left: 5 })]),
    subject(3, 'ABC 300', [item({ status: 'expired', days_left: -2 })], 'Toyota Coaster'),
    subject(4, 'ABC 400', [item({ status: 'missing', days_left: null })]),
  ];
  assert.deepEqual(visibleSubjects(list, '', false).map((s) => s.id), [3, 2, 4, 1]);
  assert.deepEqual(visibleSubjects(list, '', true).map((s) => s.id), [3, 2, 4]);
  assert.deepEqual(visibleSubjects(list, 'coaster', false).map((s) => s.id), [3]);
  assert.deepEqual(visibleSubjects(list, 'abc 2', false).map((s) => s.id), [2]);
  assert.equal(needsAttention(item()), false);
  assert.deepEqual(countByStatus(list), { missing: 1, no_date: 0, expired: 1, expiring: 1, valid: 2 });
});

test('a chosen file: pictures and PDFs only, a PDF under 950 KB', () => {
  assert.equal(fileProblem('image/jpeg', 6 * 1024 * 1024, 'en'), '', 'a phone photo is made smaller before sending');
  assert.equal(fileProblem('application/pdf', 400 * 1024, 'en'), '');
  assert.match(fileProblem('application/pdf', 2 * 1024 * 1024, 'en'), /under 950 KB/);
  assert.match(fileProblem('video/mp4', 1000, 'en'), /JPEG or PNG/);
  assert.match(fileProblem('image/png', 30 * 1024 * 1024, 'en'), /too large/);
});

test('a picture is fitted to the limit and never enlarged', () => {
  assert.deepEqual(fitSize(4000, 3000, 1600), { width: 1600, height: 1200 });
  assert.deepEqual(fitSize(3000, 4000, 1600), { width: 1200, height: 1600 });
  assert.deepEqual(fitSize(800, 600, 1600), { width: 800, height: 600 });
});

test('the cleaning rate is shown as a percentage with a colour class', () => {
  assert.equal(rateText(100, 'en'), '100%');
  assert.equal(rateText(null, 'en'), 'No driving');
  assert.equal(rateClass(95), 'is-good');
  assert.equal(rateClass(70), 'is-mid');
  assert.equal(rateClass(20), 'is-low');
  assert.equal(rateClass(null), 'is-none');
});

test('scan only (18 December 2026): who keeps each document up to date, in a few words', () => {
  const base: DocItem = { kind: 'iqama', status: 'valid', expires_on: '2028-01-01', days_left: 400, has_photo: false, by_driver: true, updated_at: null };
  assert.equal(scanText({ ...base, kind: 'insurance', driver_scans: false }, 'en'), 'added by a manager');
  assert.equal(scanText({ ...base, rescan_requested: true }, 'en'), 'waiting for the driver to scan again');
  assert.equal(scanText({ ...base, status: 'no_date', has_photo: true }, 'en'), 'scanned by the driver: set the expiry date');
  assert.equal(scanText({ ...base, status: 'expiring', can_scan: true }, 'en'), 'the driver can scan it now');
  assert.equal(scanText(base, 'en'), 'scanned by the driver');
  assert.equal(scanText({ ...base, by_driver: false }, 'ar'), 'أضافه المدير');
});
