"""Dashcam video: the rules (app/dashcam_videos_logic.py), with no database and no disk."""
import struct
from datetime import datetime, timedelta, timezone

import pytest

from app import dashcam_videos_logic as rules

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def box(kind: bytes, payload: bytes = b'') -> bytes:
    return struct.pack('>I', 8 + len(payload)) + kind + payload


def test_the_owner_decisions_are_the_numbers_in_the_rules():
    assert rules.KEEP_DAYS == 15 and rules.KEEP_FOR == timedelta(days=15)
    assert rules.CAMERAS == ('road', 'cabin')


def test_cameras_are_stored_in_one_order_and_unknown_names_are_refused():
    assert rules.cameras_text(['cabin', 'road']) == 'road,cabin' and rules.cameras_text(['cabin']) == 'cabin' and rules.cameras_text([]) == ''
    assert rules.cameras_of('road,cabin') == ('road', 'cabin') and rules.cameras_of('cabin') == ('cabin',)
    assert rules.cameras_of('') == () and rules.cameras_of(None) == () and rules.cameras_of('rear,road') == ('road',)
    with pytest.raises(rules.VideoError):
        rules.cameras_text(['road', 'rear'])


def test_a_device_is_connected_for_five_minutes_after_it_was_heard():
    assert rules.is_online(NOW - timedelta(minutes=4), NOW) and not rules.is_online(NOW - timedelta(minutes=6), NOW)
    assert not rules.is_online(None, NOW)


def test_a_request_is_a_past_time_of_ten_seconds_to_three_minutes_on_cameras_the_vehicle_has():
    start = NOW - timedelta(hours=2)
    assert rules.check_request(start, 60, ['cabin', 'road'], ('road', 'cabin'), NOW) == (start, start + timedelta(seconds=60), ('road', 'cabin'))
    assert rules.check_request(start, 10, ['road'], ('road',), NOW)[2] == ('road',)
    assert rules.check_request(NOW - timedelta(seconds=180), 180, ['road'], ('road',), NOW)[1] == NOW


@pytest.mark.parametrize('start, seconds, cameras, have', [
    (NOW - timedelta(hours=1), 9, ['road'], ('road',)),                      # too short
    (NOW - timedelta(hours=1), 181, ['road'], ('road',)),                    # too long
    (NOW - timedelta(seconds=30), 60, ['road'], ('road',)),                  # ends in the future
    (NOW - timedelta(days=31), 60, ['road'], ('road',)),                     # older than the camera keeps
    (NOW - timedelta(hours=1), 60, [], ('road',)),                           # no camera chosen
    (NOW - timedelta(hours=1), 60, ['road', 'road'], ('road',)),             # the same camera twice
    (NOW - timedelta(hours=1), 60, ['rear'], ('road',)),                     # not a camera
    (NOW - timedelta(hours=1), 60, ['cabin'], ('road',)),                    # a camera this vehicle does not have
    (datetime(2026, 12, 21, 10, 0), 60, ['road'], ('road',)),                # no timezone
    (NOW - timedelta(hours=1), 60.5, ['road'], ('road',)),                   # not a whole number of seconds
])
def test_a_request_outside_the_rules_is_refused(start, seconds, cameras, have):
    with pytest.raises(rules.VideoError):
        rules.check_request(start, seconds, cameras, have, NOW)


def test_only_a_file_that_starts_as_an_mp4_is_kept():
    assert rules.looks_like_mp4(box(b'ftyp', b'isom\x00\x00\x02\x00isomiso2'))
    assert rules.looks_like_mp4(box(b'styp', b'msdh\x00\x00\x00\x00'))
    assert not rules.looks_like_mp4(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR')
    assert not rules.looks_like_mp4(b'<html><body>') and not rules.looks_like_mp4(b'') and not rules.looks_like_mp4(b'\x00\x00\x00\x00ftypisom')


def test_only_whole_boxes_are_read_from_a_file_that_is_still_being_written():
    data = box(b'ftyp', b'isom') + box(b'moov', b'm' * 40) + box(b'moof', b'f' * 20) + box(b'mdat', b'd' * 100)
    assert rules.whole_boxes(data) == [(b'ftyp', 0, 12), (b'moov', 12, 48), (b'moof', 60, 28), (b'mdat', 88, 108)]
    assert [kind for kind, _, _ in rules.whole_boxes(data[:-1])] == [b'ftyp', b'moov', b'moof'], 'a box still being written is not there yet'
    assert rules.whole_boxes(data[:5]) == [] and rules.whole_boxes(b'') == []
    assert rules.whole_boxes(data[60:], 60) == [(b'moof', 60, 28), (b'mdat', 88, 108)], 'starts are counted from the given place'
    big = struct.pack('>I', 1) + b'mdat' + struct.pack('>Q', 16 + 5) + b'12345'
    assert rules.whole_boxes(big) == [(b'mdat', 0, 21)] and rules.whole_boxes(big[:-1]) == []
    assert rules.whole_boxes(struct.pack('>I', 4) + b'free' + b'x' * 20) == [], 'a size smaller than its own header is not a box'
    assert rules.whole_boxes(box(b'ftyp') + b'\x00\x00\x00\x10\xff\xfe\x00\x01' + b'x' * 8) == [(b'ftyp', 0, 8)], 'stops at bytes that are not a box'


def test_a_late_viewer_gets_the_opening_part_and_the_newest_whole_fragment():
    opening = [(b'ftyp', 0, 12), (b'moov', 12, 48)]
    assert rules.live_join(opening) is None, 'no fragment yet'
    assert rules.live_join(opening + [(b'moof', 60, 28)]) is None, 'the first fragment is not whole yet'
    one = opening + [(b'moof', 60, 28), (b'mdat', 88, 108)]
    assert rules.live_join(one) == (60, 60)
    three = one + [(b'moof', 196, 28), (b'mdat', 224, 100), (b'moof', 324, 28), (b'mdat', 352, 90)]
    assert rules.live_join(three) == (60, 324)
    assert rules.live_join(three + [(b'moof', 442, 28)]) == (60, 324), 'a fragment without its data is not started from'
    assert rules.live_join([(b'moof', 0, 28), (b'mdat', 28, 100)]) is None, 'no opening part: a browser could not play it'


def test_a_live_session_ends_unanswered_unwatched_or_at_the_time_limit():
    asked = NOW - timedelta(seconds=30)
    assert rules.live_end_reason('requested', asked, None, NOW, NOW) is None
    assert rules.live_end_reason('requested', NOW - timedelta(seconds=61), None, NOW, NOW) == 'no_answer'
    assert rules.live_end_reason('live', asked, NOW - timedelta(seconds=20), NOW - timedelta(seconds=31), NOW) == 'not_watched'
    assert rules.live_end_reason('live', NOW - timedelta(seconds=400), NOW - timedelta(seconds=299), NOW, NOW) is None
    assert rules.live_end_reason('live', NOW - timedelta(seconds=400), NOW - timedelta(seconds=301), NOW, NOW) == 'time_limit'
    assert rules.live_end_reason('live', NOW - timedelta(seconds=400), NOW - timedelta(seconds=120), NOW, NOW) is None, 'a live picture is not ended for the time it took to answer'
