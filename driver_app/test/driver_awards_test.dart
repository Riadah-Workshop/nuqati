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
  // Badges and challenges: nothing unless a test gives some, so the older tests see the page as it was.
  Map<String, dynamic> progressData = <String, dynamic>{'badges': <dynamic>[], 'challenges': <dynamic>[]};
  Object? progressError;
  int progressCalls = 0;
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

  @override
  Future<Map<String, dynamic>> progress() async {
    progressCalls += 1;
    final failure = progressError;
    if (failure != null) throw failure;
    return Map<String, dynamic>.from(progressData);
  }
}

Map<String, dynamic> sampleProgress() => <String, dynamic>{
      'badges': [
        {'key': 'gold', 'count': 2},
        {'key': 'challenge_winner', 'count': 1},
        {'key': 'safe_km', 'count': 1000},
        {'key': 'clean_vehicle', 'count': 22},
      ],
      'safe_km': 1840.0,
      'safe_km_level': 1000,
      'safe_km_next': 5000,
      'clean_days_30': 22,
      'challenges': [
        {
          'id': 7, 'name': 'Safe December', 'rule': 'fewest_speeding', 'starts_on': '2026-12-01', 'ends_on': '2026-12-31',
          'reward': 'A paid day off for the winner', 'state': 'active', 'days_left': 6, 'least_km': 100.0, 'lower_is_better': true, 'ranked': 14,
          'top': [
            {'rank': 1, 'value': 0.0, 'is_me': false, 'name': 'Sara Nasser'},
            {'rank': 2, 'value': 0.25, 'is_me': false, 'name': null},
            {'rank': 3, 'value': 0.5, 'is_me': false, 'name': 'Yousef Saad'},
          ],
          'me': {'rank': 5, 'value': 1.2, 'reason': null, 'km': 640.0},
        },
        {
          'id': 8, 'name': 'Spotless fleet', 'rule': 'cleanest_vehicle', 'starts_on': '2026-11-01', 'ends_on': '2026-11-30',
          'reward': '', 'state': 'closed', 'days_left': 0, 'least_km': 0.0, 'lower_is_better': false, 'ranked': 3,
          'top': [
            {'rank': 1, 'value': 26.0, 'is_me': true, 'name': 'Khalid Omar'},
          ],
          'me': {'rank': 1, 'value': 26.0, 'reason': null, 'km': 0.0},
        },
      ],
      'clean_award': {
        'month': '2026-11',
        'winners': [
          {'rank': 1, 'days': 26, 'is_me': true, 'name': 'Khalid Omar'},
          {'rank': 2, 'days': 22, 'is_me': false, 'name': null},
        ],
      },
    };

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
      expect(find.byKey(const Key('awards-hide-name')), findsNothing, reason: 'the hide-my-name switch was removed');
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

    testWidgets('no honour roll published yet says so', (tester) async {
      await pumpAwards(tester, FakeAwardsApi(mine: <Map<String, dynamic>>[], months: <String>[], rolls: <String, Map<String, dynamic>>{}));
      expect(find.textContaining('No honour roll has been published yet'), findsOneWidget);
      expect(find.byKey(const Key('awards-hide-name')), findsNothing);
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

    testWidgets('a choice made before the switch was removed is still shown on my own line, with no switch', (tester) async {
      await pumpAwards(tester, FakeAwardsApi(hideName: true));
      expect(find.text('Your name is hidden from other drivers'), findsOneWidget);
      expect(find.byKey(const Key('awards-hide-name')), findsNothing);
      expect(find.byType(SwitchListTile), findsNothing);
    });

    testWidgets('a driver who never hid the name sees no word about hiding at all', (tester) async {
      await pumpAwards(tester, FakeAwardsApi());
      expect(find.text('Your name is hidden from other drivers'), findsNothing);
      expect(find.textContaining('Hide my name'), findsNothing);
      expect(find.byType(SwitchListTile), findsNothing);
    });

    testWidgets('no internet: a clear message, not an empty page, and refresh works once the server answers', (tester) async {
      final api = FakeAwardsApi()..summaryError = const SocketException('offline');
      await pumpAwards(tester, api);
      expect(find.textContaining('No internet connection'), findsOneWidget);
      expect(find.textContaining('No awards yet'), findsNothing, reason: 'an error is not an empty list of awards');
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

  group('badges and challenges', () {
    test('badges, rules and places have words in three languages', () {
      for (final key in ['gold', 'silver', 'bronze', 'most_improved', 'challenge_winner', 'safe_km', 'clean_vehicle']) {
        final names = {for (final language in ['en', 'ar', 'ur']) badgeTitle(language, key, 3)};
        expect(names.length, 3, reason: key);
      }
      expect(badgeTitle('en', 'gold', 1), 'Best Driver');
      expect(badgeTitle('en', 'gold', 2), 'Best Driver ×2');
      expect(badgeTitle('en', 'safe_km', 5000), '5000 km without an event');
      for (final rule in ['safest_score', 'fewest_speeding', 'fewest_harsh', 'cleanest_vehicle']) {
        expect({for (final language in ['en', 'ar', 'ur']) challengeRuleTitle(language, rule)}.length, 3, reason: rule);
      }
      expect(challengeValueText('en', 'fewest_speeding', 0.5), '0.50 per 100 km');
      expect(challengeValueText('en', 'cleanest_vehicle', 1), '1 day');
      expect(challengeValueText('en', 'cleanest_vehicle', 12), '12 days');
      expect(challengeValueText('en', 'safest_score', 96), '96');
      expect(challengeValueText('en', 'safest_score', null), '—');
      expect(challengePlaceLine('en', {'rank': 5, 'reason': null}, 14, 100), 'Your place: 5 of 14');
      expect(challengePlaceLine('en', {'rank': null, 'reason': 'distance'}, 14, 100), 'Drive 100 km in the challenge to be ranked.');
      expect(challengePlaceLine('en', null, 14, 100), 'You have not taken part in this challenge yet.');
      expect(challengeTimeLine('en', 'active', 6), '6 days left');
      expect(challengeTimeLine('en', 'active', 1), 'Last day');
      expect(challengeTimeLine('en', 'closed', 0), 'Final result');
    });

    testWidgets('the page shows the badges, the top three and the driver\'s own place, and never names a hidden driver', (tester) async {
      final api = FakeAwardsApi()..progressData = sampleProgress();
      await pumpAwards(tester, api);
      expect(tester.takeException(), isNull);
      expect(api.progressCalls, 1);
      expect(find.byKey(const Key('awards-badges')), findsOneWidget);
      for (final key in ['badge-gold', 'badge-challenge_winner', 'badge-safe_km', 'badge-clean_vehicle', 'badge-next']) {
        expect(find.byKey(Key(key)), findsOneWidget, reason: key);
      }
      expect(inside('badge-gold', 'Best Driver ×2'), findsOneWidget);
      expect(find.textContaining('Next badge at 5000 km'), findsOneWidget);
      expect(inside('challenge-7', 'Safe December'), findsOneWidget);
      expect(inside('challenge-7', '6 days left'), findsOneWidget);
      expect(inside('challenge-7', 'A paid day off for the winner'), findsOneWidget);
      expect(inside('challenge-7-top-0', 'Sara Nasser'), findsOneWidget);
      expect(inside('challenge-7-top-1', 'A driver (name hidden)'), findsOneWidget);
      expect(find.descendant(of: find.byKey(const Key('challenge-7-me')), matching: find.textContaining('Your place: 5 of 14')), findsOneWidget);
      expect(inside('challenge-8-top-0', 'You'), findsOneWidget);
      expect(inside('challenge-8', 'Final result'), findsOneWidget);
      expect(find.descendant(of: find.byKey(const Key('awards-clean')), matching: find.textContaining('You · 26 days')), findsOneWidget);
      expect(find.descendant(of: find.byKey(const Key('awards-clean')), matching: find.textContaining('A driver (name hidden) · 22 days')), findsOneWidget);
      // the awards and the honour roll are still there, under them
      expect(find.byKey(const Key('award-2026-10-rank')), findsOneWidget);
      expect(tester.getTopLeft(find.byKey(const Key('awards-challenges'))).dy, lessThan(tester.getTopLeft(find.byKey(const Key('award-2026-10-rank'))).dy));
    });

    testWidgets('with nothing to show, or a server that does not answer, the page is as it was', (tester) async {
      await pumpAwards(tester, FakeAwardsApi());
      expect(find.byKey(const Key('awards-badges')), findsNothing);
      expect(find.byKey(const Key('awards-challenges')), findsNothing);
      final failing = FakeAwardsApi()..progressError = const AwardsApiError('Not Found', status: 404);
      await pumpAwards(tester, failing);
      expect(tester.takeException(), isNull);
      expect(find.byKey(const Key('awards-badges')), findsNothing);
      expect(find.byKey(const Key('award-2026-10-rank')), findsOneWidget, reason: 'the awards still load');
      expect(find.text('Not Found'), findsNothing);
    });

    testWidgets('badges and challenges fit a small phone with large text in three languages', (tester) async {
      for (final language in ['en', 'ar', 'ur']) {
        for (final size in [const Size(280, 6000), const Size(360, 6000)]) {
          for (final scale in [1.0, 2.0]) {
            final api = FakeAwardsApi()..progressData = sampleProgress();
            await pumpAwards(tester, api, language: language, size: size, fontScale: scale);
            final where = '${size.width.toInt()}px x$scale $language';
            expect(tester.takeException(), isNull, reason: where);
            for (final key in ['awards-badges', 'challenge-7', 'challenge-8', 'awards-clean']) {
              final rect = tester.getRect(find.byKey(Key(key)));
              expect(rect.left, greaterThanOrEqualTo(0), reason: '$key $where');
              expect(rect.right, lessThanOrEqualTo(size.width), reason: '$key $where');
            }
          }
        }
      }
    });
  });
}
