import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { counts, initials, mailAction, roleLabel, rowsFor, type UserRow } from '../src/usersAccessUi.ts';

const U = (id: number, role: string, company: number | null, active = true, name = `User ${id}`, email = `u${id}@x.sa`): UserRow =>
  ({ id, role, company_id: company, is_active: active, full_name: name, email });
const users = [U(1, 'company_admin', 7, true, 'Sara Ali'), U(2, 'fleet_manager', 7, false, 'Omar Saleh'), U(3, 'driver', 7, true, 'Ahmed', '0550@login.nuqati.invalid'),
  U(4, 'driver', 8), U(5, 'super_admin', null, true, 'Root Admin')];

test('drivers are apart from the company users, and the platform has its own view', () => {
  assert.deepEqual(rowsFor(users, 'company', '7', '', 'all', 'all').map(u => u.id), [2, 1]);       // pending first, then by name
  assert.deepEqual(rowsFor(users, 'drivers', '7', '', 'all', 'all').map(u => u.id), [3]);
  assert.deepEqual(rowsFor(users, 'platform', '', '', 'all', 'all').map(u => u.id), [5]);
  assert.deepEqual(rowsFor(users, 'company', '7', 'sara', 'all', 'all').map(u => u.id), [1]);
  assert.deepEqual(rowsFor(users, 'company', '7', '', 'active', 'all').map(u => u.id), [1]);
  assert.deepEqual(rowsFor(users, 'company', '7', '', 'all', 'fleet_manager').map(u => u.id), [2]);
  assert.deepEqual(counts(users, '7'), { company: 2, drivers: 1, platform: 1 });
});

test('the ⋮ menu sends an invitation while pending and a reminder once active; never to drivers', () => {
  assert.equal(mailAction(users[1], 'en'), 'Send invitation');
  assert.equal(mailAction(users[0], 'ar'), 'إرسال تذكير بالدخول');
  assert.equal(mailAction(users[2], 'en'), null);
  assert.equal(initials('Sara Ali'), 'SA'); assert.equal(initials(' '), '?');
  assert.equal(roleLabel('fleet_manager', 'ar'), 'مدير الأسطول');
  const page = readFileSync(new URL('../src/UsersAccess.tsx', import.meta.url), 'utf8');
  assert.match(page, /\['drivers', en \? 'Drivers' : 'السائقون', n\.drivers\]/);
  assert.match(page, /!!mail && \{ id: 'mail'/);
  assert.doesNotMatch(page, /Registered users|Send invitation \/ Reminder/);
});
