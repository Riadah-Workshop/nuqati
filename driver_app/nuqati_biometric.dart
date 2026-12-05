// Face ID / Touch ID on iPhone, fingerprint or face unlock on Android (package local_auth).
//
// Two uses, both chosen by the driver:
//  - App lock: with a saved sign-in ("Remember me"), opening the app (or returning to it after 5 minutes) shows a lock screen
//    until Face ID, the fingerprint or the phone's own passcode succeeds. Trip recording carries on underneath: the recorder
//    is not part of this screen.
//  - Quick sign-in: after the session has ended (signed out from the dashboard, expired), the sign-in screen offers
//    "Sign in with Face ID / fingerprint", which fills the Iqama and password kept in the phone's secure store.
//
// Signing out on purpose forgets the kept password, so the next driver of a shared phone cannot use it with their own face
// or finger. Nothing biometric leaves the phone: the system only answers "yes" or "no".
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:local_auth/local_auth.dart';

class NuqatiBiometric {
  static final LocalAuthentication _auth = LocalAuthentication();
  static const String enabledKey = 'nuqati_bio_enabled';
  static const String askedKey = 'nuqati_bio_asked';
  static const String iqamaKey = 'nuqati_bio_iqama';
  static const String passwordKey = 'nuqati_bio_password';
  /// How long the app may stay in the background before it asks again.
  static const Duration relockAfter = Duration(minutes: 5);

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

/// The lock screen shown over the app while a saved sign-in waits for Face ID / fingerprint.
class NuqatiBiometricLock extends StatelessWidget {
  const NuqatiBiometricLock({super.key, required this.methodName, required this.title, required this.hint,
      required this.unlockLabel, required this.signOutLabel, required this.onUnlock, required this.onSignOut});
  final String methodName;
  final String title;
  final String hint;
  final String unlockLabel;
  final String signOutLabel;
  final VoidCallback onUnlock;
  final VoidCallback onSignOut;

  @override
  Widget build(BuildContext context) {
    final face = methodName == 'Face ID';
    return Container(
      width: double.infinity,
      decoration: const BoxDecoration(gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight,
          colors: [Color(0xFF0B1C30), Color(0xFF13304D), Color(0xFF0B1C30)])),
      child: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Container(
                padding: const EdgeInsets.all(22),
                decoration: BoxDecoration(color: Colors.white.withOpacity(.08), shape: BoxShape.circle),
                child: Icon(face ? Icons.face_retouching_natural : Icons.fingerprint, size: 64, color: const Color(0xFFB5D86C)),
              ),
              const SizedBox(height: 22),
              Text(title, textAlign: TextAlign.center,
                  style: const TextStyle(color: Colors.white, fontSize: 21, fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              Text(hint, textAlign: TextAlign.center, style: const TextStyle(color: Colors.white70, height: 1.35)),
              const SizedBox(height: 26),
              SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(backgroundColor: const Color(0xFFB5D86C), foregroundColor: const Color(0xFF0B1C30),
                      padding: const EdgeInsets.symmetric(vertical: 15), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
                  onPressed: onUnlock,
                  icon: Icon(face ? Icons.face_retouching_natural : Icons.fingerprint),
                  label: Text(unlockLabel, style: const TextStyle(fontWeight: FontWeight.w700)),
                ),
              ),
              const SizedBox(height: 10),
              TextButton(onPressed: onSignOut, child: Text(signOutLabel, style: const TextStyle(color: Colors.white70))),
            ]),
          ),
        ),
      ),
    );
  }
}
