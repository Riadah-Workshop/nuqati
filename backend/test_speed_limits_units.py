"""The per-trip speeding limit helper (backend/app/speed_limits.py): pure Python, no database."""
import copy
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.speed_limits import SpeedLimits, speed_limit_of  # noqa: E402


def test_it_is_a_plain_number_for_code_that_only_needs_one():
    limit = SpeedLimits(100, {1: 80.0})
    assert isinstance(limit, float) and limit == 100.0
    assert limit + 20 == 120.0 and limit > 99 and f"{limit:.0f}" == "100"


def test_a_trip_with_its_own_limit_gets_it_and_the_others_get_the_number():
    limit = SpeedLimits(100, {1: 80.0, 2: 120.0})
    assert speed_limit_of(limit, 1) == 80.0
    assert speed_limit_of(limit, 2) == 120.0
    assert speed_limit_of(limit, 3) == 100.0


def test_a_plain_number_or_an_empty_table_gives_the_number():
    assert speed_limit_of(95, 1) == 95.0
    assert speed_limit_of(95.5, None) == 95.5
    assert speed_limit_of(SpeedLimits(90), 7) == 90.0
    assert speed_limit_of(SpeedLimits(90, {}), 7) == 90.0


def test_arithmetic_drops_the_table_so_nothing_uses_a_stale_one():
    assert not hasattr(SpeedLimits(100, {1: 80.0}) + 20, "by_trip")


def test_the_table_is_copied_not_shared():
    table = {1: 80.0}
    limit = SpeedLimits(100, table)
    table[1] = 10.0
    assert speed_limit_of(limit, 1) == 80.0


def test_it_survives_copying():
    limit = SpeedLimits(100, {1: 80.0})
    for clone in (copy.copy(limit), copy.deepcopy(limit)):
        assert float(clone) == 100.0
        assert speed_limit_of(clone, 1) == 80.0
    revived = pickle.loads(pickle.dumps(limit))
    assert float(revived) == 100.0 and speed_limit_of(revived, 1) == 80.0
