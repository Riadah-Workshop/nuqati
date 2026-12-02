// Starts the real driver app on an iOS simulator (CI: .github/workflows/ci-ios.yml) and checks what a successful compile cannot:
// that plugins are registered, that the native CoreLocation recorder answers on its channel, that the permission_handler macros are
// compiled in and that the app reaches its sign-in screen. Nothing here needs a network, a location or an account.
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:nuqati_driver/main.dart' as app;
import 'package:permission_handler/permission_handler.dart' as ph;

// A hang (for example a system dialog nobody answers) must fail the test with a message, not hold the CI job for its whole time limit.
const limit = Timeout(Duration(minutes: 3));

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('plugins are registered (the app delegate registers them under UIScene)', (tester) async {
    const secure = FlutterSecureStorage();
    await secure.write(key: 'nuqati_ios_smoke', value: 'ok');
    expect(await secure.read(key: 'nuqati_ios_smoke'), 'ok');
    await secure.delete(key: 'nuqati_ios_smoke');
  }, timeout: limit);

  testWidgets('what an earlier build kept in the keychain is moved to "after first unlock" and reads back (background work while the phone is locked)', (tester) async {
    // The old setting is readable only while the phone is unlocked, so the upload service could not read its token with the screen locked.
    // The simulator cannot lock itself; this checks what it can: an entry saved the old way is carried over unchanged, an entry saved the new
    // way reads back, and the move runs only once.
    const legacy = FlutterSecureStorage();
    const probe = 'nuqati_ios_move_probe';
    await legacy.write(key: probe, value: 'token-123');
    await app.nuqatiSecureStorage.delete(key: app.nuqatiKeychainMovedFlag);
    await app.nuqatiMoveKeychainToFirstUnlock();
    expect(await app.nuqatiSecureStorage.read(key: probe), 'token-123');
    expect(await app.nuqatiSecureStorage.read(key: app.nuqatiKeychainMovedFlag), '1');
    await app.nuqatiSecureStorage.write(key: '${probe}_new', value: 'v2');
    expect(await app.nuqatiSecureStorage.read(key: '${probe}_new'), 'v2');
    // a second run finds the flag and changes nothing
    await app.nuqatiMoveKeychainToFirstUnlock();
    expect(await app.nuqatiSecureStorage.read(key: probe), 'token-123');
    for (final key in [probe, '${probe}_new']) {
      await app.nuqatiSecureStorage.delete(key: key);
      await legacy.delete(key: key);
    }
  }, timeout: limit);

  testWidgets('permission_handler has the location permission compiled in (Podfile macros)', (tester) async {
    // Without PERMISSION_LOCATION=1 the plugin answers every request with "denied" and a "not applicable" service status.
    expect(await ph.Permission.locationAlways.serviceStatus, isNot(ph.ServiceStatus.notApplicable));
  }, timeout: limit);

  testWidgets('the native CoreLocation recorder answers on the nuqati/native_tracking channel', (tester) async {
    const channel = MethodChannel('nuqati/native_tracking');
    expect(await channel.invokeMethod<bool>('isPowerSaveMode'), isA<bool>());
    final status = await channel.invokeMapMethod<String, dynamic>('status');
    expect(status, isNotNull);
    expect(status!.containsKey('gps_state'), isTrue);
    final records = await channel.invokeMapMethod<String, dynamic>('getRecords', {'after_fix_id': 0, 'after_event_id': 0});
    expect(records, isNotNull);
    expect(records!['trips'], isA<List>());
    expect(records['fixes'], isA<List>());
    expect(records['events'], isA<List>());
  }, timeout: limit);

  testWidgets('the app starts and shows the sign-in screen', (tester) async {
    app.main();
    // Start-up does asynchronous work (database, services); wait for the screen without waiting for the app's timers to go idle.
    for (var i = 0; i < 40 && find.text('Iqama / Saudi ID number').evaluate().isEmpty; i++) {
      await tester.pump(const Duration(milliseconds: 500));
    }
    expect(find.text('Iqama / Saudi ID number'), findsOneWidget);
  }, timeout: limit);
}
