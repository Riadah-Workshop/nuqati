// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/driverFormUi.ts (the rules of the ONE page that adds a driver and edits a driver), which has no imports on purpose.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createBody, eligibleVehicles, formChanged, formFromDriver, formProblem, modeText, normalizePhone, parsedVehicle, phoneIsInternational,
  updateBody, type DriverDetailsRecord, type DriverForm, type DriverRecord,
} from '../src/driverFormUi.ts';

const driver: DriverRecord = { full_name: 'Ali Hassan', phone: '+966501234567', status: 'active' };
const details: DriverDetailsRecord = { id_number: '1234567890', site_name: 'Riyadh depot', vehicle_id: 7 };
const blank = (): DriverForm => formFromDriver(null, null);
const filled = (change: Partial<DriverForm> = {}): DriverForm => ({
  ...blank(), name: 'Omar Saleh', phone: '+966501112233', idNumber: '2345678901', site: 'Jeddah', password: 'a-long-private-1', ...change,
});
const existing = (change: Partial<DriverForm> = {}): DriverForm => ({ ...formFromDriver(driver, details), ...change });

test('a new driver starts blank and active; an existing one starts as it is recorded', () => {
  assert.deepEqual(blank(), { name: '', phone: '', idNumber: '', site: '', vehicle: '', status: 'active', password: '', kind: 'driver' });
  assert.deepEqual(formFromDriver(driver, details), {
    name: 'Ali Hassan', phone: '+966501234567', idNumber: '1234567890', site: 'Riyadh depot', vehicle: '7', status: 'active', password: '', kind: 'driver', city: '',
  });
  // the city (20 December 2026): read from the driver, sent only when it changes, and on a new driver only when chosen
  const withCity = { ...driver, city: 'riyadh' };
  assert.equal(formFromDriver(withCity, details).city, 'riyadh');
  assert.deepEqual(updateBody(withCity, details, { ...formFromDriver(withCity, details), city: 'jeddah' }, true), { city: 'jeddah' });
  assert.equal('city' in createBody(1, blank(), true), false);
  assert.equal(formFromDriver(driver, { ...details, vehicle_id: null }).vehicle, '');
});

test('phone numbers are normalised the way the server does it, and only international ones are accepted for a new driver', () => {
  assert.equal(normalizePhone('0501234567'), '+966501234567');
  assert.equal(normalizePhone('966501234567'), '+966501234567');
  assert.equal(normalizePhone('00966 50 123 4567'), '+966501234567');
  assert.equal(normalizePhone('+966 (50) 123-4567'), '+966501234567');
  // like the server, anything that is not a digit or a plus is dropped before the number is judged
  assert.equal(normalizePhone('+966-50-abc-1234567'), '+966501234567');
  for (const ok of ['+966501234567', '0501234567', '00966501234567', '+44 20 7946 0958']) assert.ok(phoneIsInternational(ok), ok);
  for (const bad of ['', '501234567', '+96650', '+1234567890123456', '+9665 0123', 'phone']) assert.ok(!phoneIsInternational(bad), bad);
});

test('the id of a vehicle is read from text, an empty box meaning none', () => {
  assert.equal(parsedVehicle(blank()), null);
  assert.equal(parsedVehicle(filled({ vehicle: '12' })), 12);
});

test('adding: anything typed or chosen counts, an untouched form does not', () => {
  assert.equal(formChanged(null, null, blank(), true), false);
  for (const change of [{ name: 'A' }, { phone: '+9' }, { idNumber: '1' }, { site: 'x' }, { vehicle: '3' }, { password: 'p' }] as Partial<DriverForm>[]) {
    assert.equal(formChanged(null, null, { ...blank(), ...change }, true), true, JSON.stringify(change));
  }
  assert.equal(formChanged(null, null, { ...blank(), name: '   ' }, true), false);
  // an individual has no site box: whatever is left in it does not count
  assert.equal(formChanged(null, null, { ...blank(), site: 'x' }, false), false);
});

test('editing: only a real difference counts', () => {
  assert.equal(formChanged(driver, details, existing(), true), false);
  assert.equal(formChanged(driver, details, existing({ name: ' Ali Hassan ' }), true), false);
  for (const change of [{ name: 'Ali H' }, { phone: '+966509999999' }, { status: 'inactive' }, { idNumber: '999' }, { site: 'Dammam' }, { vehicle: '' }, { vehicle: '9' }] as Partial<DriverForm>[]) {
    assert.equal(formChanged(driver, details, existing(change), true), true, JSON.stringify(change));
  }
  assert.equal(formChanged(driver, details, existing({ site: 'Dammam' }), false), false);
});

