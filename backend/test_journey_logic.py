"""The rules of journey management, with no database (app/journey_logic.py): settings, the plan, the gate, the risk, who approves."""
from datetime import datetime, timedelta, timezone

from app import journey_logic as rules

RIYADH = rules.RIYADH
NOON = datetime(2027, 1, 4, 12, 0, tzinfo=RIYADH)          # a Monday at noon in Riyadh


def plan(start=NOON, hours=2.0, **more):
    facts = {'start': start, 'end': start + timedelta(hours=hours), 'road': 'paved', 'weather': 'clear', 'no_coverage': False,
             'passengers': 1, 'cargo': 'none', 'vehicle_class': 'LV', 'driver_score': 95, 'score_higher_is_better': True,
             'continuous_min': 270, 'daily_min': 540}
    facts.update(more)
    return facts


def ids(result):
    return [row['id'] for row in result['factors']]


# ---- settings -------------------------------------------------------------------------------------------------------------------

def test_a_company_starts_switched_off_with_every_factor_on_and_low_risk_approved_by_itself():
    settings = rules.default_settings()
    assert settings['enabled'] is False and settings['self_approval'] is False
    assert settings['routes'] == {'low': 'auto', 'medium': 'one', 'high': 'two'}
    assert set(settings['factors']) == set(rules.FACTORS) and all(f['on'] for f in settings['factors'].values())
    assert settings['bands']['medium'] < settings['bands']['high']
    assert {spec[0] for spec in rules.FACTORS.values()} == set(rules.GROUPS)
    assert rules.setting_key(7) == 'journeys:7'


def test_a_change_is_checked_part_by_part():
    ok = {'enabled': True, 'bands': {'high': 60}, 'routes': {'medium': 'admin'}, 'gates': {'maintenance': 'block'},
          'factors': {'night': {'points': 30}, 'passengers': {'on': False}}}
    assert rules.problem(ok) is None
    for wrong in ([], {'colour': 1}, {'enabled': 'yes'}, {'night_from_min': 1440}, {'low_score_below': 101}, {'bands': {'low': 1}},
                  {'bands': {'high': 0}}, {'bands': {'high': 2.5}}, {'routes': {'medium': 'three'}}, {'routes': {'urgent': 'one'}},
                  {'gates': {'documents': 'maybe'}}, {'gates': {'tyres': 'warn'}}, {'factors': {'moon': {'on': True}}},
                  {'factors': {'night': {'points': 101}}}, {'factors': {'night': {'points': True}}}, {'factors': {'night': {'colour': 1}}},
                  {'factors': {'night': {'on': 1}}}):
        assert rules.problem(wrong), wrong


def test_a_change_touches_only_what_it_names_and_the_whole_must_still_make_sense():
    before = rules.default_settings()
    after = rules.merge(before, {'enabled': True, 'bands': {'high': 60}, 'factors': {'night': {'points': 30}, 'passengers': {'on': False}}})
    assert after['enabled'] and after['bands'] == {'medium': 20, 'high': 60}
    assert after['factors']['night'] == {'on': True, 'points': 30} and after['factors']['passengers'] == {'on': False, 'points': 5}
    assert before['factors']['night']['points'] == 15 and before['enabled'] is False          # the old settings are not touched
    assert sorted(rules.changed(before, after)) == ['bands.high', 'enabled', 'factors.night', 'factors.passengers']
    assert rules.merged_problem(after) is None
    assert rules.merged_problem(rules.merge(before, {'bands': {'high': 20}})) == 'The high limit must be above the medium limit'
    assert rules.merged_problem(rules.merge(before, {'night_to_min': 19 * 60}))


def test_stored_settings_never_break_the_page():
    assert rules.normalize({}) == rules.default_settings()
    stored = {'enabled': True, 'bands': {'medium': 'x', 'high': 50}, 'routes': {'high': 'admin', 'extra': 'one'}, 'old_key': 1,
              'factors': {'night': {'points': 40}, 'gone': {'on': True}}, 'gates': 'broken'}
    got = rules.normalize(stored)
    assert got['enabled'] is True and got['routes']['high'] == 'admin' and got['factors']['night']['points'] == 40
    assert got['bands'] == rules.default_settings()['bands'] and got['gates'] == rules.default_settings()['gates']
    assert rules.normalize({'bands': {'medium': 50, 'high': 30}})['bands'] == rules.default_settings()['bands']
    try:
        rules.normalize('text')
    except ValueError:
        pass
    else:
        raise AssertionError('text is not settings')


