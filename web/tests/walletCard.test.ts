// Apple Wallet card setup on the dashboard: the words and the small rules.
import test from 'node:test';
import assert from 'node:assert/strict';
import { APPLE_CERTIFICATES_URL, STEPS, certificateBody, daysLeft, expiryWarning, fromDataUrl, needsIntermediate, readStatus, statusLine } from '../src/walletCardUi.ts';

const ready = readStatus({ ready: true, source: 'dashboard', step: 'ready', has_request: true, problem: '',
  certificate: { pass_type_id: 'pass.sa.alriadah.nuqati.driver', team_id: 'ABCDE12345', expires_on: '2027-12-10' } });

test('whatever the server sends becomes a full status; nothing means "off, start with the request"', () => {
  for (const nothing of [undefined, null, 'x', 5, {}]) {
    const status = readStatus(nothing);
    assert.deepEqual([status.ready, status.step, status.has_request, status.certificate, status.source, status.problem], [false, 'request', false, null, null, '']);
  }
  assert.equal(readStatus({ step: 'certificate', has_request: true }).step, 'certificate');
  assert.equal(readStatus({ step: 'something' }).step, 'request');
});

test('one line says where the setup stands', () => {
  assert.equal(statusLine(readStatus({}), 'en'), 'Off. Drivers do not see the card yet.');
  assert.match(statusLine(readStatus({ step: 'certificate', has_request: true }), 'en'), /Waiting for Apple's certificate/);
  assert.equal(statusLine(ready, 'en'), 'On. pass.sa.alriadah.nuqati.driver · certificate valid until 2027-12-10');
  assert.equal(statusLine(readStatus({ ready: true, source: 'environment', step: 'ready' }), 'en'), 'On. Set up in the server settings.');
  assert.notEqual(statusLine(ready, 'ar'), statusLine(ready, 'en'));
});

test('a warning from 30 days before the certificate ends', () => {
  const day = (text: string) => new Date(text + 'T09:00:00Z');
  assert.equal(daysLeft('2027-12-10', day('2027-12-01')), 9);
  assert.equal(daysLeft('2027-12-10', day('2027-12-10')), 0);
  assert.equal(daysLeft(undefined, day('2027-12-01')), null);
  assert.equal(daysLeft('soon', day('2027-12-01')), null);
  assert.equal(expiryWarning(ready, day('2027-10-01'), 'en'), '');
  assert.match(expiryWarning(ready, day('2027-11-20'), 'en'), /ends in 20 days/);
  assert.match(expiryWarning(ready, day('2027-12-11'), 'en'), /has ended/);
  assert.equal(expiryWarning(readStatus({ ready: true, source: 'environment', step: 'ready' }), day('2027-12-11'), 'en'), '', 'a setup in the server settings is not ours to judge');
});

test('three steps in both languages, and what is sent', () => {
  assert.equal(STEPS.en.length, 3);
  assert.equal(STEPS.ar.length, 3);
  assert.match(STEPS.en[1], /Pass Type ID Certificate/);
  assert.ok(APPLE_CERTIFICATES_URL.startsWith('https://developer.apple.com/'));
  assert.equal(fromDataUrl('data:application/x-x509-ca-cert;base64,QUJD'), 'QUJD');
  assert.equal(fromDataUrl('QUJD'), 'QUJD');
  assert.deepEqual(certificateBody('QUJD'), { certificate_base64: 'QUJD' });
  assert.deepEqual(certificateBody('QUJD', 'REVG'), { certificate_base64: 'QUJD', intermediate_base64: 'REVG' });
  assert.ok(needsIntermediate("Error: The server could not fetch Apple's intermediate certificate. Download ..."));
  assert.ok(!needsIntermediate('This certificate was not made from the last signing request created here.'));
});
