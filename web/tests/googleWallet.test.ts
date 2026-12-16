// Setting up the Google Wallet card (Android) from the dashboard.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { GOOGLE_STEPS, googleFormProblem, googleSetupBody, googleStatusLine, readGoogleStatus } from '../src/googleWalletUi.ts';

const KEY = JSON.stringify({ type: 'service_account', client_email: 'x@p.iam.gserviceaccount.com', private_key: 'made up' });

test('the status is read safely and said in one line', () => {
  assert.deepEqual(readGoogleStatus(null), { ready: false, problem: '', logo: true, setup: null });
  const on = readGoogleStatus({ ready: true, problem: '', logo: false, setup: { issuer_id: '3388000000012345678', client_email: 'x@p.iam.gserviceaccount.com', private_key: 'never' } });
  assert.deepEqual(on.setup, { issuer_id: '3388000000012345678', client_email: 'x@p.iam.gserviceaccount.com' });   // nothing else is kept on the page
  assert.equal(googleStatusLine(on, 'en'), 'On. Issuer 3388000000012345678');
  assert.equal(googleStatusLine(readGoogleStatus({ setup: { issuer_id: '1' }, problem: 'x' }), 'en'), 'Needs attention.');
  assert.match(googleStatusLine(readGoogleStatus({}), 'en'), /^Off\./);
});

test('a wrong number or file is caught before anything is sent', () => {
  assert.equal(googleFormProblem('3388 0000 0001 2345678', KEY, 'en'), '');
  assert.match(googleFormProblem('BCR2DN4T', KEY, 'en'), /Issuer ID/);
  assert.match(googleFormProblem('3388000000012345678', '', 'en'), /key file/);
  assert.match(googleFormProblem('3388000000012345678', 'hello', 'en'), /not a service account key file/);
  assert.match(googleFormProblem('3388000000012345678', JSON.stringify({ type: 'authorized_user' }), 'en'), /not a service account key file/);
  assert.match(googleFormProblem('3388000000012345678', 'x'.repeat(20001), 'en'), /too large/);
  assert.deepEqual(googleSetupBody(' 3388 0000 0001 2345678 ', KEY), { issuer_id: '3388000000012345678', key_file: KEY });
  assert.notEqual(googleFormProblem('1', KEY, 'ar'), googleFormProblem('1', KEY, 'en'));
});

test('the steps are the same five in both languages', () => {
  assert.equal(GOOGLE_STEPS.en.length, 5);
  assert.equal(GOOGLE_STEPS.ar.length, 5);
  assert.match(GOOGLE_STEPS.en[4], /publishing access/);
});

test('the panel is on the Companies page beside the Apple one and never keeps the key after saving', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  // December 2026: both live on Companies → Wallet cards (WalletSettings.tsx), open as a settings page, each reporting its state
  assert.match(app, /companiesView==='wallet'\?<>\{companiesTabs\}<WalletSettings lang=\{lang\} request=\{request\}/);
  const settings = readFileSync(new URL('../src/WalletSettings.tsx', import.meta.url), 'utf8');
  assert.match(settings, /<WalletCardSetup lang=\{lang\} request=\{request\} page onStatus=\{setApple\}\/>/);
  assert.match(settings, /<GoogleWalletSetup lang=\{lang\} request=\{request\} page onStatus=\{setGoogle\}\/>/);
  const panel = readFileSync(new URL('../src/GoogleWalletSetup.tsx', import.meta.url), 'utf8');
  assert.ok(panel.includes("setKeyFile(''); setFileName(''); setIssuerId('');"));
  assert.ok(panel.includes("const PATH = '/api/v1/admin/wallet-card/google';"));
  assert.equal(panel.includes('localStorage'), false);
  assert.equal(panel.includes('console.log'), false);
});