# ---- the plan -------------------------------------------------------------------------------------------------------------------

def test_a_plan_must_end_after_it_starts_and_lie_in_reach():
    now = NOON
    assert rules.plan_problem(now + timedelta(hours=1), now + timedelta(hours=3), now) is None
    assert rules.plan_problem(now - timedelta(minutes=10), now + timedelta(hours=1), now) is None        # asked for a little late
    assert rules.plan_problem(now + timedelta(hours=3), now + timedelta(hours=3), now)
    assert rules.plan_problem(now - timedelta(minutes=16), now + timedelta(hours=1), now) == 'The departure time has passed'
    assert rules.plan_problem(now, now + timedelta(hours=rules.MAX_HOURS, minutes=1), now)
    assert rules.plan_problem(now + timedelta(days=rules.MAX_DAYS_AHEAD, hours=1), now + timedelta(days=rules.MAX_DAYS_AHEAD, hours=2), now)
    naive = datetime(2027, 1, 4, 9, 0)                                                                   # taken as UTC
    assert rules.plan_problem(naive, naive + timedelta(hours=1), NOON) is None


def test_two_journeys_overlap_only_when_they_share_time():
    a = NOON
    assert rules.overlaps(a, a + timedelta(hours=2), a + timedelta(hours=1), a + timedelta(hours=3))
    assert not rules.overlaps(a, a + timedelta(hours=2), a + timedelta(hours=2), a + timedelta(hours=3))  # one ends as the other starts


def test_night_minutes_are_counted_in_riyadh_time_across_midnight():
    evening = datetime(2027, 1, 4, 18, 0, tzinfo=RIYADH)
    assert rules.minutes_inside(evening, evening + timedelta(hours=2), 19 * 60, 5 * 60) == 60
    assert rules.minutes_inside(evening, evening + timedelta(hours=12), 19 * 60, 5 * 60) == 600           # 19:00 to 05:00
    assert rules.minutes_inside(NOON, NOON + timedelta(hours=3), 19 * 60, 5 * 60) == 0
    early = datetime(2027, 1, 4, 3, 0, tzinfo=RIYADH)
    assert rules.minutes_inside(early, early + timedelta(hours=1), 19 * 60, 5 * 60) == 60                 # the night that began yesterday
    assert rules.minutes_inside(early, early + timedelta(hours=1), *rules.SMALL_HOURS) == 60
    utc = datetime(2027, 1, 4, 16, 30, tzinfo=timezone.utc)                                               # 19:30 in Riyadh
    assert rules.minutes_inside(utc, utc + timedelta(minutes=30), 19 * 60, 5 * 60) == 30
    assert rules.minutes_inside(NOON, NOON + timedelta(days=2), 19 * 60, 5 * 60) == 1200                  # two whole nights


# ---- the gate -------------------------------------------------------------------------------------------------------------------

def test_the_gate_blocks_what_is_never_allowed_whatever_the_company_chose():
    off = rules.merge(rules.default_settings(), {'gates': {'documents': 'off', 'maintenance': 'off', 'driving_hours': 'off'}})
    got = rules.gate({'driver_active': False, 'driver_is_driver': False, 'vehicle_status': 'in_workshop', 'driver_busy': True,
                      'vehicle_busy': True}, off)
    assert [b['id'] for b in got['blocks']] == ['driver_passenger', 'driver_inactive', 'vehicle_not_active', 'driver_busy', 'vehicle_busy']
    assert got['blocks'][2]['detail'] == 'in_workshop' and got['warnings'] == []


