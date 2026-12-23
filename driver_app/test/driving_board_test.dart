// Renders the Driving page (NuqatiDrivingBoard in nuqati_adaptive.dart) on many screen sizes and system font sizes, in English, Arabic and
// Urdu, the way the app places it (between a top bar and the bottom tabs), and fails on any overflow. On a normal phone the whole page must
// be visible without scrolling; on a very small phone or with the largest fonts it may scroll, and then the notes at the bottom must be
// reachable. Run by CI (ci-flutter.yml, job "Driver app analyze"): `flutter test test/driving_board_test.dart`.
//
// The test font in flutter_test (Ahem) draws every character as a full-size square, which is wider than any real font, so passing here
// is a conservative result.
import 'dart:async';
import 'dart:io';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';
import 'package:nuqati_driver/nuqati_tour.dart';
import 'package:nuqati_driver/nuqati_network.dart';

const navy = Color(0xff0b1c30);

const screens = <Size>[
  Size(280, 500), Size(320, 568), Size(360, 640), Size(375, 667), Size(390, 844), Size(393, 852), Size(411, 891), Size(430, 932),
  Size(852, 393), Size(600, 960), Size(820, 1180),
];
const fontScales = <double>[0.85, 1.0, 1.15, 1.35, 2.0];

class Words {
  const Words(this.speed, this.limit, this.events, this.acceleration, this.severe, this.status, this.footer);
  final String speed, limit, acceleration, severe, status, footer;
  final List<String> events;
}

const languages = <String, Words>{
  'en': Words('CURRENT SPEED', 'Speed limit', ['Speeding', 'Harsh braking', 'Harsh acceleration', 'Harsh cornering'], 'Acceleration / Deceleration', 'Severe events',
      'Session restored and verified online', 'GPS records during trips and uploads when online. Scores are pilot indicators, not certified ratings.'),
  'ar': Words('السرعة الحالية', 'حد السرعة', ['تجاوز السرعة', 'فرملة حادة', 'تسارع حاد', 'انعطاف حاد'], 'التسارع / التباطؤ', 'المخالفات الشديدة',
      'تم استعادة الجلسة والتحقق منها عبر الإنترنت', 'يُسجَّل الموقع أثناء الرحلة ويُرفع عند توفر الإنترنت. النقاط تجريبية وليست تقييماً معتمداً.'),
  'ur': Words('موجودہ رفتار', 'رفتار کی حد', ['رفتار کی خلاف ورزی', 'سخت بریک', 'تیز ایکسلریشن', 'تیز موڑ'], 'رفتار بڑھنا / گھٹنا', 'شدید واقعات',
      'سیشن بحال ہوا اور آن لائن تصدیق ہو گئی', 'سفر کے دوران جی پی ایس ریکارڈ ہوتا ہے اور آن لائن ہونے پر اپ لوڈ ہوتا ہے۔ اسکور آزمائشی اشارے ہیں، مصدقہ درجہ بندی نہیں۔'),
};

/// What the app puts around the page: the top bar (and status bar) above, the bottom tabs (and home bar) below.
double chromeTop(Size size) => size.width > size.height ? 56 : (size.height >= 700 ? 103 : 76);
double chromeBottom(Size size) => size.width > size.height ? 72 : (size.height >= 700 ? 114 : 72);

Future<void> pumpPage(
  WidgetTester tester, {
  required Size size,
  required double fontScale,
  required String language,
  double speed = 62,
  double limit = 100,
  int count = 0,
  int severe = 0,
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  final words = languages[language]!;
  final direction = language == 'en' ? TextDirection.ltr : TextDirection.rtl;
  final tight = size.height < 700 || size.width < 350;
  final side = tight ? 14.0 : 18.0;
  await tester.pumpWidget(
    MaterialApp(
      debugShowCheckedModeBanner: false,
      builder: (context, app) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(fontScale)),
        child: Builder(builder: (inner) => nuqatiClampTextScale(inner, app)),
      ),
      home: Directionality(
        textDirection: direction,
        child: Scaffold(
          backgroundColor: navy,
          body: Column(
            children: [
              SizedBox(height: chromeTop(size)),
              Expanded(
                child: Padding(
                  padding: EdgeInsets.fromLTRB(side, tight ? 8 : 10, side, tight ? 8 : 10),
                  child: NuqatiDrivingBoard(
                    speedKmh: speed,
                    limitKmh: limit,
                    speedLabel: words.speed,
                    limitLabel: words.limit,
                    events: [
                      for (var i = 0; i < 4; i++) NuqatiBoardEvent(label: words.events[i], count: count, icon: Icons.speed),
                    ],
                    accelerationText: '0.0 km/h/s',
                    accelerationLabel: words.acceleration,
                    severeText: words.severe,
                    severeCount: severe,
                    status: words.status,
                    footer: words.footer,
                  ),
                ),
              ),
              SizedBox(height: chromeBottom(size)),
            ],
          ),
        ),
      ),
    ),
  );
  await tester.pump();
}

double maxScroll(WidgetTester tester) => tester.state<ScrollableState>(find.byType(Scrollable)).position.maxScrollExtent;

/// Phones on which the whole page must fit at once: current iPhones and Android phones at any font size the app allows, and the smaller
/// ones at the usual sizes.
bool mustFit(Size size, double fontScale) {
  if (size.width > size.height) return false;
  if (size.width >= 390 && size.height >= 844) return true;
  if (size.width >= 360 && size.height >= 640 && fontScale <= 1.15) return true;
  return false;
}

