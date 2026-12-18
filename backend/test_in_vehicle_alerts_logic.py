"""In-vehicle alerts (the owner, 19 December 2026): a buzzer or a voice per event, 10 s delay and 5 s unless changed, optional."""
import pytest

from app import in_vehicle_alerts_logic as a


def test_off_unless_chosen_with_the_owners_defaults():
    found, source = a.pick(None, None, None)
    assert source == 'none' and all(v['mode'] == 'off' for v in found.values())
    one = a.clean_one('speeding', {'mode': 'buzzer'})
    assert one == {'mode': 'buzzer', 'delay_s': 10, 'duration_s': 5, 'repeat': True, 'repeat_every_s': 10, 'min_speed_kmh': None}
    assert a.for_phone(found) == {}, 'nothing sounds until a manager turns it on'


def test_each_event_is_checked():
    assert a.clean_one('harsh_braking', {'mode': 'voice', 'repeat': True})['repeat'] is False, 'a moment sounds once'
    assert a.clean_one('speeding', {'mode': 'both', 'min_speed_kmh': 120})['min_speed_kmh'] == 120
    for kind, bad in (('speeding', {'mode': 'loud'}), ('speeding', {'mode': 'buzzer', 'delay_s': 500}), ('speeding', {'mode': 'buzzer', 'duration_s': 0}),
                      ('phone_use', {'mode': 'buzzer', 'min_speed_kmh': 100}), ('speeding', {'mode': 'buzzer', 'duration_s': 20, 'repeat_every_s': 10}),
                      ('speeding', {'mode': 'buzzer', 'repeat': 'yes'})):
        with pytest.raises(a.AlertError):
            a.clean_one(kind, bad)
    with pytest.raises(a.AlertError):
        a.clean({'honking': {'mode': 'buzzer'}})
    assert set(a.clean({'speeding': {'mode': 'buzzer'}})) == set(a.KINDS), 'the whole list is saved; the rest is off'


def test_the_vehicle_then_its_group_then_the_company():
    company, group, vehicle = {'speeding': {'mode': 'buzzer'}}, {'speeding': {'mode': 'voice'}}, {'phone_use': {'mode': 'both'}}
    assert a.pick(None, None, company)[0]['speeding']['mode'] == 'buzzer'
    assert a.pick(None, group, company)[1] == 'group' and a.pick(None, group, company)[0]['speeding']['mode'] == 'voice'
    found, source = a.pick(vehicle, group, company)
    assert source == 'vehicle' and found['speeding']['mode'] == 'off' and found['phone_use']['mode'] == 'both', 'a level gives the whole list'


def test_the_phone_gets_what_sounds_with_the_owners_words():
    told = a.for_phone(a.clean({'speeding': {'mode': 'voice'}, 'phone_use': {'mode': 'both'}, 'harsh_cornering': {'mode': 'voice'}}))
    assert set(told) == {'speeding', 'phone_use', 'harsh_cornering'}
    assert told['speeding']['words']['ar'] == 'لقد تجاوزت السرعة المحددة.' and told['speeding']['lasting'] is True
    assert told['phone_use']['words']['ar'] == 'لا تستخدم الجوال أثناء القيادة.'
    assert told['harsh_cornering']['words']['ar'] == 'خفّف السرعة عند المنعطفات.' and told['harsh_cornering']['lasting'] is False
    assert all(set(v) == {'en', 'ar', 'ur'} for v in (dict(zip(('en', 'ar', 'ur'), w)) for w in a.WORDS.values()))
    assert set(a.WORDS) == set(a.KINDS)
