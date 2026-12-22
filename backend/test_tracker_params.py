"""What a tracker's record says (app/tracker_params.py): the named parameters, which input is the ignition and which the panic
button (the owner's defaults), and which signal follows the driving. No database needed."""
from app import tracker_params as tp

V = 'teltonika'


def test_a_stored_record_is_read_whatever_shape_it_has():
    assert tp.io_of('{"event_id":0,"priority":0,"io":{"239":1,"66":13850,"78":"0a1b"}}') == {239: 1, 66: 13850}
    assert tp.io_of({'io': {'1': 0}}) == {1: 0}
    assert tp.io_of(None) == {} and tp.io_of('not json') == {} and tp.io_of('[1,2]') == {}


def test_parameters_are_named_scaled_and_grouped():
    found = {p['key']: p for p in tp.describe(V, {239: 1, 66: 13850, 67: 4012, 113: 94, 21: 4, 1: 0, 179: 1, 16: 1234567, 200: 2, 9999: 7})}
    assert (found['66']['group'], found['66']['name_en'], found['66']['text']) == ('power', 'External voltage (vehicle)', '13.85 V')
    assert found['67']['text'] == '4.012 V' and found['113']['text'] == '94 %' and found['21']['text'] == '4 / 5'
    assert found['239']['value'] is True and found['239']['text'] == 'on' and found['1']['text'] == 'off' and found['179']['group'] == 'io'
    assert found['16']['text'] == '1234.567 km' and found['200']['text'] == 'Deep sleep'
    assert found['9999'] == {'key': '9999', 'group': 'other', 'name_en': 'Parameter 9999', 'name_ar': 'المعامل 9999', 'kind': 'num', 'value': 7, 'text': '7'}
    assert all(p['name_ar'] for p in found.values()) and {p['group'] for p in found.values()} <= set(tp.GROUPS)


def test_inputs_and_outputs_are_numbered_as_the_tracker_numbers_them():
    io = {1: 1, 2: 0, 179: 1}
    assert tp.inputs_of(V, io) == {1: True, 2: False} and tp.outputs_of(V, io) == {1: True} and tp.first_input(V) == 1
    assert tp.inputs_of('unknown-make', io) == {} and tp.first_input('unknown-make') == 1


def test_the_ignition_is_read_by_the_devices_setting():
    io = {239: 1, 1: 0, 2: 1, 66: 12100}
    assert tp.resolved_source(V, 'auto') == 'tracker' and tp.resolved_source('unknown-make', 'auto') == 'input:1'
    assert tp.ignition_of(V, io, 'auto') is True and tp.ignition_of(V, io, 'tracker') is True
    assert tp.ignition_of(V, io, 'input:1') is False and tp.ignition_of(V, io, 'input:2') is True and tp.ignition_of(V, io, 'input:3') is None
    assert tp.ignition_of(V, io, 'power') is False and tp.ignition_of(V, {66: 13900}, 'power') is True
    assert tp.ignition_of(V, {66: 24600}, 'power') is False and tp.ignition_of(V, {66: 27800}, 'power') is True, 'a 24 V truck'
    assert tp.ignition_of(V, {66: 0}, 'power') is None and tp.ignition_of(V, {}, 'power') is None, 'on USB there is no vehicle voltage'
    assert tp.ignition_of(V, io, 'movement') is None and tp.ignition_of(V, {}, 'auto') is None
    assert all(tp.valid_source(s) for s in ('auto', 'tracker', 'power', 'movement', 'input:0', 'input:8'))
    assert not any(tp.valid_source(s) for s in ('', 'input:9', 'input:x', 'input:', 'din1', 'AUTO'))


def test_the_panic_button_is_the_input_after_the_ignition_by_default():
    assert tp.panic_number(V, 'auto', 'auto') == 2, 'the ignition is the tracker signal: the second input'
    assert tp.panic_number(V, 'auto', 'input:1') == 2 and tp.panic_number(V, 'auto', 'input:0') == 1 and tp.panic_number(V, 'auto', 'input:2') == 3
    assert tp.panic_number(V, 'auto', 'power') == 2 and tp.panic_number(V, 'auto', 'movement') == 2
    assert tp.panic_number(V, 'none', 'auto') is None and tp.panic_number(V, '1', 'auto') == 1 and tp.panic_number(V, '3', 'input:1') == 3
    assert tp.panic_number(V, '1', 'input:1') is None, 'never the ignition input'
    assert all(tp.valid_panic(s) for s in ('auto', 'none', '0', '8')) and not any(tp.valid_panic(s) for s in ('', '9', '-1', 'x'))


def records(n_moving, n_standing, moving_io, standing_io):
    return ([{'io': dict(moving_io), 'speed_kmh': 60.0, 'fix': True} for _ in range(n_moving)]
            + [{'io': dict(standing_io), 'speed_kmh': 0.0, 'fix': True} for _ in range(n_standing)])


def test_the_signal_that_follows_the_driving_is_found():
    # the tracker's own signal works: it is the choice, though the input and the voltage follow too
    found = tp.detect_ignition(V, records(50, 10, {239: 1, 1: 1, 66: 14000}, {239: 0, 1: 0, 66: 12300}))
    assert found['choice'] == 'tracker' and found['moving_records'] == 50
    assert [c['source'] for c in found['candidates']] == ['tracker', 'input:1', 'power'] and all(c['qualifies'] for c in found['candidates'])
    # the tracker's signal is dead (always off), the wire is on input 2
    found = tp.detect_ignition(V, records(50, 10, {239: 0, 1: 0, 2: 1, 66: 14000}, {239: 0, 1: 0, 2: 0, 66: 12300}))
    assert found['choice'] == 'input:2'
    assert {c['source']: c['qualifies'] for c in found['candidates']} == {'tracker': False, 'input:1': False, 'input:2': True, 'power': True}
    # no wire at all: only the voltage follows the engine
    assert tp.detect_ignition(V, records(50, 10, {239: 0, 1: 0, 66: 14100}, {239: 0, 1: 0, 66: 12400}))['choice'] == 'power'
    # an input that is always on says nothing, and nothing else follows: movement
    assert tp.detect_ignition(V, records(50, 10, {239: 1, 1: 1}, {239: 1, 1: 1}))['choice'] == 'movement'
    # an input on in only 80 % of the driving is not the ignition
    mixed = records(40, 10, {1: 1}, {1: 0}) + records(10, 0, {1: 0}, {})
    assert tp.detect_ignition(V, mixed)['choice'] == 'movement'


def test_too_little_driving_gives_no_choice_yet():
    found = tp.detect_ignition(V, records(tp.MIN_MOVING_RECORDS - 1, 30, {239: 1}, {239: 0}))
    assert found['choice'] is None and found['candidates'][0]['qualifies'] is False
    assert tp.detect_ignition(V, [])['choice'] is None
    slow = [{'io': {239: 1}, 'speed_kmh': 5.0, 'fix': True}] * 40 + [{'io': {239: 1}, 'speed_kmh': 90.0, 'fix': False}] * 40
    assert tp.detect_ignition(V, slow)['moving_records'] == 0, '5 km/h is not driving, and a speed without a fix is not believed'
