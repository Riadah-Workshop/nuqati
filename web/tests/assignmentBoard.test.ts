// The Assignment board: what a drop means, what is blocked, and how a change is undone.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { blockedText, counts, doneText, dropPlan, initials, lines, linksBody, panelDrivers, readBoard, readChanges, reasonProblem, removePlan, undoLinks, vehicleText } from '../src/assignmentBoardUi.ts';

const board = () => readBoard({ min_reason: 12, vehicles: [
  { id: 1, plate_number: 'ABC 1234', make_model: 'Toyota Hilux', year: 2023, vehicle_class: 'LV', driver_id: 10, handover: null },
  { id: 2, plate_number: 'KSA 7781', make_model: 'Mercedes Actros', year: 2021, vehicle_class: 'HV', driver_id: 20, handover: 'active' },
  { id: 3, plate_number: 'RYD 4410', make_model: 'Toyota Coaster', year: null, vehicle_class: 'BU', driver_id: null, handover: null },
  { id: 4, plate_number: 'JED 9021', make_model: 'Isuzu NPR', year: 2020, vehicle_class: 'MT', driver_id: 50, handover: 'pending_return' },
], drivers: [
  { id: 10, full_name: 'Ahmed Saleh', active: true, vehicle_id: 1, on_trip: false, handover: null },
  { id: 20, full_name: 'Khalid Mansour', active: true, vehicle_id: 2, on_trip: false, handover: 'active' },
  { id: 30, full_name: 'Yousef Ali', active: true, vehicle_id: null, on_trip: false, handover: null },
  { id: 40, full_name: 'Omar Faisal', active: true, vehicle_id: null, on_trip: true, handover: null },
  { id: 50, full_name: 'Sami Nasser', active: true, vehicle_id: 4, on_trip: false, handover: 'pending_return' },
  { id: 60, full_name: 'Old Driver', active: false, vehicle_id: null, on_trip: false, handover: null },
] });

test('the board is read safely', () => {
  assert.deepEqual(readBoard(null), { vehicles: [], drivers: [], min_reason: 12 });
  const b = readBoard({ vehicles: [{ id: 1 }, null, { id: 'x' }], drivers: [{ id: 2, handover: 'strange', on_trip: 1 }] });
  assert.equal(b.vehicles.length, 1);
  assert.deepEqual(b.drivers[0], { id: 2, full_name: '', active: true, vehicle_id: null, on_trip: false, handover: null });
});

test('one line per vehicle, with search and the three views', () => {
  const b = board();
  assert.deepEqual(counts(b), { vehicles: 4, taken: 3, free: 1, freeDrivers: 2 });
  assert.deepEqual(lines(b, '', 'all').map(l => [l.vehicle.id, l.driver ? l.driver.id : null]), [[1, 10], [2, 20], [3, null], [4, 50]]);
  assert.deepEqual(lines(b, '', 'free').map(l => l.vehicle.id), [3]);
  assert.deepEqual(lines(b, '', 'taken').map(l => l.vehicle.id), [1, 2, 4]);
  assert.deepEqual(lines(b, 'khalid', 'all').map(l => l.vehicle.id), [2]);
  assert.deepEqual(lines(b, 'coaster', 'all').map(l => l.vehicle.id), [3]);
});

test('the side panel offers the drivers without a vehicle first', () => {
  const b = board();
  assert.deepEqual(panelDrivers(b, 'free', '').map(d => d.id), [40, 30]);
  assert.deepEqual(panelDrivers(b, 'all', '').map(d => d.id), [60, 40, 30, 10, 20, 50]);
  assert.deepEqual(panelDrivers(b, 'all', 'saleh').map(d => d.id), [10]);
});

test('a free driver on a free line is one link, sent at once', () => {
  assert.deepEqual(dropPlan(board(), 30, 3), { kind: 'link', links: [{ vehicle_id: 3, driver_id: 30 }], needsReason: false });
});

test('a driver moved to a free line; dropping him on his own line does nothing', () => {
  assert.deepEqual(dropPlan(board(), 10, 3), { kind: 'link', links: [{ vehicle_id: 3, driver_id: 10 }], needsReason: false });
  assert.deepEqual(dropPlan(board(), 10, 1), { kind: 'nothing' });
  assert.deepEqual(dropPlan(board(), 999, 1), { kind: 'nothing' });
});

