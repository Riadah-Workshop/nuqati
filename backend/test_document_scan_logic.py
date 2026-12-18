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
    assert s.read('2073415800\n123456789', 'registration', TODAY)['number'] is None, 'a serial only beside its label'
    assert s.read('الرقم التسلسلي 12345678 and 87654321', 'registration', TODAY)['number'] is None, 'two serials: none offered'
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


# The owner, 18 December 2026: saved only when it is his own card. Texts as the readers gave them for real cards (numbers changed).
LICENCE = ('ناريخ الإصدار £/+A/+T ¥£ \\ 11/06/2013 5ا\nناريخ الإنتقاء 5 EXP 05/11/2032 ١555/١8/٠.\n0 5 2012345678\n'
           'DOB 18/07/1988 «}E+A/)S/+0 he')
OLD_IQAMA = 'دندسة اتصالات سلكية\n20122 34578\n١ 5 5 2/٠ المبلاد\nالإصدار ١٤٤٥/٠١/١٦ الميلاد ١٩٨٨/٠٧/١٨'
DIGITAL_IQAMA = 'رقم الهوية: ٢٠١٢٣٤٥٦٧٨\nتاريخ الانتهاء: ٢٠٢٧/٠١/٢٣\nتاريخ الميلاد: ١٩٨٨/٠٧/١٨'
REGISTRATION = 'هوية المالك ٢٠١٢٣٤٥٦٧٨\nWDDNG5GB0AA312360 البيكل\nنوع التسجيل خاص 6200 AXR\nالرقم التسلسلي ١١٨١٢٧٩٠٠'


def test_his_own_licence_and_iqama_pass_with_a_digit_or_two_misread_and_another_person_s_are_refused():
    assert s.check(LICENCE, 'licence', TODAY, own_id='2012345678') == {'verdict': 'ok', 'number': '2012345678', 'expires_on': '2032-11-05'}
    assert s.check(LICENCE, 'licence', TODAY, own_id='1098765432')['verdict'] == 'other'
    old = s.check(OLD_IQAMA, 'iqama', TODAY, own_id='2012345678')
    assert old['verdict'] == 'ok' and old['expires_on'] is None, 'this card prints no expiry: the issue day is not taken for it'
    assert s.check(DIGITAL_IQAMA, 'iqama', TODAY, own_id='2012345678') == {'verdict': 'ok', 'number': '2012345678', 'expires_on': '2027-01-23'}
    assert s.check('nothing readable', 'iqama', TODAY, own_id='2012345678')['verdict'] == 'unread'
    assert s.check(DIGITAL_IQAMA, 'iqama', TODAY)['verdict'] == 'unchecked', 'no ID number on his profile'


def test_the_registration_must_carry_his_vehicle_s_plate():
    ok = s.check(REGISTRATION, 'registration', TODAY, own_plate='6200 AXR')
    assert ok == {'verdict': 'ok', 'number': '118127900', 'expires_on': None}
    assert s.check(REGISTRATION, 'registration', TODAY, own_plate='6200RXA')['verdict'] == 'ok', 'letters in the other order'
    assert s.check(REGISTRATION, 'registration', TODAY, own_plate='6200RSA')['verdict'] == 'other'
    assert s.check(REGISTRATION, 'registration', TODAY, own_plate='1234 AXR')['verdict'] == 'other'
    assert s.plate_parts('6200 AXR') == ('6200', 'AXR') and s.plate_parts('أ ص ر ٦٢٠٠') == ('6200', 'AXR')


def test_the_plate_is_matched_without_spaces_letters_and_digits_only():
    """The owner, 18 December 2026: ignore the spaces; what matters is the letters and the digits, in English only."""
    for card in ('رقم اللوحة 6200AXR', '6 2 0 0 A X R', 'AXR-6200', 'رقم اللوحة ٦٢٠٠ أ ص ر\n6200 A X R'):
        assert s.check(card, 'registration', TODAY, own_plate='6200 AXR')['verdict'] == 'ok', card
    assert s.check('رقم اللوحة ٦٢٠٠ أ ص ر', 'registration', TODAY, own_plate='6200 AXR')['verdict'] == 'unread', 'the Arabic plate is not read'
    assert s.check('6200 AXR', 'registration', TODAY, own_plate='6200 RSA')['verdict'] == 'other', 'S is not X'



def test_a_hijri_expiry_in_arabic_digits_is_read_as_the_readers_give_it():
    """The owner, 18 December 2026: the registration's expiry is printed in Hijri with Arabic-Indic digits and was not read. Any
    expiry (Hijri or Gregorian, Arabic or English digits) is turned into its Gregorian day. These lines are what Tesseract's
    Arabic-script model gives for ١٤٤٩/٠٧/٢٢: direction marks around it, Persian forms of some digits, the first ١ read as ٠."""
    best = 'تاريخ الانتهاء: \u200e٠٤٤۹/۰۷/۲۲\u200f ه\nتاريخ الإصدار: ٠٤٤١/٠۷/۲۴\nرقم اللوحة 1۲0٠ أ ص ر 6200 AXR'
    assert s.check(best, 'registration', TODAY, own_plate='6200 AXR') == {'verdict': 'ok', 'number': None, 'expires_on': '2027-12-20'}
    assert s.expiry_in('تاريخ الانتهاء ١٤٤٩/٠٧/٢٢ هـ', TODAY) == '2027-12-20'
    assert s.expiry_in('تاريخ الانتهاء ٢٢/٠٧/١٤٤٩هـ', TODAY) == '2027-12-20', 'day first'
    assert s.expiry_in('تاريخ الانتـــهاء ١٤٤٩؍٠٧؍٢٢', TODAY) == '2027-12-20', 'kashida and the Arabic date separator'
    assert s.expiry_in('Expiry Date 20/12/2027', TODAY) == '2027-12-20'
    assert s.expiry_in('صالحة حتى 2027-12-20', TODAY) == '2027-12-20', 'a misread label: the only day still to come'
    assert s.expiry_in('تاريخ الإصدار ١٤٤٦/٠٧/٢٣\nتاريخ الميلاد ١٤٠٨/٠١/٠١', TODAY) is None, 'past days only: no expiry'
