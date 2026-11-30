// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/serviceRecordsUi.ts, which has no imports on purpose: the rules of the "Invoices and warranty" form.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ACCEPT, KINDS, MAX_FILES_PER_RECORD, MAX_FILE_BYTES, SHRINK_ATTEMPTS, blankDraft, categoryText, dayNumber, fileProblem, filesProblem,
  filterRecords, formatSize, isImage, isoToday, kindText, recordPayload, recordProblem, recordedByText, shrinkPlan, summarize, voidProblem,
  warrantyText, type Draft, type RecordItem,
} from '../src/serviceRecordsUi.ts';

const TODAY = '2026-11-30';
const draft = (over: Partial<Draft> = {}): Draft => ({ ...blankDraft('7', TODAY), odometer: '84000', ...over });
const item = (over: Partial<RecordItem> = {}): RecordItem => ({
  id: 1, vehicle_id: 7, kind: 'BATTERY', odometer_km: 84000, serviced_on: '2026-11-01', warranty_months: 12, warranty_until: '2027-11-01',
  warranty_status: 'active', detail: '', files: 1, invoices: 1, needs_invoice: false, recorded_by_role: 'driver', created_at: '2026-11-01T08:00:00Z',
  voided: false, driver_id: 3, driver_name: 'Ali', ...over,
});

test('the services are the five the server knows, battery and tyres first, with both languages', () => {
  assert.deepEqual([...KINDS], ['BATTERY', 'TYRES', 'ENGINE_OIL', 'SPARK_PLUGS', 'TRANSMISSION_OIL']);
  for (const kind of KINDS) {
    assert.notEqual(kindText(kind, 'en'), kind);
    assert.match(kindText(kind, 'ar'), /[؀-ۿ]/);
  }
  assert.equal(kindText('SOMETHING_NEW', 'en'), 'SOMETHING_NEW'); // an unknown kind is shown as it is, never hidden
  assert.equal(categoryText('warranty', 'en'), 'Warranty card');
  assert.equal(categoryText('invoice', 'ar'), 'فاتورة');
  assert.equal(warrantyText('expiring', 'en'), 'Ends within 30 days');
  assert.equal(warrantyText('none', 'ar'), 'بلا ضمان');
});

test('dates are real calendar days', () => {
  assert.equal(dayNumber('1970-01-02'), 1);
  assert.equal(dayNumber('2026-02-29'), null);
  assert.notEqual(dayNumber('2028-02-29'), null); // a real leap day
  assert.equal((dayNumber('2026-03-01') as number) - (dayNumber('2026-02-28') as number), 1);
  assert.equal(dayNumber('2026-13-01'), null);
  assert.equal(dayNumber('30/11/2026'), null);
  assert.equal(dayNumber(''), null);
  assert.equal(isoToday(new Date(2026, 10, 3)), '2026-11-03');
  assert.equal(isoToday(new Date(2026, 0, 31)), '2026-01-31');
});

test('a good form has no problem, in both languages', () => {
  assert.equal(recordProblem(draft(), 84000, TODAY, 'en'), '');
  assert.equal(recordProblem(draft({ odometer: '70000' }), 84000, TODAY, 'ar'), '');
  assert.equal(recordProblem(draft(), null, TODAY, 'en'), ''); // an unknown vehicle odometer cannot be compared
});

