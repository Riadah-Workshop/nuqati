// The driver app's "My awards" page (driver_awards.dart): the words in three languages, the awards and the honour roll as the server sends
// them (a hidden name stays hidden, the driver's own line is marked), the hide-my-name switch (saved, refused, undone), choosing a month,
// errors, and the layout on small phones, large fonts, Arabic and Urdu.
// Run by CI (ci-flutter.yml, job "Driver app analyze"): `flutter test test/driver_awards_test.dart`.
//
// The test font in flutter_test (Ahem) draws every character as a full-size square, which is wider than any real font, so passing here
// is a conservative result.
import 'dart:async';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/driver_awards.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';

const String certificateNumber = 'NQ-7KQ2-M9XD-R4TN';

Map<String, dynamic> mineAward(
  String month,
  String kind,
  int? rank,
  double score, {
  String? number,
  String model = 'legacy_100',
  String company = 'Al Riadah Transport',
}) =>
    <String, dynamic>{
      'id': month.hashCode + (rank ?? 0),
      'month': month,
      'kind': kind,
      'rank': rank,
      'score': score,
      'certificate_no': number,
      'score_model': model,
      'company_name': company,
      'medal': rank == 1 ? 'gold' : (rank == 2 ? 'silver' : (rank == 3 ? 'bronze' : null)),
      'has_certificate': number != null,
    };

Map<String, dynamic> rollItem({
  required String kind,
  int? rank,
  required double score,
  String? name,
  bool me = false,
  bool hidden = false,
}) =>
    <String, dynamic>{
      'kind': kind,
      'rank': rank,
      'medal': rank == 1 ? 'gold' : (rank == 2 ? 'silver' : (rank == 3 ? 'bronze' : null)),
      'score': score,
      'is_me': me,
      'name': name,
      'name_hidden': hidden,
      'certificate_no': me ? certificateNumber : null,
    };

Map<String, dynamic> roll(String month, List<Map<String, dynamic>> items, {String model = 'legacy_100'}) => <String, dynamic>{
      'month': month,
      'score_model': model,
      'score_direction': model == 'flexible_rag' ? 'lower_is_better' : 'higher_is_better',
      'published_at': '${month}-28T06:00:00Z',
      'items': items,
    };

Map<String, dynamic> octoberRoll() => roll('2026-10', [
      rollItem(kind: 'rank', rank: 1, score: 97, name: 'Ahmed Ali'),
      rollItem(kind: 'rank', rank: 2, score: 95.5, name: 'Khalid Omar', me: true),
      rollItem(kind: 'rank', rank: 3, score: 94, name: null, hidden: true),
      rollItem(kind: 'most_improved', score: 90, name: 'Sami Nasser'),
    ]);

Map<String, dynamic> septemberRoll() => roll('2026-09', [
      rollItem(kind: 'rank', rank: 1, score: 96, name: 'Omar Hassan'),
      rollItem(kind: 'rank', rank: 2, score: 93, name: 'Ahmed Ali'),
    ]);

List<Map<String, dynamic>> sampleMine() => [
      mineAward('2026-10', 'rank', 2, 95.5, number: certificateNumber),
      mineAward('2026-09', 'most_improved', null, 88, number: 'NQ-2222-3333-4444'),
      mineAward('2026-08', 'rank', 5, 91),
    ];

class FakeAwardsApi implements DriverAwardsApi {
  FakeAwardsApi({List<Map<String, dynamic>>? mine, List<String>? months, Map<String, Map<String, dynamic>>? rolls, this.hideName = false})
      : mine = mine ?? sampleMine(),
        months = months ?? <String>['2026-10', '2026-09'],
        rolls = rolls ?? <String, Map<String, dynamic>>{'2026-10': octoberRoll(), '2026-09': septemberRoll()};

  List<Map<String, dynamic>> mine;
  List<String> months;
  Map<String, Map<String, dynamic>> rolls;
  bool hideName;
  Object? summaryError;
  Object? monthError;
  Object? saveError;
  final List<String> monthCalls = <String>[];
  final List<bool> saved = <bool>[];
  int summaryCalls = 0;

