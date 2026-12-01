// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/vehicleCatalog.ts (the make / model / year choices of the vehicle page and how they become the one stored text) and the
// generated lists in src/vehicleCatalogData.ts.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  MAX_CATALOG_YEAR, MAX_MAKE_MODEL, MAX_MAKE_OTHER, MAX_MODEL_OTHER, MIN_CATALOG_YEAR, OTHER, joinMakeModel, makesFor, modelsFor, reclass, splitMakeModel, tidy,
  withMake, withModel, yearOptions, type CatalogClass,
} from '../src/vehicleCatalog.ts';

const CLASSES: CatalogClass[] = ['LV', 'HV'];

test('the lists are big enough to be "all makes": over 140 light makes and 90 heavy makes, thousands of models', () => {
  const count = (cls: CatalogClass) => makesFor(cls).reduce((sum, make) => sum + modelsFor(cls, make).length, 0);
  assert.ok(makesFor('LV').length >= 140, `${makesFor('LV').length} light makes`);
  assert.ok(makesFor('HV').length >= 90, `${makesFor('HV').length} heavy makes`);
  assert.ok(count('LV') >= 2800, `${count('LV')} light models`);
  assert.ok(count('HV') >= 900, `${count('HV')} heavy models`);
});

test('the makes people in the Gulf fleets use are there, light ones as light and trucks and buses as heavy', () => {
  const light = ['Toyota', 'Hyundai', 'Kia', 'Nissan', 'Ford', 'Chevrolet', 'GMC', 'Honda', 'Mazda', 'Mitsubishi', 'Suzuki', 'Isuzu', 'Lexus', 'Mercedes-Benz', 'BMW', 'Audi',
    'Volkswagen', 'Land Rover', 'Jeep', 'Dodge', 'Ram', 'Cadillac', 'MG', 'Changan', 'Chery', 'Geely', 'Haval', 'BYD', 'GAC', 'JAC', 'Jetour', 'Tesla', 'Renault', 'Peugeot'];
  for (const make of light) assert.ok(makesFor('LV').includes(make), `${make} is a light make`);
  const heavy = ['Toyota', 'Hino', 'Isuzu', 'Mitsubishi Fuso', 'UD Trucks', 'Hyundai', 'Mercedes-Benz', 'Volvo', 'Scania', 'MAN', 'DAF', 'Iveco', 'Renault Trucks', 'Freightliner',
    'Kenworth', 'Peterbilt', 'Mack', 'International', 'Sinotruk', 'Shacman', 'FAW', 'Dongfeng', 'Foton', 'JAC', 'Yutong', 'Higer', 'King Long', 'Golden Dragon', 'Zhongtong',
    'Tata', 'Ashok Leyland', 'Setra', 'Neoplan', 'Irizar', 'Marcopolo', 'Temsa', 'Otokar', 'Blue Bird'];
  for (const make of heavy) assert.ok(makesFor('HV').includes(make), `${make} is a heavy make`);
  for (const make of ['Scania', 'Kenworth', 'Peterbilt', 'Sinotruk', 'Shacman', 'Yutong', 'Hino', 'Freightliner']) {
    assert.ok(!makesFor('LV').includes(make), `${make} is not offered for a light vehicle`);
  }
  for (const make of ['Ferrari', 'Lamborghini', 'Chery', 'Honda', 'Lexus', 'Suzuki']) assert.ok(!makesFor('HV').includes(make), `${make} is not offered for a heavy vehicle`);
});

