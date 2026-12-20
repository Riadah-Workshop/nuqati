"""Keeping the truck ban times up to date (app/truck_ban_watch_logic.py)."""
from datetime import date, datetime, timedelta, timezone

from app import truck_ban_watch_logic as watch
from app import truck_bans_logic as bans

BOX = bans._box('riyadh')


def test_hijri_dates_and_how_often():
    assert watch.next_hijri_start(date(2026, 12, 20), 9) == date(2027, 2, 8)      # 1 Ramadan 1448
    assert watch.check_every(date(2026, 12, 20)) == watch.WEEK
    assert watch.check_every(date(2027, 1, 25)) == watch.DAY, 'the month before Ramadan'
    now = datetime(2026, 12, 20, 9, tzinfo=timezone.utc)
    assert watch.watch_due(now, None) and not watch.watch_due(now, now - timedelta(days=2)) and watch.watch_due(now, now - timedelta(days=8))


def test_reminders():
    assert [k for k, *_ in watch.reminders_due(date(2026, 12, 20), [])] == []
    keys = [k for k, *_ in watch.reminders_due(date(2027, 1, 20), [])]
    assert keys == ['ramadan-1448'], keys
    assert [k for k, *_ in watch.reminders_due(date(2027, 4, 1), [])] == ['quarter-2027-Q2']
    ending = [{'name_en': 'Riyadh (Ramadan)', 'group': 'riyadh', 'valid_to': '2027-03-13', 'seasonal': True}]
    assert 'season-end-riyadh-2027-03-13' in [k for k, *_ in watch.reminders_due(date(2027, 3, 13), ending)]


def test_reading_the_answer_and_what_changes():
    current = [bans.clean_rule({'name_en': 'Riyadh: truck ban', 'name_ar': 'الرياض', 'group': 'riyadh', 'area': BOX, 'days': [0, 1, 2, 3, 4],
                                'windows': [['06:00', '23:00']], 'audience': 'normal'}) | {'id': 1}]
    text = ('Here it is: {"found": true, "source_url": "https://example.test/a", "published": "2027-02-01", "rules": ['
            '{"name_en": "Riyadh (Ramadan)", "name_ar": "الرياض رمضان", "group": "riyadh", "days": [0,1,2,3,4], "windows": [["08:00","01:00"]],'
            ' "audience": "normal", "seasonal": true, "valid_from": "2027-02-08", "valid_to": "2027-02-25"},'
            '{"name_en": "Bad", "name_ar": "x", "group": "mars", "days": [0], "windows": [["06:00","07:00"]]},'
            '{"name_en": "Same", "name_ar": "نفس", "group": "riyadh", "days": [0,1,2,3,4], "windows": [["06:00","23:00"]], "audience": "normal"}]}')
    data = watch.parse_answer(text)
    assert data['found'] and watch.parse_answer('no json here') is None
    proposed = watch.proposed_rules(data, {'riyadh': BOX})
    assert len(proposed) == 2 and proposed[0]['cities'] == ['riyadh'] and 'example.test' in proposed[0]['note']
    change = watch.what_changes(current, proposed)
    assert [r['name_en'] for r in change['new']] == ['Riyadh (Ramadan)'], 'the unchanged rule is not new'
    assert change['replaced'] == [], 'a seasonal rule does not replace the ordinary one (Ramadan pauses it by itself)'
    changed = watch.proposed_rules({'rules': [{'name_en': 'Riyadh new', 'name_ar': 'جديد', 'group': 'riyadh', 'days': [0, 1, 2, 3, 4],
                                               'windows': [['07:00', '22:00']], 'audience': 'normal'}]}, {'riyadh': BOX})
    assert [r['id'] for r in watch.what_changes(current, changed)['replaced']] == [1]
    assert watch.fingerprint(proposed) == watch.fingerprint(list(reversed(proposed)))


def test_the_question_names_the_sources_and_our_rules():
    q = watch.prompt(date(2026, 12, 20), date(2026, 9, 1), [{'name_en': 'Riyadh: truck ban', 'group': 'riyadh'}])
    assert '@eMoroor' in q and '2026-09-01' in q and 'Riyadh: truck ban' in q and 'JSON only' in q