void main() {
  group('the Driving page follows the phone', () {
    for (final entry in languages.entries) {
      for (final size in screens) {
        for (final scale in fontScales) {
          testWidgets('${entry.key} ${size.width.toInt()}x${size.height.toInt()} font $scale', (tester) async {
            await pumpPage(tester, size: size, fontScale: scale, language: entry.key, count: 3, severe: 2);
            expect(tester.takeException(), isNull);
            final words = languages[entry.key]!;
            // everything is there, in every language
            expect(find.text(words.speed), findsOneWidget);
            expect(find.text(words.footer), findsOneWidget);
            for (final label in words.events) {
              expect(find.text(label), findsOneWidget);
            }
            if (mustFit(size, scale)) {
              expect(maxScroll(tester), lessThanOrEqualTo(0.5), reason: 'the page needs no scrolling on a ${size.width.toInt()}x${size.height.toInt()} phone at font $scale');
              // and it is all between the top bar and the bottom tabs
              final footer = tester.getRect(find.text(words.footer));
              expect(footer.bottom, lessThanOrEqualTo(size.height - chromeBottom(size) + 0.5));
              final gauge = tester.getRect(find.text(words.speed));
              expect(gauge.top, greaterThanOrEqualTo(chromeTop(size) - 0.5));
            }
          });
        }
      }
    }
  });

  test('the road limit on the phone follows the same rule as the server', () {
    final roads = NuqatiRoadLimits();
    final keys = NuqatiRoadLimits.around(24.2, 45.504);
    expect(keys.length, 9);
    expect(roads.limitAt(24.2001, 45.504, 90, 8), isNull);                        // nothing loaded yet
    roads.apply({
      'version': 3, 'vehicle_class': 'LV', 'match_m': 30, 'near_main_m': 100, 'max_accuracy_m': 25,
      'rules': {'lv_highway_kmh': 110, 'lv_main_kmh': 60, 'hv_highway_kmh': 80, 'bu_margin_kmh': 5, 'bu_hold_seconds': 20},   // the rest: defaults
      // every cell round the test points, each with the roads (a road listed twice changes nothing: the highest limit wins)
      'cells': {
        for (final lat in [24.2, 24.205, 24.21, 24.22, 24.23, 24.24])
          for (final k in NuqatiRoadLimits.around(lat, 45.504))
            k: [
              [3, 0, 1, 24.2, 45.50, 24.2, 45.508],          // a one-way highway eastwards, no sign (dark yellow)
              [2, 90, 0, 24.21, 45.50, 24.21, 45.508],       // a main road with a 90 sign (yellow)
              [1, 0, 0, 24.205, 45.50, 24.205, 45.508],      // a neighbourhood street both ways (white)
              [4, 0, 1, 24.22, 45.50, 24.22, 45.508],        // a one-way street eastwards (white with arrows)
              [5, 0, 0, 24.23, 45.50, 24.23, 45.508],        // a trunk road, no sign (less dark yellow)
              [6, 0, 1, 24.24, 45.50, 24.24, 45.508],        // one side of a divided street, eastwards (white, arrows both ways)
            ],
      },
    });
    expect(roads.missing(24.2, 45.504), isEmpty);
    expect(roads.limitAt(24.2001, 45.504, 90, 8), 110);                            // on the highway, going east
    expect(roads.limitAt(24.2001, 45.504, 270, 8), isNull);                        // wrong way, next to a highway: unknown
    expect(roads.limitAt(24.2101, 45.504, 270, 8), 60);                            // the main road, either way: its 90 sign is not used
    expect(roads.limitAt(24.2051, 45.504, null, 8), 30);                           // the white street, both ways
    expect(roads.limitAt(24.2201, 45.504, 90, 8), 40);                             // the one-way white street alone
    expect(roads.limitAt(24.2401, 45.504, 90, 8), 60);                             // the divided street
    expect(roads.limitAt(24.2301, 45.504, 270, 8), 80);                            // the trunk road
    expect(roads.limitAt(24.2051, 45.504, null, 40), isNull);                      // a poor fix
    // between cities (the owner, 17 December 2026): category 7, its own number for each vehicle category
    final out = NuqatiRoadLimits();
    expect(NuqatiRoadLimits.roadClass(NuqatiRoadLimits.intercity, true), 'intercity');
    expect(NuqatiRoadLimits.yellow(NuqatiRoadLimits.intercity), isTrue);
    expect(out.limitFor(NuqatiRoadLimits.intercity, 0), 120);
    out.vehicleClass = 'HV';
    expect(out.limitFor(NuqatiRoadLimits.intercity, 0), 80);
    out.rules = {'hv_intercity_kmh': 90};
    expect(out.limitFor(NuqatiRoadLimits.intercity, 0), 90);
    // turns (the owner, 17 December 2026): a half turn 60, a full turn down from a bridge 40
    expect(NuqatiRoadLimits.roadClass(NuqatiRoadLimits.ramp, true), 'ramp');
    expect(NuqatiRoadLimits.roadClass(NuqatiRoadLimits.loop, true), 'loop');
    expect(NuqatiRoadLimits().limitFor(NuqatiRoadLimits.ramp, 0), 60);
    expect(NuqatiRoadLimits().limitFor(NuqatiRoadLimits.loop, 0), 40);
    // the service road beside the highway (the owner, 16 December 2026): the nearer road wins; as near as each other: the higher
    final beside = NuqatiRoadLimits();
    beside.apply({'version': 4, 'vehicle_class': 'LV', 'tie_m': 8, 'rules': const {}, 'cells': {
      for (final k in NuqatiRoadLimits.around(24.2, 45.504)) k: [[3, 0, 1, 24.2, 45.50, 24.2, 45.508], [2, 0, 1, 24.20025, 45.50, 24.20025, 45.508]],
    }});
    expect(beside.limitAt(24.20022, 45.504, 90, 8), 60);                           // 3 m off the service road
    expect(beside.limitAt(24.20003, 45.504, 90, 8), 110);                          // 3 m off the highway
    expect(beside.limitAt(24.200125, 45.504, 90, 8), 110);                         // half way: a tie, the higher
    expect(roads.limitAt(24.2075, 45.504, 90, 8), isNull);                         // no road near: not on the map, the general speed applies
    expect(roads.marginKmh, 10);
    expect(roads.holdSeconds, 10);
    roads.vehicleClass = 'MT';
    expect(roads.limitAt(24.2001, 45.504, 90, 8), 80);                             // heavy vehicles (medium trucks too): 80
    roads.vehicleClass = 'BU';
    expect(roads.limitAt(24.2001, 45.504, 90, 8), 100);                            // buses: 100 by default
    expect([roads.marginKmh, roads.holdSeconds], [5, 20]);                         // their own margin and time
    roads.vehicleClass = 'MC';
    expect(roads.limitAt(24.2201, 45.504, 90, 8), 40);
  });

  test('entering a slower road or a turn reminds a driver who is still faster than it (23 December 2026)', () {
    final watch = NuqatiRoadEntryWatch();
    final t0 = DateTime(2026, 12, 23, 9);
    DateTime at(int s) => t0.add(Duration(seconds: s));
    expect(watch.check(110, false, 108, at(0)), isNull);
    expect(watch.check(110, false, 108, at(3)), isNull);                           // the first road of the trip: nothing to compare with
    expect(watch.check(80, false, 105, at(10)), isNull);                           // just read: it may be a GPS jump
    expect(watch.check(110, false, 105, at(11)), isNull);                          // it was: back on the 110 road
    expect(watch.check(80, false, 105, at(20)), isNull);
    expect(watch.check(80, false, 104, at(22)), isNull);
    final entered = watch.check(80, false, 103, at(23));                           // 3 seconds on the 80 road, still at 103
    expect(entered?.limitKmh, 80);
    expect(entered?.turn, isFalse);
    expect(watch.check(80, false, 103, at(24)), isNull);                           // said once
    expect(watch.check(110, false, 100, at(60)), isNull);
    expect(watch.check(110, false, 100, at(63)), isNull);                          // a faster road: nothing
    expect(watch.check(60, true, 90, at(100)), isNull);
    final turn = watch.check(60, true, 85, at(103));                               // a turn of 60, entered at 85
    expect(turn?.limitKmh, 60);
    expect(turn?.turn, isTrue);
    expect(watch.check(40, false, 60, at(105)), isNull);
    expect(watch.check(40, false, 55, at(108)), isNull);                           // another one within 15 seconds: quiet
    expect(watch.check(null, false, 50, at(130)), isNull);                         // the limit cannot be told: still the 40 road
    expect(watch.check(60, false, 50, at(140)), isNull);
    expect(watch.check(60, false, 50, at(143)), isNull);
    expect(watch.check(30, false, 28, at(200)), isNull);
    expect(watch.check(30, false, 28, at(203)), isNull);                           // already slower than the new limit: nothing
    watch.reset();
    expect(watch.check(30, false, 90, at(300)), isNull);
    expect(watch.check(30, false, 90, at(303)), isNull);                           // a new trip starts with no road before it

    final roads = NuqatiRoadLimits();
    roads.apply({
      'version': 1, 'vehicle_class': 'LV',
      'cells': {
        for (final lat in [24.2, 24.21])
          for (final k in NuqatiRoadLimits.around(lat, 45.504))
            k: [
              [3, 0, 1, 24.2, 45.50, 24.2, 45.508],          // a highway
              [8, 0, 1, 24.21, 45.50, 24.21, 45.508],        // a turn off a yellow road
            ],
      },
    });
    expect(roads.limitAt(24.2001, 45.504, 90, 8), 110);
    expect(roads.lastWasTurn, isFalse);
    expect(roads.limitAt(24.2101, 45.504, 90, 8), 60);
    expect(roads.lastWasTurn, isTrue);
  });

  testWidgets('the driving-hours line fits one line on a small phone with a large font, in every language', (tester) async {
    for (final size in const [Size(280, 500), Size(393, 852)]) {
      for (final scale in const [1.0, 2.0]) {
        for (final text in const ['Break in 2 h 55 min', 'استراحة بعد 2 س 55 د', 'Time for a break']) {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(tester.view.reset);
          await tester.pumpWidget(MaterialApp(home: MediaQuery(
            data: MediaQueryData(size: size, textScaler: TextScaler.linear(scale)),
            child: Scaffold(backgroundColor: navy, body: Padding(padding: const EdgeInsets.all(14), child: Column(children: [
              NuqatiBreakLine(text: text, due: text.startsWith('Time')),
            ]))),
          )));
          expect(tester.takeException(), isNull, reason: '$size x$scale $text');
          expect(find.byKey(const Key('break-line')), findsOneWidget);
          expect(tester.getSize(find.byKey(const Key('break-line'))).width, lessThanOrEqualTo(size.width - 28));
        }
      }
    }
  });

  testWidgets('the speed and the counters are shown as numbers', (tester) async {
    await pumpPage(tester, size: const Size(393, 852), fontScale: 1.0, language: 'en', speed: 87.4, count: 5);
    expect(find.text('87'), findsOneWidget);
    expect(find.text('km/h'), findsOneWidget);
    expect(find.text('5'), findsNWidgets(4));
    expect(find.text('100 km/h'), findsOneWidget);
    expect(find.text('Severe events: 0'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('a speed above the limit, or no limit at all, still draws', (tester) async {
    await pumpPage(tester, size: const Size(393, 852), fontScale: 1.0, language: 'en', speed: 140, limit: 100);
    expect(find.text('140'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await pumpPage(tester, size: const Size(393, 852), fontScale: 1.0, language: 'en', speed: 0, limit: 0);
    expect(find.text('0'), findsWidgets);
    expect(find.text('100 km/h'), findsOneWidget, reason: 'without a limit the usual 100 km/h is shown');
    expect(tester.takeException(), isNull);
  });

  testWidgets('on a very small phone with the largest font the page scrolls and the notes can be reached', (tester) async {
    const size = Size(280, 500);
    await pumpPage(tester, size: size, fontScale: 2.0, language: 'en');
    expect(maxScroll(tester), greaterThan(0));
    await tester.drag(find.byType(Scrollable), const Offset(0, -2000));
    await tester.pump();
    final footer = tester.getRect(find.text(languages['en']!.footer));
    expect(footer.bottom, lessThanOrEqualTo(size.height - chromeBottom(size) + 0.5));
    expect(tester.takeException(), isNull);
  });

  testWidgets('a phone held sideways puts the gauge on the left and the counters on the right', (tester) async {
    const size = Size(852, 393);
    await pumpPage(tester, size: size, fontScale: 1.0, language: 'en');
    final gauge = tester.getRect(find.text(languages['en']!.speed));
    final counter = tester.getRect(find.text(languages['en']!.events[0]));
    expect(gauge.center.dx, lessThan(counter.center.dx));
    expect(tester.takeException(), isNull);
  });

  // ---- Passenger mode: the rule (nuqatiPassengerResolve) and the button ----
  final t0 = DateTime.utc(2026, 12, 6, 8);
  DateTime at(int minutes, [int seconds = 0]) => t0.add(Duration(minutes: minutes, seconds: seconds));

  test('passenger: with no press a trip is a driving trip', () {
    expect(nuqatiPassengerResolve(startedAt: at(10), endedAt: at(40)), isFalse);
    expect(nuqatiPassengerResolve(startedAt: at(10)), isFalse);
  });

  test('passenger: what the driver chose for the trip itself always wins', () {
    final presses = [NuqatiPassengerPress(at(5), true)];
    expect(nuqatiPassengerResolve(startedAt: at(10), endedAt: at(40), explicit: false, presses: presses), isFalse);
    expect(nuqatiPassengerResolve(startedAt: at(10), endedAt: at(40), explicit: true), isTrue);
  });

  test('passenger: a press before the trip holds for that trip, and only for one trip', () {
    final presses = [NuqatiPassengerPress(at(5), true)];
    expect(nuqatiPassengerResolve(startedAt: at(10), endedAt: at(40), presses: presses), isTrue);
    // the next trip: another trip began and ended in between, so the press is used up
    expect(nuqatiPassengerResolve(startedAt: at(60), endedAt: at(80), presses: presses, otherTripTimes: [at(10), at(40)]), isFalse);
  });

  test('passenger: a press during the trip, or up to 30 seconds after it ended, applies; later it does not', () {
    expect(nuqatiPassengerResolve(startedAt: at(10), presses: [NuqatiPassengerPress(at(20), true)]), isTrue, reason: 'during a running trip');
    expect(nuqatiPassengerResolve(startedAt: at(10), endedAt: at(40), presses: [NuqatiPassengerPress(at(40, 25), true)]), isTrue);
    expect(nuqatiPassengerResolve(startedAt: at(10), endedAt: at(40), presses: [NuqatiPassengerPress(at(40, 31), true)]), isFalse);
  });

  test('passenger: pressing again goes back to driver, and the last press decides', () {
    final presses = [NuqatiPassengerPress(at(5), true), NuqatiPassengerPress(at(20), false)];
    expect(nuqatiPassengerResolve(startedAt: at(10), endedAt: at(40), presses: presses), isFalse);
    final back = [NuqatiPassengerPress(at(5), true), NuqatiPassengerPress(at(20), false), NuqatiPassengerPress(at(30), true)];
    expect(nuqatiPassengerResolve(startedAt: at(10), endedAt: at(40), presses: back), isTrue);
  });

  test('passenger: a press that was never followed by a trip is forgotten after two hours', () {
    final presses = [NuqatiPassengerPress(at(0), true)];
    expect(nuqatiPassengerResolve(startedAt: at(119), presses: presses), isTrue);
    expect(nuqatiPassengerResolve(startedAt: at(121), presses: presses), isFalse);
  });

  for (final language in ['en', 'ar', 'ur']) {
    for (final width in [240.0, 320.0, 393.0]) {
      for (final scale in [1.0, 2.0]) {
        for (final view in const [
          NuqatiPassengerView(passenger: false, scope: 'trip'), NuqatiPassengerView(passenger: true, scope: 'trip'),
          NuqatiPassengerView(passenger: false, scope: 'next'), NuqatiPassengerView(passenger: true, scope: 'next'),
        ]) {
          testWidgets('passenger button fits: $language ${width.toInt()} wide, font x$scale, ${view.passenger ? 'passenger' : 'driver'}/${view.scope}', (tester) async {
            tester.view.physicalSize = Size(width, 640);
            tester.view.devicePixelRatio = 1.0;
            addTearDown(tester.view.reset);
            var pressed = 0;
            await tester.pumpWidget(MaterialApp(
              home: MediaQuery(
                data: MediaQueryData(size: Size(width, 640), textScaler: TextScaler.linear(scale)),
                child: Directionality(
                  textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl,
                  child: Scaffold(body: Padding(padding: const EdgeInsets.all(14), child: NuqatiPassengerButton(view: view, language: language, onPressed: () => pressed++))),
                ),
              ),
            ));
            expect(tester.takeException(), isNull);
            // light orange while passenger is off, strong orange while it is on
            final material = tester.widget<Material>(find.descendant(of: find.byType(NuqatiPassengerButton), matching: find.byType(Material)).first);
            expect(material.color, view.passenger ? NuqatiPassengerButton.orange : NuqatiPassengerButton.lightOrange);
            await tester.tap(find.byType(NuqatiPassengerButton));
            expect(pressed, 1);
          });
        }
      }
    }
  }

  testWidgets('passenger button: the words change with the mode, and a busy button does not take a second press', (tester) async {
    var pressed = 0;
    Future<void> show(NuqatiPassengerView view, {bool busy = false}) => tester.pumpWidget(MaterialApp(
        home: Scaffold(body: NuqatiPassengerButton(view: view, language: 'en', busy: busy, onPressed: () => pressed++))));
    await show(const NuqatiPassengerView(passenger: false, scope: 'trip'));
    expect(find.text('Passenger Mode OFF'), findsOneWidget);
    expect(find.text('Passenger Mode ON'), findsNothing);
    await show(const NuqatiPassengerView(passenger: true, scope: 'trip'));
    expect(find.text('Passenger Mode ON'), findsOneWidget);
    expect(find.text('Driver mode'), findsNothing, reason: 'the button no longer changes its name');
    await show(const NuqatiPassengerView(passenger: true, scope: 'trip'), busy: true);
    await tester.tap(find.byType(NuqatiPassengerButton));
    expect(pressed, 0);
  });

  test('passenger button: on is locked for the running trip and the one that just ended, not while waiting for a trip', () {
    expect(nuqatiPassengerLocked(const NuqatiPassengerView(passenger: true, scope: 'trip')), isTrue);
    expect(nuqatiPassengerLocked(const NuqatiPassengerView(passenger: true, scope: 'ended')), isTrue);
    expect(nuqatiPassengerLocked(const NuqatiPassengerView(passenger: true, scope: 'next')), isFalse, reason: 'no trip yet: a wrong press can be taken back');
    for (final scope in ['trip', 'ended', 'next']) {
      expect(nuqatiPassengerLocked(NuqatiPassengerView(passenger: false, scope: scope)), isFalse, reason: 'off can always be turned on: $scope');
    }
  });

  // ---- The three policies in Settings (December 2026) ----

  testWidgets('usage policy: the table gives 2 points for an event and 3 for an excessive one, and none where there is no excessive form', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: NuqatiPolicyPage(kind: NuqatiPolicyKind.usage, language: 'en')));
    expect(find.text('Usage policy'), findsOneWidget);
    expect(find.byKey(const Key('policy-points-table')), findsOneWidget);
    for (final name in ['Speeding', 'Harsh braking', 'Harsh acceleration', 'Harsh cornering', 'Phone use while driving']) {
      expect(find.text(name), findsOneWidget, reason: name);
    }
    expect(find.text('−2'), findsNWidgets(5));
    expect(find.text('−3'), findsNWidgets(3));
    expect(find.text('—'), findsNWidgets(2));
    expect(find.text('Every trip starts at 100 points.'), findsOneWidget);
    expect(nuqatiPointsPerEvent, 2);
    expect(nuqatiPointsPerExcessiveEvent, 3);
  });

  testWidgets('data and privacy policies have no points table and say who to ask', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: NuqatiPolicyPage(kind: NuqatiPolicyKind.data, language: 'en')));
    expect(find.text('Data policy'), findsOneWidget);
    expect(find.byKey(const Key('policy-points-table')), findsNothing);
    expect(find.text('What Nuqati does not keep'), findsOneWidget);
    await tester.pumpWidget(const MaterialApp(home: NuqatiPolicyPage(kind: NuqatiPolicyKind.privacy, language: 'en')));
    expect(find.text('Privacy policy'), findsOneWidget);
    expect(find.text('Your rights'), findsOneWidget);
  });

  for (final kind in NuqatiPolicyKind.values) {
    for (final language in ['en', 'ar', 'ur']) {
      testWidgets('policy ${kind.name} fits a narrow screen at a large font in $language, and every line has words', (tester) async {
        tester.view.physicalSize = const Size(320, 640);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.reset);
        final sections = nuqatiPolicySections(kind, language);
        expect(sections.length, greaterThanOrEqualTo(3));
        for (final section in sections) {
          expect(section.heading.trim(), isNotEmpty);
          expect(section.lines, isNotEmpty);
          for (final line in section.lines) {
            expect(line.trim().length, greaterThan(8), reason: line);
          }
        }
        expect(nuqatiPolicyTitle(kind, language).trim(), isNotEmpty);
        await tester.pumpWidget(MaterialApp(
            home: MediaQuery(data: const MediaQueryData(size: Size(320, 640), textScaler: TextScaler.linear(1.6)), child: NuqatiPolicyPage(kind: kind, language: language))));
        expect(tester.takeException(), isNull);
        await tester.drag(find.byType(ListView), const Offset(0, -1500));
        await tester.pump();
        expect(tester.takeException(), isNull);
      });
    }
  }

  // ---- My documents and the cleaning button (December 2026) ----

  test('documents: the list is read without trusting any field, and the state has words', () {
    final items = NuqatiDocItem.listFromJson([
      {'kind': 'licence', 'status': 'expiring', 'expires_on': '2026-12-20', 'days_left': 13, 'has_photo': true},
      {'kind': 'iqama'},
      {'status': 'valid'},
      'not a document',
    ]);
    expect(items.length, 2);
    expect(items[0].hasPhoto, isTrue);
    expect(items[1].status, 'missing');
    expect(items[1].needsAttention, isTrue);
    expect(nuqatiDocStatusText(items[0], 'en'), 'Expires in 13 days');
    expect(nuqatiDocStatusText(items[1], 'en'), 'Not added');
    expect(nuqatiDocStatusText(const NuqatiDocItem(kind: 'mvpi', status: 'expired', daysLeft: -4), 'en'), 'Expired 4 days ago');
    expect(nuqatiDocStatusText(const NuqatiDocItem(kind: 'mvpi', status: 'expiring', daysLeft: 0), 'en'), 'Expires today');
    expect(nuqatiDocStatusText(const NuqatiDocItem(kind: 'mvpi', status: 'valid', daysLeft: 200), 'en'), 'Valid');
    expect(NuqatiDocItem.listFromJson(null), isEmpty);
    for (final kind in ['mvpi', 'insurance', 'registration', 'licence', 'iqama']) {
      for (final language in ['en', 'ar', 'ur']) {
        expect(nuqatiDocKindName(kind, language).trim(), isNotEmpty);
        expect(nuqatiDocKindName(kind, language), isNot(kind));
      }
    }
  });

  testWidgets('documents page: mine and the vehicle\'s; scan only, no typed date and no photo (18 December 2026)', (tester) async {
    final pressed = <String>[];
    await tester.pumpWidget(MaterialApp(
        home: NuqatiDocumentsPage(
      language: 'en',
      plate: 'ABC 1200',
      own: const [NuqatiDocItem(kind: 'licence', status: 'valid', expiresOn: '2028-01-01', daysLeft: 390, scanOpen: false), NuqatiDocItem(kind: 'iqama')],
      vehicle: const [NuqatiDocItem(kind: 'mvpi', status: 'expired', expiresOn: '2026-11-30', daysLeft: -7), NuqatiDocItem(kind: 'insurance', scanOpen: false), NuqatiDocItem(kind: 'registration', status: 'no_date', scanOpen: false)],
      onScan: (item) => pressed.add('scan:${item.kind}'),
    )));
    expect(find.text('My digital documents'), findsOneWidget, reason: 'the owner\'s name for the page, 21 December 2026');
    // the summary: 1 of 5 valid, and what is wrong is counted
    expect(find.text('1/5'), findsOneWidget);
    expect(find.text('1 need renewing'), findsOneWidget);
    expect(find.text('1 valid'), findsOneWidget);
    expect(find.text('1 expired'), findsOneWidget);
    expect(find.text('3 to add'), findsOneWidget);
    expect(find.text('Driving licence'), findsOneWidget);
    expect(find.text('Iqama / ID'), findsOneWidget);
    expect(find.byKey(const Key('doc-scan-licence')), findsNothing, reason: 'scanned once: closed until it is about to expire');
    expect(find.byKey(const Key('doc-closed-licence')), findsOneWidget);
    expect(find.text('Scanned'), findsOneWidget, reason: 'a mark, not a sentence on every card');
    expect(find.text('2028-01-01'), findsOneWidget);
    expect(find.text('13 months left'), findsOneWidget);
    expect(find.textContaining('Expiry date'), findsNothing, reason: 'no typed date');
    expect(find.textContaining('photo'), findsNothing, reason: 'no photo button');
    await tester.tap(find.byKey(const Key('doc-scan-iqama')));
    expect(pressed, ['scan:iqama']);
    await tester.drag(find.byType(ListView), const Offset(0, -600));
    await tester.pump();
    expect(find.text('Periodic inspection (MVPI)'), findsOneWidget);
    expect(find.text('Expired'), findsOneWidget);
    expect(find.text('7 days ago'), findsOneWidget);
    expect(find.byKey(const Key('doc-scan-mvpi')), findsOneWidget, reason: 'expired: the sticker can be scanned');
    expect(find.byKey(const Key('doc-scan-insurance')), findsNothing);
    expect(find.text('From your manager'), findsOneWidget);
    expect(find.text('No date yet'), findsOneWidget);
    expect(find.text('Your manager sets the date'), findsOneWidget);
    expect(find.textContaining('These stay with the vehicle'), findsOneWidget);
    expect(find.textContaining('A scan opens again when a document is about to expire'), findsOneWidget, reason: 'said once, at the foot');
  });

  testWidgets('documents page: Scan where the server opens it, the manager\'s request shown, and the number (18 December 2026)', (tester) async {
    final pressed = <String>[];
    expect(NuqatiDocItem.listFromJson([{'kind': 'iqama', 'number': '2123456789'}]).single.number, '2123456789');
    expect(NuqatiDocItem.listFromJson([{'kind': 'iqama', 'number': ''}]).single.number, isNull);
    expect(NuqatiDocItem.listFromJson([{'kind': 'iqama', 'can_scan': false}]).single.canScan, isFalse);
    expect(NuqatiDocItem.listFromJson([{'kind': 'iqama'}]).single.canScan, isTrue, reason: 'an older server: open');
    expect(NuqatiDocItem.listFromJson([{'kind': 'insurance', 'can_scan': true}]).single.canScan, isFalse, reason: 'the manager\'s');
    await tester.pumpWidget(MaterialApp(
        home: NuqatiDocumentsPage(
      language: 'en',
      plate: 'ABC 1200',
      own: const [NuqatiDocItem(kind: 'licence', number: '1023456789'), NuqatiDocItem(kind: 'iqama', status: 'valid', rescanRequested: true)],
      vehicle: const [NuqatiDocItem(kind: 'mvpi'), NuqatiDocItem(kind: 'insurance'), NuqatiDocItem(kind: 'registration')],
      onScan: (item) => pressed.add('scan:${item.kind}'),
    )));
    expect(find.text('1023456789'), findsOneWidget);
    expect(find.byKey(const Key('doc-number-licence')), findsOneWidget);
    expect(find.byKey(const Key('doc-rescan-iqama')), findsOneWidget);
    await tester.tap(find.byKey(const Key('doc-scan-licence')));
    await tester.tap(find.byKey(const Key('doc-scan-iqama')));
    expect(pressed, ['scan:licence', 'scan:iqama']);
    await tester.drag(find.byType(ListView), const Offset(0, -600));
    await tester.pump();
    expect(find.byKey(const Key('doc-scan-mvpi')), findsOneWidget, reason: 'the sticker\'s QR code');
    expect(find.byKey(const Key('doc-scan-insurance')), findsNothing);
    expect(find.byKey(const Key('doc-scan-registration')), findsOneWidget);
  });

  test('documents: the time left in the largest unit that says it, in three languages', () {
    expect(nuqatiDocTimeLeft(null, 'en'), '');
    expect(nuqatiDocTimeLeft(0, 'en'), 'Today');
    expect(nuqatiDocTimeLeft(1, 'en'), '1 day left');
    expect(nuqatiDocTimeLeft(33, 'en'), '33 days left');
    expect(nuqatiDocTimeLeft(150, 'en'), '5 months left');
    expect(nuqatiDocTimeLeft(2146, 'en'), '5 years left');
    expect(nuqatiDocTimeLeft(-4, 'en'), '4 days ago');
    expect(nuqatiDocTimeLeft(-800, 'en'), '2 years ago');
    expect(nuqatiDocTimeLeft(0, 'ar'), 'اليوم');
    expect(nuqatiDocTimeLeft(1, 'ar'), 'باقٍ يوم واحد');
    expect(nuqatiDocTimeLeft(2, 'ar'), 'باقٍ يومان');
    expect(nuqatiDocTimeLeft(-2, 'ar'), 'منذ يومين');
    expect(nuqatiDocTimeLeft(7, 'ar'), 'باقٍ 7 أيام');
    expect(nuqatiDocTimeLeft(33, 'ar'), 'باقٍ 33 يوماً');
    expect(nuqatiDocTimeLeft(150, 'ar'), 'باقٍ 5 أشهر');
    expect(nuqatiDocTimeLeft(2146, 'ar'), 'باقٍ 5 سنوات');
    expect(nuqatiDocTimeLeft(4400, 'ar'), 'باقٍ 12 سنة');
    expect(nuqatiDocTimeLeft(150, 'ur'), '5 ماہ باقی');
    expect(nuqatiDocTimeLeft(-4, 'ur'), '4 دن پہلے');
    for (final language in ['en', 'ar', 'ur']) {
      expect(nuqatiDocsTitle(language).trim(), isNotEmpty);
      for (final status in ['missing', 'no_date', 'expired', 'expiring', 'valid']) {
        expect(nuqatiDocPillText(NuqatiDocItem(kind: 'licence', status: status), language).trim(), isNotEmpty);
      }
    }
    expect(nuqatiDocsTitle('ar'), 'وثائقي الرقمية');
  });

  testWidgets('documents page: everything valid says so in one line, and five cards fit one phone screen', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    NuqatiDocItem ok(String kind) => NuqatiDocItem(kind: kind, status: 'valid', number: '2073415800', expiresOn: '2032-11-05', daysLeft: 2146, scanOpen: false);
    await tester.pumpWidget(MaterialApp(
        home: NuqatiDocumentsPage(language: 'en', plate: '6200AXR', own: [ok('licence'), ok('iqama')], vehicle: [ok('mvpi'), ok('insurance'), ok('registration')], onScan: (_) {})));
    await tester.pumpAndSettle();
    expect(find.text('All valid'), findsOneWidget);
    expect(find.text('5/5'), findsOneWidget);
    expect(find.text('5 valid'), findsOneWidget);
    expect(find.textContaining('to add'), findsNothing);
    expect(find.text('Scanned'), findsNWidgets(4), reason: 'the insurance is the manager\'s');
    // the old page showed two and a half cards on this screen; the last card now ends above the bottom edge
    expect(tester.getBottomLeft(find.text('Vehicle registration')).dy, lessThan(844));
    expect(tester.takeException(), isNull);
  });

  testWidgets('documents page: without a vehicle it says so, and a busy page takes no press', (tester) async {
    var pressed = 0;
    await tester.pumpWidget(MaterialApp(
        home: NuqatiDocumentsPage(language: 'en', plate: '', own: const [NuqatiDocItem(kind: 'licence')], vehicle: null, busyKind: 'licence', message: 'Checked and saved.', onScan: (_) => pressed++)));
    expect(find.byKey(const Key('docs-no-vehicle')), findsOneWidget);
    expect(find.text('Checked and saved.'), findsOneWidget);
    await tester.tap(find.byKey(const Key('doc-scan-licence')), warnIfMissed: false);
    expect(pressed, 0);
  });

  for (final language in ['en', 'ar', 'ur']) {
    testWidgets('documents page and cleaning button fit a narrow screen at a large font in $language', (tester) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      const all = [NuqatiDocItem(kind: 'mvpi', status: 'expiring', expiresOn: '2026-12-20', daysLeft: 13, hasPhoto: true), NuqatiDocItem(kind: 'insurance', status: 'expired', expiresOn: '2026-11-01', daysLeft: -36, hasPhoto: true), NuqatiDocItem(kind: 'registration')];
      await tester.pumpWidget(MaterialApp(
          home: MediaQuery(
              data: const MediaQueryData(size: Size(320, 640), textScaler: TextScaler.linear(1.6)),
              child: NuqatiDocumentsPage(language: language, plate: 'ABC 1200 KSA', own: const [NuqatiDocItem(kind: 'licence', status: 'valid', expiresOn: '2028-01-01', daysLeft: 390, hasPhoto: true), NuqatiDocItem(kind: 'iqama')], vehicle: all))));
      expect(tester.takeException(), isNull);
      await tester.drag(find.byType(ListView), const Offset(0, -1200));
      await tester.pump();
      expect(tester.takeException(), isNull);
      for (final done in [false, true]) {
        await tester.pumpWidget(MaterialApp(
            home: MediaQuery(
                data: const MediaQueryData(size: Size(320, 640), textScaler: TextScaler.linear(1.6)),
                child: Directionality(textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl, child: Scaffold(body: Padding(padding: const EdgeInsets.all(14), child: NuqatiCleaningButton(language: language, done: done, photos: 4, onPressed: () {})))))));
        expect(tester.takeException(), isNull);
      }
    });
  }

  testWidgets('cleaning button: blue and pressable until today is done, then it says so and takes no press', (tester) async {
    var pressed = 0;
    Future<void> show({required bool done, bool busy = false}) => tester.pumpWidget(MaterialApp(home: Scaffold(body: NuqatiCleaningButton(language: 'en', done: done, photos: 3, busy: busy, onPressed: () => pressed++))));
    await show(done: false);
    expect(find.text('Vehicle cleaning photos'), findsOneWidget);
    await tester.tap(find.byType(NuqatiCleaningButton));
    expect(pressed, 1);
    await show(done: true);
    expect(find.text('Cleaned today ✓ · 3 photos'), findsOneWidget);
    await tester.tap(find.byType(NuqatiCleaningButton), warnIfMissed: false);
    expect(pressed, 1);
    await show(done: false, busy: true);
    await tester.tap(find.byType(NuqatiCleaningButton), warnIfMissed: false);
    expect(pressed, 1);
  });

  testWidgets('cleaning button: photos saved with no internet say so, and a press tries to send them', (tester) async {
    var pressed = 0;
    Future<void> show({required int waiting, bool done = false}) =>
        tester.pumpWidget(MaterialApp(home: Scaffold(body: NuqatiCleaningButton(language: 'en', done: done, photos: 2, waiting: waiting, onPressed: () => pressed++))));
    await show(waiting: 3);
    expect(find.text('Saved · 3 photos send when online'), findsOneWidget);
    expect(find.byIcon(Icons.cloud_upload_outlined), findsOneWidget);
    await tester.tap(find.byType(NuqatiCleaningButton));
    expect(pressed, 1);
    // once the server has them, "cleaned today" wins
    await show(waiting: 0, done: true);
    expect(find.text('Cleaned today ✓ · 2 photos'), findsOneWidget);
    expect(find.byIcon(Icons.cloud_upload_outlined), findsNothing);
    // the waiting words fit a small phone with large text in the three languages
    for (final language in ['en', 'ar', 'ur']) {
      await tester.pumpWidget(MaterialApp(
          home: MediaQuery(
              data: const MediaQueryData(size: Size(320, 640), textScaler: TextScaler.linear(1.6)),
              child: Directionality(textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl, child: Scaffold(body: Padding(padding: const EdgeInsets.all(14), child: NuqatiCleaningButton(language: language, done: false, photos: 0, waiting: 4, onPressed: () {})))))));
      expect(tester.takeException(), isNull, reason: language);
    }
  });

  // ---- Passenger accounts: the passenger home's pieces (December 2026) ----

  test('passenger account: the bus code is read from the sticker or from typing, and nothing else is a code', () {
    expect(nuqatiBusCodeFrom('NUQATI-BUS:AB2C3D'), 'AB2C3D');
    expect(nuqatiBusCodeFrom(' ab2 c3d '), 'AB2C3D');
    expect(nuqatiBusCodeFrom('ab2-c3d'), 'AB2C3D');
    for (final bad in ['', 'AB2C3', 'AB2C3D7', 'AB0C3D', 'ABIC3D', 'https://example.com', 'NUQATI-BUS:']) {
      expect(nuqatiBusCodeFrom(bad), '', reason: bad);
    }
  });

  test('passenger account: the home is read from the server answer without trusting any field to be there', () {
    final empty = NuqatiRiderHome.fromJson(<String, dynamic>{});
    expect(empty.onBoard, isFalse);
    expect(empty.hasBus, isFalse);
    expect(empty.busHasPlace, isFalse);
    final home = NuqatiRiderHome.fromJson(<String, dynamic>{
      'on_board': true, 'checked_in_at': '2026-12-06T04:10:00+00:00', 'checked_out_at': null, 'can_confirm_arrival': false, 'arrived_safe_at': null,
      'bus': {'plate_number': 'BUS 101', 'make_model': 'Toyota Coaster', 'door_number': '12', 'driver_name': 'Ali Hassan', 'driver_phone': '+966500000001',
        'position': {'latitude': 24.7, 'longitude': 46.7, 'recorded_at': '2026-12-06T04:20:00+00:00'}},
      'office_phone': '+966110000000',
    });
    expect(home.onBoard, isTrue);
    expect(home.plate, 'BUS 101');
    expect(home.driverPhone, '+966500000001');
    expect(home.busHasPlace, isTrue);
    expect(home.officePhone, '+966110000000');
    expect(home.checkedInAt, isNotNull);
    final lines = NuqatiRiderLine.listFromJson([
      {'checked_in_at': '2026-12-06T04:10:00+00:00', 'checked_out_at': '2026-12-06T04:50:00+00:00', 'plate_number': 'BUS 101', 'state': 'done'},
      {'checked_in_at': '2026-12-05T04:10:00+00:00', 'checked_out_at': '2026-12-05T04:10:00+00:00', 'plate_number': 'BUS 101', 'state': 'no_check_out'},
      {'plate_number': 'no time: skipped'},
      'not a line',
    ]);
    expect(lines.length, 2);
    expect(lines[0].checkOut, isNotEmpty);
    expect(lines[1].checkOut, '', reason: 'a boarding the system closed has no check-out time');
    expect(NuqatiRiderLine.listFromJson(null), isEmpty);
  });

  testWidgets('passenger account: the SOS circle fires only after a hold of three seconds, and letting go early cancels', (tester) async {
    var fired = 0;
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: Center(child: NuqatiSosButton(language: 'en', state: NuqatiSosState.idle, onFire: () => fired++)))));
    expect(find.text('SOS'), findsOneWidget);
    expect(find.text('Hold for 3 seconds'), findsOneWidget);
    // a tap does nothing
    await tester.tap(find.byType(NuqatiSosButton));
    await tester.pump(const Duration(seconds: 4));
    expect(fired, 0);
    // held for two seconds and released: nothing
    var gesture = await tester.startGesture(tester.getCenter(find.byType(NuqatiSosButton)));
    await tester.pump(const Duration(seconds: 2));
    await gesture.up();
    await tester.pump(const Duration(seconds: 2));
    expect(fired, 0);
    // held for three seconds: once
    gesture = await tester.startGesture(tester.getCenter(find.byType(NuqatiSosButton)));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 3100));
    expect(fired, 1);
    await tester.pump(const Duration(seconds: 2));
    expect(fired, 1, reason: 'still held: it does not fire again by itself');
    await gesture.up();
    await tester.pump();
    expect(tester.takeException(), isNull);
  });

  testWidgets('passenger account: while an SOS is being sent the circle takes no second hold, and afterwards it says it was sent', (tester) async {
    var fired = 0;
    Future<void> show(NuqatiSosState state) => tester.pumpWidget(MaterialApp(home: Scaffold(body: Center(child: NuqatiSosButton(language: 'en', state: state, onFire: () => fired++)))));
    await show(NuqatiSosState.sending);
    expect(find.text('Sending…'), findsOneWidget);
    final gesture = await tester.startGesture(tester.getCenter(find.byType(NuqatiSosButton)));
    await tester.pump(const Duration(milliseconds: 3200));
    await gesture.up();
    expect(fired, 0);
    await show(NuqatiSosState.sent);
    await tester.pump(const Duration(milliseconds: 100));
    expect(find.textContaining('Sent.'), findsOneWidget);
    await show(NuqatiSosState.failed);
    await tester.pump(const Duration(milliseconds: 100));
    expect(find.text('Hold for 3 seconds'), findsOneWidget, reason: 'after a failure the circle is ready again');
  });

  testWidgets('passenger account: not on a bus offers scan and type; on a bus offers check out; after it, "I arrived safely"', (tester) async {
    final pressed = <String>[];
    Future<void> show(NuqatiRiderHome home, {bool busy = false}) => tester.pumpWidget(MaterialApp(
        home: Scaffold(body: SingleChildScrollView(child: NuqatiRiderBoardCard(home: home, language: 'en', busy: busy,
            onScan: () => pressed.add('scan'), onType: () => pressed.add('type'), onCheckOut: () => pressed.add('out'), onArrived: () => pressed.add('arrived'))))));
    await show(const NuqatiRiderHome());
    expect(find.text('Not on a bus'), findsOneWidget);
    expect(find.byKey(const Key('rider-check-out')), findsNothing);
    await tester.tap(find.byKey(const Key('rider-scan')));
    await tester.tap(find.byKey(const Key('rider-type')));
    expect(pressed, ['scan', 'type']);
    await show(NuqatiRiderHome(onBoard: true, plate: 'BUS 101', door: '12', checkedInAt: DateTime(2026, 12, 6, 7, 5)));
    expect(find.text('On the bus'), findsOneWidget);
    expect(find.textContaining('BUS 101 · 12 · since 07:05'), findsOneWidget);
    expect(find.byKey(const Key('rider-scan')), findsNothing);
    await tester.tap(find.byKey(const Key('rider-check-out')));
    expect(pressed.last, 'out');
    await show(const NuqatiRiderHome(plate: 'BUS 101', canConfirmArrival: true));
    await tester.tap(find.byKey(const Key('rider-arrived')));
    expect(pressed.last, 'arrived');
    await show(const NuqatiRiderHome(plate: 'BUS 101', arrivedSafe: true));
    expect(find.byKey(const Key('rider-arrived')), findsNothing);
    expect(find.byKey(const Key('rider-arrived-done')), findsOneWidget);
    // busy: no button takes a press
    pressed.clear();
    await show(const NuqatiRiderHome(), busy: true);
    await tester.tap(find.byKey(const Key('rider-scan')), warnIfMissed: false);
    expect(pressed, isEmpty);
  });

  testWidgets('passenger account: my bus shows the bus, the map button only with a place, and a call button only with a number', (tester) async {
    final pressed = <String>[];
    Future<void> show(NuqatiRiderHome home) => tester.pumpWidget(MaterialApp(
        home: Scaffold(body: SingleChildScrollView(child: NuqatiRiderBusCard(home: home, language: 'en',
            onMap: () => pressed.add('map'), onCallDriver: () => pressed.add('driver'), onCallOffice: () => pressed.add('office'))))));
    await show(const NuqatiRiderHome());
    expect(find.byKey(const Key('rider-no-bus')), findsOneWidget);
    expect(find.byKey(const Key('rider-map')), findsNothing);
    await tester.tap(find.byKey(const Key('rider-call-driver')), warnIfMissed: false);
    await tester.tap(find.byKey(const Key('rider-call-office')), warnIfMissed: false);
    expect(pressed, isEmpty, reason: 'no numbers: the buttons are off');
    await show(NuqatiRiderHome(onBoard: true, plate: 'BUS 101', model: 'Toyota Coaster', driverName: 'Ali Hassan', driverPhone: '+966500000001', officePhone: '+966110000000',
        busLatitude: 24.7, busLongitude: 46.7, busSeenAt: DateTime(2026, 12, 6, 7, 20)));
    expect(find.text('My bus'), findsOneWidget);
    expect(find.text('Ali Hassan'), findsOneWidget);
    expect(find.textContaining('seen at 07:20'), findsOneWidget);
    await tester.tap(find.byKey(const Key('rider-map')));
    await tester.tap(find.byKey(const Key('rider-call-driver')));
    await tester.tap(find.byKey(const Key('rider-call-office')));
    expect(pressed, ['map', 'driver', 'office']);
  });

  for (final language in ['en', 'ar', 'ur']) {
    for (final width in [320.0, 390.0]) {
      testWidgets('passenger account: the whole home fits $language ${width.toInt()} wide at a large font', (tester) async {
        tester.view.physicalSize = Size(width, 760);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.reset);
        final home = NuqatiRiderHome(onBoard: false, plate: 'BUS 1010 KSA', door: 'D-12', model: 'Toyota Coaster 30 seats', driverName: 'Mohammed Abdulrahman Al-Qahtani',
            driverPhone: '+966500000001', officePhone: '+966110000000', busLatitude: 24.7, busLongitude: 46.7, busSeenAt: DateTime(2026, 12, 6, 7, 20), canConfirmArrival: true);
        final lines = NuqatiRiderLine.listFromJson([
          for (var day = 1; day <= 6; day++) {'checked_in_at': '2026-12-0${day}T04:10:00+00:00', 'checked_out_at': '2026-12-0${day}T04:50:00+00:00', 'plate_number': 'BUS 1010 KSA', 'state': day == 6 ? 'no_check_out' : 'done'},
        ]);
        await tester.pumpWidget(MaterialApp(
            home: MediaQuery(
                data: MediaQueryData(size: Size(width, 760), textScaler: const TextScaler.linear(1.6)),
                child: Directionality(
                    textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl,
                    child: Scaffold(
                        body: ListView(padding: const EdgeInsets.all(14), children: [
                      Center(child: NuqatiSosButton(language: language, state: NuqatiSosState.idle, onFire: () {}, diameter: 164)),
                      NuqatiRiderBoardCard(home: home, language: language, busy: false),
                      NuqatiRiderBusCard(home: home, language: language),
                      NuqatiRiderAttendanceCard(language: language, month: '2026-12', days: 6, lines: lines),
                    ]))))));
        expect(tester.takeException(), isNull);
        await tester.drag(find.byType(ListView), const Offset(0, -900));
        await tester.pump();
        expect(tester.takeException(), isNull);
      });
    }
  }

  testWidgets('passenger account: my attendance says the days and rides, marks a ride without a check-out, and says when there are none', (tester) async {
    Future<void> show(List<NuqatiRiderLine> lines, {int days = 0, String problem = ''}) => tester.pumpWidget(MaterialApp(
        home: Scaffold(body: SingleChildScrollView(child: NuqatiRiderAttendanceCard(language: 'en', month: '2026-12', days: days, lines: lines, problem: problem)))));
    await show(const <NuqatiRiderLine>[]);
    expect(find.byKey(const Key('rider-no-lines')), findsOneWidget);
    await show(const [
      NuqatiRiderLine(day: '2026-12-06', plate: 'BUS 101', checkIn: '07:05', checkOut: '07:45', state: 'done'),
      NuqatiRiderLine(day: '2026-12-05', plate: 'BUS 101', checkIn: '07:02', checkOut: '', state: 'no_check_out'),
      NuqatiRiderLine(day: '2026-12-06', plate: 'BUS 202', checkIn: '16:00', checkOut: '', state: 'on_board'),
    ], days: 2);
    expect(find.text('2 days · 3 rides'), findsOneWidget);
    expect(find.text('07:05 → 07:45'), findsOneWidget);
    expect(find.text('07:02 → ?'), findsOneWidget);
    expect(find.text('16:00 → now'), findsOneWidget);
    await show(const <NuqatiRiderLine>[], problem: 'No internet connection. Try again.');
    expect(find.text('No internet connection. Try again.'), findsOneWidget);
    expect(find.byKey(const Key('rider-no-lines')), findsNothing);
  });

  // ---- December 2026: a driver's password, an inactive account, and the document reminder on Home ----

  test('a driver password is 8 or more with letters and numbers', () {
    for (final good in ['riyadh26', 'A1b2c3d4', 'سائق2026xx', 'pass#2026', '${'x' * 127}1']) {
      expect(nuqatiDriverPasswordOk(good), isTrue, reason: good);
    }
    for (final bad in ['', 'short1', 'abcdefgh', '12345678', '${'x' * 128}1']) {
      expect(nuqatiDriverPasswordOk(bad), isFalse, reason: bad);
    }
    expect(nuqatiDriverPasswordRule('en'), contains('8'));
    expect(nuqatiDriverPasswordRule('ar'), isNot(nuqatiDriverPasswordRule('en')));
  });

  test('only an answer that says the account is inactive lets a trip be closed for sign-out', () {
    expect(nuqatiAccountInactiveAnswer(403, 'Driver disabled or invalid'), isTrue);
    expect(nuqatiAccountInactiveAnswer(403, 'Driver inactive'), isTrue);
    expect(nuqatiAccountInactiveAnswer(403, 'Company access denied'), isFalse);
    expect(nuqatiAccountInactiveAnswer(401, 'Driver disabled or invalid'), isFalse);
    expect(nuqatiAccountInactiveAnswer(500, ''), isFalse);
  });

  test('the documents to act on: expired first, then the soonest; valid, missing and undated ones are left out', () {
    const own = [NuqatiDocItem(kind: 'licence', status: 'expiring', daysLeft: 12), NuqatiDocItem(kind: 'iqama', status: 'valid', daysLeft: 300)];
    const vehicle = [NuqatiDocItem(kind: 'mvpi', status: 'expired', daysLeft: -4), NuqatiDocItem(kind: 'insurance', status: 'missing'), NuqatiDocItem(kind: 'registration', status: 'no_date')];
    expect(nuqatiDocsDue(own, vehicle).map((d) => d.kind).toList(), ['mvpi', 'licence']);
    expect(nuqatiDocsDue(own, null).map((d) => d.kind).toList(), ['licence']);
    expect(nuqatiDocsDue(const <NuqatiDocItem>[], null), isEmpty);
    expect(nuqatiDocsDue(const <NuqatiDocItem>[], const [NuqatiDocItem(kind: 'insurance', status: 'expired', daysLeft: -2)]), isEmpty, reason: 'the manager renews it');
  });

  testWidgets('the document reminder names the most urgent document, counts the rest, and opens My documents', (tester) async {
    var opened = 0;
    Future<void> show(List<NuqatiDocItem> items, {String language = 'en', double width = 360}) async {
      tester.view.physicalSize = Size(width, 700);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(MaterialApp(home: Scaffold(body: Padding(padding: const EdgeInsets.all(16), child: NuqatiDocumentReminder(language: language, items: items, onTap: () => opened++)))));
    }

    const items = [NuqatiDocItem(kind: 'mvpi', status: 'expired', daysLeft: -4), NuqatiDocItem(kind: 'licence', status: 'expiring', daysLeft: 12)];
    await show(items);
    expect(find.text('Periodic inspection (MVPI): Expired 4 days ago'), findsOneWidget);
    expect(find.text('and 1 more. Tap to open My digital documents.'), findsOneWidget);
    await tester.tap(find.byType(NuqatiDocumentReminder));
    expect(opened, 1);
    await show(const [NuqatiDocItem(kind: 'licence', status: 'expiring', daysLeft: 0)]);
    expect(find.text('Driving licence: Expires today'), findsOneWidget);
    expect(find.text('Tap to open My digital documents.'), findsOneWidget);
    await show(const <NuqatiDocItem>[]);
    expect(find.byIcon(Icons.assignment_late_outlined), findsNothing);
    for (final language in ['en', 'ar', 'ur']) {
      await show(items, language: language, width: 320);
      expect(tester.takeException(), isNull, reason: '$language at 320 wide');
    }
  });

  // ---- December 2026: the app tour takes the driver around ----

  test('the tour visits Home, the pull-down, Driving and Settings, and ends on Home; every step has three languages', () {
    final pages = nuqatiTourSteps.map((step) => step.page).toList();
    expect(pages.first, NuqatiTourPage.home);
    expect(pages.last, NuqatiTourPage.home);
    expect(pages.toSet(), NuqatiTourPage.values.toSet(), reason: 'it goes to every page');
    for (final step in [...nuqatiTourSteps, ...nuqatiPassengerTourSteps]) {
      expect(step.title.length, 3);
      expect(step.body.length, 3);
      expect(step.title.every((text) => text.trim().isNotEmpty) && step.body.every((text) => text.trim().isNotEmpty), isTrue);
    }
    expect(nuqatiPassengerTourSteps.every((step) => step.page == NuqatiTourPage.home), isTrue, reason: 'a passenger has one page');
    for (final page in NuqatiTourPage.values) {
      expect(nuqatiTourPageName(page).length, 3);
    }
  });

  testWidgets('each step tells the app which page to open; skipping or finishing brings the driver back to Home', (tester) async {
    final visited = <NuqatiTourPage>[];
    Future<void> open({bool passenger = false, String language = 'en', double width = 390}) async {
      tester.view.physicalSize = Size(width, 760);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      visited.clear();
      await tester.pumpWidget(MaterialApp(home: Scaffold(body: Builder(builder: (context) => Center(
          child: ElevatedButton(onPressed: () => nuqatiShowTour(context, language, onPage: visited.add, passenger: passenger), child: const Text('tour')))))));
      await tester.tap(find.text('tour'));
      await tester.pumpAndSettle();
    }

    await open();
    expect(find.text('Welcome to Nuqati'), findsOneWidget);
    expect(find.text('Home · 1/${nuqatiTourSteps.length}'), findsOneWidget);
    for (var i = 1; i < nuqatiTourSteps.length; i++) {
      await tester.tap(find.text('Next'));
      await tester.pumpAndSettle();
    }
    expect(find.text('That is the tour'), findsOneWidget);
    await tester.tap(find.text('Done'));
    await tester.pumpAndSettle();
    expect(visited, [...nuqatiTourSteps.map((step) => step.page), NuqatiTourPage.home]);
    expect(find.text('That is the tour'), findsNothing);

    // Back goes to the page of the step before; Skip ends on Home
    await open();
    for (var i = 0; i < 5; i++) {
      await tester.tap(find.text('Next'));
      await tester.pumpAndSettle();
    }
    expect(find.text('Driving · 6/${nuqatiTourSteps.length}'), findsOneWidget);
    await tester.tap(find.text('Back'));
    await tester.pumpAndSettle();
    expect(visited.last, NuqatiTourPage.shortcuts);
    await tester.tap(find.text('Skip'));
    await tester.pumpAndSettle();
    expect(visited.last, NuqatiTourPage.home);

    // a passenger's tour stays on the one page
    await open(passenger: true);
    expect(find.text('A short tour of your passenger page.'), findsOneWidget);
    await tester.tap(find.text('Next'));
    await tester.pumpAndSettle();
    expect(find.text('The SOS circle'), findsOneWidget);
    await tester.tap(find.text('Skip'));
    await tester.pumpAndSettle();
    expect(visited.toSet(), {NuqatiTourPage.home});

    // every step fits a small phone in each language
    for (final language in ['en', 'ar', 'ur']) {
      await open(language: language, width: 320);
      for (var i = 1; i < nuqatiTourSteps.length; i++) {
        expect(tester.takeException(), isNull, reason: '$language step $i at 320 wide');
        await tester.tap(find.byType(FilledButton));
        await tester.pumpAndSettle();
      }
      expect(tester.takeException(), isNull, reason: '$language last step at 320 wide');
      await tester.tap(find.byType(FilledButton));
      await tester.pumpAndSettle();
    }
  });

  // ---- errors: reported for support, said politely (nuqati_network.dart, NuqatiPoliteErrorBox) ----
  group('errors are reported and said politely', () {
    test('what could name a person or a place is replaced before a report leaves the phone', () {
      final clean = nuqatiScrubErrorText(
          'Exception: driver 2345678901 at 24.713612, 46.675301 mail sara@example.com GET https://nuqati.al-riadah.sa/api/v1/mobile/me?token=abc Bearer abc.def-123 line 4510');
      for (final secret in ['2345678901', '24.713612', '46.675301', 'sara@example.com', 'token=abc', 'abc.def-123']) {
        expect(clean.contains(secret), isFalse, reason: secret);
      }
      expect(clean, contains('<number>'));
      expect(clean, contains('<email>'));
      expect(clean, contains('https://nuqati.al-riadah.sa/api/v1/mobile/me'));
      expect(clean, contains('line 4510'), reason: 'a line number is what support needs');
      expect(nuqatiScrubErrorText('x' * 900).length, 400);
    });

    test('a reference is E- and six characters that cannot be mistaken', () {
      final reference = nuqatiNewErrorReference(math.Random(7));
      expect(RegExp(r'^E-[23456789ABCDEFGHJKMNPQRSTVWXYZ]{6}$').hasMatch(reference), isTrue, reason: reference);
    });

    test('an error is queued once, counted when it repeats, and a network failure is not reported', () async {
      final reporter = NuqatiErrorReporter();
      final sent = <List<Map<String, dynamic>>>[];
      var accept = false;
      reporter.sender = (batch) async {
        sent.add(batch);
        return accept;
      };
      expect(reporter.capture(const SocketException('offline'), StackTrace.current), isNull);
      expect(reporter.capture(TimeoutException('slow'), StackTrace.current), isNull);
      expect(reporter.queue, isEmpty);
      final trace = StackTrace.current;
      final first = reporter.capture(StateError('boom 2345678901'), trace, kind: 'flutter');
      final again = reporter.capture(StateError('boom 2345678901'), trace, kind: 'flutter');
      expect(first, isNotNull);
      expect(again, first, reason: 'the same error keeps its reference');
      expect(reporter.queue.length, 1);
      expect(reporter.queue.single['count'], 2);
      expect('${reporter.queue.single['message']}'.contains('2345678901'), isFalse);
      expect(reporter.queue.single['app'], 'driver');
      final other = reporter.capture(ArgumentError('other'), trace);
      expect(other, isNot(first));
      await reporter.flush();
      expect(reporter.queue.length, 2, reason: 'the server did not take them: they wait');
      accept = true;
      await reporter.flush();
      expect(reporter.queue, isEmpty);
      expect(sent.last.map((r) => r['reference']).toSet(), {first, other});
      await reporter.flush();
      expect(sent.length, greaterThanOrEqualTo(2));
    });

    test('the person is told politely, in three languages, with the reference', () {
      expect(nuqatiUserMessage('en', const SocketException('x')), contains('No internet'));
      expect(nuqatiUserMessage('ar', const SocketException('x')), contains('الإنترنت'));
      expect(nuqatiUserMessage('en', TimeoutException('x')), contains('too long'));
      expect(nuqatiUserMessage('en', StateError('The odometer is lower')), 'The odometer is lower');
      final said = nuqatiUserMessage('en', ArgumentError('index 5'), StackTrace.current);
      expect(said, contains('Sorry, something went wrong'));
      expect(said, contains('support team'));
      expect(RegExp(r'Reference: E-[23456789ABCDEFGHJKMNPQRSTVWXYZ]{6}$').hasMatch(said), isTrue, reason: said);
      expect(said.contains('ArgumentError'), isFalse, reason: 'the raw error is for support, not for the driver');
      expect({for (final language in ['en', 'ar', 'ur']) nuqatiPoliteErrorText(language, 'E-7KQ2M9')}.length, 3);
      expect(nuqatiPoliteErrorText('en', null).contains('Reference'), isFalse);
    });

    testWidgets('the polite box replaces a failed part of a screen and fits a small space with large text', (tester) async {
      for (final size in [const Size(280, 220), const Size(400, 700)]) {
        for (final scale in [1.0, 2.0]) {
          tester.view.physicalSize = size;
          tester.view.devicePixelRatio = 1.0;
          addTearDown(tester.view.reset);
          await tester.pumpWidget(MediaQuery(
            data: MediaQueryData(size: size, textScaler: TextScaler.linear(scale)),
            child: const NuqatiPoliteErrorBox(reference: 'E-7KQ2M9'),
          ));
          expect(tester.takeException(), isNull, reason: '$size x$scale');
          expect(find.byKey(const Key('polite-error-box')), findsOneWidget);
          expect(find.textContaining('E-7KQ2M9'), findsOneWidget);
          expect(find.textContaining('support team'), findsOneWidget);
        }
      }
      await tester.pumpWidget(const NuqatiPoliteErrorBox());
      expect(find.byKey(const Key('polite-error-reference')), findsNothing);
    });
  });

  testWidgets('Arabic and Urdu turn the whole app right to left, pages and dialogs alike (18 December 2026)', (tester) async {
    TextDirection? page;
    TextDirection? dialog;
    addTearDown(() => nuqatiAppLanguage.value = 'en');
    await tester.pumpWidget(MaterialApp(
      builder: nuqatiAppShell,
      home: Builder(builder: (context) {
        page = Directionality.of(context);
        return Scaffold(
            body: TextButton(
                onPressed: () => showDialog<void>(context: context, builder: (inner) {
                      dialog = Directionality.of(inner);
                      return const AlertDialog(content: Text('x'));
                    }),
                child: const Text('open')));
      }),
    ));
    expect(page, TextDirection.ltr);
    nuqatiAppLanguage.value = 'ar';
    await tester.pump();
    expect(page, TextDirection.rtl);
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    expect(dialog, TextDirection.rtl);
    expect(nuqatiDirectionOf('ur'), TextDirection.rtl);
    expect(nuqatiDirectionOf('en'), TextDirection.ltr);
  });
}
