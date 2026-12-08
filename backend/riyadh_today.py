"""Today's date in Riyadh for the live database tests, steady for the length of a test file.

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
