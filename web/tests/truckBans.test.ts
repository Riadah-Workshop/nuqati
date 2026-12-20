import { test } from 'node:test';
import assert from 'node:assert/strict';
import { bannedNow, daysText, emptyDraft, fromDraft, outline, roleText, ruleSummary, toDraft, windowsText, type Rule } from '../src/truckBansUi.ts';

const rule: Rule = { name_en: 'Riyadh: truck ban', name_ar: 'الرياض: منع الشاحنات', group: 'riyadh',
  area: { kind: 'polygon', points: [[24.4, 46.4], [24.4, 47.05], [25.05, 47.05], [25.05, 46.4]] }, days: [0, 1, 2, 3, 4],
  windows: [['06:00', '23:00']], audience: 'normal', valid_from: null, valid_to: null, seasonal: false, enabled: true, note: '' };

test('days, windows and the summary', () => {
  assert.equal(daysText([0, 1, 2, 3, 4], 'en'), 'Sun–Thu');
  assert.equal(daysText([5, 6], 'en'), 'Fri, Sat');
  assert.equal(daysText([0, 1, 2, 3, 4, 5, 6], 'ar'), 'كل الأيام');
  assert.equal(windowsText([['14:00', '02:00']], 'en'), '14:00–02:00 (next day)');
  assert.equal(ruleSummary(rule, 'en'), 'Sun–Thu · 06:00–23:00 · Normal trucks');
  assert.equal(roleText('exempt', 'ar'), 'مستثناة (تصريح)');
});

test('banned now, Riyadh time, overnight windows', () => {
  assert.equal(bannedNow(rule, new Date('2026-12-20T07:00:00Z')), true);    // Sunday 10:00 Riyadh
  assert.equal(bannedNow(rule, new Date('2026-12-20T20:30:00Z')), false);   // 23:30
  const weekend = { ...rule, days: [5, 6], windows: [['14:00', '02:00']] };
  assert.equal(bannedNow(weekend, new Date('2026-12-26T22:30:00Z')), true); // early Sunday 01:30: Saturday's window
  assert.equal(bannedNow({ ...rule, enabled: false }, new Date('2026-12-20T07:00:00Z')), false);
});

test('the editor round-trips a rule and catches mistakes', () => {
  const back = fromDraft(toDraft(rule), 'en');
  assert.deepEqual(back.rule, rule);
  const road = fromDraft({ ...emptyDraft(), name_en: 'King Fahd Rd', name_ar: 'طريق الملك فهد', group: 'riyadh-roads', kind: 'road',
    points: '24.60, 46.70\n24.80, 46.66', width_m: '80', windows: '06:00-09:00, 15:00-18:00' }, 'en');
  assert.deepEqual(road.rule?.area, { kind: 'road', points: [[24.6, 46.7], [24.8, 46.66]], width_m: 80 });
  assert.deepEqual(road.rule?.windows, [['06:00', '09:00'], ['15:00', '18:00']]);
  const base = toDraft(rule);
  assert.match(fromDraft({ ...base, points: '51.5, -0.1\n51.6, -0.1\n51.6, 0' }, 'en').problem ?? '', /Saudi/);
  assert.match(fromDraft({ ...base, windows: '6am-11pm' }, 'en').problem ?? '', /06:00-23:00/);
  assert.match(fromDraft({ ...base, days: [] }, 'ar').problem ?? '', /يوماً/);
  assert.match(fromDraft({ ...base, group: 'Riyadh City' }, 'en').problem ?? '', /short name/);
  assert.match(fromDraft({ ...base, valid_from: '2027-03-01', valid_to: '2027-02-01' }, 'en').problem ?? '', /start date/);
});

test('the outline fits its box', () => {
  const pts = outline(rule.area.points).split(' ').map(p => p.split(',').map(Number));
  assert.equal(pts.length, 4);
  assert.ok(pts.every(([x, y]) => x >= 0 && x <= 120 && y >= 0 && y <= 120));
  assert.equal(outline([[24, 46]]), '');
});
