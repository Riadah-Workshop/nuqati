// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/vehicleFormUi.ts (the rules of the ONE page that adds a vehicle and edits a vehicle), which has no imports on purpose.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  classOf, createBody, eligibleDrivers, formChanged, formFromVehicle, formProblem, modeText, parsedDriver, parsedYear, readingChanged,
  updateBody, type VehicleForm, type VehicleRecord,
} from '../src/vehicleFormUi.ts';

const vehicle: VehicleRecord = {
  plate_number: 'ABC 1234', make_model: 'Toyota Hilux', year: 2022, door_number: '014', odometer_km: 85000.5, assigned_driver_id: 7, vehicle_class: 'HV',
};
const blank = (): VehicleForm => formFromVehicle(null);
const filled = (change: Partial<VehicleForm> = {}): VehicleForm => ({ ...blank(), plate: 'XYZ 987', model: 'Camry', ...change });

test('a new vehicle starts blank and light; an existing one starts as it is recorded', () => {
  assert.deepEqual(blank(), { plate: '', model: '', year: '', door: '', vehicleClass: 'LV', driver: '', odometer: '', reason: '' });
  assert.deepEqual(formFromVehicle(vehicle), {
    plate: 'ABC 1234', model: 'Toyota Hilux', year: '2022', door: '014', vehicleClass: 'HV', driver: '7', odometer: '85000.5', reason: '',
  });
  assert.deepEqual(formFromVehicle({ plate_number: 'A', make_model: '', year: null, door_number: null, odometer_km: null }),
    { plate: 'A', model: '', year: '', door: '', vehicleClass: 'LV', driver: '', odometer: '', reason: '' });
});

test('only HV is heavy; anything else, including a missing class from an older server, is light', () => {
  assert.equal(classOf('HV'), 'HV');
  for (const value of ['LV', 'hv', '', null, undefined, 3]) assert.equal(classOf(value), 'LV', String(value));
});

test('year and driver are read from text, an empty box meaning none', () => {
  assert.equal(parsedYear(filled({ year: '2024' })), 2024);
  assert.equal(parsedYear(filled()), null);
  assert.equal(parsedDriver(filled({ driver: '12' })), 12);
  assert.equal(parsedDriver(filled()), null);
});

test('an unchanged existing vehicle has nothing to save; every field counts as a change when it differs', () => {
  assert.equal(formChanged(vehicle, formFromVehicle(vehicle), true), false);
  const edits: Partial<VehicleForm>[] = [
    { plate: 'ABC 9999' }, { model: 'Toyota Land Cruiser' }, { year: '2023' }, { year: '' }, { door: '015' }, { door: '' },
    { driver: '' }, { driver: '8' }, { vehicleClass: 'LV' },
  ];
  for (const edit of edits) assert.equal(formChanged(vehicle, { ...formFromVehicle(vehicle), ...edit }, true), true, JSON.stringify(edit));
  assert.equal(formChanged(vehicle, { ...formFromVehicle(vehicle), plate: '  ABC 1234  ' }, true), false, 'spaces around a value are not a change');
});

test('the odometer of an existing vehicle is a change only for someone who may correct it, and only when the number differs', () => {
  const same = formFromVehicle(vehicle);
  assert.equal(readingChanged(vehicle, { ...same, odometer: '90000' }, true), true);
  assert.equal(readingChanged(vehicle, { ...same, odometer: '90000' }, false), false, 'a manager cannot correct it');
  assert.equal(formChanged(vehicle, { ...same, odometer: '90000' }, false), false);
  assert.equal(readingChanged(vehicle, { ...same, odometer: '85000.5' }, true), false);
  assert.equal(readingChanged(vehicle, { ...same, odometer: '' }, true), false, 'an empty box is not a correction to nothing');
  assert.equal(readingChanged(null, filled({ odometer: '100' }), true), false, 'a new vehicle has a first reading, not a correction');
});

