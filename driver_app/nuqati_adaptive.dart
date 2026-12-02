import 'dart:math' as math;

import 'package:flutter/material.dart';

// Layout pieces that follow the phone they run on (iPhone and Android alike).
//
// Phones differ in width (280 to 600+ dp), in height (a small iPhone is 667 dp tall, a long Android phone 900+), in density and in the
// user's font-size and display-size settings. [NuqatiScreen] turns the real width and height into one answer ("tight", normal, roomy) that
// every gap, bar and big number follows, so the home screen gets what fits instead of a layout made for one phone. Nothing here has
// a fixed height or a fixed pixel size: the ring is sized from the width it is given, text inside it shrinks to fit the circle, and
// tiles in a row always share the height of the tallest one, so a long label (Arabic, Urdu, a large font) makes the row taller instead
// of overflowing. driver_app/test/adaptive_layout_test.dart renders these on many screen sizes and font scales in CI.

/// Largest and smallest system font scale the driver app follows. Beyond these a phone set to "largest font" breaks every screen and a
/// driver glancing at the phone gains nothing. Applied once, at the root, by [nuqatiClampTextScale].
const double nuqatiMaxTextScale = 1.35;
const double nuqatiMinTextScale = 0.85;

/// `MaterialApp.builder`: keeps the system font scale between [nuqatiMinTextScale] and [nuqatiMaxTextScale].
Widget nuqatiClampTextScale(BuildContext context, Widget? child) {
  final media = MediaQuery.of(context);
  return MediaQuery(
    data: media.copyWith(
      textScaler: media.textScaler.clamp(minScaleFactor: nuqatiMinTextScale, maxScaleFactor: nuqatiMaxTextScale),
    ),
    child: child ?? const SizedBox.shrink(),
  );
}

/// Ring diameter for the width available: about half of it, never smaller than 132 or larger than 220 (and never wider than the space).
/// With [screenHeight] the ring is also kept to about a fifth of the screen's height (never below 112), so on a short screen (a small
/// phone, a phone held sideways) the ring leaves room for the counters instead of filling the screen.
double nuqatiRingDiameter(double availableWidth, {double? screenHeight}) {
  var wanted = (availableWidth * 0.5).clamp(132.0, 220.0).toDouble();
  if (screenHeight != null) {
    final byHeight = (screenHeight * 0.22).clamp(112.0, 220.0).toDouble();
    if (byHeight < wanted) wanted = byHeight;
  }
  return wanted > availableWidth ? availableWidth : wanted;
}

/// How much room this phone gives the page, worked out from the real width and height of the screen (not from the name of the phone), so
/// a small iPhone, a long Android phone with a gesture bar, a phone held sideways, a split screen and a tablet each get what fits.
class NuqatiScreen {
  const NuqatiScreen(this.width, this.height);

  factory NuqatiScreen.of(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    return NuqatiScreen(size.width, size.height);
  }

  final double width;
  final double height;

  /// Short or narrow: a small iPhone or Android phone, a phone held sideways, a split screen. Gaps shrink and the bars get slimmer.
  bool get tight => height < 700 || width < 350;

  /// A tablet (or any large screen) held upright: a little more air.
  bool get roomy => !tight && width >= 600;

  /// What a gap, a padding or a big number is multiplied by: 0.8 when tight, 1.15 when roomy, 1 otherwise.
  double get scale => tight ? 0.8 : (roomy ? 1.15 : 1.0);

  /// [value] (what suits a normal phone) made to suit this screen.
  double fit(double value) => value * scale;

  /// Minimum height of one item of the bottom bar.
  double get navHeight => tight ? 56 : 64;
}

/// How many equal columns fit: each tile at least [minTileWidth] wide, at most [maxColumns], never more columns than tiles.
int nuqatiGridColumns({
  required double width,
  required int count,
  required double minTileWidth,
  double spacing = 8,
  int maxColumns = 5,
}) {
  if (count <= 1) return 1;
  var columns = ((width + spacing) / (minTileWidth + spacing)).floor();
  if (columns > maxColumns) columns = maxColumns;
  if (columns > count) columns = count;
  if (columns < 1) columns = 1;
  // Even rows: five tiles as four and one alone look like a mistake, three and two look intended.
  final rows = (count + columns - 1) ~/ columns;
  return (count + rows - 1) ~/ rows;
}

/// The driver's score as a ring with the points inside and a word (GREEN / AMBER / RED) below. The ring follows the width it is given.
/// Whatever is written inside is scaled down, if needed, to stay inside the circle, whatever the phone's font size.
class NuqatiScoreRing extends StatelessWidget {
  const NuqatiScoreRing({
    super.key,
    required this.value,
    required this.label,
    required this.progress,
    required this.color,
    this.trackColor = Colors.white12,
  });

