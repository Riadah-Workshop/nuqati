"""Scan a document to fill its number and expiry day: the rules without a database (app/document_scan_logic.py; 18 December 2026)."""
from datetime import date

from app import document_scan_logic as s
from app import fleet_documents_logic as docs

TODAY = date(2026, 12, 18)


def test_an_iqama_gives_the_id_number_and_the_latest_date_turned_from_hijri():
    text = 'Resident Identity\nID No. 2123456789\nDate of Birth 1990/05/14\nExpiry Date 1449/03/20\nIssue 1447/03/20'
    assert s.read(text, 'iqama', TODAY) == {'number': '2123456789', 'expires_on': '2027-08-22', 'dates': ['2027-08-22', '2025-09-12']}


def test_arabic_digits_and_day_first_dates():
    text = 'رقم الهوية ١٠٢٣٤٥٦٧٨٩\nتاريخ الانتهاء ٢٠/٠٣/١٤٤٩ هـ\nتاريخ الإصدار 2024-01-05'
    found = s.read(text, 'licence', TODAY)
    assert found['number'] == '1023456789' and found['expires_on'] == '2027-08-22' and '2024-01-05' in found['dates']


def test_a_registration_gives_its_serial_and_nothing_is_guessed():
    assert s.read('رقم التسلسل 123456789\nانتهاء الرخصة 1450/01/01', 'registration', TODAY)['number'] == '123456789'
    assert s.read('12345678 and 87654321', 'registration', TODAY)['number'] is None, 'two serials: none offered'
    assert s.read('2123456789 1123456789', 'iqama', TODAY)['number'] in ('2123456789', '1123456789')
    assert s.read('nothing here', 'iqama', TODAY) == {'number': None, 'expires_on': None, 'dates': []}
    assert s.read('Expiry 2099/01/01', 'iqama', TODAY)['expires_on'] is None, 'more than 15 years ahead is not offered'
    assert s.read('Expiry 31/02/2027', 'iqama', TODAY)['expires_on'] is None, 'no such day'


def test_the_number_kept_with_a_document():
    assert docs.clean_number('  2123456789 ') == '2123456789' and docs.clean_number('') is None and docs.clean_number(None) is None
    assert docs.clean_number('AB-12/3') == 'AB-12/3' and len(docs.clean_number('1' * 50)) == 32
    try:
        docs.clean_number('12;DROP')
        raise AssertionError('should refuse')
    except docs.DocumentError:
        pass
