"""Challenges, the leaderboard, badges and the cleanest vehicle (app/recognition_challenges_logic.py). No database."""
import pathlib
from datetime import date

from app import recognition_challenges_logic as c

ROOT = pathlib.Path(__file__).resolve().parent
APP = ROOT / "app"
TODAY = date(2026, 12, 8)


def row(i, name, value, km=500.0):
    return {'driver_id': i, 'name': name, 'value': value, 'distance_km': km}


def test_a_new_challenge_is_checked():
    good = dict(name='Safe December', rule='safest_score', starts_on=date(2026, 12, 8), ends_on=date(2026, 12, 31), reward='A day off', min_distance_km=100, today=TODAY)
    assert c.problem(**good) is None
    for change, word in (({'name': '  '}, 'name'), ({'rule': 'fastest'}, 'rules'), ({'ends_on': date(2026, 12, 1)}, 'before'),
                         ({'ends_on': date(2027, 4, 1)}, '92 days'), ({'starts_on': date(2026, 10, 1)}, '31 days back'),
                         ({'starts_on': date(2026, 11, 20), 'ends_on': date(2026, 12, 1)}, 'passed'), ({'reward': 'x' * 301}, 'reward'), ({'min_distance_km': -1}, 'distance')):
        assert word in c.problem(**{**good, **change}), change
    assert c.problem(**{**good, 'starts_on': date(2026, 11, 20)}) is None, 'a challenge may begin a little in the past'


def test_the_state_follows_the_days():
    first, last = date(2026, 12, 10), date(2026, 12, 20)
    assert c.state(first, last, False, False, date(2026, 12, 9)) == 'upcoming'
    assert c.state(first, last, False, False, first) == 'active' and c.state(first, last, False, False, last) == 'active'
    assert c.state(first, last, False, False, date(2026, 12, 21)) == 'ended'
    assert c.state(first, last, False, True, date(2026, 12, 21)) == 'closed'
    assert c.state(first, last, True, True, date(2026, 12, 21)) == 'cancelled'


def test_the_direction_comes_from_the_rule_and_the_score_model():
    assert not c.lower_is_better('safest_score', 'legacy_100') and c.lower_is_better('safest_score', 'flexible_rag')
    assert c.lower_is_better('fewest_speeding', 'legacy_100') and c.lower_is_better('fewest_harsh', 'legacy_100')
    assert not c.lower_is_better('cleanest_vehicle', 'flexible_rag')


def test_the_figure_a_driver_is_ranked_by():
    figures = dict(score=91, speeding=3, harsh=6, clean_days=12, distance_km=600.0)
    assert c.value_for('safest_score', **figures) == 91.0
    assert c.value_for('fewest_speeding', **figures) == 0.5 and c.value_for('fewest_harsh', **figures) == 1.0
    assert c.value_for('cleanest_vehicle', **figures) == 12.0
    assert c.value_for('safest_score', **{**figures, 'score': None}) is None
    assert c.value_for('fewest_speeding', **{**figures, 'distance_km': 0}) is None
    assert c.value_for('cleanest_vehicle', **{**figures, 'clean_days': 0}) is None
    assert c.value_for('fewest_speeding', **{**figures, 'speeding': 0}) == 0.0, 'no events is a figure, and the best one'


def test_equal_drivers_share_the_rank_and_short_distance_is_listed_not_ranked():
    rows = [row(1, 'Omar', 96), row(2, 'Sara', 98), row(3, 'Ali', 96, km=9000), row(4, 'Fahad', 99, km=40), row(5, 'Zaid', None), row(6, 'Badr', 90)]
    out = c.rank(rows, 'safest_score', 'legacy_100', 100)
    assert [(e['name'], e['rank'], e['reason']) for e in out] == [('Sara', 1, None), ('Ali', 2, None), ('Omar', 2, None), ('Badr', 4, None),
                                                                  ('Fahad', None, 'distance'), ('Zaid', None, 'no_value')]
    lower = c.rank([row(1, 'Omar', 0.5), row(2, 'Sara', 0.0), row(3, 'Ali', 2.0)], 'fewest_speeding', 'legacy_100', 100)
    assert [e['name'] for e in lower] == ['Sara', 'Omar', 'Ali']
    flexible = c.rank([row(1, 'Omar', 4.0), row(2, 'Sara', 1.5)], 'safest_score', 'flexible_rag', 100)
    assert [e['name'] for e in flexible] == ['Sara', 'Omar'], 'with Flexible RAG the lower score is the better one'
    clean = c.rank([row(1, 'Omar', 12.0, km=0), row(2, 'Sara', 20.0, km=0)], 'cleanest_vehicle', 'legacy_100', 100)
    assert [(e['name'], e['rank']) for e in clean] == [('Sara', 1), ('Omar', 2)], 'cleaning has no least distance'


def test_a_driver_sees_the_top_three_and_himself_never_the_rest():
    entries = c.rank([row(i, n, v) for i, (n, v) in enumerate([('A', 99), ('B', 98), ('C', 97), ('D', 96), ('E', 95)], start=1)]
                     + [row(9, 'Short', 99, km=10)], 'safest_score', 'legacy_100', 100)
    view = c.driver_view(entries, me=5, hidden={2})
    assert [(t['rank'], t['name'], t['is_me']) for t in view['top']] == [(1, 'A', False), (2, None, False), (3, 'C', False)]
    assert view['me'] == {'rank': 5, 'value': 95, 'reason': None, 'km': 500.0} and view['ranked'] == 5
    assert 'D' not in str(view), 'the fourth place is nobody else\'s business'
    own = c.driver_view(entries, me=2, hidden={2})
    assert own['top'][1] == {'rank': 2, 'value': 98, 'is_me': True, 'name': 'B'}, 'a driver who hid his name still sees himself'
    short = c.driver_view(entries, me=9, hidden=set())
    assert short['me']['rank'] is None and short['me']['reason'] == 'distance'
    assert c.driver_view(entries, me=77, hidden=set())['me'] is None


