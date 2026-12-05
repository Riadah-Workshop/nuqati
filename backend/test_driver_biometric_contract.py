"""Remember me and Face ID / fingerprint in the driver app (driver_app/nuqati_biometric.dart). Source-level checks; CI compiles
both apps with the local_auth plugin."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
BIO = (ROOT / 'driver_app' / 'nuqati_biometric.dart').read_text(encoding='utf-8')
ACTIVITY = (ROOT / 'driver_app' / 'android_camera_activity' / 'MainActivity.kt').read_text(encoding='utf-8')
PUBSPEC = (ROOT / 'driver_app' / 'pubspec.yaml').read_text(encoding='utf-8')
PREPARE = (ROOT / 'ops' / 'ios' / 'prepare_ios_project.py').read_text(encoding='utf-8')


def part(start, end):
    i = MAIN.index(start)
    return MAIN[i:MAIN.index(end, i)]


def test_remember_me_is_on_by_default_and_the_iqama_is_remembered():
    assert ' bool rememberMe=true;' in MAIN
    assert "await _secureStore.write(key:'nuqati_last_iqama',value:signedInIqama);" in MAIN
    assert "if(lastIqama!=null&&iqama.text.isEmpty)iqama.text=lastIqama;" in MAIN


def test_the_plugin_and_both_platforms_are_set_up():
    assert 'local_auth: ^2.3.0' in PUBSPEC
    assert 'class MainActivity: FlutterFragmentActivity()' in ACTIVITY, 'local_auth needs a FragmentActivity on Android'
    assert '"sdkInt" -> result.success(Build.VERSION.SDK_INT)' in ACTIVITY
    assert '"NSFaceIDUsageDescription"' in PREPARE, 'iOS refuses Face ID without the usage text'
    for workflow in ('.github/workflows/ci-flutter.yml', '.github/workflows/build-android.yml',
                     '.github/workflows/build-driver-release.yml', '.github/actions/ios-project/action.yml'):
        assert 'nuqati_biometric.dart' in (ROOT / workflow).read_text(encoding='utf-8'), workflow


def test_the_phone_passcode_is_accepted_and_old_android_is_not_offered_it():
    assert 'biometricOnly: false' in BIO
    assert "invokeMethod<int>('sdkInt')) ?? 0) < 28) return false;" in BIO


def test_the_lock_screen_covers_the_app_but_not_the_recorder():
    restore = part(' Future<void> restoreSavedSession() async {', '   try {\n    final me=await call(\'/api/v1/mobile/me\');')
    assert restore.index('if(biometricEnabled&&mounted)setState(()=>biometricLocked=true);') < restore.index('await enterSavedSession(saved,offline:true);')
    assert 'body:(biometricLocked&&token.isNotEmpty)?NuqatiBiometricLock(' in MAIN
    assert 'bottomNavigationBar:(token.isEmpty||biometricLocked)?null:' in MAIN
    lifecycle = part(' @override void didChangeAppLifecycleState(AppLifecycleState state){', ' @override void dispose()')
    assert 'NuqatiBiometric.relockAfter' in lifecycle and 'unawaited(lockWithBiometric());' in lifecycle
    assert 'static const Duration relockAfter = Duration(minutes: 5);' in BIO


def test_quick_sign_in_after_the_session_ended_and_a_refused_password_is_forgotten():
    assert 'if(biometricSignInReady)...[OutlinedButton.icon(' in MAIN
    quick = part(' Future<void> signInWithBiometric() async {', ' Future<void> setBiometric(bool on) async {')
    assert 'iqama.text=kept.iqama;password.text=kept.password;' in quick and 'await login();' in quick
    assert 'if(token.isEmpty&&lastLoginFailureStatus==401){' in quick and 'NuqatiBiometric.forget(' in quick
    ended = part(' Future<void> handleSessionEnded() async {', ' String? _decodedLogoSource;')
    assert 'NuqatiBiometric.forget' not in ended, 'a session ended by the server keeps quick sign-in'


def test_signing_out_on_purpose_forgets_it_for_the_next_driver_of_a_shared_phone():
    logout = part(' Future<void> logout()async{', ' // ---- Face ID / fingerprint')
    assert 'await NuqatiBiometric.forget(nuqatiSecureStorage);' in logout
    assert "await _secureStore.delete(key:'nuqati_last_iqama');" in logout
    fresh = part('Future<void> nuqatiForgetSignInAfterReinstall() async {', 'Future<Database> openTrackingDatabase()')
    assert 'NuqatiBiometric.passwordKey' in fresh


def test_a_changed_password_is_kept_current():
    assert 'await NuqatiBiometric.updatePassword(nuqatiSecureStorage,changedTo);' in MAIN
