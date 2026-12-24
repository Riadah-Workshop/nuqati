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


def test_urdu_is_spoken_in_urdu_even_without_an_urdu_voice():
    """The owner, 19 December 2026: the Urdu voice spoke English. A phone without an Urdu voice reads the same Urdu in Devanagari
    with its Hindi voice (an iPhone has none; on Android it must be downloaded)."""
    assert set(a.URDU_SPOKEN) == set(a.KINDS)
    assert all(any('\u0900' <= c <= '\u097f' for c in text) and not any('\u0600' <= c <= '\u06ff' for c in text) for text in a.URDU_SPOKEN.values())
    told = a.for_phone(a.clean({'phone_use': {'mode': 'voice'}}))
    assert told['phone_use']['words']['ur_spoken'] == 'गाड़ी चलाते हुए फ़ोन इस्तेमाल न करें।'
    assert told['phone_use']['words']['ur'] == 'گاڑی چلاتے ہوئے فون استعمال نہ کریں۔'


def test_a_class_list_sits_between_the_group_and_the_company():
    company, by_class, group = {'speeding': {'mode': 'buzzer'}}, {'phone_use': {'mode': 'voice'}}, {'harsh_braking': {'mode': 'both'}}
    assert a.pick(None, None, company, by_class)[1] == 'class'
    assert a.pick(None, group, company, by_class)[1] == 'group'
    assert a.pick(None, None, company, None)[1] == 'company'


def test_entering_a_slower_road_or_a_turn_is_a_reminder_with_the_roads_number():
    """The owner, 23 December 2026: "I was on a 110 road and entered an 80 road: please slow down, the speed on this road is 80.
    A turn: please slow down to 60." Optional like the rest; it sounds at once and once."""
    assert 'road_limit_change' in a.KINDS and 'road_limit_change' not in a.LASTING
    one = a.clean_one('road_limit_change', {'mode': 'voice', 'repeat': True})
    assert one['delay_s'] == 0 and one['repeat'] is False, 'at once, not 10 s after the road began; once'
    assert a.clean_one('road_limit_change', {'mode': 'voice', 'delay_s': 2})['delay_s'] == 2
    assert a.all_off()['road_limit_change']['delay_s'] == 0 and a.all_off()['speeding']['delay_s'] == 10
    assert a.for_phone(a.pick(None, None, {'speeding': {'mode': 'buzzer'}})[0]).keys() == {'speeding'}, 'a list saved before it existed: off'
    told = a.for_phone(a.clean({'road_limit_change': {'mode': 'both'}}))['road_limit_change']
    assert told['lasting'] is False
    assert told['words']['ar'] == 'دخلت شارع سرعته {limit}، خفّف السرعة.'   # the owner's own words, 24 December 2026
    assert told['turn_words']['ar'] == 'أمامك منعطف، هدّئ السرعة إلى {limit}.'
    assert told['sharp_turn_words']['ar'] == 'أمامك منعطف خطير، هدّئ السرعة إلى {limit}.' and told['sharp_turn_max_kmh'] == 40
    for words in (told['words'], told['turn_words'], told['sharp_turn_words']):
        assert set(words) == {'en', 'ar', 'ur', 'ur_spoken'} and all('{limit}' in text for text in words.values())
    speeding = a.for_phone(a.clean({'speeding': {'mode': 'voice'}}))['speeding']
    assert 'turn_words' not in speeding and 'sharp_turn_words' not in speeding and 'sharp_turn_max_kmh' not in speeding
