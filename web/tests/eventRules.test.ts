import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DRIVING_KINDS, countBySource, fromKmhs, kindText, matchPreset, offLine, presetValues, ruleProblem, searchVehicles, sensitivityText, sourceText, toKmhs, typeOfClass, valuesLine } from '../src/eventRulesUi.ts';

const GOOD = {speeding_kmh:80,harsh_accel_ms2:2.4,harsh_brake_ms2:2.4,aggressive_accel_ms2:3.6,aggressive_brake_ms2:3.6};

test('a heavier vehicle and a higher sensitivity both mean a lower value', () => {
  for (const level of ['low','normal','high'] as const) assert.ok(presetValues('heavy',level).harsh_brake_ms2 < presetValues('light',level).harsh_brake_ms2);
  for (const type of ['light','heavy'] as const) {
    assert.ok(presetValues(type,'low').harsh_accel_ms2 > presetValues(type,'normal').harsh_accel_ms2);
    assert.ok(presetValues(type,'normal').harsh_accel_ms2 > presetValues(type,'high').harsh_accel_ms2);
  }
  assert.equal(presetValues('light','normal').harsh_accel_ms2, 3.0, 'normal for a light vehicle is what the company default started with');
});

test('every preset can be saved and is recognised again', () => {
  for (const type of ['light','heavy'] as const) for (const level of ['low','normal','high'] as const) {
    const values = {speeding_kmh:100,...presetValues(type,level)};
    assert.equal(ruleProblem(values,'en'), '');
    assert.equal(matchPreset(type,values), level);
    assert.ok(values.aggressive_brake_ms2 > values.harsh_brake_ms2);
  }
  assert.equal(matchPreset('light',{...presetValues('light','normal'),harsh_brake_ms2:3.3}), 'custom');
  assert.equal(sensitivityText('custom','en'), 'Custom');
  assert.equal(sensitivityText('high','ar'), 'عالية');
});

test('the screen shows km/h per second and the server keeps m/s2', () => {
  assert.equal(toKmhs(3), 10.8);
  assert.ok(Math.abs(fromKmhs(10.8) - 3) < 0.001);
  assert.equal(valuesLine(GOOD,'en'), '80 km/h · 8.6 / 8.6 km/h/s');
});

test('bad rules are named before the server is asked', () => {
  assert.equal(ruleProblem(GOOD,'en'), '');
  assert.match(ruleProblem({...GOOD,speeding_kmh:NaN},'en'), /all five/);
  assert.match(ruleProblem({...GOOD,speeding_kmh:300},'en'), /20 to 200/);
  assert.match(ruleProblem({...GOOD,harsh_brake_ms2:0.5},'en'), /3\.6 to 36/);
  assert.match(ruleProblem({...GOOD,aggressive_accel_ms2:2.4},'en'), /higher than/);
  assert.match(ruleProblem({...GOOD,aggressive_brake_ms2:25},'en'), /72/);
  assert.notEqual(ruleProblem({...GOOD,speeding_kmh:300},'ar'), ruleProblem({...GOOD,speeding_kmh:300},'en'));
});

test('each vehicle says which level judges it', () => {
  assert.equal(sourceText('vehicle','en'), 'Its own exception');
  assert.equal(sourceText('group','en','Buses'), 'Group: Buses');
  assert.equal(sourceText('class','en','','HV'), 'Class HV');
  assert.equal(sourceText('company','ar'), 'قيم الشركة');
  assert.deepEqual(countBySource([{source:'group'},{source:'group'},{source:'vehicle'},{source:'company'}]), {vehicle:1,group:2,class:0,company:1});
  assert.equal(typeOfClass('HV'), 'heavy');
  assert.equal(typeOfClass('LV'), 'light');
});

test('a rule switches driving events only, and says which are off', () => {
  assert.equal(DRIVING_KINDS.length, 7);
  assert.ok(!DRIVING_KINDS.some(kind => kind.startsWith('geofence')));
  assert.equal(offLine(null,'en'), '');
  assert.equal(offLine({speeding:true},'en'), '');
  assert.equal(offLine({speeding:false,harsh_cornering:false,geofence_entry:false},'en'), 'Off: Speeding, Harsh cornering');
  assert.equal(kindText('harsh_braking','ar'), 'الفرملة العنيفة');
});

test('the search box looks at plate, model and group name', () => {
  const vehicles = [{plate:'ABC 1200',make_model:'Toyota Coaster',group_id:1},{plate:'XYZ 77',make_model:'Isuzu NPR',group_id:null},{plate:'KSA 9',make_model:'',group_id:2}];
  const groups = [{id:1,name:'Buses'},{id:2,name:'Tankers'}];
  assert.equal(searchVehicles(vehicles,'',groups).length, 3);
  assert.deepEqual(searchVehicles(vehicles,'isuzu',groups).map(v=>v.plate), ['XYZ 77']);
  assert.deepEqual(searchVehicles(vehicles,'tank',groups).map(v=>v.plate), ['KSA 9']);
  assert.deepEqual(searchVehicles(vehicles,' abc ',groups).map(v=>v.plate), ['ABC 1200']);
});
