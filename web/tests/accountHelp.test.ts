// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/accountHelpUi.ts: who gets the "choose your own password" screen, and who may send a reset link or unlock a sign-in
// (the server's rules are in backend/app/features/auth_accounts.py and backend/app/auth.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import { canSendResetLink, canUnlock, mustChooseOwnPassword, resetSentText, unlockedText } from '../src/accountHelpUi.ts';

const superAdmin = { id: 1, role: 'super_admin' };
const companyAdmin = { id: 2, role: 'company_admin' };
const row = (role: string, extra: Partial<{ id: number; is_active: boolean; is_root: boolean; email: string }> = {}) =>
  ({ id: 9, role, is_active: true, email: 'person@example.com', ...extra });

test('a password an administrator chose: only that screen until the person chooses their own', () => {
  assert.equal(mustChooseOwnPassword({ role: 'fleet_manager', must_change_password: true }), true);
  assert.equal(mustChooseOwnPassword({ role: 'fleet_manager', must_change_password: false }), false);
  assert.equal(mustChooseOwnPassword({ role: 'fleet_manager' }), false);
  assert.equal(mustChooseOwnPassword(null), false);
  // a Super Admin signed in as the person does not choose the person's password
  assert.equal(mustChooseOwnPassword({ role: 'fleet_manager', must_change_password: true, impersonated_by: { id: 1 } }), false);
});

test('a reset link goes to an active dashboard account, never a driver, the root or oneself', () => {
  assert.equal(canSendResetLink(superAdmin, row('company_admin')), true);
  assert.equal(canSendResetLink(superAdmin, row('workshop_staff')), true);
  assert.equal(canSendResetLink(superAdmin, row('driver')), false);
  assert.equal(canSendResetLink(superAdmin, row('fleet_manager', { email: 'driver-x@login.nuqati.invalid' })), false);
  assert.equal(canSendResetLink(superAdmin, row('fleet_manager', { is_active: false })), false);
  assert.equal(canSendResetLink(superAdmin, row('super_admin', { is_root: true })), false);
  assert.equal(canSendResetLink(superAdmin, row('fleet_manager', { id: 1 })), false);
  assert.equal(canSendResetLink(companyAdmin, row('fleet_manager')), true);
  assert.equal(canSendResetLink(companyAdmin, row('representative')), true);
  assert.equal(canSendResetLink(companyAdmin, row('company_admin')), false);
  assert.equal(canSendResetLink({ id: 3, role: 'fleet_manager' }, row('representative')), false);
});

test('a company admin may also unlock the drivers of the company', () => {
  assert.equal(canUnlock(superAdmin, row('driver')), true);
  assert.equal(canUnlock(superAdmin, row('fleet_manager', { is_active: false })), true);
  assert.equal(canUnlock(companyAdmin, row('driver')), true);
  assert.equal(canUnlock(companyAdmin, row('company_admin')), false);
  assert.equal(canUnlock(companyAdmin, row('workshop_staff')), false);
  assert.equal(canUnlock(superAdmin, row('super_admin', { is_root: true })), false);
});

test('the notes say what happened, in both languages', () => {
  assert.match(resetSentText('a@b.c', 'en'), /a@b\.c.*30 minutes/);
  assert.match(resetSentText('a@b.c', 'ar'), /a@b\.c/);
  assert.notEqual(unlockedText(2, 'en'), unlockedText(0, 'en'));
  assert.notEqual(unlockedText(1, 'ar'), unlockedText(1, 'en'));
});
