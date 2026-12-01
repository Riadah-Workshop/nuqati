"""Rules for vehicle service records (app/service_records_logic.py): no web framework, no database."""
import base64
import hashlib
from datetime import date

import pytest

from app import service_records_logic as logic
from app.service_records_logic import RecordError

TODAY = date(2026, 11, 30)
JPEG = b'\xff\xd8\xff\xe0' + b'x' * 50 + b'\xff\xd9'
PNG = b'\x89PNG\r\n\x1a\n' + b'x' * 50
PDF = b'%PDF-1.7\n' + b'x' * 50 + b'\n%%EOF\n'


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_kinds_and_what_the_driver_may_add():
    assert set(logic.KINDS) == {'ENGINE_OIL', 'SPARK_PLUGS', 'TRANSMISSION_OIL', 'TYRES', 'BATTERY'}
    assert set(logic.DRIVER_KINDS) == {'BATTERY', 'TYRES'}
    assert 'BATTERY' not in logic.SCHEDULE_KINDS, 'a battery has no kilometre schedule'
    assert logic.clean_kind('BATTERY', logic.DRIVER_KINDS) == 'BATTERY'
    for bad in ('ENGINE_OIL', 'battery', '', 'BRAKES'):
        with pytest.raises(RecordError):
            logic.clean_kind(bad, logic.DRIVER_KINDS)
    assert logic.clean_kind('ENGINE_OIL') == 'ENGINE_OIL', 'a manager may record every kind'


def test_add_months_keeps_the_last_day_of_a_short_month():
    assert logic.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert logic.add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert logic.add_months(date(2026, 11, 30), 3) == date(2027, 2, 28)
    assert logic.add_months(date(2026, 12, 15), 12) == date(2027, 12, 15)
    assert logic.add_months(date(2026, 3, 15), -12) == date(2025, 3, 15)


def test_the_service_date_is_not_in_the_future_and_not_ancient():
    assert logic.check_serviced_on(TODAY, TODAY) == TODAY
    assert logic.check_serviced_on(date(2026, 12, 1), TODAY) == date(2026, 12, 1), 'one day of slack for the phone clock'
    with pytest.raises(RecordError):
        logic.check_serviced_on(date(2026, 12, 2), TODAY)
    assert logic.check_serviced_on(date(2011, 11, 30), TODAY)
    with pytest.raises(RecordError):
        logic.check_serviced_on(date(2011, 11, 29), TODAY)


def test_warranty_from_months_or_from_an_end_date():
    on = date(2026, 11, 30)
    assert logic.warranty_end(on, 12, None) == (12, date(2027, 11, 30))
    assert logic.warranty_end(on, 24, None) == (24, date(2028, 11, 30))
    assert logic.warranty_end(on, 0, None) == (0, None), '0 months means no warranty'
    assert logic.warranty_end(on, None, None) == (None, None), 'not stated'
    assert logic.warranty_end(on, 12, date(2028, 1, 1)) == (12, date(2028, 1, 1)), 'an end date wins over months'
    assert logic.warranty_end(on, None, on) == (None, on)
    for months in (-1, 121):
        with pytest.raises(RecordError):
            logic.warranty_end(on, months, None)
    with pytest.raises(RecordError):
        logic.warranty_end(on, None, date(2026, 11, 29))
    with pytest.raises(RecordError):
        logic.warranty_end(on, None, date(2036, 12, 1))
    assert logic.warranty_end(on, None, date(2036, 11, 30))[1] == date(2036, 11, 30)


def test_warranty_status_boundaries():
    assert logic.warranty_status(None, TODAY) == 'none'
    assert logic.warranty_status(date(2026, 11, 29), TODAY) == 'expired'
    assert logic.warranty_status(TODAY, TODAY) == 'expiring', 'the last day still counts'
    assert logic.warranty_status(date(2026, 12, 30), TODAY) == 'expiring', '30 days left'
    assert logic.warranty_status(date(2026, 12, 31), TODAY) == 'active', '31 days left'


