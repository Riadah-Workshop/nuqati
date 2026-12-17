"""How long precise GPS points are kept (docs/compliance/RETENTION_SCHEDULE.md, R1). Rules only; the clean-up is app/gps_retention.py.

The clean-up is OFF unless the server setting NUQATI_GPS_RETENTION_DAYS holds a number of days. Unset, empty or 0 keeps everything,
as before. A value the job cannot trust (not a whole number, negative, or shorter than MIN_DAYS) also keeps everything, and the
reason is written to the API log, so a typing mistake never deletes data.

MIN_DAYS is 120 because the driver app may still upload a trip recorded offline up to 90 days after it was driven
(features/trips.py, _mobile_replay_days): the points of a trip, and the receipts that stop the same point being stored twice, must
outlive that window with a margin.

NUQATI_GPS_RETENTION_DRY_RUN=1 makes the job only count what it would delete (API log line NUQATI_GPS_RETENTION and one
security_audit row), so the owner can look at the numbers before the first real run.
"""
from __future__ import annotations

from datetime import datetime, timedelta

DAYS_SETTING = 'NUQATI_GPS_RETENTION_DAYS'
DRY_RUN_SETTING = 'NUQATI_GPS_RETENTION_DRY_RUN'
MIN_DAYS = 120
MAX_DAYS = 3650  # ten years: anything longer is almost certainly a typing mistake

# How the job deletes: a few trips at a time, a pause between batches, a ceiling per run so one run never holds the monitor long.
TRIPS_PER_BATCH = 50
ROWS_PER_BATCH = 5000
BATCHES_PER_RUN = 200
PAUSE_SECONDS = 0.2


def retention_days(raw: str | None) -> tuple[int, str | None]:
    """(days, problem). days == 0 means the clean-up is off. problem is a short sentence for the log when the value was refused."""
    value = (raw or '').strip()
    if value in ('', '0'):
        return 0, None
    try:
        days = int(value)
    except ValueError:
        return 0, f'{DAYS_SETTING}={value!r} is not a whole number of days; nothing is deleted'
    if days < 0:
        return 0, f'{DAYS_SETTING}={days} is negative; nothing is deleted'
    if days < MIN_DAYS:
        return 0, f'{DAYS_SETTING}={days} is shorter than the minimum of {MIN_DAYS} days; nothing is deleted'
    if days > MAX_DAYS:
        return 0, f'{DAYS_SETTING}={days} is longer than {MAX_DAYS} days (ten years); nothing is deleted'
    return days, None


def is_dry_run(raw: str | None) -> bool:
    return (raw or '').strip().lower() in ('1', 'true', 'yes', 'on')


def delete_before(now: datetime, days: int) -> datetime:
    """GPS points of trips that ended before this moment (and telematics points recorded before it) are deleted."""
    return now - timedelta(days=days)
