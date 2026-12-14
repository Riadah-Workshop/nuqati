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
    assert 'calculate_safety_score([e for e in events if e.trip_id in ids],km,policy,speed_limit,db=db,trips=mine,flexible_policy=flexible)' in days
    assert "**driver_day_scores(db,d,now)" in src and "def mobile_score_widget(db:Session=Depends(get_db),user:User=Depends(widget_user))" in src
