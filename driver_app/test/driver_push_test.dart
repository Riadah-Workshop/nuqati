// Notifications from the server on the iPhone and Android (driver_push.dart): when the phone gives its address to the server and when it must not,
// and the sentence the test button shows for every answer of the server. Run by CI (ci-flutter.yml, job "Driver app analyze"):
// `flutter test test/driver_push_test.dart`.
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/driver_push.dart';

const address = 'ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12cd34ef56ab12';

class Phone {
  Phone(this.address);
  String? address;
  int asked = 0;
  Future<String?> read() async {
    asked++;
    return address;
  }
}

class Server {
  bool accepts = true;
  bool throws = false;
  final sent = <List<String>>[];
  Future<bool> send(String token, String language) async {
    if (throws) throw StateError('no network');
    sent.add([token, language]);
    return accepts;
  }
}

void main() {
  group('NuqatiPushRegistrar', () {
    test('gives the server the address once, however often it is asked', () async {
      final phone = Phone(address);
      final server = Server();
      final registrar = NuqatiPushRegistrar(readToken: phone.read, send: server.send);
      expect(await registrar.ensure('en'), isTrue);
      expect(await registrar.ensure('en'), isTrue);
      expect(await registrar.ensure('en'), isTrue);
      expect(server.sent, [[address, 'en']]);
      expect(registrar.registeredToken, address);
    });

    test('does nothing while the phone has no address yet, and succeeds when it gets one', () async {
      final phone = Phone(null);
      final server = Server();
      final registrar = NuqatiPushRegistrar(readToken: phone.read, send: server.send);
      expect(await registrar.ensure('en'), isFalse);
      phone.address = '  ';
      expect(await registrar.ensure('en'), isFalse);
      expect(server.sent, isEmpty);
      phone.address = address;
      expect(await registrar.ensure('en'), isTrue);
      expect(server.sent, [[address, 'en']]);
    });

    test('an Android address keeps its letter case (Firebase tokens are case-sensitive) and is only trimmed', () async {
      const firebase = 'dXJ0eXBlOjE2MDUw-Example_registration:token-0123456789AbCdEfGh';
      final phone = Phone('  $firebase \n');
      final server = Server();
      final registrar = NuqatiPushRegistrar(readToken: phone.read, send: server.send);
      expect(await registrar.ensure('ar'), isTrue);
      expect(server.sent, [[firebase, 'ar']]);
      expect(registrar.registeredToken, firebase);
    });

    test('gives it again when the address or the language changed', () async {
      final phone = Phone(address);
      final server = Server();
      final registrar = NuqatiPushRegistrar(readToken: phone.read, send: server.send);
      await registrar.ensure('en');
      await registrar.ensure('ar');
      phone.address = 'f' * 64;
      await registrar.ensure('ar');
      expect(server.sent, [[address, 'en'], [address, 'ar'], ['f' * 64, 'ar']]);
    });

    test('gives it again after half a day, and not before', () async {
      var now = DateTime.utc(2026, 12, 1, 9);
      final server = Server();
      final registrar = NuqatiPushRegistrar(readToken: Phone(address).read, send: server.send, clock: () => now);
      await registrar.ensure('en');
      now = now.add(const Duration(hours: 11, minutes: 59));
      await registrar.ensure('en');
      expect(server.sent.length, 1);
      now = now.add(const Duration(minutes: 2));
      await registrar.ensure('en');
      expect(server.sent.length, 2);
    });

    test('force gives it again at once (the test button)', () async {
      final server = Server();
      final registrar = NuqatiPushRegistrar(readToken: Phone(address).read, send: server.send);
      await registrar.ensure('en');
      await registrar.ensure('en', force: true);
      expect(server.sent.length, 2);
    });

    test('a server that does not accept it, or cannot be reached, is tried again at the next call and is never an exception', () async {
      final server = Server()..accepts = false;
      final registrar = NuqatiPushRegistrar(readToken: Phone(address).read, send: server.send);
      expect(await registrar.ensure('en'), isFalse);
      expect(registrar.registeredToken, isNull);
      server.accepts = true;
      server.throws = true;
      expect(await registrar.ensure('en'), isFalse);
      server.throws = false;
      expect(await registrar.ensure('en'), isTrue);
      expect(server.sent.length, 2); // the refused call and the good one; the call that threw never got that far
    });

    test('a phone that cannot answer at all (an old system, no plugin) is not an error', () async {
      final registrar = NuqatiPushRegistrar(readToken: () async => throw StateError('no such method'), send: Server().send);
      expect(await registrar.ensure('en'), isFalse);
    });

    test('after signing out the next driver gets the address registered for them', () async {
      final server = Server();
      final registrar = NuqatiPushRegistrar(readToken: Phone(address).read, send: server.send);
      await registrar.ensure('en');
      registrar.forget();
      expect(registrar.registeredToken, isNull);
      await registrar.ensure('en');
      expect(server.sent.length, 2);
    });

    test('two calls at the same time make one request', () async {
      final server = Server();
      final registrar = NuqatiPushRegistrar(readToken: Phone(address).read, send: server.send);
      await Future.wait([registrar.ensure('en'), registrar.ensure('en'), registrar.ensure('en')]);
      expect(server.sent.length, 1);
    });
  });

  group('nuqatiPushTestMessage', () {
    const languages = ['en', 'ar', 'ur'];
    final answers = <String, Map<String, dynamic>?>{
      'sent': {'state': 'sent', 'devices': 1, 'sent': 1, 'reasons': []},
      'no phone': {'state': 'no_device', 'devices': 0, 'sent': 0, 'reasons': []},
      'not set up': {'state': 'not_configured', 'devices': 1, 'sent': 0, 'reasons': []},
      'set up wrongly': {'state': 'misconfigured', 'devices': 1, 'sent': 0, 'reasons': []},
      'refused': {'state': 'failed', 'devices': 1, 'sent': 0, 'reasons': ['InvalidProviderToken']},
      'no answer': null,
      'unknown state': {'state': 'something new'},
    };

    test('every case has a sentence in every language and the languages differ', () {
      for (final entry in answers.entries) {
        final texts = languages.map((l) => nuqatiPushTestMessage(l, entry.value, allowed: true)).toList();
        for (final text in texts) {
          expect(text.trim(), isNotEmpty, reason: entry.key);
        }
        expect(texts.toSet().length, 3, reason: entry.key);
      }
      final off = languages.map((l) => nuqatiPushTestMessage(l, null, allowed: false)).toSet();
      expect(off.length, 3);
    });

    test('notifications switched off in iOS come before everything else, and say where to turn them on', () {
      for (final entry in answers.entries) {
        expect(nuqatiPushTestMessage('en', entry.value, allowed: false), contains('Settings > Nuqati > Notifications'), reason: entry.key);
      }
    });

    test('a refusal by Apple shows Apple\'s word, and nothing that is not one plain word', () {
      expect(nuqatiPushTestMessage('en', answers['refused'], allowed: true), contains('(InvalidProviderToken)'));
      final odd = {'state': 'failed', 'reasons': ['<b>not a word</b>', 'BadDeviceToken']};
      final text = nuqatiPushTestMessage('en', odd, allowed: true);
      expect(text, contains('(BadDeviceToken)'));
      expect(text, isNot(contains('<b>')));
      expect(nuqatiPushTestMessage('en', {'state': 'failed', 'reasons': []}, allowed: true), isNot(contains('()')));
    });

    test('a server that is not set up says so without blaming the driver, and says messages still arrive in the app', () {
      for (final key in ['not set up', 'set up wrongly']) {
        final text = nuqatiPushTestMessage('en', answers[key], allowed: true);
        expect(text, contains('not set up on the server'));
        expect(text, contains('inside the app'));
      }
    });

    test('on Android the words name Google and Android\'s own settings, and say what to check for a notice that does not come', () {
      for (final entry in answers.entries) {
        final texts = languages.map((l) => nuqatiPushTestMessage(l, entry.value, allowed: true, android: true)).toList();
        for (final text in texts) {
          expect(text.trim(), isNotEmpty, reason: entry.key);
        }
        expect(texts.toSet().length, 3, reason: entry.key);
      }
      expect(nuqatiPushTestMessage('en', answers['sent'], allowed: true, android: true), contains('battery saver'));
      expect(nuqatiPushTestMessage('en', answers['sent'], allowed: true, android: true), isNot(contains('Focus')));
      expect(nuqatiPushTestMessage('en', answers['no phone'], allowed: true, android: true), contains('Google Play services'));
      expect(nuqatiPushTestMessage('en', answers['refused'], allowed: true, android: true), allOf(contains('Google did not accept'), contains('(InvalidProviderToken)'), isNot(contains('Apple'))));
      expect(nuqatiPushTestMessage('en', null, allowed: false, android: true), contains('Settings > Apps > Nuqati > Notifications'));
      expect(nuqatiPushTestMessage('ar', null, allowed: false, android: true), isNot(nuqatiPushTestMessage('ar', null, allowed: false)));
    });

    test('Google\'s reasons keep their underscores, anything else is not shown', () {
      final text = nuqatiPushTestMessage('en', {'state': 'failed', 'reasons': ['SENDER_ID_MISMATCH', '<b>x</b>', 'drop table;', 'UNREGISTERED']}, allowed: true, android: true);
      expect(text, contains('(SENDER_ID_MISMATCH, UNREGISTERED)'));
      expect(text, isNot(contains('<b>')));
      expect(text, isNot(contains('drop table')));
    });

    test('the sentences that do not depend on the phone are the same on both', () {
      for (final key in ['not set up', 'set up wrongly', 'no answer', 'unknown state']) {
        for (final l in languages) {
          expect(nuqatiPushTestMessage(l, answers[key], allowed: true, android: true), nuqatiPushTestMessage(l, answers[key], allowed: true), reason: '$key $l');
        }
      }
    });
  });
}
