// The driver app's message inbox (driver_inbox.dart): the rules that decide what the phone announces, the check that fetches and
// announces (with a fake server), the page (read one, read all, errors) and the layout on small phones, large fonts, Arabic and Urdu.
// Run by CI (ci-flutter.yml, job "Driver app analyze"): `flutter test test/driver_inbox_test.dart`.
//
// The test font in flutter_test (Ahem) draws every character as a full-size square, which is wider than any real font, so passing here
// is a conservative result.
import 'dart:async';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/driver_inbox.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';

final DateTime now = DateTime.utc(2026, 11, 30, 12, 0);

Map<String, dynamic> msg(
  int id, {
  String category = 'announcement',
  String? readAt,
  String? createdAt,
  String? meetingAt,
  String title = 'New parking rules',
  String body = 'From Sunday park in the north yard only.',
  String sender = 'Fleet Manager',
}) =>
    <String, dynamic>{
      'id': id,
      'category': category,
      'title': title,
      'body': body,
      'meeting_at': meetingAt,
      'expires_at': null,
      'link_kind': null,
      'link_id': null,
      'created_at': createdAt ?? '2026-11-30T08:00:00Z',
      'read_at': readAt,
      'sender': sender,
    };

List<Map<String, dynamic>> sampleItems() => [
      msg(3, category: 'meeting', title: 'Safety meeting Sunday', body: 'Be at the main yard at 08:00.', meetingAt: '2026-12-06T05:00:00Z'),
      msg(2),
      msg(1, category: 'advertising', title: 'Tyre offer', body: 'Ten percent off at the workshop.', readAt: '2026-11-29T10:00:00Z'),
    ];

class FakeInboxApi implements DriverInboxApi {
  FakeInboxApi({List<Map<String, dynamic>>? items, int? unread})
      : items = items ?? sampleItems(),
        unreadOverride = unread;

  List<Map<String, dynamic>> items;
  int? unreadOverride;
  Object? error;
  Object? readError;
  final List<int> afterIds = <int>[];
  final List<int> readIds = <int>[];
  int readAllCalls = 0;

  int get unread => unreadOverride ?? items.where((i) => i['read_at'] == null).length;

  @override
  Future<InboxResult> fetch({int afterId = 0, int limit = 50}) async {
    afterIds.add(afterId);
    final failure = error;
    if (failure != null) throw failure;
    final newer = items.where((i) => (i['id'] as int) > afterId).map((i) => Map<String, dynamic>.from(i)).toList()
      ..sort((a, b) => (b['id'] as int).compareTo(a['id'] as int));
    return InboxResult(unread: unread, items: newer.take(limit).toList());
  }

  @override
  Future<void> markRead(int id) async {
    final failure = readError;
    if (failure != null) throw failure;
    readIds.add(id);
    for (final item in items) {
      if (item['id'] == id) item['read_at'] ??= '2026-11-30T12:00:00Z';
    }
  }

  @override
  Future<void> markAllRead() async {
    final failure = readError;
    if (failure != null) throw failure;
    readAllCalls += 1;
    for (final item in items) {
      item['read_at'] ??= '2026-11-30T12:00:00Z';
    }
  }
}

