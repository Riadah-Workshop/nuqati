// Run with plain Node 22 (no install needed), from the web folder:  node --experimental-strip-types --test tests/*.test.ts
// It tests src/recognitionUi.ts, which has no imports on purpose.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  audienceSummary, categoryText, medalEmoji, medalOf, messagePayload, messageProblem, monthTitle, publishBlocker, reasonText,
  recentMonths, recipientCount, scoreText, sortEntries, BODY_MAX, TITLE_MAX,
  type AudienceInfo, type MessageDraft,
} from '../src/recognitionUi.ts';

const info: AudienceInfo = {
  reachable: 5,
  sites: [{ name: 'North', drivers: 3 }, { name: 'South West', drivers: 2 }],
  drivers: [{ id: 1, name: 'A', site: 'North' }, { id: 2, name: 'B', site: 'North' }, { id: 3, name: 'C', site: 'South West' }],
};
const draft = (over: Partial<MessageDraft> = {}): MessageDraft => ({
  title: 'Meeting', body: 'Tuesday 9:00', category: 'meeting', kind: 'all', sites: [], driverIds: [], meetingAt: '', expiresAt: '', ...over,
});
const NOW = new Date('2026-11-29T09:00:00Z');

test('recipient counts follow the server rules', () => {
  assert.equal(recipientCount('all', info, [], []), 5);
  assert.equal(recipientCount('sites', info, ['north'], []), 3);
  assert.equal(recipientCount('sites', info, [' NORTH ', 'south west'], []), 5);
  assert.equal(recipientCount('sites', info, ['Jeddah'], []), 0);
  assert.equal(recipientCount('drivers', info, [], [1, 1, 3, 99]), 2);
  assert.equal(recipientCount('drivers', info, [], []), 0);
});

test('a complete draft has no problem', () => {
  assert.equal(messageProblem(draft(), 5, 'en', NOW), '');
  assert.equal(messageProblem(draft({ kind: 'sites', sites: ['North'] }), 3, 'en', NOW), '');
  assert.equal(messageProblem(draft({ kind: 'drivers', driverIds: [1] }), 1, 'ar', NOW), '');
});

test('each missing part is reported, in both languages', () => {
  const cases: [Partial<MessageDraft>, number, RegExp, RegExp][] = [
    [{ title: '  ' }, 5, /title/i, /عنوان/],
    [{ body: '' }, 5, /message/i, /نص/],
    [{ title: 'x'.repeat(TITLE_MAX + 1) }, 5, /title is longer/i, /العنوان أطول/],
    [{ body: 'x'.repeat(BODY_MAX + 1) }, 5, /message is longer/i, /الرسالة أطول/],
    [{ category: 'spam' }, 5, /category/i, /نوع/],
    [{ kind: 'sites', sites: [] }, 0, /site/i, /موقعاً/],
    [{ kind: 'drivers', driverIds: [] }, 0, /driver/i, /سائقاً/],
    [{}, 0, /No driver can receive/, /لا يوجد سائق/],
    [{ meetingAt: 'not a date' }, 5, /meeting time/i, /الاجتماع/],
    [{ expiresAt: '2026-11-29T08:00' }, 5, /future/i, /المستقبل/],
  ];
  for (const [over, count, en, ar] of cases) {
    assert.match(messageProblem(draft(over), count, 'en', NOW), en, JSON.stringify(over));
    assert.match(messageProblem(draft(over), count, 'ar', NOW), ar, JSON.stringify(over));
  }
});

