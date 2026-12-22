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

  // The Al-Riadah Solutions emblem (the winged piston) is drawn by code too, on its own colours beside the name and in one faint
  // colour as the page background. It is 600 x 230; the points below are on that canvas.
  testWidgets('the Solutions emblem has no box: only the wings and the piston are drawn', (tester) async {
    final painted = await paint(tester, const NuqatiSolutionsEmblem(width: 600));
    int at(int x, int y, int channel) => painted.getUint8((y * 600 + x) * 4 + channel);
    for (final corner in const [(2, 2), (597, 2), (2, 227), (597, 227), (300, 10), (180, 20), (420, 20)]) {
      expect(at(corner.$1, corner.$2, 3), 0, reason: '$corner must stay transparent: nothing is drawn around the emblem');
    }
    for (final feather in const [(8, 30), (591, 30)]) {
      expect(at(feather.$1, feather.$2, 3), 255, reason: 'the tip of each wing is solid');
      expect(at(feather.$1, feather.$2, 1), greaterThan(200), reason: 'and lime; the right wing is the left one mirrored');
      expect(at(feather.$1, feather.$2, 2), lessThan(120));
    }
    expect(at(100, 60, 3), 255, reason: 'the dark outline runs between the feathers');
    expect(at(300, 171, 3), 255, reason: 'the middle of the pin is the dark outline colour');
    expect(at(300, 171, 1), lessThan(80));
    expect(at(300, 74, 0), inInclusiveRange(80, 120), reason: 'the piston crown is grey');
    expect(tester.getSize(find.byType(NuqatiSolutionsEmblem)), const Size(600, 230));
    expect(find.bySemanticsLabel('Al-Riadah Solutions'), findsOneWidget);
  });

  testWidgets('in one colour the emblem leaves the outline out, so the page shows through', (tester) async {
    const tone = Color(0xffa8d941);
    final painted = await paint(tester, const NuqatiSolutionsEmblem(width: 600, tone: tone));
    int at(int x, int y, int channel) => painted.getUint8((y * 600 + x) * 4 + channel);
    expect(at(300, 171, 3), 0, reason: 'the pin is open: no dark shape behind it');
    expect(at(100, 60, 3), 0, reason: 'no outline between the feathers');
    var solid = 0;
    for (var y = 0; y < 230; y++) {
      for (var x = 0; x < 600; x++) {
        if (at(x, y, 3) != 255) continue;
        solid++;
        expect((at(x, y, 0), at(x, y, 1), at(x, y, 2)), (0xa8, 0xd9, 0x41), reason: 'one colour only, at ($x, $y)');
      }
    }
    expect(solid, greaterThan(20000), reason: 'the feathers and the piston parts are there');
  });

  testWidgets('the emblem behind a page takes no touches and fits every screen', (tester) async {
    var taps = 0;
    for (final screen in const [Size(280, 480), Size(320, 568), Size(390, 844), Size(800, 1280), Size(844, 390)]) {
      tester.view.physicalSize = screen;
      tester.view.devicePixelRatio = 1;
      await tester.pumpWidget(Directionality(
        textDirection: TextDirection.rtl,
        child: Stack(fit: StackFit.expand, children: [
          GestureDetector(key: const Key('under'), behavior: HitTestBehavior.opaque, onTap: () => taps++),
          const NuqatiSolutionsBackdrop(),
        ]),
      ));
      expect(tester.takeException(), isNull, reason: 'no overflow on $screen');
      await tester.tapAt(Offset(screen.width / 2, screen.height * 0.6));
    }
    addTearDown(tester.view.reset);
    expect(taps, 5, reason: 'a touch on the emblem reaches the page under it');
    expect(find.bySemanticsLabel('Al-Riadah Solutions'), findsNothing, reason: 'a background picture is not read out');
  });
}
