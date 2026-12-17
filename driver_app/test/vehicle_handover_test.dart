// The driver app's "Vehicle handover" page (vehicle_handover.dart) and the building blocks it shares with the maintenance page
// (nuqati_adaptive.dart): the rules (plain functions), the page against a fake server and a fake camera, and the layout on small
// phones, large fonts, Arabic and Urdu.
// Run by CI (ci-flutter.yml, job "Driver app analyze"): `flutter test test/vehicle_handover_test.dart`.
//
// The test font in flutter_test (Ahem) draws every character as a full-size square, which is wider than any real font, so passing here
// is a conservative result.
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';
import 'package:nuqati_driver/vehicle_handover.dart';

/// A real 1x1 PNG, so "the photo is shown as a thumbnail" is tested with true image bytes.
final Uint8List png = base64Decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==');
final RegExp arabic = RegExp(r'[؀-ۿ]');

/// The backend, as far as this page talks to it.
class FakeServer {
  Map<String, dynamic> status = <String, dynamic>{
    'online_verified': true,
    'vehicles': [
      {'id': 7, 'plate_number': 'ABC 1234', 'make_model': 'Toyota Hilux', 'available': true},
      {'id': 8, 'plate_number': 'XYZ 9876', 'make_model': 'Nissan Patrol', 'available': true},
    ],
    'active_assignment': null,
    'legacy_vehicle': null,
  };
  Map<String, dynamic> postResponse = <String, dynamic>{'vehicle_linked': true, 'requires_supervisor': false};
  Object? statusError;
  final List<Map<String, dynamic>> posts = <Map<String, dynamic>>[];
  int statusCalls = 0;

  void holdVehicle({String assignmentStatus = 'active'}) {
    status['active_assignment'] = <String, dynamic>{'status': assignmentStatus, 'vehicle_id': 7, 'plate_number': 'ABC 1234', 'make_model': 'Toyota Hilux'};
  }

  Future<http.Response> handle(http.Request request) async {
    final path = request.url.path;
    final headers = <String, String>{'content-type': 'application/json'};
    if (request.method == 'GET' && path.endsWith('/driver/status')) {
      statusCalls += 1;
      final error = statusError;
      if (error != null) throw error;
      return http.Response(jsonEncode(status), 200, headers: headers);
    }
    if (request.method == 'POST' && (path.endsWith('/driver/receive') || path.endsWith('/driver/return'))) {
      final body = Map<String, dynamic>.from(jsonDecode(request.body) as Map);
      posts.add(<String, dynamic>{'path': path, ...body});
      // The server now holds (or is about to approve) the vehicle.
      holdVehicle(assignmentStatus: postResponse['requires_supervisor'] == true ? 'pending_receipt' : 'active');
      return http.Response(jsonEncode(postResponse), 200, headers: headers);
    }
    return http.Response(jsonEncode({'detail': 'not found'}), 404, headers: headers);
  }
}

int assignmentChanges = 0;

Future<void> pumpHandover(
  WidgetTester tester,
  FakeServer server, {
  String language = 'en',
  Size size = const Size(400, 4000),
  double fontScale = 1.0,
  Future<Uint8List?> Function()? pickPhoto,
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    MaterialApp(
      key: UniqueKey(),
      debugShowCheckedModeBanner: false,
      builder: (context, app) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(fontScale)),
        child: Builder(builder: (inner) => nuqatiClampTextScale(inner, app)),
      ),
      home: VehicleHandoverPage(
        api: 'https://api.test',
        language: language,
        accessToken: () async => 'token',
        canSwitchVehicle: () async => true,
        onAssignmentChanged: () async {
          assignmentChanges += 1;
        },
        pickPhoto: pickPhoto ?? () async => png,
      ),
    ),
  );
  await tester.pumpAndSettle();
}

/// A test that runs with [FakeServer] answering every request the page makes.
void testHandover(String name, Future<void> Function(WidgetTester tester, FakeServer server) body) {
  testWidgets(name, (tester) async {
    assignmentChanges = 0;
    final server = FakeServer();
    await http.runWithClient(() => body(tester, server), () => MockClient(server.handle));
  });
}

