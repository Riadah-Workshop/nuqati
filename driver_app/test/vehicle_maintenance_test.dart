// The driver app's "Periodic maintenance" page (vehicle_maintenance.dart): the rules and words (plain functions), the page and the new
// battery / new tyres form with a fake server and a fake camera, and the layout on small phones, large fonts, Arabic and Urdu.
// Run by CI (ci-flutter.yml, job "Driver app analyze"): `flutter test test/vehicle_maintenance_test.dart`.
//
// The test font in flutter_test (Ahem) draws every character as a full-size square, which is wider than any real font, so passing here
// is a conservative result.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';
import 'package:nuqati_driver/vehicle_maintenance.dart';

/// A real 1x1 PNG, so "the photo is a PNG" and "the page shows a thumbnail" are tested with true image bytes.
final Uint8List png = base64Decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==');
final DateTime today = DateTime(2026, 11, 30);

Map<String, dynamic> sampleHistory({List<String> canAdd = const ['BATTERY', 'TYRES']}) => <String, dynamic>{
      'vehicle': {'id': 7, 'plate_number': 'ABC 1234', 'make_model': 'Toyota Hilux', 'odometer_km': 84000},
      'can_add': canAdd,
      'schedules': [
        {
          'id': 1,
          'service_type': 'ENGINE_OIL',
          'interval_km': 10000,
          'last_service_km': 80000,
          'warning_before_km': 1000,
          'next_due_km': 90000,
          'current_odometer_km': 84000,
          'remaining_km': 6000,
          'status': 'OK',
        },
        {
          'id': 2,
          'service_type': 'SPARK_PLUGS',
          'interval_km': 30000,
          'last_service_km': 50000,
          'warning_before_km': 2000,
          'next_due_km': 80000,
          'current_odometer_km': 84000,
          'remaining_km': -4000,
          'status': 'OVERDUE',
        },
      ],
      'records': [
        {
          'id': 11,
          'vehicle_id': 7,
          'kind': 'BATTERY',
          'odometer_km': 83000,
          'serviced_on': '2026-11-01',
          'warranty_months': 12,
          'warranty_until': '2027-11-01',
          'warranty_status': 'active',
          'detail': 'Varta 80Ah',
          'files': 0,
          'invoices': 0,
          'needs_invoice': true,
          'recorded_by_role': 'driver',
          'created_at': '2026-11-01T08:00:00Z',
          'voided': false,
          'mine': true,
        },
        {
          'id': 12,
          'vehicle_id': 7,
          'kind': 'TYRES',
          'odometer_km': 60000,
          'serviced_on': '2026-03-10',
          'warranty_months': null,
          'warranty_until': null,
          'warranty_status': 'none',
          'detail': '',
          'files': 1,
          'invoices': 1,
          'needs_invoice': false,
          'recorded_by_role': 'manager',
          'created_at': '2026-03-10T08:00:00Z',
          'voided': false,
          'mine': false,
        },
      ],
      'warranties': [
        {'kind': 'BATTERY', 'warranty_until': '2027-11-01', 'status': 'active'},
      ],
    };

class FakeService implements VehicleServiceApi {
  FakeService({Map<String, dynamic>? data}) : data = data ?? sampleHistory();

  Map<String, dynamic> data;
  Object? historyError;
  Object? addError;
  Object? filesError;
  List<Map<String, dynamic>> fileItems = [
    {'id': 5, 'category': 'invoice', 'mime_type': 'image/png', 'size_bytes': png.length, 'created_at': '2026-11-30T10:00:00Z'},
  ];
  final List<Map<String, dynamic>> added = <Map<String, dynamic>>[];
  final List<List<Map<String, String>>> fileCalls = <List<Map<String, String>>>[];
  int historyCalls = 0;

  @override
  Future<Map<String, dynamic>> history() async {
    historyCalls += 1;
    final error = historyError;
    if (error != null) throw error;
    return data;
  }

  @override
  Future<Map<String, dynamic>> addRecord(Map<String, dynamic> body) async {
    final error = addError;
    if (error != null) throw error;
    added.add(body);
    // The server moves the odometer up and shows the new record in the history.
    final vehicle = Map<String, dynamic>.from(data['vehicle'] as Map);
    vehicle['odometer_km'] = body['odometer_km'];
    final records = List<Map<String, dynamic>>.from((data['records'] as List).map((e) => Map<String, dynamic>.from(e as Map)));
    records.insert(0, {
      'id': 99,
      'vehicle_id': 7,
      'kind': body['kind'],
      'odometer_km': body['odometer_km'],
      'serviced_on': body['serviced_on'],
      'warranty_months': body['warranty_months'],
      'warranty_until': null,
      'warranty_status': 'none',
      'detail': body['detail'],
      'files': (body['attachments'] as List).length,
      'invoices': (body['attachments'] as List).length,
      'needs_invoice': (body['attachments'] as List).isEmpty,
      'recorded_by_role': 'driver',
      'created_at': '2026-11-30T10:00:00Z',
      'voided': false,
      'mine': true,
    });
    data = {...data, 'vehicle': vehicle, 'records': records};
    return {'id': 99, 'kind': body['kind'], 'odometer_km': body['odometer_km'], 'schedule_updated': false, 'warranty_until': null};
  }

