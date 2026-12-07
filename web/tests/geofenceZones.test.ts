import test from 'node:test';
import assert from 'node:assert/strict';
import { IMPORT_TEMPLATE, IMPORT_TITLES, ZONE_KINDS, filterZones, importFileProblem, importSummary, kindCounts, kindText, limitProblem, limitText, toBase64, zoneColour, zoneKind, zoneKindText } from '../src/geofenceZonesUi.ts';

test('a zone saved before types existed gets one from its mode', () => {
  assert.equal(zoneKind({mode:'restricted'}), 'restricted');
  assert.equal(zoneKind({mode:'monitor'}), 'other');
  assert.equal(zoneKind({mode:'restricted',kind:'customer'}), 'customer');
  assert.equal(zoneKind({mode:'monitor',kind:'nonsense'}), 'other');
  assert.deepEqual(ZONE_KINDS, ['customer','depot','workshop','fuel','restricted','other','custom']);
});

test('a type has a name in both languages and its own colour', () => {
  assert.equal(kindText('customer',null,'en'), 'Customer');
  assert.equal(kindText('depot',null,'ar'), 'مستودع');
  assert.equal(kindText('custom',' Cold store ','en'), 'Cold store');
  assert.equal(kindText('custom','','en'), 'Own type');
  assert.equal(zoneKindText({mode:'monitor',kind:'custom',kind_label:'Port'},'ar'), 'Port');
  assert.equal(new Set(ZONE_KINDS.map(kind=>zoneColour({mode:'monitor',kind}))).size, ZONE_KINDS.length);
});

test('the filter lists only the types in use, with counts', () => {
  const zones=[{mode:'monitor',kind:'customer'},{mode:'monitor',kind:'customer'},{mode:'restricted'},{mode:'monitor',kind:'fuel'}];
  assert.deepEqual(kindCounts(zones), [{kind:'customer',count:2},{kind:'fuel',count:1},{kind:'restricted',count:1}]);
  assert.equal(filterZones(zones,'customer').length, 2);
  assert.equal(filterZones(zones,'').length, 4);
  assert.equal(filterZones(zones,'depot').length, 0);
});

test('the longest visit reads as time and is checked', () => {
  assert.equal(limitText(45,'en'), '45 min');
  assert.equal(limitText(120,'en'), '2 h');
  assert.equal(limitText(90,'en'), '1 h 30 min');
  assert.equal(limitText(2880,'ar'), '2 ي');
  assert.equal(limitText(null,'en'), '');
  assert.equal(limitProblem('','en'), '');
  assert.equal(limitProblem('45','en'), '');
  for(const bad of ['4','2.5','x','50000']) assert.notEqual(limitProblem(bad,'en'), '', bad);
});

test('the import sheet: template, file check, base64 and the result line', () => {
  const lines=IMPORT_TEMPLATE.trim().split('\r\n');
  assert.equal(lines[0], IMPORT_TITLES.join(','));
  assert.equal(lines.length, 3);
  assert.ok(lines.slice(1).every(line=>line.split(',').length===IMPORT_TITLES.length));
  assert.equal(importFileProblem('zones.xlsx',5000,'en'), '');
  assert.equal(importFileProblem('zones.CSV',5000,'en'), '');
  assert.notEqual(importFileProblem('zones.pdf',5000,'en'), '');
  assert.notEqual(importFileProblem('zones.xlsx',2_000_000,'en'), '');
  assert.notEqual(importFileProblem('zones.csv',0,'en'), '');
  const bytes=new Uint8Array(20000).map((_,i)=>i%251);
  assert.deepEqual(Uint8Array.from(atob(toBase64(bytes)),c=>c.charCodeAt(0)), bytes);
  assert.equal(importSummary({rows:3,imported:3,problems:[],zones:[1,2,3]},'en'), '3 zones added.');
  assert.equal(importSummary({rows:3,imported:0,problems:[1],zones:[]},'en'), 'Nothing was added: 1 thing needs fixing in the sheet.');
  assert.equal(importSummary({rows:1,imported:0,problems:[],zones:[1]},'en'), 'The sheet is good: 1 zone ready to add.');
});
