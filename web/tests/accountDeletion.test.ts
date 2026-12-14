// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/accountDeletionUi.ts: the words of deleting an account and the check of a public request's contact details
// (the server's is backend/app/account_deletion_logic.clean_contact).
import test from 'node:test';
import assert from 'node:assert/strict';
import { PUBLIC_PATH, contactOk, exportFileName, sourceLabel, statusLabel, whatHappens } from '../src/accountDeletionUi.ts';

test('every status and source has words in both languages; an unknown one is shown as it is', () => {
  for (const s of ['pending', 'completed', 'declined', 'cancelled']) {
    assert.notEqual(statusLabel(s, 'en'), s);
    assert.ok(/[؀-ۿ]/.test(statusLabel(s, 'ar')), s);
  }
  for (const s of ['app', 'web', 'public']) assert.ok(/[؀-ۿ]/.test(sourceLabel(s, 'ar')), s);
  assert.equal(statusLabel('new', 'en'), 'new');
  assert.match(sourceLabel('public', 'en'), /confirm who it is/);
});

test('what happens is said the same way in both languages, and says the account cannot be restored', () => {
  assert.equal(whatHappens('en').length, whatHappens('ar').length);
  assert.ok(whatHappens('en').some(line => line.includes('cannot be restored')));
  assert.ok(whatHappens('en').some(line => line.includes('30 days')));
  assert.ok(whatHappens('ar').some(line => line.includes('لا يمكن استعادة الحساب')));
});

test('a public request needs an email address or a phone number', () => {
  for (const ok of ['ahmed@company.sa', '+966 50 123 4567', '0501234567', '(050) 123-4567']) assert.equal(contactOk(ok), true, ok);
  for (const bad of ['', 'ahmed', '12345', 'call me at 0501234567', 'a@b', '+9665012345678901234']) assert.equal(contactOk(bad), false, bad);
});

test('the public page lives at /delete-account and the copy has a dated name', () => {
  assert.equal(PUBLIC_PATH, '/delete-account');
  assert.equal(exportFileName(new Date(Date.UTC(2026, 11, 14, 23, 0))), 'nuqati-my-data-20261214.json');
});