test('the payload sends only the chosen audience and UTC times', () => {
  const body = messagePayload(draft({ title: ' Hello ', kind: 'sites', sites: ['North'], driverIds: [1, 2], expiresAt: '2026-12-01T10:30' }), 7);
  assert.deepEqual(body.audience, { kind: 'sites', sites: ['North'], driver_ids: [] });
  assert.equal(body.title, 'Hello');
  assert.equal(body.company_id, 7);
  assert.match(String(body.expires_at), /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
  assert.equal(body.meeting_at, null);
  assert.deepEqual(messagePayload(draft({ kind: 'drivers', driverIds: [3], sites: ['North'] }), null).audience, { kind: 'drivers', sites: [], driver_ids: [3] });
  assert.equal('company_id' in messagePayload(draft(), null), false);
});

test('the audience is described for the list', () => {
  assert.equal(audienceSummary('all', {}, 'en'), 'All drivers');
  assert.equal(audienceSummary('sites', { sites: ['North', 'South'] }, 'en'), 'Sites: North, South');
  assert.equal(audienceSummary('drivers', { driver_ids: [4] }, 'en'), 'One driver');
  assert.equal(audienceSummary('drivers', { driver_ids: [4, 5] }, 'en'), '2 drivers');
  assert.equal(audienceSummary('all', null, 'ar'), 'جميع السائقين');
});

test('categories have names and unknown ones are shown as they are', () => {
  assert.equal(categoryText('meeting', 'en'), 'Meeting');
  assert.equal(categoryText('meeting', 'ar'), 'اجتماع');
  assert.equal(categoryText('something', 'en'), 'something');
});

test('the month list starts with the month before the current one and crosses the year', () => {
  assert.deepEqual(recentMonths(new Date('2026-11-29T00:00:00Z'), 3), ['2026-10', '2026-09', '2026-08']);
  assert.deepEqual(recentMonths(new Date('2026-01-05T00:00:00Z'), 3), ['2025-12', '2025-11', '2025-10']);
  assert.deepEqual(recentMonths(new Date('2026-02-01T00:00:00Z'), 2), ['2026-01', '2025-12']);
  assert.equal(recentMonths(new Date('2026-11-29T00:00:00Z'), 12).length, 12);
  assert.equal(new Set(recentMonths(new Date('2026-11-29T00:00:00Z'), 24)).size, 24);
});

test('month titles', () => {
  assert.equal(monthTitle('2026-01', 'en'), 'January 2026');
  assert.equal(monthTitle('2026-12', 'ar'), 'ديسمبر 2026');
  assert.equal(monthTitle('garbage', 'en'), 'garbage');
  assert.equal(monthTitle('2026-13', 'en'), '2026-13');
});

test('reasons, medals and scores', () => {
  assert.equal(reasonText('distance', 'en'), 'Below the minimum distance');
  assert.match(reasonText('excluded', 'ar'), /استبعده/);
  assert.equal(reasonText(null, 'en'), '');
  assert.equal(reasonText('new_reason', 'en'), 'new_reason');
  assert.deepEqual([1, 2, 3, 4, null].map(medalOf), ['gold', 'silver', 'bronze', null, null]);
  assert.deepEqual([1, 2, 3, 4].map(medalEmoji), ['🥇', '🥈', '🥉', '']);
  assert.equal(scoreText(100), '100');
  assert.equal(scoreText(0.2), '0.2');
  assert.equal(scoreText(1.23456), '1.235');
  assert.equal(scoreText(null), '—');
});

test('entries are shown by rank with ties side by side and the others last', () => {
  const rows = [
    { name: 'Zed', rank: null, eligible: false }, { name: 'Bo', rank: 2, eligible: true }, { name: 'Cy', rank: 1, eligible: true },
    { name: 'Al', rank: 1, eligible: true }, { name: 'Dee', rank: null, eligible: false },
  ];
  assert.deepEqual(sortEntries(rows).map((r) => r.name), ['Al', 'Cy', 'Bo', 'Dee', 'Zed']);
});

test('the publish button explains why it is disabled', () => {
  const ok = { published: false, can_publish: true, publishable_from: '2026-12-03T00:00:00+00:00', eligibleCount: 4 };
  assert.equal(publishBlocker(ok, 'en'), '');
  assert.match(publishBlocker({ ...ok, published: true }, 'en'), /already published/);
  assert.equal(publishBlocker({ ...ok, can_publish: false }, 'en'), 'Can be published from 2026-12-03');
  assert.match(publishBlocker({ ...ok, can_publish: false }, 'ar'), /2026-12-03/);
  assert.match(publishBlocker({ ...ok, eligibleCount: 0 }, 'en'), /No driver is eligible/);
});
