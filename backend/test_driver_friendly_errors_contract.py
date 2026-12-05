"""The driver app shows errors the driver can read: a "No internet" banner instead of raw exceptions, plain sentences in three
languages, and a proper dialog when signing out during a trip. Source-level checks (CI compiles the app)."""
import re
from pathlib import Path

MAIN = (Path(__file__).resolve().parent.parent / 'driver_app' / 'main.dart').read_text(encoding='utf-8')


def part(start, end):
    i = MAIN.index(start)
    return MAIN[i:MAIN.index(end, i)]


def test_no_raw_exception_text_reaches_the_screen():
    leaks = re.findall(r"status\s*=\s*'[^']*\$e'|status\s*=\s*'[^']*\$\{e[^}]*\}'|status\s*=\s*e\.toString\(\)", MAIN)
    assert not leaks, leaks
    assert MAIN.count('status=friendlyError(e)') >= 7


def test_requests_switch_the_banner_on_and_off():
    call = part(' Future<Map<String,dynamic>> call(String path', ' Future<void> restoreNotificationPreference()')
    assert 'catch(e){if(nuqatiIsNetworkFailure(e))markOffline();rethrow;}' in call and 'markOnline();' in call
    assert 'bool nuqatiIsNetworkFailure(Object e)=>e is SocketException||e is http.ClientException||e is HandshakeException;' in MAIN
    offline = part(' void markOffline(){', ' void markOnline(){')
    assert 'Timer.periodic(const Duration(seconds:15)' in offline
    online = part(' void markOnline(){', ' Future<void> checkConnection() async {')
    assert 'syncPendingTripsOnce' in online, 'waiting trips upload as soon as the connection is back'
    assert "if(!online)offlineBanner()," in MAIN
    assert 'No internet connection' in MAIN and 'لا يوجد اتصال بالإنترنت' in MAIN and 'انٹرنیٹ کنکشن نہیں' in MAIN


def test_signing_out_during_a_trip_gets_a_dialog():
    logout = part(' Future<void> logout()async{', ' // ---- Errors the driver can read')
    assert "await showNotice(icon:Icons.directions_car_filled_outlined," in logout
    assert "Trip in progress" in logout and 'رحلة جارية' in logout and 'سفر جاری ہے' in logout


def test_friendly_messages_cover_the_usual_failures():
    friendly = part(' String friendlyError(Object e){', ' Future<void> showNotice(')
    for case in ('nuqatiIsNetworkFailure(e)', 'e is TimeoutException', 'e.statusCode>=500', 'e.statusCode==429', 'return e.detail;'):
        assert case in friendly, case