test('well-known models are in the right list', () => {
  const light: [string, string][] = [['Toyota', 'Hilux'], ['Toyota', 'Land Cruiser'], ['Toyota', 'Camry'], ['Toyota', 'Corolla'], ['Hyundai', 'Accent'], ['Hyundai', 'Staria'],
    ['Nissan', 'Patrol'], ['Nissan', 'Sunny'], ['Kia', 'Sportage'], ['Ford', 'Explorer'], ['Chevrolet', 'Tahoe'], ['GMC', 'Yukon'], ['Mitsubishi', 'L200'], ['Isuzu', 'D-Max'],
    ['Mercedes-Benz', 'Sprinter'], ['Mercedes-Benz', 'E-Class'], ['BMW', '5 Series'], ['MG', 'ZS'], ['Changan', 'CS35 Plus'], ['Haval', 'H6'], ['Tesla', 'Model Y']];
  for (const [make, model] of light) assert.ok(modelsFor('LV', make).includes(model), `${make} ${model} (light)`);
  const heavy: [string, string][] = [['Toyota', 'Coaster'], ['Hino', '500 Series'], ['Isuzu', 'NPR'], ['Isuzu', 'FVR'], ['Mitsubishi Fuso', 'Canter'], ['Hyundai', 'Mighty'],
    ['Mercedes-Benz', 'Actros'], ['Volvo', 'FH'], ['Scania', 'R-Series'], ['MAN', 'TGX'], ['DAF', 'XF'], ['Iveco', 'Stralis'], ['Freightliner', 'Cascadia'], ['Kenworth', 'T680'],
    ['Sinotruk', 'HOWO'], ['Shacman', 'X3000'], ['Foton', 'Auman'], ['Yutong', 'ZK6122'], ['Tata', 'Prima'], ['Setra', 'S 516 HD']];
  for (const [make, model] of heavy) assert.ok(modelsFor('HV', make).includes(model), `${make} ${model} (heavy)`);
  assert.ok(!modelsFor('HV', 'Toyota').includes('Hilux'), 'a Hilux is a light vehicle');
  assert.deepEqual(modelsFor('LV', 'No Such Make'), []);
  assert.deepEqual(modelsFor('LV', 'constructor'), [], 'object keys that are not makes do not leak');
});

test('every make and model is a clean name that fits the 120 characters the server stores, with no duplicates', () => {
  for (const cls of CLASSES) {
    const makes = makesFor(cls);
    assert.equal(new Set(makes.map((m) => m.toLowerCase())).size, makes.length, `${cls}: a make twice`);
    for (const make of makes) {
      assert.ok(make.length > 0 && make === make.trim() && !/\s{2,}/.test(make) && !/[\u0000-\u001f]/.test(make), `${cls} make "${make}"`);
      assert.ok(make.length <= MAX_MAKE_OTHER, `${cls} make "${make}" is longer than the 50 a typed make may have`);
      const models = modelsFor(cls, make);
      assert.ok(models.length > 0, `${cls} ${make} has no models`);
      const folded = new Set<string>();
      for (const model of models) {
        assert.ok(model.length > 0 && model === model.trim() && !/\s{2,}/.test(model) && !/[\u0000-\u001f]/.test(model), `${cls} ${make} model "${model}"`);
        assert.ok(`${make} ${model}`.length <= MAX_MAKE_MODEL, `${cls} ${make} ${model} is longer than ${MAX_MAKE_MODEL}`);
        const key = model.toLowerCase().replace(/[\s\-.]/g, '');
        assert.ok(!folded.has(key), `${cls} ${make}: "${model}" is listed twice`);
        folded.add(key);
        assert.notEqual(model, OTHER);
      }
    }
  }
  assert.equal(MAX_MAKE_OTHER + 1 + MAX_MODEL_OTHER, MAX_MAKE_MODEL, 'a typed make and a typed model together always fit');
});

test('makes are listed A to Z and models in natural order, so a list can be scanned', () => {
  const key = (text: string) => text.normalize('NFKD').replace(/[^\x00-\x7f]/g, '').toLowerCase();
  const makes = makesFor('LV');
  const sorted = [...makes].sort((a, b) => key(a).localeCompare(key(b), 'en', { numeric: true }));
  assert.equal(makes[0], 'Abarth');
  assert.ok(makes.indexOf('Acura') < makes.indexOf('Toyota') && makes.indexOf('Toyota') < makes.indexOf('Zotye'));
  assert.deepEqual(makes.map(key).slice(0, 5), sorted.map(key).slice(0, 5));
  const bmw = modelsFor('LV', 'BMW');
  assert.ok(bmw.indexOf('2 Series') < bmw.indexOf('3 Series') && bmw.indexOf('3 Series') < bmw.indexOf('X1'), bmw.slice(0, 6).join(', '));
});