  final String value;
  final String label;
  final double progress;
  final Color color;
  final Color trackColor;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, constraints) {
      final available = constraints.hasBoundedWidth ? constraints.maxWidth : 220.0;
      final diameter = nuqatiRingDiameter(available, screenHeight: MediaQuery.sizeOf(context).height);
      final stroke = diameter * 0.078;
      final inner = diameter - 2 * stroke;
      // A rectangle whose corners stay inside the free circle: (0.78 w)^2 + (0.58 w)^2 < w^2.
      final boxWidth = inner * 0.78;
      final boxHeight = inner * 0.58;
      return Center(
        child: SizedBox(
          width: diameter,
          height: diameter,
          child: Stack(
            alignment: Alignment.center,
            children: [
              SizedBox.expand(
                child: CircularProgressIndicator(
                  value: progress.clamp(0.0, 1.0).toDouble(),
                  strokeWidth: stroke,
                  backgroundColor: trackColor,
                  valueColor: AlwaysStoppedAnimation<Color>(color),
                  strokeCap: StrokeCap.round,
                ),
              ),
              SizedBox(
                width: boxWidth,
                height: boxHeight,
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      // Sized from the ring, not from the system font size: the ring itself already follows the screen.
                      Text(
                        value,
                        maxLines: 1,
                        textScaler: TextScaler.noScaling,
                        style: TextStyle(color: color, fontSize: diameter * 0.38, fontWeight: FontWeight.w900, height: 1),
                      ),
                      SizedBox(height: diameter * 0.025),
                      Text(
                        label,
                        maxLines: 1,
                        textScaler: TextScaler.noScaling,
                        style: TextStyle(color: color, fontSize: (diameter * 0.08).clamp(11.0, 16.0).toDouble(), fontWeight: FontWeight.bold),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      );
    });
  }
}

/// An icon, a number and a word below it. No fixed height: [large] only sets a minimum.
class NuqatiMetricTile extends StatelessWidget {
  const NuqatiMetricTile({
    super.key,
    required this.label,
    required this.value,
    required this.icon,
    required this.accent,
    required this.fill,
    this.large = false,
    this.border,
  });

  final String label;
  final String value;
  final IconData icon;
  final Color accent;
  final Color fill;
  final bool large;
  final Color? border;

  @override
  Widget build(BuildContext context) {
    return Container(
      alignment: Alignment.center,
      constraints: BoxConstraints(minHeight: large ? NuqatiScreen.of(context).fit(112) : 0),
      padding: EdgeInsets.symmetric(vertical: large ? 12 : 8, horizontal: large ? 6 : 4),
      decoration: BoxDecoration(
        color: fill,
        borderRadius: BorderRadius.circular(large ? 18 : 12),
        border: border == null ? null : Border.all(color: border!),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, color: accent, size: large ? 24 : 18),
          SizedBox(height: large ? 7 : 2),
          Text(
            value,
            maxLines: 1,
            style: TextStyle(color: Colors.white, fontSize: large ? 25 : 20, fontWeight: large ? FontWeight.w800 : FontWeight.bold),
          ),
          SizedBox(height: large ? 3 : 0),
          Text(
            label,
            textAlign: TextAlign.center,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(color: Colors.white70, fontSize: large ? 11 : 10),
          ),
        ],
      ),
    );
  }
}

/// Lays the tiles out in rows of equal columns. Every row is as tall as its tallest tile and all tiles in it share that height. The
/// number of columns follows the width and the font size, so a larger font gives fewer, wider tiles.
class NuqatiEqualGrid extends StatelessWidget {
  const NuqatiEqualGrid({
    super.key,
    required this.children,
    this.minTileWidth = 92,
    this.spacing = 8,
    this.maxColumns = 5,
  });

  final List<Widget> children;
  final double minTileWidth;
  final double spacing;
  final int maxColumns;

  @override
  Widget build(BuildContext context) {
    if (children.isEmpty) return const SizedBox.shrink();
    final fontScale = MediaQuery.textScalerOf(context).scale(1.0);
    return LayoutBuilder(builder: (context, constraints) {
      final width = constraints.hasBoundedWidth ? constraints.maxWidth : 320.0;
      final columns = nuqatiGridColumns(
        width: width,
        count: children.length,
        minTileWidth: minTileWidth * (fontScale < 1 ? 1.0 : fontScale),
        spacing: spacing,
        maxColumns: maxColumns,
      );
      final rows = <Widget>[];
      for (var start = 0; start < children.length; start += columns) {
        final cells = <Widget>[];
        for (var i = 0; i < columns; i++) {
          if (i > 0) cells.add(SizedBox(width: spacing));
          final index = start + i;
          cells.add(Expanded(child: index < children.length ? children[index] : const SizedBox.shrink()));
        }
        if (rows.isNotEmpty) rows.add(SizedBox(height: spacing));
        rows.add(IntrinsicHeight(child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: cells)));
      }
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: rows);
    });
  }
}

