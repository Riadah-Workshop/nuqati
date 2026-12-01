"""Rules for manager announcements: text cleaning, times, audiences and who receives a message.

Standard library only (announcement_logic.py needs no web framework or database), so this runs anywhere:

    PYTHONPATH=backend pytest -q backend/test_announcement_logic.py
"""
from datetime import datetime, timedelta, timezone

import pytest

from app import announcement_logic as logic
from app.announcement_logic import Audience, MessageError

UTC = timezone.utc
NOW = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)


# ---- text ----------------------------------------------------------------------------------------------------------

def test_a_normal_message_is_kept_as_written_apart_from_tidying_blank_space():
    title, body, category = logic.clean_message('  Safety   meeting ', 'Tuesday 9:00 \r\n\r\n\r\n\r\nBring your ID  ', 'meeting')
    assert (title, category) == ('Safety meeting', 'meeting')
    assert body == 'Tuesday 9:00\n\nBring your ID'


def test_arabic_and_urdu_text_survive_unchanged():
    arabic, urdu = 'اجتماع السلامة الشهري', 'ماہانہ حفاظتی اجلاس'
    title, body, _ = logic.clean_message(arabic, urdu + '\n' + arabic, 'announcement')
    assert title == arabic and body == urdu + '\n' + arabic


def test_text_is_normalised_so_the_same_word_is_always_the_same_bytes():
    composed = 'café'
    decomposed = 'café'
    assert logic.clean_text(decomposed, name='Title', max_len=50, multiline=False) == composed


@pytest.mark.parametrize('hidden', ['‮', '‪', '⁦', '⁩', '\x00', '\x07', '\x1b', '\x7f', '\x85'])
def test_control_characters_and_direction_overrides_are_removed(hidden):
    # a right-to-left override can make "moc.evil" read as "live.com" on a screen; a driver must see what is stored
    assert logic.clean_text(f'pay{hidden}now', name='Title', max_len=50, multiline=False) == 'paynow'


def test_html_is_kept_as_plain_text_because_the_apps_never_interpret_it():
    title, body, _ = logic.clean_message('<b>Offer</b>', '<script>alert(1)</script> https://example.test', 'advertising')
    assert title == '<b>Offer</b>' and body.startswith('<script>')


@pytest.mark.parametrize('title,body', [('', 'x'), ('   ', 'x'), ('x', ''), ('x', '\n \n'), (None, 'x'), ('x', 5)])
def test_title_and_body_are_required_text(title, body):
    with pytest.raises(MessageError):
        logic.clean_message(title, body, 'announcement')


def test_length_limits_count_characters_after_tidying():
    assert logic.clean_message('t' * logic.TITLE_MAX, 'b' * logic.BODY_MAX, 'other')
    with pytest.raises(MessageError, match='Title is too long'):
        logic.clean_message('t' * (logic.TITLE_MAX + 1), 'b', 'other')
    with pytest.raises(MessageError, match='Message is too long'):
        logic.clean_message('t', 'b' * (logic.BODY_MAX + 1), 'other')
    # trailing blanks do not count against the limit
    assert logic.clean_message('t', 'b' * logic.BODY_MAX + '   \n\n', 'other')


def test_the_title_is_one_line():
    assert logic.clean_message('first\nsecond', 'b', 'other')[0] == 'first second'


@pytest.mark.parametrize('category', ['', 'Announcement', 'news', None])
def test_unknown_categories_are_refused(category):
    with pytest.raises(MessageError, match='category'):
        logic.clean_message('t', 'b', category)


def test_every_category_the_database_allows_is_accepted_and_vice_versa():
    # the CHECK constraint in migration 0003 and CATEGORIES must stay the same list
    import re
    from pathlib import Path
    migration = (Path(__file__).resolve().parent / 'app' / 'migrations' / 'versions' / '0003_announcements.py').read_text(encoding='utf-8')
    allowed = re.search(r"category IN \(([^)]*)\)", migration).group(1)
    assert tuple(re.findall(r"'([a-z]+)'", allowed)) == logic.CATEGORIES
    kinds = re.search(r"audience_kind IN \(([^)]*)\)", migration).group(1)
    assert tuple(re.findall(r"'([a-z]+)'", kinds)) == logic.AUDIENCE_KINDS


# ---- times ---------------------------------------------------------------------------------------------------------

def test_times_are_optional():
    assert logic.clean_times(None, None, NOW) == (None, None)


def test_a_time_without_a_time_zone_is_refused():
    with pytest.raises(MessageError, match='Meeting time must include a time zone'):
        logic.clean_times(datetime(2026, 12, 1, 9, 0), None, NOW)
    with pytest.raises(MessageError, match='Expiry must include a time zone'):
        logic.clean_times(None, datetime(2026, 12, 1, 9, 0), NOW)


