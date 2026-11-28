"""Monthly driver recognition: eligibility, ranking direction, ties, honour roll, most improved, fingerprints, months,
certificate numbers and the default announcement text.

Standard library only (recognition_logic.py needs no web framework or database), so this runs anywhere:

    PYTHONPATH=backend pytest -q backend/test_recognition_logic.py
"""
import random
from datetime import datetime, timezone

import pytest

from app import recognition_logic as logic
from app.recognition_logic import Candidate, Rules

RULES = logic.DEFAULT_RULES


def legacy(driver_id, name, score, penalty, distance=500.0, days=12, trips=20, active=True):
    return Candidate(driver_id, name, 'legacy_100', score, penalty, distance, days, trips, active)


def flexible(driver_id, name, score, distance=500.0, days=12, trips=20, active=True):
    return Candidate(driver_id, name, 'flexible_rag', score, score, distance, days, trips, active)


def ranks(entries):
    return [(e.name, e.rank) for e in entries if e.eligible]


# ---- ranking direction ---------------------------------------------------------------------------------------------

def test_with_the_100_point_score_higher_is_better():
    out = logic.rank_candidates([legacy(1, 'Low', 80, 20.0), legacy(2, 'High', 97, 3.0), legacy(3, 'Mid', 90, 10.0)])
    assert ranks(out) == [('High', 1), ('Mid', 2), ('Low', 3)]


def test_with_flexible_rag_lower_is_better():
    out = logic.rank_candidates([flexible(1, 'Worse', 4.5), flexible(2, 'Best', 0.2), flexible(3, 'Mid', 2.0)])
    assert ranks(out) == [('Best', 1), ('Mid', 2), ('Worse', 3)]


def test_the_same_numbers_rank_oppositely_in_the_two_models():
    legacy_out = logic.rank_candidates([legacy(1, 'A', 10, 90.0), legacy(2, 'B', 20, 80.0)])
    flexible_out = logic.rank_candidates([flexible(1, 'A', 10), flexible(2, 'B', 20)])
    assert ranks(legacy_out) == [('B', 1), ('A', 2)]
    assert ranks(flexible_out) == [('A', 1), ('B', 2)]


def test_one_month_cannot_mix_score_models_or_use_an_unknown_one():
    with pytest.raises(ValueError):
        logic.rank_candidates([legacy(1, 'A', 90, 10.0), flexible(2, 'B', 1.0)])
    with pytest.raises(ValueError):
        logic.rank_candidates([Candidate(1, 'A', 'made_up', 1, 1, 500, 12, 20)])


# ---- ties ----------------------------------------------------------------------------------------------------------

def test_equal_rounded_scores_are_separated_by_the_exact_penalty():
    # 91.49 and 91.57 both display 91 / 92 style rounded scores; the exact deduction decides
    out = logic.rank_candidates([legacy(1, 'Slightly worse', 92, 8.49), legacy(2, 'Slightly better', 92, 8.43)])
    assert ranks(out) == [('Slightly better', 1), ('Slightly worse', 2)]


def test_drivers_still_equal_share_the_rank_and_the_next_rank_is_skipped():
    out = logic.rank_candidates([legacy(1, 'A', 100, 0.0), legacy(2, 'B', 100, 0.0), legacy(3, 'C', 99, 0.6), legacy(4, 'D', 98, 1.5)])
    assert ranks(out) == [('A', 1), ('B', 1), ('C', 3), ('D', 4)]


def test_more_kilometres_do_not_beat_an_equal_record_but_do_order_the_list():
    out = logic.rank_candidates([legacy(1, 'Short', 100, 0.0, distance=400), legacy(2, 'Long', 100, 0.0, distance=4000)])
    assert [(e.name, e.rank) for e in out] == [('Long', 1), ('Short', 1)]


def test_floating_point_noise_does_not_split_a_tie():
    out = logic.rank_candidates([legacy(1, 'A', 95, 0.1 + 0.2), legacy(2, 'B', 95, 0.3)])
    assert [e.rank for e in out] == [1, 1]


def test_flexible_scores_equal_to_three_decimals_are_a_tie():
    out = logic.rank_candidates([flexible(1, 'A', 1.2344), flexible(2, 'B', 1.2336)])
    assert [e.rank for e in out] == [1, 1]
    out = logic.rank_candidates([flexible(1, 'A', 1.234), flexible(2, 'B', 1.236)])
    assert [e.rank for e in out] == [1, 2]