test('the form stops the same mistakes as the server', () => {
  const en = (d: Draft, km: number | null = 84000) => recordProblem(d, km, TODAY, 'en');
  assert.match(en(draft({ vehicleId: '' })), /vehicle/i);
  assert.match(en(draft({ kind: 'WINDSCREEN' })), /service/i);
  assert.match(en(draft({ odometer: '' })), /odometer/i);
  assert.match(en(draft({ odometer: '-5' })), /odometer/i);
  assert.match(en(draft({ odometer: 'abc' })), /odometer/i);
  assert.match(en(draft({ odometer: '3000001' })), /odometer/i);
  // a manager records a PAST service: higher than the recorded odometer means the vehicle's own reading is stale
  assert.match(en(draft({ odometer: '84001' })), /higher than the vehicle's recorded odometer/);
  assert.equal(en(draft({ odometer: '84000' })), '');
  assert.match(en(draft({ servicedOn: '' })), /date/i);
  assert.match(en(draft({ servicedOn: '2026-02-30' })), /date/i);
  assert.match(en(draft({ servicedOn: '2026-12-02' })), /future/);
  assert.equal(en(draft({ servicedOn: '2026-12-01' })), ''); // one day of slack, like the server (a phone can be a day ahead of UTC)
  assert.match(en(draft({ servicedOn: '2011-01-01' })), /more than 15 years/);
  assert.match(en(draft({ warrantyMonths: '121' })), /between 0 and 120/);
  assert.match(en(draft({ warrantyMonths: '1.5' })), /between 0 and 120/);
  assert.match(en(draft({ warrantyMonths: '-1' })), /between 0 and 120/);
  assert.equal(en(draft({ warrantyMonths: '0' })), ''); // 0 months simply means no warranty
  assert.match(en(draft({ warrantyUntil: '2026-10-31', servicedOn: '2026-11-01' })), /before the service date/);
  assert.match(en(draft({ warrantyUntil: '2040-01-01' })), /longer than 120 months/);
  assert.equal(en(draft({ warrantyUntil: '2027-11-30' })), '');
  assert.match(en(draft({ warrantyUntil: '2027-02-31' })), /not valid/);
  assert.match(en(draft({ detail: 'x'.repeat(241) })), /240/);
  assert.equal(en(draft({ detail: 'x'.repeat(240) })), '');
  assert.match(recordProblem(draft({ odometer: '' }), 84000, TODAY, 'ar'), /[؀-ۿ]/);
});

test('the request body leaves out what was not filled in and sends numbers as numbers', () => {
  const body = recordPayload(draft({ detail: '  Amaron 70Ah  ' }), []);
  assert.deepEqual(body, { vehicle_id: 7, kind: 'BATTERY', odometer_km: 84000, serviced_on: TODAY, detail: 'Amaron 70Ah', attachments: [] });
  const full = recordPayload(draft({ kind: 'TYRES', warrantyMonths: '24', warrantyUntil: '2028-11-30', driverId: '3' }),
    [{ category: 'invoice', mime_type: 'image/jpeg', data_base64: 'AAAA' }]);
  assert.equal(full.warranty_months, 24);
  assert.equal(full.warranty_until, '2028-11-30');
  assert.equal(full.driver_id, 3);
  assert.equal((full.attachments as unknown[]).length, 1);
  assert.equal(recordPayload(draft({ warrantyMonths: '0' }), []).warranty_months, 0);
});

test('only JPEG, PNG and small PDF files are accepted, and a photo may be big because it is shrunk', () => {
  assert.equal(ACCEPT, 'image/jpeg,image/png,application/pdf');
  assert.equal(fileProblem({ name: 'a.jpg', type: 'image/jpeg', size: 6_000_000 }, 'en'), '');
  assert.equal(fileProblem({ name: 'a.png', type: 'image/png', size: MAX_FILE_BYTES }, 'en'), '');
  assert.equal(fileProblem({ name: 'a.pdf', type: 'application/pdf', size: MAX_FILE_BYTES }, 'en'), '');
  assert.match(fileProblem({ name: 'a.pdf', type: 'application/pdf', size: MAX_FILE_BYTES + 1 }, 'en'), /PDF is larger than 950 KB/);
  assert.match(fileProblem({ name: 'a.heic', type: 'image/heic', size: 1000 }, 'en'), /not accepted/);
  assert.match(fileProblem({ name: 'a.docx', type: 'application/msword', size: 1000 }, 'en'), /not accepted/);
  assert.match(fileProblem({ name: 'a.jpg', type: 'image/jpeg', size: 0 }, 'en'), /empty/);
  assert.match(fileProblem({ name: 'a.jpg', type: 'image/jpeg', size: 31_000_000 }, 'en'), /too large/);
  assert.match(fileProblem({ name: 'فاتورة.pdf', type: 'application/pdf', size: 2_000_000 }, 'ar'), /[؀-ۿ]/);
  assert.equal(isImage('image/png'), true);
  assert.equal(isImage('application/pdf'), false);
  assert.equal(formatSize(512), '512 B');
  assert.equal(formatSize(312_400), '312 KB');
  assert.equal(formatSize(2_450_000), '2.5 MB');
});

test('a batch of files respects the counts the server enforces', () => {
  const jpeg = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `p${i}.jpg`, type: 'image/jpeg', size: 400_000 }));
  assert.match(filesProblem([], 0, 'en'), /at least one/);
  assert.equal(filesProblem(jpeg(3), 0, 'en'), '');
  assert.match(filesProblem(jpeg(4), 0, 'en'), /Up to 3 files/);
  assert.equal(MAX_FILES_PER_RECORD, 6);
  assert.equal(filesProblem(jpeg(2), 4, 'en'), '');
  assert.match(filesProblem(jpeg(3), 4, 'en'), /limit is 6/);
  assert.match(filesProblem([...jpeg(1), { name: 'x.pdf', type: 'application/pdf', size: 2_000_000 }], 0, 'en'), /PDF is larger/);
});

