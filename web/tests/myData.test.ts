// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/myDataUi.ts: the name of the file "Download my data" saves (the server's is backend/app/features/account_export.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import { exportFileName } from '../src/myDataUi.ts';

test('the copy of one\'s data has a dated name, in UTC like the server', () => {
  assert.equal(exportFileName(new Date(Date.UTC(2026, 11, 14, 23, 0))), 'nuqati-my-data-20261214.json');
  assert.equal(exportFileName(new Date(Date.UTC(2027, 0, 5, 0, 30))), 'nuqati-my-data-20270105.json');
});