def test_expiry_must_be_in_the_future_but_a_meeting_may_be_any_time():
    soon = NOW + timedelta(hours=1)
    assert logic.clean_times(NOW - timedelta(days=1), soon, NOW) == (NOW - timedelta(days=1), soon)
    with pytest.raises(MessageError, match='future'):
        logic.clean_times(None, NOW, NOW)
    with pytest.raises(MessageError, match='future'):
        logic.clean_times(None, NOW - timedelta(seconds=1), NOW)


def test_a_time_zone_other_than_utc_is_accepted():
    riyadh = timezone(timedelta(hours=3))
    meeting = datetime(2026, 12, 1, 9, 0, tzinfo=riyadh)
    assert logic.clean_times(meeting, None, NOW)[0] == meeting


# ---- audiences -----------------------------------------------------------------------------------------------------

def test_all_ignores_any_sites_or_drivers_that_came_with_it():
    assert logic.clean_audience('all', ['North'], [1, 2]) == Audience('all')


def test_site_names_are_tidied_and_duplicates_removed():
    audience = logic.clean_audience('sites', ['  North  ', 'North', '', 'South  West'])
    assert audience.sites == ('North', 'South West')


@pytest.mark.parametrize('sites', [None, [], ['', '   ']])
def test_at_least_one_site_is_needed(sites):
    with pytest.raises(MessageError, match='at least one site'):
        logic.clean_audience('sites', sites)


def test_site_names_must_be_text_and_not_too_many():
    with pytest.raises(MessageError):
        logic.clean_audience('sites', [5])
    with pytest.raises(MessageError, match='at most'):
        logic.clean_audience('sites', [f'site {n}' for n in range(logic.MAX_SITES + 1)])


def test_driver_ids_must_be_distinct_positive_whole_numbers():
    assert logic.clean_audience('drivers', None, [3, 1, 3]).driver_ids == (3, 1)
    for bad in ([0], [-1], ['1'], [1.5], [True], [None]):
        with pytest.raises(MessageError, match='positive whole numbers'):
            logic.clean_audience('drivers', None, bad)
    with pytest.raises(MessageError, match='at least one driver'):
        logic.clean_audience('drivers', None, [])


@pytest.mark.parametrize('kind', ['', 'everyone', 'ALL', None, 'site'])
def test_unknown_audience_kinds_are_refused(kind):
    with pytest.raises(MessageError, match='Choose who receives'):
        logic.clean_audience(kind)


# ---- who receives it -----------------------------------------------------------------------------------------------

DRIVERS = [(1, 'North'), (2, 'north '), (3, 'South'), (4, ''), (5, None)]


def test_all_reaches_every_reachable_driver_in_order():
    assert logic.pick_recipients(Audience('all'), DRIVERS) == ([1, 2, 3, 4, 5], [])


def test_a_site_matches_ignoring_case_and_surrounding_blanks():
    assert logic.pick_recipients(Audience('sites', sites=('NORTH',)), DRIVERS) == ([1, 2], [])
    assert logic.pick_recipients(Audience('sites', sites=('North', 'South')), DRIVERS) == ([1, 2, 3], [])


def test_a_site_nobody_works_at_reaches_nobody():
    assert logic.pick_recipients(Audience('sites', sites=('Jeddah',)), DRIVERS) == ([], [])


def test_chosen_drivers_keep_the_senders_order_and_unknown_ids_are_reported_not_sent():
    chosen, missing = logic.pick_recipients(Audience('drivers', driver_ids=(3, 99, 1)), DRIVERS)
    assert chosen == [3, 1] and missing == [99]


def test_a_single_driver_is_just_a_list_of_one():
    assert logic.pick_recipients(Audience('drivers', driver_ids=(4,)), DRIVERS) == ([4], [])


def test_drivers_without_a_site_are_reached_by_all_and_by_name_but_never_by_a_blank_site():
    assert logic.pick_recipients(Audience('all'), [(7, None)]) == ([7], [])
    assert logic.pick_recipients(Audience('drivers', driver_ids=(7,)), [(7, None)]) == ([7], [])
    # sites are cleaned to non-empty names, so a blank site name can never select the drivers who have none
    with pytest.raises(MessageError):
        logic.clean_audience('sites', [''])


def test_a_message_cannot_exceed_the_recipient_cap():
    many = [(n, 'North') for n in range(1, logic.MAX_RECIPIENTS + 2)]
    with pytest.raises(MessageError, match='at most'):
        logic.pick_recipients(Audience('all'), many)


def test_audience_json_keeps_only_what_the_sender_chose():
    assert logic.audience_json(Audience('all')) == {}
    assert logic.audience_json(Audience('sites', sites=('North',))) == {'sites': ['North']}
    assert logic.audience_json(Audience('drivers', driver_ids=(3, 1))) == {'driver_ids': [3, 1]}