test('adding is refused in words, the first problem only, in English and Arabic', () => {
  const problem = (change: Partial<DriverForm>, needsSite = true, lang: 'en' | 'ar' = 'en') => formProblem(null, null, filled(change), needsSite, lang);
  assert.equal(problem({}), '');
  assert.equal(problem({ name: 'A' }), 'Enter a valid name (2–160 characters).');
  assert.equal(problem({ name: 'x'.repeat(161) }), 'Enter a valid name (2–160 characters).');
  assert.equal(problem({ phone: '501234567' }), 'Enter an international mobile number, e.g. +9665XXXXXXXX');
  assert.equal(problem({ idNumber: '123' }), 'Enter the ID / Iqama number (4–40 characters).');
  assert.equal(problem({ idNumber: 'x'.repeat(41) }), 'Enter the ID / Iqama number (4–40 characters).');
  assert.equal(problem({ site: 'x' }), 'Enter the site / branch of the driver.');
  const weak = 'The password needs 8 or more characters, with letters and numbers.';
  assert.equal(problem({ password: 'short1' }), weak);
  assert.equal(problem({ password: 'x'.repeat(128) + '1' }), weak);
  assert.equal(problem({ password: 'onlyletters' }), weak, 'letters alone are not enough');
  assert.equal(problem({ password: '12345678' }), weak, 'numbers alone are not enough');
  assert.equal(problem({ password: 'riyadh26' }), '', '8 with letters and numbers is enough');
  assert.equal(problem({ password: 'سائق2026xx' }), '', 'Arabic letters count as letters');
  assert.equal(problem({ password: 'x'.repeat(7) + '1' }), '');
  assert.equal(problem({ password: 'x'.repeat(127) + '1' }), '');
  assert.equal(problem({ name: 'A', phone: '1' }), 'Enter a valid name (2–160 characters).');
  assert.equal(problem({ site: '' }, false), '');
  assert.equal(problem({ name: 'A' }, true, 'ar'), 'أدخل اسماً صحيحاً (2–160 حرفاً).');
  assert.equal(problem({ password: 'short' }, true, 'ar'), 'كلمة المرور 8 أحرف أو أكثر وتجمع بين الحروف والأرقام.');
  assert.equal(problem({ site: '' }, true, 'ar'), 'أدخل موقع / فرع السائق.');
});

test('editing keeps its old words, and an individual\'s driver can change the id without a site', () => {
  const problem = (change: Partial<DriverForm>, needsSite = true, lang: 'en' | 'ar' = 'en') => formProblem(driver, details, existing(change), needsSite, lang);
  assert.equal(problem({}), '');
  assert.equal(problem({ name: 'A' }), 'Enter a valid name (2–160 characters) and mobile number.');
  assert.equal(problem({ phone: '' }), 'Enter a valid name (2–160 characters) and mobile number.');
  assert.equal(problem({ phone: 'x'.repeat(41) }), 'Enter a valid name (2–160 characters) and mobile number.');
  assert.equal(problem({ phone: '0509999999' }), '');
  assert.equal(problem({ idNumber: '' }), 'ID/Iqama and site must both be filled to change identification details.');
  assert.equal(problem({ site: '' }), 'ID/Iqama and site must both be filled to change identification details.');
  assert.equal(problem({ idNumber: '777' }), '');
  assert.equal(problem({ name: 'A' }, true, 'ar'), 'أدخل اسماً صحيحاً (2–160 حرفاً) ورقم جوال.');
  // an individual: no site at all
  const individual = { ...details, site_name: '' };
  const forIndividual = (change: Partial<DriverForm>) => formProblem(driver, individual, { ...formFromDriver(driver, individual), ...change }, false, 'en');
  assert.equal(forIndividual({ idNumber: '777' }), '');
  assert.equal(forIndividual({ idNumber: '' }), 'Enter the ID / Iqama number.');
});

test('editing sends only what changed, and never a site for an individual', () => {
  assert.deepEqual(updateBody(driver, details, existing(), true), {});
  assert.deepEqual(updateBody(driver, details, existing({ name: ' Ali H ' }), true), { full_name: 'Ali H' });
  assert.deepEqual(updateBody(driver, details, existing({ phone: '0509999999', status: 'archived' }), true), { phone: '0509999999', status: 'archived' });
  assert.deepEqual(updateBody(driver, details, existing({ idNumber: ' 55555 ', site: ' Dammam ' }), true), { id_number: '55555', site_name: 'Dammam' });
  assert.deepEqual(updateBody(driver, details, existing({ vehicle: '' }), true), { vehicle_id: null });
  assert.deepEqual(updateBody(driver, details, existing({ vehicle: '9' }), true), { vehicle_id: 9 });
  assert.deepEqual(updateBody(driver, details, existing({ site: 'Dammam', idNumber: '55555' }), false), { id_number: '55555' });
});

