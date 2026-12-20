"""Truck ban times: the rules (app/truck_bans_logic.py)."""
from datetime import date, datetime

import pytest

from app import truck_bans_logic as bans

RIYADH_BOX = {'kind': 'polygon', 'points': [[24.4, 46.4], [24.4, 47.05], [25.05, 47.05], [25.05, 46.4]]}


def rule(**over):
    base = dict(name_en='Riyadh: truck ban', name_ar='الرياض: منع الشاحنات', group='riyadh', area=RIYADH_BOX,
                days=[0, 1, 2, 3, 4], windows=[['06:00', '23:00']], audience='normal')
    base.update(over)
    return bans.clean_rule(base)


def at(text):  # Riyadh time
    return datetime.fromisoformat(text).replace(tzinfo=bans.RIYADH)


def test_a_rule_is_checked():
    r = rule()
    assert r['enabled'] and not r['seasonal'] and r['audience'] == 'normal' and r['valid_from'] is None
    for bad in (dict(name_en=''), dict(group='Riyadh city!'), dict(area={'kind': 'circle'}), dict(days=[7]), dict(days=[True]),
                dict(windows=[]), dict(windows=[['06:00', '06:00']]), dict(windows=[['25:00', '06:00']]), dict(audience='vip'),
                dict(valid_from='2027-03-01', valid_to='2027-02-01'), dict(valid_from='soon'),
                dict(area={'kind': 'polygon', 'points': [[51.5, -0.1], [51.6, -0.1], [51.6, 0]]}),
                dict(area={'kind': 'road', 'points': [[24.7, 46.6], [24.8, 46.7]], 'width_m': 5})):
        with pytest.raises(bans.BanError):
            rule(**bad)
    assert rule(windows=[['14:00', '24:00']])['windows'] == [['14:00', '24:00']]


def test_roles():
    assert bans.is_truck('HV') and bans.is_truck('MT') and not bans.is_truck('LV')
    normal, service, everyone = rule(), rule(audience='service'), rule(audience='all')
    assert bans.applies(normal, 'normal') and not bans.applies(normal, 'service')
    assert bans.applies(service, 'service') and not bans.applies(service, 'normal')
    assert bans.applies(everyone, 'normal') and bans.applies(everyone, 'service')
    assert not any(bans.applies(r, 'exempt') for r in (normal, service, everyone))


def test_banned_at_by_day_and_time():
    r = rule()
    assert bans.banned_at(r, at('2026-12-20T10:00'))        # Sunday
    assert not bans.banned_at(r, at('2026-12-20T05:59'))
    assert not bans.banned_at(r, at('2026-12-20T23:00'))
    assert not bans.banned_at(r, at('2026-12-25T10:00'))    # Friday


def test_a_window_past_midnight_belongs_to_its_start_day():
    r = rule(days=[5, 6], windows=[['14:00', '02:00']])      # Friday and Saturday
    assert bans.banned_at(r, at('2026-12-25T15:00'))         # Friday afternoon
    assert bans.banned_at(r, at('2026-12-27T01:30'))         # early Sunday: Saturday's window
    assert not bans.banned_at(r, at('2026-12-27T02:00'))
    assert not bans.banned_at(r, at('2026-12-25T01:00'))     # early Friday: Thursday has no window


def test_minutes_until_and_end():
    r = rule()
    assert bans.minutes_until_ban(r, at('2026-12-20T05:30')) == 30
    assert bans.minutes_until_ban(r, at('2026-12-20T10:00')) == 0
    assert bans.minutes_until_ban(r, at('2026-12-20T01:00')) is None
    assert bans.ban_ends_at(r, at('2026-12-20T22:15')) == at('2026-12-20T23:00')
    assert bans.ban_ends_at(r, at('2026-12-20T23:30')) is None


def test_ramadan_pauses_the_ordinary_rules_of_its_city():
    ordinary, other = rule(), rule(group='jeddah')
    ramadan = rule(seasonal=True, valid_from='2027-02-08', valid_to='2027-03-08', windows=[['08:00', '01:00']])
    assert bans.active_rules([ordinary, other, ramadan], date(2027, 2, 10)) == [other, ramadan]
    assert bans.active_rules([ordinary, other, ramadan], date(2027, 3, 9)) == [ordinary, other]
    assert bans.active_rules([rule(enabled=False)], date(2027, 1, 1)) == []


def test_places():
    assert bans.inside(24.7, 46.7, RIYADH_BOX) and not bans.inside(21.5, 39.2, RIYADH_BOX)
    assert bans.distance_m(24.7, 46.7, RIYADH_BOX) == 0
    assert 4_000 < bans.distance_m(24.35, 46.7, RIYADH_BOX) < 7_000      # about 5.5 km south of the box
    road = {'kind': 'road', 'points': [[24.70, 46.60], [24.80, 46.60]], 'width_m': 60}
    assert bans.inside(24.75, 46.6002, road)                             # about 20 m from the line
    assert not bans.inside(24.75, 46.601, road)                          # about 100 m away
    assert 900 < bans.distance_m(24.75, 46.61, road) < 1_100


def test_national_rules_are_valid():
    rules = bans.national_rules(('2027-02-08', '2027-03-08'), ('2027-02-26', '2027-03-13'))
    assert len(rules) >= 10
    assert {r['group'] for r in rules} >= {'riyadh', 'jeddah', 'eastern', 'riyadh-roads'}
    assert all(r['note'] for r in rules)
    assert not any(r['enabled'] for r in rules if r['group'] == 'riyadh-roads')
    seasonal = [r for r in rules if r['seasonal']]
    assert seasonal and all(r['valid_from'] and r['valid_to'] for r in seasonal)
    # on an ordinary Sunday at 10:00 a normal truck is banned in Riyadh; a service truck is not
    live = bans.active_rules(rules, date(2026, 12, 20))
    riyadh = [r for r in live if r['group'] == 'riyadh' and bans.banned_at(r, at('2026-12-20T10:00'))]
    assert any(bans.applies(r, 'normal') for r in riyadh) and not any(bans.applies(r, 'service') for r in riyadh)
    # in late Ramadan, Riyadh's ordinary rules pause and 17:00-01:00 applies every day
    late = [r for r in bans.active_rules(rules, date(2027, 3, 1)) if r['group'] == 'riyadh']
    assert late and all(r['seasonal'] for r in late)
    assert any(bans.banned_at(r, at('2027-03-01T18:00')) for r in late)
    assert not any(bans.banned_at(r, at('2027-03-01T10:00')) for r in late)


def test_each_truck_class_has_its_own_rules():
    mt = rule(vehicle_class='MT')
    assert mt['vehicle_class'] == 'MT' and rule()['vehicle_class'] is None
    assert bans.applies(mt, 'normal', 'MT') and not bans.applies(mt, 'normal', 'HV')
    assert bans.applies(rule(), 'normal', 'HV'), 'a rule from before (no class) is for both'
    with pytest.raises(bans.BanError):
        rule(vehicle_class='LV')