def test_the_driver_gives_the_current_odometer_and_the_manager_the_one_at_the_service():
    assert logic.check_odometer(90500, 90000, by_driver=True) == 90500.0
    assert logic.check_odometer(90000, 90000, by_driver=True) == 90000.0
    assert logic.check_odometer(500, None, by_driver=True) == 500.0, 'no recorded odometer yet'
    with pytest.raises(RecordError, match='audited correction'):
        logic.check_odometer(89999, 90000, by_driver=True)
    assert logic.check_odometer(85000, 90000, by_driver=False) == 85000.0, 'a past service'
    assert logic.check_odometer(90000, 90000, by_driver=False) == 90000.0
    with pytest.raises(RecordError, match='Correct the vehicle odometer'):
        logic.check_odometer(90001, 90000, by_driver=False)
    for bad in (-1, 3_000_001, float('nan'), True, '5000', None):
        with pytest.raises(RecordError):
            logic.check_odometer(bad, 1000, by_driver=True)


def test_every_allowed_file_type_is_accepted_by_its_own_bytes():
    for category, mime, data in (('invoice', 'image/jpeg', JPEG), ('warranty', 'image/png', PNG), ('other', 'application/pdf', PDF)):
        attachment = logic.decode_attachment(category, mime, b64(data))
        assert (attachment.category, attachment.mime_type, attachment.data) == (category, mime, data)
        assert attachment.sha256 == hashlib.sha256(data).hexdigest()
        assert attachment.size == len(data)


@pytest.mark.parametrize('category, mime, data, message', [
    ('invoice', 'image/jpeg', PNG, 'JPEG'),                       # a PNG sent as a JPEG
    ('invoice', 'image/jpeg', b'\xff\xd8\xff\xe0 cut off', 'JPEG'),   # a JPEG that stops early
    ('invoice', 'image/png', JPEG, 'PNG'),
    ('invoice', 'application/pdf', b'%PDF-1.7 no end marker', 'PDF'),
    ('invoice', 'application/pdf', b'<html>%%EOF', 'PDF'),
    ('invoice', 'text/html', b'<html></html>', 'JPEG, PNG or PDF'),
    ('invoice', 'image/svg+xml', b'<svg/>', 'JPEG, PNG or PDF'),
    ('receipt', 'image/jpeg', JPEG, 'category'),
])
def test_a_file_that_is_not_what_it_says_is_refused(category, mime, data, message):
    with pytest.raises(RecordError, match=message):
        logic.decode_attachment(category, mime, b64(data))


def test_file_size_and_encoding_limits():
    big = b'\xff\xd8\xff' + b'x' * logic.MAX_ATTACHMENT_BYTES + b'\xff\xd9'
    with pytest.raises(RecordError, match='950 KB'):
        logic.decode_attachment('invoice', 'image/jpeg', b64(big))
    just = b'\xff\xd8\xff' + b'x' * (logic.MAX_ATTACHMENT_BYTES - 5) + b'\xff\xd9'
    assert len(just) == logic.MAX_ATTACHMENT_BYTES
    assert logic.decode_attachment('invoice', 'image/jpeg', b64(just)).size == logic.MAX_ATTACHMENT_BYTES
    with pytest.raises(RecordError, match='950 KB'):
        logic.decode_attachment('invoice', 'image/jpeg', '')
    for bad in ('not base64!!', '/9j/4AAQ', 'a b c d'):
        with pytest.raises(RecordError):
            logic.decode_attachment('invoice', 'image/jpeg', bad)


def test_how_many_files_a_record_may_hold():
    logic.check_attachment_count(0, 3)
    logic.check_attachment_count(3, 3)
    with pytest.raises(RecordError, match='At most 3'):
        logic.check_attachment_count(0, 4)
    with pytest.raises(RecordError, match='at most 6'):
        logic.check_attachment_count(4, 3)


def test_free_text_is_plain_and_a_void_reason_is_required():
    assert logic.clean_detail(None) == '' and logic.clean_detail('   ') == ''
    assert logic.clean_detail('  Bosch   S4 \n 70Ah ') == 'Bosch S4 70Ah'
    assert logic.clean_detail('abc‮def\u0007') == 'abcdef', 'direction override and control characters are removed'
    with pytest.raises(RecordError, match='too long'):
        logic.clean_detail('x' * (logic.DETAIL_MAX + 1))
    assert logic.clean_detail('بطارية جديدة 70 أمبير') == 'بطارية جديدة 70 أمبير'
    assert logic.clean_reason('  Wrong vehicle ') == 'Wrong vehicle'
    for empty in ('', '   ', None):
        with pytest.raises(RecordError):
            logic.clean_reason(empty)
