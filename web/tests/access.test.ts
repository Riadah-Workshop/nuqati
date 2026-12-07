// Custom roles (src/accessUi.ts): run with `node --experimental-strip-types --test tests/*.test.ts`.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { ROLE_PAGES, blankPermissions, can, levelText, roleProblem, summary, userProblem, viewOnly, type Permissions } from '../src/accessUi.ts';

test('the pages are the server\'s pages, in the same order', () => {
  const server = readFileSync(new URL('../../backend/app/access_control.py', import.meta.url), 'utf8');
  const block = server.slice(server.indexOf('PAGES = ('), server.indexOf(')', server.indexOf('PAGES = (')));
  assert.deepEqual(ROLE_PAGES.map(([page]) => page), [...block.matchAll(/'([a-z-]+)'/g)].map((m) => m[1]));
});

test('someone without a custom role is not limited; with one, each page follows its level', () => {
  assert.equal(can(null, 'vehicles'), true);
  assert.equal(can(undefined, 'vehicles', 'manage'), true);
  const p: Permissions = { ...blankPermissions(), vehicles: 'view', drivers: 'manage' };
  assert.equal(can(p, 'vehicles'), true);
  assert.equal(can(p, 'vehicles', 'manage'), false);
  assert.equal(can(p, 'drivers', 'manage'), true);
  assert.equal(can(p, 'reports'), false);
  assert.equal(can(p, 'my-account'), true, 'a page a role does not speak about is not limited');
  assert.equal(viewOnly(p, 'vehicles'), true);
  assert.equal(viewOnly(p, 'drivers'), false);
  assert.equal(viewOnly(null, 'vehicles'), false);
});

test('a role is summed up and checked before it is sent', () => {
  const p: Permissions = { ...blankPermissions(), vehicles: 'view', drivers: 'manage', documents: 'manage' };
  assert.equal(summary(p, 'en'), '3 pages: 2 manage, 1 view');
  assert.equal(roleProblem('Night supervisor', p, 'en'), '');
  assert.match(roleProblem('  ', p, 'en'), /name/);
  assert.match(roleProblem('Empty', blankPermissions(), 'en'), /at least one page/);
  assert.equal(levelText('manage', 'en'), 'Manage');
  assert.equal(levelText('none', 'ar'), 'لا شيء');
});

test('a new user needs a name, an e-mail address and a password of 12 characters', () => {
  assert.equal(userProblem('Sara Ali', 'sara@example.com', 'twelve chars!', 'en'), '');
  assert.match(userProblem('S', 'sara@example.com', 'twelve chars!', 'en'), /full name/);
  assert.match(userProblem('Sara Ali', 'sara', 'twelve chars!', 'en'), /e-mail/);
  assert.match(userProblem('Sara Ali', 'sara@example.com', 'short', 'en'), /12 characters/);
});
