// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/userFormUi.ts (the rules of the ONE page that adds a user and edits a user), which has no imports on purpose.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  CREATE_ROLES, ROLES, companyRequired, createBody, emailLooksValid, formChanged, formFromUser, formProblem, modeText, nextCompany, roleName,
  updateBody, type UserForm, type UserRecord,
} from '../src/userFormUi.ts';

const user: UserRecord = { full_name: 'Huda Saleh', role: 'fleet_manager', company_id: 1, is_active: true };
const platform: UserRecord = { full_name: 'Platform Owner', role: 'super_admin', company_id: null, is_active: true };
const blank = (): UserForm => formFromUser(null, 1);
const filled = (change: Partial<UserForm> = {}): UserForm => ({ ...blank(), name: 'New Person', email: 'new.person@example.com', ...change });
const existing = (change: Partial<UserForm> = {}): UserForm => ({ ...formFromUser(user), ...change });
const COMPANIES = [1, 2];

test('a new user starts blank as a company admin of the selected company; an existing one starts as recorded', () => {
  assert.deepEqual(blank(), { name: '', email: '', role: 'company_admin', companyId: '1', active: true });
  assert.deepEqual(formFromUser(null), { name: '', email: '', role: 'company_admin', companyId: '', active: true });
  assert.deepEqual(formFromUser(user), { name: 'Huda Saleh', email: '', role: 'fleet_manager', companyId: '1', active: true });
  assert.deepEqual(formFromUser(platform), { name: 'Platform Owner', email: '', role: 'super_admin', companyId: '', active: true });
});

test('every role except the platform administrator belongs to a company, which is the one sent', () => {
  assert.equal(companyRequired('super_admin'), false);
  for (const role of ROLES.filter((r) => r !== 'super_admin')) assert.equal(companyRequired(role), true, role);
  assert.equal(nextCompany(existing({ role: 'super_admin' })), null);
  assert.equal(nextCompany(existing({ companyId: '2' })), 2);
  assert.equal(nextCompany(existing({ companyId: '' })), null);
});

test('the add form offers the two roles it always offered', () => {
  assert.deepEqual([...CREATE_ROLES], ['company_admin', 'fleet_manager']);
  assert.ok(CREATE_ROLES.every((role) => (ROLES as readonly string[]).includes(role)));
});

test('an e-mail address looks valid when it has one @, a dot after it, no spaces, and at most 255 characters', () => {
  for (const ok of ['a@b.co', ' new.person@example.com ', 'x+tag@sub.domain.sa']) assert.ok(emailLooksValid(ok), ok);
  for (const bad of ['', 'plain', 'a@b', 'a b@c.com', '@c.com', 'a@@c.com', 'a@c.', `${'x'.repeat(251)}@b.co`]) assert.ok(!emailLooksValid(bad), bad);
});

test('adding: anything typed or chosen counts, an untouched form does not', () => {
  assert.equal(formChanged(null, blank()), false);
  assert.equal(formChanged(null, { ...blank(), name: '  ' }), false);
  for (const change of [{ name: 'A' }, { email: 'a' }, { role: 'fleet_manager' }] as Partial<UserForm>[]) assert.equal(formChanged(null, { ...blank(), ...change }), true, JSON.stringify(change));
});

test('editing: only a real difference counts', () => {
  assert.equal(formChanged(user, existing()), false);
  assert.equal(formChanged(user, existing({ name: ' Huda Saleh ' })), false);
  for (const change of [{ name: 'Huda S' }, { role: 'company_admin' }, { companyId: '2' }, { active: false }] as Partial<UserForm>[]) assert.equal(formChanged(user, existing(change)), true, JSON.stringify(change));
  // a platform administrator has no company, whatever is left in the company box
  assert.equal(formChanged(platform, { ...formFromUser(platform), companyId: '5' }), false);
});

test('adding is refused in words, the first problem only, in English and Arabic', () => {
  const problem = (change: Partial<UserForm>, lang: 'en' | 'ar' = 'en', ids = COMPANIES) => formProblem(null, filled(change), ids, false, lang);
  assert.equal(problem({}), '');
  assert.equal(problem({ name: 'A' }), 'Full name must contain 2–160 characters.');
  assert.equal(problem({ name: 'x'.repeat(161) }), 'Full name must contain 2–160 characters.');
  assert.equal(problem({ email: 'nobody' }), 'Enter a valid email address.');
  assert.equal(problem({ role: 'driver' }), 'Choose a valid role.');
  assert.equal(problem({ role: 'super_admin' }), 'Choose a valid role.');
  assert.equal(problem({ companyId: '' }), 'Select a company in the top bar first.');
  assert.equal(problem({ companyId: '99' }), 'Select a company in the top bar first.');
  assert.equal(problem({ name: 'A', email: 'nobody' }), 'Full name must contain 2–160 characters.');
  assert.equal(problem({ name: 'A' }, 'ar'), 'يجب أن يتكون الاسم الكامل من 2 إلى 160 حرفاً.');
  assert.equal(problem({ email: 'nobody' }, 'ar'), 'أدخل بريداً إلكترونياً صحيحاً.');
  assert.equal(problem({ companyId: '' }, 'ar'), 'اختر الشركة من الشريط العلوي أولاً.');
});

