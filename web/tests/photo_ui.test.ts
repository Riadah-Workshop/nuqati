// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/photoUi.ts (the rules of the driver photo and the vehicle photo: how a picture is made smaller, what is refused and what the
// person reads), which has no imports on purpose.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ACCEPT, MAX_INPUT_BYTES, MAX_PHOTO_BYTES, MAX_SIDE_PIXELS, MIN_SIDE_PIXELS, SHRINK_ATTEMPTS, TARGET_PHOTO_BYTES, fileProblem, formatSize, isPicture, photoPath,
  photoPlan, photoWords, serverReason, sizeProblem, type PhotoKind,
} from '../src/photoUi.ts';

const KINDS: PhotoKind[] = ['drivers', 'vehicles'];

test('the limits are the server\'s, with room to spare', () => {
  assert.equal(MAX_PHOTO_BYTES, 600_000);
  assert.ok(TARGET_PHOTO_BYTES < MAX_PHOTO_BYTES && TARGET_PHOTO_BYTES >= 300_000, 'the browser aims below the server limit');
  assert.equal(MIN_SIDE_PIXELS, 32);
  assert.equal(MAX_SIDE_PIXELS, 4096);
  assert.equal(ACCEPT, 'image/jpeg,image/png');
  assert.ok(MAX_INPUT_BYTES >= 20_000_000, 'a modern phone photo is picked without a fuss');
  assert.equal(SHRINK_ATTEMPTS, 6);
});

test('a driver photo is the biggest centred square, at most 512 pixels', () => {
  const landscape = photoPlan('drivers', 4000, 3000, 0);
  assert.deepEqual([landscape.sx, landscape.sy, landscape.sw, landscape.sh], [500, 0, 3000, 3000], 'cut equally from both sides');
  assert.deepEqual([landscape.width, landscape.height], [512, 512]);
  const portrait = photoPlan('drivers', 3000, 4000, 0);
  assert.deepEqual([portrait.sx, portrait.sy, portrait.sw, portrait.sh], [0, 500, 3000, 3000]);
  const odd = photoPlan('drivers', 1001, 800, 0);
  assert.deepEqual([odd.sx, odd.sy, odd.sw, odd.sh], [100, 0, 800, 800]);
  assert.deepEqual([odd.width, odd.height], [512, 512]);
});

test('a vehicle photo keeps its whole picture and its shape, at most 1280 pixels on the long side', () => {
  const wide = photoPlan('vehicles', 4000, 3000, 0);
  assert.deepEqual([wide.sx, wide.sy, wide.sw, wide.sh], [0, 0, 4000, 3000]);
  assert.deepEqual([wide.width, wide.height], [1280, 960]);
  const tall = photoPlan('vehicles', 3000, 4000, 0);
  assert.deepEqual([tall.width, tall.height], [960, 1280]);
  const cinema = photoPlan('vehicles', 5000, 2000, 0);
  assert.deepEqual([cinema.width, cinema.height], [1280, 512]);
});

test('a small picture is never made bigger', () => {
  for (const kind of KINDS) {
    for (let attempt = 0; attempt < SHRINK_ATTEMPTS; attempt += 1) {
      const plan = photoPlan(kind, 200, 150, attempt);
      assert.ok(plan.width <= 200 && plan.height <= 150, `${kind} attempt ${attempt}: ${plan.width}x${plan.height}`);
    }
  }
  assert.deepEqual([photoPlan('vehicles', 640, 480, 0).width, photoPlan('vehicles', 640, 480, 0).height], [640, 480]);
  assert.deepEqual([photoPlan('drivers', 300, 300, 0).width, photoPlan('drivers', 300, 300, 0).height], [300, 300]);
});

test('every next attempt is smaller or lower in quality, never bigger, and the last one is still a usable picture', () => {
  for (const kind of KINDS) {
    let last = photoPlan(kind, 4000, 3000, 0);
    for (let attempt = 1; attempt < SHRINK_ATTEMPTS; attempt += 1) {
      const plan = photoPlan(kind, 4000, 3000, attempt);
      assert.ok(plan.width <= last.width && plan.height <= last.height && plan.quality < last.quality, `${kind} attempt ${attempt}`);
      last = plan;
    }
    assert.ok(Math.min(last.width, last.height) >= 200 && last.quality >= 0.5, `${kind}: the last try is ${last.width}x${last.height} at ${last.quality}`);
  }
});

test('an attempt number outside the range is held inside it', () => {
  for (const kind of KINDS) {
    assert.deepEqual(photoPlan(kind, 4000, 3000, -3), photoPlan(kind, 4000, 3000, 0));
    assert.deepEqual(photoPlan(kind, 4000, 3000, 99), photoPlan(kind, 4000, 3000, SHRINK_ATTEMPTS - 1));
    assert.deepEqual(photoPlan(kind, 4000, 3000, 1.9), photoPlan(kind, 4000, 3000, 1));
  }
});

test('a plan never asks for a zero size and the kept part is always inside the picture', () => {
  for (const kind of KINDS) {
    for (const [w, h] of [[32, 32], [33, 5000], [5000, 33], [4096, 4096], [1, 1]]) {
      for (let attempt = 0; attempt < SHRINK_ATTEMPTS; attempt += 1) {
        const plan = photoPlan(kind, w, h, attempt);
        assert.ok(plan.width >= 1 && plan.height >= 1 && Number.isInteger(plan.width) && Number.isInteger(plan.height), `${kind} ${w}x${h}`);
        assert.ok(plan.sx >= 0 && plan.sy >= 0 && plan.sx + plan.sw <= w && plan.sy + plan.sh <= h, `${kind} ${w}x${h}: the kept part leaves the picture`);
        assert.ok(plan.quality > 0 && plan.quality < 1);
      }
    }
  }
});

