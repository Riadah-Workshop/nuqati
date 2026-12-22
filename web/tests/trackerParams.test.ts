// A tracker's parameters and inputs (Vehicles > GPS hardware devices): grouping, wording, the lists of inputs, the check's verdict.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { automaticMeans, checkVerdict, groupLabel, grouped, inputChoices, inputEventLabel, sourceLabel, valueText,
  type InputSettings, type Parameter } from '../src/trackerParamsUi.ts';

const p = (key:string,group:string,text='1'):Parameter=>({key,group,name_en:key,name_ar:key,kind:'num',value:1,text,recorded_at:'2026-12-22T10:00:00+00:00'});
const settings = (over:Partial<InputSettings>={}):InputSettings=>({ignition_source:'auto',ignition_resolved:'tracker',panic_input:'auto',panic_resolved:2,first_input:1,...over});

test('parameters are cut into their groups in the order sent',()=>{
  const groups=grouped([p('latitude','position'),p('speed','position'),p('66','power'),p('1','io'),p('2','io'),p('9999','other')]);
  assert.deepEqual(groups.map(g=>[g.group,g.items.length]),[['position',2],['power',1],['io',2],['other',1]]);
  assert.equal(groupLabel('power','en'),'Power and battery');
  assert.equal(groupLabel('io','ar'),'المداخل والمخارج');
  assert.equal(groupLabel('something new','en'),'Other parameters');
});

test('on, off and no fix are said in Arabic; numbers are left as sent',()=>{
  assert.equal(valueText({kind:'bool',text:'on'},'ar'),'يعمل');
  assert.equal(valueText({kind:'num',text:'no fix'},'ar'),'لا يوجد تحديد موقع');
  assert.equal(valueText({kind:'num',text:'13.85 V'},'ar'),'13.85 V');
  assert.equal(valueText({kind:'bool',text:'off'},'en'),'off');
});

test('an ignition source is named',()=>{
  assert.equal(sourceLabel('input:0','en'),'Input 0');
  assert.equal(sourceLabel('input:2','ar'),'المدخل 2');
  assert.equal(sourceLabel('power','en'),'Vehicle voltage');
  assert.equal(sourceLabel('movement','en'),'Movement (no ignition signal)');
  assert.equal(sourceLabel('auto','en'),'Automatic');
});

test('the lists offer the first four inputs, and any other that was sent or is chosen',()=>{
  assert.deepEqual(inputChoices(settings(),[]),[1,2,3,4]);
  assert.deepEqual(inputChoices(settings({first_input:0}),[]),[0,1,2,3]);
  assert.deepEqual(inputChoices(settings({ignition_source:'input:6',panic_input:'7'}),[{number:5,on:true,recorded_at:'',role:''}]),[1,2,3,4,5,6,7]);
});

test('automatic is explained for this device',()=>{
  assert.deepEqual(automaticMeans(settings(),'en'),{ignition:'Tracker\u2019s own ignition signal',panic:'Input 2'});
  assert.deepEqual(automaticMeans(settings({ignition_resolved:'input:0',panic_resolved:null}),'en'),{ignition:'Input 0',panic:'none'});
});

test('the check says what it found',()=>{
  assert.match(checkVerdict({choice:null,moving_records:4,current:'auto'},'en'),/Not enough driving yet .*4 records/);
  assert.match(checkVerdict({choice:'movement',moving_records:80,current:'auto'},'en'),/not connected/);
  assert.equal(checkVerdict({choice:'input:1',moving_records:80,current:'auto'},'en'),'The ignition is: Input 1.');
  assert.equal(checkVerdict({choice:'power',moving_records:80,current:'auto'},'ar'),'التشغيل هو: جهد المركبة.');
});

test('an input that changed during a trip is named by its role',()=>{
  assert.equal(inputEventLabel({kind:'input',number:2,on:true,role:'panic'},'en'),'Panic button: on');
  assert.equal(inputEventLabel({kind:'input',number:3,on:false,role:''},'en'),'Input 3: off');
  assert.equal(inputEventLabel({kind:'output',number:1,on:true,role:''},'ar'),'المخرج 1: يعمل');
  assert.equal(inputEventLabel({kind:'input',number:1,on:false,role:'ignition'},'en'),'Ignition: off');
});
