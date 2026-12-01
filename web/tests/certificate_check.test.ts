// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests the parts of src/recognitionUi.ts behind the QR code and the public check page: the issue date, the certificate number
// (typed, scanned or read from a page address), the address the QR code opens, and the words of the check page.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  CERTIFICATE_ALPHABET, CHECK_NOTE, certificateNumberFromSearch, certificateText, checkFailure, checkedAward, checkedStatus,
  issueDateText, normaliseCertificateNumber, verifyUrl,
} from '../src/recognitionUi.ts';

const NUMBER = 'NQ-7KQ2-M9XD-R4TN';

test('the issue date is the Saudi day, written out, in Gregorian with Western digits', () => {
  assert.equal(issueDateText('2026-12-01T09:00:00Z', 'en'), '1 December 2026');
  assert.equal(issueDateText('2026-12-01T09:00:00Z', 'ar'), '1 ديسمبر 2026');
  // 21:00 UTC is midnight in Riyadh: already the next day there
  assert.equal(issueDateText('2026-12-01T21:00:00Z', 'en'), '2 December 2026');
  assert.equal(issueDateText('2026-12-01T20:59:59Z', 'en'), '1 December 2026');
  assert.equal(issueDateText('2026-12-31T22:00:00Z', 'en'), '1 January 2027');
  assert.equal(issueDateText('2026-03-05T00:10:00+03:00', 'en'), '5 March 2026');
});

test('a missing or unreadable issue date gives nothing rather than "Invalid Date"', () => {
  for (const value of [null, undefined, '', 'not a date', '2026-13-45']) assert.equal(issueDateText(value as never, 'en'), '', String(value));
});

test('the certificate says when it was issued only when it is told, in both languages', () => {
  const award = { name: 'Ahmed Ali', kind: 'rank', rank: 1, score: 97, certificate_no: NUMBER };
  const without = certificateText(award, '2026-10', 'higher_is_better');
  assert.equal(without.issued, null);
  const withDate = certificateText(award, '2026-10', 'higher_is_better', '2026-12-01T21:30:00Z');
  assert.deepEqual(withDate.issued, { en: 'Issued on 2 December 2026', ar: 'تاريخ الإصدار 2 ديسمبر 2026' });
  assert.equal(withDate.number, NUMBER);
  assert.match(withDate.scan.en, /Scan/);
  assert.match(withDate.scan.ar, /امسح/);
});

test('a certificate number is read the same way however it was typed', () => {
  for (const typed of [NUMBER, NUMBER.toLowerCase(), '7KQ2M9XDR4TN', ' nq-7kq2 m9xd r4tn ', 'NQ7KQ2M9XDR4TN'.replace('NQ', 'NQ-')]) {
    assert.equal(normaliseCertificateNumber(typed), NUMBER, typed);
  }
});

test('things that are not certificate numbers are refused', () => {
  const bad = ['', 'NQ-', 'NQ-7KQ2-M9XD', 'NQ-7KQ2-M9XD-R4TNN', 'NQ-0000-0000-0000', 'NQ-7KQ2-M9XD-R4TI', 'NQ-7KQ2-M9XD-R4T<', '../etc/passwd', 'null', 'undefined'];
  for (const value of bad) assert.equal(normaliseCertificateNumber(value), null, value);
  for (const value of [null, undefined, 5, {}, []]) assert.equal(normaliseCertificateNumber(value), null);
});

test('the alphabet has no 0 O 1 I L U and 30 characters (the same as the server; a contract test compares the two files)', () => {
  assert.equal(CERTIFICATE_ALPHABET.length, 30);
  for (const ch of '01OILU') assert.ok(!CERTIFICATE_ALPHABET.includes(ch), ch);
  assert.equal(new Set(CERTIFICATE_ALPHABET).size, 30);
});

test('the QR code opens the dashboard address with the number, whatever the trailing slash', () => {
  assert.equal(verifyUrl('https://fleet.example.com', NUMBER), `https://fleet.example.com/?certificate=${NUMBER}`);
  assert.equal(verifyUrl('https://fleet.example.com/', NUMBER), `https://fleet.example.com/?certificate=${NUMBER}`);
  assert.equal(verifyUrl('http://localhost:5173', NUMBER), `http://localhost:5173/?certificate=${NUMBER}`);
});

test('the number is read back from a page address, whatever else is in it', () => {
  assert.equal(certificateNumberFromSearch(`?certificate=${NUMBER}`), NUMBER);
  assert.equal(certificateNumberFromSearch(`?x=1&certificate=${NUMBER.toLowerCase()}&y=2`), NUMBER);
  assert.equal(certificateNumberFromSearch(`?certificate=${encodeURIComponent(' nq-7kq2 m9xd r4tn ')}`), NUMBER);
  assert.equal(certificateNumberFromSearch(`?certificate=NQ-7KQ2-M9XD-R4TN#top`), NUMBER);
  assert.equal(certificateNumberFromSearch('?certificate='), null);
  assert.equal(certificateNumberFromSearch('?certificate=abc'), null);
  assert.equal(certificateNumberFromSearch('?certificate=%E0%A4%A'), null, 'a broken escape is not a number');
  assert.equal(certificateNumberFromSearch('?other=1'), null);
  assert.equal(certificateNumberFromSearch(''), null);
  // what verifyUrl builds is what certificateNumberFromSearch reads
  assert.equal(certificateNumberFromSearch(new URL(verifyUrl('https://fleet.example.com', NUMBER)).search), NUMBER);
});

test('the check page names the award in both languages, for each rank and for most improved', () => {
  assert.deepEqual(checkedAward({ kind: 'rank', rank: 1 }), { en: 'Best Driver', ar: 'أفضل سائق' });
  assert.deepEqual(checkedAward({ kind: 'rank', rank: 2 }), { en: 'Second Place Driver', ar: 'سائق المركز الثاني' });
  assert.deepEqual(checkedAward({ kind: 'rank', rank: 3 }), { en: 'Third Place Driver', ar: 'سائق المركز الثالث' });
  assert.deepEqual(checkedAward({ kind: 'most_improved', rank: null }), { en: 'Most Improved Driver', ar: 'السائق الأكثر تحسناً' });
});

test('valid and revoked read differently, and anything that is not "valid" is never shown as valid', () => {
  assert.equal(checkedStatus('valid').tone, 'valid');
  assert.match(checkedStatus('valid').en, /^Valid/);
  for (const status of ['revoked', '', 'VALID', 'ok', 'pending']) {
    assert.equal(checkedStatus(status).tone, 'revoked', status);
    assert.doesNotMatch(checkedStatus(status).en, /^Valid/);
  }
  assert.match(checkedStatus('revoked').en, /revoked/);
  assert.match(checkedStatus('revoked').ar, /إلغاء/);
});

test('every failure has its own words in both languages and none of them says "valid"', () => {
  const texts = (['invalid', 'missing', 'busy', 'error'] as const).map((kind) => checkFailure(kind));
  assert.equal(new Set(texts.map((t) => t.en)).size, 4);
  for (const text of texts) {
    assert.ok(text.en.length > 20 && text.ar.length > 20);
    assert.doesNotMatch(text.en, /\bvalid certificate\b/i);
  }
  assert.match(checkFailure('missing').en, /not genuine/);
});

test('the note under every result says what the page does not show', () => {
  assert.match(CHECK_NOTE.en, /does not show who received it/);
  assert.match(CHECK_NOTE.ar, /ولا تعرض اسم صاحبها/);
});
