// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/accountTypeUi.ts, which has no imports on purpose.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ACCOUNT_TYPES, accountAddedMessage, accountNameLabel, accountTypeHint, accountTypeLabel, accountTypeOf, addAccountLabel,
  countByType, countsText, createBody, isIndividual, siteIsValid, siteRequired, siteToSend,
} from '../src/accountTypeUi.ts';

const company = { account_type: 'company' };
const person = { account_type: 'individual' };

test('an account is a company unless the server says individual (older servers send nothing)', () => {
  assert.equal(accountTypeOf(person), 'individual');
  assert.equal(accountTypeOf(company), 'company');
  assert.equal(accountTypeOf({}), 'company');
  assert.equal(accountTypeOf({ account_type: null }), 'company');
  assert.equal(accountTypeOf({ account_type: 'person' }), 'company');
  assert.equal(accountTypeOf(undefined), 'company');
  assert.equal(accountTypeOf(null), 'company');
  assert.equal(isIndividual(person), true);
  assert.equal(isIndividual(company), false);
  assert.equal(isIndividual(undefined), false, 'while the accounts are loading the form behaves as for a company');
});

test('both types have a name in English and Arabic, and the two differ', () => {
  assert.deepEqual([...ACCOUNT_TYPES], ['company', 'individual']);
  for (const lang of ['en', 'ar'] as const) {
    const names = ACCOUNT_TYPES.map(type => accountTypeLabel(type, lang));
    assert.equal(new Set(names).size, 2);
    for (const type of ACCOUNT_TYPES) {
      assert.ok(accountTypeHint(type, lang).length > 20);
      assert.ok(accountNameLabel(type, lang).length > 2);
      assert.ok(addAccountLabel(type, lang).length > 2);
      assert.ok(accountAddedMessage(type, lang).endsWith('.'));
    }
  }
  assert.equal(accountTypeLabel('company', 'en'), 'Company');
  assert.equal(accountTypeLabel('individual', 'en'), 'Individual');
  assert.equal(accountTypeLabel('individual', 'ar'), 'فرد');
});

test('the name field asks for a company name or a full name', () => {
  assert.equal(accountNameLabel('company', 'en'), 'Company name');
  assert.equal(accountNameLabel('individual', 'en'), 'Full name');
  assert.equal(accountNameLabel('company', 'ar'), 'اسم الشركة');
  assert.equal(accountNameLabel('individual', 'ar'), 'الاسم الكامل');
  assert.equal(addAccountLabel('individual', 'en'), 'Add individual');
  assert.equal(accountAddedMessage('company', 'en'), 'Company added.');
});

test('a driver of an individual needs no site; a driver of a company needs one of two or more characters', () => {
  assert.equal(siteRequired(person), false);
  assert.equal(siteRequired(company), true);
  assert.equal(siteRequired(undefined), true);
  assert.equal(siteIsValid(person, ''), true);
  assert.equal(siteIsValid(person, 'North'), true);
  assert.equal(siteIsValid(company, ''), false);
  assert.equal(siteIsValid(company, ' '), false);
  assert.equal(siteIsValid(company, 'A'), false);
  assert.equal(siteIsValid(company, ' AB '), true);
  assert.equal(siteIsValid(company, 'North'), true);
});

test('what the driver form sends as the site', () => {
  assert.equal(siteToSend(person, ''), '');
  assert.equal(siteToSend(person, 'left over from a company'), '', 'a person never sends a site');
  assert.equal(siteToSend(company, '  North '), 'North');
  assert.equal(siteToSend(company, ''), '');
});

test('the body of the create request carries the trimmed name and a valid type', () => {
  assert.deepEqual(createBody('  Acme Transport ', 'company'), { name: 'Acme Transport', account_type: 'company' });
  assert.deepEqual(createBody('Sara Ali', 'individual'), { name: 'Sara Ali', account_type: 'individual' });
  assert.equal(createBody('X Y', 'person' as never).account_type, 'company', 'a value the server would refuse is never sent');
});

test('the accounts list header counts each type and reads well', () => {
  const counts = countByType([company, person, person, {}, { account_type: 'person' }]);
  assert.deepEqual(counts, { company: 3, individual: 2 });
  assert.equal(countsText(counts, 'en'), '3 companies · 2 individuals');
  assert.equal(countsText({ company: 1, individual: 1 }, 'en'), '1 company · 1 individual');
  assert.equal(countsText({ company: 0, individual: 0 }, 'en'), '0 companies · 0 individuals');
  assert.equal(countsText(counts, 'ar'), '3 شركة · 2 فرد');
  assert.deepEqual(countByType([]), { company: 0, individual: 0 });
});