test('every make and model of both lists survives the trip to the stored text and back, and no two names can be confused', () => {
  for (const cls of CLASSES) {
    for (const make of makesFor(cls)) {
      assert.deepEqual(splitMakeModel(cls, joinMakeModel({ make, makeOther: '', model: '', modelOther: '' })), { make, makeOther: '', model: '', modelOther: '' }, `${cls} ${make}`);
      for (const model of modelsFor(cls, make)) {
        const parts = { make, makeOther: '', model, modelOther: '' };
        const stored = joinMakeModel(parts);
        assert.equal(stored, `${make} ${model}`);
        assert.deepEqual(splitMakeModel(cls, stored), parts, `${cls} ${stored}`);
      }
    }
  }
});

test('the year list is 2040 down to 1990; an older or newer year already stored stays as one more choice', () => {
  const years = yearOptions(null);
  assert.equal(years[0], 2040);
  assert.equal(years[years.length - 1], 1990);
  assert.equal(years.length, MAX_CATALOG_YEAR - MIN_CATALOG_YEAR + 1);
  assert.deepEqual(years.slice(0, 3), [2040, 2039, 2038]);
  assert.deepEqual(yearOptions(2022), years, 'a year in range adds nothing');
  assert.deepEqual(yearOptions(undefined), years);
  assert.equal(yearOptions(1985).at(-1), 1985);
  assert.equal(yearOptions(1985).length, years.length + 1);
  assert.equal(yearOptions(2045)[0], 2045);
  assert.equal(yearOptions(1899).at(-1), 1899);
  assert.deepEqual(yearOptions(20.5 as number), years, 'only whole years are added');
});

test('make and model are joined with one space, spaces are tidied, nothing chosen is an empty text', () => {
  assert.equal(joinMakeModel({ make: 'Toyota', makeOther: '', model: 'Camry', modelOther: '' }), 'Toyota Camry');
  assert.equal(joinMakeModel({ make: 'Toyota', makeOther: 'ignored', model: OTHER, modelOther: '  Hilux   Revo ' }), 'Toyota Hilux Revo');
  assert.equal(joinMakeModel({ make: OTHER, makeOther: ' Foo ', model: 'ignored', modelOther: ' Bar ' }), 'Foo Bar', 'with a typed make, the model is the typed one');
  assert.equal(joinMakeModel({ make: OTHER, makeOther: 'Foo', model: '', modelOther: '' }), 'Foo');
  assert.equal(joinMakeModel({ make: '', makeOther: '', model: '', modelOther: '' }), '');
  assert.equal(joinMakeModel({ make: 'Toyota', makeOther: '', model: '', modelOther: '' }), 'Toyota');
  assert.equal(tidy('  a   b \t c '), 'a b c');
});

test('a stored text becomes choices only when it is exactly a make and a model of the list; anything else is kept as typed text', () => {
  assert.deepEqual(splitMakeModel('LV', 'Toyota Camry'), { make: 'Toyota', makeOther: '', model: 'Camry', modelOther: '' });
  assert.deepEqual(splitMakeModel('LV', 'Toyota'), { make: 'Toyota', makeOther: '', model: '', modelOther: '' });
  assert.deepEqual(splitMakeModel('LV', 'Land Rover Defender 110'), { make: 'Land Rover', makeOther: '', model: 'Defender 110', modelOther: '' }, 'the longest make wins');
  assert.deepEqual(splitMakeModel('HV', 'Toyota Hilux'), { make: 'Toyota', makeOther: '', model: OTHER, modelOther: 'Hilux' }, 'known make, model not in this list');
  assert.deepEqual(splitMakeModel('LV', 'Toyota Hilux Revo 2.8'), { make: 'Toyota', makeOther: '', model: OTHER, modelOther: 'Hilux Revo 2.8' });
  assert.deepEqual(splitMakeModel('LV', 'Foo Bar'), { make: OTHER, makeOther: 'Foo Bar', model: '', modelOther: '' });
  assert.deepEqual(splitMakeModel('LV', 'toyota camry'), { make: OTHER, makeOther: 'toyota camry', model: '', modelOther: '' }, 'another spelling is not rewritten');
  assert.deepEqual(splitMakeModel('LV', 'Toyotas'), { make: OTHER, makeOther: 'Toyotas', model: '', modelOther: '' }, 'a make must end at a space');
  assert.deepEqual(splitMakeModel('LV', ''), { make: '', makeOther: '', model: '', modelOther: '' });
  assert.deepEqual(splitMakeModel('LV', null), { make: '', makeOther: '', model: '', modelOther: '' });
  assert.deepEqual(splitMakeModel('LV', '   '), { make: '', makeOther: '', model: '', modelOther: '' });
});