  @override
  Future<Map<String, dynamic>> addFiles(int recordId, List<Map<String, String>> attachments) async {
    final error = filesError;
    if (error != null) throw error;
    fileCalls.add(attachments);
    return {'record_id': recordId, 'added': attachments.length};
  }

  @override
  Future<List<Map<String, dynamic>>> files(int recordId) async => fileItems;

  @override
  Future<Uint8List> fileBytes(int recordId, int fileId) async => png;
}

Future<void> pumpPage(
  WidgetTester tester,
  FakeService service, {
  String language = 'en',
  Size size = const Size(400, 4000),
  double fontScale = 1.0,
  Future<Uint8List?> Function()? pickPhoto,
}) async {
  // Tall on purpose: the lists build lazily, so a tall window builds (and measures) every card.
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    MaterialApp(
      // A new key every time: a second pump in the same test must start from a fresh navigator, not from the form left open before.
      key: UniqueKey(),
      debugShowCheckedModeBanner: false,
      builder: (context, app) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(fontScale)),
        child: Builder(builder: (inner) => nuqatiClampTextScale(inner, app)),
      ),
      home: VehicleMaintenancePage(
        language: language,
        service: service,
        pickPhoto: pickPhoto ?? () async => png,
        today: today,
      ),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> tapKey(WidgetTester tester, String key) async {
  final finder = find.byKey(Key(key));
  expect(finder, findsOneWidget, reason: 'button $key');
  await tester.ensureVisible(finder);
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

void main() {
  group('rules and words', () {
    test('formatKm groups thousands and shows a dash for nothing', () {
      expect(formatKm(84000), '84,000');
      expect(formatKm(1234567), '1,234,567');
      expect(formatKm(950), '950');
      expect(formatKm(0), '0');
      expect(formatKm(null), '—');
      expect(formatKm(-4000), '-4,000');
    });

    test('isoDay and parseIsoDay round trip and refuse impossible days', () {
      expect(isoDay(DateTime(2026, 3, 9)), '2026-03-09');
      expect(parseIsoDay('2026-03-09'), DateTime(2026, 3, 9));
      expect(parseIsoDay('2026-02-30'), isNull);
      expect(parseIsoDay('2026-13-01'), isNull);
      expect(parseIsoDay('09/03/2026'), isNull);
      expect(parseIsoDay(''), isNull);
    });

    test('photoMimeType reads the PNG signature, everything else is a camera JPEG', () {
      expect(photoMimeType(png), 'image/png');
      expect(photoMimeType(Uint8List.fromList([0xff, 0xd8, 0xff, 0xe0, 0, 0])), 'image/jpeg');
      expect(photoMimeType(Uint8List(0)), 'image/jpeg');
    });

    test('attachmentFor builds the server body and the base64 decodes back to the same bytes', () {
      final item = attachmentFor('invoice', png);
      expect(item.keys.toSet(), {'category', 'mime_type', 'data_base64'});
      expect(item['category'], 'invoice');
      expect(item['mime_type'], 'image/png');
      expect(base64Decode(item['data_base64']!), png);
    });

    test('the photo cap is the server cap', () {
      expect(maxServicePhotoBytes, 950000);
    });

    String? problem({
      String odometer = '85000',
      double? current = 84000,
      DateTime? date,
      String months = '',
      String detail = '',
      String language = 'en',
    }) =>
        serviceFormProblem(
          language: language,
          odometerText: odometer,
          currentKm: current,
          date: date ?? today,
          today: today,
          monthsText: months,
          detail: detail,
        );

    test('a good form has no problem', () {
      expect(problem(), isNull);
      expect(problem(odometer: '84000'), isNull, reason: 'the same reading as recorded is allowed');
      expect(problem(months: '12', detail: 'Varta 80Ah'), isNull);
      expect(problem(current: null), isNull, reason: 'no recorded reading: nothing to compare with');
      expect(problem(date: today.add(const Duration(days: 1))), isNull, reason: 'one day of slack for time zones');
    });

    test('the odometer must be a number, not lower than the recorded one, and not absurd', () {
      expect(problem(odometer: ''), contains('odometer'));
      expect(problem(odometer: 'abc'), contains('odometer'));
      expect(problem(odometer: '-5'), contains('odometer'));
      expect(problem(odometer: '3000001'), contains('odometer'));
      expect(problem(odometer: '83999'), contains('cannot be lower than the recorded 84,000'));
    });

    test('the date cannot be in the future or more than 15 years back', () {
      expect(problem(date: today.add(const Duration(days: 2))), contains('future'));
      expect(problem(date: DateTime(2010, 1, 1)), contains('15 years'));
    });

    test('the warranty is 0 to 120 months and the note is at most 240 characters', () {
      expect(problem(months: '0'), isNull);
      expect(problem(months: '120'), isNull);
      expect(problem(months: '121'), contains('120'));
      expect(problem(months: 'x'), contains('120'));
      expect(problem(detail: 'x' * 240), isNull);
      expect(problem(detail: 'x' * 241), contains('240'));
    });

    test('the same problems are said in Arabic and Urdu', () {
      final ar = problem(odometer: '', language: 'ar')!;
      final ur = problem(odometer: '', language: 'ur')!;
      expect(RegExp(r'[؀-ۿ]').hasMatch(ar), isTrue);
      expect(RegExp(r'[؀-ۿ]').hasMatch(ur), isTrue);
      expect(ar, isNot(ur));
    });

    test('names for kinds and statuses exist in three languages, and an unknown one is shown as it is', () {
      for (final kind in ['BATTERY', 'TYRES', 'ENGINE_OIL', 'SPARK_PLUGS', 'TRANSMISSION_OIL']) {
        final en = serviceKindName('en', kind);
        final ar = serviceKindName('ar', kind);
        final ur = serviceKindName('ur', kind);
        expect({en, ar, ur}.length, 3, reason: kind);
        expect(en, isNot(kind));
      }
      expect(serviceKindName('en', 'WIPERS'), 'WIPERS');
      for (final status in ['active', 'expiring', 'expired', 'none']) {
        expect({warrantyStatusName('en', status), warrantyStatusName('ar', status), warrantyStatusName('ur', status)}.length, 3, reason: status);
      }
      for (final status in ['OK', 'DUE_SOON', 'OVERDUE', 'UNKNOWN']) {
        expect({scheduleStatusName('en', status), scheduleStatusName('ar', status), scheduleStatusName('ur', status)}.length, 3, reason: status);
      }
    });

    test('problems are explained: no internet, no answer in time, the server message', () {
      expect(maintenanceProblemText('en', const SocketException('x')), contains('No internet'));
      expect(maintenanceProblemText('en', TimeoutException('x')), contains('did not answer'));
      expect(maintenanceProblemText('en', const ServiceApiError('The odometer is lower', status: 400)), 'The odometer is lower');
      expect(maintenanceProblemText('ar', const SocketException('x')), isNot(contains('No internet')));
    });
  });

  group('the page', () {
    testWidgets('shows the vehicle, both buttons, warranties, reminders and the history', (tester) async {
      await pumpPage(tester, FakeService());
      expect(find.text('Periodic maintenance'), findsOneWidget);
      expect(find.text('ABC 1234'), findsOneWidget);
      expect(find.text('Toyota Hilux'), findsOneWidget);
      expect(find.textContaining('84,000'), findsWidgets);
      expect(find.byKey(const Key('add-battery')), findsOneWidget);
      expect(find.byKey(const Key('add-tyres')), findsOneWidget);
      expect(find.text('Warranties'), findsOneWidget);
      expect(find.text('Service reminders'), findsOneWidget);
      expect(find.text('Engine oil'), findsOneWidget);
      expect(find.text('Spark plugs'), findsOneWidget);
      expect(find.text('Overdue'), findsOneWidget);
      expect(find.text('Service history'), findsOneWidget);
      expect(find.text('Varta 80Ah'), findsOneWidget);
      expect(find.text('Needs invoice'), findsOneWidget);
      expect(find.text('Invoice attached'), findsOneWidget);
      expect(find.text('Recorded by the company'), findsOneWidget);
    });

    testWidgets('the papers of every record can be opened, but only his own records can get new ones', (tester) async {
      await pumpPage(tester, FakeService());
      expect(find.byKey(const Key('add-invoice-11')), findsOneWidget, reason: 'his own record without an invoice');
      expect(find.byKey(const Key('add-invoice-12')), findsNothing, reason: 'recorded by the manager: read-only for him');
      expect(find.byKey(const Key('view-files-12')), findsOneWidget, reason: 'the vehicle\'s papers, whoever made the record');
      expect(find.byKey(const Key('view-files-11')), findsNothing, reason: 'no files on that record yet');
    });

    testWidgets('a driver who has just received the vehicle opens an earlier record\'s invoice photo', (tester) async {
      await pumpPage(tester, FakeService());
      await tapKey(tester, 'view-files-12');
      expect(find.text('Invoice and warranty files'), findsOneWidget);
      expect(find.byType(Image), findsOneWidget);
      await tester.tap(find.text('Close'));
      await tester.pumpAndSettle();
      expect(find.text('Invoice and warranty files'), findsNothing);
    });

    testWidgets('a PDF cannot be drawn in the app: the driver is told where to open it', (tester) async {
      final service = FakeService()
        ..fileItems = [
          {'id': 6, 'category': 'invoice', 'mime_type': 'application/pdf', 'size_bytes': 5000, 'created_at': '2026-11-30T10:00:00Z'},
        ];
      await pumpPage(tester, service);
      await tapKey(tester, 'view-files-12');
      expect(find.textContaining('PDF file(s) cannot be shown in the app'), findsOneWidget);
      expect(find.byType(Image), findsNothing);
    });

    testWidgets('the server decides which buttons exist (can_add)', (tester) async {
      await pumpPage(tester, FakeService(data: sampleHistory(canAdd: const ['BATTERY'])));
      expect(find.byKey(const Key('add-battery')), findsOneWidget);
      expect(find.byKey(const Key('add-tyres')), findsNothing);
    });

    testWidgets('an empty history says what to do', (tester) async {
      final data = sampleHistory();
      data['records'] = <Map<String, dynamic>>[];
      data['warranties'] = <Map<String, dynamic>>[];
      data['schedules'] = <Map<String, dynamic>>[];
      await pumpPage(tester, FakeService(data: data));
      expect(find.textContaining('Nothing is recorded yet'), findsOneWidget);
      expect(find.text('Warranties'), findsNothing);
      expect(find.text('Service reminders'), findsNothing);
    });

    testWidgets('a driver without a vehicle is told to receive one first and can try again', (tester) async {
      final service = FakeService()..historyError = const ServiceApiError('No vehicle assigned to this driver', status: 404);
      await pumpPage(tester, service);
      expect(find.textContaining('No vehicle is linked to you'), findsOneWidget);
      expect(find.byKey(const Key('add-battery')), findsNothing);
      service.historyError = null;
      await tapKey(tester, 'retry');
      expect(find.text('ABC 1234'), findsOneWidget);
      expect(find.textContaining('No vehicle is linked to you'), findsNothing);
      expect(service.historyCalls, 2);
    });

    testWidgets('no internet: a clear message and no vehicle shown', (tester) async {
      final service = FakeService()..historyError = const SocketException('offline');
      await pumpPage(tester, service);
      expect(find.textContaining('No internet connection'), findsOneWidget);
      expect(find.byKey(const Key('retry')), findsOneWidget);
    });

    testWidgets('adding an invoice later sends one invoice photo for that record and refreshes', (tester) async {
      final service = FakeService();
      await pumpPage(tester, service);
      await tapKey(tester, 'add-invoice-11');
      expect(service.fileCalls.length, 1);
      expect(service.fileCalls.single.single['category'], 'invoice');
      expect(service.fileCalls.single.single['mime_type'], 'image/png');
      expect(find.text('The invoice was added.'), findsOneWidget);
      expect(service.historyCalls, 2);
    });

    testWidgets('closing the camera without a photo sends nothing', (tester) async {
      final service = FakeService();
      await pumpPage(tester, service, pickPhoto: () async => null);
      await tapKey(tester, 'add-invoice-11');
      expect(service.fileCalls, isEmpty);
      expect(find.text('The invoice was added.'), findsNothing);
    });

    testWidgets('a refused upload shows the server message and keeps the page', (tester) async {
      final service = FakeService()..filesError = const ServiceApiError('A record can hold at most 6 files', status: 400);
      await pumpPage(tester, service);
      await tapKey(tester, 'add-invoice-11');
      expect(find.text('A record can hold at most 6 files'), findsOneWidget);
      expect(find.byKey(const Key('add-battery')), findsOneWidget);
    });

    testWidgets('arabic and urdu pages are right to left with their own words', (tester) async {
      await pumpPage(tester, FakeService(), language: 'ar');
      expect(find.text('الصيانة الدورية'), findsOneWidget);
      expect(find.text('Periodic maintenance'), findsNothing);
      expect(Directionality.of(tester.element(find.byKey(const Key('add-battery')))), TextDirection.rtl);
      await pumpPage(tester, FakeService(), language: 'ur');
      expect(find.text('دوری دیکھ بھال'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byKey(const Key('add-battery')))), TextDirection.rtl);
    });
  });

  group('the reminders in plain words', () {
    Map<String, dynamic> sched(String type, String status, num? remaining) => <String, dynamic>{
          'service_type': type,
          'status': status,
          'remaining_km': remaining,
          'interval_km': 10000,
          'last_service_km': 80000,
          'current_odometer_km': 84000,
          'next_due_km': 90000,
          'warning_before_km': 1000,
        };
    final arabic = RegExp(r'[؀-ۿ]');

    test('every status gets one of the four levels, and the colours are the same everywhere', () {
      expect(scheduleLevel('OK'), NuqatiLevel.ok);
      expect(scheduleLevel('DUE_SOON'), NuqatiLevel.soon);
      expect(scheduleLevel('OVERDUE'), NuqatiLevel.overdue);
      expect(scheduleLevel('UNKNOWN'), NuqatiLevel.info);
      expect(warrantyLevel('active'), NuqatiLevel.ok);
      expect(warrantyLevel('expiring'), NuqatiLevel.soon);
      expect(warrantyLevel('expired'), NuqatiLevel.overdue);
      expect(warrantyLevel('none'), NuqatiLevel.info);
      expect({for (final level in NuqatiLevel.values) nuqatiLevelColor(level)}.length, NuqatiLevel.values.length);
    });

    test('the bar shows how much of the interval is driven, from 0 to 1, and nothing without numbers', () {
      expect(serviceProgress(sched('ENGINE_OIL', 'OK', 6000)), closeTo(0.4, 0.0001));
      final overdue = sched('SPARK_PLUGS', 'OVERDUE', -4000)
        ..['interval_km'] = 30000
        ..['last_service_km'] = 50000;
      expect(serviceProgress(overdue), 1.0, reason: 'more than the whole interval is a full bar, not a bar that runs out of its frame');
      expect(serviceProgress(sched('X', 'OK', 1)..['current_odometer_km'] = 79000), 0.0, reason: 'never below empty');
      expect(serviceProgress(sched('X', 'UNKNOWN', null)..['last_service_km'] = null), isNull);
      expect(serviceProgress(sched('X', 'OK', 1)..['interval_km'] = 0), isNull);
      expect(serviceProgress(<String, dynamic>{}), isNull);
    });

    test('what is left is one short sentence in each language', () {
      expect(remainingText('en', 6000), '6,000 km left');
      expect(remainingText('en', -4000), 'Overdue by 4,000 km');
      expect(remainingText('en', 0), 'Overdue by 0 km', reason: 'exactly at the limit counts as due now');
      expect(remainingText('en', null), 'Enter the odometer to see this');
      expect(remainingText('ar', 6000), contains('كم'));
      expect(remainingText('ar', -4000), contains('متأخرة'));
      expect(remainingText('ur', 6000), contains('کلومیٹر'));
      expect(remainingText('ur', -4000), contains('تاخیر'));
      expect(arabic.hasMatch(remainingText('ar', null)), isTrue);
      expect(arabic.hasMatch(remainingText('ur', null)), isTrue);
    });

    test('the most urgent comes first: overdue, due soon, fine, unknown; the nearest first inside a group; the input is left alone', () {
      final input = [
        sched('A_OK_FAR', 'OK', 6000),
        sched('B_UNKNOWN', 'UNKNOWN', null),
        sched('C_OVERDUE', 'OVERDUE', -100),
        sched('D_SOON', 'DUE_SOON', 500),
        sched('E_OK_NEAR', 'OK', 2000),
        sched('F_OVERDUE_MORE', 'OVERDUE', -4000),
      ];
      final sorted = sortSchedules(input).map((s) => s['service_type']).toList();
      expect(sorted, ['F_OVERDUE_MORE', 'C_OVERDUE', 'D_SOON', 'E_OK_NEAR', 'A_OK_FAR', 'B_UNKNOWN']);
      expect(input.first['service_type'], 'A_OK_FAR');
    });

    test('the answer at the top of the page', () {
      expect(maintenanceSummary('en', const []), isNull);

      final one = maintenanceSummary('en', [sched('ENGINE_OIL', 'OK', 6000), sched('SPARK_PLUGS', 'OVERDUE', -4000)])!;
      expect(one.level, NuqatiLevel.overdue);
      expect(one.title, 'Overdue: Spark plugs');
      expect(one.subtitle, 'Overdue by 4,000 km');

      final two = maintenanceSummary('en', [sched('ENGINE_OIL', 'OVERDUE', -100), sched('SPARK_PLUGS', 'OVERDUE', -4000), sched('TRANSMISSION_OIL', 'OK', 9000)])!;
      expect(two.level, NuqatiLevel.overdue);
      expect(two.title, '2 services are overdue');
      expect(two.subtitle, contains('Engine oil'));
      expect(two.subtitle, contains('Spark plugs'));

      final soon = maintenanceSummary('en', [sched('ENGINE_OIL', 'DUE_SOON', 800), sched('SPARK_PLUGS', 'OK', 9000)])!;
      expect(soon.level, NuqatiLevel.soon);
      expect(soon.title, 'Due soon: Engine oil');
      expect(soon.subtitle, '800 km left');

      final soonMany = maintenanceSummary('en', [sched('ENGINE_OIL', 'DUE_SOON', 800), sched('SPARK_PLUGS', 'DUE_SOON', 900)])!;
      expect(soonMany.title, '2 services are due soon');

      final fine = maintenanceSummary('en', [sched('ENGINE_OIL', 'OK', 6000), sched('SPARK_PLUGS', 'OK', 9000)])!;
      expect(fine.level, NuqatiLevel.ok);
      expect(fine.title, 'All services are up to date');
      expect(fine.subtitle, 'Next: Engine oil in 6,000 km');

      final unknown = maintenanceSummary('en', [sched('ENGINE_OIL', 'UNKNOWN', null)])!;
      expect(unknown.level, NuqatiLevel.info);
      expect(unknown.title, 'Waiting for the odometer reading');
    });

    test('the same answers exist in Arabic and Urdu', () {
      for (final language in ['ar', 'ur']) {
        for (final schedules in [
          [sched('ENGINE_OIL', 'OVERDUE', -4000)],
          [sched('ENGINE_OIL', 'OVERDUE', -4000), sched('SPARK_PLUGS', 'OVERDUE', -5000)],
          [sched('ENGINE_OIL', 'DUE_SOON', 500)],
          [sched('ENGINE_OIL', 'DUE_SOON', 500), sched('SPARK_PLUGS', 'DUE_SOON', 600)],
          [sched('ENGINE_OIL', 'OK', 6000)],
          [sched('ENGINE_OIL', 'UNKNOWN', null)],
        ]) {
          final summary = maintenanceSummary(language, schedules)!;
          expect(arabic.hasMatch(summary.title), isTrue, reason: '$language ${summary.title}');
          expect(summary.title, isNot(contains('services')), reason: language);
        }
      }
    });
  });

  group('the page is read top to bottom: vehicle, answer, reminders, then the rare actions', () {
    Map<String, dynamic> manyRecords(int count) {
      final data = sampleHistory();
      data['records'] = [
        for (var i = 0; i < count; i++)
          <String, dynamic>{
            'id': 21 + i,
            'vehicle_id': 7,
            'kind': i.isEven ? 'BATTERY' : 'TYRES',
            'odometer_km': 70000 + i * 1000,
            'serviced_on': '2026-0${9 - i}-01',
            'warranty_months': null,
            'warranty_until': null,
            'warranty_status': 'none',
            'detail': '',
            'files': 0,
            'invoices': 1,
            'needs_invoice': false,
            'recorded_by_role': 'driver',
            'created_at': '2026-09-01T08:00:00Z',
            'voided': false,
            'mine': true,
          },
      ];
      return data;
    }

    testWidgets('the answer is a banner in the colour of the worst reminder', (tester) async {
      await pumpPage(tester, FakeService());
      final banner = tester.widget<NuqatiStatusBanner>(find.byKey(const Key('summary')));
      expect(banner.level, NuqatiLevel.overdue);
      expect(banner.title, 'Overdue: Spark plugs');

      final fine = sampleHistory();
      fine['schedules'] = [
        {'service_type': 'ENGINE_OIL', 'interval_km': 10000, 'last_service_km': 80000, 'next_due_km': 90000, 'current_odometer_km': 84000, 'remaining_km': 6000, 'status': 'OK'},
      ];
      await pumpPage(tester, FakeService(data: fine));
      expect(tester.widget<NuqatiStatusBanner>(find.byKey(const Key('summary'))).level, NuqatiLevel.ok);
      expect(find.text('All services are up to date'), findsOneWidget);
    });

    testWidgets('reminders show what is left in km and a progress bar, the overdue one first', (tester) async {
      await pumpPage(tester, FakeService());
      expect(find.text('6,000 km left'), findsOneWidget);
      expect(find.text('Overdue by 4,000 km'), findsWidgets, reason: 'in the banner and in the reminder');
      expect(find.byType(LinearProgressIndicator), findsNWidgets(2));
      expect(tester.getTopLeft(find.text('Spark plugs')).dy, lessThan(tester.getTopLeft(find.text('Engine oil')).dy));
    });

    testWidgets('the order on the screen', (tester) async {
      await pumpPage(tester, FakeService());
      final vehicle = tester.getTopLeft(find.text('ABC 1234')).dy;
      final banner = tester.getTopLeft(find.byKey(const Key('summary'))).dy;
      final reminders = tester.getTopLeft(find.text('Service reminders')).dy;
      final actions = tester.getTopLeft(find.byKey(const Key('add-battery'))).dy;
      final history = tester.getTopLeft(find.text('Service history')).dy;
      expect(vehicle, lessThan(banner));
      expect(banner, lessThan(reminders));
      expect(reminders, lessThan(actions));
      expect(actions, lessThan(history));
    });

    testWidgets('new battery and new tyres are two tiles side by side, about the same size', (tester) async {
      await pumpPage(tester, FakeService());
      final battery = tester.getRect(find.byKey(const Key('add-battery')));
      final tyres = tester.getRect(find.byKey(const Key('add-tyres')));
      expect(battery.top, tyres.top);
      expect(battery.height, tyres.height);
      expect((battery.width - tyres.width).abs(), lessThan(1));
      expect(battery.left, isNot(tyres.left));
      expect(battery.height, greaterThanOrEqualTo(48), reason: 'big enough for a thumb');
    });

    testWidgets('the history shows the newest three; "Show all" shows the rest and "Show fewer" folds it again', (tester) async {
      await pumpPage(tester, FakeService(data: manyRecords(5)));
      for (final id in [21, 22, 23]) {
        expect(find.byKey(Key('add-invoice-$id')), findsOneWidget, reason: 'his own newest records');
      }
      for (final id in [24, 25]) {
        expect(find.byKey(Key('add-invoice-$id')), findsNothing, reason: 'older records are folded');
      }
      expect(find.textContaining('2026-09-01'), findsOneWidget);
      expect(find.textContaining('2026-08-01'), findsOneWidget);
      expect(find.textContaining('2026-07-01'), findsOneWidget);
      expect(find.textContaining('2026-06-01'), findsNothing);
      expect(find.textContaining('2026-05-01'), findsNothing);
      expect(find.text('Show all (5)'), findsOneWidget);
      await tapKey(tester, 'toggle-history');
      expect(find.textContaining('2026-06-01'), findsOneWidget);
      expect(find.textContaining('2026-05-01'), findsOneWidget);
      expect(find.text('Show fewer'), findsOneWidget);
      await tapKey(tester, 'toggle-history');
      expect(find.textContaining('2026-05-01'), findsNothing);
    });

    testWidgets('three records or fewer have nothing to fold', (tester) async {
      await pumpPage(tester, FakeService(data: manyRecords(3)));
      expect(find.byKey(const Key('toggle-history')), findsNothing);
    });

    testWidgets('a record that needs an invoice is marked, and the button to add it is right there', (tester) async {
      await pumpPage(tester, FakeService());
      expect(find.text('Needs invoice'), findsOneWidget);
      expect(find.byKey(const Key('add-invoice-11')), findsOneWidget);
    });

    testWidgets('the "online only" note is a quiet line at the bottom, not a headline', (tester) async {
      await pumpPage(tester, FakeService());
      expect(find.text('ONLINE ONLY · verified with Nuqati'), findsNothing);
      expect(find.text('Online only · verified with Nuqati'), findsOneWidget);
      expect(tester.getTopLeft(find.text('Online only · verified with Nuqati')).dy, greaterThan(tester.getTopLeft(find.text('Service history')).dy));
    });

    testWidgets('arabic and urdu say the answer in their own words', (tester) async {
      await pumpPage(tester, FakeService(), language: 'ar');
      expect(find.textContaining('متأخرة'), findsWidgets);
      expect(find.text('Overdue: Spark plugs'), findsNothing);
      await pumpPage(tester, FakeService(), language: 'ur');
      expect(find.textContaining('تاخیر'), findsWidgets);
    });

    testWidgets('long histories and long lists never overflow on a small phone at a large font', (tester) async {
      for (final size in const [Size(280, 4000), Size(360, 4000)]) {
        for (final scale in const [1.0, 1.35, 2.0]) {
          for (final language in const ['en', 'ar', 'ur']) {
            await pumpPage(tester, FakeService(data: manyRecords(6)), language: language, size: size, fontScale: scale);
            await tapKey(tester, 'toggle-history');
            expect(tester.takeException(), isNull, reason: '${size.width.toInt()}px x$scale $language');
          }
        }
      }
    });
  });

  group('the new battery / new tyres form', () {
    Future<void> openBattery(WidgetTester tester, FakeService service, {String language = 'en'}) async {
      await pumpPage(tester, service, language: language);
      await tapKey(tester, 'add-battery');
    }

    testWidgets('the battery button opens the battery form and the tyres button the tyres form', (tester) async {
      final service = FakeService();
      await openBattery(tester, service);
      expect(find.text('New battery'), findsOneWidget);
      expect(find.byKey(const Key('odometer')), findsOneWidget);
      expect(find.byKey(const Key('months')), findsOneWidget);
      expect(find.byKey(const Key('photo-invoice')), findsOneWidget);
      expect(find.byKey(const Key('photo-warranty')), findsOneWidget);
      tester.state<NavigatorState>(find.byType(Navigator)).pop();
      await tester.pumpAndSettle();
      await tapKey(tester, 'add-tyres');
      expect(find.text('New tyres'), findsOneWidget);
    });

    testWidgets('a reading lower than the recorded one is refused on the phone, nothing is sent', (tester) async {
      final service = FakeService();
      await openBattery(tester, service);
      await tester.enterText(find.byKey(const Key('odometer')), '80000');
      await tapKey(tester, 'save');
      expect(find.textContaining('cannot be lower than the recorded 84,000'), findsOneWidget);
      expect(service.added, isEmpty);
    });

    testWidgets('an empty odometer is refused', (tester) async {
      final service = FakeService();
      await openBattery(tester, service);
      await tapKey(tester, 'save');
      expect(find.textContaining('Enter the current odometer'), findsOneWidget);
      expect(service.added, isEmpty);
    });

    testWidgets('saving without a photo asks first, "Back" sends nothing, "Save without invoice" sends the record with no files', (tester) async {
      final service = FakeService();
      await openBattery(tester, service);
      await tester.enterText(find.byKey(const Key('odometer')), '85000');
      await tapKey(tester, 'save');
      expect(find.text('No invoice photo'), findsOneWidget);
      await tester.tap(find.text('Back'));
      await tester.pumpAndSettle();
      expect(service.added, isEmpty);
      expect(find.byKey(const Key('odometer')), findsOneWidget, reason: 'still on the form');

      await tapKey(tester, 'save');
      await tapKey(tester, 'save-without-invoice');
      expect(service.added.length, 1);
      final body = service.added.single;
      expect(body['kind'], 'BATTERY');
      expect(body['odometer_km'], 85000.0);
      expect(body['serviced_on'], '2026-11-30');
      expect(body['detail'], '');
      expect(body['attachments'], isEmpty);
      expect(body.containsKey('warranty_months'), isFalse, reason: 'no warranty typed');
      // Back on the page: it was refreshed, the odometer moved up and the new record is flagged.
      expect(find.text('Saved. It is now in the vehicle history.'), findsOneWidget);
      expect(find.textContaining('85,000'), findsWidgets);
      expect(find.text('Needs invoice'), findsNWidgets(2));
    });

    testWidgets('with a warranty and two photos the body carries both, as the server expects', (tester) async {
      final service = FakeService();
      await openBattery(tester, service);
      await tester.enterText(find.byKey(const Key('odometer')), '84000');
      await tester.enterText(find.byKey(const Key('months')), '12');
      await tester.enterText(find.byKey(const Key('detail')), '  Varta 80Ah  ');
      await tapKey(tester, 'photo-invoice');
      await tapKey(tester, 'photo-warranty');
      expect(find.byType(Image), findsNWidgets(2));
      await tapKey(tester, 'save');
      expect(find.text('No invoice photo'), findsNothing, reason: 'there are photos, no question');
      final body = service.added.single;
      expect(body['odometer_km'], 84000.0);
      expect(body['warranty_months'], 12);
      expect(body['detail'], 'Varta 80Ah');
      final attachments = body['attachments'] as List;
      expect(attachments.length, 2);
      expect((attachments[0] as Map)['category'], 'invoice');
      expect((attachments[1] as Map)['category'], 'warranty');
      expect(base64Decode((attachments[0] as Map)['data_base64'] as String), png);
    });

    testWidgets('a photo can be removed before saving', (tester) async {
      final service = FakeService();
      await openBattery(tester, service);
      await tapKey(tester, 'photo-invoice');
      expect(find.byType(Image), findsOneWidget);
      await tapKey(tester, 'remove-photo-0');
      expect(find.byType(Image), findsNothing);
    });

    testWidgets('at most 3 photos', (tester) async {
      final service = FakeService();
      await openBattery(tester, service);
      for (var i = 0; i < 3; i++) {
        await tapKey(tester, 'photo-invoice');
      }
      expect(find.byType(Image), findsNWidgets(3));
      await tapKey(tester, 'photo-warranty');
      expect(find.text('Up to 3 photos.'), findsOneWidget);
      expect(find.byType(Image), findsNWidgets(3));
    });

    testWidgets('the tyres form sends TYRES', (tester) async {
      final service = FakeService();
      await pumpPage(tester, service);
      await tapKey(tester, 'add-tyres');
      await tester.enterText(find.byKey(const Key('odometer')), '90000');
      await tapKey(tester, 'photo-invoice');
      await tapKey(tester, 'save');
      expect(service.added.single['kind'], 'TYRES');
      expect(service.added.single['odometer_km'], 90000.0);
    });

    testWidgets('the server\'s refusal stays on the form with its message, and the driver can fix and send again', (tester) async {
      final service = FakeService()..addError = const ServiceApiError('The odometer cannot be lower than the vehicle odometer', status: 400);
      await openBattery(tester, service);
      await tester.enterText(find.byKey(const Key('odometer')), '85000');
      await tapKey(tester, 'photo-invoice');
      await tapKey(tester, 'save');
      expect(find.text('The odometer cannot be lower than the vehicle odometer'), findsOneWidget);
      expect(find.byKey(const Key('odometer')), findsOneWidget);
      expect(service.added, isEmpty);
      service.addError = null;
      await tapKey(tester, 'save');
      expect(service.added.length, 1);
    });

    testWidgets('no internet while saving: a clear message, the form and its photos are kept', (tester) async {
      final service = FakeService()..addError = const SocketException('offline');
      await openBattery(tester, service);
      await tester.enterText(find.byKey(const Key('odometer')), '85000');
      await tapKey(tester, 'photo-invoice');
      await tapKey(tester, 'save');
      expect(find.textContaining('No internet connection'), findsOneWidget);
      expect(find.byType(Image), findsOneWidget);
    });

    testWidgets('arabic form', (tester) async {
      await openBattery(tester, FakeService(), language: 'ar');
      expect(find.text('بطارية جديدة'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byKey(const Key('odometer')))), TextDirection.rtl);
    });
  });

  group('layout: small phones, large fonts, three languages', () {
    const sizes = <Size>[Size(280, 4000), Size(320, 4000), Size(360, 4000), Size(411, 4000), Size(820, 4000)];
    const scales = <double>[0.85, 1.0, 1.35, 2.0];
    const languages = <String>['en', 'ar', 'ur'];

    testWidgets('the page never overflows and both buttons stay on the screen', (tester) async {
      for (final size in sizes) {
        for (final scale in scales) {
          for (final language in languages) {
            await pumpPage(tester, FakeService(), language: language, size: size, fontScale: scale);
            final where = '${size.width.toInt()}px x$scale $language';
            expect(tester.takeException(), isNull, reason: where);
            for (final key in ['add-battery', 'add-tyres', 'add-invoice-11']) {
              final rect = tester.getRect(find.byKey(Key(key)));
              expect(rect.left, greaterThanOrEqualTo(0), reason: '$key $where');
              expect(rect.right, lessThanOrEqualTo(size.width), reason: '$key $where');
            }
          }
        }
      }
    });

    testWidgets('the form never overflows', (tester) async {
      for (final size in sizes) {
        for (final scale in scales) {
          for (final language in languages) {
            await pumpPage(tester, FakeService(), language: language, size: size, fontScale: scale);
            await tapKey(tester, 'add-battery');
            await tapKey(tester, 'photo-invoice');
            await tapKey(tester, 'photo-warranty');
            final where = '${size.width.toInt()}px x$scale $language';
            expect(tester.takeException(), isNull, reason: where);
            for (final key in ['odometer', 'months', 'photo-invoice', 'photo-warranty', 'save']) {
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
