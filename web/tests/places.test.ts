import { test } from 'node:test';
import assert from 'node:assert/strict';
import { bansShown, cityName, countryName, type Catalog } from '../src/placesUi.ts';

const catalog: Catalog = { countries: [{ code: 'SA', en: 'Saudi Arabia', ar: 'المملكة العربية السعودية', timezone: 'Asia/Riyadh' }],
  cities: [{ code: 'riyadh', country: 'SA', en: 'Riyadh', ar: 'الرياض' }] };

test('names', () => {
  assert.equal(countryName(catalog, 'SA', 'en'), 'Saudi Arabia');
  assert.equal(cityName(catalog, 'riyadh', 'ar'), 'الرياض');
  assert.equal(cityName(catalog, 'nowhere', 'en'), 'nowhere');
});

test('a company sees the bans of its drivers\' cities', () => {
  const rules = [{ name: 'riyadh', national: true, cities: ['riyadh'] }, { name: 'jeddah', national: true, cities: ['jeddah'] },
    { name: 'ours', national: false, cities: [] }];
  assert.deepEqual(bansShown(rules, ['riyadh'], false).map(r => r.name), ['riyadh', 'ours']);
  assert.deepEqual(bansShown(rules, ['riyadh'], true).map(r => r.name), ['riyadh', 'jeddah', 'ours']);
  assert.equal(bansShown(rules, [], false).length, 3, 'no cities yet: everything shows');
});
