// Vehicle trips (Historical Tracking > Vehicles): the wording and arithmetic of the list, and where a trip's route is read.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { dayRange, endNote, newestFirst, sourceLabel, totals, tripMinutes, type VehicleTrip } from '../src/vehicleTripsUi.ts';
import { tripRoutePath } from '../src/liveTrackingUi.ts';

const trip = (over:Partial<VehicleTrip>):VehicleTrip=>({id:1,source:'tracker',vehicle_id:7,driver_name:null,started_at:'2026-12-21T07:00:00+00:00',
  ended_at:'2026-12-21T07:30:00+00:00',status:'completed',distance_km:12.5,max_speed_kmh:88,event_count:0,end_reason:'ignition_off',route_path:'/api/v1/fleet/vehicle-trips/1/route',...over});

test('a trip is read where the server says, and a phone trip where it always was',()=>{
  assert.equal(tripRoutePath({id:-5,route_path:'/api/v1/fleet/vehicle-trips/5/route'}),'/api/v1/fleet/vehicle-trips/5/route');
  assert.equal(tripRoutePath({id:12}),'/api/v1/fleet/trips/12/route');
});

test('the source is named in both languages',()=>{
  assert.equal(sourceLabel('tracker','en'),'Tracker');
  assert.equal(sourceLabel('phone','en'),'Driver phone');
  assert.equal(sourceLabel('tracker','ar'),'جهاز التتبع');
});

test('only an unusual end is explained',()=>{
  assert.equal(endNote(trip({}),'en'),'');
  assert.equal(endNote(trip({end_reason:'no_data'}),'en'),'The device went quiet');
  assert.equal(endNote(trip({end_reason:'stopped'}),'en'),'Ended when the vehicle stopped');
  assert.equal(endNote(trip({status:'active',end_reason:null,ended_at:null}),'en'),'');
});

test('a running trip lasts until now',()=>{
  const now=Date.parse('2026-12-21T08:00:00+00:00');
  assert.equal(tripMinutes(trip({}),now),30);
  assert.equal(tripMinutes(trip({ended_at:null,status:'active'}),now),60);
  assert.equal(tripMinutes({started_at:'nonsense',ended_at:null},now),0);
});

test('totals count each source and the running trips',()=>{
  const now=Date.parse('2026-12-21T08:00:00+00:00');
  const sum=totals([trip({}),trip({id:2,source:'phone',distance_km:7.5}),trip({id:3,ended_at:null,status:'active',distance_km:null})],now);
  assert.deepEqual(sum,{trips:3,km:20,minutes:120,tracker:2,dashcam:0,phone:1,active:1});
});

test('the list is read newest first',()=>{
  const list=newestFirst([trip({id:-1,started_at:'2026-12-20T07:00:00+00:00'}),trip({id:9,started_at:'2026-12-21T09:00:00+00:00'}),trip({id:-2,started_at:'2026-12-21T07:00:00+00:00'})]);
  assert.deepEqual(list.map(t=>t.id),[9,-2,-1]);
});

test('a range of Riyadh days becomes instants, and a wrong range is refused',()=>{
  assert.deepEqual(dayRange('2026-12-20','2026-12-21'),{start:'2026-12-19T21:00:00.000Z',end:'2026-12-21T20:59:59.000Z'});
  assert.equal(dayRange('2026-12-21','2026-12-20'),null);
  assert.equal(dayRange('2026-01-01','2026-12-21'),null);
  assert.equal(dayRange('','2026-12-21'),null);
});