test('a new vehicle counts as changed as soon as anything is typed or chosen, and not before', () => {
  assert.equal(formChanged(null, blank(), false), false);
  for (const edit of [{ plate: 'A' }, { model: 'M' }, { year: '2020' }, { door: '1' }, { driver: '3' }, { odometer: '0' }, { vehicleClass: 'HV' as const }]) {
    assert.equal(formChanged(null, { ...blank(), ...edit }, false), true, JSON.stringify(edit));
  }
  assert.equal(formChanged(null, { ...blank(), plate: '   ' }, false), false, 'spaces alone are nothing');
});

test('both modes need a plate and a make and model, and say so in both languages', () => {
  for (const original of [null, vehicle]) {
    const base = original ? formFromVehicle(original) : filled();
    assert.equal(formProblem(original, base, true, 'en'), '');
    assert.equal(formProblem(original, { ...base, plate: '  ' }, true, 'en'), 'Plate number and make/model are required.');
    assert.equal(formProblem(original, { ...base, model: '' }, true, 'en'), 'Plate number and make/model are required.');
    assert.match(formProblem(original, { ...base, plate: '' }, true, 'ar'), /مطلوبة/);
  }
});

test('the model year must be a whole year from 1900 to 2100, in both modes', () => {
  for (const original of [null, vehicle]) {
    const base = original ? formFromVehicle(original) : filled();
    for (const good of ['1900', '2100', '2025']) assert.equal(formProblem(original, { ...base, year: good }, true, 'en'), '', good);
    for (const bad of ['1899', '2101', '20.5', 'abc', '-3']) {
      assert.equal(formProblem(original, { ...base, year: bad }, true, 'en'), 'Enter a valid model year (1900–2100).', bad);
    }
    assert.equal(formProblem(original, { ...base, year: '' }, true, 'en'), '', 'no year is fine');
  }
});

test('a new vehicle may have no odometer, but not a negative or unreadable one', () => {
  assert.equal(formProblem(null, filled({ odometer: '' }), false, 'en'), '');
  assert.equal(formProblem(null, filled({ odometer: '0' }), false, 'en'), '');
  assert.equal(formProblem(null, filled({ odometer: '85000.5' }), false, 'en'), '');
  for (const bad of ['-1', 'abc']) assert.equal(formProblem(null, filled({ odometer: bad }), false, 'en'), 'Enter a valid odometer reading (0 or more).', bad);
  assert.match(formProblem(null, filled({ odometer: '-1' }), false, 'ar'), /قراءة عداد/);
});

test('correcting the odometer of an existing vehicle needs a reason of at least five characters', () => {
  const form = { ...formFromVehicle(vehicle), odometer: '90000' };
  assert.equal(formProblem(vehicle, { ...form, reason: '' }, true, 'en'), 'Enter a non-negative odometer and a correction reason (at least 5 characters).');
  assert.equal(formProblem(vehicle, { ...form, reason: 'oops' }, true, 'en') !== '', true);
  assert.equal(formProblem(vehicle, { ...form, reason: '  ok  ' }, true, 'en') !== '', true, 'spaces do not count');
  assert.equal(formProblem(vehicle, { ...form, reason: 'wrong meter' }, true, 'en'), '');
  assert.equal(formProblem(vehicle, { ...form, odometer: '-5', reason: 'wrong meter' }, true, 'en') !== '', true);
  assert.equal(formProblem(vehicle, { ...form, reason: '' }, false, 'en'), '', 'a manager changes nothing about the odometer, so no reason is asked');
});

