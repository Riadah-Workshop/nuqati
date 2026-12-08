"""Errors the apps report (app/app_errors_logic.py), the export cells and the import size guard. No database."""
import pathlib
import random

from app import app_errors_logic as e
from app import export_safety
from app import geofence_zone_logic as zones

ROOT = pathlib.Path(__file__).resolve().parent
APP = ROOT / "app"
GOOD = {'app': 'driver', 'kind': 'flutter', 'message': "RangeError: Invalid value: Not in inclusive range 0..2: 5",
        'stack': "#0 List.[] (dart:core-patch/growable_array.dart:264:36)\n#1 _HomeState.build (package:nuqati_driver/main.dart:4510:20)\n#2 StatefulElement.build",
        'screen': 'home', 'reference': 'E-7KQ2M9', 'platform': 'Android', 'app_version': '1.0.0+412', 'os_version': 'Android 15 (SM-A546E)', 'count': 3}


def test_what_could_name_a_person_or_a_place_is_replaced():
    dirty = ("Exception: driver 2345678901 at 24.713612, 46.675301 mail sara@example.com "
             "GET https://nuqati.al-riadah.sa/api/v1/mobile/me?token=abc#x Bearer eyJhbGciOi.payloadpart1.signature22 plate ABC 1234")
    clean = e.scrub(dirty)
    for secret in ('2345678901', '24.713612', '46.675301', 'sara@example.com', 'token=abc', 'eyJhbGciOi'):
        assert secret not in clean, secret
    assert '<number>' in clean and clean.count('<coordinate>') == 2 and '<email>' in clean and 'Bearer <token>' in clean
    assert 'https://nuqati.al-riadah.sa/api/v1/mobile/me ' in clean + ' ', 'the page stays, its query goes'
    assert 'ABC 1234' in clean, 'short numbers (a line number, a status code) stay: they are what support needs'
    assert e.scrub(None) == '' and e.scrub('a‮b\x00c') == 'abc'


def test_a_report_is_cleaned_and_bounded():
    report = e.clean(GOOD)
    assert report['app'] == 'driver' and report['kind'] == 'flutter' and report['reference'] == 'E-7KQ2M9' and report['count'] == 3
    assert report['platform'] == 'android' and report['os_version'] == 'Android 15 (SM-A546E)' and len(report['fingerprint']) == 40
    long = e.clean({**GOOD, 'message': 'x' * 5000, 'stack': '\n'.join(f'#{n} frame' for n in range(500)), 'count': 10 ** 9, 'kind': 'weird',
                    'screen': '<script>alert(1)</script>', 'reference': 'made-up'})
    assert len(long['message']) == 400 and len(long['stack'].splitlines()) == 40 and long['count'] == 1000 and long['kind'] == 'handled'
    assert long['screen'] == 'scriptalert(1)/script' and long['reference'] != 'made-up' and long['reference'].startswith('E-')
    assert e.clean({**GOOD, 'app': 'web'}) is None and e.clean({**GOOD, 'message': '   '}) is None


def test_the_same_error_has_the_same_fingerprint_whatever_the_line_or_the_numbers():
    first = e.clean(GOOD)
    moved = e.clean({**GOOD, 'stack': GOOD['stack'].replace(':4510:20', ':4633:9'), 'message': GOOD['message'].replace('0..2: 5', '0..7: 9')})
    assert first['fingerprint'] == moved['fingerprint']
    assert e.clean({**GOOD, 'app': 'manager'})['fingerprint'] != first['fingerprint']
    assert e.clean({**GOOD, 'message': 'StateError: Bad state'})['fingerprint'] != first['fingerprint']


def test_a_reference_is_short_and_unmistakable():
    reference = e.new_reference(random.Random(7))
    assert len(reference) == 8 and reference.startswith('E-') and not set(reference[2:]) & set('01OILU')
    assert e.clean_reference(' e-7kq2m9 ') == 'E-7KQ2M9'
    for bad in ('', None, 'E-123', 'E-0OIL11', 'X-7KQ2M9'):
        assert e.clean_reference(bad) != bad and e.clean_reference(bad).startswith('E-')


def test_the_server_keeps_the_rules():
    feature = (APP / 'features' / 'app_errors.py').read_text(encoding='utf-8')
    assert "@app.post('/api/v1/mobile/app-errors', dependencies=[Depends(limit('error_report'))])" in feature
    assert 'user: User = Depends(current_user)' in feature.split("def report_app_errors")[1].split('\n')[0], 'only a signed-in phone reports'
    assert feature.count("allow(user, 'super_admin')") == 2, 'reading and resolving are support\'s alone'
    assert 'report = rules.clean(item.model_dump())' in feature, 'the server cleans again whatever the phone sent'
    assert 'PRUNE_SQL' in feature and 'KEEP_DAYS = 90' in (APP / 'app_errors_logic.py').read_text(encoding='utf-8')
    migration = (APP / 'migrations' / 'versions' / '0026_app_error_reports.py').read_text(encoding='utf-8')
    assert 'revision = "0026"' in migration and 'down_revision = "0025"' in migration
    assert ' company_id ' not in migration, "kept as account_company: the line is support's own, not part of a company's change log"
    assert 'from .features import app_errors' in (APP / 'main.py').read_text(encoding='utf-8')


def test_a_cell_that_begins_like_a_formula_is_written_as_text_in_every_export():
    assert export_safety.safe_cell('=HYPERLINK("http://x","y")') == '\'=HYPERLINK("http://x","y")'
    assert export_safety.safe_cell('  +966500000000') == "'  +966500000000" and export_safety.safe_cell('@cmd') == "'@cmd"
    assert export_safety.safe_cell('Sara') == 'Sara' and export_safety.safe_cell(-5) == -5 and export_safety.safe_cell(None) is None
    assert export_safety.safe_row(['=1+1', 3, 'ok']) == ["'=1+1", 3, 'ok']
    monthly = (APP / 'features' / 'monthly_reports.py').read_text(encoding='utf-8')
    assert 'w.writerows(safe_row(row) for row in rows)' in monthly and "ws.append([safe_cell(v) if v is not None else '' for v in row])" in monthly
    assert 'writer.writerows(safe_row(row) for row in rows)' in (APP / 'report_subscriptions.py').read_text(encoding='utf-8')


def test_a_sheet_that_unpacks_to_far_more_than_it_weighs_is_refused_unread():
    feature = (APP / 'features' / 'geofence_zones.py').read_text(encoding='utf-8')
    guard = feature.index('sum(part.file_size for part in parts)>zone_rules.MAX_IMPORT_UNPACKED_BYTES')
    assert guard < feature.index('book=load_workbook('), 'the sizes are checked before the workbook is opened'
    assert zones.MAX_IMPORT_UNPACKED_BYTES == 20_000_000
