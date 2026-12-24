import test from 'node:test';
import assert from 'node:assert/strict';
import { APP_STORE_URL, PLAY_STORE_URL, qrTarget, storeLinks } from '../src/appStores.ts';
import { encodeQr } from '../src/qrEncoder.ts';

test('the App Store address is Nuqati Driver, with no country so each visitor gets his own store', () => {
  assert.equal(APP_STORE_URL, 'https://apps.apple.com/app/nuqati-driver/id6841473821');
  assert.equal(qrTarget(), APP_STORE_URL);
  assert.ok(encodeQr(APP_STORE_URL), 'the address fits a QR code');
});

test('a store without an address says "Coming soon" and is never a link', () => {
  const [apple, google] = storeLinks('en', APP_STORE_URL, '');
  assert.deepEqual([apple.store, apple.href, apple.note], ['apple', APP_STORE_URL, '']);
  assert.deepEqual([google.store, google.href, google.note], ['google', null, 'Coming soon']);
  assert.equal(storeLinks('ar', APP_STORE_URL, '')[1].note, 'قريباً');
  assert.equal(storeLinks('ar')[0].label, 'آيفون: App Store');
});

test('Google Play becomes a link once its address is set, and nothing but the two stores is accepted', () => {
  const play = 'https://play.google.com/store/apps/details?id=example.app';
  assert.equal(storeLinks('en', APP_STORE_URL, play)[1].href, play);
  assert.equal(storeLinks('en', 'https://example.com/app', 'javascript:alert(1)')[0].href, null);
  assert.equal(storeLinks('en', APP_STORE_URL, 'http://play.google.com/store/apps/details?id=x')[1].href, null, 'https only');
  assert.equal(qrTarget('https://example.com/'), null);
});

test('Google Play stays off until the app is public there', () => {
  // The closed test must finish and Google must grant production access first; a link before that opens "not found".
  assert.ok(PLAY_STORE_URL === '' || PLAY_STORE_URL.startsWith('https://play.google.com/store/apps/details?id='));
});