test('adding sends every field the server takes, trimmed, with no site for an individual and null for no vehicle', () => {
  assert.deepEqual(createBody(1, filled({ name: ' Omar Saleh ', phone: ' +966501112233 ', idNumber: ' 2345678901 ', site: ' Jeddah ', vehicle: '4' }), true), {
    company_id: 1, full_name: 'Omar Saleh', phone: '+966501112233', id_number: '2345678901', site_name: 'Jeddah', vehicle_id: 4, initial_password: 'a-long-private-1', kind: 'driver',
  });
  assert.deepEqual(createBody(2, filled(), false), {
    company_id: 2, full_name: 'Omar Saleh', phone: '+966501112233', id_number: '2345678901', site_name: '', vehicle_id: null, initial_password: 'a-long-private-1', kind: 'driver',
  });
  // the password is sent as typed: spaces are part of it
  assert.equal(createBody(1, filled({ password: '  twelve chars  ' }), true).initial_password, '  twelve chars  ');
});

test('which vehicles can be chosen', () => {
  const vehicles = [
    { id: 1, company_id: 1, assigned_driver_id: 7 },
    { id: 2, company_id: 1, assigned_driver_id: null },
    { id: 3, company_id: 1 },
    { id: 4, company_id: 2, assigned_driver_id: null },
    { id: 5, company_id: 1, assigned_driver_id: 9 },
  ];
  // adding: this company's vehicles that have no driver
  assert.deepEqual(eligibleVehicles(vehicles, 1, null, null).map((v) => v.id), [2, 3]);
  // editing driver 7: also his own vehicle, never another driver's, never another company's
  assert.deepEqual(eligibleVehicles(vehicles, 1, 7, 1).map((v) => v.id), [1, 2, 3]);
  // a vehicle he is recorded on is kept even when the list says otherwise
  assert.deepEqual(eligibleVehicles(vehicles, 1, 8, 5).map((v) => v.id), [2, 3, 5]);
});

test('the wording that differs between adding and editing', () => {
  const create = modeText('create', 'en');
  const edit = modeText('edit', 'en');
  assert.equal(create.heading, 'Add a driver');
  assert.equal(edit.heading, 'Edit driver');
  assert.equal(create.discard, 'Discard this new driver?');
  assert.equal(edit.discard, 'Discard unsaved driver changes?');
  assert.equal(create.save, 'Create driver & enable login');
  assert.equal(edit.save, 'Save all changes');
  assert.equal(create.clean, 'Nothing entered yet');
  assert.equal(edit.clean, 'All fields are up to date');
  assert.equal(create.noVehicle, 'No vehicle — driver selects plate in app');
  const arabic = modeText('create', 'ar');
  assert.equal(arabic.heading, 'إضافة سائق');
  assert.equal(arabic.discard, 'تجاهل هذا السائق الجديد؟');
  assert.equal(modeText('edit', 'ar').save, 'حفظ جميع التغييرات');
  for (const mode of ['create', 'edit'] as const) for (const lang of ['en', 'ar'] as const) {
    const text = modeText(mode, lang);
    for (const key of ['aria', 'kicker', 'heading', 'intro', 'save', 'saving', 'discard', 'pending', 'clean', 'noVehicle'] as const) assert.ok(text[key], `${mode} ${lang} ${key}`);
  }
});

test('a passenger never has a vehicle: none is sent when adding, and changing a driver to a passenger unlinks his', () => {
  // adding: the box may still hold a vehicle chosen before the type was changed
  const added = createBody(1, filled({ kind: 'passenger', vehicle: '4' }), true);
  assert.equal(added.kind, 'passenger');
  assert.equal(added.vehicle_id, null);
  assert.equal(formChanged(null, null, { ...blank(), kind: 'passenger' }, true), true, 'choosing the type is something to save');
  // editing a driver who has vehicle 7
  assert.deepEqual(updateBody(driver, details, existing({ kind: 'passenger' }), true), { vehicle_id: null, kind: 'passenger' });
  assert.equal(formChanged(driver, details, existing({ kind: 'passenger' }), true), true);
  // a passenger opened and left alone has nothing to save; back to driver sends only the type, then with a vehicle both
  const rider: DriverDetailsRecord = { ...details, vehicle_id: null, kind: 'passenger' };
  const open = formFromDriver(driver, rider);
  assert.equal(open.kind, 'passenger');
  assert.equal(formChanged(driver, rider, open, true), false);
  assert.deepEqual(updateBody(driver, rider, { ...open, kind: 'driver' }, true), { kind: 'driver' });
  assert.deepEqual(updateBody(driver, rider, { ...open, kind: 'driver', vehicle: '9' }, true), { vehicle_id: 9, kind: 'driver' });
  // records from before the type existed are drivers
  assert.equal(formFromDriver(driver, details).kind, 'driver');
});