test('a taken line asks: replace, or swap when the dropped driver has a vehicle to give', () => {
  const free = dropPlan(board(), 30, 1);
  assert.equal(free.kind, 'occupied');
  if (free.kind !== 'occupied') return;
  assert.equal(free.current.id, 10);
  assert.deepEqual(free.replace, [{ vehicle_id: 1, driver_id: 30 }]);
  assert.equal(free.swap, null);
  const held = dropPlan(board(), 10, 2);
  assert.equal(held.kind, 'occupied');
  if (held.kind !== 'occupied') return;
  assert.deepEqual(held.swap, [{ vehicle_id: 2, driver_id: 10 }, { vehicle_id: 1, driver_id: 20 }]);
  assert.equal(held.needsReason, true);          // vehicle 2 was received in the app with a condition report
});

test('a trip running, a handover waiting for review and an inactive driver block the move', () => {
  assert.deepEqual(dropPlan(board(), 40, 3), { kind: 'blocked', why: 'trip', name: 'Omar Faisal' });
  assert.deepEqual(dropPlan(board(), 30, 4), { kind: 'blocked', why: 'review', name: 'Sami Nasser' });
  assert.deepEqual(dropPlan(board(), 60, 3), { kind: 'blocked', why: 'inactive', name: 'Old Driver' });
  assert.deepEqual(removePlan(board(), 4), { kind: 'blocked', why: 'review', name: 'Sami Nasser' });
  assert.match(blockedText({ why: 'trip', name: 'Omar Faisal' }, 'en'), /has a trip running/);
  assert.match(blockedText({ why: 'review', name: 'JED 9021' }, 'en'), /Vehicle Handover page/);
});

test('taking a driver off a line, and the reason a completed handover needs', () => {
  assert.deepEqual(removePlan(board(), 1), { kind: 'link', links: [{ vehicle_id: 1, driver_id: null }], needsReason: false });
  assert.deepEqual(removePlan(board(), 2), { kind: 'link', links: [{ vehicle_id: 2, driver_id: null }], needsReason: true });
  assert.deepEqual(removePlan(board(), 3), { kind: 'nothing' });
  assert.equal(reasonProblem('Driver left the company', 12, 'en'), '');
  assert.notEqual(reasonProblem('  a   b ', 12, 'en'), '');
});

test('what is sent, and how the last change is undone', () => {
  assert.deepEqual(linksBody('', [{ vehicle_id: 3, driver_id: 30 }], false, ''), { links: [{ vehicle_id: 3, driver_id: 30 }], confirm_replace: false });
  assert.deepEqual(linksBody('7', [{ vehicle_id: 1, driver_id: null }], true, ' moved to another site '),
    { links: [{ vehicle_id: 1, driver_id: null }], confirm_replace: true, company_id: 7, reason: 'moved to another site' });
  const changes = readChanges({ changes: [{ vehicle_id: 1, from_driver_id: 10, to_driver_id: null }, { vehicle_id: 2, from_driver_id: 20, to_driver_id: 10 }, null] });
  assert.deepEqual(undoLinks(changes), [{ vehicle_id: 1, driver_id: 10 }, { vehicle_id: 2, driver_id: 20 }]);
  assert.equal(doneText(board(), changes, 'en'), 'Ahmed Saleh is now on KSA 7781.');
  assert.equal(doneText(board(), [changes[0]], 'en'), 'Driver taken off the vehicle.');
});

test('small words', () => {
  assert.deepEqual(['Ahmed Saleh', 'omar', '  ', 'Abdul Rahman Al Saud'].map(initials), ['AS', 'O', '?', 'AS']);
  assert.equal(vehicleText(board().vehicles[0]), 'Toyota Hilux 2023');
  assert.equal(vehicleText(board().vehicles[2]), 'Toyota Coaster');
});

test('the page is in the menu for managers and works by drag, by tap and by keyboard', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /\{id:'assignment-board',emoji:'🔗',label:lang==='en'\?'Assignment Board':'لوحة ربط السائقين'/);
  assert.match(app, /\{tab==='assignment-board'&&<AssignmentBoard key=\{activeCompanyId\}/);
  assert.match(app, /n\.id!=='assignment-board'\|\|\['super_admin','company_admin','fleet_manager'\]\.includes\(me\.role\)/);
  const page = readFileSync(new URL('../src/AssignmentBoard.tsx', import.meta.url), 'utf8');
  for (const needed of ['draggable={canChange', 'onDragStart=', 'onDrop=', 'aria-pressed=', "role=\"dialog\"", 'undoLinks(']) assert.ok(page.includes(needed), needed);
  const css = readFileSync(new URL('../src/assignment-board.css', import.meta.url), 'utf8');
  for (const rule of css.split('}').map(r => r.trim()).filter(Boolean)) assert.match(rule.replace(/^@media[^{]+\{/, '').trim(), /^\.nq-ab/, rule.slice(0, 60));
});