def test_each_company_check_blocks_warns_or_is_off():
    facts = {'expired_documents': ['licence', 'insurance'], 'service_overdue': True, 'duration_min': 600, 'daily_min': 540, 'not_assigned': True}
    got = rules.gate(facts, rules.default_settings())
    assert got['blocks'] == [{'id': 'documents', 'detail': ['insurance', 'licence']}]
    assert [w['id'] for w in got['warnings']] == ['maintenance', 'driving_hours', 'not_assigned']
    strict = rules.merge(rules.default_settings(), {'gates': {'maintenance': 'block', 'documents': 'off', 'driving_hours': 'off'}})
    got = rules.gate(facts, strict)
    assert [b['id'] for b in got['blocks']] == ['maintenance'] and [w['id'] for w in got['warnings']] == ['not_assigned']
    assert rules.gate({'duration_min': 540, 'daily_min': 540}, rules.default_settings()) == {'blocks': [], 'warnings': []}
    assert rules.gate({'duration_min': 9999, 'daily_min': None}, rules.default_settings()) == {'blocks': [], 'warnings': []}


# ---- the risk -------------------------------------------------------------------------------------------------------------------

def test_a_short_day_trip_in_a_car_with_a_good_driver_is_low_and_approved_by_itself():
    got = rules.assess(plan(), rules.default_settings())
    assert got == {'score': 5, 'level': 'low', 'route': 'auto', 'steps': 0, 'duration_min': 120,
                   'factors': [{'id': 'passengers', 'group': 'vehicle', 'points': 5}]}


def test_every_factor_applies_when_its_fact_is_true():
    settings = rules.default_settings()
    assert ids(rules.assess(plan(driver_score=79), settings)) == ['driver_score_low', 'passengers']
    assert 'driver_score_low' not in ids(rules.assess(plan(driver_score=80), settings))
    assert 'driver_score_low' not in ids(rules.assess(plan(driver_score=None), settings))
    assert 'driver_score_low' not in ids(rules.assess(plan(driver_score=10, score_higher_is_better=False), settings))   # the other score model
    assert 'long_drive' in ids(rules.assess(plan(hours=5), settings)) and 'very_long_drive' not in ids(rules.assess(plan(hours=5), settings))
    assert 'long_drive' not in ids(rules.assess(plan(hours=4.5), settings))
    long_day = ids(rules.assess(plan(start=NOON.replace(hour=6), hours=9.5), settings))
    assert 'very_long_drive' in long_day and 'long_drive' not in long_day
    assert 'long_drive' not in ids(rules.assess(plan(hours=5, continuous_min=None, daily_min=None), settings))
    late = ids(rules.assess(plan(start=NOON.replace(hour=18), hours=2), settings))
    assert 'night' in late and 'small_hours' not in late
    assert {'night', 'small_hours'} <= set(ids(rules.assess(plan(start=NOON.replace(hour=1), hours=2), settings)))
    assert ids(rules.assess(plan(road='unpaved'), settings)) == ['road_unpaved', 'passengers']
    assert ids(rules.assess(plan(road='offroad', passengers=0), settings)) == ['road_offroad', 'lone_remote']
    assert ids(rules.assess(plan(no_coverage=True, passengers=0), settings)) == ['no_coverage', 'lone_remote']
    assert ids(rules.assess(plan(passengers=0), settings)) == []                                         # alone on a paved road with coverage
    assert 'bad_weather' in ids(rules.assess(plan(weather='dust'), settings))
    assert 'heavy_vehicle' in ids(rules.assess(plan(vehicle_class='HV'), settings))
    assert 'heavy_vehicle' in ids(rules.assess(plan(vehicle_class='BU'), settings)) and 'heavy_vehicle' not in ids(rules.assess(plan(vehicle_class='MC'), settings))
    assert 'cargo_hazardous' in ids(rules.assess(plan(cargo='hazardous'), settings))
    assert 'cargo_oversize' in ids(rules.assess(plan(cargo='oversize'), settings)) and 'cargo_oversize' not in ids(rules.assess(plan(cargo='general'), settings))
    both = ids(rules.assess(plan(driver_document_expiring=True, vehicle_document_expiring=True), settings))
    assert {'driver_document_expiring', 'vehicle_document_expiring'} <= set(both)


