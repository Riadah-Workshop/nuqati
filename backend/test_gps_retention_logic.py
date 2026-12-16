"""The GPS clean-up's setting (app/gps_retention_logic.py): off unless set, a value it cannot trust deletes nothing, and the cut-off.

No database needed. The clean-up itself on a real database is in test_gps_retention_postgres.py; the source checks (who runs it, how
often, the compose file) are at the end of this file."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import gps_retention_logic as rules

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('raw', [None, '', '   ', '0', ' 0 '])
def test_unset_empty_or_zero_keeps_everything(raw):
    assert rules.retention_days(raw) == (0, None)


@pytest.mark.parametrize('raw', ['abc', '12 months', '365.5', '1e3'])
def test_a_value_that_is_not_a_whole_number_deletes_nothing_and_says_why(raw):
    days, problem = rules.retention_days(raw)
    assert days == 0 and 'not a whole number' in problem and rules.DAYS_SETTING in problem


def test_a_negative_value_deletes_nothing():
    days, problem = rules.retention_days('-30')
    assert days == 0 and 'negative' in problem


@pytest.mark.parametrize('raw', ['1', '30', '90', '119'])
def test_a_period_shorter_than_the_offline_upload_window_is_refused(raw):
    days, problem = rules.retention_days(raw)
    assert days == 0 and str(rules.MIN_DAYS) in problem


def test_the_minimum_outlives_the_ninety_days_an_offline_trip_may_still_arrive():
    assert rules.MIN_DAYS > 90
    trips = (ROOT / 'backend' / 'app' / 'features' / 'trips.py').read_text(encoding='utf-8')
    assert 'return 90  # Same maximum age as offline trip creation.' in trips, 'the offline window changed: check MIN_DAYS'


def test_a_period_longer_than_ten_years_is_refused():
    days, problem = rules.retention_days('36500')
    assert days == 0 and 'ten years' in problem


@pytest.mark.parametrize('raw,expected', [('120', 120), ('365', 365), (' 730 ', 730), ('3650', 3650)])
def test_accepted_periods(raw, expected):
    assert rules.retention_days(raw) == (expected, None)


@pytest.mark.parametrize('raw,expected', [('1', True), ('true', True), ('YES', True), ('on', True),
                                          (None, False), ('', False), ('0', False), ('no', False)])
def test_dry_run(raw, expected):
    assert rules.is_dry_run(raw) is expected


def test_the_cut_off_is_the_number_of_days_before_now():
    now = datetime(2027, 6, 1, 12, 0, tzinfo=timezone.utc)
    assert rules.delete_before(now, 365) == now - timedelta(days=365)


def test_the_api_monitor_runs_the_clean_up_and_a_failure_never_stops_it():
    monitor = (ROOT / 'backend' / 'app' / 'connectivity_alerts.py').read_text(encoding='utf-8')
    block = monitor.split('if rounds % 360 == 1:', 1)[1].split('if _monitor_stop.wait(', 1)[0]
    assert 'purge_old_gps(session)' in block and "log.exception('NUQATI_GPS_RETENTION_FAILED')" in block


def test_the_production_compose_file_passes_the_settings_and_they_default_to_off():
    compose = (ROOT / 'compose.yml').read_text(encoding='utf-8')
    api = compose.split('\n  api:', 1)[1].split('depends_on:', 1)[0]
    assert 'NUQATI_GPS_RETENTION_DAYS: ${NUQATI_GPS_RETENTION_DAYS:-0}' in api
    assert 'NUQATI_GPS_RETENTION_DRY_RUN: ${NUQATI_GPS_RETENTION_DRY_RUN:-}' in api
    example = (ROOT / '.env.example').read_text(encoding='utf-8')
    assert '# NUQATI_GPS_RETENTION_DAYS=0' in example and '# NUQATI_GPS_RETENTION_DRY_RUN=' in example


def test_the_clean_up_never_touches_an_active_trip_and_the_ci_runs_its_live_test():
    job = (ROOT / 'backend' / 'app' / 'gps_retention.py').read_text(encoding='utf-8')
    assert job.count("t.status <> 'active'") == 3
    ci = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    assert 'backend/test_gps_retention_postgres.py' in ci
