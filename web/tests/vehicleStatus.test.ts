import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { VEHICLE_STATUSES, asksToActivateParked, asksToRemoveDriver, changeProblem, choicesFor, eventLine, readHistory, readStatus, statusBody, statusName } from '../src/vehicleStatusUi.ts';

test('five statuses, the change form and the answers that ask first', () => {
  assert.equal(readStatus('in_workshop'), 'in_workshop'); assert.equal(readStatus(undefined), 'active'); assert.equal(readStatus('sold'), 'active');
  assert.equal(statusName('accident', 'ar'), 'حادث');
  assert.equal(changeProblem('active', 'active', '', '', '2026-12-16', 'en'), 'Choose another status');
  assert.equal(changeProblem('active', 'accident', 'Hit', '', '2026-12-16', 'en'), 'An accident needs its date');
  assert.equal(changeProblem('active', 'accident', 'Hit', '2026-12-17', '2026-12-16', 'en'), 'The accident date cannot be in the future');
  assert.equal(changeProblem('active', 'accident', '', '2026-12-15', '2026-12-16', 'en'), 'An accident needs a short note');
  assert.match(changeProblem('active', 'parked', '', '', '2026-12-16', 'en'), /by themselves/, 'Active and Parked are automatic (20 December 2026)');
  assert.equal(changeProblem('active', 'in_workshop', '', '', '2026-12-16', 'en'), '');
  assert.equal(changeProblem('in_workshop', 'in_service', '', '', '2026-12-16', 'en'), '');
  assert.match(changeProblem('parked', 'in_service', '', '', '2026-12-16', 'en'), /already in service/);
  assert.deepEqual(choicesFor('active'), ['in_workshop', 'accident']);
  assert.deepEqual(choicesFor('accident'), ['in_workshop', 'in_service']);
  assert.deepEqual([...VEHICLE_STATUSES], ['active', 'parked', 'in_workshop', 'accident'], 'Inactive is gone');
  assert.equal(statusName('inactive', 'en'), 'Inactive', 'old history still reads');
  assert.deepEqual(statusBody('accident', ' Rear hit ', '2026-12-15', true), { status: 'accident', confirm_unassign: true, note: 'Rear hit', accident_on: '2026-12-15' });
  assert.deepEqual(statusBody('in_service', '', '2026-12-15', false), { status: 'in_service', confirm_unassign: false });
  assert.ok(asksToRemoveDriver('Error: Ahmed drives RUH 1. Confirm to remove him from it.'));
  assert.ok(asksToActivateParked('Error: RUH 1 is Parked. Make it Active to give it a driver.'));
  assert.ok(!asksToActivateParked('Error: RUH 1 is In workshop. Only an Active vehicle can have a driver.'));
});

test('the history lines', () => {
  const [change, driven] = readHistory({ events: [
    { id: 2, kind: 'change', from: 'active', to: 'in_workshop', note: 'Brakes', at: '2026-12-16T08:00:00Z', by: 'Sara', driver: 'Ahmed' },
    { id: 1, kind: 'driven', to: 'in_workshop', at: '2026-12-16T09:00:00Z', driver: 'Ahmed' }, { bad: true }] });
  assert.equal(eventLine(change, 'en'), 'Active → In workshop · by Sara · Ahmed removed');
  assert.equal(eventLine(driven, 'en'), 'Driven by Ahmed while In workshop');
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /<VehicleStatusCard key=\{'status-'\+target\.id\}/);
  assert.match(app, /\?activate_parked=true`,\{method:'PATCH'/);
  assert.match(app, /\(vehicleViewState==='all'\|\|readStatus\(v\.status\)===vehicleViewState\)/);
  const board = readFileSync(new URL('../src/AssignmentBoard.tsx', import.meta.url), 'utf8');
  assert.match(board, /linksBody\(companyId, links, confirmed, why, true\)/);
});
