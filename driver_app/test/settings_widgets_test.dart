// The pieces of the redesigned Settings tab (nuqati_adaptive.dart, nuqati_driver_help.dart): the profile card, the language bar, the switch
// with its hidden explanation, the action rows and the pull-down panel. Rendered on many screen sizes and system font sizes in English,
// Arabic and Urdu; any overflow fails the test. Run by CI (ci-flutter.yml): `flutter test test/settings_widgets_test.dart`.
//
// The test font in flutter_test (Ahem) draws every character as a full-size square, which is wider than any real font, so passing here
// is a conservative result.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';
import 'package:nuqati_driver/nuqati_driver_help.dart';

const navy = Color(0xff0b1c30);
const blue = Color(0xff17334d);

const screens = <Size>[Size(280, 500), Size(320, 568), Size(360, 640), Size(375, 667), Size(393, 852), Size(430, 932), Size(852, 393), Size(820, 1180)];
const fontScales = <double>[0.85, 1.0, 1.35, 2.0];

class Words {
  const Words(this.direction, this.name, this.company, this.profileLabels, this.explanation);
  final TextDirection direction;
  final String name;
  final String company;
  final List<String> profileLabels;
  final String explanation;
}

const languages = <String, Words>{
  'en': Words(TextDirection.ltr, 'Abdulrahman', '1 - حلول الريادة', ['Iqama / Saudi ID', 'Phone', 'Company'],
      'Optional: while Nuqati is open, warn above 30 km/h if another app may be using a camera. No photos, calls or audio are accessed. Camera use is not proof of a video call.'),
  'ar': Words(TextDirection.rtl, 'عبد الرحمن بن محمد العتيبي', '1 - حلول الريادة للنقل والخدمات اللوجستية المحدودة', ['الإقامة / الهوية', 'الهاتف', 'الشركة'],
      'اختياري: أثناء فتح نقاطي، التنبيه عند سرعة تتجاوز 30 كم/س مع احتمال استخدام تطبيق آخر للكاميرا. لا يتم الوصول إلى الصور أو المكالمات أو الصوت.'),
  'ur': Words(TextDirection.rtl, 'عبدالرحمن محمد', 'ریادہ سلوشنز برائے نقل و حمل', ['اقامہ / قومی شناختی نمبر', 'فون', 'کمپنی'],
      'اختیاری: جب نقاطی کھلی ہو تو 30 کلومیٹر فی گھنٹہ سے اوپر خبردار کریں اگر کوئی اور ایپ کیمرا استعمال کر رہی ہو۔'),
};

Future<void> pumpScreen(
  WidgetTester tester, {
  required Size size,
  required double fontScale,
  required TextDirection direction,
  required Widget child,
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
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
          body: ListView(padding: EdgeInsets.symmetric(horizontal: side, vertical: 12), children: [child]),
        ),
      ),
    ),
  );
  await tester.pump();
}

Widget card(List<Widget> children) => Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      decoration: BoxDecoration(color: blue.withOpacity(.9), borderRadius: BorderRadius.circular(22)),
      child: Material(type: MaterialType.transparency, child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children)),
    );

