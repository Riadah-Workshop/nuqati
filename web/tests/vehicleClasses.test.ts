// The five vehicle classes: the dashboard's list, its words, and what follows from a class (makes listed, ready-made sensitivity).
import test from 'node:test';
import assert from 'node:assert/strict';
import { VEHICLE_CLASSES, classCovers, classLabel, className, classOf, isLargeClass, isVehicleClass } from '../src/vehicleClasses.ts';
import { OTHER, makesFor, modelsFor, splitMakeModel, joinMakeModel } from '../src/vehicleCatalog.ts';
import { VEHICLE_TYPES, matchPreset, presetValues, typeOfClass, typeOfValues, typeText } from '../src/eventRulesUi.ts';
import { formFromVehicle, withVehicleClass, createBody } from '../src/vehicleFormUi.ts';

test('five classes, lightest first, each named in both languages', () => {
  assert.deepEqual([...VEHICLE_CLASSES], ['MC', 'LV', 'MT', 'HV', 'BU']);
  assert.deepEqual(VEHICLE_CLASSES.map(c => className(c, 'en')), ['Motorcycle', 'Light vehicle', 'Medium truck', 'Heavy truck', 'Bus']);
  for (const cls of VEHICLE_CLASSES) {
    assert.notEqual(className(cls, 'ar'), className(cls, 'en'));
    assert.notEqual(classCovers(cls, 'ar'), classCovers(cls, 'en'));
    assert.equal(classLabel(cls, 'en'), `${cls} · ${className(cls, 'en')}`);
  }
  assert.match(classCovers('MT', 'en'), /3\.5 to 12 t/);
  assert.match(classCovers('HV', 'en'), /above 12 t/);
});

test('an unknown or empty class is read as a light vehicle', () => {
  for (const value of [undefined, null, '', 'hv', 'XL', 5]) assert.equal(classOf(value), 'LV');
  for (const cls of VEHICLE_CLASSES) { assert.equal(classOf(cls), cls); assert.ok(isVehicleClass(cls)); }
  assert.equal(className('XL', 'en'), 'Light vehicle');
  assert.deepEqual(VEHICLE_CLASSES.filter(isLargeClass), ['MT', 'HV', 'BU']);
});

test('trucks and buses list the heavy makes; a motorcycle lists bike makes and its model is typed', () => {
  assert.deepEqual(makesFor('MT'), makesFor('HV'));
  assert.deepEqual(makesFor('BU'), makesFor('HV'));
  assert.notDeepEqual(makesFor('LV'), makesFor('HV'));
  const bikes = makesFor('MC');
  assert.ok(bikes.includes('Honda') && bikes.includes('Yamaha') && bikes.includes('Bajaj') && bikes.length >= 15);
  assert.deepEqual(bikes, [...bikes].sort((a, b) => a.localeCompare(b, 'en', { sensitivity: 'base' })));
  assert.deepEqual(modelsFor('MC', 'Honda'), []);
  const parts = splitMakeModel('MC', 'Honda CG 125');
  assert.deepEqual(parts, { make: 'Honda', makeOther: '', model: OTHER, modelOther: 'CG 125' });
  assert.equal(joinMakeModel(parts), 'Honda CG 125');
});

test('the form sends the chosen class', () => {
  const bike = withVehicleClass({ ...formFromVehicle(null), plate: 'M 1', make: 'Toyota', model: 'Camry' }, 'MC');
  assert.equal(bike.vehicleClass, 'MC');
  assert.equal(createBody(4, { ...bike, make: 'Honda', model: OTHER, modelOther: 'CG 125' }).vehicle_class, 'MC');
});

test('each class has its own ready-made sensitivity; heavier vehicles are judged at a gentler value', () => {
  assert.deepEqual(VEHICLE_CLASSES.map(typeOfClass), ['motorcycle', 'light', 'medium', 'heavy', 'bus']);
  assert.deepEqual(VEHICLE_CLASSES.map(typeOfClass), VEHICLE_TYPES);
  assert.equal(typeOfClass('??'), 'light');
  const normal = VEHICLE_TYPES.map(type => presetValues(type, 'normal').harsh_brake_ms2);
  assert.deepEqual(normal, [3.4, 3.0, 2.7, 2.4, 2.1]);
  for (const type of VEHICLE_TYPES) {
    const [low, mid, high] = (['low', 'normal', 'high'] as const).map(level => presetValues(type, level));
    assert.ok(low.harsh_accel_ms2 > mid.harsh_accel_ms2 && mid.harsh_accel_ms2 > high.harsh_accel_ms2);
    for (const p of [low, mid, high]) {
      assert.ok(p.harsh_accel_ms2 >= 1 && p.aggressive_accel_ms2 > p.harsh_accel_ms2 && p.aggressive_accel_ms2 <= 20, 'inside the limits of the server');
    }
    assert.equal(matchPreset(type, mid), 'normal');
    assert.notEqual(typeText(type, 'ar'), typeText(type, 'en'));
  }
});

test('a group rule made from a preset opens with that type; own numbers open as light', () => {
  for (const type of VEHICLE_TYPES) assert.equal(typeOfValues(presetValues(type, 'high')), type);
  assert.equal(typeOfValues({ harsh_accel_ms2: 3.33, harsh_brake_ms2: 3.1, aggressive_accel_ms2: 5, aggressive_brake_ms2: 5 }), 'light');
});
