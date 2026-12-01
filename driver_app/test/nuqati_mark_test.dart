// The logo inside the app is drawn by code (NuqatiMark in nuqati_adaptive.dart), not loaded as a picture. This test paints it and checks
// the result against assets/nuqati_icon_ios.png, the full-size icon the owner already had, so the two cannot drift apart: a ring moved by
// a few pixels or a missing turn changes thousands of pixels. It also checks that the ring holes stay open (the mark has no tile behind
// it) and that the widget keeps its size. Run by CI (ci-flutter.yml): `flutter test test/nuqati_mark_test.dart`.
import 'dart:io';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/nuqati_adaptive.dart';

const navy = Color(0xff0b1c30);

// The mark's box on the 1024 px canvas is 501 x 553; drawn in a 553 px square it is 1:1 and sits 26 px from the left.
const side = 553;
const offsetX = 26; // (553 - 501) / 2
const boxLeft = 265, boxTop = 232;

Future<ByteData> paint(WidgetTester tester, Widget child) async {
  final key = GlobalKey();
  await tester.pumpWidget(Directionality(
    textDirection: TextDirection.ltr,
    child: Align(alignment: Alignment.topLeft, child: RepaintBoundary(key: key, child: child)),
  ));
  final boundary = key.currentContext!.findRenderObject() as RenderRepaintBoundary;
  final data = await tester.runAsync(() async {
    final image = await boundary.toImage(pixelRatio: 1.0);
    return image.toByteData(format: ui.ImageByteFormat.rawRgba);
  });
  return data!;
}

void main() {
  testWidgets('the drawn mark matches the icon the owner already had', (tester) async {
    final painted = await paint(tester, Container(width: 553, height: 553, color: navy, child: const NuqatiMark(size: 553)));
    final reference = await tester.runAsync(() async {
      final codec = await ui.instantiateImageCodec(Uint8List.fromList(File('assets/nuqati_icon_ios.png').readAsBytesSync()));
      final frame = await codec.getNextFrame();
      return frame.image.toByteData(format: ui.ImageByteFormat.rawRgba);
    });
    var wrong = 0;
    for (var y = 0; y < side; y++) {
      for (var x = 0; x < side; x++) {
        final mine = painted.getUint8((y * side + x) * 4 + 1); // green channel: navy 28, lime 217
        final rx = x - offsetX + boxLeft, ry = y + boxTop;
        final theirs = reference!.getUint8((ry * 1024 + rx) * 4 + 1);
        if ((mine - theirs).abs() > 120) wrong++;
      }
    }
    expect(wrong, lessThan(600), reason: '$wrong pixels differ from nuqati_icon_ios.png: the drawn mark no longer matches the icon');
  });

  testWidgets('there is no tile behind the mark: the ring holes and the outside stay transparent', (tester) async {
    final painted = await paint(tester, const NuqatiMark(size: 553));
    int alphaAt(int x, int y) => painted.getUint8((y * side + x) * 4 + 3);
    expect(alphaAt(668 - boxLeft + offsetX, 330 - boxTop), 0, reason: 'the top ring is open in the middle');
    expect(alphaAt(363 - boxLeft + offsetX, 687 - boxTop), 0, reason: 'the bottom ring is open in the middle');
    expect(alphaAt(2, 2), 0, reason: 'nothing is drawn outside the mark');
    expect(alphaAt(side - 3, side - 3), 0);
    expect(alphaAt(510 - boxLeft + offsetX, 508 - boxTop), 255, reason: 'the middle bar is solid');
  });

  testWidgets('the mark keeps the size it is given and does not overflow', (tester) async {
    for (final size in <double>[24, 88, 90, 300]) {
      await tester.pumpWidget(Directionality(textDirection: TextDirection.ltr, child: Center(child: NuqatiMark(size: size))));
      expect(tester.getSize(find.byType(NuqatiMark)), Size(size, size));
      expect(tester.takeException(), isNull);
    }
    expect(find.bySemanticsLabel('Nuqati'), findsOneWidget);
  });
}
