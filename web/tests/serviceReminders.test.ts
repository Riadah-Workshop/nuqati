import { test } from 'node:test';
import assert from 'node:assert/strict';
import { SUGGESTED, everyText, filterReminders, intervalProblem, lastText, leftText, numberOrNull, serviceText, stateText, targetText, type Reminder } from '../src/serviceRemindersUi.ts';

const item = (over:Partial<Reminder>):Reminder => ({id:1,vehicle_id:7,plate:'ABC 1200',make_model:'Toyota Coaster',service_type:'ENGINE_OIL',custom_name:'',name_en:'Engine oil',name_ar:'زيت المحرك',
  interval_km:10000,interval_months:6,last_service_km:50000,last_service_on:'2026-10-01',warning_before_km:500,warning_before_days:14,odometer_km:52000,core:true,program_id:null,program_name:null,
  next_due_km:60000,remaining_km:8000,due_on:'2027-04-01',days_left:115,forecast_on:null,expected_on:'2027-04-01',status:'OK',used:0.2,...over});

test('an interval reads as a person would say it', () => {
  assert.equal(everyText({interval_km:10000,interval_months:6},'en'), 'every 10,000 km or 6 months');
  assert.equal(everyText({interval_km:null,interval_months:1},'en'), 'every 1 month');
  assert.equal(everyText({interval_km:5000,interval_months:null},'ar'), 'كل 5,000 كم');
  assert.equal(everyText({interval_km:null,interval_months:null},'en'), '—');
});

test('what is left is said for each limit the reminder has', () => {
  assert.equal(leftText(item({}),'en'), '8,000 km left · in 115 days');
  assert.equal(leftText(item({remaining_km:-300,days_left:null}),'en'), '300 km over');
  assert.equal(leftText(item({remaining_km:null,days_left:-8}),'en'), '8 days late');
  assert.equal(leftText(item({remaining_km:null,days_left:0}),'en'), 'due today');
  assert.equal(leftText(item({remaining_km:null,days_left:1}),'en'), 'in 1 day');
  assert.equal(leftText(item({remaining_km:null,days_left:null}),'en'), 'Enter the odometer');
  assert.match(leftText(item({}),'ar'), /باقي 8,000 كم/);
});

test('the last service shows the reading only when the reminder is by distance', () => {
  assert.equal(lastText(item({}),'en'), '50,000 km · 2026-10-01');
  assert.equal(lastText(item({interval_km:null}),'en'), '2026-10-01');
  assert.equal(lastText(item({interval_km:null,last_service_on:null}),'en'), '—');
});

test('states and names in both languages', () => {
  assert.equal(stateText('OVERDUE','en'), 'Overdue');
  assert.equal(stateText('DUE_SOON','ar'), 'قريبة');
  assert.equal(serviceText(item({}),'ar'), 'زيت المحرك');
  assert.equal(serviceText({service_type:'X'},'en'), 'X');
});

test('a program says what it applies to', () => {
  assert.equal(targetText({target_kind:'all',target_class:null,group_name:null,group_id:null},'en'), 'All vehicles');
  assert.equal(targetText({target_kind:'class',target_class:'HV',group_name:null,group_id:null},'en'), 'Class HV');
  assert.equal(targetText({target_kind:'group',target_class:null,group_name:'Buses',group_id:3},'en'), 'Group: Buses');
  assert.equal(targetText({target_kind:'group',target_class:null,group_name:null,group_id:null},'en'), 'Its group was deleted');
});

test('the list can be narrowed by state, vehicle and words', () => {
  const items = [item({}), item({id:2,vehicle_id:8,plate:'XYZ 77',make_model:'Isuzu NPR',status:'OVERDUE',name_en:'Battery',name_ar:'البطارية',program_name:'Truck service'})];
  assert.equal(filterReminders(items,{search:'',state:'all',vehicle:''}).length, 2);
  assert.deepEqual(filterReminders(items,{search:'',state:'OVERDUE',vehicle:''}).map(i=>i.id), [2]);
  assert.deepEqual(filterReminders(items,{search:'',state:'all',vehicle:'7'}).map(i=>i.id), [1]);
  assert.deepEqual(filterReminders(items,{search:'isuzu',state:'all',vehicle:''}).map(i=>i.id), [2]);
  assert.deepEqual(filterReminders(items,{search:'truck',state:'all',vehicle:''}).map(i=>i.id), [2]);
  assert.deepEqual(filterReminders(items,{search:'البطارية',state:'all',vehicle:''}).map(i=>i.id), [2]);
  assert.equal(filterReminders(items,{search:'oil',state:'OVERDUE',vehicle:''}).length, 0);
});

test('a reminder that cannot be saved is named before the server is asked', () => {
  const draft = (over:object) => ({service_type:'OIL_FILTER',custom_name:'',interval_km:'10000',interval_months:'',...over});
  assert.equal(intervalProblem(draft({}),false,'en'), '');
  assert.equal(intervalProblem(draft({interval_km:'',interval_months:'24'}),false,'en'), '');
  assert.match(intervalProblem(draft({interval_km:'',interval_months:''}),false,'en'), /km, in months/);
  assert.match(intervalProblem(draft({interval_km:'',interval_months:'6'}),true,'en'), /needs an interval in km/);
  assert.match(intervalProblem(draft({interval_km:'50'}),false,'en'), /between 100 and 500,000/);
  assert.match(intervalProblem(draft({interval_km:'',interval_months:'2.5'}),false,'en'), /whole number/);
  assert.match(intervalProblem(draft({service_type:'CUSTOM',custom_name:'  '}),false,'en'), /name/);
  assert.match(intervalProblem(draft({service_type:''}),false,'en'), /Choose the service/);
  assert.match(intervalProblem(draft({interval_km:'abc'}),false,'en'), /numbers/);
  assert.notEqual(intervalProblem(draft({interval_km:'50'}),false,'ar'), intervalProblem(draft({interval_km:'50'}),false,'en'));
});

test('suggested intervals: every service has one, and the four the app follows have km', () => {
  for (const core of ['ENGINE_OIL','SPARK_PLUGS','TRANSMISSION_OIL','TYRES']) assert.ok(SUGGESTED[core][0], core);
  for (const [code,[km,months]] of Object.entries(SUGGESTED)) assert.ok(km||months, code);
  assert.equal(numberOrNull(''), null);
  assert.equal(numberOrNull('0'), null);
  assert.equal(numberOrNull('12'), 12);
});
