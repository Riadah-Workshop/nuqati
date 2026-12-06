// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/changeLogUi.ts, which has no imports on purpose.
import test from 'node:test';
import assert from 'node:assert/strict';
import { TABLES, actionLabel, fieldLabel, fieldRows, summary, tableLabel, valueText, whoText } from '../src/changeLogUi.ts';

test('a table is named in the words of the dashboard, in both languages; an unknown one by its own name', () => {
  assert.equal(tableLabel('vehicles', 'en'), 'Vehicle');
  assert.equal(tableLabel('vehicles', 'ar'), 'مركبة');
  assert.equal(tableLabel('some_new_table', 'en'), 'some new table');
  for (const [name, words] of Object.entries(TABLES)) {
    assert.ok(words[0] && /[؀-ۿ]/.test(words[1]), name);
  }
});

test('the three kinds of change have words', () => {
  assert.deepEqual(['INSERT', 'UPDATE', 'DELETE'].map((a) => actionLabel(a, 'en')), ['Added', 'Changed', 'Removed']);
  assert.deepEqual(['INSERT', 'UPDATE', 'DELETE'].map((a) => actionLabel(a, 'ar')), ['إضافة', 'تعديل', 'حذف']);
});

test('values read as text: nothing, yes and no, hidden, objects', () => {
  assert.equal(valueText(null, 'en'), '—');
  assert.equal(valueText('', 'en'), '—');
  assert.equal(valueText(true, 'en'), 'Yes');
  assert.equal(valueText(false, 'ar'), 'لا');
  assert.equal(valueText(0, 'en'), '0');
  assert.equal(valueText('[hidden]', 'en'), 'Hidden (secret or location)');
  assert.equal(valueText({ a: 1 }, 'en'), '{"a":1}');
  assert.equal(valueText('ABC 1200', 'en'), 'ABC 1200');
});

test('who: the account with its role in words, an account without a name, or the system with the database role', () => {
  assert.equal(whoText({ actor_label: 'Sara Al-Otaibi · fleet_manager', actor_user_id: 2, db_role: 'nuqati' }, 'en'), 'Sara Al-Otaibi · Fleet manager');
  assert.equal(whoText({ actor_label: 'Sara Al-Otaibi · fleet_manager', actor_user_id: 2, db_role: 'nuqati' }, 'ar'), 'Sara Al-Otaibi · مدير الأسطول');
  assert.equal(whoText({ actor_label: 'A · B · unknown_role', actor_user_id: 2, db_role: 'nuqati' }, 'en'), 'A · B · unknown_role');
  assert.equal(whoText({ actor_label: null, actor_user_id: 9, db_role: 'nuqati' }, 'en'), 'Account #9');
  assert.equal(whoText({ actor_label: null, actor_user_id: null, db_role: 'postgres' }, 'en'), 'System or direct database access (postgres)');
});

test('fields: a change has before and after, an addition only after, a removal only before', () => {
  assert.deepEqual(fieldRows({ action: 'UPDATE', changes: { odometer_km: [1000, 1500] } }), [{ field: 'odometer_km', before: 1000, after: 1500 }]);
  assert.deepEqual(fieldRows({ action: 'INSERT', changes: { plate_number: 'A 1' } }), [{ field: 'plate_number', before: null, after: 'A 1' }]);
  assert.deepEqual(fieldRows({ action: 'DELETE', changes: { plate_number: 'A 1' } }), [{ field: 'plate_number', before: 'A 1', after: null }]);
  // an INSERT whose value happens to be a list is not read as before/after
  assert.deepEqual(fieldRows({ action: 'INSERT', changes: { tags: ['a', 'b'] } }), [{ field: 'tags', before: null, after: ['a', 'b'] }]);
});

test('the summary names up to three fields, skips the id and counts the rest', () => {
  assert.equal(fieldLabel('odometer_km'), 'odometer km');
  assert.equal(summary({ action: 'UPDATE', changes: { odometer_km: [1, 2], door_number: ['a', 'b'] } }, 'en'), 'odometer km, door number');
  assert.equal(summary({ action: 'INSERT', changes: { id: 1, a: 1, b: 2, c: 3, d: 4, e: 5 } }, 'en'), 'a, b, c +2 more');
  assert.equal(summary({ action: 'INSERT', changes: { id: 1, a: 1, b: 2, c: 3, d: 4 } }, 'ar'), 'a، b، c +1 أخرى');
});