test('the photo is made smaller step by step and never bigger than it was', () => {
  const first = shrinkPlan(4000, 3000, 0);
  assert.deepEqual([first.width, first.height], [2000, 1500]);
  assert.ok(first.quality > 0.8);
  let previous = first.width;
  for (let attempt = 1; attempt < SHRINK_ATTEMPTS; attempt += 1) {
    const step = shrinkPlan(4000, 3000, attempt);
    assert.ok(step.width < previous, `attempt ${attempt} is smaller than the one before`);
    assert.ok(step.quality <= 0.82 && step.quality >= 0.4);
    previous = step.width;
  }
  const small = shrinkPlan(800, 600, 0);
  assert.deepEqual([small.width, small.height], [800, 600]); // a small photo is never stretched
  const portrait = shrinkPlan(3000, 4000, 2);
  assert.ok(portrait.height <= 1400 && portrait.width < portrait.height);
  assert.deepEqual(shrinkPlan(0, 0, 99).width >= 1, true);
});

test('voiding needs a written reason', () => {
  assert.match(voidProblem('   ', 'en'), /reason/i);
  assert.equal(voidProblem('Entered on the wrong vehicle', 'en'), '');
  assert.match(voidProblem('x'.repeat(301), 'en'), /300/);
  assert.match(voidProblem('', 'ar'), /[؀-ۿ]/);
});

test('the chips count what a manager must act on, and a voided record counts only as voided', () => {
  const list = [
    item({ id: 1 }),
    item({ id: 2, needs_invoice: true, files: 0, invoices: 0, warranty_until: null, warranty_status: 'none' }),
    item({ id: 3, warranty_status: 'expiring' }),
    item({ id: 4, warranty_status: 'expired' }),
    item({ id: 5, needs_invoice: true, voided: true, warranty_status: 'expired' }),
  ];
  assert.deepEqual(summarize(list), { total: 4, needInvoice: 1, expiring: 1, expired: 1, voided: 1 });
  assert.deepEqual(summarize([]), { total: 0, needInvoice: 0, expiring: 0, expired: 0, voided: 0 });
});

test('the list filters by service, by "needs an invoice", and hides voided records unless asked', () => {
  const list = [item({ id: 1 }), item({ id: 2, kind: 'TYRES', needs_invoice: true }), item({ id: 3, kind: 'TYRES', voided: true })];
  const ids = (f: Parameters<typeof filterRecords>[1]) => filterRecords(list, f).map((r) => r.id);
  assert.deepEqual(ids({ kind: '', onlyNeedInvoice: false, showVoided: false }), [1, 2]);
  assert.deepEqual(ids({ kind: '', onlyNeedInvoice: false, showVoided: true }), [1, 2, 3]);
  assert.deepEqual(ids({ kind: 'TYRES', onlyNeedInvoice: false, showVoided: false }), [2]);
  assert.deepEqual(ids({ kind: 'TYRES', onlyNeedInvoice: false, showVoided: true }), [2, 3]);
  assert.deepEqual(ids({ kind: '', onlyNeedInvoice: true, showVoided: false }), [2]);
});

test('who recorded it is shown to the manager in both languages', () => {
  assert.equal(recordedByText(item(), 'en'), 'Driver: Ali');
  assert.equal(recordedByText(item({ driver_name: null }), 'en'), 'Driver');
  assert.equal(recordedByText(item({ recorded_by_role: 'manager', driver_name: null }), 'en'), 'Manager');
  assert.equal(recordedByText(item({ recorded_by_role: 'manager', driver_name: 'Omar' }), 'en'), 'Manager · Omar');
  assert.match(recordedByText(item(), 'ar'), /^السائق: Ali$/);
  assert.equal(recordedByText(item({ recorded_by_role: 'manager', driver_name: null }), 'ar'), 'المدير');
});