def test_the_order_of_the_input_does_not_change_the_result():
    people = [legacy(n, f'D{n}', 90 + n % 4, float(10 - n % 4) + n / 100) for n in range(1, 13)]
    expected = [(e.driver_id, e.rank) for e in logic.rank_candidates(people)]
    for seed in range(5):
        shuffled = people[:]
        random.Random(seed).shuffle(shuffled)
        assert [(e.driver_id, e.rank) for e in logic.rank_candidates(shuffled)] == expected


# ---- eligibility ---------------------------------------------------------------------------------------------------

def test_the_limits_are_inclusive():
    out = logic.rank_candidates([legacy(1, 'Edge', 95, 5.0, distance=300.0, days=8)])
    assert out[0].eligible and out[0].rank == 1


@pytest.mark.parametrize('candidate,reason', [
    (legacy(1, 'A', 95, 5.0, distance=299.9), 'distance'),
    (legacy(1, 'A', 95, 5.0, days=7), 'active_days'),
    (legacy(1, 'A', None, None), 'no_score'),
    (legacy(1, 'A', 95, 5.0, active=False), 'inactive'),
])
def test_a_driver_who_does_not_qualify_is_listed_with_the_reason_and_no_rank(candidate, reason):
    out = logic.rank_candidates([candidate, legacy(2, 'Ok', 90, 10.0)])
    assert [e.name for e in out] == ['Ok', 'A']
    assert out[1].eligible is False and out[1].reason == reason and out[1].rank is None


def test_an_excluded_driver_is_removed_from_the_ranking_but_still_listed():
    out = logic.rank_candidates([legacy(1, 'Best', 99, 1.0), legacy(2, 'Next', 90, 10.0)], excluded={1: 'under investigation'})
    assert ranks(out) == [('Next', 1)]
    assert out[1].reason == 'excluded'


def test_the_exclusion_reason_wins_over_the_others_and_inactive_over_no_score():
    c = legacy(1, 'A', None, None, distance=0, days=0, active=False)
    assert logic.reason_for(c, RULES, {1: 'x'}) == 'excluded'
    assert logic.reason_for(c, RULES, {}) == 'inactive'
    assert logic.reason_for(legacy(1, 'A', None, None, distance=0, days=0), RULES, {}) == 'no_score'
    assert logic.reason_for(legacy(1, 'A', 90, 1.0, distance=0, days=0), RULES, {}) == 'distance'


def test_nobody_eligible_gives_an_empty_ranking():
    out = logic.rank_candidates([legacy(1, 'A', 99, 1.0, distance=10), legacy(2, 'B', None, None)])
    assert not any(e.eligible for e in out) and logic.honour_roll(out) == []
    assert logic.rank_candidates([]) == []


def test_a_company_whose_scoring_needs_more_distance_keeps_that_higher_minimum():
    assert logic.effective_rules(20.0).min_distance_km == 300.0
    assert logic.effective_rules(None).min_distance_km == 300.0
    assert logic.effective_rules(500.0).min_distance_km == 500.0
    assert logic.effective_rules(500.0).min_active_days == 8


# ---- honour roll and certificates ----------------------------------------------------------------------------------

def test_the_honour_roll_is_the_top_ten():
    people = [legacy(n, f'D{n:02d}', 100 - n, float(n)) for n in range(1, 16)]
    roll = logic.honour_roll(logic.rank_candidates(people))
    assert [e.rank for e in roll] == list(range(1, 11))


def test_a_tie_at_the_edge_of_the_honour_roll_keeps_everyone_who_shares_the_last_place():
    people = [legacy(n, f'D{n:02d}', 100 - n, float(n)) for n in range(1, 10)]
    people += [legacy(10, 'Tenth A', 90, 10.0), legacy(11, 'Tenth B', 90, 10.0), legacy(12, 'Twelfth', 80, 20.0)]
    roll = logic.honour_roll(logic.rank_candidates(people))
    assert [e.rank for e in roll] == list(range(1, 10)) + [10, 10]


def test_five_joint_winners_all_get_gold_and_no_silver_is_given():
    people = [legacy(n, f'P{n}', 100, 0.0) for n in range(1, 6)] + [legacy(6, 'Next', 99, 0.7)]
    roll = logic.honour_roll(logic.rank_candidates(people))
    assert [logic.medal(e.rank) for e in roll] == ['gold'] * 5 + [None]
    assert [logic.has_certificate(e.rank) for e in roll] == [True] * 5 + [False]


