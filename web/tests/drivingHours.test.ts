// Driving hours page: reading the server's answer, the status of each driver, the rules form and the export.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { TGA, hm, readReport, readSettings, reportCsv, settingsBody, settingsProblem, shown, sorted, status, summary, typed, withTga } from '../src/drivingHoursUi.ts';

const answer = { enabled: true, days: 7, drivers: [
  { driver_id: 1, name: 'Ahmed Saleh', vehicle_class: 'HV', state: { driving_now: true, since_break_min: 290, today_min: 400, week_min: 1500, break_due_in_min: -20,
    findings: [{ check: 'continuous', at: '2026-12-13T09:30:00+00:00', over_min: 20 }, { check: 'nap', at: 'x', over_min: 1 }] } },
  { driver_id: 2, name: 'Yousef Ali', vehicle_class: 'LV', state: { driving_now: true, since_break_min: 250, today_min: 250, week_min: 600, break_due_in_min: 20, findings: [] } },
  { driver_id: 3, name: 'Badr Omar', vehicle_class: 'BU', state: { driving_now: false, since_break_min: 0, today_min: 0, week_min: 0, break_due_in_min: null,
    findings: [{ check: 'daily', at: '2026-12-11T20:59:00+00:00', over_min: 45 }] } },
  null,
] };

test('the report is read safely', () => {
  const r = readReport(answer);
  assert.equal(r.rows.length, 3);
  assert.deepEqual(r.rows[0].findings, [{ check: 'continuous', at: '2026-12-13T09:30:00+00:00', over_min: 20 }]);
  assert.equal(r.rows[2].break_due_in_min, null);
  assert.deepEqual(readReport(null), { enabled: true, days: 7, rows: [] });
  assert.deepEqual(summary(r), { driving: 2, overdue: 1, findings: 2, drivers: 2 });
});

test('each driver says where he stands now, overdue first', () => {
  const r = readReport(answer);
  assert.deepEqual(status(r.rows[0], 'en'), { tone: 'over', text: 'Break overdue by 20 min' });
  assert.deepEqual(status(r.rows[1], 'en'), { tone: 'soon', text: 'Break in 20 min' });
  assert.deepEqual(status(r.rows[2], 'ar'), { tone: 'idle', text: 'لا يقود' });
  assert.deepEqual(sorted(r.rows, '').map(x => x.driver_id), [1, 3, 2]);
  assert.deepEqual(sorted(r.rows, 'yous').map(x => x.driver_id), [2]);
  assert.equal(hm(95, 'en'), '1 h 35'); assert.equal(hm(120, 'en'), '2 h'); assert.equal(hm(40, 'ar'), '40 د');
});

test('the export has a line per breach and a line for a driver without one', () => {
  const csv = reportCsv(readReport(answer), 'en').trim().split('\n');
  assert.equal(csv[0], 'Driver,Vehicle class,Today,This week,Check,When (Riyadh),Minutes over');
  assert.equal(csv.length, 4);
  assert.match(csv[1], /^Ahmed Saleh,HV,6 h 40,25 h,Break overdue,.+,20$/);
  assert.match(csv[2], /^Yousef Ali,LV,4 h 10,10 h,,,$/);
});

test('the rules start with the TGA values and nonsense is caught before saving', () => {
  const s = readSettings(null);
  assert.equal(s.enabled, true);
  assert.deepEqual(s.classes.BU, TGA);
  assert.equal(shown('continuous_min', 270), '4.5'); assert.equal(shown('break_min', 45), '45'); assert.equal(shown('extended_days', 2), '2');
  assert.equal(typed('continuous_min', '4,25'), 255); assert.equal(typed('break_min', '30'), 30); assert.ok(Number.isNaN(typed('daily_min', '')));
  assert.equal(settingsProblem(s, 'en'), '');
  const bad = { ...s, classes: { ...s.classes, LV: { ...s.classes.LV, extended_daily_min: 500 } } };
  assert.match(settingsProblem(bad, 'en'), /longer day/);
  const empty = { ...s, classes: { ...s.classes, HV: { ...s.classes.HV, daily_min: NaN } } };
  assert.match(settingsProblem(empty, 'en'), /Heavy truck: Driving a day must be from 120 to 900/);
  const stored = readSettings({ settings: { enabled: false, checks: { rest: false }, classes: { BU: { daily_min: 600, break_min: 3 } } } });
  assert.equal(stored.enabled, false); assert.equal(stored.checks.rest, false); assert.equal(stored.classes.BU.daily_min, 600); assert.equal(stored.classes.BU.break_min, 45);
  assert.deepEqual(withTga(stored).classes.BU, TGA);
  assert.deepEqual(settingsBody('4', s).company_id, 4); assert.equal('company_id' in settingsBody('', s), false);
});

test('the page is in the menu after Geofence Location, for the managers', () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  assert.match(app, /\{id:'driving-hours',emoji:'⏱️',label:lang==='en'\?'Driving Hours':'ساعات القيادة'/);
  assert.match(app, /\['safety','driving-hours','journeys','road-speed','configuration','privacy-audit','recognition'\]/);
  assert.match(app, /\{tab==='driving-hours'&&<DrivingHours key=\{activeCompanyId\}/);
  const page = readFileSync(new URL('../src/DrivingHours.tsx', import.meta.url), 'utf8');
  assert.match(page, /\/api\/v1\/fleet\/driving-hours\/settings/);
  assert.match(page, /Nothing here lowers a driver\\'s score/);
  const css = readFileSync(new URL('../src/driving-hours.css', import.meta.url), 'utf8');
  for (const rule of css.split('\n').filter(l => l.includes('{'))) assert.ok(rule.startsWith('.nq-dh'), rule);
});