Future<void> pumpInbox(
  WidgetTester tester,
  FakeInboxApi api, {
  String language = 'en',
  Size size = const Size(400, 4000),
  double fontScale = 1.0,
}) async {
  // Tall on purpose: the list builds lazily, so a tall window builds (and measures) every card.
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
      home: DriverInboxPage(language: language, api: api),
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

void main() {
  group('words and times', () {
    test('every category has a name in three languages; an unknown one is a plain message', () {
      for (final category in ['announcement', 'advertising', 'meeting', 'recognition']) {
        final names = {inboxCategoryName('en', category), inboxCategoryName('ar', category), inboxCategoryName('ur', category)};
        expect(names.length, 3, reason: category);
      }
      expect(inboxCategoryName('en', 'something else'), 'Message');
      expect(inboxCategoryName('ar', 'other'), 'رسالة');
    });

    test('parseServerTime reads UTC with a zone, with an offset, or without anything (UTC), and refuses text', () {
      expect(parseServerTime('2026-11-30T08:00:00Z'), DateTime.utc(2026, 11, 30, 8));
      expect(parseServerTime('2026-11-30T11:00:00+03:00'), DateTime.utc(2026, 11, 30, 8));
      expect(parseServerTime('2026-11-30T08:00:00'), DateTime.utc(2026, 11, 30, 8));
      expect(parseServerTime('2026-11-30T08:00:00.123456+00:00'), isNotNull);
      expect(parseServerTime('soon'), isNull);
      expect(parseServerTime(''), isNull);
      expect(parseServerTime(null), isNull);
      expect(parseServerTime(42), isNull);
    });

    test('formatServerTime shows the phone\'s time as YYYY-MM-DD HH:MM, or nothing', () {
      expect(RegExp(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$').hasMatch(formatServerTime('2026-11-30T08:00:00Z')), isTrue);
      expect(formatServerTime(null), '');
      expect(formatServerTime('nonsense'), '');
    });

    test('inboxSnippet is one line of at most 140 characters', () {
      expect(inboxSnippet('Short text'), 'Short text');
      expect(inboxSnippet('  a\n\n b \t c  '), 'a b c');
      final long = inboxSnippet('word ' * 100);
      expect(long.runes.length, 140);
      expect(long.endsWith('…'), isTrue);
      expect(long.contains('\n'), isFalse);
      final arabic = inboxSnippet('اجتماع ' * 100);
      expect(arabic.runes.length, 140);
      expect(inboxSnippet('x' * 140), 'x' * 140, reason: 'exactly the limit is not cut');
      expect(inboxSnippet('', max: 10), '');
    });

    test('problems are explained in three languages', () {
      expect(inboxProblemText('en', const SocketException('x')), contains('No internet'));
      expect(inboxProblemText('en', TimeoutException('x')), contains('did not answer'));
      expect(inboxProblemText('en', const InboxApiError('Message not found', status: 404)), 'Message not found');
      expect(inboxProblemText('ar', const SocketException('x')), isNot(contains('No internet')));
      expect(inboxProblemText('ur', const SocketException('x')), isNot(inboxProblemText('ar', const SocketException('x'))));
    });
  });

  group('what the phone announces (planInboxNotices)', () {
    test('new unread messages after the cursor, oldest first, and the cursor moves to the newest', () {
      final plan = planInboxNotices([msg(5), msg(4), msg(3)], lastNotifiedId: 2, now: now);
      expect(plan.show.map((m) => m['id']).toList(), [3, 4, 5]);
      expect(plan.summaryCount, 0);
      expect(plan.cursor, 5);
    });

    test('messages at or before the cursor are never announced again', () {
      final plan = planInboxNotices([msg(5), msg(4)], lastNotifiedId: 5, now: now);
      expect(plan.show, isEmpty);
      expect(plan.cursor, 5);
    });

    test('a message already read (on another screen) moves the cursor but is not announced', () {
      final plan = planInboxNotices([msg(7, readAt: '2026-11-30T09:00:00Z'), msg(6)], lastNotifiedId: 5, now: now);
      expect(plan.show.map((m) => m['id']).toList(), [6]);
      expect(plan.cursor, 7);
    });

    test('the first time on a phone only the last 24 hours are announced, the cursor still jumps to the newest', () {
      final plan = planInboxNotices(
        [msg(9, createdAt: '2026-11-30T09:00:00Z'), msg(8, createdAt: '2026-11-28T09:00:00Z'), msg(7, createdAt: '2026-11-01T09:00:00Z')],
        lastNotifiedId: 0,
        now: now,
      );
      expect(plan.show.map((m) => m['id']).toList(), [9]);
      expect(plan.cursor, 9);
    });

    test('after the first time the age does not matter (a phone that was off for three days announces what it missed)', () {
      final plan = planInboxNotices([msg(9, createdAt: '2026-11-27T09:00:00Z')], lastNotifiedId: 4, now: now);
      expect(plan.show.map((m) => m['id']).toList(), [9]);
    });

    test('more than three at once become one summary', () {
      final plan = planInboxNotices([msg(14), msg(13), msg(12), msg(11)], lastNotifiedId: 10, now: now);
      expect(plan.show, isEmpty);
      expect(plan.summaryCount, 4);
      expect(plan.cursor, 14);
      final three = planInboxNotices([msg(13), msg(12), msg(11)], lastNotifiedId: 10, now: now);
      expect(three.show.length, 3);
      expect(three.summaryCount, 0);
    });

    test('nothing new changes nothing', () {
      final plan = planInboxNotices(const <Map<String, dynamic>>[], lastNotifiedId: 6, now: now);
      expect(plan.show, isEmpty);
      expect(plan.summaryCount, 0);
      expect(plan.cursor, 6);
    });

    test('a message with an unreadable date is still announced the first time', () {
      final plan = planInboxNotices([msg(2, createdAt: 'garbage')], lastNotifiedId: 0, now: now);
      expect(plan.show.length, 1);
    });
  });

  group('the check (checkDriverInbox)', () {
    late int cursor;
    late List<String> shown;
    late List<int> summaries;

    setUp(() {
      cursor = 0;
      shown = <String>[];
      summaries = <int>[];
    });

    Future<int> run(FakeInboxApi api, {bool failToShow = false}) => checkDriverInbox(
          api: api,
          readCursor: () async => cursor,
          writeCursor: (id) async => cursor = id,
          show: (id, title, body) async {
            if (failToShow) throw StateError('notification refused');
            shown.add('$id|$title|$body');
          },
          showSummary: (count) async => summaries.add(count),
          now: now,
        );

    test('announces the new unread messages, remembers the newest and returns the unread count', () async {
      final api = FakeInboxApi();
      final unread = await run(api);
      expect(unread, 2);
      expect(shown, ['2|New parking rules|From Sunday park in the north yard only.', '3|Safety meeting Sunday|Be at the main yard at 08:00.']);
      expect(cursor, 3);
      expect(api.afterIds, [0]);
    });

    test('the second check asks only for what is newer and announces nothing again', () async {
      final api = FakeInboxApi();
      await run(api);
      shown.clear();
      await run(api);
      expect(api.afterIds, [0, 3]);
      expect(shown, isEmpty);
      api.items.insert(0, msg(4, title: 'Fuel card', body: 'New cards are at the office.'));
      await run(api);
      expect(shown, ['4|Fuel card|New cards are at the office.']);
      expect(cursor, 4);
    });

    test('a long message is cut for the notice and a flood becomes one summary', () async {
      final api = FakeInboxApi(items: [msg(5, body: 'word ' * 100)]);
      await run(api);
      expect(shown.single.split('|').last.runes.length, 140);
      cursor = 0;
      shown.clear();
      final flood = FakeInboxApi(items: [for (var i = 1; i <= 6; i++) msg(i)]);
      await run(flood);
      expect(shown, isEmpty);
      expect(summaries, [6]);
      expect(cursor, 6);
    });

    test('a server or network error changes nothing and is thrown to the caller', () async {
      final api = FakeInboxApi()..error = const SocketException('offline');
      await expectLater(run(api), throwsA(isA<SocketException>()));
      expect(cursor, 0);
      expect(shown, isEmpty);
    });

    test('if the notice cannot be shown the cursor does not move, so it is tried again', () async {
      final api = FakeInboxApi();
      await expectLater(run(api, failToShow: true), throwsA(isA<StateError>()));
      expect(cursor, 0);
      await run(api);
      expect(shown.length, 2);
      expect(cursor, 3);
    });
  });

  group('the page', () {
    testWidgets('lists the messages newest first with category, new marks, meeting time and sender', (tester) async {
      await pumpInbox(tester, FakeInboxApi());
      expect(find.text('Messages'), findsOneWidget);
      expect(find.text('Safety meeting Sunday'), findsOneWidget);
      expect(find.text('New parking rules'), findsOneWidget);
      expect(find.text('Tyre offer'), findsOneWidget);
      expect(find.text('2 unread'), findsOneWidget);
      expect(find.text('New'), findsNWidgets(2));
      expect(find.text('Meeting'), findsWidgets);
      expect(find.textContaining('Meeting: 2026-12-0'), findsOneWidget);
      expect(find.textContaining('Fleet Manager'), findsNWidgets(3));
      final first = tester.getTopLeft(find.byKey(const Key('message-3'))).dy;
      final last = tester.getTopLeft(find.byKey(const Key('message-1'))).dy;
      expect(first, lessThan(last));
    });

    testWidgets('opening a new message marks it read once, and closing it again asks nothing more', (tester) async {
      final api = FakeInboxApi();
      await pumpInbox(tester, api);
      await tapKey(tester, 'message-2');
      expect(api.readIds, [2]);
      expect(find.text('New'), findsOneWidget);
      expect(find.text('1 unread'), findsOneWidget);
      await tapKey(tester, 'message-2');
      await tapKey(tester, 'message-2');
      expect(api.readIds, [2], reason: 'already read: no second call');
    });

    testWidgets('opening a message that was already read sends nothing', (tester) async {
      final api = FakeInboxApi();
      await pumpInbox(tester, api);
      await tapKey(tester, 'message-1');
      expect(api.readIds, isEmpty);
    });

    testWidgets('mark all as read', (tester) async {
      final api = FakeInboxApi();
      await pumpInbox(tester, api);
      await tapKey(tester, 'inbox-read-all');
      expect(api.readAllCalls, 1);
      expect(find.text('New'), findsNothing);
      expect(find.textContaining('unread'), findsNothing);
      final button = tester.widget<IconButton>(find.byKey(const Key('inbox-read-all')));
      expect(button.onPressed, isNull, reason: 'nothing left to mark');
    });

    testWidgets('an empty inbox says what will appear here', (tester) async {
      await pumpInbox(tester, FakeInboxApi(items: <Map<String, dynamic>>[]));
      expect(find.textContaining('No messages yet'), findsOneWidget);
    });

    testWidgets('no internet: a clear message, and refresh works once the server answers', (tester) async {
      final api = FakeInboxApi()..error = const SocketException('offline');
      await pumpInbox(tester, api);
      expect(find.textContaining('No internet connection'), findsOneWidget);
      expect(find.textContaining('No messages yet'), findsNothing, reason: 'an error is not an empty inbox');
      api.error = null;
      await tapKey(tester, 'inbox-refresh');
      expect(find.text('Tyre offer'), findsOneWidget);
      expect(find.textContaining('No internet connection'), findsNothing);
    });

    testWidgets('a refused "read" shows the message and leaves the message new', (tester) async {
      final api = FakeInboxApi()..readError = const InboxApiError('Message not found', status: 404);
      await pumpInbox(tester, api);
      await tapKey(tester, 'message-2');
      expect(find.text('Message not found'), findsOneWidget);
      expect(find.text('New'), findsNWidgets(2));
    });

    testWidgets('a long message is cut to three lines until it is opened', (tester) async {
      final api = FakeInboxApi(items: [msg(8, body: 'Please bring the vehicle to the workshop. ' * 12, readAt: '2026-11-30T10:00:00Z')]);
      await pumpInbox(tester, api);
      final closed = tester.getSize(find.byKey(const Key('message-8'))).height;
      await tapKey(tester, 'message-8');
      final opened = tester.getSize(find.byKey(const Key('message-8'))).height;
      expect(opened, greaterThan(closed));
    });

    testWidgets('arabic and urdu pages are right to left with their own words', (tester) async {
      await pumpInbox(tester, FakeInboxApi(), language: 'ar');
      expect(find.text('الرسائل'), findsOneWidget);
      expect(find.text('Messages'), findsNothing);
      expect(find.text('جديدة'), findsNWidgets(2));
      expect(Directionality.of(tester.element(find.byKey(const Key('message-2')))), TextDirection.rtl);
      await pumpInbox(tester, FakeInboxApi(), language: 'ur');
      expect(find.text('پیغامات'), findsOneWidget);
      expect(find.text('نیا'), findsNWidgets(2));
      expect(Directionality.of(tester.element(find.byKey(const Key('message-2')))), TextDirection.rtl);
    });
  });

  group('layout: small phones, large fonts, three languages', () {
    const sizes = <Size>[Size(280, 4000), Size(320, 4000), Size(360, 4000), Size(411, 4000), Size(820, 4000)];
    const scales = <double>[0.85, 1.0, 1.35, 2.0];
    const languages = <String>['en', 'ar', 'ur'];

    testWidgets('the page never overflows and every card stays inside the screen', (tester) async {
      final items = [
        msg(4,
            category: 'advertising',
            title: 'A very long title that goes on and on about the quarterly fleet safety meeting and everything else',
            body: 'Please read this carefully before you start the next trip. ' * 8,
            meetingAt: '2026-12-06T05:00:00Z',
            sender: 'Fleet Manager of the Eastern Region Operations Office'),
        msg(3, category: 'meeting', title: 'اجتماع السلامة يوم الأحد في الساحة الرئيسية', body: 'الرجاء الحضور في الثامنة صباحًا ' * 6),
        msg(2),
        msg(1, category: 'recognition', readAt: '2026-11-29T10:00:00Z'),
      ];
      for (final size in sizes) {
        for (final scale in scales) {
          for (final language in languages) {
            await pumpInbox(tester, FakeInboxApi(items: items.map((i) => Map<String, dynamic>.from(i)).toList()),
                language: language, size: size, fontScale: scale);
            final where = '${size.width.toInt()}px x$scale $language';
            expect(tester.takeException(), isNull, reason: where);
            for (final id in [4, 3, 2, 1]) {
              final rect = tester.getRect(find.byKey(Key('message-$id')));
              expect(rect.left, greaterThanOrEqualTo(0), reason: 'message $id $where');
              expect(rect.right, lessThanOrEqualTo(size.width), reason: 'message $id $where');
            }
            await tapKey(tester, 'message-4');
            expect(tester.takeException(), isNull, reason: 'opened: $where');
          }
        }
      }
    });
  });

  group('the redesign', () {
    test('every category has its own picture and colour', () {
      const categories = ['announcement', 'advertising', 'meeting', 'recognition', 'other'];
      expect({for (final c in categories) inboxCategoryIcon(c)}.length, categories.length);
      expect({for (final c in categories) inboxCategoryColor(c)}.length, categories.length);
    });

    testWidgets('each card shows the picture of its category', (tester) async {
      await pumpInbox(tester, FakeInboxApi());
      for (final id in [1, 2, 3]) {
        expect(find.descendant(of: find.byKey(Key('message-$id')), matching: find.byType(Icon)), findsWidgets);
      }
      expect(find.byIcon(Icons.mark_email_unread_rounded), findsOneWidget, reason: 'the unread strip');
    });
  });
}
