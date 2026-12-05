"""When the server no longer accepts the phone's sign-in (signed out from the dashboard, expired, account reset), the driver app
says so and returns to the sign-in screen; signing out accepts an already-ended session; a fresh install on an iPhone does not
bring back an old sign-in from the Keychain. Source-level checks (CI compiles the app)."""
from pathlib import Path

MAIN = (Path(__file__).resolve().parent.parent / 'driver_app' / 'main.dart').read_text(encoding='utf-8')


def part(start, end):
    i = MAIN.index(start)
    return MAIN[i:MAIN.index(end, i)]


def test_a_401_outside_the_sign_in_routes_ends_the_session_on_the_phone():
    call = part(' Future<Map<String,dynamic>> call(String path', ' Future<void> restoreNotificationPreference()')
    assert "if(r.statusCode==401&&!path.startsWith('/api/v1/auth/'))unawaited(handleSessionEnded());" in call


def test_the_driver_is_told_and_returned_to_the_sign_in_screen():
    handler = part(' Future<void> handleSessionEnded() async {', ' String? _decodedLogoSource;')
    assert 'await clearLocalSession();' in handler and 'showDialog<void>' in handler and 'barrierDismissible:false' in handler
    assert 'You have been signed out' in handler and 'تم تسجيل خروجك' in handler and 'آپ سائن آؤٹ ہو گئے' in handler
    assert 'Trips recorded on this phone are kept' in handler
    assert 'if(sessionEndedHandling||token.isEmpty)return;' in handler, 'shown once, not for every refused request'


def test_clearing_the_session_removes_the_sign_in_but_keeps_recorded_trips():
    clear = part(' Future<void> clearLocalSession() async {', ' bool sessionEndedHandling=false;')
    for key in ('nuqati_driver_access_token', 'nuqati_driver_refresh_token', 'nuqati_offline_profile', 'nuqati_driver_id'):
        assert f"_secureStore.delete(key:'{key}')" in clear
    assert 'local_trips' not in clear and 'gps_queue' not in clear


def test_signing_out_finishes_when_the_server_already_ended_the_session():
    logout = part(' Future<void> logout()async{', ' Future<void> clearLocalSession() async {')
    assert 'on NuqatiApiException catch(e){' in logout and 'if(e.statusCode!=401){' in logout
    assert "LOGOUT_SESSION_ALREADY_ENDED" in logout
    assert logout.rstrip().endswith('await clearLocalSession();\n }') or 'await clearLocalSession();\n }' in logout


def test_a_fresh_install_forgets_a_sign_in_left_in_the_keychain_but_an_update_does_not():
    main = part('Future<void> main() async {', 'final db=await openTrackingDatabase();')
    assert main.index('await nuqatiForgetSignInAfterReinstall();') < len(main)
    forget = part('Future<void> nuqatiForgetSignInAfterReinstall() async {', 'Future<Database> openTrackingDatabase()')
    assert "if(await File(dbPath).exists())return;" in forget, "an update keeps the app's database: nobody is signed out"
    assert "'nuqati_gps_queue_v1.db'" in forget and "'nuqati_driver_refresh_token'" in forget