void main() {
  group('profile card', () {
    for (final entry in languages.entries) {
      for (final size in screens) {
        for (final scale in fontScales) {
          testWidgets('${entry.key} ${size.width.toInt()}x${size.height.toInt()} font $scale', (tester) async {
            final words = entry.value;
            await pumpScreen(
              tester,
              size: size,
              fontScale: scale,
              direction: words.direction,
              child: NuqatiProfileCard(
                name: words.name,
                title: 'Driver',
                rows: [
                  NuqatiProfileRow(icon: Icons.badge_outlined, label: words.profileLabels[0], value: '••••1234', ltr: true),
                  NuqatiProfileRow(icon: Icons.phone_outlined, label: words.profileLabels[1], value: '+966 50 123 4567', ltr: true),
                  NuqatiProfileRow(icon: Icons.business, label: words.profileLabels[2], value: words.company),
                ],
              ),
            );
            expect(tester.takeException(), isNull);
            expect(find.text(words.name), findsOneWidget);
            expect(find.text('••••1234'), findsOneWidget);
            // everything stays inside the screen's width
            final box = tester.getRect(find.byType(NuqatiProfileCard));
            expect(box.left, greaterThanOrEqualTo(0));
            expect(box.right, lessThanOrEqualTo(size.width + 0.5));
          });
        }
      }
    }

    test('the avatar shows the first letter of the name', () {
      expect(NuqatiProfileCard.initialOf('Abdulrahman'), 'A');
      expect(NuqatiProfileCard.initialOf('  abdulrahman'), 'A');
      expect(NuqatiProfileCard.initialOf('عبد الرحمن'), 'ع');
      expect(NuqatiProfileCard.initialOf(''), '•');
    });
  });

  group('language bar', () {
    for (final size in screens) {
      for (final scale in fontScales) {
        testWidgets('${size.width.toInt()}x${size.height.toInt()} font $scale: each word on one line inside its segment', (tester) async {
          await pumpScreen(
            tester,
            size: size,
            fontScale: scale,
            direction: TextDirection.ltr,
            child: card([NuqatiSegmented(labels: const ['English', 'العربية', 'اردو'], selected: 0, onSelected: (_) {})]),
          );
          expect(tester.takeException(), isNull);
          final segment = tester.getRect(find.byKey(const ValueKey('nuqati-segment-0')));
          final word = tester.getRect(find.text('English'));
          expect(word.left, greaterThanOrEqualTo(segment.left - 0.5), reason: '"English" stays inside its segment');
          expect(word.right, lessThanOrEqualTo(segment.right + 0.5));
          // one line: never taller than one line of the largest size it can have
          expect(word.height, lessThan(16 * 1.35 * 1.6), reason: '"English" is not broken over two lines');
          // the three segments are equally wide
          final widths = [for (var i = 0; i < 3; i++) tester.getSize(find.byKey(ValueKey('nuqati-segment-$i'))).width];
          expect(widths[0], closeTo(widths[1], 0.5));
          expect(widths[1], closeTo(widths[2], 0.5));
        });
      }
    }

    testWidgets('pressing a word chooses it, and the order is the same in an Arabic screen', (tester) async {
      int? chosen;
      await pumpScreen(
        tester,
        size: const Size(393, 852),
        fontScale: 1.0,
        direction: TextDirection.rtl,
        child: card([NuqatiSegmented(labels: const ['English', 'العربية', 'اردو'], selected: 1, onSelected: (i) => chosen = i)]),
      );
      final english = tester.getCenter(find.byKey(const ValueKey('nuqati-segment-0')));
      final urdu = tester.getCenter(find.byKey(const ValueKey('nuqati-segment-2')));
      expect(english.dx, lessThan(urdu.dx), reason: 'English first from the left, whatever the language of the screen');
      await tester.tap(find.byKey(const ValueKey('nuqati-segment-2')));
      expect(chosen, 2);
      await tester.tap(find.byKey(const ValueKey('nuqati-segment-0')));
      expect(chosen, 0);
    });
  });

  group('switch with a hidden explanation', () {
    testWidgets('the explanation is hidden, shown by the i, and goes away again by itself', (tester) async {
      var value = true;
      await pumpScreen(
        tester,
        size: const Size(393, 852),
        fontScale: 1.0,
        direction: TextDirection.ltr,
        child: StatefulBuilder(
          builder: (context, setState) => card([
            NuqatiSwitchRow(
              icon: Icons.photo_camera_outlined,
              title: 'Camera activity safety warning',
              description: languages['en']!.explanation,
              value: value,
              onChanged: (v) => setState(() => value = v),
              showLabel: 'Show details',
              hideLabel: 'Hide details',
            ),
          ]),
        ),
      );
      expect(find.text(languages['en']!.explanation), findsNothing, reason: 'hidden by default');
      expect(find.text('Camera activity safety warning'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('nuqati-switch-info')));
      await tester.pumpAndSettle();
      expect(find.text(languages['en']!.explanation), findsOneWidget, reason: 'shown after the i is pressed');
      expect(find.byIcon(Icons.close), findsOneWidget, reason: 'the i became a cross');

      await tester.pump(const Duration(seconds: 9));
      await tester.pumpAndSettle();
      expect(find.text(languages['en']!.explanation), findsNothing, reason: 'gone by itself after 8 seconds');
      expect(find.byIcon(Icons.info_outline), findsOneWidget);

      // pressed twice: shown, then hidden at once
      await tester.tap(find.byKey(const ValueKey('nuqati-switch-info')));
      await tester.pumpAndSettle();
      expect(find.text(languages['en']!.explanation), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('nuqati-switch-info')));
      await tester.pumpAndSettle();
      expect(find.text(languages['en']!.explanation), findsNothing);

      // the switch itself still works
      await tester.tap(find.byType(Switch));
      await tester.pump();
      expect(value, isFalse);
      await tester.pumpWidget(const SizedBox());
    });

    for (final entry in languages.entries) {
      for (final size in screens) {
        for (final scale in fontScales) {
          testWidgets('${entry.key} ${size.width.toInt()}x${size.height.toInt()} font $scale: closed and open without overflow', (tester) async {
            final words = entry.value;
            await pumpScreen(
              tester,
              size: size,
              fontScale: scale,
              direction: words.direction,
              child: card([
                NuqatiSwitchRow(
                  icon: Icons.notifications_active_outlined,
                  title: entry.key == 'en' ? 'Driving safety notifications' : words.name,
                  description: words.explanation,
                  value: true,
                  onChanged: (_) {},
                  showLabel: 'Show details',
                  hideLabel: 'Hide details',
                ),
                NuqatiActionTile(icon: Icons.lock_outline, title: words.company, onTap: () {}),
              ]),
            );
            expect(tester.takeException(), isNull);
            await tester.tap(find.byKey(const ValueKey('nuqati-switch-info')));
            await tester.pumpAndSettle();
            expect(tester.takeException(), isNull);
            expect(find.text(words.explanation), findsOneWidget);
            await tester.pumpWidget(const SizedBox());
          });
        }
      }
    }
  });

  group('action rows', () {
    testWidgets('a row can be pressed and shows its arrow the right way round', (tester) async {
      var pressed = 0;
      await pumpScreen(
        tester,
        size: const Size(393, 852),
        fontScale: 1.0,
        direction: TextDirection.ltr,
        child: card([NuqatiActionTile(icon: Icons.verified_user_outlined, title: 'Check tracking permissions', onTap: () => pressed++)]),
      );
      expect(find.byIcon(Icons.chevron_right), findsOneWidget);
      await tester.tap(find.text('Check tracking permissions'));
      expect(pressed, 1);
      await pumpScreen(
        tester,
        size: const Size(393, 852),
        fontScale: 1.0,
        direction: TextDirection.rtl,
        child: card([NuqatiActionTile(icon: Icons.verified_user_outlined, title: 'فحص صلاحيات التتبع', onTap: () => pressed++)]),
      );
      expect(find.byIcon(Icons.chevron_left), findsOneWidget);
    });
  });

  group('the vehicle buttons are hidden until the list is pulled down', () {
    Widget screenWith(bool open, ValueChanged<bool> onChanged, VoidCallback onToggle) => MaterialApp(
          home: Scaffold(
            backgroundColor: navy,
            body: NuqatiPullRevealHost(
              reveal: NuqatiPullReveal(),
              open: open,
              onChanged: onChanged,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(18),
                children: [
                  NuqatiShortcutsPanel(
                    open: open,
                    language: 'en',
                    unread: 0,
                    handleLabel: 'My vehicle',
                    onToggle: onToggle,
                    children: const [Text('Vehicle handover'), Text('Periodic maintenance')],
                  ),
                  const SizedBox(height: 120, child: Text('Profile')),
                ],
              ),
            ),
          ),
        );

    testWidgets('closed: only the handle (with the words "My vehicle") shows; the two buttons are not on the screen', (tester) async {
      await tester.pumpWidget(screenWith(false, (_) {}, () {}));
      expect(find.text('My vehicle'), findsOneWidget);
      expect(find.text('Vehicle handover'), findsNothing);
      expect(find.text('Periodic maintenance'), findsNothing);
      expect(find.text('Messages · My vehicle · My awards'), findsNothing, reason: 'the Settings handle has its own short label');
      expect(find.byKey(const ValueKey('nuqati-shortcuts-unread')), findsNothing);
    });

    testWidgets('open: both buttons show', (tester) async {
      await tester.pumpWidget(screenWith(true, (_) {}, () {}));
      await tester.pumpAndSettle();
      expect(find.text('Vehicle handover'), findsOneWidget);
      expect(find.text('Periodic maintenance'), findsOneWidget);
    });

    testWidgets('pulling the short list down (as on Android, which does not bounce) asks to open it, even though the list is shorter than the screen', (tester) async {
      bool? asked;
      await tester.pumpWidget(screenWith(false, (v) => asked = v, () {}));
      await tester.drag(find.byType(ListView), const Offset(0, 200));
      await tester.pump();
      expect(asked, isTrue);
    });

    testWidgets('pressing the handle opens it too', (tester) async {
      var toggled = 0;
      await tester.pumpWidget(screenWith(false, (_) {}, () => toggled++));
      await tester.tap(find.byKey(const ValueKey('nuqati-shortcuts-handle')));
      expect(toggled, 1);
    });
  });

  // The website links (privacy policy, terms of use) under the sign-in form, on the passenger page and in Settings.
  group('website links', () {
    test('the address follows the app language; Urdu opens the English page', () {
      const origin = 'https://nuqati.al-riadah.sa';
      expect(nuqatiPublicPageUrl(origin, NuqatiPublicPage.privacy, 'en'), 'https://nuqati.al-riadah.sa/privacy-policy/en/');
      expect(nuqatiPublicPageUrl(origin, NuqatiPublicPage.privacy, 'ar'), 'https://nuqati.al-riadah.sa/privacy-policy/ar/');
      expect(nuqatiPublicPageUrl(origin, NuqatiPublicPage.privacy, 'ur'), 'https://nuqati.al-riadah.sa/privacy-policy/en/');
      expect(nuqatiPublicPageUrl(origin, NuqatiPublicPage.terms, 'en'), 'https://nuqati.al-riadah.sa/terms/en/');
      expect(nuqatiPublicPageUrl(origin, NuqatiPublicPage.terms, 'ar'), 'https://nuqati.al-riadah.sa/terms/ar/');
      expect(nuqatiPublicPageUrl('$origin/', NuqatiPublicPage.terms, 'ar'), 'https://nuqati.al-riadah.sa/terms/ar/', reason: 'no double slash');
    });

    test('the words in the three languages, and the longer Settings words for the full policy', () {
      expect(nuqatiPublicPageTitle(NuqatiPublicPage.privacy, 'en'), 'Privacy policy');
      expect(nuqatiPublicPageTitle(NuqatiPublicPage.privacy, 'ar'), 'سياسة الخصوصية');
      expect(nuqatiPublicPageTitle(NuqatiPublicPage.terms, 'en'), 'Terms of use');
      expect(nuqatiPublicPageTitle(NuqatiPublicPage.terms, 'ar'), 'شروط الاستخدام');
      expect(nuqatiPublicPageTitle(NuqatiPublicPage.terms, 'ur'), 'استعمال کی شرائط');
      expect(nuqatiPublicPageTitle(NuqatiPublicPage.privacy, 'en', full: true), 'Full privacy policy');
      expect(nuqatiPublicPageTitle(NuqatiPublicPage.privacy, 'ar', full: true), 'سياسة الخصوصية الكاملة');
      expect(nuqatiPublicPageTitle(NuqatiPublicPage.terms, 'en', full: true), 'Terms of use');
    });

    for (final entry in languages.entries) {
      for (final size in screens) {
        for (final scale in fontScales) {
          testWidgets('${entry.key} ${size.width.toInt()}x${size.height.toInt()} font $scale: both links fit and open their page', (tester) async {
            final opened = <NuqatiPublicPage>[];
            await pumpScreen(
              tester,
              size: size,
              fontScale: scale,
              direction: entry.value.direction,
              child: NuqatiPublicLinks(language: entry.key, onOpen: opened.add),
            );
            expect(tester.takeException(), isNull);
            final box = tester.getRect(find.byType(NuqatiPublicLinks));
            expect(box.left, greaterThanOrEqualTo(0));
            expect(box.right, lessThanOrEqualTo(size.width + 0.5));
            await tester.tap(find.byKey(const Key('public-privacy')));
            await tester.tap(find.byKey(const Key('public-terms')));
            expect(opened, [NuqatiPublicPage.privacy, NuqatiPublicPage.terms]);
          });
        }
      }
    }
  });
}
