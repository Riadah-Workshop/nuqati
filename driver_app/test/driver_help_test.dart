// The iPhone home screen helpers (nuqati_driver_help.dart): the pull-down shortcuts, the page width, the Low Power Mode banner and prompt, and
// the position sent with a workshop request. Run by CI (ci-flutter.yml, job "Driver app analyze"): `flutter test test/driver_help_test.dart`.
//
// The test font in flutter_test (Ahem) draws every character as a full-size square, which is wider than any real font, so passing here is a
// conservative result for layout.
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';
import 'package:nuqati_driver/nuqati_driver_help.dart';

const navy = Color(0xff0b1c30);

/// Logical screen sizes of the iPhones a driver may have, from the smallest (and the "Zoomed" display of larger ones) to the largest,
/// each in portrait and the wider ones sideways.
const iphones = <String, Size>{
  'iPhone SE 1st gen / Display Zoom portrait': Size(320, 568),
  'iPhone SE 2nd, 3rd gen / 8 portrait': Size(375, 667),
  'iPhone 12 mini, 13 mini portrait': Size(375, 812),
  'iPhone 12, 13, 14 portrait': Size(390, 844),
  'iPhone 14 Pro, 15, 16 portrait': Size(393, 852),
  'iPhone 16 Pro portrait': Size(402, 874),
  'iPhone Plus / Pro Max (older) portrait': Size(428, 926),
  'iPhone 15 Plus, 15 Pro Max portrait': Size(430, 932),
  'iPhone 16 Pro Max portrait': Size(440, 956),
  'iPhone SE landscape': Size(667, 375),
  'iPhone 14 landscape': Size(844, 390),
  'iPhone 15 Pro Max landscape': Size(932, 430),
  'iPhone 16 Pro Max landscape': Size(956, 440),
};

// System font scales a driver can choose; the app clamps them to 0.85 .. 1.35 (so 2.0 must look like 1.35).
const fontScales = <double>[0.85, 1.0, 1.35, 2.0];
const languages = <String>['en', 'ar', 'ur'];

Future<void> pumpPhone(
  WidgetTester tester, {
  required Size size,
  required double fontScale,
  required String language,
  required Widget Function() content,
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    MaterialApp(
      debugShowCheckedModeBanner: false,
      builder: (context, app) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(fontScale)),
        child: Builder(builder: (inner) => nuqatiClampTextScale(inner, app)),
      ),
      home: Scaffold(
        backgroundColor: navy,
        // As in main.dart: safe area on the sides, and a page column that is never wider than 600.
        body: SafeArea(
          top: false,
          child: LayoutBuilder(
            builder: (context, box) {
              final side = nuqatiPageSidePadding(box.maxWidth);
              return ListView(padding: EdgeInsets.fromLTRB(side, 18, side, 18), children: [content()]);
            },
          ),
        ),
      ),
    ),
  );
  await tester.pump();
}

void expectNoException(WidgetTester tester, String where) {
  final exception = tester.takeException();
  expect(exception, isNull, reason: '$where raised: $exception');
}

/// Like the home screen's action(): a full-width button, at least 50 high.
Widget actionButton(String label, {VoidCallback? onPressed}) => ConstrainedBox(
      constraints: const BoxConstraints(minWidth: double.infinity, minHeight: 50),
      child: ElevatedButton(onPressed: onPressed ?? () {}, child: Text(label, style: const TextStyle(fontWeight: FontWeight.bold))),
    );

Widget panelWith({required bool open, required String language, int unread = 0, VoidCallback? onToggle}) => NuqatiShortcutsPanel(
      open: open,
      language: language,
      unread: unread,
      onToggle: onToggle ?? () {},
      children: [
        actionButton(unread > 0 ? 'Messages ($unread new)' : 'Messages'),
        actionButton('My awards'),
        actionButton('My Vehicle · Receive / Return and a long second line for a large font'),
      ],
    );

// A list with the shortcuts panel on top, wired to the pull-down logic like the home screen.
class Harness extends StatefulWidget {
  const Harness({super.key, required this.physics, this.enabled = true, this.unread = 0, this.controller});

  final ScrollPhysics physics;
  final bool enabled;
  final int unread;
  final ScrollController? controller;

  @override
  State<Harness> createState() => HarnessState();
}

class HarnessState extends State<Harness> {
  bool open = false;
  int changes = 0;
  final reveal = NuqatiPullReveal();

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      home: Scaffold(
        body: NuqatiPullRevealHost(
          reveal: reveal,
          open: open,
          enabled: widget.enabled,
          onChanged: (value) => setState(() {
            changes++;
            open = value;
          }),
          child: ListView(
            controller: widget.controller,
            physics: widget.physics,
            children: [
              NuqatiShortcutsPanel(
                open: open,
                language: 'en',
                unread: widget.unread,
                onToggle: () => setState(() => open = !open),
                children: const [Text('shortcut-one'), Text('shortcut-two')],
              ),
              for (var i = 0; i < 40; i++) SizedBox(height: 80, child: Text('row $i')),
            ],
          ),
        ),
      ),
    );
  }
}

const bouncing = BouncingScrollPhysics(parent: AlwaysScrollableScrollPhysics()); // iPhone
const clamping = ClampingScrollPhysics(parent: AlwaysScrollableScrollPhysics()); // Android