/// One thing known about the driver or the vehicle: a small icon in front of a short text, so no word such as "Company:" is needed.
/// [label] is what a screen reader says for the icon.
class NuqatiFact {
  const NuqatiFact({required this.text, this.icon, this.label, this.color = Colors.white70, this.bold = false});

  final String text;
  final IconData? icon;
  final String? label;
  final Color color;
  final bool bold;
}

/// The driver at the top of the home screen: a name, the facts below it (they flow onto a second line only when the width or the font
/// size needs it) and whether the phone has a GPS fix. Few words: the icons say what each fact is.
class NuqatiDriverCard extends StatelessWidget {
  const NuqatiDriverCard({
    super.key,
    required this.name,
    required this.facts,
    required this.gpsReady,
    this.gpsLabel,
    this.onGpsTap,
    this.accent = const Color(0xffa8d941),
  });

  final String name;
  final List<NuqatiFact> facts;
  final bool gpsReady;
  final String? gpsLabel;

  /// Called when the GPS sign is tapped (the app explains there what the colour means); without it the sign is only a picture.
  final VoidCallback? onGpsTap;
  final Color accent;

  Widget _fact(NuqatiFact fact) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (fact.icon != null) ...[
          Icon(fact.icon, size: 14, color: fact.color, semanticLabel: fact.label),
          const SizedBox(width: 4),
        ],
        Flexible(
          child: Text(
            fact.text,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(color: fact.color, fontSize: 12, fontWeight: fact.bold ? FontWeight.bold : FontWeight.normal),
          ),
        ),
      ],
    );
  }

  Widget _gpsSign() {
    final sign = Icon(gpsReady ? Icons.gps_fixed : Icons.gps_off, color: gpsReady ? accent : Colors.orangeAccent, semanticLabel: gpsLabel);
    if (onGpsTap == null) return sign;
    return InkResponse(key: const ValueKey('nuqati-gps-sign'), onTap: onGpsTap, radius: 24, child: Padding(padding: const EdgeInsets.all(6), child: sign));
  }

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    return Row(
      children: [
        CircleAvatar(
          radius: screen.fit(18),
          backgroundColor: accent,
          child: Icon(Icons.person, color: const Color(0xff0b1c30), size: screen.fit(20)),
        ),
        SizedBox(width: screen.fit(10)),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 16)),
              const SizedBox(height: 3),
              Wrap(spacing: screen.fit(12), runSpacing: 3, children: [for (final fact in facts) _fact(fact)]),
            ],
          ),
        ),
        const SizedBox(width: 8),
        _gpsSign(),
      ],
    );
  }
}

/// The Nuqati mark drawn with code: a route line that turns twice and ends in two rings.
///
/// It is not a picture, so it has no box, no edge and no blur at any size, and the ring holes show whatever is behind it. The numbers are
/// the measurements in ops/brand/make_app_icons.py (a 1024 px canvas); backend/test_app_icon_contract.py checks they still agree.
class NuqatiMark extends StatelessWidget {
  const NuqatiMark({super.key, required this.size, this.color = const Color(0xffa8d941)});

  /// Width and height of the square the mark is centred in.
  final double size;
  final Color color;

  @override
  Widget build(BuildContext context) => Semantics(
        label: 'Nuqati',
        image: true,
        child: ExcludeSemantics(child: SizedBox(width: size, height: size, child: CustomPaint(painter: NuqatiMarkPainter(color)))),
      );
}

class NuqatiMarkPainter extends CustomPainter {
  const NuqatiMarkPainter(this.color);

  final Color color;

  // The tight box around the mark on the 1024 px canvas.
  static const double boxLeft = 265, boxTop = 232, boxRight = 766, boxBottom = 785;

  @override
  void paint(Canvas canvas, Size size) {
    const width = boxRight - boxLeft, height = boxBottom - boxTop;
    final scale = math.min(size.width / width, size.height / height);
    canvas.translate((size.width - width * scale) / 2, (size.height - height * scale) / 2);
    canvas.scale(scale);
    canvas.translate(-boxLeft, -boxTop);
    final stroke = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 46
      ..isAntiAlias = true;
    const turn = Radius.circular(89.25);
    final route = Path()
      ..moveTo(590, 330)
      ..lineTo(380, 330)
      ..arcToPoint(const Offset(380, 508.5), radius: turn, clockwise: false)
      ..lineTo(640, 508.5)
      ..arcToPoint(const Offset(640, 687), radius: turn)
      ..lineTo(441, 687);
    canvas.drawPath(route, stroke);
    canvas.drawCircle(const Offset(668, 330), 75, stroke);
    canvas.drawCircle(const Offset(363, 687), 75, stroke);
  }

  @override
  bool shouldRepaint(NuqatiMarkPainter old) => old.color != color;
}