def test_badges_come_from_what_is_recorded():
    none = dict(gold=0, silver=0, bronze=0, most_improved=0, challenges_won=0, safe_km=0.0, clean_days_30=0)
    assert c.badges(**none) == []
    full = c.badges(**{**none, 'gold': 2, 'bronze': 1, 'challenges_won': 3, 'most_improved': 1, 'safe_km': 5200.0, 'clean_days_30': 22})
    assert full == [{'key': 'gold', 'count': 2}, {'key': 'bronze', 'count': 1}, {'key': 'challenge_winner', 'count': 3}, {'key': 'most_improved', 'count': 1},
                    {'key': 'safe_km', 'count': 5000}, {'key': 'clean_vehicle', 'count': 22}]
    assert c.safe_km_level(999.9) == (None, 1000) and c.safe_km_level(1000) == (1000, 5000) and c.safe_km_level(30000) == (25000, None)
    assert c.badges(**{**none, 'clean_days_30': 19}) == []


def test_the_cleanest_vehicle_needs_eight_days_and_ties_share():
    rows = [{'driver_id': i, 'name': n, 'days': d} for i, (n, d) in enumerate([('A', 20), ('B', 25), ('C', 20), ('D', 9), ('E', 7), ('F', 8)], start=1)]
    assert [(w['name'], w['rank']) for w in c.clean_award(rows)] == [('B', 1), ('A', 2), ('C', 2)]
    assert c.clean_award([rows[4]]) == []


def test_the_closing_message_names_only_who_may_be_named():
    title, body = c.closing_message('Safe December', 'A day off', ['Sara'])
    assert 'Safe December' in title and 'Congratulations to Sara' in body and 'A day off' in body and 'مبروك Sara' in body
    _title, quiet = c.closing_message('Safe December', '', [])
    assert 'Congratulations' not in quiet and 'Reward' not in quiet and 'the result is in the app' in quiet


def test_the_server_keeps_the_promises():
    feature = (APP / 'features' / 'recognition_challenges.py').read_text(encoding='utf-8')
    assert "**rules.driver_view(entries, driver.id, hidden)" in feature, 'a driver gets the cut-down view, never the entries'
    mobile = feature.split("# ---- the driver's side")[1]
    assert "'entries'" not in mobile and 'own_driver(db, user)' in mobile
    assert "'distance_km'" not in mobile and "'driver_id':" not in mobile, "no colleague's distance or id goes to a phone"

    assert "named = [] if any(w['driver_id'] in hidden for w in winners) else [w['name'] for w in winners]" in feature
    assert "!= 'ended':\n        raise HTTPException(409, 'A challenge is closed after its last day, once')" in feature
    for route in ('create', '{challenge_id}/cancel', '{challenge_id}/close'):
        handler = feature.split(f"@app.post('/api/v1/recognition/challenges/{route}'")[1].split('\n@app.')[0]
        assert 'cid = _company(user, company_id)' in handler and 'audit(db, ' in handler, route
    migration = (APP / 'migrations' / 'versions' / '0025_recognition_challenges.py').read_text(encoding='utf-8')
    assert 'revision = "0025"' in migration and 'down_revision = "0024"' in migration
    assert migration.count('ON DELETE CASCADE') >= 4, "a company's or a driver's removal takes its challenges and results with it"
    main = (APP / 'main.py').read_text(encoding='utf-8')
    assert 'from .features import recognition_challenges' in main


def test_the_dashboard_has_the_challenges_above_the_monthly_award():
    web = ROOT.parent / "web" / "src"
    app = (web / "App.tsx").read_text(encoding="utf-8")
    # three tabs (Challenges first, then Monthly, then Cleanest vehicle): the page shows one at a time
    assert "useState<'challenges'|'monthly'|'cleanest'>('challenges')" in app, "Challenges opens first"
    assert app.index("<RecognitionChallenges key={'ch'+recognitionView+activeCompanyId}") < app.index("<Recognition key={activeCompanyId}")
    assert "tab==='recognition'&&recognitionView!=='monthly'&&['super_admin','company_admin','fleet_manager'].includes(me.role)&&<RecognitionChallenges" in app, "managers only, as for the monthly award"
    assert "tab==='recognition'&&recognitionView==='monthly'&&['super_admin','company_admin','fleet_manager'].includes(me.role)&&<Recognition " in app
    ui = (web / "recognitionChallengesUi.ts").read_text(encoding="utf-8")
    for rule in c.RULES:
        assert f"  {rule}:['" in ui, rule
    view = (web / "RecognitionChallenges.tsx").read_text(encoding="utf-8")
    for path in ("/api/v1/recognition/challenges/list", "/api/v1/recognition/challenges/create", "/api/v1/recognition/challenges/${chosen}/board",
                 "/api/v1/recognition/challenges/${id}/cancel", "/api/v1/recognition/challenges/${id}/close", "/api/v1/recognition/challenges/clean-award"):
        assert path in view, path
    assert "{board.can_close&&<div" in view, "the close button is there only when the server says it can be closed"
    assert "window.clearInterval(timer)" in view and "dangerouslySetInnerHTML" not in view and "localStorage" not in view