void main() {
  group('page width', () {
    test('18 on a phone held upright, a centred column of at most 600 when the screen is wider', () {
      expect(nuqatiPageSidePadding(320), 18);
      expect(nuqatiPageSidePadding(430), 18);
      expect(nuqatiPageSidePadding(600), 18);
      expect(nuqatiPageSidePadding(636), 18);
      expect(nuqatiPageSidePadding(844), 122);
      expect(nuqatiPageSidePadding(956), 178);
      expect(nuqatiPageSidePadding(1024), 212);
      expect(844 - 2 * nuqatiPageSidePadding(844), 600);
    });
  });

  group('pull down to show, swipe up to hide', () {
    for (final entry in {'iPhone (bouncing list)': bouncing, 'Android (clamping list)': clamping}.entries) {
      testWidgets('${entry.key}: hidden at first, a finger pull down opens it, a swipe up closes it', (tester) async {
        await tester.pumpWidget(Harness(physics: entry.value));
        expect(find.text('shortcut-one'), findsNothing, reason: 'hidden when the screen opens');

        await tester.drag(find.byType(ListView), const Offset(0, 300));
        await tester.pumpAndSettle();
        expect(find.text('shortcut-one'), findsOneWidget, reason: 'a pull down from the top opens it');
        expect(find.text('shortcut-two'), findsOneWidget);

        await tester.drag(find.byType(ListView), const Offset(0, -200));
        await tester.pumpAndSettle();
        expect(find.text('shortcut-one'), findsNothing, reason: 'a swipe up closes it');
      });

      testWidgets('${entry.key}: a small touch or a short pull does not open it', (tester) async {
        await tester.pumpWidget(Harness(physics: entry.value));
        await tester.drag(find.byType(ListView), const Offset(0, 40));
        await tester.pumpAndSettle();
        expect(find.text('shortcut-one'), findsNothing);
        await tester.drag(find.byType(ListView), const Offset(0, -100));
        await tester.pumpAndSettle();
        expect(find.text('shortcut-one'), findsNothing);
      });

      testWidgets('${entry.key}: a quick scroll back to the top (a fling) does not open it by accident', (tester) async {
        final controller = ScrollController();
        addTearDown(controller.dispose);
        await tester.pumpWidget(Harness(physics: entry.value, controller: controller));
        controller.jumpTo(1500);
        await tester.pump();
        await tester.fling(find.byType(ListView), const Offset(0, 300), 4000);
        await tester.pumpAndSettle();
        expect(controller.offset, lessThan(1500), reason: 'the list did scroll up');
        expect(find.text('shortcut-one'), findsNothing);
      });

      testWidgets('${entry.key}: when it is switched off nothing opens', (tester) async {
        await tester.pumpWidget(Harness(physics: entry.value, enabled: false));
        await tester.drag(find.byType(ListView), const Offset(0, 300));
        await tester.pumpAndSettle();
        expect(find.text('shortcut-one'), findsNothing);
      });
    }

    testWidgets('the handle opens and closes it with a tap, for a driver who prefers a tap', (tester) async {
      await tester.pumpWidget(const Harness(physics: bouncing));
      await tester.tap(find.byKey(const ValueKey('nuqati-shortcuts-handle')));
      await tester.pumpAndSettle();
      expect(find.text('shortcut-one'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('nuqati-shortcuts-handle')));
      await tester.pumpAndSettle();
      expect(find.text('shortcut-one'), findsNothing);
    });

    testWidgets('the handle shows the number of unread messages, so a new message is never hidden completely', (tester) async {
      await tester.pumpWidget(const Harness(physics: bouncing, unread: 3));
      expect(find.byKey(const ValueKey('nuqati-shortcuts-unread')), findsOneWidget);
      expect(find.text('3'), findsOneWidget);
      await tester.pumpWidget(const Harness(physics: bouncing, unread: 120));
      await tester.pump();
      expect(find.text('99+'), findsOneWidget);
      await tester.pumpWidget(const Harness(physics: bouncing, unread: 0));
      await tester.pump();
      expect(find.byKey(const ValueKey('nuqati-shortcuts-unread')), findsNothing);
    });

    testWidgets('the words follow the language', (tester) async {
      // The bar shows only the three words (little text on the home screen); the hint is for a screen reader.
      for (final entry in {
        'en': ['Messages · My vehicle · My awards', 'Pull down to show'],
        'ar': ['الرسائل · مركبتي · جوائزي', 'اسحب للأسفل للإظهار'],
        'ur': ['پیغامات · میری گاڑی · میرے اعزازات', 'دکھانے کے لیے نیچے کھینچیں'],
      }.entries) {
        await tester.pumpWidget(MaterialApp(home: Scaffold(body: panelWith(open: false, language: entry.key))));
        expect(find.text(entry.value[0]), findsOneWidget, reason: '${entry.key}: ${entry.value[0]}');
        expect(find.text(entry.value[1]), findsNothing, reason: '${entry.key}: the hint is not written on the screen');
        expect(
          find.byWidgetPredicate((w) => w is Semantics && (w.properties.label ?? '').contains(entry.value[1])),
          findsOneWidget,
          reason: '${entry.key}: the hint is in the screen reader label',
        );
      }
    });
  });

  group('Low Power Mode', () {
    test('every text exists in English, Arabic and Urdu and says how to turn the mode off', () {
      final seen = <String>{};
      for (final language in languages) {
        final words = nuqatiPowerSaveWords(language);
        for (final text in [words.title, words.message, words.tip, words.openSettings, words.check, words.later]) {
          expect(text.trim(), isNotEmpty, reason: language);
        }
        expect(seen.add(words.message), isTrue, reason: '$language must not repeat another language');
      }
      expect(nuqatiPowerSaveWords('en').title, 'Low Power Mode is on');
      expect(nuqatiPowerSaveWords('en').message, contains('Settings > Battery > Low Power Mode'));
      expect(nuqatiPowerSaveWords('en').tip, contains('Shortcuts'));
      expect(nuqatiPowerSaveWords('xx').title, nuqatiPowerSaveWords('en').title, reason: 'an unknown language is English');
    });

    testWidgets('the banner shows the words, cannot be dismissed, and its two buttons work', (tester) async {
      var opened = 0, checked = 0;
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: NuqatiPowerSaveBanner(language: 'en', onOpenSettings: () => opened++, onCheck: () => checked++)),
      ));
      expect(find.text('Low Power Mode is on'), findsOneWidget);
      expect(find.byType(Dismissible), findsNothing);
      await tester.tap(find.byKey(const ValueKey('nuqati-power-save-open-settings')));
      await tester.tap(find.byKey(const ValueKey('nuqati-power-save-check')));
      expect(opened, 1);
      expect(checked, 1);
    });

    testWidgets('the banner is a small strip: one short line, not the whole explanation', (tester) async {
      tester.view.physicalSize = const Size(400, 800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);
      for (final android in [false, true]) {
        await tester.pumpWidget(MaterialApp(
          // in a scrolling page, as in the app: the strip is as high as its content
          home: Scaffold(body: SingleChildScrollView(child: NuqatiPowerSaveBanner(language: 'en', android: android, onOpenSettings: () {}, onCheck: () {}))),
        ));
        final words = nuqatiPowerSaveWords('en', android: android);
        expect(find.text(words.short), findsOneWidget);
        expect(find.text(words.message), findsNothing, reason: 'the long explanation is in the dialog only');
        expect(tester.getSize(find.byKey(const ValueKey('nuqati-power-save-banner'))).height, lessThan(140),
            reason: 'a small strip (128 in the test font, whose wide letters put the two buttons on two rows; less on a phone)');
      }
      for (final language in ['en', 'ar', 'ur']) {
        expect(nuqatiPowerSaveWords(language).short.length, lessThan(60), reason: language);
      }
    });

    test('phone use: a call is a call; phone text is unlocked and not a map (Android) or unlocked and handled (iPhone)', () {
      expect(nuqatiPhoneCall({'call': true}), isTrue);
      expect(nuqatiPhoneCall({'call': false}), isFalse);
      // Android
      expect(nuqatiPhoneText({'unlocked': true, 'usage_access': true, 'app': 'other'}, ios: false), isTrue);
      for (final app in ['maps', 'nuqati', 'home', 'call', 'system', 'unknown']) {
        expect(nuqatiPhoneText({'unlocked': true, 'usage_access': true, 'app': app}, ios: false), isFalse, reason: app);
      }
      expect(nuqatiPhoneText({'unlocked': false, 'usage_access': true, 'app': 'other'}, ios: false), isFalse, reason: 'a locked screen is not in use');
      expect(nuqatiPhoneText({'unlocked': true, 'usage_access': false, 'app': 'other'}, ios: false), isFalse, reason: 'without Usage access nothing is known');
      // iPhone
      expect(nuqatiPhoneText({'unlocked': true, 'handled': true}, ios: true), isTrue);
      expect(nuqatiPhoneText({'unlocked': true, 'handled': false}, ios: true), isFalse, reason: 'a phone in a holder showing a map');
      expect(nuqatiPhoneText({'unlocked': false, 'handled': true}, ios: true), isFalse, reason: 'a locked phone moved in a pocket');
    });

    test('phone use: it must last five seconds, counts once in five minutes, and a call and phone text are two events', () {
      final watch = NuqatiPhoneUseWatch();
      final start = DateTime(2026, 12, 8, 10, 0, 0);
      DateTime at(int seconds) => start.add(Duration(seconds: seconds));
      expect(watch.observe(call: false, text: true, now: at(0)), isEmpty);
      expect(watch.observe(call: false, text: true, now: at(4)), isEmpty, reason: 'a glance of four seconds is not counted');
      expect(watch.observe(call: false, text: true, now: at(5)), [nuqatiPhoneTextEvent]);
      expect(watch.observe(call: false, text: true, now: at(60)), isEmpty, reason: 'the same use is one event');
      expect(watch.observe(call: false, text: false, now: at(62)), isEmpty);
      expect(watch.observe(call: false, text: true, now: at(70)), isEmpty);
      expect(watch.observe(call: false, text: true, now: at(80)), isEmpty, reason: 'again within five minutes: not counted twice');
      expect(watch.observe(call: false, text: false, now: at(90)), isEmpty);
      expect(watch.observe(call: false, text: true, now: at(400)), isEmpty);
      expect(watch.observe(call: false, text: true, now: at(406)), [nuqatiPhoneTextEvent], reason: 'after five minutes it counts again');
      // a call is its own event, and while it lasts the phone in the hand is not also "phone text"
      final other = NuqatiPhoneUseWatch();
      expect(other.observe(call: true, text: true, now: at(0)), isEmpty);
      expect(other.observe(call: true, text: true, now: at(6)), [nuqatiPhoneCallEvent]);
      expect(other.observe(call: false, text: true, now: at(10)), isEmpty);
      expect(other.observe(call: false, text: true, now: at(16)), [nuqatiPhoneTextEvent], reason: 'typing after the call is the second event');
      // dropping under the speed starts the five seconds again
      final third = NuqatiPhoneUseWatch();
      third.observe(call: false, text: true, now: at(0));
      third.reset();
      expect(third.observe(call: false, text: true, now: at(5)), isEmpty);
      expect(third.observe(call: false, text: true, now: at(10)), [nuqatiPhoneTextEvent]);
    });

    test('score widget: what the app hands to the iPhone widget', () {
      final now = DateTime.utc(2026, 12, 10, 6, 0);
      final data = nuqatiScoreWidgetData({'period': 'weekly', 'days': 7, 'score': 91.5, 'rag': 'green', 'score_direction': 'higher_is_better', 'trips': 18, 'distance_km': 640.4,
        'last_trip': {'trip_id': 7, 'score': 96, 'rag': 'green'}}, 'ar', now);
      expect(data, {'score': 91.5, 'period': 'weekly', 'rag': 'green', 'higherIsBetter': true, 'trips': 18, 'distanceKm': 640.4, 'lastTrip': 96.0, 'language': 'ar', 'updatedAt': now.millisecondsSinceEpoch / 1000});
      // the names the Swift side decodes, and nothing that names a person, a vehicle or a place
      expect(data.keys.toSet(), {'score', 'period', 'rag', 'higherIsBetter', 'trips', 'distanceKm', 'lastTrip', 'language', 'updatedAt'});
      // a month with too little driving, no trips, an unknown colour and an unknown language
      final empty = nuqatiScoreWidgetData({'score': null, 'rag': 'purple', 'trips': 0, 'distance_km': 0, 'last_trip': null}, 'fr', now);
      expect(empty['score'], isNull);
      expect(empty['rag'], isNull);
      expect(empty['lastTrip'], isNull);
      expect(empty['trips'], 0);
      expect(empty['language'], 'en');
      // the other scoring model: lower is better
      expect(nuqatiScoreWidgetData({'score': 12, 'rag': 'amber', 'score_direction': 'lower_is_better'}, 'en', now)['higherIsBetter'], isFalse);
      // the company's choice: this month instead of the last 7 days; anything else is the last 7 days
      expect(nuqatiScoreWidgetData({'period': 'monthly', 'score': 80}, 'en', now)['period'], 'monthly');
      expect(nuqatiScoreWidgetData({'period': 'yearly', 'score': 80}, 'en', now)['period'], 'weekly');
      // a reply that is not a map never throws
      expect(nuqatiScoreWidgetData(null, 'en', now)['score'], isNull);
      expect(nuqatiScoreWidgetData('x', 'en', now)['trips'], isNull);
    });

    test('score widget: yesterday from 5 AM to 5 AM, the 7 bars, and the pass for the 5 AM refresh', () {
      final now = DateTime.utc(2026, 12, 15, 6, 0);
      final summary = {'period': 'weekly', 'score': 0, 'rag': 'red', 'score_direction': 'higher_is_better', 'trips': 26, 'distance_km': 111.0,
        'minimum_distance_km': 20,
        'yesterday': {'date': '2026-12-14', 'score': 84, 'rag': 'amber', 'trips': 5, 'distance_km': 62.4, 'reason': null},
        'daily': [for (var i = 0; i < 6; i++) {'score': null, 'rag': null, 'trips': 0}, {'score': 84, 'rag': 'amber'}],
        'next_refresh_at': '2026-12-16T02:00:00+00:00'};
      final data = nuqatiScoreWidgetData(summary, 'en', now, pass: 'abc.def', api: 'https://nuqati.al-riadah.sa');
      expect(data['score'], 84.0);
      expect(data['period'], 'daily');
      expect(data['trips'], 5);
      expect(data['distanceKm'], 62.4);
      expect(data['day'], '2026-12-14');
      expect((data['bars'] as List).length, 7);
      expect((data['bars'] as List).last, {'s': 84.0, 'r': 'amber'});
      expect(data['nextRefresh'], DateTime.utc(2026, 12, 16, 2).millisecondsSinceEpoch / 1000);
      expect(data['pass'], 'abc.def');
      expect(data['minKm'], 20.0);
      // too little driving yesterday: no number, the reason is passed on
      final short = nuqatiScoreWidgetData({...summary, 'yesterday': {'date': '2026-12-14', 'score': null, 'trips': 2, 'distance_km': 8.0, 'reason': 'insufficient_distance'}}, 'ar', now);
      expect(short['score'], isNull);
      expect(short['dayReason'], 'insufficient_distance');
      expect(short.containsKey('pass'), isFalse, reason: 'no pass given: the widget waits for the app');
      // never a pass for an address that is not https
      expect(nuqatiScoreWidgetData(summary, 'en', now, pass: 'abc', api: 'http://x').containsKey('pass'), isFalse);
    });

    test('company features: everything is on until the server says a real false', () {
      expect(nuqatiFeatureKeys.length, 10);
      for (final nothing in [null, 'x', 5, <String, dynamic>{}, <dynamic>[]]) {
        expect(nuqatiFeaturesOff(nuqatiAppFeatures(nothing)), isEmpty, reason: '$nothing');
      }
      final some = nuqatiAppFeatures({'vehicle_cleaning': false, 'passenger_mode': false, 'messages': 0, 'awards': 'false', 'documents': null, 'a_new_feature': false});
      expect(nuqatiFeaturesOff(some), ['passenger_mode', 'vehicle_cleaning']);
      expect(some.containsKey('a_new_feature'), isFalse);
      expect(some.length, 10);
      // what is kept on the phone (JSON) reads back the same
      expect(nuqatiSameFeatures(nuqatiAppFeatures(Map<String, dynamic>.from(some)), some), isTrue);
      expect(nuqatiSameFeatures(some, nuqatiAppFeatures(null)), isFalse);
      // the shortcuts panel is drawn while any of its four is on
      const four = ['messages', 'awards', 'vehicle_handover', 'maintenance'];
      expect(nuqatiAnyFeatureOn(some, four), isTrue);
      expect(nuqatiAnyFeatureOn(nuqatiAppFeatures({for (final key in four) key: false}), four), isFalse);
    });

    test('cleaning photos with no internet: the day is the day in Riyadh, and what is kept after a failed send', () {
      // 22:30 UTC is 01:30 the next day in Riyadh
      expect(nuqatiRiyadhDay(DateTime.utc(2026, 12, 8, 22, 30)), '2026-12-09');
      expect(nuqatiRiyadhDay(DateTime.utc(2026, 12, 8, 20, 59)), '2026-12-08');
      expect(nuqatiCleaningIsToday(DateTime.utc(2026, 12, 8, 21, 5), DateTime.utc(2026, 12, 9, 15, 0)), isTrue);
      expect(nuqatiCleaningIsToday(DateTime.utc(2026, 12, 8, 20, 55), DateTime.utc(2026, 12, 9, 15, 0)), isFalse);
      expect(nuqatiCleaningKeepFor, const Duration(hours: 72));
      // no internet, a busy or broken server, a session to renew: the photo waits
      expect(nuqatiCleaningKeepAfterFailure(network: true), isTrue);
      expect(nuqatiCleaningKeepAfterFailure(network: false), isTrue, reason: 'an unknown failure never throws a photo away');
      for (final status in [401, 408, 429, 500, 502, 503]) {
        expect(nuqatiCleaningKeepAfterFailure(network: false, status: status), isTrue, reason: '$status');
      }
      // the server understood and refused: sending again changes nothing
      for (final status in [403, 409, 413, 422]) {
        expect(nuqatiCleaningKeepAfterFailure(network: false, status: status), isFalse, reason: '$status');
      }
    });

    test('phone use: the two events have different words, in three languages', () {
      for (final language in ['en', 'ar', 'ur']) {
        final call = nuqatiPhoneUseWarning(language, nuqatiPhoneCallEvent), text = nuqatiPhoneUseWarning(language, nuqatiPhoneTextEvent);
        expect(call.length, 2);
        expect(call[0], isNot(text[0]), reason: language);
        expect(call[1], isNot(text[1]), reason: language);
      }
      expect(nuqatiPhoneUseWarning('en', nuqatiPhoneCallEvent)[0], 'Phone call while driving');
      expect(nuqatiPhoneUseWarning('en', nuqatiPhoneTextEvent)[1], contains('do not type or use apps'));
      expect(nuqatiPhoneCallEvent, 'phone_call_driving');
      expect(nuqatiPhoneTextEvent, 'phone_text_driving');
    });

    testWidgets('the Usage access strip says why, opens Settings and can wait', (tester) async {
      var opened = 0, later = 0;
      tester.view.physicalSize = const Size(320, 800);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);
      for (final language in ['en', 'ar', 'ur']) {
        await tester.pumpWidget(MaterialApp(
          home: Scaffold(body: SingleChildScrollView(child: NuqatiUsageAccessStrip(language: language, onOpenSettings: () => opened++, onLater: () => later++))),
        ));
        expect(tester.takeException(), isNull, reason: language);
        final rect = tester.getRect(find.byKey(const ValueKey('nuqati-usage-access-strip')));
        expect(rect.right, lessThanOrEqualTo(320), reason: language);
      }
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: SingleChildScrollView(child: NuqatiUsageAccessStrip(language: 'en', onOpenSettings: () => opened++, onLater: () => later++))),
      ));
      expect(find.textContaining('never what is in it'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('nuqati-usage-access-open')));
      await tester.tap(find.byKey(const ValueKey('nuqati-usage-access-later')));
      expect(opened, 1);
      expect(later, 1);
    });

    testWidgets('the banner reads right to left in Arabic and Urdu', (tester) async {
      for (final entry in {'en': TextDirection.ltr, 'ar': TextDirection.rtl, 'ur': TextDirection.rtl}.entries) {
        await tester.pumpWidget(MaterialApp(
          home: Scaffold(body: NuqatiPowerSaveBanner(language: entry.key, onOpenSettings: () {}, onCheck: () {})),
        ));
        final context = tester.element(find.byKey(const ValueKey('nuqati-power-save-banner')));
        expect(Directionality.of(context), entry.value, reason: entry.key);
      }
    });

    Widget promptApp(void Function() onOpen, {String language = 'en'}) => MaterialApp(
          home: Builder(
            builder: (context) => Scaffold(
              body: Center(
                child: ElevatedButton(
                  onPressed: () => showNuqatiPowerSavePrompt(context, language: language, onOpenSettings: onOpen),
                  child: const Text('go'),
                ),
              ),
            ),
          ),
        );

    testWidgets('the prompt cannot be closed by touching outside it; "Open Settings" opens the settings and closes it', (tester) async {
      var opened = 0;
      await tester.pumpWidget(promptApp(() => opened++));
      await tester.tap(find.text('go'));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('nuqati-power-save-dialog')), findsOneWidget);
      expect(find.textContaining('Shortcuts'), findsOneWidget, reason: 'the tip about the automation is in the prompt');

      await tester.tapAt(const Offset(4, 4));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('nuqati-power-save-dialog')), findsOneWidget, reason: 'a touch outside does not close it');

      await tester.tap(find.text('Open Settings'));
      await tester.pumpAndSettle();
      expect(opened, 1);
      expect(find.byKey(const ValueKey('nuqati-power-save-dialog')), findsNothing);
    });

    testWidgets('"Later" closes the prompt and opens nothing', (tester) async {
      var opened = 0;
      await tester.pumpWidget(promptApp(() => opened++, language: 'ar'));
      await tester.tap(find.text('go'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('لاحقاً'));
      await tester.pumpAndSettle();
      expect(opened, 0);
      expect(find.byKey(const ValueKey('nuqati-power-save-dialog')), findsNothing);
    });
  });

  group('the position sent with a workshop request', () {
    final now = DateTime(2026, 12, 1, 12, 0);
    NuqatiPlace place(double lat, {DateTime? at}) => NuqatiPlace(lat, 46.7, 12, at);

    test('a fresh fix is used, and the last known position is not even asked for', () async {
      var asked = 0;
      final found = await nuqatiAssistancePlace(
        fresh: (wait) async => place(24.7, at: now),
        lastKnown: () async {
          asked++;
          return place(1);
        },
        now: () => now,
      );
      expect(found?.latitude, 24.7);
      expect(asked, 0);
    });

    test('the fix is waited for at most the given time (10 seconds by default)', () async {
      Duration? given;
      await nuqatiAssistancePlace(fresh: (wait) async { given = wait; return null; }, lastKnown: () async => null, now: () => now);
      expect(given, const Duration(seconds: 10));
    });

    test('no fresh fix: the last known position is used when it is under 10 minutes old', () async {
      final found = await nuqatiAssistancePlace(
        fresh: (wait) async => null,
        lastKnown: () async => place(24.6, at: now.subtract(const Duration(minutes: 9))),
        now: () => now,
      );
      expect(found?.latitude, 24.6);
    });

    test('a last known position that is too old is not sent (a wrong place is worse than none)', () async {
      final found = await nuqatiAssistancePlace(
        fresh: (wait) async => null,
        lastKnown: () async => place(24.6, at: now.subtract(const Duration(minutes: 11))),
        now: () => now,
      );
      expect(found, isNull);
    });

    test('a last known position without a time, or from the future, is not trusted', () async {
      expect(await nuqatiAssistancePlace(fresh: (wait) async => null, lastKnown: () async => place(1), now: () => now), isNull);
      expect(
        await nuqatiAssistancePlace(fresh: (wait) async => null, lastKnown: () async => place(1, at: now.add(const Duration(hours: 3))), now: () => now),
        isNull,
      );
    });

    test('whatever goes wrong, it never throws and the request goes without a position', () async {
      expect(
        await nuqatiAssistancePlace(fresh: (wait) async => throw Exception('no permission'), lastKnown: () async => throw Exception('off'), now: () => now),
        isNull,
      );
      final recovered = await nuqatiAssistancePlace(
        fresh: (wait) async => throw Exception('timeout'),
        lastKnown: () async => place(24.5, at: now),
        now: () => now,
      );
      expect(recovered?.latitude, 24.5, reason: 'a failed fix falls back to the last known position');
    });
  });

  group('every iPhone screen', () {
    for (final entry in iphones.entries) {
      final size = entry.value;
      for (final scale in fontScales) {
        for (final language in languages) {
          for (final open in [false, true]) {
            testWidgets('shortcuts ${open ? 'open' : 'hidden'}: ${entry.key} ${size.width.toInt()}x${size.height.toInt()}, font ${scale}x, $language', (tester) async {
              await pumpPhone(tester, size: size, fontScale: scale, language: language, content: () => panelWith(open: open, language: language, unread: 12));
              expectNoException(tester, 'the shortcuts on ${entry.key}');
              final rect = tester.getRect(find.byType(NuqatiShortcutsPanel));
              expect(rect.left, greaterThanOrEqualTo(0));
              expect(rect.right, lessThanOrEqualTo(size.width));
              expect(rect.width, lessThanOrEqualTo(math.max(600.0, size.width - 36) + 0.01), reason: 'one readable column, not the whole width');
              if (open) {
                expect(find.byType(ElevatedButton), findsNWidgets(3));
                for (final button in find.byType(ElevatedButton).evaluate()) {
                  final r = tester.getRect(find.byWidget(button.widget));
                  expect(r.left, greaterThanOrEqualTo(0));
                  expect(r.right, lessThanOrEqualTo(size.width));
                }
              }
            });
          }

          testWidgets('Low Power Mode banner: ${entry.key} ${size.width.toInt()}x${size.height.toInt()}, font ${scale}x, $language', (tester) async {
            await pumpPhone(
              tester,
              size: size,
              fontScale: scale,
              language: language,
              content: () => NuqatiPowerSaveBanner(language: language, onOpenSettings: () {}, onCheck: () {}),
            );
            expectNoException(tester, 'the banner on ${entry.key}');
            final rect = tester.getRect(find.byType(NuqatiPowerSaveBanner));
            expect(rect.left, greaterThanOrEqualTo(0));
            expect(rect.right, lessThanOrEqualTo(size.width));
            expect(rect.width, lessThanOrEqualTo(math.max(600.0, size.width - 36) + 0.01));
          });
        }
      }

      testWidgets('the score ring fits: ${entry.key} ${size.width.toInt()}x${size.height.toInt()}', (tester) async {
        await pumpPhone(
          tester,
          size: size,
          fontScale: 1.35,
          language: 'en',
          content: () => const NuqatiScoreRing(value: '100', label: 'GREEN', progress: 0.92, color: Color(0xffa8d941)),
        );
        expectNoException(tester, 'the ring on ${entry.key}');
        final ring = tester.getRect(find.byType(CircularProgressIndicator));
        expect(ring.left, greaterThanOrEqualTo(0));
        expect(ring.right, lessThanOrEqualTo(size.width));
        expect(ring.width, greaterThanOrEqualTo(100));
      });
    }

    testWidgets('on a phone held sideways the page is a 600 wide column in the middle', (tester) async {
      await pumpPhone(tester, size: const Size(844, 390), fontScale: 1.0, language: 'en', content: () => panelWith(open: true, language: 'en'));
      final rect = tester.getRect(find.byType(NuqatiShortcutsPanel));
      expect(rect.width, closeTo(600, 0.5));
      expect(rect.center.dx, closeTo(422, 0.5));
    });

    testWidgets('control: without the page width the same panel spans the whole sideways screen (the check can fail)', (tester) async {
      tester.view.physicalSize = const Size(844, 390);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(MaterialApp(home: Scaffold(body: ListView(padding: const EdgeInsets.all(18), children: [panelWith(open: true, language: 'en')]))));
      expect(tester.getRect(find.byType(NuqatiShortcutsPanel)).width, greaterThan(700));
    });
  });

  // ---------------------------------------------------------------------------------------------------------------------------------
  // Android gets the same designs as the iPhone: the home screen's pull-down shortcuts and the orange banner (Battery Saver there).

  group('Android: Battery Saver banner and prompt', () {
    test('every text exists in English, Arabic and Urdu, names Battery Saver and differs from the iPhone words', () {
      final seen = <String>{};
      for (final language in languages) {
        final words = nuqatiPowerSaveWords(language, android: true);
        for (final text in [words.title, words.message, words.tip, words.openSettings, words.check, words.later]) {
          expect(text.trim(), isNotEmpty, reason: language);
        }
        expect(seen.add(words.message), isTrue, reason: '$language must not repeat another language');
        expect(words.message, isNot(nuqatiPowerSaveWords(language).message), reason: '$language: Android is not told about the iPhone');
      }
      expect(nuqatiPowerSaveWords('en', android: true).title, 'Battery Saver is on');
      expect(nuqatiPowerSaveWords('en', android: true).message, contains('Settings > Battery > Battery Saver'));
      expect(nuqatiPowerSaveWords('en', android: true).message, isNot(contains('iPhone')));
      expect(nuqatiPowerSaveWords('en', android: true).tip, isNot(contains('Shortcuts')));
      expect(nuqatiPowerSaveWords('ar', android: true).title, contains('توفير الطاقة'));
      expect(nuqatiPowerSaveWords('ur', android: true).title, contains('بیٹری سیور'));
      expect(nuqatiPowerSaveWords('xx', android: true).title, 'Battery Saver is on', reason: 'an unknown language is English');
    });

    testWidgets('the banner says Battery Saver, cannot be dismissed, and its two buttons work', (tester) async {
      var opened = 0, checked = 0;
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: NuqatiPowerSaveBanner(language: 'en', android: true, onOpenSettings: () => opened++, onCheck: () => checked++)),
      ));
      expect(find.text('Battery Saver is on'), findsOneWidget);
      expect(find.text('Low Power Mode is on'), findsNothing);
      expect(find.byType(Dismissible), findsNothing);
      await tester.tap(find.byKey(const ValueKey('nuqati-power-save-open-settings')));
      await tester.tap(find.byKey(const ValueKey('nuqati-power-save-check')));
      expect(opened, 1);
      expect(checked, 1);
    });

    testWidgets('without the flag the banner is still the iPhone one (nothing changed for the iPhone)', (tester) async {
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: NuqatiPowerSaveBanner(language: 'en', onOpenSettings: () {}, onCheck: () {})),
      ));
      expect(find.text('Low Power Mode is on'), findsOneWidget);
      expect(find.text('Battery Saver is on'), findsNothing);
    });

    testWidgets('the prompt can say Battery Saver too', (tester) async {
      await tester.pumpWidget(MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: Center(
              child: ElevatedButton(
                onPressed: () => showNuqatiPowerSavePrompt(context, language: 'en', android: true, onOpenSettings: () {}),
                child: const Text('go'),
              ),
            ),
          ),
        ),
      ));
      await tester.tap(find.text('go'));
      await tester.pumpAndSettle();
      expect(find.text('Battery Saver is on'), findsOneWidget);
      expect(find.textContaining('phone makes'), findsOneWidget);
    });
  });

  group('every Android screen', () {
    // Logical sizes (dp) of common Android phones, from small to large, portrait and sideways, and a small tablet.
    const androids = <String, Size>{
      'small 360x640': Size(360, 640),
      'common 360x800': Size(360, 800),
      'Pixel 384x854': Size(384, 854),
      'Samsung 412x915': Size(412, 915),
      'large 448x998': Size(448, 998),
      'sideways 800x360': Size(800, 360),
      'sideways 915x412': Size(915, 412),
      'small tablet 600x960': Size(600, 960),
    };
    for (final entry in androids.entries) {
      final size = entry.value;
      for (final scale in fontScales) {
        for (final language in languages) {
          for (final open in [false, true]) {
            testWidgets('home shortcuts ${open ? 'open' : 'hidden'}: ${entry.key}, font ${scale}x, $language', (tester) async {
              await pumpPhone(tester, size: size, fontScale: scale, language: language, content: () => panelWith(open: open, language: language, unread: 12));
              expectNoException(tester, 'the shortcuts on ${entry.key}');
              final rect = tester.getRect(find.byType(NuqatiShortcutsPanel));
              expect(rect.left, greaterThanOrEqualTo(0));
              expect(rect.right, lessThanOrEqualTo(size.width));
              expect(rect.width, lessThanOrEqualTo(math.max(600.0, size.width - 36) + 0.01));
              if (open) {
                expect(find.byType(ElevatedButton), findsNWidgets(3));
              }
            });
          }

          testWidgets('Battery Saver banner: ${entry.key}, font ${scale}x, $language', (tester) async {
            await pumpPhone(
              tester,
              size: size,
              fontScale: scale,
              language: language,
              content: () => NuqatiPowerSaveBanner(language: language, android: true, onOpenSettings: () {}, onCheck: () {}),
            );
            expectNoException(tester, 'the banner on ${entry.key}');
            final rect = tester.getRect(find.byType(NuqatiPowerSaveBanner));
            expect(rect.left, greaterThanOrEqualTo(0));
            expect(rect.right, lessThanOrEqualTo(size.width));
            expect(rect.width, lessThanOrEqualTo(math.max(600.0, size.width - 36) + 0.01));
          });
        }
      }
    }
  });

  test('vehicle status: the home line when the company took the vehicle off the driver, or he holds one that is not Active', () {
    expect(nuqatiVehicleNotice(null, 'en'), '');
    expect(nuqatiVehicleNotice({'vehicle': {'plate_number': 'RUH 1', 'status': 'active'}}, 'en'), '');
    expect(nuqatiVehicleNotice({'vehicle': {'plate_number': 'RUH 1', 'status': 'in_workshop'}}, 'en'), 'Your vehicle RUH 1 is In workshop. Ask your manager before driving.');
    expect(nuqatiVehicleNotice({'vehicle': null, 'vehicle_notice': {'plate_number': 'RUH 1', 'status': 'accident'}}, 'en'),
        'Vehicle RUH 1 is now Accident. Your company took you off it; ask your manager for another vehicle.');
    expect(nuqatiVehicleNotice({'vehicle': null, 'vehicle_notice': {'plate_number': 'RUH 1', 'status': 'inactive'}}, 'ar'), contains('خارج الخدمة'));
    expect(nuqatiVehicleNotice({'vehicle': null, 'vehicle_notice': null}, 'en'), '');
    expect(nuqatiVehicleStatusName('parked', 'ur'), 'کھڑی ہے');
  });

  test('shared location: the driver is told until when (17 December 2026)', () {
    final now = DateTime.utc(2026, 12, 17, 18);
    expect(nuqatiLocationShareNotice({'location_shared_until': null}, 'en', now: now), '');
    expect(nuqatiLocationShareNotice({'location_shared_until': '2026-12-17T17:00:00+00:00'}, 'en', now: now), '');
    expect(nuqatiLocationShareNotice({'location_shared_until': '2026-12-17T19:30:00+00:00'}, 'en', now: now), "Your company is sharing your vehicle's location with a link until 22:30.");
    expect(nuqatiLocationShareNotice({'location_shared_until': '2026-12-17T19:30:00+00:00'}, 'ar', now: now), contains('22:30'));
  });

  test("odometer on Home: the app's estimate after a trip gives way to the company's reading (18 December 2026)", () {
    final at = DateTime.utc(2026, 12, 17, 20);
    expect(nuqatiKeepOdometerEstimate(estimate: 324587.4, estimateAt: at, serverKm: 229669, companySetAt: null), isTrue, reason: 'waiting for the server');
    expect(nuqatiKeepOdometerEstimate(estimate: 324587.4, estimateAt: at, serverKm: 229669, companySetAt: '2026-12-17T21:40:00+00:00'), isFalse, reason: 'the company set it after');
    expect(nuqatiKeepOdometerEstimate(estimate: 324587.4, estimateAt: at, serverKm: 229669, companySetAt: '2026-12-17T19:00:00+00:00'), isTrue, reason: 'set before the trip');
    expect(nuqatiKeepOdometerEstimate(estimate: 324587.4, estimateAt: null, serverKm: 229669, companySetAt: '2026-12-01T00:00:00+00:00'), isFalse, reason: 'an old estimate with no time');
    expect(nuqatiKeepOdometerEstimate(estimate: 1000, estimateAt: at, serverKm: 1000.02, companySetAt: null), isFalse, reason: 'caught up');
    expect(nuqatiKeepOdometerEstimate(estimate: null, estimateAt: at, serverKm: 1, companySetAt: null), isFalse);
  });

  test('MVPI sticker: the SASO link and the expiry day on its page (18 December 2026)', () {
    expect(nuqatiMvpiSerialFrom('https://pti.saso.gov.sa/app/#/inspection_status?sn=2601108573'), '2601108573');
    expect(nuqatiMvpiSerialFrom('https://pti.saso.gov.sa/app/?sn=2601108573'), '2601108573');
    expect(nuqatiMvpiSerialFrom('http://pti.saso.gov.sa/app/#/inspection_status?sn=2601108573'), isNull, reason: 'https only');
    expect(nuqatiMvpiSerialFrom('https://pti.saso.gov.sa.evil.com/app/#/inspection_status?sn=2601108573'), isNull);
    expect(nuqatiMvpiSerialFrom('NQB-12345'), isNull);
    expect(nuqatiMvpiReadPage('سلامة المركبات\nصالح وساري\nتاريخ انتهاء صلاحية الفحص\n20/5/2027\nللاطلاع على تفاصيل المركبة'),
        {'expires_on': '2027-05-20', 'state': 'valid'});
    expect(nuqatiMvpiReadPage('منتهي\nتاريخ انتهاء صلاحية الفحص\n٠١/١١/٢٠٢٦'), {'expires_on': '2026-11-01', 'state': 'expired'});
    expect(nuqatiMvpiReadPage('Loading…'), {'expires_on': null, 'state': ''});
    expect(nuqatiMvpiReadPage('تاريخ انتهاء صلاحية الفحص 31/2/2027')['expires_on'], isNull);
  });

  group('truck ban times (20 December 2026)', () {
    final box = {'kind': 'polygon', 'points': [[24.4, 46.4], [24.4, 47.05], [25.05, 47.05], [25.05, 46.4]]};
    Map<String, dynamic> rule({List<int> days = const [0, 1, 2, 3, 4], List windows = const [['06:00', '23:00']], Map? area, Object id = 1,
            String group = 'riyadh', bool seasonal = false, String? from, String? to}) =>
        {'id': id, 'name_en': 'Riyadh: truck ban', 'name_ar': 'الرياض: منع الشاحنات', 'group': group, 'area': area ?? box, 'days': days,
         'windows': windows, 'seasonal': seasonal, 'valid_from': from, 'valid_to': to};
    DateTime riyadh(String text) => DateTime.parse('${text}+03:00');

    test('the policy is read safely', () {
      expect(nuqatiTruckBanRules({'truck_bans': {}}), isEmpty);
      expect(nuqatiTruckBanRules({'truck_bans': {'rules': [rule(), {'id': 2}]}}).length, 1);
      expect(nuqatiTruckBanRules(null), isEmpty);
    });

    test('day and time, Riyadh clock, windows past midnight', () {
      final r = rule();
      expect(nuqatiBannedAt(r, riyadh('2026-12-20T10:00:00')), isTrue);   // Sunday
      expect(nuqatiBannedAt(r, riyadh('2026-12-20T05:59:00')), isFalse);
      expect(nuqatiBannedAt(r, riyadh('2026-12-20T23:00:00')), isFalse);
      expect(nuqatiBannedAt(r, riyadh('2026-12-25T10:00:00')), isFalse);  // Friday
      final weekend = rule(days: [5, 6], windows: [['14:00', '02:00']]);
      expect(nuqatiBannedAt(weekend, riyadh('2026-12-27T01:30:00')), isTrue);   // Saturday's window, early Sunday
      expect(nuqatiBannedAt(weekend, riyadh('2026-12-25T01:00:00')), isFalse);  // Thursday has none
      expect(nuqatiMinutesUntilBan(r, riyadh('2026-12-20T05:30:00')), 30);
      expect(nuqatiNextBanChange(r, riyadh('2026-12-20T22:15:00'), on: false), riyadh('2026-12-20T23:00:00'));
    });

    test('Ramadan pauses the ordinary rules of its city', () {
      final ordinary = rule(), ramadan = rule(id: 2, seasonal: true, from: '2027-02-08', to: '2027-03-08');
      expect(nuqatiActiveBanRules([ordinary, ramadan], riyadh('2027-02-10T12:00:00')).map((r) => r['id']), [2]);
      expect(nuqatiActiveBanRules([ordinary, ramadan], riyadh('2027-03-09T12:00:00')).map((r) => r['id']), [1]);
    });

    test('distance to a city and to a road, as the server measures it', () {
      expect(nuqatiBanDistanceM(24.7, 46.7, box), 0);
      expect(nuqatiBanDistanceM(24.35, 46.7, box), inInclusiveRange(4000, 7000));
      final road = {'kind': 'road', 'points': [[24.70, 46.60], [24.80, 46.60]], 'width_m': 60};
      expect(nuqatiBanDistanceM(24.75, 46.6002, road), 0);
      expect(nuqatiBanDistanceM(24.75, 46.61, road), inInclusiveRange(900, 1100));
    });

    test('warnings: approaching, starting soon, entered, each once', () {
      final watch = NuqatiTruckBanWatch(), rules = [rule()];
      final kinds = (List<NuqatiTruckBanAlert> a) => a.map((x) => x.kind).toList();
      expect(kinds(watch.check(rules, 24.36, 46.7, riyadh('2026-12-20T10:00:00'))), ['approaching']);
      expect(watch.check(rules, 24.37, 46.7, riyadh('2026-12-20T10:05:00')), isEmpty, reason: 'once in 30 minutes');
      final entered = watch.check(rules, 24.5, 46.7, riyadh('2026-12-20T10:10:00'));
      expect(kinds(entered), ['entered']);
      expect(entered.single.report, isTrue);
      expect(watch.check(rules, 24.6, 46.7, riyadh('2026-12-20T10:12:00')), isEmpty);

      final early = NuqatiTruckBanWatch();
      expect(kinds(early.check(rules, 24.7, 46.7, riyadh('2026-12-21T05:31:00'))), ['starts_30']);
      expect(early.check(rules, 24.7, 46.7, riyadh('2026-12-21T05:40:00')), isEmpty);
      expect(kinds(early.check(rules, 24.7, 46.7, riyadh('2026-12-21T05:51:00'))), ['starts_10']);
      final on = early.check(rules, 24.7, 46.7, riyadh('2026-12-21T06:01:00'));
      expect(kinds(on), ['inside_now'], reason: 'already inside when the ban began: a warning, not an entry');
      expect(on.single.report, isFalse);
    });

    test('a road ahead', () {
      final road = rule(area: {'kind': 'road', 'points': [[24.70, 46.60], [24.80, 46.60]], 'width_m': 60});
      expect(NuqatiTruckBanWatch().check([road], 24.75, 46.605, riyadh('2026-12-20T10:00:00')).single.kind, 'road_ahead');
    });

    test('words in every language, and the line on the Driving page', () {
      for (final kind in ['approaching', 'road_ahead', 'starts_30', 'starts_10', 'entered', 'inside_now']) {
        final words = nuqatiTruckBanWords(NuqatiTruckBanAlert(kind, rule()));
        expect(words.keys.toSet(), {'en', 'ar', 'ur', 'ur_spoken'});
        expect(words.values.every((w) => w.trim().isNotEmpty), isTrue);
      }
      final now = nuqatiTruckBanStatus([rule()], 24.7, 46.7, riyadh('2026-12-20T10:00:00'), 'en');
      expect(now.banned, isTrue);
      expect(now.text, 'Trucks banned now · Riyadh · allowed from 23:00');
      final later = nuqatiTruckBanStatus([rule()], 24.7, 46.7, riyadh('2026-12-20T23:30:00'), 'ar');
      expect(later.banned, isFalse);
      expect(later.text, 'الشاحنات مسموحة الآن · الرياض · المنع من 06:00');
      expect(nuqatiTruckBanStatus([rule()], 21.5, 39.2, riyadh('2026-12-20T10:00:00'), 'en').text, '', reason: 'nothing near');
    });
  });

  group('emergency numbers (21 December 2026)', () {
    List<NuqatiEmergencyLine> lines(String language, {String office = ''}) => [
          if (office.isNotEmpty) NuqatiEmergencyLine(kind: 'office', name: language == 'en' ? 'Office' : 'المكتب', number: office),
          for (final n in nuqatiEmergencyNumbers('SA')) NuqatiEmergencyLine(kind: n.key, name: n.name(language), number: n.number, note: n.note(language)),
        ];

    test('Saudi Arabia: the seven numbers, in the order a driver needs them, named in three languages', () {
      final sa = nuqatiEmergencyNumbers('SA');
      expect({for (final n in sa) n.key: n.number}, {'unified': '911', 'police': '999', 'ambulance': '997', 'civil_defence': '998', 'traffic': '993', 'road_security': '996', 'najm': '920000560'});
      expect(sa.first.number, '911');
      for (final n in sa) {
        for (final language in languages) {
          expect(n.name(language).trim(), isNotEmpty, reason: '${n.key} $language');
          expect(n.note(language).trim(), isNotEmpty, reason: '${n.key} $language');
        }
        expect(n.name('ar'), isNot(n.name('en')));
        expect(nuqatiDialDigits(n.number), n.number, reason: 'digits only');
      }
    });

    test('the country: Saudi Arabia until the server says another, and no list (no button) for a country with no numbers here', () {
      for (final nothing in [null, '', '  ', 5]) {
        expect(nuqatiEmergencyNumbers(nothing).length, 7, reason: '$nothing');
      }
      expect(nuqatiEmergencyNumbers('sa').length, 7);
      expect(nuqatiEmergencyNumbers('AE'), isEmpty);
      expect(nuqatiEmergencyNumbers('XX'), isEmpty);
    });

    test('what is given to the dialer', () {
      expect(nuqatiDialDigits('+966 55 043 5413'), '+966550435413');
      expect(nuqatiDialDigits('920-000-560'), '920000560');
      expect(nuqatiDialDigits(null), '');
      expect(nuqatiDialDigits('call me'), '');
    });

    test('phone use is not judged for ten minutes after an emergency number was dialed, and only then', () {
      final dialed = DateTime.utc(2026, 12, 21, 12, 0);
      expect(nuqatiEmergencyQuiet(null, dialed), isFalse, reason: 'never dialed');
      expect(nuqatiEmergencyQuiet(dialed, dialed), isTrue);
      expect(nuqatiEmergencyQuiet(dialed, dialed.add(const Duration(minutes: 9, seconds: 59))), isTrue);
      expect(nuqatiEmergencyQuiet(dialed, dialed.add(const Duration(minutes: 10))), isFalse);
      expect(nuqatiEmergencyQuiet(dialed, dialed.subtract(const Duration(minutes: 1))), isFalse, reason: 'the clock was moved back');
    });

    testWidgets('a press on a line gives that line; the office is first when the app knows its number', (tester) async {
      NuqatiEmergencyLine? pressed;
      await pumpPhone(tester, size: const Size(390, 844), fontScale: 1.0, language: 'en',
          content: () => NuqatiEmergencySheet(language: 'en', lines: lines('en', office: '0550435413'), onCall: (line) => pressed = line));
      expect(find.text('Emergency numbers'), findsOneWidget);
      expect(find.text('911'), findsOneWidget);
      expect(find.text('920000560'), findsOneWidget);
      expect(tester.getTopLeft(find.byKey(const Key('emergency-office'))).dy, lessThan(tester.getTopLeft(find.byKey(const Key('emergency-unified'))).dy));
      await tester.tap(find.byKey(const Key('emergency-ambulance')));
      expect(pressed?.number, '997');
      await tester.tap(find.byKey(const Key('emergency-office')));
      expect(pressed?.kind, 'office');
      expectNoException(tester, 'emergency sheet');
    });

    testWidgets('the button in the title bar opens what it is given and is named for a screen reader', (tester) async {
      var opened = 0;
      await tester.pumpWidget(MaterialApp(home: Scaffold(appBar: AppBar(actions: [NuqatiEmergencyButton(key: const Key('emergency-numbers'), language: 'ar', onPressed: () => opened++)]))));
      expect(find.byTooltip('أرقام الطوارئ'), findsOneWidget);
      await tester.tap(find.byKey(const Key('emergency-numbers')));
      expect(opened, 1);
      final size = tester.getSize(find.byKey(const Key('emergency-numbers')));
      expect(size.width, greaterThanOrEqualTo(48), reason: 'a touch target a thumb can hit');
      expect(size.height, greaterThanOrEqualTo(48));
    });

    // Every line stays one row with its number whole, on the smallest phone with the largest font, right to left too.
    for (final entry in {'small iPhone': const Size(320, 568), 'narrow Android': const Size(280, 600), 'iPhone 14': const Size(390, 844), 'sideways': const Size(844, 390)}.entries) {
      for (final scale in fontScales) {
        for (final language in languages) {
          testWidgets('the sheet fits: ${entry.key}, font ${scale}x, $language', (tester) async {
            await pumpPhone(tester, size: entry.value, fontScale: scale, language: language,
                content: () => Directionality(
                    textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl,
                    child: NuqatiEmergencySheet(language: language, lines: lines(language, office: '+966550435413'), onCall: (_) {})));
            expectNoException(tester, 'emergency sheet ${entry.key} $scale $language');
            expect(find.text('911'), findsOneWidget);
            expect(find.text(nuqatiEmergencyTitle(language)), findsOneWidget);
          });
        }
      }
    }
  });
}