Future<void> tapKey(WidgetTester tester, String key) async {
  final finder = find.byKey(Key(key));
  expect(finder, findsOneWidget, reason: 'button $key');
  await tester.ensureVisible(finder);
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

Future<void> choosePlate(WidgetTester tester, {String plate = 'ABC 1234  ·  Toyota Hilux'}) async {
  await tester.ensureVisible(find.byType(DropdownButtonFormField<int>));
  await tester.tap(find.byType(DropdownButtonFormField<int>));
  await tester.pumpAndSettle();
  await tester.tap(find.text(plate).last);
  await tester.pumpAndSettle();
}

Future<void> takeAllPhotos(WidgetTester tester) async {
  for (final key in handoverRequiredPhotos) {
    await tapKey(tester, 'photo-$key');
  }
}

Future<void> fillEverything(WidgetTester tester, {bool plate = true}) async {
  if (plate) await choosePlate(tester);
  await takeAllPhotos(tester);
  await tester.enterText(find.byKey(const Key('odometer-field')), '85000');
  await tester.pumpAndSettle();
  await tapKey(tester, 'confirm-box');
}

/// The line above the button: what is left to do.
String todoLine(WidgetTester tester) {
  final text = find.descendant(of: find.byKey(const Key('todo')), matching: find.byType(Text));
  expect(text, findsOneWidget, reason: 'the "left to do" line is shown (and no message replaces it)');
  return tester.widget<Text>(text).data!;
}

/// The message on the screen: in the bar above the button, or (when there is no button) as a banner.
String messageLine(WidgetTester tester) {
  final finder = find.byKey(const Key('handover-message'));
  expect(finder, findsOneWidget, reason: 'a message is shown');
  final widget = tester.widget(finder);
  if (widget is Text) return widget.data!;
  return tester.widget<Text>(find.descendant(of: finder, matching: find.byType(Text)).first).data!;
}

/// Taps one word of a segmented choice ("engine-seg", 1 = Warning).
Future<void> tapSegment(WidgetTester tester, String key, int index) async {
  final segment = find.descendant(of: find.byKey(Key(key)), matching: find.byKey(ValueKey('nuqati-segment-$index')));
  expect(segment, findsOneWidget, reason: '$key $index');
  await tester.ensureVisible(segment);
  await tester.tap(segment);
  await tester.pumpAndSettle();
}

void expectInside(WidgetTester tester, Finder finder, Size size, String reason) {
  final rect = tester.getRect(finder);
  expect(rect.left, greaterThanOrEqualTo(-0.5), reason: reason);
  expect(rect.right, lessThanOrEqualTo(size.width + 0.5), reason: reason);
}

void main() {
  group('rules and words', () {
    HandoverTodo todo({
      int? vehicle = 7,
      Iterable<String> photos = const [],
      int damage = 0,
      Set<String> missing = const <String>{},
      String engine = 'normal',
      String odometer = '',
      bool ack = false,
    }) =>
        handoverTodo(vehicleId: vehicle, photoKeys: photos, damageCount: damage, missingItems: missing, engine: engine, odometerText: odometer, acknowledged: ack);

    test('an empty form: everything is left, and the first thing is the plate', () {
      final left = todo(vehicle: null);
      expect(left.vehicle, isTrue);
      expect(left.mainPhotos, 8);
      expect(left.enginePhotos, 0);
      expect(left.issuePhotos, 0);
      expect(left.odometer, isTrue);
      expect(left.confirm, isTrue);
      expect(left.done, isFalse);
      expect(left.photoCount, 8);
      expect(left.firstStep, 'vehicle');
    });

    test('the next step moves on as things are done: photos, odometer, confirmation, done', () {
      expect(todo().firstStep, 'photos');
      expect(todo(photos: handoverRequiredPhotos.take(7)).mainPhotos, 1);
      expect(todo(photos: handoverRequiredPhotos).firstStep, 'condition');
      expect(todo(photos: handoverRequiredPhotos, odometer: '85000').firstStep, 'confirm');
      final done = todo(photos: handoverRequiredPhotos, odometer: '85000', ack: true);
      expect(done.done, isTrue);
      expect(done.firstStep, isNull);
    });

    test('the odometer must be a number, not below zero; spaces and decimals are fine', () {
      for (final bad in ['', '  ', 'abc', '-5', '12,5', '1.2.3']) {
        expect(todo(odometer: bad).odometer, isTrue, reason: '"$bad"');
      }
      for (final good in ['0', '85000', ' 85000 ', '85000.5']) {
        expect(todo(odometer: good).odometer, isFalse, reason: '"$good"');
      }
    });

    test('an engine that is not normal needs its own photo', () {
      expect(todo(engine: 'warning').enginePhotos, 1);
      expect(todo(engine: 'problem').enginePhotos, 1);
      expect(todo(engine: 'normal').enginePhotos, 0);
      expect(todo(engine: 'unknown').enginePhotos, 0);
      expect(todo(engine: 'warning', photos: ['engine']).enginePhotos, 0);
      expect(todo(photos: handoverRequiredPhotos, engine: 'warning').firstStep, 'condition');
    });

    test('each reported damage needs its photo; the missing equipment needs one, and a damage photo counts for it', () {
      expect(todo(damage: 2, photos: ['damage_0']).issuePhotos, 1);
      expect(todo(damage: 2, photos: ['damage_0', 'damage_1']).issuePhotos, 0);
      expect(todo(damage: 1, photos: ['damage_1']).issuePhotos, 1, reason: 'a photo for another index is not this damage\'s photo');
      expect(todo(missing: {'jack'}).issuePhotos, 1);
      expect(todo(missing: {'jack'}, photos: ['equipment']).issuePhotos, 0);
      expect(todo(missing: {'jack'}, damage: 1, photos: ['damage_0']).issuePhotos, 0);
      expect(todo(missing: {'jack'}, damage: 1).issuePhotos, 2, reason: 'the damage photo and the equipment photo');
      expect(todo(photos: handoverRequiredPhotos, odometer: '1', damage: 1).firstStep, 'issues');
    });

    test('what is left is one short line in each language', () {
      final all = todo(vehicle: null);
      expect(handoverTodoText('en', all), 'Left: plate · 8 photos · odometer · confirmation');
      expect(handoverTodoText('en', todo(photos: handoverRequiredPhotos.take(7), odometer: '1', ack: true)), 'Left: 1 photo');
      expect(handoverTodoText('en', todo(photos: handoverRequiredPhotos, odometer: '1', ack: true)), 'Ready to submit');
      expect(arabic.hasMatch(handoverTodoText('ar', all)), isTrue);
      expect(arabic.hasMatch(handoverTodoText('ur', all)), isTrue);
      expect(handoverTodoText('ar', all), isNot(handoverTodoText('ur', all)));
      expect(handoverTodoText('ar', todo(photos: handoverRequiredPhotos, odometer: '1', ack: true)), 'جاهز للإرسال');
      expect(handoverTodoText('ur', todo(photos: handoverRequiredPhotos, odometer: '1', ack: true)), 'بھیجنے کے لیے تیار');
    });

    test('Arabic counts photos the Arabic way: one, two, 3 to 10, more', () {
      String left(int n) => handoverTodoText(
          'ar',
          HandoverTodo(vehicle: false, mainPhotos: n, enginePhotos: 0, issuePhotos: 0, odometer: false, confirm: false));
      expect(left(1), contains('صورة واحدة'));
      expect(left(2), contains('صورتان'));
      expect(left(3), contains('3 صور'));
      expect(left(8), contains('8 صور'));
      expect(left(11), contains('11 صورة'));
    });

    test('every word the server sends has an English, an Arabic and an Urdu form', () {
      const keys = [
        'normal', 'warning', 'problem', 'unknown', 'damaged', 'dirty',
        'scratch', 'dent', 'accident', 'broken', 'missing', 'other', 'existing', 'new',
        ...handoverEquipment,
      ];
      for (final key in keys) {
        final en = handoverWord('en', key);
        final ar = handoverWord('ar', key);
        final ur = handoverWord('ur', key);
        expect({en, ar, ur}.length, 3, reason: key);
        expect(arabic.hasMatch(ar) && arabic.hasMatch(ur), isTrue, reason: key);
        expect(en, isNot(contains('_')), reason: key);
        expect(en, isNot(key), reason: '$key is shown to the driver as a word, not as the code');
      }
      expect(handoverWord('en', 'sun_roof'), 'sun roof', reason: 'an unknown code is still readable');
    });
  });

  group('the page', () {
    testHandover('a driver without a vehicle sees the steps in order and what is left', (tester, server) async {
      await pumpHandover(tester, server);
      expect(find.text('Vehicle handover'), findsOneWidget);
      expect(find.text('No vehicle yet'), findsOneWidget);
      expect(find.byKey(const Key('handover-vehicle')), findsNothing, reason: 'no plate to show yet');
      for (final title in ['Choose your vehicle', 'Photograph the vehicle', 'Vehicle condition', 'Missing items or damage', 'Confirm']) {
        expect(find.text(title), findsOneWidget, reason: title);
      }
      final order = [
        for (final title in ['Choose your vehicle', 'Photograph the vehicle', 'Vehicle condition', 'Missing items or damage', 'Confirm'])
          tester.getTopLeft(find.text(title)).dy
      ];
      expect(order, [...order]..sort(), reason: 'steps go top to bottom');
      for (final key in handoverRequiredPhotos) {
        expect(find.byKey(Key('photo-$key')), findsOneWidget, reason: key);
      }
      expect(find.text('0 / 8'), findsOneWidget);
      expect(find.text('Optional'), findsWidgets, reason: 'the issues step is marked optional');
      expect(find.text('Receive vehicle'), findsOneWidget);
      expect(todoLine(tester), 'Left: plate · 8 photos · odometer · confirmation');
      expect(find.text('ONLINE ONLY · verified with Nuqati backend'), findsNothing);
      expect(find.text('Online only · verified with Nuqati'), findsOneWidget);
    });

    testHandover('choosing a plate ticks the first step and takes it off the list', (tester, server) async {
      await pumpHandover(tester, server);
      await choosePlate(tester);
      expect(todoLine(tester), 'Left: 8 photos · odometer · confirmation');
    });

    testHandover('a photo shows as a thumbnail with a tick, the counter moves, and the same tile retakes it', (tester, server) async {
      var taken = 0;
      await pumpHandover(tester, server, pickPhoto: () async {
        taken += 1;
        return png;
      });
      expect(find.byType(Image), findsNothing);
      await tapKey(tester, 'photo-front');
      expect(taken, 1);
      expect(find.byType(Image), findsOneWidget);
      expect(find.text('1 / 8'), findsOneWidget);
      expect(todoLine(tester), 'Left: plate · 7 photos · odometer · confirmation');
      await tapKey(tester, 'photo-front');
      expect(taken, 2, reason: 'a tap on a taken photo opens the camera again');
      expect(find.byType(Image), findsOneWidget);
      expect(find.text('1 / 8'), findsOneWidget);
    });

    testHandover('closing the camera without a photo changes nothing', (tester, server) async {
      await pumpHandover(tester, server, pickPhoto: () async => null);
      await tapKey(tester, 'photo-front');
      expect(find.byType(Image), findsNothing);
      expect(find.text('0 / 8'), findsOneWidget);
    });

    testHandover('a photo that is too large is refused with a message, nothing is kept', (tester, server) async {
      await pumpHandover(tester, server, pickPhoto: () async => Uint8List(950001));
      await tapKey(tester, 'photo-front');
      expect(find.byType(Image), findsNothing);
      expect(messageLine(tester), 'Photo too large. Retake at lower resolution.');
    });

    testHandover('the last step is a statement and a button; the button always answers', (tester, server) async {
      await pumpHandover(tester, server);
      await tapKey(tester, 'submit');
      expect(messageLine(tester), 'Select a plate.');
      expect(server.posts, isEmpty);

      await choosePlate(tester);
      await tapKey(tester, 'submit');
      expect(messageLine(tester), startsWith('Complete all eight required photos'));

      await takeAllPhotos(tester);
      await tapKey(tester, 'submit');
      expect(messageLine(tester), 'Enter a valid odometer reading.');

      await tester.enterText(find.byKey(const Key('odometer-field')), '85000');
      await tester.pumpAndSettle();
      await tapKey(tester, 'submit');
      expect(messageLine(tester), 'Confirm the condition report before submitting.');
      expect(server.posts, isEmpty, reason: 'nothing was sent');
    });

    testHandover('a message can be dismissed, and then the line of what is left is back', (tester, server) async {
      await pumpHandover(tester, server);
      await tapKey(tester, 'submit');
      expect(find.byKey(const Key('todo')), findsNothing);
      await tapKey(tester, 'dismiss-message');
      expect(find.byKey(const Key('handover-message')), findsNothing);
      expect(find.byKey(const Key('todo')), findsOneWidget);
    });

    testHandover('everything done: "Ready to submit", and the receive is sent exactly as the server expects', (tester, server) async {
      await pumpHandover(tester, server);
      await fillEverything(tester);
      expect(todoLine(tester), 'Ready to submit');
      await tapKey(tester, 'submit');

      expect(server.posts.length, 1);
      final body = server.posts.single;
      expect(body['path'], endsWith('/api/v1/handover/driver/receive'));
      expect(body['vehicle_id'], 7);
      expect(body['odometer_km'], 85000.0);
      expect(body['engine_status'], 'normal');
      expect(body['interior_status'], 'normal');
      expect(body['dashboard_warnings'], '');
      expect(body['missing_items'], isEmpty);
      expect(body['damage_items'], isEmpty);
      expect(body['acknowledged'], isTrue);
      final photos = (body['photos'] as List).map((p) => (p as Map)['category']).toSet();
      expect(photos, handoverRequiredPhotos.toSet());
      expect(base64Decode(((body['photos'] as List).first as Map)['data_base64'] as String), png);
      expect(assignmentChanges, 1, reason: 'the app is told the vehicle is linked');
      expect(find.text('Handover confirmed by the backend.'), findsOneWidget);
      expect(find.text('Return vehicle'), findsOneWidget, reason: 'the vehicle is his now, the next inspection is the return');
      expect(find.text('Choose your vehicle'), findsNothing, reason: 'the plate is fixed once he holds the vehicle');
      expect(find.byKey(const Key('handover-vehicle')), findsOneWidget);
      expect(find.text('With you'), findsOneWidget);
    });

    testHandover('a vehicle that needs the supervisor: the form is gone, the banner and the message say so', (tester, server) async {
      server.postResponse = <String, dynamic>{'vehicle_linked': false, 'requires_supervisor': true};
      await pumpHandover(tester, server);
      await fillEverything(tester);
      await tapKey(tester, 'submit');
      expect(find.byKey(const Key('pending-banner')), findsOneWidget);
      expect(find.text('Waiting for supervisor approval'), findsOneWidget);
      expect(find.byKey(const Key('submit')), findsNothing, reason: 'no second inspection while one waits');
      expect(find.byKey(const Key('photo-front')), findsNothing);
      expect(find.text('Waiting for approval'), findsOneWidget, reason: 'on the vehicle card');
      expect(messageLine(tester), 'Submitted online. Waiting for supervisor approval.');
    });

    testHandover('a pending vehicle on opening: plate, status and nothing to fill in', (tester, server) async {
      server.holdVehicle(assignmentStatus: 'pending_return');
      await pumpHandover(tester, server);
      expect(find.text('ABC 1234'), findsOneWidget);
      expect(find.text('Toyota Hilux'), findsOneWidget);
      expect(find.byKey(const Key('pending-banner')), findsOneWidget);
      expect(find.byKey(const Key('submit')), findsNothing);
      expect(find.byType(DropdownButtonFormField<int>), findsNothing);
    });

    testHandover('a driver who holds the vehicle returns it: four steps, no plate to choose, the return is sent', (tester, server) async {
      server.holdVehicle();
      await pumpHandover(tester, server);
      expect(find.text('Choose your vehicle'), findsNothing);
      expect(find.text('Return vehicle'), findsOneWidget);
      expect(find.text('Photograph the vehicle'), findsOneWidget);
      await fillEverything(tester, plate: false);
      await tapKey(tester, 'submit');
      expect(server.posts.single['path'], endsWith('/driver/return'));
      expect(server.posts.single['vehicle_id'], 7);
    });

    testHandover('the engine warning asks for its photo, and the line of what is left counts it', (tester, server) async {
      await pumpHandover(tester, server);
      expect(find.byKey(const Key('photo-engine')), findsNothing);
      await tapSegment(tester, 'engine-seg', 1);
      expect(find.byKey(const Key('photo-engine')), findsOneWidget);
      expect(todoLine(tester), 'Left: plate · 9 photos · odometer · confirmation');
      await tapKey(tester, 'photo-engine');
      expect(todoLine(tester), 'Left: plate · 8 photos · odometer · confirmation');
      await tapSegment(tester, 'engine-seg', 0);
      expect(find.byKey(const Key('photo-engine')), findsNothing, reason: 'a normal engine needs no photo');
    });

    testHandover('the choices are words in the driver\'s language and are sent as the server\'s values', (tester, server) async {
      await pumpHandover(tester, server);
      for (final word in ['Normal', 'Warning', 'Problem', 'Unknown', 'Damaged', 'Dirty']) {
        expect(find.text(word), findsWidgets, reason: word);
      }
      await fillEverything(tester);
      await tapSegment(tester, 'interior-seg', 2);
      await tapKey(tester, 'submit');
      expect(server.posts.single['interior_status'], 'dirty');
    });

    testHandover('missing equipment: tap what is missing, a photo is asked for, and the names are sent as keys', (tester, server) async {
      await pumpHandover(tester, server);
      expect(find.byKey(const Key('photo-equipment')), findsNothing);
      await tapKey(tester, 'equipment-jack');
      await tapKey(tester, 'equipment-spare_tire');
      expect(find.byKey(const Key('photo-equipment')), findsOneWidget);
      expect(find.text('Jack'), findsOneWidget);
      expect(find.text('Spare tyre'), findsOneWidget);
      expect(find.text('spare tire'), findsNothing, reason: 'not the code');
      expect(todoLine(tester), 'Left: plate · 9 photos · odometer · confirmation');
      await fillEverything(tester);
      expect(todoLine(tester), 'Left: 1 photo');
      await tapKey(tester, 'photo-equipment');
      expect(todoLine(tester), 'Ready to submit');
      await tapKey(tester, 'submit');
      expect((server.posts.single['missing_items'] as List).toSet(), {'jack', 'spare_tire'});
      expect(((server.posts.single['photos'] as List)).map((p) => (p as Map)['category']), contains('equipment'));
    });

    testHandover('a tapped equipment chip can be tapped off again and the photo is no longer asked for', (tester, server) async {
      await pumpHandover(tester, server);
      await tapKey(tester, 'equipment-jack');
      expect(find.byKey(const Key('photo-equipment')), findsOneWidget);
      await tapKey(tester, 'equipment-jack');
      expect(find.byKey(const Key('photo-equipment')), findsNothing);
    });

    testHandover('damage: the dialog asks where and what, refuses an empty answer, and the damage gets a card with its own photo', (tester, server) async {
      await pumpHandover(tester, server);
      await choosePlate(tester);
      await tapKey(tester, 'add-damage');
      expect(find.text('Report damage'), findsOneWidget);
      await tapKey(tester, 'damage-add');
      expect(find.text('Write where it is and a short description.'), findsOneWidget);
      expect(find.text('Report damage'), findsOneWidget, reason: 'the dialog stays open');
      await tester.enterText(find.byKey(const Key('damage-area')), 'Front door');
      await tester.enterText(find.byKey(const Key('damage-description')), 'Long scratch');
      await tapKey(tester, 'damage-add');
      expect(find.text('Report damage'), findsNothing);
      expect(find.text('Front door · Scratch'), findsOneWidget);
      expect(find.text('Already there'), findsOneWidget, reason: 'receiving: the damage was there before');
      expect(find.text('Long scratch'), findsOneWidget);
      expect(find.byKey(const Key('photo-damage_0')), findsOneWidget);
      expect(todoLine(tester), 'Left: 9 photos · odometer · confirmation');
      await tapKey(tester, 'photo-damage_0');
      expect(todoLine(tester), 'Left: 8 photos · odometer · confirmation');

      await fillEverything(tester, plate: false);
      await tapKey(tester, 'submit');
      final item = (server.posts.single['damage_items'] as List).single as Map;
      expect(item['area'], 'Front door');
      expect(item['kind'], 'scratch');
      expect(item['status'], 'existing');
      expect(item['description'], 'Long scratch');
      final damagePhotos = (server.posts.single['photos'] as List).where((p) => (p as Map)['category'] == 'damage').toList();
      expect(damagePhotos.length, 1);
      expect((damagePhotos.single as Map)['note'], 'Front door');
    });

    testHandover('removing a damage keeps the photos of the others with the right damage', (tester, server) async {
      var next = 0;
      final images = <Uint8List>[
        Uint8List.fromList(png),
        Uint8List.fromList([...png, 0]),
        Uint8List.fromList([...png, 0, 0]),
      ];
      await pumpHandover(tester, server, pickPhoto: () async => images[next++ % images.length]);
      Future<void> addDamage(String area) async {
        await tapKey(tester, 'add-damage');
        await tester.enterText(find.byKey(const Key('damage-area')), area);
        await tester.enterText(find.byKey(const Key('damage-description')), 'Something happened');
        await tapKey(tester, 'damage-add');
      }

      await addDamage('Roof');
      await addDamage('Bumper');
      await tapKey(tester, 'photo-damage_0');
      await tapKey(tester, 'photo-damage_1');
      expect(find.byType(Image), findsNWidgets(2));
      await tapKey(tester, 'remove-damage-0');
      expect(find.text('Roof · Scratch'), findsNothing);
      expect(find.text('Bumper · Scratch'), findsOneWidget);
      expect(find.byKey(const Key('photo-damage_1')), findsNothing);
      expect(find.byKey(const Key('photo-damage_0')), findsOneWidget);
      expect(find.byType(Image), findsOneWidget, reason: 'the bumper keeps its photo');
      expect(todoLine(tester), 'Left: plate · 8 photos · odometer · confirmation');
    });

    testHandover('at most ten damages', (tester, server) async {
      await pumpHandover(tester, server);
      for (var i = 0; i < 10; i++) {
        await tapKey(tester, 'add-damage');
        await tester.enterText(find.byKey(const Key('damage-area')), 'Place $i');
        await tester.enterText(find.byKey(const Key('damage-description')), 'Something happened');
        await tapKey(tester, 'damage-add');
      }
      expect(find.byKey(const Key('remove-damage-9')), findsOneWidget);
      expect(tester.widget<OutlinedButton>(find.byKey(const Key('add-damage'))).onPressed, isNull);
    });

    testHandover('the first thing left is a tap away: the line of what is left scrolls to it', (tester, server) async {
      await pumpHandover(tester, server, size: const Size(360, 640));
      await choosePlate(tester);
      await takeAllPhotos(tester);
      await tester.drag(find.byType(SingleChildScrollView).first, const Offset(0, 4000));
      await tester.pumpAndSettle();
      await tapKey(tester, 'todo');
      expect(tester.getTopLeft(find.text('Vehicle condition')).dy, lessThan(640), reason: 'the odometer step is on the screen');
      expect(tester.getTopLeft(find.text('Vehicle condition')).dy, greaterThan(0));
    });

    testHandover('no internet: a clear banner, a try again button, and then the form', (tester, server) async {
      server.statusError = const SocketException('offline');
      await pumpHandover(tester, server);
      expect(find.text('No connection'), findsOneWidget);
      expect(find.byKey(const Key('handover-retry')), findsOneWidget);
      expect(find.byKey(const Key('submit')), findsNothing);
      expect(find.byKey(const Key('photo-front')), findsNothing);
      server.statusError = null;
      await tapKey(tester, 'handover-retry');
      expect(find.text('No connection'), findsNothing);
      expect(find.byKey(const Key('photo-front')), findsOneWidget);
    });

    testHandover('losing the connection while taking a photo keeps the photos and says so', (tester, server) async {
      await pumpHandover(tester, server);
      await tapKey(tester, 'photo-front');
      server.statusError = const SocketException('offline');
      await tester.ensureVisible(find.byKey(const Key('photo-rear')));
      await tester.tap(find.byKey(const Key('photo-rear')));
      await tester.pumpAndSettle();
      expect(find.text('No connection'), findsOneWidget);
      expect(find.textContaining('Your progress is saved on this phone (1 photos)'), findsOneWidget);
      server.statusError = null;
      await tapKey(tester, 'handover-retry');
      expect(find.text('1 / 8'), findsOneWidget, reason: 'the photo taken before the connection dropped is still there');
    });

    testHandover('arabic and urdu pages are right to left with their own words, on every step', (tester, server) async {
      await pumpHandover(tester, server, language: 'ar');
      expect(find.text('استلام وتسليم المركبة'), findsOneWidget);
      expect(find.text('Vehicle handover'), findsNothing);
      expect(find.text('استلام المركبة'), findsOneWidget);
      expect(Directionality.of(tester.element(find.byKey(const Key('submit')))), TextDirection.rtl);
      expect(Directionality.of(tester.element(find.byKey(const Key('photo-front')))), TextDirection.rtl);
      expect(arabic.hasMatch(todoLine(tester)), isTrue);
      await pumpHandover(tester, server, language: 'ur');
      expect(find.text('گاڑی وصولی / واپسی'), findsOneWidget);
      expect(find.text('گاڑی وصول کریں'), findsOneWidget);
      expect(find.text('اپنی گاڑی منتخب کریں'), findsOneWidget);
      expect(find.text('Photograph the vehicle'), findsNothing);
    });

    testHandover('the plate and the counter read left to right in Arabic', (tester, server) async {
      server.holdVehicle();
      await pumpHandover(tester, server, language: 'ar');
      expect(Directionality.of(tester.element(find.text('ABC 1234'))), TextDirection.ltr);
      expect(Directionality.of(tester.element(find.text('0 / 8'))), TextDirection.ltr);
    });
  });

  group('layout: small phones, large fonts, three languages', () {
    const sizes = <Size>[Size(280, 520), Size(360, 640), Size(411, 860), Size(820, 1180)];
    const scales = <double>[0.85, 1.35];
    const languages = <String>['en', 'ar', 'ur'];

    testHandover('every step, with everything switched on, never overflows and the button stays on the screen', (tester, server) async {
      for (final size in sizes) {
        for (final scale in scales) {
          for (final language in languages) {
            final where = '${size.width.toInt()}x${size.height.toInt()} x$scale $language';
            await pumpHandover(tester, server, language: language, size: size, fontScale: scale);
            // The worst case: the engine has a warning, equipment is missing, two damages are reported, a message is on screen.
            await tapSegment(tester, 'engine-seg', 1);
            await tapKey(tester, 'equipment-jack');
            await tapKey(tester, 'equipment-first_aid');
            for (final area in ['Front door', 'Rear bumper']) {
              await tapKey(tester, 'add-damage');
              await tester.enterText(find.byKey(const Key('damage-area')), area);
              await tester.enterText(find.byKey(const Key('damage-description')), 'A long description of the damage');
              await tapKey(tester, 'damage-add');
            }
            await takeAllPhotos(tester);
            await tapKey(tester, 'photo-damage_0');
            await tapKey(tester, 'submit');
            expect(tester.takeException(), isNull, reason: where);
            for (final key in ['submit', 'photo-front', 'photo-odometer', 'odometer-field', 'engine-seg', 'interior-seg', 'add-damage', 'photo-damage_1', 'confirm-box']) {
              expectInside(tester, find.byKey(Key(key)), size, '$key $where');
            }
            final button = tester.getRect(find.byKey(const Key('submit')));
            expect(button.bottom, lessThanOrEqualTo(size.height + 0.5), reason: 'the button is on the screen: $where');
            expect(button.height, greaterThanOrEqualTo(48), reason: 'big enough for a thumb: $where');
            expect(find.byKey(const Key('handover-message')), findsOneWidget, reason: where);
          }
        }
      }
    });

    testHandover('the offline banner and the waiting-for-approval page do not overflow either', (tester, server) async {
      for (final size in sizes) {
        for (final scale in scales) {
          for (final language in languages) {
            final where = '${size.width.toInt()}x${size.height.toInt()} x$scale $language';
            server.statusError = const SocketException('offline');
            await pumpHandover(tester, server, language: language, size: size, fontScale: scale);
            expect(tester.takeException(), isNull, reason: 'offline $where');
            server.statusError = null;
            server.holdVehicle(assignmentStatus: 'pending_receipt');
            await pumpHandover(tester, server, language: language, size: size, fontScale: scale);
            expect(tester.takeException(), isNull, reason: 'pending $where');
            expectInside(tester, find.byKey(const Key('pending-banner')), size, 'banner $where');
          }
        }
      }
    });

    testHandover('the bar of the button is hidden while the keyboard is open, so the field is not squeezed', (tester, server) async {
      await pumpHandover(tester, server, size: const Size(360, 640));
      expect(find.byKey(const Key('submit')), findsOneWidget);
      tester.view.viewInsets = const FakeViewPadding(bottom: 300);
      addTearDown(tester.view.resetViewInsets);
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('submit')), findsNothing);
      tester.view.resetViewInsets();
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('submit')), findsOneWidget);
    });
  });

  group('the building blocks both pages share', () {
    Widget host(Widget child, {bool rtl = false, double width = 360, double scale = 1.0}) => MaterialApp(
          debugShowCheckedModeBanner: false,
          home: Directionality(
            textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
            child: MediaQuery(
              data: MediaQueryData(size: Size(width, 800), textScaler: TextScaler.linear(scale)),
              child: Scaffold(body: SingleChildScrollView(child: SizedBox(width: width, child: child))),
            ),
          ),
        );

    testWidgets('a status banner is in the colour of its level and grows with its text', (tester) async {
      await tester.pumpWidget(host(const NuqatiStatusBanner(level: NuqatiLevel.overdue, title: 'Overdue: Spark plugs', subtitle: 'Overdue by 4,000 km')));
      final title = tester.widget<Text>(find.text('Overdue: Spark plugs'));
      expect(title.style!.color, nuqatiLevelColor(NuqatiLevel.overdue));
      expect(find.byIcon(Icons.error_rounded), findsOneWidget);
      expect(find.text('Overdue by 4,000 km'), findsOneWidget);
      final roomy = tester.getSize(find.byType(NuqatiStatusBanner)).height;
      await tester.pumpWidget(host(const NuqatiStatusBanner(level: NuqatiLevel.overdue, title: 'Overdue: Spark plugs', subtitle: 'Overdue by 4,000 km'), scale: 1.35, width: 160));
      expect(tester.takeException(), isNull);
      expect(tester.getSize(find.byType(NuqatiStatusBanner)).height, greaterThan(roomy), reason: 'a narrow banner at a large font grows taller instead of overflowing');
    });

    testWidgets('a chip wraps its words instead of overflowing', (tester) async {
      await tester.pumpWidget(host(const Row(children: [Expanded(child: NuqatiChip(text: 'A very long status word that cannot fit in one line', color: Colors.orange, icon: Icons.receipt_long_outlined))]), width: 160));
      expect(tester.takeException(), isNull);
    });

    testWidgets('the plate is drawn left to right in Arabic, and a long plate shrinks instead of overflowing', (tester) async {
      await tester.pumpWidget(host(const NuqatiVehicleCard(caption: 'مركبتك', plate: 'ABC 1234', model: 'Toyota Hilux', odometerLabel: 'العداد', odometer: '84,000 كم'), rtl: true));
      expect(Directionality.of(tester.element(find.text('ABC 1234'))), TextDirection.ltr);
      expect(Directionality.of(tester.element(find.text('Toyota Hilux'))), TextDirection.ltr);
      await tester.pumpWidget(host(const NuqatiVehicleCard(caption: 'Your vehicle', plate: 'ABCDEFGHIJKLMNOP 1234567890'), width: 200, scale: 1.35));
      expect(tester.takeException(), isNull);
      expect(tester.getSize(find.byType(NuqatiVehicleCard)).width, 200);
    });

    testWidgets('a reminder row: name, status, bar, what is left; a full bar is never wider than its frame', (tester) async {
      await tester.pumpWidget(host(const NuqatiReminderRow(
          icon: Icons.build, name: 'Engine oil', status: 'OK', level: NuqatiLevel.ok, remaining: '6,000 km left', detail: 'Due at 90,000 km', progress: 7.5)));
      expect(find.text('Engine oil'), findsOneWidget);
      expect(find.text('6,000 km left'), findsOneWidget);
      expect(find.text('Due at 90,000 km'), findsOneWidget);
      expect(tester.widget<LinearProgressIndicator>(find.byType(LinearProgressIndicator)).value, 1.0);
      await tester.pumpWidget(host(const NuqatiReminderRow(icon: Icons.build, name: 'Engine oil', status: 'OK', level: NuqatiLevel.ok, remaining: 'x')));
      expect(find.byType(LinearProgressIndicator), findsNothing, reason: 'no numbers, no bar');
    });

    testWidgets('a step header shows its number, or a tick when done, and its counter always left to right', (tester) async {
      await tester.pumpWidget(host(const NuqatiStepHeader(number: 2, title: 'Photograph the vehicle', trailing: '3 / 8'), rtl: true));
      expect(find.text('2'), findsOneWidget);
      expect(find.byIcon(Icons.check_rounded), findsNothing);
      expect(Directionality.of(tester.element(find.text('3 / 8'))), TextDirection.ltr);
      await tester.pumpWidget(host(const NuqatiStepHeader(number: 2, title: 'Photograph the vehicle', done: true, trailing: '8 / 8')));
      expect(find.text('2'), findsNothing);
      expect(find.byIcon(Icons.check_rounded), findsOneWidget);
    });

    testWidgets('a photo tile: a camera and its name before; the picture, a tick and its name after; a tap in both cases', (tester) async {
      var taps = 0;
      await tester.pumpWidget(host(NuqatiPhotoTile(label: 'Front', bytes: null, onTap: () => taps++)));
      expect(find.byIcon(Icons.photo_camera_outlined), findsOneWidget);
      expect(find.text('Front'), findsOneWidget);
      expect(find.byType(Image), findsNothing);
      await tester.tap(find.byType(NuqatiPhotoTile));
      expect(taps, 1);
      await tester.pumpWidget(host(NuqatiPhotoTile(label: 'Front', bytes: png, onTap: () => taps++)));
      expect(find.byType(Image), findsOneWidget);
      expect(find.byIcon(Icons.check_rounded), findsOneWidget);
      expect(find.byIcon(Icons.photo_camera_outlined), findsNothing);
      expect(find.text('Front'), findsOneWidget);
      await tester.tap(find.byType(NuqatiPhotoTile));
      expect(taps, 2);
    });

    testWidgets('a photo tile with no handler cannot be tapped (while sending)', (tester) async {
      await tester.pumpWidget(host(const NuqatiPhotoTile(label: 'Front', bytes: null, onTap: null)));
      await tester.tap(find.byType(NuqatiPhotoTile), warnIfMissed: false);
      expect(tester.takeException(), isNull);
    });

    testWidgets('photo tiles grow with the font so a two-line name fits', (tester) async {
      await tester.pumpWidget(host(const NuqatiPhotoTile(label: 'Engine compartment', bytes: null, onTap: null)));
      final normal = tester.getSize(find.byType(NuqatiPhotoTile)).height;
      await tester.pumpWidget(host(const NuqatiPhotoTile(label: 'Engine compartment', bytes: null, onTap: null), scale: 1.35));
      expect(tester.getSize(find.byType(NuqatiPhotoTile)).height, greaterThan(normal));
      expect(tester.takeException(), isNull);
    });

    testWidgets('the photo grid is two columns on a phone and four on a wide screen, and a lone last tile keeps its size', (tester) async {
      Widget grid() => NuqatiPhotoGrid(children: [for (var i = 0; i < 5; i++) SizedBox(key: Key('tile-$i'), height: 40)]);
      await tester.pumpWidget(host(grid(), width: 360));
      final a = tester.getRect(find.byKey(const Key('tile-0')));
      final b = tester.getRect(find.byKey(const Key('tile-1')));
      final last = tester.getRect(find.byKey(const Key('tile-4')));
      expect(a.top, b.top);
      expect(a.width, b.width);
      expect(last.top, greaterThan(a.top));
      expect(last.width, a.width, reason: 'the odd tile is not stretched across the row');
      expect(tester.getRect(find.byKey(const Key('tile-2'))).top, greaterThan(a.top));
      await tester.pumpWidget(host(grid(), width: 800));
      expect(tester.getRect(find.byKey(const Key('tile-3'))).top, tester.getRect(find.byKey(const Key('tile-0'))).top, reason: 'four in a row');
      expect(tester.getRect(find.byKey(const Key('tile-4'))).top, greaterThan(tester.getRect(find.byKey(const Key('tile-0'))).top));
    });

    testWidgets('a toggle chip: off is an outline, on has a tick; it is at least 44 high and taps', (tester) async {
      var on = false;
      await tester.pumpWidget(StatefulBuilder(builder: (context, setState) => host(
            NuqatiToggleChip(key: const Key('chip'), label: 'Jack', selected: on, onTap: () => setState(() => on = !on)))));
      expect(find.byIcon(Icons.add_circle_outline_rounded), findsOneWidget);
      expect(tester.getSize(find.byKey(const Key('chip'))).height, greaterThanOrEqualTo(44));
      await tester.tap(find.byKey(const Key('chip')));
      await tester.pump();
      expect(on, isTrue);
      expect(find.byIcon(Icons.check_circle_rounded), findsOneWidget);
    });

    testWidgets('the bottom bar keeps its content clear of the home indicator and the gesture bar', (tester) async {
      await tester.pumpWidget(MaterialApp(
        home: MediaQuery(
          data: const MediaQueryData(size: Size(360, 800), padding: EdgeInsets.only(bottom: 34)),
          child: const Align(alignment: Alignment.bottomCenter, child: NuqatiBottomBar(child: SizedBox(key: Key('inside'), height: 54))),
        ),
      ));
      final bar = tester.getRect(find.byType(NuqatiBottomBar));
      final inside = tester.getRect(find.byKey(const Key('inside')));
      expect(inside.bottom, lessThanOrEqualTo(bar.bottom - 34 + 0.5), reason: 'the content ends above the inset');
      expect(inside.top, greaterThan(bar.top), reason: 'with a little air above it');
      expect(bar.width, greaterThanOrEqualTo(inside.width));
    });

    testWidgets('a toggle chip with a long name wraps inside the width it is given', (tester) async {
      await tester.pumpWidget(host(const Row(children: [Expanded(child: NuqatiToggleChip(label: 'A fire extinguisher of the large kind', selected: true, onTap: null))]), width: 180, scale: 1.35));
      expect(tester.takeException(), isNull);
    });

    testWidgets('the step strip: one bar per step, the count always left to right, and it fits a narrow screen', (tester) async {
      await tester.pumpWidget(host(const NuqatiStepStrip(done: [true, true, false, false, false]), rtl: true));
      expect(find.text('2 / 5'), findsOneWidget);
      expect(Directionality.of(tester.element(find.text('2 / 5'))), TextDirection.ltr);
      expect(find.byType(AnimatedContainer), findsNWidgets(5));
      await tester.pumpWidget(host(const NuqatiStepStrip(done: [true, true, true, true]), width: 160, scale: 1.35));
      expect(find.text('4 / 4'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('the vehicle card shows the emblem of the make, and the card, badge and section title fit a narrow screen at a large font', (tester) async {
      await tester.pumpWidget(host(const NuqatiVehicleCard(caption: 'Your vehicle', plate: 'ABC 1234', model: 'Toyota Hilux', odometerLabel: 'Odometer', odometer: '84,000 km')));
      // the first letter of the make in a ring (our own emblem, not the maker's badge); the drawn car is gone
      expect(find.descendant(of: find.byType(NuqatiMakeEmblem), matching: find.text('T')), findsOneWidget);
      expect(find.byWidgetPredicate((w) => w is CustomPaint && w.painter is NuqatiCarPainter), findsNothing);
      expect(NuqatiMakeEmblem.initial('audi A8'), 'A');
      expect(NuqatiMakeEmblem.initial('  نيسان صني'), 'ن');
      expect(NuqatiMakeEmblem.initial(''), '');
      await tester.pumpWidget(host(const NuqatiVehicleCard(caption: 'Your vehicle', plate: 'ABC 1234', model: '')));
      expect(find.descendant(of: find.byType(NuqatiMakeEmblem), matching: find.byIcon(Icons.directions_car_filled_rounded)), findsOneWidget, reason: 'no make known: a small car');
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(host(
          const NuqatiCard(
            child: Column(children: [
              NuqatiSectionTitle(text: 'Service reminders with a very long title for a small phone', icon: Icons.event_repeat_rounded, trailing: '12'),
              Row(children: [NuqatiIconBadge(icon: Icons.build, color: Colors.orange), Expanded(child: Text('A row next to the badge'))]),
            ]),
          ),
          width: 160,
          scale: 1.35));
      expect(tester.takeException(), isNull);
    });
  });

  test('four more photos are optional: the equipment or anything else (the owner, 17 December 2026)', () {
    expect(handoverExtraPhotos, ['extra_1', 'extra_2', 'extra_3', 'extra_4']);
    final without = handoverTodo(vehicleId: 1, photoKeys: handoverRequiredPhotos, damageCount: 0, missingItems: const {}, engine: 'normal', odometerText: '1', acknowledged: true);
    final withThem = handoverTodo(vehicleId: 1, photoKeys: [...handoverRequiredPhotos, ...handoverExtraPhotos], damageCount: 0, missingItems: const {}, engine: 'normal', odometerText: '1', acknowledged: true);
    expect(without.done, isTrue, reason: 'not needed');
    expect(withThem.done, isTrue);
    expect(withThem.photoCount, without.photoCount);
  });
}