def test_the_total_gives_the_level_and_the_level_gives_the_route():
    settings = rules.default_settings()
    medium = rules.assess(plan(start=NOON.replace(hour=18), hours=2, weather='fog'), settings)          # night 15 + weather 15 + passengers 5
    assert (medium['score'], medium['level'], medium['route'], medium['steps']) == (35, 'medium', 'one', 1)
    high = rules.assess(plan(start=NOON.replace(hour=18), hours=2, weather='fog', cargo='hazardous', vehicle_class='HV'), settings)
    assert (high['score'], high['level'], high['route'], high['steps']) == (70, 'high', 'two', 2)
    assert rules.level_of(19, settings['bands']) == 'low' and rules.level_of(20, settings['bands']) == 'medium'
    assert rules.level_of(44, settings['bands']) == 'medium' and rules.level_of(45, settings['bands']) == 'high'
    assert [rules.steps_needed(r) for r in rules.ROUTES] == [0, 1, 1, 2]


def test_a_company_changes_points_switches_factors_off_and_chooses_its_routes():
    own = rules.merge(rules.default_settings(), {'factors': {'night': {'points': 50}, 'passengers': {'on': False}}, 'routes': {'high': 'admin', 'low': 'one'},
                                                 'night_from_min': 12 * 60})
    got = rules.assess(plan(), own)                                                                      # noon now counts as night
    assert got['factors'] == [{'id': 'night', 'group': 'journey', 'points': 50}]
    assert (got['level'], got['route'], got['steps']) == ('high', 'admin', 1)
    quiet = rules.assess(plan(start=NOON.replace(hour=8), hours=1), own)
    assert (quiet['score'], quiet['level'], quiet['route'], quiet['steps']) == (0, 'low', 'one', 1)


# ---- approval -------------------------------------------------------------------------------------------------------------------

def decide(**more):
    facts = {'status': 'requested', 'route': 'one', 'steps_done': 0, 'role': 'fleet_manager', 'user_id': 2, 'requested_by': 1,
             'earlier': [], 'self_approval': False}
    facts.update(more)
    return rules.decide_problem(**facts)


def test_who_may_decide_each_step():
    assert decide() is None and decide(role='company_admin') is None and decide(role='super_admin') is None
    assert decide(role='representative') == 'Only a manager approves a journey'
    assert decide(route='admin') == 'This step is for the company admin' and decide(route='admin', role='company_admin') is None
    assert decide(route='two') is None                                                                   # the first step: any manager
    assert decide(route='two', steps_done=1, earlier=[9]) == 'This step is for the company admin'
    assert decide(route='two', steps_done=1, earlier=[9], role='company_admin') is None
    assert decide(status='approved') == 'This journey is not waiting for approval'


def test_nobody_approves_his_own_request_or_both_steps():
    assert decide(user_id=1) == 'You asked for this journey. Someone else approves it.'
    assert decide(user_id=1, self_approval=True) is None
    assert decide(user_id=1, role='super_admin') is None
    assert decide(user_id=1, requested_by=None) is None                                                  # the requester's account is gone
    assert decide(route='two', steps_done=1, role='company_admin', user_id=5, earlier=[5]) == 'You approved the first step. Someone else approves the second.'
    assert decide(route='two', steps_done=1, role='super_admin', user_id=5, earlier=[5])                 # two people, always


def test_what_a_decision_and_a_move_lead_to():
    assert rules.after_decision(approve=True, route='one', steps_done=0) == ('approved', 1)
    assert rules.after_decision(approve=True, route='two', steps_done=0) == ('requested', 1)
    assert rules.after_decision(approve=True, route='two', steps_done=1) == ('approved', 2)
    assert rules.after_decision(approve=False, route='two', steps_done=1) == ('rejected', 1)
    assert rules.move_problem('requested', 'cancel') is None and rules.move_problem('approved', 'cancel') is None
    assert rules.move_problem('in_progress', 'cancel') and rules.move_problem('completed', 'cancel')
    assert rules.move_problem('approved', 'start') is None and rules.move_problem('requested', 'start')
    assert rules.move_problem('in_progress', 'complete') is None and rules.move_problem('approved', 'complete')
    assert set(rules.OPEN) < set(rules.STATUSES)
