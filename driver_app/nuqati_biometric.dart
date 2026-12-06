// Face ID / Touch ID on iPhone, fingerprint or face unlock on Android (package local_auth).
//
// Signing in only (owner's choice, December 2026): while the driver is signed in the app opens by itself, with no lock. On the
// sign-in screen (first sign-in after turning it on, after signing out, after the session ended) "Sign in with Face ID /
// fingerprint" fills the Iqama and password kept in the phone's secure store. It is offered once after a password sign-in and
// switched in Settings; a refused password, turning it off, or a fresh install removes the kept password. Nothing biometric
// leaves the phone: the system only answers "yes" or "no".
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:local_auth/local_auth.dart';

class NuqatiBiometric {
  static final LocalAuthentication _auth = LocalAuthentication();
  static const String enabledKey = 'nuqati_bio_enabled';
  static const String askedKey = 'nuqati_bio_asked';
  static const String iqamaKey = 'nuqati_bio_iqama';
  static const String passwordKey = 'nuqati_bio_password';

  /// The phone can do it: hardware present and at least one face or finger enrolled.
  static Future<bool> available() async {
    try {
      // Android 8 and older need an AppCompat app theme for the fingerprint prompt, which this app does not use: offered on 9+.
      if (Platform.isAndroid && ((await const MethodChannel('nuqati/native_tracking').invokeMethod<int>('sdkInt')) ?? 0) < 28) return false;
      if (!await _auth.isDeviceSupported() || !await _auth.canCheckBiometrics) return false;
      return (await _auth.getAvailableBiometrics()).isNotEmpty;
    } on PlatformException {
      return false;
    } on MissingPluginException {
      return false;
    }
  }

  /// "Face ID", "Touch ID" or "fingerprint / face" in the driver's language.
  static Future<String> name(String Function(String en, String ar, String ur) say) async {
    List<BiometricType> kinds = const [];
    try { kinds = await _auth.getAvailableBiometrics(); } on PlatformException { /* unknown: generic name */ }
    if (Platform.isIOS && kinds.contains(BiometricType.face)) return 'Face ID';
    if (Platform.isIOS && kinds.contains(BiometricType.fingerprint)) return 'Touch ID';
    return say('fingerprint / face', 'البصمة / الوجه', 'فنگر پرنٹ / چہرہ');
  }

  /// Asks the system. The phone's passcode is accepted when the face or finger fails (biometricOnly: false).
  static Future<bool> authenticate(String reason) async {
    try {
      return await _auth.authenticate(
        localizedReason: reason,
        options: const AuthenticationOptions(biometricOnly: false, stickyAuth: true, useErrorDialogs: true),
      );
    } on PlatformException {
      return false;
    }
  }

  static Future<bool> enabled(FlutterSecureStorage store) async => await store.read(key: enabledKey) == '1';
  static Future<bool> asked(FlutterSecureStorage store) async => await store.read(key: askedKey) == '1';
  static Future<bool> hasCredentials(FlutterSecureStorage store) async =>
      await enabled(store) && (await store.read(key: iqamaKey) ?? '').isNotEmpty && (await store.read(key: passwordKey) ?? '').isNotEmpty;

  static Future<void> turnOn(FlutterSecureStorage store, String iqama, String password) async {
    await store.write(key: iqamaKey, value: iqama);
    await store.write(key: passwordKey, value: password);
    await store.write(key: enabledKey, value: '1');
    await store.write(key: askedKey, value: '1');
  }

  static Future<void> updatePassword(FlutterSecureStorage store, String password) async {
    if (await enabled(store)) await store.write(key: passwordKey, value: password);
  }

  static Future<({String iqama, String password})?> credentials(FlutterSecureStorage store) async {
    final iqama = await store.read(key: iqamaKey) ?? '';
    final password = await store.read(key: passwordKey) ?? '';
    if (iqama.isEmpty || password.isEmpty) return null;
    return (iqama: iqama, password: password);
  }

  /// Signing out on purpose, or a refused kept password: forget it (the offer comes back after the next sign-in).
  static Future<void> forget(FlutterSecureStorage store) async {
    for (final key in const [enabledKey, askedKey, iqamaKey, passwordKey]) {
      await store.delete(key: key);
    }
  }
}
