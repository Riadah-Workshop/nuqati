"""The assignment board's rules (app/assignment_board_logic.py): one driver per vehicle, one vehicle per driver."""
from pathlib import Path

from app import assignment_board_logic as b

ROOT = Path(__file__).resolve().parents[1]
# vehicles 1..4; drivers 10 (on vehicle 1), 20 (on vehicle 2), 30 and 40 free
NOW = {1: 10, 2: 20, 3: None, 4: None}


def test_a_free_driver_on_a_free_vehicle():
    assert b.plan([(3, 30)], NOW) == {'changes': [(3, None, 30)], 'displaced': [], 'replaced': []}


def test_a_driver_moved_to_a_free_vehicle_leaves_his_old_one():
    assert b.plan([(3, 10)], NOW) == {'changes': [(1, 10, None), (3, None, 10)], 'displaced': [], 'replaced': []}


def test_dropping_on_a_taken_vehicle_replaces_its_driver_and_says_so():
    assert b.plan([(2, 30)], NOW) == {'changes': [(2, 20, 30)], 'displaced': [20], 'replaced': [20]}
    assert b.plan([(2, 10)], NOW) == {'changes': [(1, 10, None), (2, 20, 10)], 'displaced': [20], 'replaced': [20]}


def test_a_swap_is_two_links_and_nobody_is_left_without_a_vehicle():
    assert b.plan([(2, 10), (1, 20)], NOW) == {'changes': [(1, 10, 20), (2, 20, 10)], 'displaced': [], 'replaced': []}


def test_taking_the_driver_off_a_vehicle_is_not_a_replacement():
    assert b.plan([(1, None)], NOW) == {'changes': [(1, 10, None)], 'displaced': [10], 'replaced': []}
    assert b.plan([(3, None)], NOW)['changes'] == [] and b.plan([(1, 10)], NOW)['changes'] == []


def test_every_change_can_be_undone_by_sending_what_was_there():
    for links in ([(3, 30)], [(3, 10)], [(2, 30)], [(2, 10)], [(2, 10), (1, 20)], [(1, None)]):
        done = b.plan(links, NOW)
        after = dict(NOW)
        after.update({vehicle: to for vehicle, _, to in done['changes']})
        back = b.plan([(vehicle, before) for vehicle, before, _ in done['changes']], after)
        assert len(done['changes']) <= b.MAX_LINKS, links
        assert 'problem' not in back, links                      # (the page sends its undo already confirmed)
        after.update({vehicle: to for vehicle, _, to in back['changes']})
        assert after == NOW, links


def test_nobody_ever_holds_two_vehicles():
    for links in ([(3, 10)], [(2, 10)], [(2, 10), (1, 20)], [(3, 10), (4, 20)], [(1, 20), (3, 10)]):
        after = dict(NOW)
        after.update({vehicle: to for vehicle, _, to in b.plan(links, NOW)['changes']})
        held = [driver for driver in after.values() if driver is not None]
        assert len(held) == len(set(held)), links


def test_what_is_refused():
    assert 'twice' in b.plan([(1, 30), (1, 40)], NOW)['problem'] and 'twice' in b.plan([(3, 30), (4, 30)], NOW)['problem']
    assert 'not found' in b.plan([(99, 30)], NOW)['problem']
    assert 'links' in b.plan([], NOW)['problem'] and 'links' in b.plan([(1, None), (2, None), (3, 30)], NOW)['problem']
    assert b.plan([(1, None), (2, None)], NOW)['displaced'] == [10, 20]


def test_everyone_touched_is_checked_for_a_running_trip():
    assert b.affected_drivers(b.plan([(2, 10)], NOW)['changes']) == [10, 20]
    assert b.affected_drivers(b.plan([(3, 30)], NOW)['changes']) == [30]


def test_overriding_a_handover_needs_a_real_reason():
    assert b.reason_problem('Driver left the company') == '' and b.MIN_REASON == 12
    for weak in (None, '', 'ok', '   a    b   ', 'x' * 11):
        assert 'handover' in b.reason_problem(weak)


def test_the_routes_keep_the_systems_own_rules():
    source = (ROOT / 'backend' / 'app' / 'features' / 'assignment_board.py').read_text(encoding='utf-8')
    assert source.count("allow(user, *MANAGERS)") == 2 and "MANAGERS = ('super_admin', 'company_admin', 'fleet_manager')" in source
    assert '.with_for_update()' in source and 'pending_trip(db, driver_id)' in source
    assert "a.status = 'administratively_released'" in source and "'administrative_release'" in source
    assert source.index('assigned_driver_id = None') < source.index('db.flush()') < source.index('assigned_driver_id = after')
    assert "driver.kind != 'driver'" in source
    access = (ROOT / 'backend' / 'app' / 'access_control.py').read_text(encoding='utf-8')
    assert "('/api/v1/fleet/assignment-board', ('assignment-board',), (), False)" in access and "'handover', 'assignment-board', 'messages'" in access
