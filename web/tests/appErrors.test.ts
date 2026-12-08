import test from 'node:test';
import assert from 'node:assert/strict';
import { agoText, appText, deviceText, kindText, searchText, whereText, whoText } from '../src/appErrorsUi.ts';

test('apps and kinds have words in both languages', () => {
  assert.equal(appText('driver','en'), 'Driver app');
  assert.equal(appText('manager','ar'), 'تطبيق المدير');
  for(const kind of ['flutter','widget','unhandled','handled']){ assert.notEqual(kindText(kind,'en'), kind); assert.notEqual(kindText(kind,'ar'), kindText(kind,'en')); }
  assert.equal(kindText('new-kind','en'), 'new-kind');
});

test('the device line shows what is known', () => {
  assert.equal(deviceText({platform:'android',os_version:'Android 15 (SM-A546E)',app_version:'1.0.0+412'}), 'Android 15 (SM-A546E) · 1.0.0+412');
  assert.equal(deviceText({platform:'ios',os_version:'',app_version:''}), 'Ios');
  assert.equal(deviceText({platform:'',os_version:'',app_version:''}), '—');
});

test('who it happened to: the name and the company, or a removed account', () => {
  assert.equal(whoText({user_name:'Sara',user_role:'driver',company_name:'Al-Riadah'},'en'), 'Sara · Al-Riadah');
  assert.equal(whoText({user_name:null,user_role:null,company_name:null},'en'), 'Removed account');
});

test('how long ago', () => {
  const now=new Date('2026-12-08T12:00:00Z');
  assert.equal(agoText('2026-12-08T11:59:40Z',now,'en'), 'just now');
  assert.equal(agoText('2026-12-08T11:48:00Z',now,'en'), '12 min ago');
  assert.equal(agoText('2026-12-08T09:00:00Z',now,'en'), '3 h ago');
  assert.equal(agoText('2026-12-03T12:00:00Z',now,'ar'), 'قبل 5 ي');
});

test('a typed reference is put in the form the server keeps', () => {
  assert.equal(searchText(' e-7kq2m9 '), 'E-7KQ2M9');
  assert.equal(searchText('RangeError'), 'RangeError');
});

test('the list shows the first line of the app\'s own code', () => {
  const stack='#0 List.[] (dart:core-patch/growable_array.dart:264:36)\n#1 _HomeState.build (package:nuqati_driver/main.dart:4510:20)\n#2 StatefulElement.build';
  assert.equal(whereText(stack), '_HomeState.build (package:nuqati_driver/main.dart:4510:20)');
  assert.equal(whereText('#0 somewhere else'), 'somewhere else');
  assert.equal(whereText(''), '');
});