def test_only_the_first_three_ranks_get_a_certificate_and_a_medal():
    assert [logic.has_certificate(r) for r in (1, 2, 3, 4, 10, None)] == [True, True, True, False, False, False]
    assert [logic.medal(r) for r in (1, 2, 3, 4, None)] == ['gold', 'silver', 'bronze', None, None]


# ---- most improved -------------------------------------------------------------------------------------------------

def months(current, previous):
    return logic.rank_candidates(current), logic.rank_candidates(previous)


def test_the_largest_drop_in_penalty_wins():
    now, before = months([legacy(1, 'A', 95, 5.0), legacy(2, 'B', 92, 8.0), legacy(3, 'C', 99, 1.0)],
                         [legacy(1, 'A', 90, 10.0), legacy(2, 'B', 70, 30.0), legacy(3, 'C', 99, 1.0)])
    assert [e.name for e in logic.most_improved(now, before)] == ['B']


def test_a_small_wobble_is_not_an_improvement():
    now, before = months([legacy(1, 'A', 91, 9.0)], [legacy(1, 'A', 90, 9.5)])   # 5 % less penalty only
    assert logic.most_improved(now, before) == []


def test_getting_worse_or_staying_the_same_never_wins():
    now, before = months([legacy(1, 'A', 80, 20.0), legacy(2, 'B', 90, 10.0)], [legacy(1, 'A', 90, 10.0), legacy(2, 'B', 90, 10.0)])
    assert logic.most_improved(now, before) == []


def test_a_driver_with_no_penalty_last_month_cannot_improve():
    now, before = months([legacy(1, 'A', 100, 0.0)], [legacy(1, 'A', 100, 0.0)])
    assert logic.most_improved(now, before) == []


def test_the_driver_must_have_been_eligible_in_both_months():
    now, before = months([legacy(1, 'A', 99, 1.0)], [legacy(1, 'A', 60, 40.0, distance=100)])
    assert logic.most_improved(now, before) == []
    now, before = months([legacy(2, 'B', 99, 1.0)], [legacy(1, 'A', 60, 40.0)])
    assert logic.most_improved(now, before) == []


def test_an_excluded_driver_cannot_win_most_improved():
    now = logic.rank_candidates([legacy(1, 'A', 99, 1.0)], excluded={1: 'reason'})
    before = logic.rank_candidates([legacy(1, 'A', 60, 40.0)])
    assert logic.most_improved(now, before) == []


def test_flexible_improvement_is_a_lower_score():
    now, before = months([flexible(1, 'A', 1.0), flexible(2, 'B', 4.0)], [flexible(1, 'A', 3.0), flexible(2, 'B', 3.0)])
    assert [e.name for e in logic.most_improved(now, before)] == ['A']


def test_a_change_of_score_model_between_the_months_gives_no_winner():
    now = logic.rank_candidates([flexible(1, 'A', 1.0)])
    before = logic.rank_candidates([legacy(1, 'A', 50, 50.0)])
    assert logic.most_improved(now, before) == []


def test_equal_improvements_are_shared():
    now, before = months([legacy(1, 'A', 95, 5.0), legacy(2, 'B', 95, 5.0)], [legacy(1, 'A', 85, 15.0), legacy(2, 'B', 85, 15.0)])
    assert [e.name for e in logic.most_improved(now, before)] == ['A', 'B']


# ---- fingerprint ---------------------------------------------------------------------------------------------------

def test_the_fingerprint_is_stable_and_changes_with_anything_a_reviewer_could_see():
    base = [legacy(1, 'A', 95, 5.0), legacy(2, 'B', 90, 10.0)]
    first = logic.fingerprint(logic.rank_candidates(base), '2026-10')
    assert first == logic.fingerprint(logic.rank_candidates(list(reversed(base))), '2026-10')
    assert first != logic.fingerprint(logic.rank_candidates(base), '2026-11')
    assert first != logic.fingerprint(logic.rank_candidates([legacy(1, 'A', 95, 5.01), legacy(2, 'B', 90, 10.0)]), '2026-10')
    assert first != logic.fingerprint(logic.rank_candidates(base, excluded={2: 'x'}), '2026-10')
    assert first != logic.fingerprint(logic.rank_candidates([legacy(1, 'A', 95, 5.0, distance=501), legacy(2, 'B', 90, 10.0)]), '2026-10')


