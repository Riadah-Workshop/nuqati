"""Today's date in Riyadh for the live database tests (a helper; it lives in a test_ file because only tests belong in backend/), steady for the length of a test file.

A test that works out a date from "today" and then asks the server (which works out its own "today") fails when midnight in Riyadh
passes between the two. That happened in CI at 21:00 UTC. When a database test file is loaded in the last minutes of the day, it
waits for midnight first; without the test database nothing waits.
"""
import os
import time
from datetime import datetime, timedelta, timezone

RIYADH = timezone(timedelta(hours=3))
MARGIN_SECONDS = 300


def seconds_to_midnight(now: datetime) -> float:
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return (tomorrow - now).total_seconds()


def steady_today(now=None, sleep=time.sleep):
    now = now or datetime.now(RIYADH)
    left = seconds_to_midnight(now)
    if left < MARGIN_SECONDS and os.getenv('NUQATI_TEST_DATABASE_URL', ''):
        sleep(left + 2)
        return (now + timedelta(seconds=left + 2)).date()
    return now.date()


def test_it_waits_for_midnight_only_in_the_last_minutes_of_the_day_and_only_with_the_test_database(monkeypatch):
    waited = []
    late = datetime(2026, 12, 8, 23, 58, 0, tzinfo=RIYADH)
    noon = datetime(2026, 12, 8, 12, 0, 0, tzinfo=RIYADH)
    monkeypatch.setenv('NUQATI_TEST_DATABASE_URL', 'postgresql://x')
    assert steady_today(late, sleep=waited.append).isoformat() == '2026-12-09' and waited == [122.0]
    assert steady_today(noon, sleep=waited.append).isoformat() == '2026-12-08' and len(waited) == 1
    monkeypatch.delenv('NUQATI_TEST_DATABASE_URL')
    assert steady_today(late, sleep=waited.append).isoformat() == '2026-12-08' and len(waited) == 1