test('a file is refused before anything is read when it is not a JPEG or PNG, is empty or is huge', () => {
  const file = (type: string, size: number, name = 'me.jpg') => ({ name, type, size });
  assert.equal(fileProblem(file('image/jpeg', 3_000_000), 'en'), '');
  assert.equal(fileProblem(file('image/png', 12_000_000, 'car.png'), 'ar'), '');
  assert.equal(fileProblem(file('image/jpeg', MAX_INPUT_BYTES), 'en'), '', 'exactly the limit is still tried');
  assert.match(fileProblem(file('image/gif', 1000, 'a.gif'), 'en'), /"a\.gif": this type is not accepted/);
  assert.match(fileProblem(file('application/pdf', 1000, 'a.pdf'), 'en'), /JPEG or PNG/);
  assert.match(fileProblem(file('', 1000, 'a'), 'en'), /not accepted/);
  assert.match(fileProblem(file('image/jpeg', 0), 'en'), /empty/);
  assert.match(fileProblem(file('image/jpeg', MAX_INPUT_BYTES + 1), 'en'), /too large/);
  assert.match(fileProblem(file('image/gif', 1000, 'a.gif'), 'ar'), /«a\.gif»: النوع غير مقبول/);
  assert.match(fileProblem(file('image/jpeg', 0), 'ar'), /فارغ/);
  assert.match(fileProblem(file('image/jpeg', MAX_INPUT_BYTES + 1), 'ar'), /كبير جداً/);
  assert.ok(isPicture('image/jpeg') && isPicture('image/png') && !isPicture('image/webp') && !isPicture('image/heic'));
});

test('a picture smaller than 32 pixels on a side is refused in words', () => {
  assert.equal(sizeProblem(32, 32, 'en'), '');
  assert.equal(sizeProblem(4000, 3000, 'ar'), '');
  assert.match(sizeProblem(31, 500, 'en'), /at least 32 pixels/);
  assert.match(sizeProblem(500, 10, 'en'), /too small/);
  assert.match(sizeProblem(31, 500, 'ar'), /32 بكسل/);
});

test('sizes are written plainly', () => {
  assert.equal(formatSize(999), '999 B');
  assert.equal(formatSize(1000), '1 KB');
  assert.equal(formatSize(450_400), '450 KB');
  assert.equal(formatSize(30_000_000), '30.0 MB');
});

test('every text exists in English and Arabic, for both kinds and both modes, and nothing is empty', () => {
  for (const kind of KINDS) {
    for (const creating of [false, true]) {
      for (const lang of ['en', 'ar'] as const) {
        const words = photoWords(kind, lang, creating);
        for (const [name, value] of Object.entries(words)) {
          if (name === 'alt') continue;
          assert.ok(typeof value === 'string' && value.trim().length > 3, `${kind}/${lang}/${creating}: ${name}`);
        }
        assert.ok(words.alt('x').includes('x') && words.alt('').length > 3);
      }
      const en = photoWords(kind, 'en', creating), ar = photoWords(kind, 'ar', creating);
      for (const name of Object.keys(en) as (keyof typeof en)[]) {
        if (name === 'alt') continue;
        assert.notEqual(en[name], ar[name], `${kind}: "${name}" is the same in both languages`);
      }
      assert.match(ar.title, /[؀-ۿ]/);
      assert.doesNotMatch(en.title, /[؀-ۿ]/);
    }
  }
});

test('adding says the photo waits for the record, editing says it is saved at once, and each names its own kind', () => {
  assert.match(photoWords('drivers', 'en', true).hint, /saved when you add the driver/);
  assert.match(photoWords('vehicles', 'en', true).hint, /saved when you add the vehicle/);
  assert.match(photoWords('drivers', 'en', false).hint, /saved as soon as you choose it/);
  assert.match(photoWords('vehicles', 'ar', true).hint, /عند إضافة المركبة/);
  assert.match(photoWords('drivers', 'ar', true).hint, /عند إضافة السائق/);
  assert.match(photoWords('drivers', 'ar', false).hint, /فور اختيارها/);
  assert.equal(photoWords('drivers', 'en', false).title, 'Driver photo');
  assert.equal(photoWords('vehicles', 'en', false).title, 'Vehicle photo');
  assert.equal(photoWords('drivers', 'en', false).alt('Ali Hassan'), 'Driver photo: Ali Hassan');
  assert.match(photoWords('drivers', 'en', false).confirmRemove, /driver/);
  assert.match(photoWords('vehicles', 'en', false).confirmRemove, /vehicle/);
});

test('the server\'s reason is shown when it has one', () => {
  assert.equal(serverReason('The photo must be under 600 KB; choose a smaller picture', 'x'), 'The photo must be under 600 KB; choose a smaller picture');
  assert.equal(serverReason('  Driver not found ', 'x'), 'Driver not found');
  assert.equal(serverReason([{ msg: 'String should have at most 800004 characters', loc: ['body'] }], 'x'), 'String should have at most 800004 characters');
  for (const odd of [undefined, null, '', '   ', 42, [], [{}], {}]) assert.equal(serverReason(odd, 'fallback'), 'fallback');
});

test('the addresses are the server\'s', () => {
  assert.equal(photoPath('drivers', 7), '/api/v1/drivers/7/photo');
  assert.equal(photoPath('vehicles', 12, '/info'), '/api/v1/vehicles/12/photo/info');
});