# ---- months and the publishing date ----------------------------------------------------------------------------------

def test_parse_month():
    assert logic.parse_month('2026-11') == (2026, 11)
    for bad in ('2026-13', '2026-00', '2026-1', '26-11', '2026/11', '2019-12', '2101-01', '', None, 202611, '2026-1a'):
        with pytest.raises(ValueError):
            logic.parse_month(bad)


def test_previous_month_crosses_the_year():
    assert logic.previous_month(2026, 1) == (2025, 12) and logic.previous_month(2026, 11) == (2026, 10)
    assert logic.month_label(2026, 3) == '2026-03'


def test_a_month_can_be_published_from_the_third_of_the_next_month():
    utc = timezone.utc
    assert logic.publishable_from(2026, 10) == datetime(2026, 11, 3, tzinfo=utc)
    assert logic.publishable_from(2026, 12) == datetime(2027, 1, 3, tzinfo=utc)
    assert not logic.can_publish(2026, 10, datetime(2026, 11, 2, 23, 59, tzinfo=utc))
    assert logic.can_publish(2026, 10, datetime(2026, 11, 3, 0, 0, tzinfo=utc))
    assert not logic.can_publish(2026, 11, datetime(2026, 11, 30, tzinfo=utc)), 'a month still running can never be published'
    assert logic.can_publish(2025, 1, datetime(2026, 11, 29, tzinfo=utc))


# ---- certificate numbers -------------------------------------------------------------------------------------------

def test_certificate_numbers_have_a_fixed_readable_shape():
    import re
    for _ in range(50):
        assert re.fullmatch(r'NQ-[2-9A-HJKMNP-TV-Z]{4}-[2-9A-HJKMNP-TV-Z]{4}-[2-9A-HJKMNP-TV-Z]{4}', logic.new_certificate_number())


def test_certificate_numbers_do_not_repeat_and_are_not_a_pattern():
    numbers = {logic.new_certificate_number() for _ in range(2000)}
    assert len(numbers) == 2000
    assert logic.new_certificate_number(random.Random(1)) == logic.new_certificate_number(random.Random(1))


def test_the_alphabet_has_no_lookalike_characters():
    for ch in '01OILU':
        assert ch not in logic._ALPHABET


def test_a_typed_certificate_number_is_normalised_or_refused():
    good = 'NQ-ABCD-2345-WXYZ'
    assert logic.normalise_certificate_number(good) == good
    assert logic.normalise_certificate_number(' nq-abcd-2345-wxyz ') == good
    assert logic.normalise_certificate_number('abcd 2345 wxyz') == good
    assert logic.normalise_certificate_number('ABCD2345WXYZ') == good
    for bad in ('', 'NQ-ABCD-2345', 'NQ-ABCD-2345-WXY0', 'NQ-ABCD-2345-WXYI', 'NQ-ABCD-2345-WXYZ-9', None, 12345, "NQ-' OR 1=1"):
        assert logic.normalise_certificate_number(bad) is None


# ---- default announcement text -------------------------------------------------------------------------------------

def test_the_default_text_names_the_winners_in_all_three_languages():
    title, body = logic.default_announcement(2026, 11, ['Ahmed Ali', 'Sara Noor'])
    assert 'November 2026' in title and 'نوفمبر 2026' in title and 'نومبر 2026' in title
    assert body.count('Ahmed Ali, Sara Noor') == 3


def test_a_winner_who_asked_not_to_be_named_is_not_named():
    title, body = logic.default_announcement(2026, 11, None)
    assert 'November 2026' in title and 'Ahmed' not in body


def test_every_month_has_a_name_in_every_language_and_the_title_fits_the_message_limit():
    from app.announcement_logic import TITLE_MAX, BODY_MAX
    assert all(len(set(names)) == 12 for names in logic.MONTHS.values())
    for month in range(1, 13):
        title, body = logic.default_announcement(2026, month, ['A' * 40])
        assert len(title) <= TITLE_MAX and len(body) <= BODY_MAX
        for lang, names in logic.MONTHS.items():
            assert names[month - 1] in title


def test_the_default_text_passes_the_message_rules_unchanged():
    from app.announcement_logic import clean_message
    title, body = logic.default_announcement(2026, 12, ['Ahmed Ali'])
    assert clean_message(title, body, 'recognition') == (title, body, 'recognition')