test('whatever is stored comes back as the same text once the boxes are joined again (apart from spaces)', () => {
  for (const stored of ['Toyota Camry', 'Toyota Hilux', 'Foo Bar', 'toyota camry', 'Toyota  Camry', 'Mercedes-Benz Actros 1844', 'Hino 500 Series FM', 'ؤ سيارة', 'X', 'Land Rover']) {
    for (const cls of CLASSES) assert.equal(joinMakeModel(splitMakeModel(cls, stored)), tidy(stored), `${cls}: ${stored}`);
  }
});

test('choosing another make starts the model again; choosing a model keeps the make', () => {
  const toyota = { make: 'Toyota', makeOther: '', model: 'Camry', modelOther: '' };
  assert.deepEqual(withMake(toyota, 'Nissan'), { make: 'Nissan', makeOther: '', model: '', modelOther: '' });
  assert.deepEqual(withMake(toyota, OTHER), { make: OTHER, makeOther: '', model: '', modelOther: '' });
  assert.deepEqual(withMake({ make: OTHER, makeOther: 'Foo', model: '', modelOther: 'Bar' }, OTHER), { make: OTHER, makeOther: 'Foo', model: '', modelOther: '' });
  assert.deepEqual(withMake(toyota, ''), { make: '', makeOther: '', model: '', modelOther: '' });
  assert.deepEqual(withModel(toyota, 'Corolla'), { make: 'Toyota', makeOther: '', model: 'Corolla', modelOther: '' });
  assert.deepEqual(withModel({ ...toyota, model: OTHER, modelOther: 'Hilux' }, 'Camry'), { make: 'Toyota', makeOther: '', model: 'Camry', modelOther: '' }, 'the typed model is dropped');
  assert.deepEqual(withModel({ ...toyota, model: OTHER, modelOther: 'Hilux' }, OTHER), { make: 'Toyota', makeOther: '', model: OTHER, modelOther: 'Hilux' });
});

test('changing the vehicle type never changes the name: what the other list does not have is kept as typed text', () => {
  const text = (parts: { make: string; makeOther: string; model: string; modelOther: string }) => joinMakeModel(parts);
  const cases: [string, CatalogClass][] = [['Toyota Camry', 'HV'], ['Toyota Coaster', 'LV'], ['Hino 500 Series', 'LV'], ['Isuzu NPR', 'LV'], ['Isuzu D-Max', 'HV'],
    ['Ferrari Roma', 'HV'], ['Scania R-Series', 'LV'], ['Foo Bar', 'HV'], ['Toyota', 'HV'], ['', 'HV']];
  for (const [stored, to] of cases) {
    const from: CatalogClass = to === 'HV' ? 'LV' : 'HV';
    const moved = reclass(splitMakeModel(from, stored), to);
    assert.equal(text(moved), tidy(stored), `${stored} -> ${to}`);
    // and what it shows is a valid state of the drop lists for the new type
    if (moved.make !== '' && moved.make !== OTHER) {
      assert.ok(makesFor(to).includes(moved.make), `${stored}: ${moved.make} must be in the ${to} list`);
      if (moved.model !== '' && moved.model !== OTHER) assert.ok(modelsFor(to, moved.make).includes(moved.model), `${stored}: ${moved.model}`);
    }
  }
  assert.deepEqual(reclass(splitMakeModel('LV', 'Ferrari Roma'), 'HV'), { make: OTHER, makeOther: 'Ferrari', model: '', modelOther: 'Roma' });
  assert.deepEqual(reclass(splitMakeModel('LV', 'Toyota Camry'), 'HV'), { make: 'Toyota', makeOther: '', model: OTHER, modelOther: 'Camry' });
  assert.deepEqual(reclass(splitMakeModel('LV', 'Hino'), 'HV'), { make: OTHER, makeOther: 'Hino', model: '', modelOther: '' }, 'Hino is not a light make, so it was already typed text');
  const same = splitMakeModel('LV', 'Isuzu D-Max');
  assert.deepEqual(reclass(same, 'LV'), same, 'the same type changes nothing');
});