test('editing keeps its old words and rules', () => {
  const problem = (change: Partial<UserForm>, { self = false, record = user, lang = 'en' as 'en' | 'ar' } = {}) =>
    formProblem(record, { ...formFromUser(record), ...change }, COMPANIES, self, lang);
  assert.equal(problem({}), '');
  assert.equal(problem({ name: 'A' }), 'Full name must contain 2–160 characters.');
  assert.equal(problem({ companyId: '' }), 'Select a valid company for this role.');
  assert.equal(problem({ companyId: '77' }), 'Select a valid company for this role.');
  assert.equal(problem({ role: 'super_admin', companyId: '' }), '');
  assert.equal(problem({ role: 'fleet_manager', companyId: '1' }, { self: true, record: platform }), 'You cannot remove your own Super Admin access.');
  assert.equal(problem({ active: false }, { self: true, record: platform }), 'You cannot remove your own Super Admin access.');
  assert.equal(problem({ name: 'Q' }, { self: true, record: platform }), 'Full name must contain 2–160 characters.');
  assert.equal(problem({ companyId: '' }, { lang: 'ar' }), 'اختر شركة صحيحة لهذا الدور.');
  assert.equal(problem({ role: 'company_admin', companyId: '1' }, { self: true, record: platform, lang: 'ar' }), 'لا يمكنك إزالة صلاحية المدير العام من حسابك.');
});

test('editing sends only what changed; a platform administrator never gets a company', () => {
  assert.deepEqual(updateBody(user, existing()), {});
  assert.deepEqual(updateBody(user, existing({ name: ' Huda S ' })), { full_name: 'Huda S' });
  assert.deepEqual(updateBody(user, existing({ role: 'company_admin', companyId: '2', active: false })), { role: 'company_admin', company_id: 2, is_active: false });
  assert.deepEqual(updateBody(user, existing({ role: 'super_admin' })), { role: 'super_admin', company_id: null });
  assert.deepEqual(updateBody(platform, { ...formFromUser(platform), companyId: '5' }), {});
});

test('adding sends the four fields the invitation takes, trimmed, for the selected company', () => {
  assert.deepEqual(createBody(filled({ name: ' New Person ', email: ' New.Person@Example.com ', role: 'fleet_manager' })),
    { email: 'New.Person@Example.com', full_name: 'New Person', role: 'fleet_manager', company_id: 1 });
  assert.deepEqual(Object.keys(createBody(filled())).sort(), ['company_id', 'email', 'full_name', 'role']);
});

test('the wording that differs between adding and editing', () => {
  const create = modeText('create', 'en');
  const edit = modeText('edit', 'en');
  assert.equal(create.heading, 'Add a user');
  assert.equal(edit.heading, 'Edit user');
  assert.equal(create.save, 'Create user + Send invitation');
  assert.equal(edit.save, 'Save all changes');
  assert.equal(create.discard, 'Discard this new user?');
  assert.equal(edit.discard, 'Discard unsaved user changes?');
  assert.equal(create.clean, 'Nothing entered yet');
  assert.equal(edit.clean, 'All fields are up to date');
  assert.equal(modeText('create', 'ar').heading, 'إضافة مستخدم');
  assert.equal(modeText('edit', 'ar').save, 'حفظ جميع التغييرات');
  assert.equal(roleName('fleet_manager', 'en'), 'Fleet Manager');
  assert.equal(roleName('fleet_manager', 'ar'), 'مدير الأسطول');
  assert.equal(roleName('something_new', 'en'), 'something_new');
  for (const mode of ['create', 'edit'] as const) for (const lang of ['en', 'ar'] as const) {
    const text = modeText(mode, lang);
    for (const key of ['aria', 'kicker', 'heading', 'intro', 'save', 'saving', 'discard', 'pending', 'clean'] as const) assert.ok(text[key], `${mode} ${lang} ${key}`);
  }
});
