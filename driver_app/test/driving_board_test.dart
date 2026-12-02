// Renders the Driving page (NuqatiDrivingBoard in nuqati_adaptive.dart) on many screen sizes and system font sizes, in English, Arabic and
// Urdu, the way the app places it (between a top bar and the bottom tabs), and fails on any overflow. On a normal phone the whole page must
// be visible without scrolling; on a very small phone or with the largest fonts it may scroll, and then the notes at the bottom must be
// reachable. Run by CI (ci-flutter.yml, job "Driver app analyze"): `flutter test test/driving_board_test.dart`.
//
// The test font in flutter_test (Ahem) draws every character as a full-size square, which is wider than any real font, so passing here
// is a conservative result.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';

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
}