test('the PATCH carries only what changed', () => {
  const same = formFromVehicle(vehicle);
  assert.deepEqual(updateBody(vehicle, same, true), {});
  assert.deepEqual(updateBody(vehicle, { ...same, plate: ' NEW 1 ' }, true), { plate_number: 'NEW 1' });
  assert.deepEqual(updateBody(vehicle, { ...same, model: 'Other' }, true), { make_model: 'Other' });
  assert.deepEqual(updateBody(vehicle, { ...same, year: '' }, true), { year: null });
  assert.deepEqual(updateBody(vehicle, { ...same, year: '2024' }, true), { year: 2024 });
  assert.deepEqual(updateBody(vehicle, { ...same, door: '' }, true), { door_number: null });
  assert.deepEqual(updateBody(vehicle, { ...same, driver: '' }, true), { assigned_driver_id: null });
  assert.deepEqual(updateBody(vehicle, { ...same, driver: '9' }, true), { assigned_driver_id: 9 });
  assert.deepEqual(updateBody(vehicle, { ...same, vehicleClass: 'LV' }, true), { vehicle_class: 'LV' });
  assert.deepEqual(updateBody(vehicle, { ...same, odometer: '90000', reason: ' wrong meter ' }, true),
    { odometer_correction_km: 90000, odometer_correction_reason: 'wrong meter' });
  assert.deepEqual(updateBody(vehicle, { ...same, odometer: '90000', reason: 'wrong meter' }, false), {}, 'never sent for someone who may not correct it');
  assert.deepEqual(updateBody(vehicle, { ...same, plate: 'X', year: '', vehicleClass: 'LV' }, true), { plate_number: 'X', year: null, vehicle_class: 'LV' });
});

test('the POST carries every field, empty ones as null, with the company it is added to', () => {
  assert.deepEqual(createBody(4, filled()), {
    company_id: 4, plate_number: 'XYZ 987', make_model: 'Camry', year: null, door_number: null, assigned_driver_id: null, odometer_km: null, vehicle_class: 'LV',
  });
  assert.deepEqual(createBody(4, filled({ plate: '  P 1 ', model: ' M ', year: '2024', door: ' 014 ', driver: '12', odometer: '85000.5', vehicleClass: 'HV', reason: 'ignored' })), {
    company_id: 4, plate_number: 'P 1', make_model: 'M', year: 2024, door_number: '014', assigned_driver_id: 12, odometer_km: 85000.5, vehicle_class: 'HV',
  });
  assert.deepEqual(createBody(4, filled({ odometer: '0' })).odometer_km, 0, 'zero is a reading, not "none"');
  assert.deepEqual(Object.keys(createBody(1, filled())).sort(),
    ['assigned_driver_id', 'company_id', 'door_number', 'make_model', 'odometer_km', 'plate_number', 'vehicle_class', 'year']);
});

test('only free drivers of the vehicle\'s own company can be chosen, and the one already assigned stays', () => {
  const drivers = [
    { id: 1, company_id: 5, full_name: 'Free' },
    { id: 2, company_id: 5, full_name: 'Has another vehicle' },
    { id: 3, company_id: 6, full_name: 'Other company' },
    { id: 4, company_id: 5, full_name: 'This vehicle\'s driver' },
  ];
  const vehicles = [{ id: 10, assigned_driver_id: 4 }, { id: 11, assigned_driver_id: 2 }, { id: 12, assigned_driver_id: null }];
  assert.deepEqual(eligibleDrivers(drivers, 5, vehicles, 10, 4).map((d) => d.id), [1, 4]);
  assert.deepEqual(eligibleDrivers(drivers, 5, vehicles, null, undefined).map((d) => d.id), [1], 'adding: nobody who already drives another vehicle');
  assert.deepEqual(eligibleDrivers(drivers, 6, vehicles, null, undefined).map((d) => d.id), [3]);
});

test('adding and editing read differently where they differ, in both languages, and the same words are never reused', () => {
  for (const lang of ['en', 'ar'] as const) {
    const create = modeText('create', true, lang);
    const edit = modeText('edit', true, lang);
    for (const key of ['aria', 'kicker', 'heading', 'intro', 'save', 'saving', 'discard', 'pending', 'clean', 'odometerLabel'] as const) {
      assert.ok(create[key].length > 3 && edit[key].length > 3, `${lang} ${key}`);
      assert.notEqual(create[key], edit[key], `${lang} ${key}`);
    }
    assert.ok(create.crumb.length > 3 && create.odometerNote.length > 10);
  }
  assert.equal(modeText('create', true, 'en').save, 'Add vehicle');
  assert.equal(modeText('edit', true, 'en').save, 'Save all changes');
  assert.equal(modeText('edit', false, 'en').heading, 'Vehicle details', 'someone who cannot edit sees details, not an edit page');
  assert.equal(modeText('edit', true, 'en').heading, 'Edit vehicle');
});
