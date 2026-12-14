// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/accountUi.ts: the same password rule as backend/app/dashboard_password.py (test_account_notices_logic.py checks
// the word list is the same) and the words of My account.
import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanName, nameProblem, passwordProblem, problemText, serverText } from '../src/accountUi.ts';

test('long or mixed passwords pass without forcing symbols or capitals', () => {
  for (const ok of ['correct horse battery staple', 'Riyadh-Khobar-2026-blue', 'سيارتي الزرقاء ٢٠٢٦', 'k8#Lq!2mZp7v']) {
    assert.equal(passwordProblem(ok, 'ahmed@company.sa'), '', ok);
  }
});

test('length, guessable passwords, the email name and a mismatch are each named', () => {
  assert.equal(passwordProblem('short1!'), 'length');
  assert.equal(passwordProblem('x'.repeat(129)), 'length');
  for (const weak of ['Password2026!', 'Nuqati@123456', 'qwertyuiop12', '123456789012', '١٢٣٤٥٦٧٨٩٠١٢', 'abababababab', 'Welcome2026##']) {
    assert.equal(passwordProblem(weak), 'weak', weak);
  }
  assert.equal(passwordProblem('mohammed.alharbi-2026', 'mohammed.alharbi@company.sa'), 'weak');
  assert.equal(passwordProblem('MyAliCar-2026-Blue', 'ali@company.sa'), '');
  assert.equal(passwordProblem('correct horse battery staple', '', 'correct horse battery'), 'mismatch');
});

test('every problem has words in both languages, and none for no problem', () => {
  for (const p of ['length', 'weak', 'mismatch'] as const) {
    assert.ok(problemText(p, 'en').length > 5);
    assert.ok(/[؀-ۿ]/.test(problemText(p, 'ar')));
  }
  assert.equal(problemText('', 'ar'), '');
});

test("the server's sentences are said in Arabic; others are shown as written", () => {
  assert.equal(serverText('Error: Current password is incorrect', 'ar'), 'كلمة المرور الحالية غير صحيحة');
  assert.equal(serverText('Error: Current password is incorrect', 'en'), 'Current password is incorrect');
  assert.equal(serverText('Something new', 'ar'), 'Something new');
});

test('a name is trimmed and needs 2 to 160 characters', () => {
  assert.equal(cleanName('  Ahmed   Al  Harbi '), 'Ahmed Al Harbi');
  assert.equal(nameProblem(' A '), true);
  assert.equal(nameProblem('Ahmed'), false);
  assert.equal(nameProblem('x'.repeat(161)), true);
});
