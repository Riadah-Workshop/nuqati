import test from 'node:test';
import assert from 'node:assert/strict';
import { createBody, distanceM, distanceText, mapAppLinks, platformOf, shareSecretFrom, stateText, whatsappUrl, ageText } from '../src/locationShareUi.ts';

test('the link page reads its secret from the address', () => {
  assert.equal(shareSecretFrom('/share/abcdefghijklmnopqrstuvwxyz012345'), 'abcdefghijklmnopqrstuvwxyz012345');
  assert.equal(shareSecretFrom('/share/short'), null);
  assert.equal(shareSecretFrom('/share/../etc/passwd-aaaaaaaaaaaaaaaa'), null);
  assert.equal(shareSecretFrom('/vehicles'), null);
});

test('a new link: duration, what it shows, note', () => {
  assert.deepEqual(createBody('4', false, false, '  ', 7), { vehicle_id: 7, hours: 4, until_trip_end: false, show_driver: false, show_speed: false, note: null });
  assert.deepEqual(createBody('trip', true, true, 'Customer', 7), { vehicle_id: 7, hours: null, until_trip_end: true, show_driver: true, show_speed: true, note: 'Customer' });
});

test('map apps: Google Maps everywhere, Apple Maps on iPhone, every map app (Hudhud) on Android', () => {
  assert.deepEqual(mapAppLinks(24.7, 46.6, '6200', 'other', 'en').map(l => l.key), ['google']);
  assert.deepEqual(mapAppLinks(24.7, 46.6, '6200', 'ios', 'en').map(l => l.key), ['google', 'apple']);
  const android = mapAppLinks(24.7, 46.6, '6200 RSA', 'android', 'ar');
  assert.equal(android[1].href, 'geo:24.700000,46.600000?q=24.700000,46.600000(6200%20RSA)');
  assert.match(android[1].label, /هدهد/);
  assert.equal(android[0].href, 'https://www.google.com/maps/dir/?api=1&destination=24.700000,46.600000');
  assert.equal(platformOf('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)'), 'ios');
  assert.equal(platformOf('Mozilla/5.0 (Linux; Android 15)'), 'android');
});

test('distance, age and words', () => {
  const d = distanceM({ latitude: 24.7, longitude: 46.6 }, { latitude: 24.71, longitude: 46.6 });
  assert.ok(d > 1100 && d < 1120);
  assert.equal(distanceText(d, 'en'), '1.1 km away');
  assert.equal(distanceText(347, 'ar'), 'على بعد 350 م');
  assert.equal(ageText(20, 'en'), 'updated just now');
  assert.equal(ageText(300, 'ar'), 'محدث قبل 5 دقيقة');
  assert.equal(stateText('stopped', 'ar'), 'أوقف');
  assert.equal(whatsappUrl('a b'), 'https://wa.me/?text=a%20b');
});
