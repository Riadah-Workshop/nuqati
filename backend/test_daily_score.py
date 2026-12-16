"""The day score's day (December 2026): 05:00 to 05:00 in Riyadh, the number changes at 5 AM."""
from datetime import datetime, timezone
from pathlib import Path

from app import daily_score_logic as day

UTC = timezone.utc


def test_the_day_ends_at_5_am_riyadh_which_is_2_am_utc():
    assert day.day_end(datetime(2026, 12, 15, 1, 59, tzinfo=UTC)) == datetime(2026, 12, 14, 2, 0, tzinfo=UTC), 'before 5 AM: the day before last ended'
    assert day.day_end(datetime(2026, 12, 15, 2, 0, tzinfo=UTC)) == datetime(2026, 12, 15, 2, 0, tzinfo=UTC), 'at 5 AM the new number'
    assert day.next_refresh(datetime(2026, 12, 15, 1, 0, tzinfo=UTC)) == datetime(2026, 12, 15, 2, 0, tzinfo=UTC)


def test_seven_days_oldest_first_named_by_the_day_they_start():
    w = day.windows(datetime(2026, 12, 15, 9, 0, tzinfo=UTC))
    assert len(w) == 7 and w[-1] == (datetime(2026, 12, 14, 2, 0, tzinfo=UTC), datetime(2026, 12, 15, 2, 0, tzinfo=UTC), '2026-12-14')
    assert w[0][2] == '2026-12-08' and all(a[1] == b[0] for a, b in zip(w, w[1:]))
    assert day.in_window(datetime(2026, 12, 14, 23, 30), w[-1][0], w[-1][1]), 'a night trip at 02:30 Riyadh is still yesterday'


def test_the_route_scores_the_days_trips_together_and_the_pass_is_separate():
    src = (Path(__file__).resolve().parent / 'app' / 'features' / 'scoring.py').read_text(encoding='utf-8')
    days = src.split('def driver_day_scores')[1]
    assert 'calculate_safety_score([e for e in events if e.trip_id in ids],km,policy,speed_limit,db=db,trips=mine,flexible_policy=flexible)' in days, 'flexible: together'
    assert "each={**policy,'minimum_distance_km':0.0}" in days and 'day.weighted_day(' in days and "'trip_scores':per_trip" in days
    assert "**driver_day_scores(db,d,now)" in src and "def mobile_score_widget(db:Session=Depends(get_db),user:User=Depends(widget_user))" in src


def test_the_day_is_its_trips_scores_averaged_by_distance():
    """The owner's option 2 (16 December 2026): a 30 km trip counts ten times a 3 km one."""
    assert day.weighted_day([(100, 30), (0, 3)], 0, 20) == {'score': 91, 'reason': None}          # (100*30 + 0*3) / 33 = 90.9
    assert day.weighted_day([(80, 10), (60, 10), (100, 20)], 0, 20) == {'score': 85, 'reason': None}
    assert day.weighted_day([(80, 10), (60, 10), (100, 20)], 4, 20) == {'score': 81, 'reason': None}, 'phone use off the day once'
    assert day.weighted_day([(90, 8), (90, 8)], 0, 20) == {'score': None, 'reason': 'insufficient_distance'}
    assert day.weighted_day([], 0, 20) == {'score': None, 'reason': 'no_trips'}
    assert day.weighted_day([(None, 0), (70, 25)], 0, 20) == {'score': 70, 'reason': None}, 'a trip with no distance does not count'
    assert day.weighted_day([(5, 25)], 10, 20)['score'] == 0