  @override
  Future<AwardsSummary> summary() async {
    summaryCalls += 1;
    final failure = summaryError;
    if (failure != null) throw failure;
    final latest = months.isEmpty ? null : rolls[months.first];
    return AwardsSummary(
      months: List<String>.from(months),
      latest: latest == null ? null : Map<String, dynamic>.from(latest),
      mine: mine.map((a) => Map<String, dynamic>.from(a)).toList(),
      hideName: hideName,
    );
  }

  @override
  Future<Map<String, dynamic>> month(String month) async {
    monthCalls.add(month);
    final failure = monthError;
    if (failure != null) throw failure;
    final found = rolls[month];
    if (found == null) throw const AwardsApiError('No honour roll for this month', status: 404);
    return Map<String, dynamic>.from(found);
  }

  @override
  Future<bool> setHideName(bool hide) async {
    final failure = saveError;
    if (failure != null) throw failure;
    saved.add(hide);
    hideName = hide;
    return hide;
  }
}

Future<void> pumpAwards(
  WidgetTester tester,
  FakeAwardsApi api, {
  String language = 'en',
  Size size = const Size(400, 4000),
  double fontScale = 1.0,
}) async {
  // Tall on purpose: the list builds lazily, so a tall window builds (and measures) every card, and the switch at the bottom is on screen.
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    MaterialApp(
      // A new key every time: a second pump in the same test must start from a fresh tree.
      key: UniqueKey(),
      debugShowCheckedModeBanner: false,
      builder: (context, app) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(fontScale)),
        child: Builder(builder: (inner) => nuqatiClampTextScale(inner, app)),
      ),
      home: DriverAwardsPage(language: language, api: api),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> tapKey(WidgetTester tester, String key) async {
  final finder = find.byKey(Key(key));
  expect(finder, findsOneWidget, reason: key);
  await tester.ensureVisible(finder);
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

Finder inside(String key, String text) => find.descendant(of: find.byKey(Key(key)), matching: find.text(text));

bool switchIsOn(WidgetTester tester) => tester.widget<SwitchListTile>(find.byKey(const Key('awards-hide-name'))).value;

void main() {
  group('words, months and scores', () {
    test('a month is named in the driver\'s language, and a wrong month is left alone', () {
      expect(awardsMonthTitle('en', '2026-10'), 'October 2026');
      expect(awardsMonthTitle('ar', '2026-10'), 'أكتوبر 2026');
      expect(awardsMonthTitle('ur', '2026-10'), 'اکتوبر 2026');
      expect(awardsMonthTitle('en', '2026-01'), 'January 2026');
      expect(awardsMonthTitle('en', '2026-12'), 'December 2026');
      for (final wrong in ['2026-13', '2026-00', 'October', '', '2026-1']) {
        expect(awardsMonthTitle('en', wrong), wrong);
      }
    });

    test('every award has its own name in three languages', () {
      final cases = <List<Object?>>[
        ['rank', 1],
        ['rank', 2],
        ['rank', 3],
        ['rank', 7],
        ['rank', null],
        ['most_improved', null],
      ];
      final seen = <String>{};
      for (final c in cases) {
        final names = {for (final language in ['en', 'ar', 'ur']) awardTitle(language, c[0] as String, c[1] as int?)};
        expect(names.length, 3, reason: '$c has a different name in each language');
        seen.addAll(names);
      }
      expect(seen.length, 18);
      expect(awardTitle('en', 'rank', 1), 'Best Driver');
      expect(awardTitle('en', 'rank', 2), 'Second Place Driver');
      expect(awardTitle('en', 'rank', 3), 'Third Place Driver');
      expect(awardTitle('en', 'rank', 7), 'Honour roll · place 7');
      expect(awardTitle('en', 'most_improved', null), 'Most Improved Driver');
      expect(awardTitle('ar', 'rank', 1), 'أفضل سائق');
    });

    test('the three places and most improved have their own colour, everyone else a plain one', () {
      expect(awardTone('rank', 1), 'gold');
      expect(awardTone('rank', 2), 'silver');
      expect(awardTone('rank', 3), 'bronze');
      expect(awardTone('rank', 4), 'roll');
      expect(awardTone('rank', null), 'roll');
      expect(awardTone('most_improved', null), 'improved');
      expect(awardTone('most_improved', 1), 'improved', reason: 'the kind decides, not the rank');
      final colours = {for (final tone in ['gold', 'silver', 'bronze', 'improved', 'roll']) awardColor(tone)};
      expect(colours.length, 5);
    });

    test('the score model decides which direction is better', () {
      expect(awardsDirection('flexible_rag'), 'lower_is_better');
      expect(awardsDirection('legacy_100'), 'higher_is_better');
      expect(awardsDirection(null), 'higher_is_better');
    });

    test('a score is shown whole or with at most three decimals, and a missing one as a dash', () {
      expect(awardsScoreNumber(97), '97');
      expect(awardsScoreNumber(97.0), '97');
      expect(awardsScoreNumber(2.4), '2.4');
      expect(awardsScoreNumber(2.4567), '2.457');
      expect(awardsScoreNumber(0), '0');
      expect(awardsScoreNumber(null), '—');
      expect(awardsScoreNumber(double.nan), '—');
      expect(awardsScoreNumber(double.infinity), '—');
    });

    test('the score line says which direction is better', () {
      expect(awardsScoreLine('en', 97, 'higher_is_better'), 'Score 97 out of 100');
      expect(awardsScoreLine('en', 2.4, 'lower_is_better'), 'Score 2.4 · lower is better');
      expect(awardsScoreLine('ar', 97, 'higher_is_better'), contains('97'));
      expect(awardsScoreLine('ur', 2.4, 'lower_is_better'), contains('2.4'));
      expect(awardsScoreLine('en', null, 'higher_is_better'), 'Score — out of 100');
    });

    test('a hidden name is shown as "a driver", never as an empty line', () {
      expect(awardsRollName('en', {'name': 'Ahmed Ali'}), 'Ahmed Ali');
      expect(awardsRollName('en', {'name': '  Ahmed Ali '}), 'Ahmed Ali');
      for (final hidden in <Object?>[null, '', '   ']) {
        expect(awardsRollName('en', {'name': hidden}), 'A driver (name hidden)');
      }
      expect(awardsRollName('ar', {'name': null}), 'سائق (الاسم مخفي)');
    });

    test('errors are in plain words in the driver\'s language', () {
      expect(awardsProblemText('en', const SocketException('x')), contains('No internet'));
      expect(awardsProblemText('ar', const SocketException('x')), contains('الإنترنت'));
      expect(awardsProblemText('ur', TimeoutException('x')), contains('سرور'));
      expect(awardsProblemText('en', const AwardsApiError('Not allowed', status: 403)), 'Not allowed');
    });
  });

  group('the page', () {
    testWidgets('shows my awards, the honour roll of the latest month and the switch', (tester) async {
      final api = FakeAwardsApi();
      await pumpAwards(tester, api);
      expect(find.text('My awards'), findsNWidgets(2), reason: 'the title and the heading');
      expect(inside('award-2026-10-rank', 'Second Place Driver'), findsOneWidget);
      expect(inside('award-2026-10-rank', 'October 2026'), findsOneWidget);
      expect(inside('award-2026-10-rank', 'Score 95.5 out of 100'), findsOneWidget);
      expect(inside('award-2026-10-rank', 'Al Riadah Transport'), findsOneWidget);
      expect(inside('award-2026-09-most_improved', 'Most Improved Driver'), findsOneWidget);
      expect(find.text('Honour roll · October 2026'), findsOneWidget);
      for (var i = 0; i < 4; i++) {
        expect(find.byKey(Key('roll-$i')), findsOneWidget, reason: 'line $i of the honour roll');
      }
      expect(find.byKey(const Key('awards-hide-name')), findsOneWidget);
      expect(find.textContaining('No awards yet'), findsNothing);
      expect(api.summaryCalls, 1);
    });

    testWidgets('the certificate number is shown for the awards that have a certificate, and for no other', (tester) async {
      await pumpAwards(tester, FakeAwardsApi());
      expect(find.byKey(const Key('award-number-2026-10-rank')), findsOneWidget);
      expect(find.text(certificateNumber), findsOneWidget, reason: 'only on the award card, never on the honour roll');
      expect(find.byKey(const Key('award-number-2026-09-most_improved')), findsOneWidget);
      expect(find.byKey(const Key('award-2026-08-rank')), findsOneWidget);
      expect(find.byKey(const Key('award-number-2026-08-rank')), findsNothing, reason: 'a place after the third has no certificate');
      expect(inside('award-2026-08-rank', 'Honour roll · place 5'), findsOneWidget);
    });

    testWidgets('a hidden name stays hidden, my own line is marked and my own name is shown to me', (tester) async {
      await pumpAwards(tester, FakeAwardsApi());
      expect(find.text('Ahmed Ali'), findsOneWidget);
      expect(find.text('A driver (name hidden)'), findsOneWidget);
      expect(find.text('Khalid Omar'), findsOneWidget);
      expect(find.text('You'), findsOneWidget);
      expect(find.text('Your name is hidden from other drivers'), findsNothing);
      expect(find.text('Sami Nasser'), findsOneWidget);
      expect(inside('roll-3', 'Most Improved Driver'), findsOneWidget);
    });

    testWidgets('a flexible score says that lower is better', (tester) async {
      final api = FakeAwardsApi(
        mine: [mineAward('2026-10', 'rank', 1, 2.4, number: certificateNumber, model: 'flexible_rag')],
        months: ['2026-10'],
        rolls: {
          '2026-10': roll('2026-10', [rollItem(kind: 'rank', rank: 1, score: 2.4, name: 'Khalid Omar', me: true)], model: 'flexible_rag'),
        },
      );
      await pumpAwards(tester, api);
      expect(inside('award-2026-10-rank', 'Score 2.4 · lower is better'), findsOneWidget);
      expect(inside('roll-0', 'Score 2.4 · lower is better'), findsOneWidget);
    });

    testWidgets('no awards yet says what will appear, without a ranking', (tester) async {
      await pumpAwards(tester, FakeAwardsApi(mine: <Map<String, dynamic>>[]));
      expect(find.textContaining('No awards yet'), findsOneWidget);
      expect(find.byKey(const Key('roll-0')), findsOneWidget, reason: 'the honour roll is still shown');
    });

    testWidgets('no honour roll published yet says so, and the switch is still there', (tester) async {
      await pumpAwards(tester, FakeAwardsApi(mine: <Map<String, dynamic>>[], months: <String>[], rolls: <String, Map<String, dynamic>>{}));
      expect(find.textContaining('No honour roll has been published yet'), findsOneWidget);
      expect(find.byKey(const Key('awards-hide-name')), findsOneWidget);
      expect(find.byKey(const Key('month-2026-10')), findsNothing);
    });

    testWidgets('choosing another month shows its honour roll', (tester) async {
      final api = FakeAwardsApi();
      await pumpAwards(tester, api);
      expect(find.byKey(const Key('month-2026-10')), findsOneWidget);
      expect(find.byKey(const Key('month-2026-09')), findsOneWidget);
      await tapKey(tester, 'month-2026-09');
      expect(api.monthCalls, ['2026-09']);
      expect(find.text('Honour roll · September 2026'), findsOneWidget);
      expect(find.text('Omar Hassan'), findsOneWidget);
      expect(find.text('Khalid Omar'), findsNothing);
      expect(find.byKey(const Key('roll-2')), findsNothing);
      await tapKey(tester, 'month-2026-09');
      expect(api.monthCalls, ['2026-09'], reason: 'the month already shown is not fetched again');
    });

    testWidgets('a month that cannot be loaded shows the reason and keeps the honour roll that was there', (tester) async {
      final api = FakeAwardsApi();
      await pumpAwards(tester, api);
      api.monthError = const SocketException('offline');
      await tapKey(tester, 'month-2026-09');
      expect(find.textContaining('No internet connection'), findsOneWidget);
      expect(find.text('Honour roll · October 2026'), findsOneWidget);
      expect(find.text('Ahmed Ali'), findsOneWidget);
    });

    testWidgets('the switch saves the choice and my line says that my name is hidden', (tester) async {
      final api = FakeAwardsApi();
      await pumpAwards(tester, api);
      expect(switchIsOn(tester), isFalse);
      await tapKey(tester, 'awards-hide-name');
      expect(api.saved, [true]);
      expect(switchIsOn(tester), isTrue);
      expect(find.text('Your name is hidden from other drivers'), findsOneWidget);
      expect(find.text('Khalid Omar'), findsOneWidget, reason: 'I still see my own name');
      await tapKey(tester, 'awards-hide-name');
      expect(api.saved, [true, false]);
      expect(switchIsOn(tester), isFalse);
      expect(find.text('Your name is hidden from other drivers'), findsNothing);
    });

    testWidgets('a choice made earlier is shown as it was saved', (tester) async {
      await pumpAwards(tester, FakeAwardsApi(hideName: true));
      expect(switchIsOn(tester), isTrue);
      expect(find.text('Your name is hidden from other drivers'), findsOneWidget);
    });

    testWidgets('a refused save puts the switch back and says why', (tester) async {
      final api = FakeAwardsApi()..saveError = const AwardsApiError('Only drivers can change this', status: 403);
      await pumpAwards(tester, api);
      await tapKey(tester, 'awards-hide-name');
      expect(find.text('Only drivers can change this'), findsOneWidget);
      expect(switchIsOn(tester), isFalse);
      expect(find.text('Your name is hidden from other drivers'), findsNothing);
      expect(api.saved, isEmpty);
    });

    testWidgets('no internet: a clear message, not an empty page, and refresh works once the server answers', (tester) async {
      final api = FakeAwardsApi()..summaryError = const SocketException('offline');
      await pumpAwards(tester, api);
      expect(find.textContaining('No internet connection'), findsOneWidget);
      expect(find.textContaining('No awards yet'), findsNothing, reason: 'an error is not an empty list of awards');
      expect(find.byKey(const Key('awards-hide-name')), findsNothing, reason: 'the switch would show a choice the phone does not know');
      api.summaryError = null;
      await tapKey(tester, 'awards-refresh');
      expect(find.textContaining('No internet connection'), findsNothing);
      expect(find.byKey(const Key('award-2026-10-rank')), findsOneWidget);
    });

    testWidgets('a refresh after a failure keeps what was already on the screen', (tester) async {
      final api = FakeAwardsApi();
      await pumpAwards(tester, api);
      api.summaryError = TimeoutException('slow');
      await tapKey(tester, 'awards-refresh');
      expect(find.textContaining('did not answer in time'), findsOneWidget);
      expect(find.byKey(const Key('award-2026-10-rank')), findsOneWidget);
    });

    testWidgets('arabic and urdu pages are right to left with their own words and month names', (tester) async {
      await pumpAwards(tester, FakeAwardsApi(), language: 'ar');
      expect(find.text('جوائزي'), findsNWidgets(2));
      expect(find.text('My awards'), findsNothing);
      expect(find.text('لوحة الشرف · أكتوبر 2026'), findsOneWidget);
      expect(find.text('أفضل سائق'), findsNothing, reason: 'this driver won second place');
      expect(inside('award-2026-10-rank', 'سائق المركز الثاني'), findsOneWidget);
      expect(find.text('أنت'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byKey(const Key('award-2026-10-rank')))), TextDirection.rtl);
      await pumpAwards(tester, FakeAwardsApi(), language: 'ur');
      expect(find.text('میرے اعزازات'), findsNWidgets(2));
      expect(find.text('اعزازی فہرست · اکتوبر 2026'), findsOneWidget);
      expect(find.text('آپ'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byKey(const Key('award-2026-10-rank')))), TextDirection.rtl);
    });
  });

  group('layout: small phones, large fonts, three languages', () {
    // Taller than the inbox test's window: this page has three award cards, up to ten honour roll lines, a row of month chips and the
    // switch, and the test font is wider than any real one, so at 280 px and a large font the page is more than 4000 px tall.
    const sizes = <Size>[Size(280, 12000), Size(320, 12000), Size(360, 12000), Size(411, 12000), Size(820, 12000)];
    const scales = <double>[0.85, 1.0, 1.35, 2.0];
    const languages = <String>['en', 'ar', 'ur'];

    testWidgets('the page never overflows and every card stays inside the screen', (tester) async {
      final longRoll = roll('2026-10', [
        rollItem(kind: 'rank', rank: 1, score: 97, name: 'Abdulrahman bin Mohammed Al-Qahtani Al-Harbi Al-Otaibi'),
        rollItem(kind: 'rank', rank: 2, score: 95.5, name: 'محمد عبدالله الغامدي الزهراني السبيعي', me: true),
        rollItem(kind: 'rank', rank: 3, score: 94, name: null, hidden: true),
        rollItem(kind: 'rank', rank: 10, score: 80.125, name: 'محمد اکرم خان'),
        rollItem(kind: 'most_improved', score: 90, name: 'Sami Nasser'),
      ]);
      final months = <String>[for (var m = 12; m >= 1; m--) '2026-${m.toString().padLeft(2, '0')}'];
      for (final size in sizes) {
        for (final scale in scales) {
          for (final language in languages) {
            final api = FakeAwardsApi(
              mine: [
                mineAward('2026-10', 'rank', 2, 95.5, number: certificateNumber, company: 'Al Riadah Transport and Logistics Company of the Eastern Region'),
                mineAward('2026-09', 'most_improved', null, 2.456, number: 'NQ-2222-3333-4444', model: 'flexible_rag'),
                mineAward('2026-08', 'rank', 10, 80.125),
              ],
              months: months,
              rolls: {'2026-12': longRoll, '2026-10': longRoll},
            );
            await pumpAwards(tester, api, language: language, size: size, fontScale: scale);
            final where = '${size.width.toInt()}px x$scale $language';
            expect(tester.takeException(), isNull, reason: where);
            for (final key in ['award-2026-10-rank', 'award-2026-09-most_improved', 'award-2026-08-rank', 'roll-0', 'roll-1', 'roll-2', 'roll-3', 'roll-4']) {
              final rect = tester.getRect(find.byKey(Key(key)));
              expect(rect.left, greaterThanOrEqualTo(0), reason: '$key $where');
              expect(rect.right, lessThanOrEqualTo(size.width), reason: '$key $where');
            }
            await tapKey(tester, 'awards-hide-name');
            expect(tester.takeException(), isNull, reason: 'switch turned on: $where');
            expect(switchIsOn(tester), isTrue, reason: where);
          }
        }
      }
    });
  });

  group('the redesign', () {
    testWidgets('a trophy at the top counts the awards, each award has its medal, and there is no trophy without awards', (tester) async {
      await pumpAwards(tester, FakeAwardsApi());
      expect(find.byKey(const Key('awards-trophy')), findsOneWidget);
      expect(find.textContaining('awards won'), findsOneWidget);
      expect(find.descendant(of: find.byKey(const Key('award-2026-10-rank')), matching: find.byType(AwardsMedal)), findsOneWidget);
      expect(tester.getTopLeft(find.byKey(const Key('awards-trophy'))).dy, lessThan(tester.getTopLeft(find.byKey(const Key('award-2026-10-rank'))).dy));
      await pumpAwards(tester, FakeAwardsApi(mine: <Map<String, dynamic>>[]));
      expect(find.byKey(const Key('awards-trophy')), findsNothing);
      expect(find.byType(AwardsMedal), findsNothing);
    });
  });
}
