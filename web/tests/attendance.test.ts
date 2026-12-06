// The attendance sheet and the SOS list (src/attendanceUi.ts): run with `node --experimental-strip-types --test tests/*.test.ts`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  agoText, bannerText, clockOf, csvCell, dayOf, filterLines, hasPlace, minutesText, sheetCsv, sheetSummary, sortAlerts, stateText,
  type AttendanceLine, type SosAlert,
} from '../src/attendanceUi.ts';

const line = (change: Partial<AttendanceLine> = {}): AttendanceLine => ({
  id: 1, driver_id: 10, passenger_name: 'Sara Ali', vehicle_id: 5, plate_number: 'BUS 101', door_number: '12',
  checked_in_at: '2026-12-06T03:30:00+00:00', checked_out_at: '2026-12-06T04:10:00+00:00', system_closed: false, arrived_safe_at: null,
  state: 'done', minutes: 40, ...change,
});
const alert = (change: Partial<SosAlert> = {}): SosAlert => ({
  id: 1, driver_id: 10, name: 'Sara Ali', phone: '+966500000000', kind: 'passenger', vehicle_id: 5, plate_number: 'BUS 101',
  raised_at: '2026-12-06T05:00:00+00:00', latitude: 24.7, longitude: 46.7, accuracy_m: 12, acknowledged_at: null, acknowledged_by: '', note: '', ...change,
});

test('times are shown in Riyadh: the day and the 24-hour clock', () => {
  assert.equal(dayOf('2026-12-06T21:30:00+00:00'), '2026-12-07', 'half past midnight in Riyadh is the next day');
  assert.equal(clockOf('2026-12-06T03:30:00+00:00'), '06:30');
  assert.equal(clockOf(null), '');
});

test('the three states have words in both languages, and minutes read as hours and minutes', () => {
  assert.equal(stateText('on_board', 'en'), 'On board');
  assert.equal(stateText('no_check_out', 'en'), 'No check-out');
  assert.equal(stateText('done', 'ar'), 'مكتملة');
  assert.equal(minutesText(40, 'en'), '40 min');
  assert.equal(minutesText(125, 'en'), '2 h 5 min');
  assert.equal(minutesText(null, 'en'), '—');
});

test('the summary counts boardings, people, buses, who is on board and who never checked out', () => {
  const lines = [line(), line({ id: 2, state: 'on_board', checked_out_at: null, minutes: null }), line({ id: 3, driver_id: 11, vehicle_id: 6, state: 'no_check_out', minutes: null })];
  assert.deepEqual(sheetSummary(lines), { boardings: 3, passengers: 2, buses: 2, onBoard: 1, noCheckOut: 1 });
  assert.deepEqual(sheetSummary([]), { boardings: 0, passengers: 0, buses: 0, onBoard: 0, noCheckOut: 0 });
});

test('search finds a name, a plate or a door number in any letter case', () => {
  const lines = [line(), line({ id: 2, passenger_name: 'Omar', plate_number: 'BUS 202', door_number: '7' })];
  assert.equal(filterLines(lines, ' sara ').length, 1);
  assert.equal(filterLines(lines, 'bus 2').length, 1);
  assert.equal(filterLines(lines, '').length, 2);
  assert.equal(filterLines(lines, 'nobody').length, 0);
});

test('the export has one row per boarding, oldest first, and no check-out time for one that was never made', () => {
  const csv = sheetCsv([line({ id: 2, checked_in_at: '2026-12-06T12:00:00+00:00', checked_out_at: '2026-12-06T12:00:00+00:00', state: 'no_check_out', system_closed: true, minutes: null }), line({ arrived_safe_at: '2026-12-06T04:20:00+00:00' })], 'en');
  const rows = csv.split('\r\n');
  assert.equal(rows[0], 'Date,Passenger,Bus,Door number,Check-in,Check-out,Minutes,Status,Arrived safely');
  assert.equal(rows[1], '2026-12-06,Sara Ali,BUS 101,12,06:30,07:10,40,Completed,07:20');
  assert.equal(rows[2], '2026-12-06,Sara Ali,BUS 101,12,15:00,,,No check-out,');
  assert.match(sheetCsv([line()], 'ar').split('\r\n')[0], /^التاريخ,الراكب/);
});

test('a cell cannot become a formula, and commas and quotes are kept', () => {
  assert.equal(csvCell('=SUM(A1)'), "'=SUM(A1)");
  assert.equal(csvCell('+966'), "'+966");
  assert.equal(csvCell('Ali, "the tall"'), '"Ali, ""the tall"""');
  assert.equal(csvCell(null), '');
  assert.equal(csvCell(40), '40');
});

test('SOS: open alerts come first, and the strip names the newest', () => {
  const sorted = sortAlerts([alert({ id: 1, acknowledged_at: '2026-12-06T05:05:00+00:00' }), alert({ id: 2, raised_at: '2026-12-06T04:00:00+00:00' }), alert({ id: 3, raised_at: '2026-12-06T06:00:00+00:00' })]);
  assert.deepEqual(sorted.map((a) => a.id), [3, 2, 1]);
  assert.equal(bannerText([], 'en'), '');
  assert.equal(bannerText([alert()], 'en'), 'SOS: Sara Ali (BUS 101)');
  assert.equal(bannerText([alert({ plate_number: '' }), alert({ id: 2 })], 'en'), '2 open SOS alerts · latest: Sara Ali');
  assert.match(bannerText([alert()], 'ar'), /^نداء استغاثة: Sara Ali/);
});

test('SOS: an alert without a place is still an alert, and its age is said shortly', () => {
  assert.equal(hasPlace(alert()), true);
  assert.equal(hasPlace(alert({ latitude: null, longitude: null })), false);
  const at = Date.parse('2026-12-06T05:00:00+00:00');
  assert.equal(agoText('2026-12-06T05:00:00+00:00', at + 20000, 'en'), 'just now');
  assert.equal(agoText('2026-12-06T05:00:00+00:00', at + 7 * 60000, 'en'), '7 min ago');
  assert.equal(agoText('2026-12-06T05:00:00+00:00', at + 3 * 3600000, 'en'), '3 h ago');
  assert.equal(agoText('2026-12-06T05:00:00+00:00', at + 72 * 3600000, 'en'), '3 days ago');
});
