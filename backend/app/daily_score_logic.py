"""The driver's day score (December 2026, the owner: "the score of the day ... refreshed every day at 5 AM").

A day is the 24 hours from 05:00 to 05:00 in Riyadh, so a night shift stays in one day and the number changes at 5 AM.

Since 16 December 2026 (the owner chose "option 2"): each of the day's trips gets its own score with the official formula
(features/scoring.py, calculate_safety_score, without its minimum distance), and the day's score is their average weighted by
distance: a 30 km trip counts ten times a 3 km one. Phone use is taken off the day once, not spread over the trips. The day still
needs the company's minimum distance in all. A company on the flexible score keeps all the day's trips scored together.
No database here."""
from datetime import datetime, timedelta, timezone

RIYADH = timedelta(hours=3)
DAY_STARTS_AT_HOUR = 5
DAYS_SHOWN = 7


def day_end(now: datetime) -> datetime:
    """The most recent 05:00 Riyadh at or before `now`, as a UTC time: the end of the last finished day."""
    local = now.astimezone(timezone.utc) + RIYADH
    end = local.replace(hour=DAY_STARTS_AT_HOUR, minute=0, second=0, microsecond=0)
    if end > local:
        end -= timedelta(days=1)
    return (end - RIYADH).replace(tzinfo=timezone.utc)


def windows(now: datetime, count: int = DAYS_SHOWN):
    """The last `count` finished days, oldest first: (start, end, date) with `date` the Riyadh date the day started on."""
    end = day_end(now)
    out = []
    for i in range(count, 0, -1):
        e = end - timedelta(days=i - 1)
        s = e - timedelta(days=1)
        out.append((s, e, (s + RIYADH).date().isoformat()))
    return out


def next_refresh(now: datetime) -> datetime:
    return day_end(now) + timedelta(days=1)


def in_window(started_at: datetime, start: datetime, end: datetime) -> bool:
    t = started_at if started_at.tzinfo else started_at.replace(tzinfo=timezone.utc)
    return start <= t < end


def weighted_day(trips: list, phone_points: float, minimum_km: float) -> dict:
    """The day's score from its trips' own scores: trips is [(score, km)], each score 0-100 without phone use. Returns
    {'score', 'reason'}: no trips -> 'no_trips'; under the minimum distance in all -> 'insufficient_distance'."""
    counted = [(float(score), float(km)) for score, km in trips if score is not None and km and km > 0]
    total = sum(km for _, km in counted)
    if not trips:
        return {'score': None, 'reason': 'no_trips'}
    if total <= 0 or total < (minimum_km or 0):
        return {'score': None, 'reason': 'insufficient_distance'}
    average = sum(score * km for score, km in counted) / total
    return {'score': max(0, round(average - (phone_points or 0))), 'reason': None}
