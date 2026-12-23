import 'dart:async';
import 'dart:math' as math;
import 'dart:typed_data';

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

/// The app's language ('en', 'ar' or 'ur'), set when the driver picks it and when the app starts. In Arabic and Urdu the whole app is
/// drawn right to left: text starts on the right and rows run from the right, as in any Arabic app (the owner, 18 December 2026).
final ValueNotifier<String> nuqatiAppLanguage = ValueNotifier<String>('en');

TextDirection nuqatiDirectionOf(String language) => language == 'ar' || language == 'ur' ? TextDirection.rtl : TextDirection.ltr;

/// `MaterialApp.builder`: every page, dialog and sheet follows the app's language direction ([nuqatiAppLanguage]), and the system
/// font scale is kept within bounds ([nuqatiClampTextScale]).
Widget nuqatiAppShell(BuildContext context, Widget? child) => ValueListenableBuilder<String>(
      valueListenable: nuqatiAppLanguage,
      builder: (context, language, _) => Directionality(textDirection: nuqatiDirectionOf(language), child: nuqatiClampTextScale(context, child)),
    );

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

/// One event counter of the Driving page: a word, how many, and the icon that says which.
class NuqatiBoardEvent {
  const NuqatiBoardEvent({required this.label, required this.count, required this.icon});

  final String label;
  final int count;
  final IconData icon;
}

/// The Driving page on one screen, for any phone, without scrolling.
///
/// It fills the height it is given (the space between the top bar and the bottom tabs): the speed gauge and the four event counters share
/// what is left after the acceleration row and the two small notes (the connection status and the GPS disclaimer) have taken theirs, and
/// every size comes from that height and the real width. Inside each box everything is scaled down, never cut, so no phone and no font size
/// can overflow. Only when a phone is so small, or the font so large, that the gauge and the counters would drop below a readable minimum,
/// does the page scroll, instead of squeezing them further. A phone held sideways puts the gauge on the left and the rest on the right.
/// driver_app/test/driving_board_test.dart renders it on many screens, font sizes and languages.
class NuqatiDrivingBoard extends StatelessWidget {
  const NuqatiDrivingBoard({
    super.key,
    required this.speedKmh,
    required this.limitKmh,
    required this.speedLabel,
    required this.limitLabel,
    required this.events,
    required this.accelerationText,
    required this.accelerationLabel,
    required this.severeText,
    required this.severeCount,
    required this.status,
    required this.footer,
    this.accent = const Color(0xffa8d941),
    this.fill = const Color(0xe617334d),
  });

  final double speedKmh;
  final double limitKmh;
  final String speedLabel;
  final String limitLabel;

  /// Four counters, shown two by two.
  final List<NuqatiBoardEvent> events;
  final String accelerationText;
  final String accelerationLabel;
  final String severeText;
  final int severeCount;
  final String status;
  final String footer;
  final Color accent;
  final Color fill;

  static const TextStyle _statusStyle = TextStyle(fontSize: 12);
  static const TextStyle _footerStyle = TextStyle(fontSize: 10.5);
  static const double _tileSpacing = 8;
  // The smallest the gauge panel and the two rows of counters are allowed to get before the page scrolls instead.
  static const double _minSpeedPanel = 150;
  static const double _minTiles = 2 * 48 + _tileSpacing;
  static const double _maxTiles = 2 * 112 + _tileSpacing;

  /// Height of [text] in [style] at [width], with the system font scale and the font the screen uses (so the page can give the notes
  /// exactly the room they need and share the rest).
  double _textHeight(BuildContext context, String text, TextStyle style, double width, {int? maxLines}) {
    final painter = TextPainter(
      text: TextSpan(text: text, style: DefaultTextStyle.of(context).style.merge(style)),
      textDirection: Directionality.of(context),
      textScaler: MediaQuery.textScalerOf(context),
      maxLines: maxLines,
    )..layout(maxWidth: math.max(40.0, width));
    final height = painter.height;
    painter.dispose();
    return height;
  }

  double _notesHeight(BuildContext context, double width) {
    final statusHeight = _textHeight(context, status, _statusStyle, width - 19, maxLines: 2);
    final footerHeight = _textHeight(context, footer, _footerStyle, width);
    return statusHeight + 4 + footerHeight + 2;
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, box) {
      final screen = NuqatiScreen.of(context);
      final width = box.maxWidth.isFinite ? box.maxWidth : screen.width;
      final height = box.maxHeight.isFinite ? box.maxHeight : screen.height;
      final gap = screen.fit(10);
      final fontScale = math.max(1.0, MediaQuery.textScalerOf(context).scale(1.0));
      final accelerationHeight = screen.fit(60) * fontScale;
      if (width > height * 1.15) {
        return _landscape(context, width, height, gap, accelerationHeight);
      }
      return _portrait(context, width, height, gap, accelerationHeight);
    });
  }

  Widget _portrait(BuildContext context, double width, double height, double gap, double accelerationHeight) {
    final notesHeight = _notesHeight(context, width);
    final remaining = height - accelerationHeight - notesHeight - 3 * gap - 1;
    double speedHeight;
    double tilesHeight;
    if (remaining >= _minSpeedPanel + _minTiles) {
      tilesHeight = (remaining * 0.43).clamp(_minTiles, _maxTiles).toDouble();
      speedHeight = remaining - tilesHeight;
    } else {
      // Too little room for everything at a readable size: keep the minimums and let the page scroll.
      speedHeight = _minSpeedPanel;
      tilesHeight = _minTiles;
    }
    final total = speedHeight + tilesHeight + accelerationHeight + notesHeight + 3 * gap;
    return SingleChildScrollView(
      physics: total <= height ? const NeverScrollableScrollPhysics() : const ClampingScrollPhysics(),
      child: SizedBox(
        width: width,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SizedBox(height: speedHeight, child: _speedPanel()),
            SizedBox(height: gap),
            SizedBox(height: tilesHeight, child: _eventsGrid(width, tilesHeight)),
            SizedBox(height: gap),
            SizedBox(height: accelerationHeight, child: _accelerationRow(width)),
            SizedBox(height: gap),
            SizedBox(height: notesHeight, child: _notes(width)),
          ],
        ),
      ),
    );
  }

  Widget _landscape(BuildContext context, double width, double height, double gap, double accelerationHeight) {
    final leftWidth = width * 0.42;
    final rightWidth = width - leftWidth - gap;
    final notesHeight = _notesHeight(context, rightWidth);
    final needed = _minTiles + accelerationHeight + notesHeight + 2 * gap;
    final contentHeight = math.max(height - 1, needed);
    final tilesHeight = contentHeight - accelerationHeight - notesHeight - 2 * gap;
    return SingleChildScrollView(
      physics: contentHeight <= height ? const NeverScrollableScrollPhysics() : const ClampingScrollPhysics(),
      child: SizedBox(
        width: width,
        height: contentHeight,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SizedBox(width: leftWidth, child: _speedPanel()),
            SizedBox(width: gap),
            SizedBox(
              width: rightWidth,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SizedBox(height: tilesHeight, child: _eventsGrid(rightWidth, tilesHeight)),
                  SizedBox(height: gap),
                  SizedBox(height: accelerationHeight, child: _accelerationRow(rightWidth)),
                  SizedBox(height: gap),
                  SizedBox(height: notesHeight, child: _notes(rightWidth)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  BoxDecoration _card(double radius) => BoxDecoration(
        color: fill,
        borderRadius: BorderRadius.circular(radius),
        border: Border.all(color: Colors.white12),
      );

  /// The gauge: a ring that fills with the speed, a tick where the company's limit is, green below it, amber near it, red above it.
  Widget _speedPanel() {
    final speed = speedKmh.isFinite && speedKmh > 0 ? speedKmh : 0.0;
    final limit = limitKmh.isFinite && limitKmh > 0 ? limitKmh : 100.0;
    final ratio = speed / limit;
    final color = ratio > 1.0 ? Colors.redAccent : (ratio >= 0.9 ? Colors.amber : accent);
    final scaleTop = limit * 1.5;
    return Semantics(
      container: true,
      label: '$speedLabel ${speed.round()} km/h. $limitLabel ${limit.round()} km/h.',
      child: ExcludeSemantics(
        child: Container(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
          decoration: _card(22),
          child: Column(
            children: [
              SizedBox(
                height: 20,
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text(speedLabel, maxLines: 1, style: const TextStyle(color: Colors.white70, fontSize: 13, fontWeight: FontWeight.w600, letterSpacing: 0.6)),
                ),
              ),
              Expanded(
                child: LayoutBuilder(builder: (context, c) {
                  final diameter = math.min(c.maxWidth, c.maxHeight).clamp(0.0, 340.0).toDouble();
                  return Center(
                    child: SizedBox(
                      width: diameter,
                      height: diameter,
                      child: _gauge(diameter, speed, color, (speed / scaleTop).clamp(0.0, 1.0).toDouble(), limit / scaleTop),
                    ),
                  );
                }),
              ),
              SizedBox(
                height: 24,
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.speed, size: 15, color: Colors.white54),
                      const SizedBox(width: 6),
                      Text(limitLabel, maxLines: 1, style: const TextStyle(color: Colors.white70, fontSize: 13)),
                      const SizedBox(width: 6),
                      Text('${limit.round()} km/h', maxLines: 1, textDirection: TextDirection.ltr, style: const TextStyle(color: Colors.white, fontSize: 13, fontWeight: FontWeight.w800)),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _gauge(double diameter, double speed, Color color, double progress, double limitFraction) {
    final inner = diameter - 2 * diameter * 0.085;
    return Stack(
      alignment: Alignment.center,
      children: [
        SizedBox.expand(
          child: CustomPaint(painter: _GaugePainter(progress: progress, limitFraction: limitFraction, color: color)),
        ),
        // Sized from the ring, not from the system font size: the ring itself already follows the screen.
        SizedBox(
          width: inner * 0.78,
          height: inner * 0.56,
          child: FittedBox(
            fit: BoxFit.scaleDown,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(
                  speed.round().toString(),
                  maxLines: 1,
                  textScaler: TextScaler.noScaling,
                  style: TextStyle(color: color, fontSize: diameter * 0.40, fontWeight: FontWeight.w900, height: 1),
                ),
                Text(
                  'km/h',
                  maxLines: 1,
                  textScaler: TextScaler.noScaling,
                  style: TextStyle(color: Colors.white70, fontSize: (diameter * 0.085).clamp(11.0, 18.0).toDouble(), fontWeight: FontWeight.bold),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _eventsGrid(double width, double height) {
    final cellWidth = (width - _tileSpacing) / 2;
    final cellHeight = (height - _tileSpacing) / 2;
    Widget cell(int index) => SizedBox(
          width: cellWidth,
          height: cellHeight,
          child: index < events.length ? _eventCell(events[index], cellWidth, cellHeight) : null,
        );
    return Column(
      children: [
        Row(children: [cell(0), const SizedBox(width: _tileSpacing), cell(1)]),
        const SizedBox(height: _tileSpacing),
        Row(children: [cell(2), const SizedBox(width: _tileSpacing), cell(3)]),
      ],
    );
  }

  /// An icon in a round chip, the word and the number. A counter above zero turns amber, so the eye finds what happened.
  Widget _eventCell(NuqatiBoardEvent event, double width, double height) {
    final hot = event.count > 0;
    final tint = hot ? Colors.orangeAccent : accent;
    final chip = (height * 0.5).clamp(24.0, 40.0).toDouble();
    final textWidth = math.max(20.0, width - 20 - chip - 8);
    final valueSize = (height * 0.36).clamp(18.0, 34.0).toDouble();
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: _card(16),
      child: Row(
        children: [
          Container(
            width: chip,
            height: chip,
            decoration: BoxDecoration(shape: BoxShape.circle, color: tint.withOpacity(0.16)),
            child: Icon(event.icon, size: chip * 0.55, color: tint),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: FittedBox(
              fit: BoxFit.scaleDown,
              alignment: AlignmentDirectional.centerStart,
              child: SizedBox(
                width: textWidth,
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(event.label, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white70, fontSize: 11.5)),
                    Text(
                      '${event.count}',
                      maxLines: 1,
                      textScaler: TextScaler.noScaling,
                      style: TextStyle(color: hot ? Colors.orangeAccent : Colors.white, fontSize: valueSize, fontWeight: FontWeight.w800, height: 1.1),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// The acceleration (or braking) now, and the number of severe events as a pill that turns amber when there are some.
  Widget _accelerationRow(double width) {
    final severe = severeCount > 0;
    final tint = severe ? Colors.orangeAccent : Colors.white70;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14),
      decoration: _card(16),
      child: Row(
        children: [
          Icon(Icons.swap_vert, color: accent, size: 22),
          const SizedBox(width: 10),
          Expanded(
            child: FittedBox(
              fit: BoxFit.scaleDown,
              alignment: AlignmentDirectional.centerStart,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(accelerationLabel, maxLines: 1, style: const TextStyle(color: Colors.white70, fontSize: 11.5)),
                  Text(accelerationText, maxLines: 1, style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w800)),
                ],
              ),
            ),
          ),
          const SizedBox(width: 8),
          ConstrainedBox(
            constraints: BoxConstraints(maxWidth: width * 0.42),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(
                  color: tint.withOpacity(0.12),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(color: severe ? Colors.orangeAccent : Colors.white24),
                ),
                child: Text('$severeText: $severeCount', maxLines: 1, style: TextStyle(color: tint, fontSize: 12, fontWeight: FontWeight.w700)),
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// The connection status (two lines at most), and the GPS disclaimer below it, small and quiet.
  Widget _notes(double width) {
    return FittedBox(
      fit: BoxFit.scaleDown,
      alignment: AlignmentDirectional.topStart,
      child: SizedBox(
        width: width,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Padding(padding: EdgeInsets.only(top: 1), child: Icon(Icons.info_outline, size: 13, color: Colors.white54)),
                const SizedBox(width: 6),
                Expanded(child: Text(status, maxLines: 2, overflow: TextOverflow.ellipsis, style: _statusStyle.copyWith(color: Colors.white70))),
              ],
            ),
            const SizedBox(height: 4),
            Text(footer, style: _footerStyle.copyWith(color: Colors.orangeAccent)),
          ],
        ),
      ),
    );
  }
}

/// The speed ring: a 270 degree track open at the bottom, the part up to the speed in [color], and a short white tick where the limit is.
class _GaugePainter extends CustomPainter {
  const _GaugePainter({required this.progress, required this.limitFraction, required this.color});

  final double progress;
  final double limitFraction;
  final Color color;

  static const double _start = 0.75 * math.pi;
  static const double _sweep = 1.5 * math.pi;

  @override
  void paint(Canvas canvas, Size size) {
    final stroke = size.shortestSide * 0.085;
    final rect = Rect.fromLTWH(stroke / 2, stroke / 2, size.width - stroke, size.height - stroke);
    final track = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.round
      ..isAntiAlias = true
      ..color = Colors.white12;
    canvas.drawArc(rect, _start, _sweep, false, track);
    final shown = progress.clamp(0.0, 1.0).toDouble();
    if (shown > 0) {
      final fill = Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = stroke
        ..strokeCap = StrokeCap.round
        ..isAntiAlias = true
        ..color = color;
      canvas.drawArc(rect, _start, _sweep * shown, false, fill);
    }
    final angle = _start + _sweep * limitFraction.clamp(0.0, 1.0).toDouble();
    final center = rect.center;
    final radius = rect.width / 2;
    final tick = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke * 0.22
      ..strokeCap = StrokeCap.round
      ..isAntiAlias = true
      ..color = Colors.white;
    canvas.drawLine(
      Offset(center.dx + (radius - stroke * 0.5) * math.cos(angle), center.dy + (radius - stroke * 0.5) * math.sin(angle)),
      Offset(center.dx + (radius + stroke * 0.5) * math.cos(angle), center.dy + (radius + stroke * 0.5) * math.sin(angle)),
      tick,
    );
  }

  @override
  bool shouldRepaint(covariant _GaugePainter old) => old.progress != progress || old.limitFraction != limitFraction || old.color != color;
}

/// One line of the profile card: an icon, what it is, and the value (right-aligned; a number or an ID is always read left to right).
class NuqatiProfileRow {
  const NuqatiProfileRow({required this.icon, required this.label, required this.value, this.ltr = false});

  final IconData icon;
  final String label;
  final String value;
  final bool ltr;
}

/// The driver's profile: a round avatar with the first letter of the name, the name and a short title, and below them one line per
/// fact (icon, small grey word, value). The name and the values wrap or shrink instead of overflowing, so a long Arabic company name or a
/// large font never breaks it, and the card is as tall as its content.
class NuqatiProfileCard extends StatelessWidget {
  const NuqatiProfileCard({
    super.key,
    required this.name,
    required this.title,
    required this.rows,
    this.accent = const Color(0xffa8d941),
    this.fill = const Color(0xe617334d),
  });

  final String name;
  final String title;
  final List<NuqatiProfileRow> rows;
  final Color accent;
  final Color fill;

  static String initialOf(String name) {
    final trimmed = name.trim();
    if (trimmed.isEmpty) return '•';
    return String.fromCharCode(trimmed.runes.first).toUpperCase();
  }

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    final avatar = screen.fit(54);
    return Semantics(
      container: true,
      label: [name, title, for (final row in rows) '${row.label} ${row.value}'].join('. '),
      child: ExcludeSemantics(
        child: Container(
          width: double.infinity,
          padding: EdgeInsets.fromLTRB(screen.fit(16), screen.fit(16), screen.fit(16), screen.fit(8)),
          decoration: BoxDecoration(color: fill, borderRadius: BorderRadius.circular(22), border: Border.all(color: Colors.white12)),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Container(
                    width: avatar,
                    height: avatar,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(shape: BoxShape.circle, color: accent.withOpacity(0.16), border: Border.all(color: accent.withOpacity(0.7), width: 1.5)),
                    child: Text(initialOf(name), textScaler: TextScaler.noScaling, style: TextStyle(color: accent, fontSize: avatar * 0.44, fontWeight: FontWeight.w800)),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(name, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w800, height: 1.15)),
                        const SizedBox(height: 4),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                          decoration: BoxDecoration(color: accent.withOpacity(0.14), borderRadius: BorderRadius.circular(999)),
                          child: Text(title, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(color: accent, fontSize: 12, fontWeight: FontWeight.w700)),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              SizedBox(height: screen.fit(12)),
              const Divider(height: 1, thickness: 1, color: Colors.white12),
              for (var i = 0; i < rows.length; i++) ...[
                if (i > 0) const Divider(height: 1, thickness: 1, color: Colors.white10),
                _row(rows[i], screen),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _row(NuqatiProfileRow row, NuqatiScreen screen) {
    // The small word may take at most 46 % of the line (it wraps to two lines after that); the value gets the rest.
    return Padding(
      padding: EdgeInsets.symmetric(vertical: screen.fit(11)),
      child: LayoutBuilder(
        builder: (context, box) => Row(
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Icon(row.icon, size: 19, color: accent),
            const SizedBox(width: 10),
            ConstrainedBox(
              constraints: BoxConstraints(maxWidth: math.max(40.0, box.maxWidth * 0.46 - 29)),
              child: Text(row.label, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white60, fontSize: 13)),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                row.value,
                textAlign: TextAlign.end,
                textDirection: row.ltr ? TextDirection.ltr : null,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(color: Colors.white, fontSize: 15, fontWeight: FontWeight.w700),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Choose one of a few words (the language): equal segments in one rounded bar, the chosen one filled. Every word is one line that
/// shrinks to fit its segment, never wraps ("English" must not become "Englis / h"), and the order is the same in every language.
class NuqatiSegmented extends StatelessWidget {
  const NuqatiSegmented({
    super.key,
    required this.labels,
    required this.selected,
    required this.onSelected,
    this.accent = const Color(0xffa8d941),
    this.onAccent = const Color(0xff0b1c30),
  });

  final List<String> labels;
  final int selected;
  final ValueChanged<int> onSelected;
  final Color accent;
  final Color onAccent;

  @override
  Widget build(BuildContext context) {
    return Directionality(
      textDirection: TextDirection.ltr,
      child: Container(
        padding: const EdgeInsets.all(4),
        decoration: BoxDecoration(color: const Color(0x990b1c30), borderRadius: BorderRadius.circular(16), border: Border.all(color: Colors.white12)),
        child: Row(
          children: [
            for (var i = 0; i < labels.length; i++) ...[
              if (i > 0) const SizedBox(width: 4),
              Expanded(child: _segment(i)),
            ],
          ],
        ),
      ),
    );
  }

  Widget _segment(int index) {
    final chosen = index == selected;
    return Semantics(
      button: true,
      selected: chosen,
      label: labels[index],
      child: ExcludeSemantics(
        child: Material(
          color: chosen ? accent : Colors.transparent,
          borderRadius: BorderRadius.circular(12),
          child: InkWell(
            key: ValueKey('nuqati-segment-$index'),
            borderRadius: BorderRadius.circular(12),
            onTap: () => onSelected(index),
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 46),
              child: Center(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      labels[index],
                      maxLines: 1,
                      style: TextStyle(color: chosen ? onAccent : Colors.white, fontSize: 16, fontWeight: chosen ? FontWeight.w800 : FontWeight.w600),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// A switch with a short title and its explanation hidden. The small "i" shows the explanation under the title; it goes away again by
/// itself after [autoHide], or when the "i" (now a cross) is pressed. Used for the notification settings, which were two long paragraphs.
class NuqatiSwitchRow extends StatefulWidget {
  const NuqatiSwitchRow({
    super.key,
    required this.icon,
    required this.title,
    required this.description,
    required this.value,
    required this.onChanged,
    required this.showLabel,
    required this.hideLabel,
    this.accent = const Color(0xffa8d941),
    this.autoHide = const Duration(seconds: 8),
  });

  final IconData icon;
  final String title;
  final String description;
  final bool value;
  final ValueChanged<bool> onChanged;

  /// What a screen reader and the tooltip say for the "i" and for the cross.
  final String showLabel;
  final String hideLabel;
  final Color accent;
  final Duration autoHide;

  @override
  State<NuqatiSwitchRow> createState() => _NuqatiSwitchRowState();
}

class _NuqatiSwitchRowState extends State<NuqatiSwitchRow> {
  bool _open = false;
  Timer? _timer;

  void _toggle() {
    _timer?.cancel();
    setState(() => _open = !_open);
    if (_open) {
      _timer = Timer(widget.autoHide, () {
        if (mounted) setState(() => _open = false);
      });
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    final chip = screen.fit(38);
    return Padding(
      padding: EdgeInsets.symmetric(vertical: screen.fit(10)),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Container(
                width: chip,
                height: chip,
                decoration: BoxDecoration(shape: BoxShape.circle, color: widget.accent.withOpacity(0.14)),
                child: Icon(widget.icon, size: chip * 0.52, color: widget.accent),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(widget.title, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w700)),
              ),
              IconButton(
                key: const ValueKey('nuqati-switch-info'),
                onPressed: _toggle,
                tooltip: _open ? widget.hideLabel : widget.showLabel,
                padding: EdgeInsets.zero,
                visualDensity: VisualDensity.compact,
                constraints: const BoxConstraints(minWidth: 40, minHeight: 40),
                icon: Icon(_open ? Icons.close : Icons.info_outline, size: 20, color: _open ? widget.accent : Colors.white60),
              ),
              Switch.adaptive(value: widget.value, onChanged: widget.onChanged, activeColor: widget.accent),
            ],
          ),
          AnimatedSize(
            duration: const Duration(milliseconds: 200),
            curve: Curves.easeOut,
            alignment: Alignment.topCenter,
            child: _open
                ? Padding(
                    key: const ValueKey('nuqati-switch-description'),
                    padding: EdgeInsetsDirectional.only(start: chip + 12, top: 6, end: 4),
                    child: Text(widget.description, style: const TextStyle(color: Colors.white70, fontSize: 12.5, height: 1.35)),
                  )
                : const SizedBox(width: double.infinity),
          ),
        ],
      ),
    );
  }
}

/// A row that does something when pressed (check the permissions, change the password): an icon in a round chip, the title, and an arrow
/// (or [trailing]). Grouped one under another inside a card with thin lines between them.
class NuqatiActionTile extends StatelessWidget {
  const NuqatiActionTile({
    super.key,
    required this.icon,
    required this.title,
    required this.onTap,
    this.trailing,
    this.accent = const Color(0xffa8d941),
  });

  final IconData icon;
  final String title;
  final VoidCallback? onTap;
  final Widget? trailing;
  final Color accent;

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    final chip = screen.fit(38);
    final rtl = Directionality.of(context) == TextDirection.rtl;
    return Semantics(
      button: true,
      label: title,
      child: ExcludeSemantics(
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(14),
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: screen.fit(54)),
            child: Row(
              children: [
                Container(
                  width: chip,
                  height: chip,
                  decoration: BoxDecoration(shape: BoxShape.circle, color: accent.withOpacity(0.14)),
                  child: Icon(icon, size: chip * 0.52, color: accent),
                ),
                const SizedBox(width: 12),
                Expanded(child: Text(title, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w700))),
                const SizedBox(width: 8),
                trailing ?? Icon(rtl ? Icons.chevron_left : Icons.chevron_right, color: Colors.white54),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// How serious something is: the colour of a banner, a bar or a chip. The same four colours on every screen, so a driver learns them once:
/// green = fine, amber = soon, red = now, blue = for your information.
enum NuqatiLevel { ok, soon, overdue, info }

Color nuqatiLevelColor(NuqatiLevel level) {
  switch (level) {
    case NuqatiLevel.ok:
      return const Color(0xffc3ec61);
    case NuqatiLevel.soon:
      return const Color(0xffffb454);
    case NuqatiLevel.overdue:
      return const Color(0xffff6b6b);
    case NuqatiLevel.info:
      return const Color(0xff7cc4ff);
  }
}

IconData nuqatiLevelIcon(NuqatiLevel level) {
  switch (level) {
    case NuqatiLevel.ok:
      return Icons.check_circle_rounded;
    case NuqatiLevel.soon:
      return Icons.schedule_rounded;
    case NuqatiLevel.overdue:
      return Icons.error_rounded;
    case NuqatiLevel.info:
      return Icons.info_rounded;
  }
}

// ---- The card style of the driver's pages (December 2026) ---------------------------------------------------------------
// One surface for every card: a soft navy gradient, rounded corners, a hairline border and a faint shadow. Compact on purpose: 12 to 14
// dp inside, 10 dp between cards, so more fits on a phone without anything getting small to touch.

const Color nuqatiCardTop = Color(0xff1f3c53);
const Color nuqatiCardBottom = Color(0xff162d40);
const Color nuqatiLime = Color(0xffc3ec61);
const Color nuqatiInk = Color(0xff0b1c30);

BoxDecoration nuqatiCardDecoration({Color? accent, double radius = 18}) => BoxDecoration(
      gradient: const LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [nuqatiCardTop, nuqatiCardBottom]),
      borderRadius: BorderRadius.circular(radius),
      border: Border.all(color: accent == null ? Colors.white.withOpacity(0.08) : accent.withOpacity(0.55), width: accent == null ? 1 : 1.3),
      boxShadow: const [BoxShadow(color: Color(0x33000000), blurRadius: 14, offset: Offset(0, 6))],
    );

/// A card of the driver's pages. [accent] tints its border (a record that needs something, an award's metal).
class NuqatiCard extends StatelessWidget {
  const NuqatiCard({super.key, required this.child, this.accent, this.padding, this.margin = const EdgeInsets.only(bottom: 10)});

  final Widget child;
  final Color? accent;
  final EdgeInsetsGeometry? padding;
  final EdgeInsetsGeometry margin;

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    return Container(
      margin: margin,
      padding: padding ?? EdgeInsets.all(screen.fit(13)),
      decoration: nuqatiCardDecoration(accent: accent),
      child: child,
    );
  }
}

/// A small rounded square with an icon on a glow of its colour: the picture at the start of a row.
class NuqatiIconBadge extends StatelessWidget {
  const NuqatiIconBadge({super.key, required this.icon, required this.color, this.size = 36, this.circle = false});

  final IconData icon;
  final Color color;
  final double size;
  final bool circle;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: circle ? BoxShape.circle : BoxShape.rectangle,
        borderRadius: circle ? null : BorderRadius.circular(size * 0.32),
        gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [color.withOpacity(0.30), color.withOpacity(0.08)]),
        border: Border.all(color: color.withOpacity(0.35)),
      ),
      child: Icon(icon, size: size * 0.52, color: color),
    );
  }
}

/// The small title above a group of cards: an icon and a word in lime, and an optional count or word on the far side.
class NuqatiSectionTitle extends StatelessWidget {
  const NuqatiSectionTitle({super.key, required this.text, this.icon, this.trailing});

  final String text;
  final IconData? icon;
  final String? trailing;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 4, bottom: 8),
      child: Row(
        children: [
          if (icon != null) ...[Icon(icon, size: 17, color: nuqatiLime), const SizedBox(width: 6)],
          Expanded(child: Text(text, style: const TextStyle(color: nuqatiLime, fontSize: 14.5, fontWeight: FontWeight.w800, letterSpacing: 0.2))),
          if (trailing != null) ...[
            const SizedBox(width: 8),
            Directionality(textDirection: TextDirection.ltr, child: Text(trailing!, style: const TextStyle(color: Colors.white54, fontSize: 12.5, fontWeight: FontWeight.w700))),
          ],
        ],
      ),
    );
  }
}

/// How far a long form is: one short bar per step, lime when the step is done, with the count beside it ("3 / 5").
class NuqatiStepStrip extends StatelessWidget {
  const NuqatiStepStrip({super.key, required this.done, this.label});

  /// One entry per step, in order.
  final List<bool> done;
  final String? label;

  @override
  Widget build(BuildContext context) {
    final count = done.where((d) => d).length;
    return Row(
      children: [
        Expanded(
          child: Row(
            children: [
              for (var i = 0; i < done.length; i++) ...[
                if (i > 0) const SizedBox(width: 5),
                Expanded(
                  child: AnimatedContainer(
                    duration: const Duration(milliseconds: 250),
                    height: 6,
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(4),
                      color: done[i] ? nuqatiLime : Colors.white.withOpacity(0.12),
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(width: 10),
        Directionality(
          textDirection: TextDirection.ltr,
          child: Text(label ?? '$count / ${done.length}', style: TextStyle(color: count == done.length ? nuqatiLime : Colors.white70, fontSize: 12.5, fontWeight: FontWeight.w800)),
        ),
      ],
    );
  }
}

/// The vehicle's make as an emblem of our own: the first letter of the make ("Toyota Camry" -> "T") inside two plain rings.
/// It is not the maker's badge. Those badges are the makers' trademarks, so they are not drawn in this app; the letter is enough to
/// tell one make from another at a glance. With no make known it shows a small car.
class NuqatiMakeEmblem extends StatelessWidget {
  const NuqatiMakeEmblem({super.key, required this.model, this.size = 68, this.color = Colors.white});
  final String model;
  final double size;
  final Color color;

  /// The letter shown for a make and model as typed in the dashboard: the first character of the first word, in capitals.
  static String initial(String model) {
    final text = model.trim();
    if (text.isEmpty) return '';
    return text.characters.first.toUpperCase();
  }

  @override
  Widget build(BuildContext context) {
    final letter = initial(model);
    return SizedBox(
      width: size,
      height: size,
      child: DecoratedBox(
        decoration: BoxDecoration(shape: BoxShape.circle, border: Border.all(color: color, width: size * 0.045)),
        child: Padding(
          padding: EdgeInsets.all(size * 0.09),
          child: DecoratedBox(
            decoration: BoxDecoration(shape: BoxShape.circle, border: Border.all(color: color.withOpacity(0.55), width: size * 0.02)),
            child: Center(
              child: letter.isEmpty
                  ? Icon(Icons.directions_car_filled_rounded, color: color, size: size * 0.42)
                  : Text(letter,
                      textScaler: TextScaler.noScaling,
                      style: TextStyle(color: color, fontSize: size * 0.44, fontWeight: FontWeight.w900, height: 1.0)),
            ),
          ),
        ),
      ),
    );
  }
}

/// A side view of a car, drawn (no picture file): a soft gradient body, dark windows and two wheels. Used as a quiet picture behind
/// the vehicle card.
class NuqatiCarPainter extends CustomPainter {
  const NuqatiCarPainter(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    const w = 200.0, h = 80.0;
    final scale = math.min(size.width / w, size.height / h);
    canvas.translate((size.width - w * scale) / 2, (size.height - h * scale) / 2);
    canvas.scale(scale);
    final body = Path()
      ..moveTo(10, 58)
      ..lineTo(10, 47)
      ..quadraticBezierTo(12, 38, 26, 36)
      ..lineTo(60, 32)
      ..quadraticBezierTo(74, 15, 98, 14)
      ..lineTo(132, 14)
      ..quadraticBezierTo(150, 15, 165, 32)
      ..lineTo(183, 36)
      ..quadraticBezierTo(194, 39, 194, 50)
      ..lineTo(194, 58)
      ..close();
    canvas.drawPath(
      body,
      Paint()
        ..shader = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [color.withOpacity(0.55), color.withOpacity(0.12)])
            .createShader(const Rect.fromLTWH(0, 10, w, 50)),
    );
    canvas.drawPath(body, Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6
      ..color = color.withOpacity(0.7));
    final glass = Paint()..color = nuqatiInk.withOpacity(0.55);
    canvas.drawPath(
        Path()
          ..moveTo(80, 32)
          ..quadraticBezierTo(88, 20, 101, 19)
          ..lineTo(118, 19)
          ..lineTo(118, 32)
          ..close(),
        glass);
    canvas.drawPath(
        Path()
          ..moveTo(124, 19)
          ..lineTo(134, 19)
          ..quadraticBezierTo(147, 21, 155, 32)
          ..lineTo(124, 32)
          ..close(),
        glass);
    canvas.drawRRect(RRect.fromRectAndRadius(const Rect.fromLTWH(183, 41, 9, 5), const Radius.circular(2)), Paint()..color = const Color(0xffffe08a).withOpacity(0.8));
    for (final x in const [52.0, 156.0]) {
      canvas.drawCircle(Offset(x, 58), 14, Paint()..color = nuqatiInk);
      canvas.drawCircle(Offset(x, 58), 14, Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 3
        ..color = color.withOpacity(0.75));
      canvas.drawCircle(Offset(x, 58), 5, Paint()..color = color.withOpacity(0.8));
    }
  }

  @override
  bool shouldRepaint(NuqatiCarPainter old) => old.color != color;
}

/// A small rounded word: a status ("OK", "Needs invoice"). Its text wraps rather than overflowing.
class NuqatiChip extends StatelessWidget {
  const NuqatiChip({super.key, required this.text, required this.color, this.icon});

  final String text;
  final Color color;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: color.withOpacity(0.14), border: Border.all(color: color.withOpacity(0.40)), borderRadius: BorderRadius.circular(20)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[Icon(icon, size: 13, color: color), const SizedBox(width: 4)],
          Flexible(child: Text(text, style: TextStyle(color: color, fontSize: 11.5, fontWeight: FontWeight.w800))),
        ],
      ),
    );
  }
}

/// One answer at the top of a screen, in one glance: an icon, a short title in the colour of the level, and one line under it
/// ("All services are up to date", "Engine oil is overdue"). Grows with its text; nothing in it has a fixed height.
class NuqatiStatusBanner extends StatelessWidget {
  const NuqatiStatusBanner({super.key, required this.level, required this.title, this.subtitle, this.icon});

  final NuqatiLevel level;
  final String title;
  final String? subtitle;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final color = nuqatiLevelColor(level);
    final screen = NuqatiScreen.of(context);
    final badge = screen.fit(36);
    return Semantics(
      container: true,
      child: Container(
        width: double.infinity,
        padding: EdgeInsets.all(screen.fit(12)),
        decoration: BoxDecoration(
          gradient: LinearGradient(begin: AlignmentDirectional.centerStart, end: AlignmentDirectional.centerEnd, colors: [color.withOpacity(0.20), color.withOpacity(0.05)]),
          border: Border.all(color: color.withOpacity(0.45)),
          borderRadius: BorderRadius.circular(16),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: badge,
              height: badge,
              decoration: BoxDecoration(shape: BoxShape.circle, color: color.withOpacity(0.18)),
              child: Icon(icon ?? nuqatiLevelIcon(level), color: color, size: badge * 0.58),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: TextStyle(color: color, fontSize: 15.5, fontWeight: FontWeight.w800, height: 1.25)),
                  if (subtitle != null && subtitle!.isNotEmpty) ...[
                    const SizedBox(height: 2),
                    Text(subtitle!, style: const TextStyle(color: Colors.white70, fontSize: 12.5, height: 1.3)),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// The vehicle the driver holds, as a card: a small caption, the plate drawn as a white number plate (always left-to-right, in every
/// language), the model, and the odometer, over a drawn car. [badge] is a status word at the top (for the handover: "Waiting for approval").
class NuqatiVehicleCard extends StatelessWidget {
  const NuqatiVehicleCard({
    super.key,
    required this.caption,
    required this.plate,
    this.model = '',
    this.odometerLabel,
    this.odometer,
    this.badge,
    this.badgeLevel = NuqatiLevel.info,
    this.footer,
  });

  final String caption;
  final String plate;
  final String model;
  final String? odometerLabel;
  final String? odometer;
  final String? badge;
  final NuqatiLevel badgeLevel;
  final Widget? footer;

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    return Container(
      width: double.infinity,
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        gradient: const LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xff24496a), Color(0xff142a3c)]),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: Colors.white.withOpacity(0.10)),
        boxShadow: const [BoxShadow(color: Color(0x40000000), blurRadius: 18, offset: Offset(0, 8))],
      ),
      child: Stack(
        children: [
          // A lime glow in the top corner and the make's emblem at the bottom: pictures only, behind the words.
          PositionedDirectional(
            top: -40,
            end: -30,
            child: IgnorePointer(
              child: Container(
                width: 140,
                height: 140,
                decoration: BoxDecoration(shape: BoxShape.circle, gradient: RadialGradient(colors: [nuqatiLime.withOpacity(0.18), nuqatiLime.withOpacity(0)])),
              ),
            ),
          ),
          PositionedDirectional(
            end: 6,
            bottom: 6,
            child: IgnorePointer(child: Opacity(opacity: 0.32, child: NuqatiMakeEmblem(model: model, size: screen.tight ? 58 : 68))),
          ),
          Padding(
            padding: EdgeInsets.all(screen.fit(14)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Row(mainAxisSize: MainAxisSize.min, children: [
                      const Icon(Icons.directions_car_filled_rounded, size: 16, color: nuqatiLime),
                      const SizedBox(width: 6),
                      Flexible(child: Text(caption, style: const TextStyle(color: nuqatiLime, fontSize: 12.5, fontWeight: FontWeight.w800, letterSpacing: 0.3))),
                    ]),
                    if (badge != null && badge!.isNotEmpty) NuqatiChip(text: badge!, color: nuqatiLevelColor(badgeLevel)),
                  ],
                ),
                SizedBox(height: screen.fit(10)),
                // The plate: a white number plate with a blue band, as on the road. Forced left-to-right in every language.
                Directionality(
                  textDirection: TextDirection.ltr,
                  child: Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: Container(
                      clipBehavior: Clip.antiAlias,
                      decoration: BoxDecoration(
                        color: const Color(0xfff7f9fb),
                        borderRadius: BorderRadius.circular(9),
                        border: Border.all(color: nuqatiInk, width: 1.6),
                        boxShadow: const [BoxShadow(color: Color(0x55000000), blurRadius: 8, offset: Offset(0, 3))],
                      ),
                      child: IntrinsicHeight(
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Container(width: 10, color: const Color(0xff1f6fd1)),
                            Flexible(
                              child: Padding(
                                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                                child: FittedBox(
                                  fit: BoxFit.scaleDown,
                                  child: Text(plate, maxLines: 1, style: const TextStyle(color: nuqatiInk, fontSize: 22, fontWeight: FontWeight.w900, letterSpacing: 2)),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
                if (model.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  Directionality(textDirection: TextDirection.ltr, child: Align(alignment: AlignmentDirectional.centerStart, child: Text(model, style: const TextStyle(color: Colors.white70, fontSize: 13.5, fontWeight: FontWeight.w600)))),
                ],
                if (odometer != null) ...[
                  SizedBox(height: screen.fit(10)),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                    decoration: BoxDecoration(color: Colors.black.withOpacity(0.22), borderRadius: BorderRadius.circular(12), border: Border.all(color: Colors.white.withOpacity(0.08))),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Icon(Icons.speed_rounded, color: nuqatiLime, size: 17),
                        const SizedBox(width: 6),
                        Flexible(
                          child: Text.rich(
                            TextSpan(children: [
                              TextSpan(text: '${odometerLabel ?? ''}  ', style: const TextStyle(color: Colors.white60, fontWeight: FontWeight.w600)),
                              TextSpan(text: odometer, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800)),
                            ]),
                            style: const TextStyle(fontSize: 14),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                if (footer != null) ...[SizedBox(height: screen.fit(10)), footer!],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// One service reminder as a row: the service, its status word, a bar of how much of the interval is used, and the one number that
/// matters: what is left ("8,027 km left", "Overdue by 4,000 km"). The line under it says where it falls due.
class NuqatiReminderRow extends StatelessWidget {
  const NuqatiReminderRow({
    super.key,
    required this.icon,
    required this.name,
    required this.status,
    required this.level,
    required this.remaining,
    this.detail,
    this.progress,
  });

  final IconData icon;
  final String name;
  final String status;
  final NuqatiLevel level;
  final String remaining;
  final String? detail;

  /// 0 to 1: how much of the interval has been driven. Null = no bar.
  final double? progress;

  @override
  Widget build(BuildContext context) {
    final color = nuqatiLevelColor(level);
    final screen = NuqatiScreen.of(context);
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        NuqatiIconBadge(icon: icon, color: color, size: screen.fit(36)),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            // stretch: the last line spreads "what is left" and "due at" to both ends.
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Wrap(
                spacing: 8,
                runSpacing: 4,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(name, style: const TextStyle(color: Colors.white, fontSize: 14.5, fontWeight: FontWeight.w800)),
                  NuqatiChip(text: status, color: color),
                ],
              ),
              if (progress != null) ...[
                const SizedBox(height: 7),
                ClipRRect(
                  borderRadius: BorderRadius.circular(6),
                  child: LinearProgressIndicator(value: progress!.clamp(0.0, 1.0).toDouble(), minHeight: 6, backgroundColor: Colors.white.withOpacity(0.10), valueColor: AlwaysStoppedAnimation<Color>(color)),
                ),
              ],
              const SizedBox(height: 5),
              Wrap(
                alignment: WrapAlignment.spaceBetween,
                spacing: 8,
                runSpacing: 2,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(remaining, style: TextStyle(color: level == NuqatiLevel.ok ? Colors.white : color, fontSize: 13.5, fontWeight: FontWeight.w800)),
                  if (detail != null && detail!.isNotEmpty) Text(detail!, style: const TextStyle(color: Colors.white54, fontSize: 12)),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }
}

/// A numbered step of a long form: a round number (a tick when the step is done), the title, and a short count on the far side ("5 / 8").
class NuqatiStepHeader extends StatelessWidget {
  const NuqatiStepHeader({super.key, required this.number, required this.title, this.done = false, this.trailing});

  final int number;
  final String title;
  final bool done;
  final String? trailing;

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    final size = screen.fit(28);
    return Row(
      children: [
        Container(
          width: size,
          height: size,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            gradient: done ? const LinearGradient(colors: [Color(0xffd8f78a), nuqatiLime]) : null,
            color: done ? null : nuqatiLime.withOpacity(0.10),
            border: Border.all(color: nuqatiLime, width: 1.6),
            boxShadow: done ? [BoxShadow(color: nuqatiLime.withOpacity(0.35), blurRadius: 10)] : null,
          ),
          child: done ? Icon(Icons.check_rounded, size: size * 0.66, color: nuqatiInk) : Text('$number', style: const TextStyle(color: nuqatiLime, fontSize: 13.5, fontWeight: FontWeight.w900)),
        ),
        const SizedBox(width: 10),
        Expanded(child: Text(title, style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w800))),
        if (trailing != null) ...[
          const SizedBox(width: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
            decoration: BoxDecoration(color: (done ? nuqatiLime : Colors.white).withOpacity(0.12), borderRadius: BorderRadius.circular(20)),
            // "5 / 8" reads the same in every language: forced left-to-right so it never turns into "8 / 5" in Arabic or Urdu.
            child: Directionality(textDirection: TextDirection.ltr, child: Text(trailing!, style: TextStyle(color: done ? nuqatiLime : Colors.white70, fontSize: 12.5, fontWeight: FontWeight.w800))),
          ),
        ],
      ],
    );
  }
}

/// A photo to take: before it is taken a camera and the name of the picture; after it, the picture itself with a tick and the name over
/// it. Tapping either one opens the camera (again). Its height follows the font size so a two-line name fits.
class NuqatiPhotoTile extends StatelessWidget {
  const NuqatiPhotoTile({super.key, required this.label, required this.onTap, this.bytes, this.highlight = false});

  final String label;
  final Uint8List? bytes;
  final VoidCallback? onTap;

  /// A tile the driver must still fill, drawn with an amber frame (a damage or engine photo that is missing).
  final bool highlight;

  @override
  Widget build(BuildContext context) {
    final scale = (MediaQuery.textScalerOf(context).scale(10) / 10).clamp(1.0, nuqatiMaxTextScale).toDouble();
    final height = 94 * scale;
    final done = bytes != null;
    final frame = done ? nuqatiLime : (highlight ? nuqatiLevelColor(NuqatiLevel.soon) : Colors.white.withOpacity(0.16));
    final accent = highlight ? nuqatiLevelColor(NuqatiLevel.soon) : nuqatiLime;
    return Semantics(
      button: true,
      label: done ? '$label ✓' : label,
      onTap: onTap,
      child: ExcludeSemantics(
        child: Material(
          color: Colors.transparent,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14), side: BorderSide(color: frame, width: done || highlight ? 1.8 : 1.2)),
          clipBehavior: Clip.antiAlias,
          child: Ink(
            decoration: const BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0xff1d3a51), Color(0xff112436)])),
            child: InkWell(
              onTap: onTap,
              child: SizedBox(
                height: height,
                child: done
                    ? Stack(
                        fit: StackFit.expand,
                        children: [
                          Image.memory(bytes!, fit: BoxFit.cover, gaplessPlayback: true, errorBuilder: (c, e, s) => const Center(child: Icon(Icons.image_not_supported_outlined, color: Colors.white38))),
                          Align(
                            alignment: Alignment.bottomCenter,
                            child: Container(
                              width: double.infinity,
                              padding: const EdgeInsets.fromLTRB(8, 16, 8, 5),
                              decoration: const BoxDecoration(gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Colors.transparent, Color(0xdd000000)])),
                              child: Text(label, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w800)),
                            ),
                          ),
                          PositionedDirectional(
                            top: 5,
                            end: 5,
                            child: Container(
                              padding: const EdgeInsets.all(2),
                              decoration: BoxDecoration(shape: BoxShape.circle, color: nuqatiLime, boxShadow: const [BoxShadow(color: Color(0x66000000), blurRadius: 4)]),
                              child: const Icon(Icons.check_rounded, size: 14, color: nuqatiInk),
                            ),
                          ),
                        ],
                      )
                    : Padding(
                        padding: const EdgeInsets.all(6),
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Container(
                              width: 36,
                              height: 36,
                              decoration: BoxDecoration(shape: BoxShape.circle, color: accent.withOpacity(0.14), border: Border.all(color: accent.withOpacity(0.4))),
                              child: Icon(Icons.photo_camera_outlined, size: 19, color: accent),
                            ),
                            const SizedBox(height: 6),
                            Text(label, maxLines: 2, overflow: TextOverflow.ellipsis, textAlign: TextAlign.center, style: const TextStyle(color: Colors.white, fontSize: 12.5, fontWeight: FontWeight.w700)),
                          ],
                        ),
                      ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Photo tiles in rows of equal width: two on a phone, four on a wide screen. The last row is filled with space so a lone tile keeps its size.
class NuqatiPhotoGrid extends StatelessWidget {
  const NuqatiPhotoGrid({super.key, required this.children, this.spacing = 10});

  final List<Widget> children;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, box) {
        final columns = box.maxWidth >= 560 ? 4 : 2;
        final rows = <Widget>[];
        for (var i = 0; i < children.length; i += columns) {
          if (rows.isNotEmpty) rows.add(SizedBox(height: spacing));
          rows.add(Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              for (var j = 0; j < columns; j++) ...[
                if (j > 0) SizedBox(width: spacing),
                Expanded(child: i + j < children.length ? children[i + j] : const SizedBox.shrink()),
              ],
            ],
          ));
        }
        return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: rows);
      },
    );
  }
}

/// A word the driver taps to mark it (a missing item): outlined when off, amber with a tick when on. Wraps its words; at least 44 dp tall.
class NuqatiToggleChip extends StatelessWidget {
  const NuqatiToggleChip({super.key, required this.label, required this.selected, required this.onTap, this.selectedColor = const Color(0xffffb454)});

  final String label;
  final bool selected;
  final VoidCallback? onTap;
  final Color selectedColor;

  @override
  Widget build(BuildContext context) {
    final color = selected ? selectedColor : Colors.white60;
    return Semantics(
      button: true,
      selected: selected,
      label: label,
      onTap: onTap,
      child: ExcludeSemantics(
        child: Material(
          color: selected ? selectedColor.withOpacity(0.16) : Colors.white.withOpacity(0.04),
          shape: StadiumBorder(side: BorderSide(color: selected ? selectedColor : Colors.white.withOpacity(0.16), width: 1.2)),
          child: InkWell(
            customBorder: const StadiumBorder(),
            onTap: onTap,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 44),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(selected ? Icons.check_circle_rounded : Icons.add_circle_outline_rounded, size: 18, color: color),
                    const SizedBox(width: 6),
                    Flexible(child: Text(label, style: TextStyle(color: selected ? Colors.white : Colors.white70, fontSize: 13.5, fontWeight: FontWeight.w700))),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The bar that stays at the bottom of a long form: what is left to do, and the button. Keeps clear of the home indicator.
class NuqatiBottomBar extends StatelessWidget {
  const NuqatiBottomBar({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: const LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Color(0xff132a3d), Color(0xff0d1d2c)]),
        borderRadius: const BorderRadius.vertical(top: Radius.circular(20)),
        border: Border(top: BorderSide(color: Colors.white.withOpacity(0.10))),
        boxShadow: const [BoxShadow(color: Color(0x55000000), blurRadius: 16, offset: Offset(0, -4))],
      ),
      child: SafeArea(
        top: false,
        child: Padding(padding: const EdgeInsets.fromLTRB(16, 10, 16, 8), child: child),
      ),
    );
  }
}
// ---- Passenger mode (December 2026) --------------------------------------------------------------------------------------------
// A driver who rides in someone else's car presses "Passenger": that trip is uploaded like any trip but marked as a passenger trip
// (no score, no odometer; a manager sees it on its own page and can change it). For a trip it is one-way: see nuqatiPassengerLocked.
// The button can be pressed before the trip starts (it then holds for the next trip only), during the trip, and up to 30 seconds
// after it ended. The rule is here, with no database, so it is tested on its own (test/driving_board_test.dart).

/// How long after a trip ended the button still changes that trip.
const Duration nuqatiPassengerAfterEnd = Duration(seconds: 30);

/// How long a press made before any trip waits for that trip to start. After this it is forgotten: a driver who pressed
/// "Passenger" and then did not travel does not find tomorrow's own trip unscored.
const Duration nuqatiPassengerArmedFor = Duration(hours: 2);

/// One press of the button made while no trip was running: [on] = "Passenger", otherwise "Driver".
class NuqatiPassengerPress {
  const NuqatiPassengerPress(this.at, this.on);
  final DateTime at;
  final bool on;
}

/// Is this trip a passenger trip?
///
/// [explicit] is what the driver chose for this very trip (pressed during it, or just after it ended): it always wins.
/// Otherwise the last press that could concern the trip decides: one made during the trip or within 30 seconds of its end
/// applies; one made before the trip applies only when it is recent ([nuqatiPassengerArmedFor]) and no other trip began or
/// ended between the press and this trip ([otherTripTimes]): a press holds for one trip.
bool nuqatiPassengerResolve({
  required DateTime startedAt,
  DateTime? endedAt,
  bool? explicit,
  List<NuqatiPassengerPress> presses = const [],
  List<DateTime> otherTripTimes = const [],
}) {
  if (explicit != null) return explicit;
  final DateTime? limit = endedAt?.add(nuqatiPassengerAfterEnd);
  NuqatiPassengerPress? last;
  for (final press in presses) {
    if (limit != null && press.at.isAfter(limit)) continue;
    if (last == null || press.at.isAfter(last.at)) last = press;
  }
  if (last == null || !last.on) return false;
  if (!last.at.isBefore(startedAt)) return true;
  if (startedAt.difference(last.at) > nuqatiPassengerArmedFor) return false;
  for (final time in otherTripTimes) {
    if (time.isAfter(last.at) && time.isBefore(startedAt)) return false;
  }
  return true;
}

/// What the button shows: whether the driver is in passenger mode, and which trip a press would change.
class NuqatiPassengerView {
  const NuqatiPassengerView({required this.passenger, required this.scope});
  final bool passenger;

  /// 'trip' = the trip running now, 'ended' = the trip that just ended, 'next' = the next trip.
  final String scope;
}

/// Passenger mode is one-way for a trip (December 2026): once it is on for the trip that is running, or for the one that just
/// ended, the button cannot turn it off; it goes back to off by itself for the next trip. A press made while waiting, before any
/// trip, can still be taken back: there is no trip yet to protect.
bool nuqatiPassengerLocked(NuqatiPassengerView view) => view.passenger && view.scope != 'next';

/// The Passenger button. Light orange "Passenger Mode OFF" while driving; pressed, it turns strong orange and says "Passenger Mode ON".
class NuqatiPassengerButton extends StatelessWidget {
  const NuqatiPassengerButton({super.key, required this.view, required this.language, required this.onPressed, this.busy = false});
  final NuqatiPassengerView view;
  final String language;
  final VoidCallback? onPressed;
  final bool busy;

  static const Color orange = Color(0xffea580c);
  static const Color lightOrange = Color(0xfffed7aa);
  static const Color darkInk = Color(0xff7c2d12);

  String _t(String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);

  @override
  Widget build(BuildContext context) {
    final bool on = view.passenger;
    final String title = on ? _t('Passenger Mode ON', 'وضع الراكب: مفعّل', 'مسافر موڈ آن') : _t('Passenger Mode OFF', 'وضع الراكب: متوقف', 'مسافر موڈ آف');
    final String note = on
        ? (view.scope == 'next'
            ? _t('Passenger for the next trip. Tap to drive.', 'راكب في الرحلة القادمة. اضغط للقيادة.', 'اگلے سفر میں مسافر۔ ڈرائیونگ کے لیے دبائیں۔')
            : _t('Passenger trip: not counted. It stays on until the trip is done.', 'رحلة راكب: لا تُحتسب. يبقى مفعّلاً حتى تنتهي الرحلة.', 'مسافر کا سفر: شمار نہیں ہوگا۔ سفر ختم ہونے تک آن رہے گا۔'))
        : (view.scope == 'next'
            ? _t('Not driving the next trip? Tap here.', 'لن تقود الرحلة القادمة؟ اضغط هنا.', 'اگلا سفر آپ نہیں چلا رہے؟ یہاں دبائیں۔')
            : _t('Not driving this trip? Tap here.', 'لست سائق هذه الرحلة؟ اضغط هنا.', 'یہ سفر آپ نہیں چلا رہے؟ یہاں دبائیں۔'));
    // One button, one word: strong orange with white words while passenger is on, light orange with dark words while it is off.
    final Color color = on ? orange : lightOrange;
    final Color ink = on ? Colors.white : darkInk;
    // The same shape and size as the app's other full-width buttons ("Request workshop help"): 50 high, corners of 12, one bold
    // line in the middle. The note is kept for screen readers.
    return Semantics(
      button: true,
      label: '$title. $note',
      excludeSemantics: true,
      child: ConstrainedBox(
        constraints: const BoxConstraints(minWidth: double.infinity, minHeight: 50),
        child: ElevatedButton(
          onPressed: busy ? null : onPressed,
          style: ElevatedButton.styleFrom(
            backgroundColor: color,
            foregroundColor: ink,
            disabledBackgroundColor: color,
            disabledForegroundColor: ink,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          ),
          child: FittedBox(fit: BoxFit.scaleDown, child: Text(title, maxLines: 1, style: TextStyle(color: ink, fontWeight: FontWeight.bold))),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------------------------------------------------------------
// Passenger accounts (December 2026): the home of someone who rides the company's buses and never drives. The server tells the app
// what the account is (`kind` in /api/v1/mobile/me); these are the pieces of that home. The rules are the server's
// (backend/app/rider_rules.py); what is repeated here is only what the phone must decide before it asks.

/// The bus code inside what was scanned or typed: 'NUQATI-BUS:AB2C3D', 'ab2c3d' and ' AB2 C3D ' all give 'AB2C3D'; '' when it is
/// not a code. Six characters, no 0, O, 1 or I (the same rule as the server's rider_rules.clean_code).
String nuqatiBusCodeFrom(String scanned) {
  const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  const prefix = 'NUQATI-BUS:';
  var value = scanned.trim().toUpperCase();
  if (value.startsWith(prefix)) value = value.substring(prefix.length);
  value = value.replaceAll(' ', '').replaceAll('-', '');
  if (value.length != 6) return '';
  for (var i = 0; i < value.length; i++) {
    if (!alphabet.contains(value[i])) return '';
  }
  return value;
}

/// What GET /api/v1/mobile/passenger/home says, read without trusting any field to be there.
class NuqatiRiderHome {
  const NuqatiRiderHome({
    this.onBoard = false,
    this.checkedInAt,
    this.checkedOutAt,
    this.canConfirmArrival = false,
    this.arrivedSafe = false,
    this.plate = '',
    this.model = '',
    this.door = '',
    this.driverName = '',
    this.driverPhone = '',
    this.busLatitude,
    this.busLongitude,
    this.busSeenAt,
    this.officePhone = '',
  });

  final bool onBoard;
  final DateTime? checkedInAt;
  final DateTime? checkedOutAt;
  final bool canConfirmArrival;
  final bool arrivedSafe;
  final String plate;
  final String model;
  final String door;
  final String driverName;
  final String driverPhone;
  final double? busLatitude;
  final double? busLongitude;
  final DateTime? busSeenAt;
  final String officePhone;

  bool get hasBus => plate.isNotEmpty;
  bool get busHasPlace => busLatitude != null && busLongitude != null;

  static DateTime? _time(Object? value) => value is String ? DateTime.tryParse(value)?.toLocal() : null;
  static String _text(Object? value) => value == null ? '' : value.toString().trim();

  factory NuqatiRiderHome.fromJson(Map<String, dynamic> data) {
    final bus = data['bus'] is Map ? Map<String, dynamic>.from(data['bus'] as Map) : const <String, dynamic>{};
    final place = bus['position'] is Map ? Map<String, dynamic>.from(bus['position'] as Map) : const <String, dynamic>{};
    return NuqatiRiderHome(
      onBoard: data['on_board'] == true,
      checkedInAt: _time(data['checked_in_at']),
      checkedOutAt: _time(data['checked_out_at']),
      canConfirmArrival: data['can_confirm_arrival'] == true,
      arrivedSafe: data['arrived_safe_at'] != null,
      plate: _text(bus['plate_number']),
      model: _text(bus['make_model']),
      door: _text(bus['door_number']),
      driverName: _text(bus['driver_name']),
      driverPhone: _text(bus['driver_phone']),
      busLatitude: (place['latitude'] as num?)?.toDouble(),
      busLongitude: (place['longitude'] as num?)?.toDouble(),
      busSeenAt: _time(place['recorded_at']),
      officePhone: _text(data['office_phone']),
    );
  }
}

/// 07:05, in the phone's own time.
String nuqatiClock(DateTime time) => '${time.hour.toString().padLeft(2, '0')}:${time.minute.toString().padLeft(2, '0')}';

enum NuqatiSosState { idle, sending, sent, failed }

/// The SOS circle. It must be held for three seconds: a ring fills while it is held, and letting go early cancels. A touch in a
/// pocket or a child's tap does not raise an alarm; someone who needs help can do it without looking.
class NuqatiSosButton extends StatefulWidget {
  const NuqatiSosButton({super.key, required this.language, required this.state, required this.onFire, this.diameter = 190});
  final String language;
  final NuqatiSosState state;
  final VoidCallback onFire;
  final double diameter;

  static const Duration hold = Duration(seconds: 3);
  static const Color red = Color(0xffdc2626);
  static const Color darkRed = Color(0xff991b1b);

  @override
  State<NuqatiSosButton> createState() => _NuqatiSosButtonState();
}

class _NuqatiSosButtonState extends State<NuqatiSosButton> with SingleTickerProviderStateMixin {
  late final AnimationController _hold = AnimationController(vsync: this, duration: NuqatiSosButton.hold)
    ..addStatusListener((status) {
      if (status == AnimationStatus.completed) {
        _hold.value = 0;
        widget.onFire();
      }
    });

  String _t(String en, String ar, String ur) => widget.language == 'ar' ? ar : (widget.language == 'ur' ? ur : en);

  void _down() {
    if (widget.state == NuqatiSosState.sending) return;
    _hold.forward(from: 0);
  }

  void _up() {
    if (_hold.isAnimating) _hold.reset();
  }

  @override
  void dispose() {
    _hold.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final sending = widget.state == NuqatiSosState.sending;
    final sent = widget.state == NuqatiSosState.sent;
    final hint = sending
        ? _t('Sending…', 'جارٍ الإرسال…', 'بھیجا جا رہا ہے…')
        : sent
            ? _t('Sent. Hold again to send again.', 'تم الإرسال. اضغط مطولاً للإرسال مجدداً.', 'بھیج دیا گیا۔ دوبارہ بھیجنے کے لیے دبائے رکھیں۔')
            : _t('Hold for 3 seconds', 'اضغط ٣ ثوانٍ', '3 سیکنڈ دبائے رکھیں');
    final d = widget.diameter;
    return Semantics(
      button: true,
      label: _t('SOS. Hold for three seconds to call for help.', 'استغاثة. اضغط ثلاث ثوانٍ لطلب المساعدة.', 'ایس او ایس۔ مدد کے لیے تین سیکنڈ دبائے رکھیں۔'),
      child: Listener(
        onPointerDown: (_) => _down(),
        onPointerUp: (_) => _up(),
        onPointerCancel: (_) => _up(),
        child: SizedBox(
          width: d,
          height: d,
          child: AnimatedBuilder(
            animation: _hold,
            builder: (context, child) => Stack(alignment: Alignment.center, children: [
              Container(
                width: d,
                height: d,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: const RadialGradient(colors: [NuqatiSosButton.red, NuqatiSosButton.darkRed]),
                  border: Border.all(color: Colors.white.withOpacity(0.85), width: 4),
                  boxShadow: [BoxShadow(color: NuqatiSosButton.red.withOpacity(0.45), blurRadius: 26 + 14 * _hold.value, spreadRadius: 2 + 8 * _hold.value)],
                ),
              ),
              SizedBox(
                width: d - 18,
                height: d - 18,
                child: CircularProgressIndicator(
                  value: sending ? null : _hold.value,
                  strokeWidth: 7,
                  color: Colors.white,
                  backgroundColor: Colors.white.withOpacity(0.18),
                ),
              ),
              child!,
            ]),
            child: Padding(
              padding: EdgeInsets.symmetric(horizontal: d * 0.16),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Icon(sent ? Icons.check_circle_outline : Icons.sos, color: Colors.white, size: d * 0.26),
                FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text('SOS', textScaler: TextScaler.noScaling, style: TextStyle(color: Colors.white, fontSize: d * 0.17, fontWeight: FontWeight.w900, letterSpacing: 2, height: 1.05)),
                ),
                Text(hint,
                    key: const Key('sos-hint'),
                    textAlign: TextAlign.center,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    textScaler: TextScaler.noScaling,
                    style: TextStyle(color: Colors.white, fontSize: d * 0.062, fontWeight: FontWeight.w700, height: 1.2)),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

/// The boarding card: on a bus (which, since when, "Check out"), or not (scan the bus's code, or type it).
class NuqatiRiderBoardCard extends StatelessWidget {
  const NuqatiRiderBoardCard({super.key, required this.home, required this.language, required this.busy, this.onScan, this.onType, this.onCheckOut, this.onArrived});
  final NuqatiRiderHome home;
  final String language;
  final bool busy;
  final VoidCallback? onScan;
  final VoidCallback? onType;
  final VoidCallback? onCheckOut;
  final VoidCallback? onArrived;

  String _t(String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);

  Widget _button(String key, String label, IconData icon, VoidCallback? onPressed, {Color? background, Color? foreground}) => ConstrainedBox(
        constraints: const BoxConstraints(minWidth: double.infinity, minHeight: 50),
        child: ElevatedButton.icon(
          key: Key(key),
          onPressed: busy ? null : onPressed,
          icon: Icon(icon, size: 20),
          label: FittedBox(fit: BoxFit.scaleDown, child: Text(label, maxLines: 1)),
          style: ElevatedButton.styleFrom(
            backgroundColor: background ?? nuqatiLime,
            foregroundColor: foreground ?? nuqatiInk,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
            textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800),
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final on = home.onBoard;
    final since = home.checkedInAt == null ? '' : nuqatiClock(home.checkedInAt!);
    final title = on
        ? _t('On the bus', 'على متن الحافلة', 'بس میں سوار')
        : _t('Not on a bus', 'لست على متن حافلة', 'بس میں سوار نہیں');
    final note = on
        ? '${home.plate}${home.door.isEmpty ? '' : ' · ${home.door}'}${since.isEmpty ? '' : ' · ${_t('since', 'منذ', 'از')} $since'}'
        : _t('Scan the code on the sticker inside the bus to check in.', 'امسح الرمز على الملصق داخل الحافلة لتسجيل الصعود.', 'چیک اِن کے لیے بس کے اندر لگے اسٹیکر کا کوڈ اسکین کریں۔');
    return NuqatiCard(
      accent: on ? nuqatiLime : null,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Icon(on ? Icons.directions_bus_filled : Icons.directions_bus_outlined, color: on ? nuqatiLime : Colors.white70, size: 24),
          const SizedBox(width: 10),
          Expanded(child: Text(title, key: const Key('rider-status'), style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w800))),
        ]),
        const SizedBox(height: 6),
        Text(note, key: const Key('rider-note'), style: const TextStyle(color: Colors.white70, fontSize: 13, height: 1.3)),
        const SizedBox(height: 12),
        if (on)
          _button('rider-check-out', _t('Check out', 'تسجيل النزول', 'چیک آؤٹ'), Icons.logout, onCheckOut)
        else ...[
          _button('rider-scan', _t('Scan the bus code', 'مسح رمز الحافلة', 'بس کا کوڈ اسکین کریں'), Icons.qr_code_scanner, onScan),
          const SizedBox(height: 8),
          _button('rider-type', _t('Type the code', 'كتابة الرمز', 'کوڈ لکھیں'), Icons.keyboard_alt_outlined, onType, background: Colors.white.withOpacity(0.10), foreground: Colors.white),
        ],
        if (!on && home.canConfirmArrival) ...[
          const SizedBox(height: 8),
          _button('rider-arrived', _t('I arrived safely', 'وصلت بسلام', 'میں خیریت سے پہنچ گیا'), Icons.verified_user_outlined, onArrived, background: const Color(0xff16a34a), foreground: Colors.white),
        ],
        if (!on && home.arrivedSafe)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(_t('Safe arrival confirmed.', 'تم تأكيد الوصول بسلام.', 'خیریت سے پہنچنے کی تصدیق ہو گئی۔'), key: const Key('rider-arrived-done'), style: const TextStyle(color: nuqatiLime, fontSize: 13, fontWeight: FontWeight.w700)),
          ),
      ]),
    );
  }
}

/// "My bus": the bus he is on, or the last one he rode: plate, model, the driver, where it is (when the server has a fresh place),
/// and the two calls.
class NuqatiRiderBusCard extends StatelessWidget {
  const NuqatiRiderBusCard({super.key, required this.home, required this.language, this.onMap, this.onCallDriver, this.onCallOffice});
  final NuqatiRiderHome home;
  final String language;
  final VoidCallback? onMap;
  final VoidCallback? onCallDriver;
  final VoidCallback? onCallOffice;

  String _t(String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);

  Widget _line(IconData icon, String label, String value, {bool ltr = false}) => Padding(
        padding: const EdgeInsets.only(top: 6),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icon, size: 16, color: Colors.white60),
          const SizedBox(width: 8),
          Text('$label: ', style: const TextStyle(color: Colors.white60, fontSize: 13)),
          Expanded(child: Text(value, textDirection: ltr ? TextDirection.ltr : null, textAlign: TextAlign.start, style: const TextStyle(color: Colors.white, fontSize: 13, fontWeight: FontWeight.w700))),
        ]),
      );

  Widget _call(String key, String label, IconData icon, VoidCallback? onPressed) => Expanded(
        child: OutlinedButton.icon(
          key: Key(key),
          onPressed: onPressed,
          icon: Icon(icon, size: 18),
          label: FittedBox(fit: BoxFit.scaleDown, child: Text(label, maxLines: 1)),
          style: OutlinedButton.styleFrom(
            foregroundColor: Colors.white,
            disabledForegroundColor: Colors.white30,
            side: BorderSide(color: Colors.white.withOpacity(onPressed == null ? 0.12 : 0.35)),
            minimumSize: const Size(0, 46),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final seen = home.busSeenAt == null ? '' : nuqatiClock(home.busSeenAt!);
    return NuqatiCard(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        NuqatiSectionTitle(text: home.onBoard ? _t('My bus', 'حافلتي', 'میری بس') : _t('My last bus', 'آخر حافلة ركبتها', 'میری آخری بس'), icon: Icons.directions_bus),
        if (!home.hasBus)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(_t('It appears here after your first check-in.', 'تظهر هنا بعد أول تسجيل صعود.', 'پہلے چیک اِن کے بعد یہاں نظر آئے گی۔'), key: const Key('rider-no-bus'), style: const TextStyle(color: Colors.white70, fontSize: 13)),
          )
        else ...[
          _line(Icons.pin_outlined, _t('Plate', 'اللوحة', 'پلیٹ'), '${home.plate}${home.door.isEmpty ? '' : ' · ${home.door}'}', ltr: true),
          if (home.model.isNotEmpty) _line(Icons.directions_bus_outlined, _t('Model', 'الطراز', 'ماڈل'), home.model),
          if (home.driverName.isNotEmpty) _line(Icons.person_outline, _t('Driver', 'السائق', 'ڈرائیور'), home.driverName),
          _line(Icons.place_outlined, _t('Where', 'المكان', 'مقام'),
              home.busHasPlace ? '${_t('seen at', 'شوهدت', 'دیکھی گئی')} $seen' : _t('not moving now', 'لا تتحرك الآن', 'ابھی حرکت میں نہیں')),
          if (home.busHasPlace)
            Padding(
              padding: const EdgeInsets.only(top: 10),
              child: SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  key: const Key('rider-map'),
                  onPressed: onMap,
                  icon: const Icon(Icons.map_outlined, size: 18),
                  label: FittedBox(fit: BoxFit.scaleDown, child: Text(_t('Show the bus on the map', 'عرض الحافلة على الخريطة', 'بس نقشے پر دکھائیں'), maxLines: 1)),
                  style: OutlinedButton.styleFrom(foregroundColor: nuqatiLime, side: BorderSide(color: nuqatiLime.withOpacity(0.5)), minimumSize: const Size(0, 46), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12))),
                ),
              ),
            ),
        ],
        const SizedBox(height: 10),
        Row(children: [
          _call('rider-call-driver', _t('Call driver', 'اتصل بالسائق', 'ڈرائیور کو کال'), Icons.phone_in_talk_outlined, home.driverPhone.isEmpty ? null : onCallDriver),
          const SizedBox(width: 8),
          _call('rider-call-office', _t('Call office', 'اتصل بالمكتب', 'دفتر کو کال'), Icons.support_agent, home.officePhone.isEmpty ? null : onCallOffice),
        ]),
      ]),
    );
  }
}

/// One line of "My attendance": the day, the bus, in and out.
class NuqatiRiderLine {
  const NuqatiRiderLine({required this.day, required this.plate, required this.checkIn, required this.checkOut, required this.state});
  final String day;
  final String plate;
  final String checkIn;
  final String checkOut;
  final String state; // on_board, done, no_check_out

  static List<NuqatiRiderLine> listFromJson(Object? lines) {
    final result = <NuqatiRiderLine>[];
    if (lines is! List) return result;
    for (final item in lines) {
      if (item is! Map) continue;
      final inAt = item['checked_in_at'] is String ? DateTime.tryParse(item['checked_in_at'] as String)?.toLocal() : null;
      if (inAt == null) continue;
      final outAt = item['checked_out_at'] is String ? DateTime.tryParse(item['checked_out_at'] as String)?.toLocal() : null;
      final state = (item['state'] ?? 'done').toString();
      result.add(NuqatiRiderLine(
        day: '${inAt.year}-${inAt.month.toString().padLeft(2, '0')}-${inAt.day.toString().padLeft(2, '0')}',
        plate: (item['plate_number'] ?? '').toString(),
        checkIn: nuqatiClock(inAt),
        checkOut: state == 'done' && outAt != null ? nuqatiClock(outAt) : '',
        state: state,
      ));
    }
    return result;
  }
}

class NuqatiRiderAttendanceCard extends StatelessWidget {
  const NuqatiRiderAttendanceCard({super.key, required this.language, required this.month, required this.days, required this.lines, this.loading = false, this.problem = ''});
  final String language;
  final String month;
  final int days;
  final List<NuqatiRiderLine> lines;
  final bool loading;
  final String problem;

  String _t(String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);

  @override
  Widget build(BuildContext context) {
    return NuqatiCard(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        NuqatiSectionTitle(text: _t('My attendance', 'حضوري', 'میری حاضری'), icon: Icons.event_available, trailing: month),
        const SizedBox(height: 6),
        if (problem.isNotEmpty)
          Text(problem, style: const TextStyle(color: Color(0xffffb4ab), fontSize: 13))
        else if (loading && lines.isEmpty)
          const Padding(padding: EdgeInsets.symmetric(vertical: 8), child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2, color: nuqatiLime)))
        else if (lines.isEmpty)
          Text(_t('No rides this month yet.', 'لا رحلات هذا الشهر بعد.', 'اس ماہ ابھی کوئی سفر نہیں۔'), key: const Key('rider-no-lines'), style: const TextStyle(color: Colors.white70, fontSize: 13))
        else ...[
          Text(_t('$days days · ${lines.length} rides', '$days يوم · ${lines.length} رحلة', '$days دن · ${lines.length} سفر'), key: const Key('rider-days'), style: const TextStyle(color: nuqatiLime, fontSize: 13, fontWeight: FontWeight.w800)),
          for (var i = 0; i < lines.length && i < 31; i++)
            Padding(
              key: Key('rider-line-$i'),
              padding: const EdgeInsets.only(top: 7),
              child: Row(children: [
                Expanded(flex: 5, child: Text(lines[i].day, textDirection: TextDirection.ltr, style: const TextStyle(color: Colors.white, fontSize: 13))),
                Expanded(flex: 5, child: Text(lines[i].plate, textDirection: TextDirection.ltr, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white70, fontSize: 13))),
                Expanded(
                  flex: 6,
                  child: Text(
                    lines[i].state == 'on_board'
                        ? '${lines[i].checkIn} → ${_t('now', 'الآن', 'ابھی')}'
                        : lines[i].state == 'no_check_out'
                            ? '${lines[i].checkIn} → ?'
                            : '${lines[i].checkIn} → ${lines[i].checkOut}',
                    textDirection: TextDirection.ltr,
                    textAlign: TextAlign.end,
                    style: TextStyle(color: lines[i].state == 'no_check_out' ? const Color(0xfff6ad55) : Colors.white, fontSize: 13, fontWeight: FontWeight.w700),
                  ),
                ),
              ]),
            ),
        ],
      ]),
    );
  }
}

// ---------------------------------------------------------------------------------------------------------------------------------
// The three policies in Settings (December 2026): Usage policy (how points are counted), Data policy (what is kept and why) and
// Privacy policy (the driver's choices and rights). Short, in the three languages of the app. The facts are the system's own:
// the points are nuqatiLocalPenalty in main.dart (2 for an event, 3 for an excessive one), the data is docs/compliance/
// DATA_INVENTORY.md. No retention period is promised here: none is in force yet (docs/compliance/RETENTION_SCHEDULE.md).

enum NuqatiPolicyKind { usage, data, privacy }

IconData nuqatiPolicyIcon(NuqatiPolicyKind kind) =>
    kind == NuqatiPolicyKind.usage ? Icons.rule_outlined : (kind == NuqatiPolicyKind.data ? Icons.storage_outlined : Icons.privacy_tip_outlined);

String _pick(String language, String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);

String nuqatiPolicyTitle(NuqatiPolicyKind kind, String language) => switch (kind) {
      NuqatiPolicyKind.usage => _pick(language, 'Usage policy', 'سياسة الاستخدام', 'استعمال کی پالیسی'),
      NuqatiPolicyKind.data => _pick(language, 'Data policy', 'سياسة البيانات', 'ڈیٹا پالیسی'),
      NuqatiPolicyKind.privacy => _pick(language, 'Privacy policy', 'سياسة الخصوصية', 'رازداری کی پالیسی'),
    };

/// Points taken from a trip for one event, and for one excessive event (0 = that kind has no excessive form).
/// The same numbers as nuqatiLocalPenalty in main.dart; a contract test keeps them equal.
const int nuqatiPointsPerEvent = 2;
const int nuqatiPointsPerExcessiveEvent = 3;

/// One row of the points table: the event, and whether it has an excessive form.
class NuqatiPointsRow {
  const NuqatiPointsRow(this.en, this.ar, this.ur, {required this.hasExcessive});
  final String en;
  final String ar;
  final String ur;
  final bool hasExcessive;
  String name(String language) => _pick(language, en, ar, ur);
}

const List<NuqatiPointsRow> nuqatiPointsRows = [
  NuqatiPointsRow('Speeding', 'تجاوز السرعة', 'تیز رفتاری', hasExcessive: true),
  NuqatiPointsRow('Harsh braking', 'فرملة حادة', 'سخت بریک', hasExcessive: true),
  NuqatiPointsRow('Harsh acceleration', 'تسارع حاد', 'تیز ایکسلریشن', hasExcessive: true),
  NuqatiPointsRow('Harsh cornering', 'انعطاف حاد', 'تیز موڑ', hasExcessive: false),
  NuqatiPointsRow('Phone use while driving', 'استخدام الهاتف أثناء القيادة', 'ڈرائیونگ کے دوران فون کا استعمال', hasExcessive: false),
];

/// A heading and its short lines.
class NuqatiPolicySection {
  const NuqatiPolicySection(this.heading, this.lines);
  final String heading;
  final List<String> lines;
}

List<NuqatiPolicySection> nuqatiPolicySections(NuqatiPolicyKind kind, String language) {
  String t(String en, String ar, String ur) => _pick(language, en, ar, ur);
  switch (kind) {
    case NuqatiPolicyKind.usage:
      return [
        NuqatiPolicySection(t('How your trip points are counted', 'كيف تُحسب نقاط رحلتك', 'سفر کے پوائنٹس کیسے گنے جاتے ہیں'), [
          t('Every trip starts at 100 points.', 'تبدأ كل رحلة بـ 100 نقطة.', 'ہر سفر 100 پوائنٹس سے شروع ہوتا ہے۔'),
          t('Each event takes 2 points. Each excessive event takes 3 points.', 'كل حدث يخصم نقطتين. كل حدث شديد يخصم 3 نقاط.', 'ہر واقعہ 2 پوائنٹس کم کرتا ہے۔ ہر شدید واقعہ 3 پوائنٹس کم کرتا ہے۔'),
          t('Trip points = 100 minus what was taken, never below 0.', 'نقاط الرحلة = 100 ناقص المخصوم، ولا تقل عن 0.', 'سفر کے پوائنٹس = 100 منفی کٹوتی، 0 سے کم نہیں۔'),
          t('Green: 90 to 100. Amber: 60 to 89. Red: below 60.', 'أخضر: 90 إلى 100. أصفر: 60 إلى 89. أحمر: أقل من 60.', 'سبز: 90 سے 100۔ پیلا: 60 سے 89۔ سرخ: 60 سے کم۔'),
        ]),
        NuqatiPolicySection(t('Your overall score', 'نقاطك الإجمالية', 'آپ کا مجموعی اسکور'), [
          t('The score on the home page when you are not driving is calculated by your company\'s system from all your trips and the distance you drove.',
              'النقاط الظاهرة في الصفحة الرئيسية خارج الرحلة يحسبها نظام شركتك من جميع رحلاتك والمسافة التي قطعتها.',
              'ہوم پیج پر سفر کے علاوہ نظر آنے والا اسکور آپ کی کمپنی کا نظام آپ کے تمام سفروں اور فاصلے سے نکالتا ہے۔'),
          t('Your company sets the limits: the speed margin and what counts as harsh or excessive.',
              'شركتك تحدد الحدود: هامش السرعة وما يُعد حاداً أو شديداً.',
              'حدود آپ کی کمپنی طے کرتی ہے: رفتار کی گنجائش اور کیا سخت یا شدید شمار ہوگا۔'),
          t('A trip in Passenger Mode is not counted.', 'الرحلة في وضع الراكب لا تُحتسب.', 'مسافر موڈ کا سفر شمار نہیں ہوتا۔'),
        ]),
        NuqatiPolicySection(t('Using the app', 'استخدام التطبيق', 'ایپ کا استعمال'), [
          t('Your account is for you only, on one phone at a time. Do not share your password.',
              'حسابك لك وحدك وعلى هاتف واحد في كل مرة. لا تشارك كلمة المرور.',
              'آپ کا اکاؤنٹ صرف آپ کے لیے ہے، ایک وقت میں ایک فون پر۔ پاس ورڈ کسی کو نہ دیں۔'),
          t('Keep Location set to "Always" and notifications on, so trips are recorded and warnings reach you.',
              'أبقِ الموقع على «دائماً» والإشعارات مفعّلة لتُسجَّل الرحلات وتصلك التنبيهات.',
              'لوکیشن «ہمیشہ» پر اور نوٹیفکیشن آن رکھیں تاکہ سفر ریکارڈ ہوں اور تنبیہات ملیں۔'),
          t('Use Passenger Mode only when you are not the driver. Your manager can review and change it.',
              'استخدم وضع الراكب فقط عندما لا تكون أنت السائق. يستطيع مديرك مراجعته وتغييره.',
              'مسافر موڈ صرف تب استعمال کریں جب آپ ڈرائیور نہ ہوں۔ آپ کا مینیجر اسے دیکھ اور بدل سکتا ہے۔'),
          t('Do not hold or use the phone while driving.', 'لا تمسك الهاتف ولا تستخدمه أثناء القيادة.', 'ڈرائیونگ کے دوران فون ہاتھ میں نہ لیں اور استعمال نہ کریں۔'),
        ]),
      ];
    case NuqatiPolicyKind.data:
      return [
        NuqatiPolicySection(t('What Nuqati keeps about you', 'ما الذي يحفظه نقاطي عنك', 'نقاطی آپ کے بارے میں کیا رکھتا ہے'), [
          t('Your name, phone number and ID / Iqama number, entered by your company.', 'اسمك ورقم جوالك ورقم الهوية / الإقامة، تُدخلها شركتك.', 'آپ کا نام، فون نمبر اور شناختی / اقامہ نمبر، جو آپ کی کمپنی درج کرتی ہے۔'),
          t('During a trip: your location, speed, distance and driving events.', 'أثناء الرحلة: موقعك وسرعتك والمسافة وأحداث القيادة.', 'سفر کے دوران: آپ کا مقام، رفتار، فاصلہ اور ڈرائیونگ کے واقعات۔'),
          t('What you enter or photograph: odometer readings, vehicle handover photos and notes, service records and invoices.',
              'ما تُدخله أو تصوّره: قراءات العداد، صور وملاحظات استلام المركبة، سجلات الصيانة والفواتير.',
              'جو آپ درج کریں یا تصویر لیں: اوڈومیٹر ریڈنگ، گاڑی حوالگی کی تصاویر اور نوٹس، سروس ریکارڈ اور رسیدیں۔'),
          t('A workshop help request, with one location taken when you send it.', 'طلب مساعدة الورشة، مع موقع واحد يؤخذ عند الإرسال.', 'ورکشاپ مدد کی درخواست، بھیجتے وقت لیے گئے ایک مقام کے ساتھ۔'),
          t('App health: whether GPS and permissions work, error reports, the phone\'s notification address.',
              'حالة التطبيق: هل يعمل GPS والصلاحيات، تقارير الأخطاء، وعنوان الإشعارات للهاتف.',
              'ایپ کی حالت: جی پی ایس اور اجازتیں کام کر رہی ہیں یا نہیں، خرابی کی رپورٹس، فون کا نوٹیفکیشن پتہ۔'),
        ]),
        NuqatiPolicySection(t('What Nuqati does not keep', 'ما الذي لا يحفظه نقاطي', 'نقاطی کیا نہیں رکھتا'), [
          t('No audio, no video, no contacts, no messages, no payment cards.', 'لا صوت ولا فيديو ولا جهات اتصال ولا رسائل ولا بطاقات دفع.', 'نہ آواز، نہ ویڈیو، نہ رابطے، نہ پیغامات، نہ ادائیگی کے کارڈ۔'),
          t('No location while Privacy Mode is on or after you sign out.', 'لا موقع أثناء تفعيل وضع الخصوصية أو بعد تسجيل الخروج.', 'پرائیویسی موڈ آن ہونے پر یا سائن آؤٹ کے بعد کوئی مقام نہیں۔'),
          t('Only the photos you take or choose in the app.', 'فقط الصور التي تلتقطها أو تختارها داخل التطبيق.', 'صرف وہ تصاویر جو آپ ایپ میں لیں یا منتخب کریں۔'),
        ]),
        NuqatiPolicySection(t('Why, and who sees it', 'لماذا، ومن يراها', 'کیوں، اور کون دیکھتا ہے'), [
          t('Purpose: driving safety and scores, managing vehicles and maintenance, proof of a vehicle\'s condition, and support.',
              'الغرض: سلامة القيادة والنقاط، إدارة المركبات والصيانة، إثبات حالة المركبة، والدعم.',
              'مقصد: محفوظ ڈرائیونگ اور اسکور، گاڑیوں اور دیکھ بھال کا انتظام، گاڑی کی حالت کا ثبوت، اور مدد۔'),
          t('Seen by: the managers and administrators of your company, and Nuqati support staff when they help your company.',
              'يراها: مديرو ومسؤولو شركتك، وفريق دعم نقاطي عند مساعدة شركتك.',
              'دیکھتے ہیں: آپ کی کمپنی کے مینیجر اور منتظمین، اور نقاطی کا سپورٹ عملہ جب وہ آپ کی کمپنی کی مدد کرے۔'),
          t('Other companies cannot see it. Other drivers see only the monthly honour roll.',
              'لا تراها الشركات الأخرى. السائقون الآخرون يرون لوحة الشرف الشهرية فقط.',
              'دوسری کمپنیاں نہیں دیکھ سکتیں۔ دوسرے ڈرائیور صرف ماہانہ اعزازی فہرست دیکھتے ہیں۔'),
        ]),
        NuqatiPolicySection(t('Where it is kept, and for how long', 'أين تُحفظ، وإلى متى', 'کہاں رکھا جاتا ہے، اور کب تک'), [
          t('On Nuqati\'s server, over an encrypted connection, with encrypted backups.', 'على خادم نقاطي عبر اتصال مشفّر، مع نسخ احتياطية مشفّرة.', 'نقاطی کے سرور پر، خفیہ کنکشن کے ذریعے، خفیہ بیک اپ کے ساتھ۔'),
          t('Service providers receive only what their task needs: the server host, the e-mail service, Apple or Google for notifications, and the map service.',
              'مزودو الخدمة يستلمون ما تحتاجه مهمتهم فقط: مستضيف الخادم، خدمة البريد، Apple أو Google للإشعارات، وخدمة الخرائط.',
              'سروس فراہم کنندگان کو صرف وہی ملتا ہے جو ان کے کام کے لیے ضروری ہے: سرور ہوسٹ، ای میل سروس، نوٹیفکیشن کے لیے Apple یا Google، اور نقشہ سروس۔'),
          t('Your company decides how long records are kept. Ask your manager for the period that applies to you.',
              'شركتك تحدد مدة حفظ السجلات. اسأل مديرك عن المدة المطبّقة عليك.',
              'ریکارڈ کتنی دیر رکھے جائیں، یہ آپ کی کمپنی طے کرتی ہے۔ اپنے مینیجر سے لاگو مدت پوچھیں۔'),
        ]),
      ];
    case NuqatiPolicyKind.privacy:
      return [
        NuqatiPolicySection(t('Who is responsible', 'من المسؤول', 'ذمہ دار کون ہے'), [
          t('Your company decides why and how your data is used. Nuqati runs the system for your company.',
              'شركتك تحدد لماذا وكيف تُستخدم بياناتك. نقاطي يشغّل النظام لصالح شركتك.',
              'آپ کا ڈیٹا کیوں اور کیسے استعمال ہو، یہ آپ کی کمپنی طے کرتی ہے۔ نقاطی آپ کی کمپنی کے لیے نظام چلاتا ہے۔'),
        ]),
        NuqatiPolicySection(t('Your choices in the app', 'خياراتك في التطبيق', 'ایپ میں آپ کے اختیارات'), [
          t('Privacy Mode: pauses location recording when you are off duty, after your manager approves.',
              'وضع الخصوصية: يوقف تسجيل الموقع خارج أوقات العمل بعد موافقة مديرك.',
              'پرائیویسی موڈ: ڈیوٹی کے بعد مقام کی ریکارڈنگ روکتا ہے، مینیجر کی منظوری کے بعد۔'),
          t('Passenger Mode: a trip you did not drive is not counted for your score.', 'وضع الراكب: الرحلة التي لم تقدها لا تُحتسب في نقاطك.', 'مسافر موڈ: جو سفر آپ نے نہیں چلایا وہ اسکور میں شمار نہیں ہوتا۔'),
          t('Permissions: you can change location, notification and camera permissions in the phone\'s settings. Without location, trips are not recorded.',
              'الصلاحيات: يمكنك تغيير صلاحيات الموقع والإشعارات والكاميرا من إعدادات الهاتف. بدون الموقع لا تُسجَّل الرحلات.',
              'اجازتیں: آپ فون کی سیٹنگز میں لوکیشن، نوٹیفکیشن اور کیمرے کی اجازت بدل سکتے ہیں۔ لوکیشن کے بغیر سفر ریکارڈ نہیں ہوتے۔'),
          t('Nothing is recorded in secret: the app shows when a trip is being recorded.', 'لا يُسجَّل شيء في الخفاء: يُظهر التطبيق متى تُسجَّل الرحلة.', 'کچھ بھی خفیہ طور پر ریکارڈ نہیں ہوتا: ایپ دکھاتی ہے کہ سفر کب ریکارڈ ہو رہا ہے۔'),
        ]),
        NuqatiPolicySection(t('Your rights', 'حقوقك', 'آپ کے حقوق'), [
          t('You can ask for a copy of your data, for a correction, or for deletion.', 'يمكنك طلب نسخة من بياناتك أو تصحيحها أو حذفها.', 'آپ اپنے ڈیٹا کی نقل، درستگی یا حذف کرنے کی درخواست کر سکتے ہیں۔'),
          t('Ask your manager or your company\'s administration. Nuqati helps your company answer, normally within 30 days.',
              'اطلب ذلك من مديرك أو إدارة شركتك. يساعد نقاطي شركتك على الرد، عادةً خلال 30 يوماً.',
              'اپنے مینیجر یا کمپنی کی انتظامیہ سے کہیں۔ نقاطی آپ کی کمپنی کو جواب دینے میں مدد کرتا ہے، عام طور پر 30 دن کے اندر۔'),
          t('Some records may have to be kept when a law or a dispute requires it.', 'قد يلزم الاحتفاظ ببعض السجلات إذا تطلّب ذلك نظام أو نزاع.', 'کچھ ریکارڈ رکھنا لازم ہو سکتا ہے جب قانون یا کوئی تنازع تقاضا کرے۔'),
        ]),
        NuqatiPolicySection(t('How it is protected', 'كيف تُحمى', 'حفاظت کیسے ہوتی ہے'), [
          t('Encrypted connection, passwords that cannot be read back, each company\'s data kept apart, and a record of who changed what.',
              'اتصال مشفّر، كلمات مرور لا يمكن قراءتها، بيانات كل شركة معزولة، وسجل بمن غيّر ماذا.',
              'خفیہ کنکشن، ناقابلِ خواندہ پاس ورڈ، ہر کمپنی کا ڈیٹا الگ، اور یہ ریکارڈ کہ کس نے کیا بدلا۔'),
          t('Your data is not sold and not used for advertising.', 'بياناتك لا تُباع ولا تُستخدم للإعلانات.', 'آپ کا ڈیٹا فروخت نہیں ہوتا اور اشتہارات کے لیے استعمال نہیں ہوتا۔'),
        ]),
      ];
  }
}

/// One policy as a page: a title, the points table (Usage policy only), then short sections.
class NuqatiPolicyPage extends StatelessWidget {
  const NuqatiPolicyPage({super.key, required this.kind, required this.language});
  final NuqatiPolicyKind kind;
  final String language;

  String _t(String en, String ar, String ur) => _pick(language, en, ar, ur);

  Widget _cell(String text, {bool head = false, bool center = false, Color? color}) => Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
        child: Text(text,
            textAlign: center ? TextAlign.center : TextAlign.start,
            style: TextStyle(color: color ?? (head ? nuqatiLime : Colors.white), fontSize: head ? 12.5 : 14, fontWeight: head ? FontWeight.w800 : FontWeight.w600, height: 1.25)),
      );

  Widget _pointsTable() => ClipRRect(
        borderRadius: BorderRadius.circular(14),
        child: Table(
          key: const Key('policy-points-table'),
          columnWidths: const {0: FlexColumnWidth(5), 1: FlexColumnWidth(2.4), 2: FlexColumnWidth(2.6)},
          border: TableBorder.symmetric(inside: BorderSide(color: Colors.white.withOpacity(0.10))),
          defaultVerticalAlignment: TableCellVerticalAlignment.middle,
          children: [
            TableRow(decoration: BoxDecoration(color: Colors.white.withOpacity(0.08)), children: [
              _cell(_t('Event', 'الحدث', 'واقعہ'), head: true),
              _cell(_t('Points', 'النقاط', 'پوائنٹس'), head: true, center: true),
              _cell(_t('Excessive', 'شديد', 'شدید'), head: true, center: true),
            ]),
            for (final row in nuqatiPointsRows)
              TableRow(decoration: BoxDecoration(color: Colors.white.withOpacity(0.03)), children: [
                _cell(row.name(language)),
                _cell('−$nuqatiPointsPerEvent', center: true, color: const Color(0xffffc45b)),
                _cell(row.hasExcessive ? '−$nuqatiPointsPerExcessiveEvent' : '—', center: true, color: row.hasExcessive ? const Color(0xffff8a80) : Colors.white38),
              ]),
          ],
        ),
      );

  @override
  Widget build(BuildContext context) {
    final sections = nuqatiPolicySections(kind, language);
    return Directionality(
      textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl,
      child: Scaffold(
        backgroundColor: nuqatiInk,
        appBar: AppBar(backgroundColor: nuqatiInk, foregroundColor: Colors.white, elevation: 0, title: Text(nuqatiPolicyTitle(kind, language), style: const TextStyle(fontWeight: FontWeight.w800))),
        body: SafeArea(
          child: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 24), children: [
            if (kind == NuqatiPolicyKind.usage) ...[_pointsTable(), const SizedBox(height: 14)],
            for (final section in sections)
              NuqatiCard(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(section.heading, style: const TextStyle(color: nuqatiLime, fontSize: 15, fontWeight: FontWeight.w800)),
                  for (final line in section.lines)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        const Padding(padding: EdgeInsets.only(top: 7), child: Icon(Icons.circle, size: 6, color: Colors.white54)),
                        const SizedBox(width: 10),
                        Expanded(child: Text(line, style: const TextStyle(color: Colors.white, fontSize: 13.5, height: 1.4))),
                      ]),
                    ),
                ]),
              ),
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text(_t('Updated December 2026', 'آخر تحديث: ديسمبر 2026', 'تازہ کاری: دسمبر 2026'), textAlign: TextAlign.center, style: const TextStyle(color: Colors.white38, fontSize: 11.5)),
            ),
          ]),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------------------------------------------------------------
// The public pages (December 2026): the full privacy policy and the terms of use on the website, which Apple and Google expect the
// app to link. They open in the phone's browser (main.dart, openPublicPage). The website has them in English and Arabic only, so
// Urdu opens the English page. Routes: web/Caddyfile (/privacy-policy/en/, /privacy-policy/ar/, /terms/en/, /terms/ar/).

enum NuqatiPublicPage { privacy, terms }

/// The address of a public page on [origin] (the server the app already talks to, `NUQATI_API`), in the app's language.
String nuqatiPublicPageUrl(String origin, NuqatiPublicPage page, String language) {
  final base = origin.endsWith('/') ? origin.substring(0, origin.length - 1) : origin;
  final lang = language == 'ar' ? 'ar' : 'en';
  return page == NuqatiPublicPage.privacy ? '$base/privacy-policy/$lang/' : '$base/terms/$lang/';
}

/// The link's words. [full] is for Settings, where the short in-app "Privacy policy" page is listed too.
String nuqatiPublicPageTitle(NuqatiPublicPage page, String language, {bool full = false}) => page == NuqatiPublicPage.privacy
    ? (full
        ? _pick(language, 'Full privacy policy', 'سياسة الخصوصية الكاملة', 'مکمل رازداری کی پالیسی')
        : _pick(language, 'Privacy policy', 'سياسة الخصوصية', 'رازداری کی پالیسی'))
    : _pick(language, 'Terms of use', 'شروط الاستخدام', 'استعمال کی شرائط');

/// The two small links under the sign-in form: Privacy policy · Terms of use.
class NuqatiPublicLinks extends StatelessWidget {
  const NuqatiPublicLinks({super.key, required this.language, required this.onOpen});
  final String language;
  final ValueChanged<NuqatiPublicPage> onOpen;

  @override
  Widget build(BuildContext context) {
    Widget link(NuqatiPublicPage page) => TextButton(
          key: Key('public-${page.name}'),
          onPressed: () => onOpen(page),
          style: TextButton.styleFrom(foregroundColor: Colors.white70, padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4), minimumSize: const Size(0, 36)),
          child: Text(nuqatiPublicPageTitle(page, language), style: const TextStyle(fontSize: 13, decoration: TextDecoration.underline, decorationColor: Colors.white38)),
        );
    return Wrap(
      alignment: WrapAlignment.center,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [link(NuqatiPublicPage.privacy), const Text('·', style: TextStyle(color: Colors.white38)), link(NuqatiPublicPage.terms)],
    );
  }
}

// ---------------------------------------------------------------------------------------------------------------------------------
// My digital documents (named "My documents" until 21 December 2026) and Vehicle cleaning (December 2026). The driver adds his driving licence and Iqama, and the periodic inspection
// (MVPI), insurance and registration of the vehicle he is linked to: a photo and the day it expires. A vehicle's documents stay
// with the vehicle, so the next driver sees them. Once a day he photographs the cleaned vehicle with the camera, 1 to 4 photos.
// The rules are the server's (backend/app/fleet_documents_logic.py).

/// One document as GET /api/v1/mobile/documents gives it.
class NuqatiDocItem {
  const NuqatiDocItem({required this.kind, this.status = 'missing', this.expiresOn, this.daysLeft, this.hasPhoto = false, this.number, this.scanOpen = true, this.rescanRequested = false});
  final String kind;
  final String status; // missing, no_date, expired, expiring, valid
  final String? expiresOn; // 2027-05-31
  final int? daysLeft;
  final bool hasPhoto;
  final String? number; // the ID number on a licence or Iqama, the registration's serial (18 December 2026)

  /// The server's "may he scan it now" (18 December 2026, scan only): once, and again when it is about to expire or has expired, or
  /// when his manager asks. Missing from an older server: open.
  final bool scanOpen;
  final bool rescanRequested;

  /// What the driver scans himself: licence, Iqama, registration, and the MVPI by the sticker's QR code. The insurance is the manager's.
  bool get driverScans => kind == 'licence' || kind == 'iqama' || kind == 'registration' || kind == 'mvpi';
  bool get canScan => driverScans && scanOpen;

  bool get needsAttention => status != 'valid';

  static List<NuqatiDocItem> listFromJson(Object? items) {
    final result = <NuqatiDocItem>[];
    if (items is! List) return result;
    for (final item in items) {
      if (item is! Map || item['kind'] is! String) continue;
      result.add(NuqatiDocItem(
        kind: item['kind'] as String,
        status: (item['status'] ?? 'missing').toString(),
        expiresOn: item['expires_on'] is String ? item['expires_on'] as String : null,
        daysLeft: (item['days_left'] as num?)?.toInt(),
        hasPhoto: item['has_photo'] == true,
        number: item['number'] is String && (item['number'] as String).isNotEmpty ? item['number'] as String : null,
        scanOpen: item['can_scan'] != false,
        rescanRequested: item['rescan_requested'] == true,
      ));
    }
    return result;
  }
}

String nuqatiDocKindName(String kind, String language) => switch (kind) {
      'mvpi' => _pick(language, 'Periodic inspection (MVPI)', 'الفحص الدوري', 'معائنہ (MVPI)'),
      'insurance' => _pick(language, 'Insurance', 'التأمين', 'انشورنس'),
      'registration' => _pick(language, 'Vehicle registration', 'رخصة سير المركبة (الاستمارة)', 'گاڑی کی رجسٹریشن'),
      'licence' => _pick(language, 'Driving licence', 'رخصة القيادة', 'ڈرائیونگ لائسنس'),
      'iqama' => _pick(language, 'Iqama / ID', 'الإقامة / الهوية', 'اقامہ / شناختی کارڈ'),
      _ => kind,
    };

String nuqatiDocStatusText(NuqatiDocItem item, String language) {
  final days = (item.daysLeft ?? 0).abs();
  return switch (item.status) {
    'missing' => _pick(language, 'Not added', 'غير مضاف', 'شامل نہیں'),
    'no_date' => _pick(language, 'Waiting for your manager to set the expiry date', 'بانتظار تحديد مديرك لتاريخ الانتهاء', 'مینیجر کی طرف سے میعاد کی تاریخ کا انتظار'),
    'expired' => _pick(language, 'Expired $days days ago', 'منتهٍ منذ $days يوم', '$days دن پہلے ختم'),
    'expiring' => item.daysLeft == 0
        ? _pick(language, 'Expires today', 'ينتهي اليوم', 'آج ختم ہو رہا ہے')
        : _pick(language, 'Expires in $days days', 'ينتهي خلال $days يوم', '$days دن میں ختم'),
    _ => _pick(language, 'Valid', 'ساري', 'درست'),
  };
}

Color nuqatiDocStatusColor(String status) => switch (status) {
      'valid' => nuqatiLime,
      'expiring' => const Color(0xfff6ad55),
      'expired' => const Color(0xffff8a80),
      _ => Colors.white60,
    };

// ---- "My digital documents" (the owner, 21 December 2026: "more beautiful, shorter and impressive", and this name) ----------------
// The page opens with one summary (a ring and the counts), and each document is one short card: a picture of its kind, its name, a
// state pill, then its number, its expiry day and the time left as small facts. What used to be a sentence on every card ("Scanned.
// You can scan it again when ...") is a small "Scanned" mark, and the rule is said once at the foot of the page.

String nuqatiDocsTitle(String language) => _pick(language, 'My digital documents', 'وثائقي الرقمية', 'میری ڈیجیٹل دستاویزات');

IconData nuqatiDocKindIcon(String kind) => switch (kind) {
      'licence' => Icons.badge_outlined,
      'iqama' => Icons.fingerprint,
      'mvpi' => Icons.fact_check_outlined,
      'insurance' => Icons.shield_outlined,
      'registration' => Icons.directions_car_outlined,
      _ => Icons.description_outlined,
    };

/// The state in a word or two, for the pill of a card.
String nuqatiDocPillText(NuqatiDocItem item, String language) => switch (item.status) {
      'missing' => _pick(language, 'Not added', 'غير مضافة', 'شامل نہیں'),
      'no_date' => _pick(language, 'No date yet', 'بانتظار التاريخ', 'تاریخ باقی'),
      'expired' => _pick(language, 'Expired', 'منتهية', 'ختم'),
      'expiring' => _pick(language, 'Expiring', 'تنتهي قريباً', 'ختم ہونے والا'),
      _ => _pick(language, 'Valid', 'سارية', 'درست'),
    };

String _arabicCount(int n, String one, String two, String few, String many) =>
    n == 1 ? one : (n == 2 ? two : (n % 100 >= 3 && n % 100 <= 10 ? '$n $few' : '$n $many'));

/// How long until a document expires, or since it did, in the largest unit that says it: days under two months, months under two
/// years, then whole years. '' when the server gave no day count.
String nuqatiDocTimeLeft(int? daysLeft, String language) {
  if (daysLeft == null) return '';
  if (daysLeft == 0) return _pick(language, 'Today', 'اليوم', 'آج');
  final past = daysLeft < 0;
  final days = daysLeft.abs();
  final unit = days < 60 ? 'day' : (days < 730 ? 'month' : 'year');
  final n = unit == 'day' ? days : (unit == 'month' ? (days / 30.44).round() : days ~/ 365);
  if (language == 'ar') {
    final amount = switch (unit) {
      'day' => _arabicCount(n, 'يوم واحد', past ? 'يومين' : 'يومان', 'أيام', 'يوماً'),
      'month' => _arabicCount(n, 'شهر واحد', past ? 'شهرين' : 'شهران', 'أشهر', 'شهراً'),
      _ => _arabicCount(n, 'سنة واحدة', past ? 'سنتين' : 'سنتان', 'سنوات', 'سنة'),
    };
    return past ? 'منذ $amount' : 'باقٍ $amount';
  }
  if (language == 'ur') {
    final word = unit == 'day' ? 'دن' : (unit == 'month' ? 'ماہ' : 'سال');
    return past ? '$n $word پہلے' : '$n $word باقی';
  }
  final word = '$unit${n == 1 ? '' : 's'}';
  return past ? '$n $word ago' : '$n $word left';
}

/// A small fact of a card: an icon and a few characters.
class _NuqatiDocFact extends StatelessWidget {
  const _NuqatiDocFact({super.key, required this.icon, required this.text, this.color = Colors.white70, this.ltr = false});
  final IconData icon;
  final String text;
  final Color color;
  final bool ltr;

  @override
  Widget build(BuildContext context) => Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, size: 14, color: color.withOpacity(0.85)),
        const SizedBox(width: 4),
        Flexible(child: Text(text, textDirection: ltr ? TextDirection.ltr : null, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(color: color, fontSize: 12.5, fontWeight: FontWeight.w700, letterSpacing: ltr ? 0.4 : 0))),
      ]);
}

/// One document as a short card (18 December 2026: scan only; no typed day and no photo). Scan shows while scanning is open; when it
/// is closed a small mark says why: scanned already, the manager sets the date, or the manager's own document.
class NuqatiDocumentTile extends StatelessWidget {
  const NuqatiDocumentTile({super.key, required this.item, required this.language, this.busy = false, this.onScan});
  final NuqatiDocItem item;
  final String language;
  final bool busy;
  final VoidCallback? onScan;

  String _t(String en, String ar, String ur) => _pick(language, en, ar, ur);

  /// Why there is no Scan button, in two or three words.
  (IconData, String) get _closedMark {
    if (!item.driverScans) return (Icons.manage_accounts_outlined, _t('From your manager', 'من مديرك', 'مینیجر کی طرف سے'));
    if (item.status == 'no_date') return (Icons.schedule, _t('Your manager sets the date', 'يحدد مديرك التاريخ', 'مینیجر تاریخ لکھے گا'));
    return (Icons.verified_outlined, _t('Scanned', 'تم المسح', 'اسکین شدہ'));
  }

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    final color = nuqatiDocStatusColor(item.status);
    final lively = item.status == 'valid' || item.status == 'expiring' || item.status == 'expired';
    final timeLeft = lively ? nuqatiDocTimeLeft(item.daysLeft, language) : '';
    final scan = item.canScan && onScan != null;
    final closed = _closedMark;
    final badge = screen.fit(40);
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(18),
        gradient: const LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [nuqatiCardTop, nuqatiCardBottom]),
        border: Border.all(color: (lively ? color : Colors.white).withOpacity(lively ? 0.28 : 0.10)),
      ),
      child: Stack(children: [
        // the kind's picture, large and faint, behind the facts
        PositionedDirectional(end: -14, bottom: -18, child: ExcludeSemantics(child: Icon(nuqatiDocKindIcon(item.kind), size: 96, color: Colors.white.withOpacity(0.045)))),
        // the state's colour down the leading edge
        PositionedDirectional(start: 0, top: 0, bottom: 0, child: Container(width: 4, color: color.withOpacity(lively ? 1 : 0.35))),
        Padding(
          padding: EdgeInsetsDirectional.fromSTEB(screen.fit(14) + 2, screen.fit(12), screen.fit(12), screen.fit(12)),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
            // the pill takes at most two fifths of the row, so the name keeps its room on a narrow phone with a large font
            LayoutBuilder(builder: (context, row) => Row(children: [
              Container(width: badge, height: badge, decoration: BoxDecoration(borderRadius: BorderRadius.circular(12), color: color.withOpacity(0.14)), child: Icon(nuqatiDocKindIcon(item.kind), size: badge * 0.55, color: color)),
              const SizedBox(width: 10),
              Expanded(child: Text(nuqatiDocKindName(item.kind, language), maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w800, height: 1.15))),
              const SizedBox(width: 8),
              Container(
                constraints: BoxConstraints(maxWidth: row.maxWidth * 0.4),
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(borderRadius: BorderRadius.circular(20), color: color.withOpacity(0.16), border: Border.all(color: color.withOpacity(0.45))),
                child: Row(mainAxisSize: MainAxisSize.min, children: [
                  if (item.status == 'valid') ...[Icon(Icons.check_circle, size: 13, color: color), const SizedBox(width: 4)],
                  Flexible(child: Text(nuqatiDocPillText(item, language), key: Key('doc-status-${item.kind}'), maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w800))),
                ]),
              ),
            ])),
            if (item.number != null || item.expiresOn != null || timeLeft.isNotEmpty || !scan) ...[
              SizedBox(height: screen.fit(10)),
              Wrap(spacing: 14, runSpacing: 6, crossAxisAlignment: WrapCrossAlignment.center, children: [
                if (item.number != null) _NuqatiDocFact(key: Key('doc-number-${item.kind}'), icon: Icons.tag, text: item.number!, ltr: true),
                if (item.expiresOn != null) _NuqatiDocFact(icon: Icons.event_outlined, text: item.expiresOn!, ltr: true),
                if (timeLeft.isNotEmpty) _NuqatiDocFact(key: Key('doc-left-${item.kind}'), icon: Icons.hourglass_bottom, text: timeLeft, color: color),
                if (!scan) _NuqatiDocFact(key: Key('doc-closed-${item.kind}'), icon: closed.$1, text: closed.$2, color: Colors.white54),
              ]),
            ],
            if (scan) ...[
              SizedBox(height: screen.fit(10)),
              if (item.rescanRequested)
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Text(_t('Your manager asks for a new scan.', 'يطلب مديرك مسحاً جديداً.', 'مینیجر نیا اسکین چاہتا ہے۔'),
                      key: Key('doc-rescan-${item.kind}'), style: const TextStyle(color: Color(0xfff6ad55), fontSize: 12.5, fontWeight: FontWeight.w700)),
                ),
              FilledButton.icon(
                key: Key('doc-scan-${item.kind}'),
                onPressed: busy ? null : onScan,
                icon: Icon(item.kind == 'mvpi' ? Icons.qr_code_scanner : Icons.document_scanner_outlined, size: 18),
                label: Text(item.kind == 'mvpi' ? _t('Scan the sticker', 'امسح الملصق', 'اسٹیکر اسکین کریں') : _t('Scan', 'مسح', 'اسکین')),
                style: FilledButton.styleFrom(backgroundColor: nuqatiLime, foregroundColor: nuqatiInk, minimumSize: const Size(0, 40),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)), textStyle: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w800)),
              ),
            ],
          ]),
        ),
      ]),
    );
  }
}

/// The summary at the top of the page: a ring of how many documents are valid, one sentence, and the counts that are not zero.
class NuqatiDocsSummary extends StatelessWidget {
  const NuqatiDocsSummary({super.key, required this.items, required this.language});
  final List<NuqatiDocItem> items;
  final String language;

  String _t(String en, String ar, String ur) => _pick(language, en, ar, ur);

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    int count(bool Function(NuqatiDocItem) test) => items.where(test).length;
    final total = items.length;
    final valid = count((i) => i.status == 'valid');
    final expiring = count((i) => i.status == 'expiring');
    final expired = count((i) => i.status == 'expired');
    final missing = total - valid - expiring - expired;
    final allValid = total > 0 && valid == total;
    final tone = expired > 0 ? nuqatiDocStatusColor('expired') : (expiring > 0 ? nuqatiDocStatusColor('expiring') : nuqatiLime);
    final headline = allValid
        ? _t('All valid', 'كل وثائقك سارية', 'سب درست ہیں')
        : (expired + expiring > 0
            ? _t('${expired + expiring} need renewing', '${expired + expiring} تحتاج تجديداً', '${expired + expiring} کی تجدید درکار')
            : _t('$missing to add', '$missing بانتظار الإضافة', '$missing شامل کرنا باقی'));
    final ring = screen.fit(60);
    Widget dot(Color color, int n, String word) => Row(mainAxisSize: MainAxisSize.min, children: [
          Container(width: 8, height: 8, decoration: BoxDecoration(shape: BoxShape.circle, color: color)),
          const SizedBox(width: 5),
          Flexible(child: Text('$n $word', maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white70, fontSize: 12.5, fontWeight: FontWeight.w700))),
        ]);
    return Container(
      key: const Key('docs-summary'),
      margin: const EdgeInsets.only(bottom: 14),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(22),
        gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color.alphaBlend(tone.withOpacity(0.22), nuqatiCardTop), nuqatiCardBottom]),
        border: Border.all(color: tone.withOpacity(0.35)),
        boxShadow: [BoxShadow(color: tone.withOpacity(0.12), blurRadius: 22, offset: const Offset(0, 8))],
      ),
      child: Stack(children: [
        PositionedDirectional(end: -18, top: -22, child: ExcludeSemantics(child: Icon(allValid ? Icons.verified_user : Icons.shield_outlined, size: 128, color: tone.withOpacity(0.08)))),
        Padding(
          padding: EdgeInsets.all(screen.fit(16)),
          child: Row(children: [
            SizedBox(
              width: ring,
              height: ring,
              child: TweenAnimationBuilder<double>(
                tween: Tween(begin: 0, end: total == 0 ? 0 : valid / total),
                duration: const Duration(milliseconds: 700),
                curve: Curves.easeOutCubic,
                builder: (context, value, _) => Stack(fit: StackFit.expand, alignment: Alignment.center, children: [
                  CircularProgressIndicator(value: value, strokeWidth: 6, strokeCap: StrokeCap.round, color: tone, backgroundColor: Colors.white12),
                  Center(child: FittedBox(fit: BoxFit.scaleDown, child: Padding(padding: const EdgeInsets.all(12), child: Text('$valid/$total', textDirection: TextDirection.ltr, style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w900))))),
                ]),
              ),
            ),
            SizedBox(width: screen.fit(14)),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                Text(headline, key: const Key('docs-headline'), maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w900, height: 1.15)),
                const SizedBox(height: 8),
                Wrap(spacing: 12, runSpacing: 4, children: [
                  if (valid > 0) dot(nuqatiLime, valid, _t('valid', 'سارية', 'درست')),
                  if (expiring > 0) dot(nuqatiDocStatusColor('expiring'), expiring, _t('expiring', 'تنتهي قريباً', 'ختم ہونے والے')),
                  if (expired > 0) dot(nuqatiDocStatusColor('expired'), expired, _t('expired', 'منتهية', 'ختم')),
                  if (missing > 0) dot(Colors.white38, missing, _t('to add', 'غير مضافة', 'باقی')),
                ]),
              ]),
            ),
          ]),
        ),
      ]),
    );
  }
}

/// The page "My digital documents": the summary, the driver's own (licence, Iqama) and, with a vehicle linked, the vehicle's
/// (inspection, insurance, registration).
class NuqatiDocumentsPage extends StatelessWidget {
  const NuqatiDocumentsPage({
    super.key,
    required this.language,
    required this.own,
    required this.vehicle,
    required this.plate,
    this.loading = false,
    this.busyKind = '',
    this.message = '',
    this.messageIsProblem = false,
    this.onScan,
    this.onRefresh,
  });
  final String language;
  final List<NuqatiDocItem> own;
  final List<NuqatiDocItem>? vehicle; // null: no vehicle is linked
  final String plate;
  final bool loading;
  final String busyKind;
  final String message;
  final bool messageIsProblem;
  final void Function(NuqatiDocItem item)? onScan;
  final Future<void> Function()? onRefresh;

  String _t(String en, String ar, String ur) => _pick(language, en, ar, ur);

  Widget _tile(NuqatiDocItem item) => NuqatiDocumentTile(
        item: item,
        language: language,
        busy: busyKind.isNotEmpty,
        onScan: onScan == null ? null : () => onScan!(item),
      );

  @override
  Widget build(BuildContext context) {
    final all = [...own, ...?vehicle];
    return Directionality(
      textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl,
      child: Scaffold(
        backgroundColor: nuqatiInk,
        appBar: AppBar(backgroundColor: nuqatiInk, foregroundColor: Colors.white, elevation: 0, title: FittedBox(fit: BoxFit.scaleDown, child: Text(nuqatiDocsTitle(language), style: const TextStyle(fontWeight: FontWeight.w800)))),
        body: SafeArea(
          child: RefreshIndicator(
            color: nuqatiInk,
            backgroundColor: nuqatiLime,
            onRefresh: onRefresh ?? () async {},
            child: ListView(physics: const AlwaysScrollableScrollPhysics(), padding: const EdgeInsets.fromLTRB(16, 8, 16, 24), children: [
              if (message.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Text(message, key: const Key('docs-message'), textAlign: TextAlign.center, style: TextStyle(color: messageIsProblem ? const Color(0xffffb4ab) : nuqatiLime, fontSize: 13.5, fontWeight: FontWeight.w700)),
                ),
              if (loading && own.isEmpty) const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator(color: nuqatiLime))),
              if (all.isNotEmpty) NuqatiDocsSummary(items: all, language: language),
              if (own.isNotEmpty) NuqatiSectionTitle(text: _t('Personal', 'الشخصية', 'ذاتی'), icon: Icons.person_outline),
              for (final item in own) _tile(item),
              if (!loading || own.isNotEmpty) ...[
                const SizedBox(height: 4),
                NuqatiSectionTitle(text: _t('Vehicle', 'المركبة', 'گاڑی'), icon: Icons.directions_car_outlined, trailing: plate),
                if (vehicle == null)
                  Text(_t('No vehicle is linked to you. Its documents appear here when one is.', 'لا توجد مركبة مرتبطة بك. تظهر وثائقها هنا عند الربط.', 'آپ سے کوئی گاڑی منسلک نہیں۔ منسلک ہونے پر اس کی دستاویزات یہاں نظر آئیں گی۔'),
                      key: const Key('docs-no-vehicle'), style: const TextStyle(color: Colors.white70, fontSize: 13))
                else
                  for (final item in vehicle!) _tile(item),
                const SizedBox(height: 6),
                // said once here, not on every card
                Text(
                    [
                      if (vehicle != null) _t('These stay with the vehicle: the next driver sees them too.', 'تبقى وثائق المركبة معها: يراها السائق التالي أيضاً.', 'یہ گاڑی کے ساتھ رہتی ہیں: اگلا ڈرائیور بھی انہیں دیکھے گا۔'),
                      _t('A scan opens again when a document is about to expire, or when your manager asks.', 'يُفتح المسح من جديد عند قرب انتهاء الوثيقة أو إذا طلب مديرك.', 'دستاویز ختم ہونے کے قریب یا مینیجر کے کہنے پر اسکین دوبارہ کھلتا ہے۔'),
                    ].join(' '),
                    key: const Key('docs-foot'),
                    style: const TextStyle(color: Colors.white38, fontSize: 11.5, height: 1.4)),
              ],
            ]),
          ),
        ),
      ),
    );
  }
}

/// The "Vehicle cleaning" button on Home, under "Request workshop help": the same shape and size, in blue. Once today's photos
/// are sent it says so and takes no more presses until tomorrow. While today's photos are saved on the phone and not yet sent (no
/// internet), it says that instead; a press tries to send them.
class NuqatiCleaningButton extends StatelessWidget {
  const NuqatiCleaningButton({super.key, required this.language, required this.done, required this.photos, required this.onPressed, this.busy = false, this.waiting = 0});
  final String language;
  final bool done;
  final int photos;
  final VoidCallback? onPressed;
  final bool busy;
  /// How many of today's photos are saved on the phone, waiting for the internet.
  final int waiting;

  static const Color blue = Color(0xff0ea5e9);
  static const Color doneBlue = Color(0xff164e63);

  @override
  Widget build(BuildContext context) {
    final title = done
        ? _pick(language, 'Cleaned today ✓ · $photos photos', 'نُظفت اليوم ✓ · $photos صور', 'آج صاف کی گئی ✓ · $photos تصاویر')
        : waiting > 0
            ? _pick(language, 'Saved · $waiting photos send when online', 'محفوظة · $waiting صور تُرسل عند الاتصال', 'محفوظ · $waiting تصاویر آن لائن ہونے پر بھیجی جائیں گی')
            : _pick(language, 'Vehicle cleaning photos', 'صور تنظيف المركبة', 'گاڑی کی صفائی کی تصاویر');
    final color = done || waiting > 0 ? doneBlue : blue;
    return ConstrainedBox(
      constraints: const BoxConstraints(minWidth: double.infinity, minHeight: 50),
      child: ElevatedButton.icon(
        onPressed: done || busy ? null : onPressed,
        icon: busy
            ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
            : Icon(done ? Icons.check_circle_outline : (waiting > 0 ? Icons.cloud_upload_outlined : Icons.cleaning_services_outlined), size: 20),
        label: FittedBox(fit: BoxFit.scaleDown, child: Text(title, maxLines: 1, style: const TextStyle(fontWeight: FontWeight.bold))),
        style: ElevatedButton.styleFrom(
          backgroundColor: color,
          foregroundColor: Colors.white,
          disabledBackgroundColor: color,
          disabledForegroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
    );
  }
}

/// A driver's password (December 2026): 8 or more characters with letters and numbers. The same rule as the server's
/// (backend/app/driver_password.py); symbols are allowed and not required.
bool nuqatiDriverPasswordOk(String password) =>
    password.length >= 8 && password.length <= 128 && RegExp(r'\p{L}', unicode: true).hasMatch(password) && RegExp(r'\p{Nd}', unicode: true).hasMatch(password);

String nuqatiDriverPasswordRule(String language) =>
    _pick(language, 'The password needs 8 or more characters, with letters and numbers.', 'كلمة المرور 8 أحرف أو أكثر وتجمع بين الحروف والأرقام.', 'پاس ورڈ میں 8 یا زیادہ حروف ہوں، حروف اور اعداد دونوں۔');

/// Is this answer of the server "this account was made inactive"? Then the driver may sign out at once, even during a trip.
bool nuqatiAccountInactiveAnswer(int statusCode, String detail) =>
    statusCode == 403 && (detail.contains('Driver disabled') || detail.contains('Driver inactive') || detail.contains('Account disabled'));

/// The documents to act on now, the driver's own and his vehicle's: expired first, then the ones that expire soonest. The insurance
/// is left out: his manager renews it (18 December 2026).
List<NuqatiDocItem> nuqatiDocsDue(List<NuqatiDocItem> own, List<NuqatiDocItem>? vehicle) {
  final due = [...own, ...?vehicle].where((item) => item.driverScans && (item.status == 'expired' || item.status == 'expiring')).toList();
  due.sort((a, b) => (a.daysLeft ?? 0).compareTo(b.daysLeft ?? 0));
  return due;
}

/// The reminder on Home while a document is expired or about to expire (the company's reminder days). A tap opens "My digital documents".
class NuqatiDocumentReminder extends StatelessWidget {
  const NuqatiDocumentReminder({super.key, required this.language, required this.items, required this.onTap});
  final String language;
  final List<NuqatiDocItem> items;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    if (items.isEmpty) return const SizedBox.shrink();
    final first = items.first;
    final color = nuqatiDocStatusColor(first.status);
    final more = items.length - 1;
    return Material(
      color: color.withOpacity(.12),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14), side: BorderSide(color: color.withOpacity(.7))),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
          child: Row(children: [
            Icon(Icons.assignment_late_outlined, color: color, size: 26),
            const SizedBox(width: 12),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                Text('${nuqatiDocKindName(first.kind, language)}: ${nuqatiDocStatusText(first, language)}',
                    maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 14)),
                const SizedBox(height: 2),
                Text(
                    more > 0
                        ? _pick(language, 'and $more more. Tap to open My digital documents.', 'و$more غيرها. اضغط لفتح وثائقي الرقمية.', 'اور $more مزید۔ میری ڈیجیٹل دستاویزات کھولنے کے لیے دبائیں۔')
                        : _pick(language, 'Tap to open My digital documents.', 'اضغط لفتح وثائقي الرقمية.', 'میری ڈیجیٹل دستاویزات کھولنے کے لیے دبائیں۔'),
                    style: const TextStyle(color: Colors.white70, fontSize: 12)),
              ]),
            ),
            const Icon(Icons.chevron_right, color: Colors.white54),
          ]),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// The polite box (December 2026)
// ---------------------------------------------------------------------------------------------------------------------

/// Shown in place of a part of a screen that failed to draw, instead of Flutter's grey or red box. English and Arabic together,
/// because it can appear anywhere, before the driver's language is known. [reference] is what support looks the report up by.
class NuqatiPoliteErrorBox extends StatelessWidget {
  const NuqatiPoliteErrorBox({super.key, this.reference});

  final String? reference;

  static const TextStyle _style = TextStyle(color: Colors.white, fontSize: 13.5, height: 1.35, fontWeight: FontWeight.w600, decoration: TextDecoration.none);

  @override
  Widget build(BuildContext context) => Directionality(
        textDirection: TextDirection.ltr,
        child: Container(
          key: const Key('polite-error-box'),
          color: const Color(0xff0b1c30),
          alignment: Alignment.center,
          padding: const EdgeInsets.all(14),
          child: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              const Icon(Icons.build_circle_outlined, color: Color(0xffa8d941), size: 30),
              const SizedBox(height: 8),
              const Text('Sorry, this part could not be shown. Our support team has been told.', textAlign: TextAlign.center, style: _style),
              const SizedBox(height: 4),
              const Text('عذراً، تعذر عرض هذا الجزء. تم إبلاغ فريق الدعم.', textAlign: TextAlign.center, textDirection: TextDirection.rtl, style: _style),
              if (reference != null) ...[
                const SizedBox(height: 6),
                Text('Reference · المرجع: $reference', key: const Key('polite-error-reference'), textAlign: TextAlign.center, style: _style.copyWith(color: const Color(0xffa8d941))),
              ],
            ]),
          ),
        ),
      );
}

/// The driving-hours line above the Driving page's gauge: "Break in 25 min", red once the break is due. One line, scaled down to fit,
/// so it never pushes the board off a small phone (driver_app/test/driving_board_test.dart).
class NuqatiBreakLine extends StatelessWidget {
  const NuqatiBreakLine({super.key, required this.text, required this.due});

  final String text;
  final bool due;

  @override
  Widget build(BuildContext context) {
    final color = due ? const Color(0xffff8a80) : const Color(0xffa8d941);
    return Semantics(
      liveRegion: true,
      label: text,
      child: Container(
        key: const Key('break-line'),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
        decoration: BoxDecoration(
          color: due ? const Color(0x33c4453b) : const Color(0x22a8d941),
          borderRadius: BorderRadius.circular(999),
          border: Border.all(color: color.withOpacity(.7)),
        ),
        child: Row(mainAxisSize: MainAxisSize.min, mainAxisAlignment: MainAxisAlignment.center, children: [
          Icon(due ? Icons.coffee : Icons.timer_outlined, size: 18, color: color),
          const SizedBox(width: 8),
          Flexible(
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(text, maxLines: 1, style: TextStyle(color: color, fontSize: 15, fontWeight: FontWeight.w800)),
            ),
          ),
        ]),
      ),
    );
  }
}

/// "Are you OK?" after a possible crash (driver_app main.dart askAreYouOk): two big buttons and a countdown. When the countdown ends
/// the answer is "no_answer" and the company's managers are alerted. Closes with "ok", "help" or "no_answer".
class NuqatiAreYouOk extends StatefulWidget {
  const NuqatiAreYouOk({super.key, required this.seconds, required this.language});

  final int seconds;
  final String language;

  @override
  State<NuqatiAreYouOk> createState() => _NuqatiAreYouOkState();
}

class _NuqatiAreYouOkState extends State<NuqatiAreYouOk> {
  late int left = widget.seconds;
  Timer? _timer;

  String _t(String en, String ar, String ur) => widget.language == 'ar' ? ar : widget.language == 'ur' ? ur : en;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (!mounted) return;
      if (left <= 1) {
        _timer?.cancel();
        Navigator.of(context).pop('no_answer');
        return;
      }
      setState(() => left -= 1);
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Widget _button(String key, String text, Color color, IconData icon) => SizedBox(
        width: double.infinity,
        child: FilledButton.icon(
          key: Key('crash-$key'),
          style: FilledButton.styleFrom(backgroundColor: color, foregroundColor: Colors.white, minimumSize: const Size.fromHeight(56)),
          onPressed: () {
            _timer?.cancel();
            Navigator.of(context).pop(key);
          },
          icon: Icon(icon),
          label: FittedBox(fit: BoxFit.scaleDown, child: Text(text, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800))),
        ),
      );

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      child: AlertDialog(
        key: const Key('crash-check'),
        backgroundColor: const Color(0xff0b1c30),
        title: Text(_t('Are you OK?', 'هل أنت بخير؟', 'کیا آپ ٹھیک ہیں؟'),
            textAlign: TextAlign.center, style: const TextStyle(color: Colors.white, fontSize: 24, fontWeight: FontWeight.w900)),
        content: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text(_t('The phone felt a hard impact and the vehicle stopped.', 'رصد الهاتف صدمة قوية وتوقفت المركبة.', 'فون نے زوردار جھٹکا محسوس کیا اور گاڑی رک گئی۔'),
                textAlign: TextAlign.center, style: const TextStyle(color: Colors.white70, fontSize: 15)),
            const SizedBox(height: 14),
            Text('$left', key: const Key('crash-countdown'), style: const TextStyle(color: Color(0xffff8a80), fontSize: 44, fontWeight: FontWeight.w900)),
            Text(_t('Your company will be alerted when the time runs out.', 'سيتم تنبيه شركتك عند انتهاء الوقت.', 'وقت ختم ہونے پر آپ کی کمپنی کو اطلاع دی جائے گی۔'),
                textAlign: TextAlign.center, style: const TextStyle(color: Colors.white60, fontSize: 13)),
            const SizedBox(height: 16),
            _button('ok', _t("I'm OK", 'أنا بخير', 'میں ٹھیک ہوں'), const Color(0xff2e7d32), Icons.check_circle),
            const SizedBox(height: 10),
            _button('help', _t('Call for help', 'اطلب المساعدة', 'مدد طلب کریں'), const Color(0xffc4453b), Icons.sos),
          ]),
        ),
      ),
    );
  }
}

/// The road's own speed limit on the phone (December 2026), the same rule as the server (backend/app/road_speed_logic.py):
/// road pieces of the grid cells round the driver come from /api/v1/mobile/road-speed/cells with the company's numbers; a point is
/// matched to the roads within 30 m whose direction agrees with the travel direction, the nearest wins (one no more than 8 m further is
/// a tie the GPS cannot settle: the higher limit; a service road beside a highway, 16 December 2026); no road matched means
/// unknown: no limit shown, and the company's general speed applies (23 December 2026, the owner; before, a 30 street).
/// Since 15 December 2026 the roads follow the map's colours: highway (dark yellow) 110, trunk (less dark) 80, main (yellow) 60,
/// white streets 60 when divided (one way, with one going the other way beside it), 40 one way alone, 30 both ways (the company's numbers).
/// Category 6 marks a divided street in the road data.
class NuqatiRoadLimits {
  static const double cellSize = 0.01;
  static const int residential = 1, main = 2, highway = 3, street = 4, trunk = 5, divided = 6, intercity = 7, ramp = 8, loop = 9;   // 17 Dec 2026: 7 between cities, 8/9 turns
  final Map<String, List<List<double>>> _cells = {};
  final List<String> _order = [];
  Map<String, dynamic> rules = const {};
  String vehicleClass = 'LV';
  int version = 0;
  double matchM = 30, nearMainM = 100, maxAccuracyM = 25, tieM = 8;

  static String cellKey(int y, int x) => '$y:$x';
  static List<String> around(double lat, double lon) {
    final cy = (lat / cellSize).floor(), cx = (lon / cellSize).floor();
    return [for (var dy = -1; dy <= 1; dy++) for (var dx = -1; dx <= 1; dx++) cellKey(cy + dy, cx + dx)];
  }

  /// The cells round a point that the phone does not have yet.
  List<String> missing(double lat, double lon) => around(lat, lon).where((k) => !_cells.containsKey(k)).toList();

  int _n(String key, int fallback) => (rules[key] is num) ? (rules[key] as num).toInt() : fallback;
  /// The vehicle's category (the owner, 15 December 2026): light vehicles, heavy vehicles (medium trucks with them), buses,
  /// motorcycles; each has its own number for every road colour and its own margin and time.
  String get group => const {'HV': 'hv', 'MT': 'hv', 'BU': 'bu', 'MC': 'mc'}[vehicleClass] ?? 'lv';
  static const Map<String, Map<String, int>> groupRoads = {
    'lv': {'intercity': 120, 'highway': 110, 'trunk': 80, 'main': 60, 'ramp': 60, 'loop': 40, 'divided': 60, 'oneway': 40, 'street': 30},
    'hv': {'intercity': 80, 'highway': 80, 'trunk': 80, 'main': 60, 'ramp': 60, 'loop': 40, 'divided': 60, 'oneway': 40, 'street': 30},
    'bu': {'intercity': 100, 'highway': 100, 'trunk': 80, 'main': 60, 'ramp': 60, 'loop': 40, 'divided': 60, 'oneway': 40, 'street': 30},
    'mc': {'intercity': 120, 'highway': 110, 'trunk': 80, 'main': 60, 'ramp': 60, 'loop': 40, 'divided': 60, 'oneway': 40, 'street': 30},
  };
  int get marginKmh => _n('${group}_margin_kmh', 10);
  int get holdSeconds => _n('${group}_hold_seconds', 10);

  /// The company's setting: 'on' (a stretch costs points like any speeding) or 'trial' (counted and warned, no points).
  String mode = 'trial';

  /// Takes the server's answer: the company's numbers, and the pieces of the cells asked for (at most 60 cells kept).
  void apply(Map<String, dynamic> answer) {
    final v = (answer['version'] as num?)?.toInt() ?? 0;
    if (v != version) { _cells.clear(); _order.clear(); version = v; }
    if (answer['rules'] is Map) rules = Map<String, dynamic>.from(answer['rules'] as Map);
    vehicleClass = answer['vehicle_class']?.toString() ?? 'LV';
    mode = answer['mode'] == 'on' ? 'on' : 'trial';
    matchM = (answer['match_m'] as num?)?.toDouble() ?? 30;
    tieM = (answer['tie_m'] as num?)?.toDouble() ?? 8;
    nearMainM = (answer['near_main_m'] as num?)?.toDouble() ?? 100;
    maxAccuracyM = (answer['max_accuracy_m'] as num?)?.toDouble() ?? 25;
    final cells = answer['cells'];
    if (cells is Map) {
      cells.forEach((key, pieces) {
        final list = <List<double>>[];
        if (pieces is List) {
          for (final p in pieces) {
            if (p is List && p.length == 7 && p.every((e) => e is num)) list.add([for (final e in p) (e as num).toDouble()]);
          }
        }
        _cells[key.toString()] = list;
        _order.remove(key.toString());
        _order.add(key.toString());
      });
    }
    while (_order.length > 60) { _cells.remove(_order.removeAt(0)); }
  }

  static bool yellow(int category) => category == main || category == highway || category == trunk || category == intercity || category == ramp || category == loop;

  /// The road's colour: the yellow roads, then the white ones by their arrows (as the server's class_of).
  static String roadClass(int category, bool oneWay) => category == intercity ? 'intercity' : category == ramp ? 'ramp' : category == loop ? 'loop' : category == highway ? 'highway' : category == trunk ? 'trunk'
      : category == main ? 'main' : category == divided ? 'divided' : oneWay ? 'oneway' : 'street';

  /// The company's number for the road's colour and the vehicle's category; map speed signs are not used.
  int limitFor(int category, int sign, [bool oneWay = false]) {
    final road = roadClass(category, oneWay);
    return _n('${group}_${road}_kmh', groupRoads[group]![road]!);
  }

  static List<double> _xy(double lat0, double lat, double lon) => [lon * 111320.0 * math.cos(lat0 * math.pi / 180), lat * 110540.0];

  static double distanceTo(double lat, double lon, List<double> p) {
    final pt = _xy(lat, lat, lon), a = _xy(lat, p[3], p[4]), b = _xy(lat, p[5], p[6]);
    final dx = b[0] - a[0], dy = b[1] - a[1], len2 = dx * dx + dy * dy;
    final t = len2 == 0 ? 0.0 : (((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / len2).clamp(0.0, 1.0);
    return math.sqrt(math.pow(pt[0] - (a[0] + t * dx), 2) + math.pow(pt[1] - (a[1] + t * dy), 2));
  }

  static double bearing(double lat1, double lon1, double lat2, double lon2) {
    final a = _xy(lat1, lat1, lon1), b = _xy(lat1, lat2, lon2);
    return (math.atan2(b[0] - a[0], b[1] - a[1]) * 180 / math.pi) % 360;
  }

  static double _angle(double a, double b) { final d = (a - b).abs() % 360; return d > 180 ? 360 - d : d; }

  static bool agrees(double? heading, List<double> p) {
    if (heading == null) return true;
    final along = bearing(p[3], p[4], p[5], p[6]), d = _angle(heading, along);
    return p[2] == 1 ? d <= 45 : (d <= 45 || d >= 135);
  }

  /// Whether the road the last limitAt() matched is a turn (a ramp or a loop of a yellow road), for the driver's reminder on entering it.
  bool lastWasTurn = false;

  /// The limit at a point, or null when it cannot be told (cells not loaded, a poor fix, or a poor match next to a main road).
  int? limitAt(double lat, double lon, double? heading, double accuracyM) {
    lastWasTurn = false;
    if (accuracyM <= 0 || accuracyM > maxAccuracyM) return null;
    final keys = around(lat, lon);
    if (keys.any((k) => !_cells.containsKey(k))) return null;
    final found = <List<double>>[];   // [metres, limit, 1 for a turn]
    for (final k in keys) {
      for (final p in _cells[k]!) {
        final far = distanceTo(lat, lon, p);
        final cat = p[0].toInt();
        if (far <= matchM && agrees(heading, p)) found.add([far, limitFor(cat, p[1].toInt(), p[2] == 1).toDouble(), cat == ramp || cat == loop ? 1 : 0]);
      }
    }
    if (found.isNotEmpty) {
      final nearest = found.map((f) => f[0]).reduce(math.min);
      final best = found.where((f) => f[0] <= nearest + tieM).reduce((a, b) => b[1] > a[1] ? b : a);
      lastWasTurn = best[2] == 1;
      return best[1].toInt();
    }
    return null;   // no road here on the map (23 December 2026: no longer a 30 street): the company's general speed applies
  }
}

/// A reminder on entering a slower road or a turn (the owner, 23 December 2026): "I was on a 110 road and entered an 80 road:
/// please slow down, the speed on this road is 80. A turn: please slow down to 60." Optional, chosen on the dashboard with the
/// in-vehicle alerts (kind road_limit_change). Not a violation and never a score.
///
/// The driver is on a new road once its limit has been read for [settleSeconds] in a row, so a GPS jump to the road beside him
/// says nothing. He is reminded when the new limit is lower than the road he was on and he is still faster than it; a driver who
/// has already slowed down hears nothing, and neither does one entering a faster road. At most one reminder in [quietSeconds].
class NuqatiRoadEntry {
  const NuqatiRoadEntry(this.limitKmh, this.turn);
  final int limitKmh;
  final bool turn;
}

class NuqatiRoadEntryWatch {
  static const int settleSeconds = 3, quietSeconds = 15;
  int? _road, _next;
  bool _nextTurn = false;
  DateTime? _nextSince, _said;

  void reset() { _road = null; _next = null; _nextSince = null; _said = null; }

  /// Told at every reading: the road's limit now (null when it cannot be told), whether it is a turn, and the speed.
  NuqatiRoadEntry? check(int? limitKmh, bool turn, double speedKmh, DateTime now) {
    if (limitKmh == null || limitKmh == _road) { _next = null; _nextSince = null; return null; }
    if (limitKmh != _next) { _next = limitKmh; _nextTurn = turn; _nextSince = now; }
    if (now.difference(_nextSince!).inSeconds < settleSeconds) return null;
    final before = _road;
    _road = limitKmh; _next = null; _nextSince = null;
    if (before == null || limitKmh >= before || speedKmh <= limitKmh) return null;
    if (_said != null && now.difference(_said!).inSeconds < quietSeconds) return null;
    _said = now;
    return NuqatiRoadEntry(limitKmh, _nextTurn);
  }
}

// ---- Emergency numbers (21 December 2026) ----------------------------------------------------------------------------------
// A red button in the title bar, on every page of a signed-in driver or passenger, opens a sheet with the country's emergency numbers
// (the list is nuqatiEmergencyNumbers in nuqati_driver_help.dart; main.dart turns it into [NuqatiEmergencyLine]s). It takes no room
// on the home screen. A press on a line gives the number to the phone's dialer; the driver presses call himself.

/// One line of the sheet: who answers, when to call them, and the number.
class NuqatiEmergencyLine {
  const NuqatiEmergencyLine({required this.kind, required this.name, required this.number, this.note = ''});
  final String kind, name, number, note;
}

IconData nuqatiEmergencyIcon(String kind) => switch (kind) {
      'unified' => Icons.sos,
      'police' => Icons.local_police_outlined,
      'ambulance' => Icons.medical_services_outlined,
      'civil_defence' => Icons.local_fire_department_outlined,
      'traffic' => Icons.car_crash_outlined,
      'road_security' => Icons.add_road,
      'najm' => Icons.description_outlined,
      'office' => Icons.support_agent,
      _ => Icons.call,
    };

String nuqatiEmergencyTitle(String language) => _pick(language, 'Emergency numbers', 'أرقام الطوارئ', 'ایمرجنسی نمبر');

/// The button in the title bar.
class NuqatiEmergencyButton extends StatelessWidget {
  const NuqatiEmergencyButton({super.key, required this.language, required this.onPressed});
  final String language;
  final VoidCallback onPressed;

  static const Color red = Color(0xffef4444);

  @override
  Widget build(BuildContext context) => IconButton(
        tooltip: nuqatiEmergencyTitle(language),
        onPressed: onPressed,
        icon: Container(
          width: 34,
          height: 34,
          decoration: const BoxDecoration(shape: BoxShape.circle, color: red),
          child: const Icon(Icons.emergency, color: Colors.white, size: 20),
        ),
      );
}

/// The sheet's content. [onCall] gets the line that was pressed; the caller closes the sheet and opens the dialer.
class NuqatiEmergencySheet extends StatelessWidget {
  const NuqatiEmergencySheet({super.key, required this.language, required this.lines, required this.onCall});
  final String language;
  final List<NuqatiEmergencyLine> lines;
  final ValueChanged<NuqatiEmergencyLine> onCall;

  @override
  Widget build(BuildContext context) {
    final screen = NuqatiScreen.of(context);
    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(16, screen.fit(14), 16, screen.fit(12)),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Row(children: [
            const Icon(Icons.emergency, color: NuqatiEmergencyButton.red, size: 22),
            const SizedBox(width: 10),
            Expanded(child: Text(nuqatiEmergencyTitle(language), maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800))),
          ]),
          const SizedBox(height: 4),
          Text(_pick(language, 'Stop somewhere safe first. Press a number, then press call on your phone.', 'توقّف في مكان آمن أولاً. اضغط الرقم ثم اضغط اتصال في جوالك.', 'پہلے کسی محفوظ جگہ رکیں۔ نمبر دبائیں، پھر اپنے فون پر کال دبائیں۔'),
              style: const TextStyle(color: Colors.white70, fontSize: 12.5)),
          SizedBox(height: screen.fit(8)),
          Flexible(
            child: ListView.separated(
              shrinkWrap: true,
              itemCount: lines.length,
              separatorBuilder: (_, __) => const Divider(height: 1, color: Colors.white12),
              itemBuilder: (context, index) => _line(context, lines[index], screen),
            ),
          ),
        ]),
      ),
    );
  }

  Widget _line(BuildContext context, NuqatiEmergencyLine line, NuqatiScreen screen) {
    final office = line.kind == 'office';
    final accent = office ? const Color(0xffa8d941) : NuqatiEmergencyButton.red;
    final chip = screen.fit(40);
    return Semantics(
      button: true,
      label: '${line.name} ${line.number}',
      child: ExcludeSemantics(
        child: InkWell(
          key: Key('emergency-${line.kind}'),
          onTap: () => onCall(line),
          borderRadius: BorderRadius.circular(14),
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: screen.fit(58)),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              // the number takes at most about a third of the row, so the name keeps its room on the narrowest phone
              child: LayoutBuilder(builder: (context, row) => Row(children: [
                Container(width: chip, height: chip, decoration: BoxDecoration(shape: BoxShape.circle, color: accent.withOpacity(0.16)), child: Icon(nuqatiEmergencyIcon(line.kind), size: chip * 0.54, color: accent)),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                    Text(line.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w800)),
                    if (line.note.isNotEmpty) Text(line.note, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white60, fontSize: 12)),
                  ]),
                ),
                const SizedBox(width: 10),
                // a phone number reads left to right in every language
                ConstrainedBox(
                  constraints: BoxConstraints(maxWidth: math.min(132, row.maxWidth * 0.36)),
                  child: FittedBox(fit: BoxFit.scaleDown, child: Text(line.number, textDirection: TextDirection.ltr, maxLines: 1, style: TextStyle(color: accent, fontSize: 21, fontWeight: FontWeight.w900, letterSpacing: .5))),
                ),
                const SizedBox(width: 8),
                Icon(Icons.call, color: accent, size: 20),
              ])),
            ),
          ),
        ),
      ),
    );
  }
}

/// The Al-Riadah Solutions emblem (the winged piston) drawn with code, as [NuqatiMark] is.
///
/// It is not a picture: no box, no edge and no blur at any size, and whatever is behind it shows between the feathers. The wing was
/// traced once from the emblem on al-riadah.sa (assets/img/logo-emblem.png) and is mirrored for the other side; the piston is drawn from
/// plain shapes. The same paths are in ops/brand/solutions-emblem.svg. With [tone] every light part is drawn in that one colour and the
/// dark outline is left out, which is how the background watermark uses it; without it the emblem has its own colours.
class NuqatiSolutionsEmblem extends StatelessWidget {
  const NuqatiSolutionsEmblem({super.key, required this.width, this.tone});

  /// The emblem is 600 wide for 230 high.
  final double width;
  final Color? tone;

  @override
  Widget build(BuildContext context) => Semantics(
        label: 'Al-Riadah Solutions',
        image: true,
        child: ExcludeSemantics(
          child: SizedBox(
            width: width,
            height: width * NuqatiSolutionsEmblemPainter.designHeight / NuqatiSolutionsEmblemPainter.designWidth,
            child: CustomPaint(painter: NuqatiSolutionsEmblemPainter(tone: tone)),
          ),
        ),
      );
}

/// The emblem as part of a page's background, the way al-riadah.sa shows it behind its sections: one colour, very faint, wider than the
/// screen so the wing tips run off both sides, and a little below the middle. It takes no touches and is not read out.
class NuqatiSolutionsBackdrop extends StatelessWidget {
  const NuqatiSolutionsBackdrop({super.key, this.color = const Color(0xffa8d941), this.opacity = 0.08});

  final Color color;
  final double opacity;

  @override
  Widget build(BuildContext context) => IgnorePointer(
        child: ExcludeSemantics(
          child: LayoutBuilder(builder: (context, box) {
            if (!box.hasBoundedWidth || !box.hasBoundedHeight) return const SizedBox.shrink();
            final width = box.maxWidth * 1.3;
            final height = width * NuqatiSolutionsEmblemPainter.designHeight / NuqatiSolutionsEmblemPainter.designWidth;
            return ClipRect(
              child: Stack(clipBehavior: Clip.hardEdge, children: [
                Positioned(
                  left: (box.maxWidth - width) / 2,
                  top: box.maxHeight * 0.6 - height / 2,
                  width: width,
                  height: height,
                  child: RepaintBoundary(child: CustomPaint(painter: NuqatiSolutionsEmblemPainter(tone: color.withValues(alpha: opacity)))),
                ),
              ]),
            );
          }),
        ),
      );
}

class NuqatiSolutionsEmblemPainter extends CustomPainter {
  const NuqatiSolutionsEmblemPainter({this.tone});

  final Color? tone;

  static const double designWidth = 600, designHeight = 230;
  static const Color outline = Color(0xff243240), lime = Color(0xffc7e44a), grey = Color(0xff62707a), white = Color(0xfff2f2f2);

  // One wing (the left one); the right one is the same path mirrored.
  static const String wingBodyData = 'M194.6 219.7C194.0 219.6 192.7 219.2 191.7 218.9C190.5 218.5 188.8 218.2 187.0 218.0C185.1 217.8 183.5 217.5 181.9 217.0C179.7 216.2 179.4 216.2 174.0 216.0C168.5 215.8 168.3 215.8 166.0 215.0C164.0 214.3 163.1 214.2 160.0 214.0C156.9 213.8 156.0 213.7 154.0 213.0L151.6 212.2L143.0 212.0C133.5 211.8 133.7 211.9 130.0 210.0C129.0 209.5 125.6 208.2 122.5 207.2C117.5 205.4 116.7 205.1 114.5 203.7C113.2 202.8 111.0 201.5 109.6 200.8C108.2 200.0 106.2 198.9 105.3 198.2C104.4 197.5 102.9 196.5 102.0 196.0C101.1 195.5 98.8 193.7 97.0 192.0C95.2 190.3 92.9 188.5 92.0 188.0C91.1 187.5 89.2 186.1 87.9 184.9C85.6 182.9 84.8 182.5 78.2 179.1C74.0 177.0 70.1 174.8 68.7 173.8C67.4 172.9 65.6 171.7 64.9 171.3C64.0 170.7 60.4 167.3 55.6 162.5C47.1 154.0 47.2 154.1 45.9 151.8C45.4 150.9 44.2 149.4 43.3 148.3C38.6 142.7 40.2 141.9 49.8 144.9C51.2 145.3 53.3 145.8 54.4 145.8C55.5 145.9 57.2 146.2 58.1 146.4C59.9 146.7 60.8 146.6 60.8 145.9C60.8 145.4 60.2 145.0 57.2 143.1C55.8 142.1 53.5 140.4 52.1 139.1C50.8 137.9 49.0 136.6 48.1 136.1C47.3 135.6 45.9 134.7 45.0 134.0C44.1 133.3 42.6 132.4 41.8 131.9C39.0 130.2 29.7 121.0 28.1 118.1C27.5 117.2 26.1 115.3 25.0 114.0C23.9 112.7 22.5 110.9 22.0 110.0C21.5 109.1 20.5 107.6 19.7 106.6C16.4 102.1 11.7 91.1 9.3 82.4C8.0 77.8 10.4 76.8 15.1 80.1C15.9 80.7 17.4 81.6 18.2 82.1C19.1 82.7 20.7 83.9 21.8 84.8C24.6 87.2 26.1 87.8 30.9 88.6C32.2 88.8 32.9 88.3 32.5 87.4C31.8 86.2 28.8 82.9 27.4 81.8C23.3 78.7 19.7 75.0 18.0 72.0C17.5 71.1 16.1 69.2 14.9 67.9C11.7 64.2 4.8 50.6 4.1 46.6C3.9 45.2 3.2 42.9 2.6 41.4C2.0 39.9 1.5 38.4 1.4 38.1C1.3 37.8 0.9 37.3 0.6 37.0L-0.0 36.6L0.0 23.0L0.0 9.5L0.6 8.9C0.9 8.6 1.4 7.8 1.6 7.1C2.6 3.9 5.1 3.8 7.2 6.9C7.7 7.7 8.8 9.3 9.7 10.5C10.6 11.7 11.7 13.4 12.2 14.3C13.8 17.0 23.1 26.3 25.9 27.9C26.8 28.5 28.7 29.9 30.0 31.0C31.3 32.1 33.1 33.5 34.0 34.0C34.9 34.5 36.4 35.5 37.4 36.3C41.0 38.9 53.3 44.8 59.7 46.9C62.8 47.9 66.7 49.4 68.2 50.1C77.6 54.5 81.5 53.9 79.0 48.4C77.4 45.0 79.1 44.9 86.2 48.1C88.5 49.2 89.8 49.6 92.0 50.0C94.3 50.4 95.5 50.8 98.0 52.0C100.5 53.2 101.7 53.6 104.0 54.0C105.5 54.3 107.3 54.7 108.0 55.0C108.7 55.3 110.4 55.7 111.8 56.0C113.2 56.2 116.6 57.2 119.3 58.1C123.5 59.5 124.7 59.8 127.0 60.0C128.9 60.2 130.5 60.5 132.1 61.0C134.0 61.7 135.0 61.8 138.0 62.0C141.1 62.2 141.9 62.3 144.0 63.0L146.4 63.9L159.0 64.0L171.6 64.1L173.9 64.9C175.5 65.5 177.1 65.8 179.0 66.0C186.3 66.7 199.5 72.8 202.4 76.8C202.9 77.5 204.1 79.0 205.0 80.0C207.1 82.4 207.0 82.2 208.5 86.7C209.7 90.2 209.8 90.5 210.0 94.0L210.2 97.6L212.6 104.9C216.1 115.2 217.7 118.4 221.8 122.7C230.7 132.1 239.7 140.6 241.9 141.9C242.8 142.5 244.7 143.9 246.1 145.1C248.0 146.7 249.4 147.6 252.1 149.0C259.6 152.9 259.9 153.6 259.9 165.2L259.9 173.6L258.1 178.9C257.1 181.8 256.1 185.2 255.9 186.6C255.4 189.6 252.6 195.4 249.8 199.3C248.9 200.6 247.7 202.4 247.2 203.1C246.0 205.2 240.3 210.7 238.1 211.9C237.2 212.5 235.6 213.5 234.6 214.3C231.9 216.2 229.3 217.4 226.2 218.0C224.7 218.3 222.6 218.8 221.5 219.2L219.6 219.9L207.6 219.9C201.0 219.9 195.1 219.9 194.6 219.7Z';
  static const String wingLimeData = 'M203.5 213.8C203.0 213.8 202.0 213.7 201.3 213.6C198.1 213.3 198.1 211.7 201.4 210.2C202.4 209.7 204.3 208.5 205.5 207.6C206.8 206.7 207.9 206.0 208.0 206.0C208.1 206.0 209.4 205.1 211.0 204.1C212.5 203.0 214.4 201.7 215.1 201.2C217.2 200.0 222.7 194.3 223.9 192.1C224.5 191.1 226.4 188.8 228.1 186.9L231.3 183.4L234.1 177.7C237.3 171.3 237.6 170.4 236.8 168.6C235.9 166.6 228.9 159.7 226.0 158.0C224.8 157.3 222.7 155.5 219.3 152.3C216.7 149.7 213.9 147.3 213.2 146.8C212.6 146.4 211.4 145.6 210.7 145.2C208.8 143.9 195.8 130.9 194.8 129.2C194.3 128.4 193.1 126.6 192.2 125.3C189.1 120.9 182.7 107.7 182.1 104.6C181.3 100.0 177.9 94.6 174.0 92.0C172.6 91.1 170.2 89.2 168.6 87.7C167.0 86.2 165.0 84.6 164.0 84.0C163.1 83.5 161.3 82.1 159.9 80.9C157.9 79.2 156.6 78.4 153.2 76.6C147.1 73.4 145.4 71.7 147.4 70.8C149.9 69.7 166.4 69.7 169.5 70.8C170.6 71.2 172.6 71.7 173.9 72.0C177.0 72.6 189.6 76.7 191.9 78.0C198.2 81.3 201.7 87.2 202.0 95.0L202.2 99.6L203.6 103.8C205.2 108.7 209.6 117.7 211.7 120.6C212.5 121.6 213.5 123.1 214.0 124.0C214.5 124.9 215.8 126.7 216.9 127.9C218.0 129.2 219.4 130.8 219.9 131.6C220.5 132.4 221.6 133.5 222.4 134.1C223.2 134.6 226.2 137.3 229.0 140.0C232.5 143.3 234.8 145.3 235.9 145.9C236.9 146.5 238.7 147.9 240.0 149.0C241.3 150.1 243.2 151.5 244.1 152.1C250.6 155.8 252.9 160.5 251.0 166.1C250.2 168.3 250.2 168.6 250.0 174.0L249.8 179.6L248.4 183.9C245.3 193.1 243.5 195.7 234.5 204.3C230.7 208.0 225.0 211.1 220.6 211.9C219.2 212.1 217.1 212.7 215.9 213.1C213.7 213.8 207.0 214.2 203.5 213.8ZM167.7 207.8C163.6 207.0 164.1 205.3 169.2 202.4C170.4 201.7 172.1 200.6 173.0 200.0C173.9 199.3 175.3 198.4 176.2 197.9C177.0 197.4 179.1 195.8 180.7 194.2C182.3 192.7 184.7 190.8 186.0 189.9C188.2 188.5 188.5 188.2 190.0 185.9C194.5 179.3 197.6 177.6 202.5 179.1C204.2 179.7 205.4 179.9 208.1 180.0C213.9 180.3 215.0 181.4 213.2 185.0C212.3 186.8 203.4 195.8 201.1 197.2C200.4 197.7 198.7 198.8 197.5 199.7C193.9 202.2 192.5 202.8 184.9 205.4L177.6 207.8L173.2 207.9C170.8 207.9 168.4 207.9 167.7 207.8ZM134.6 203.7C130.8 203.0 120.8 199.2 118.5 197.7C117.2 196.8 115.5 195.7 114.6 195.2C110.1 192.7 109.9 191.0 114.0 190.1C115.0 189.9 119.0 188.7 122.9 187.4L130.0 185.0L149.2 175.4C159.7 170.1 169.2 165.3 170.2 164.8C172.9 163.3 174.0 163.4 176.5 165.5C177.1 166.0 179.5 167.6 181.8 169.1C188.3 173.5 188.9 174.3 187.7 176.6C187.0 178.2 177.2 188.0 175.2 189.2C174.4 189.7 172.5 191.0 171.0 192.1C169.4 193.1 168.1 194.0 168.0 194.0C167.9 194.0 166.7 194.8 165.5 195.7C162.5 197.8 160.1 199.1 157.3 199.9C156.1 200.3 153.7 201.2 152.0 202.0C147.9 203.9 139.6 204.7 134.6 203.7ZM108.6 181.7C108.0 181.6 106.7 181.2 105.7 180.9C104.5 180.5 102.8 180.2 101.0 180.0C94.4 179.4 77.8 171.9 72.1 167.1C70.8 166.0 68.9 164.5 67.9 164.0C59.6 159.0 58.4 152.6 66.3 155.2L68.4 155.9L79.0 155.9L89.6 155.9L92.0 155.0C94.3 154.2 94.4 154.2 100.0 154.0C105.5 153.8 105.7 153.8 108.0 153.0C110.0 152.3 110.9 152.2 114.0 152.0C117.0 151.8 118.0 151.7 119.9 151.0C121.2 150.6 123.1 150.1 124.1 150.0C125.1 149.8 126.9 149.4 128.1 149.0C129.3 148.6 131.1 148.1 132.1 148.0C133.1 147.8 134.7 147.4 135.8 147.1C139.8 145.7 143.6 146.9 148.0 150.9C148.9 151.8 151.0 153.3 152.6 154.4C158.5 158.3 159.6 160.0 157.3 162.0C155.8 163.3 132.6 174.8 129.1 176.0C127.4 176.5 124.1 178.0 121.6 179.2C116.0 182.0 112.8 182.6 108.6 181.7ZM207.6 173.8C204.8 173.1 204.6 171.4 206.8 167.8C212.0 159.5 214.0 159.0 219.5 164.7C223.9 169.1 224.2 171.5 220.6 173.2C219.3 173.9 209.7 174.3 207.6 173.8ZM191.9 168.8C188.5 167.6 181.5 161.7 181.5 160.1C181.5 156.2 199.4 147.0 203.2 149.0C207.5 151.2 206.9 155.1 201.2 161.8C200.1 163.1 198.7 164.9 198.1 165.8C196.0 169.0 194.6 169.7 191.9 168.8ZM165.0 155.2C164.7 155.1 163.7 154.5 162.7 153.8C161.7 153.1 159.9 151.9 158.8 151.2C150.8 145.9 151.0 144.5 159.6 144.0L163.6 143.8L170.5 141.5C175.8 139.8 178.4 138.7 181.9 137.1C187.2 134.5 188.1 134.3 190.1 135.6C195.1 138.7 193.2 142.1 184.1 147.0C182.2 147.9 179.9 149.4 178.8 150.1C173.8 153.8 167.3 156.2 165.0 155.2ZM89.8 146.9C89.1 146.7 87.5 146.3 86.1 146.0C78.5 144.6 62.5 138.0 57.5 134.3C56.6 133.7 55.3 132.8 54.5 132.3C53.7 131.9 52.1 130.8 50.8 129.9C49.4 129.0 47.7 127.8 47.0 127.3C44.1 125.5 33.6 114.7 32.1 112.1C31.5 111.2 30.1 109.2 28.9 107.9C26.5 105.1 23.1 98.9 22.8 96.8C22.6 94.8 24.2 94.5 27.5 95.9C31.2 97.5 37.5 99.5 40.0 100.0C42.3 100.4 48.2 102.3 49.5 103.0C49.8 103.2 51.4 104.5 53.0 106.0C54.6 107.4 56.6 109.1 57.5 109.6C58.4 110.2 60.0 111.2 61.1 112.0C63.7 113.9 73.9 119.1 76.3 119.7C77.3 120.0 79.0 120.6 80.1 121.0C86.0 123.1 88.5 123.8 91.2 124.0C93.1 124.2 94.5 124.5 96.1 125.0L98.4 125.8L106.0 126.0L113.7 126.1L115.1 126.9C115.9 127.3 118.0 129.0 120.3 131.2C122.5 133.3 124.8 135.3 125.6 135.7C131.2 138.9 131.8 140.7 127.6 141.9C126.8 142.1 125.1 142.6 123.9 143.1C121.8 143.8 121.3 143.8 117.0 144.0C112.7 144.2 112.2 144.2 110.0 145.0C107.7 145.8 107.5 145.8 102.0 146.0C97.4 146.2 96.1 146.3 94.6 146.7C92.6 147.3 91.3 147.4 89.8 146.9ZM148.1 137.6C147.8 137.5 146.8 137.2 145.8 136.9C144.7 136.6 142.8 136.1 141.4 135.9C134.9 134.7 126.2 129.0 128.1 127.1C129.1 126.2 129.6 126.1 136.6 126.0L143.6 125.8L145.8 125.0C147.7 124.2 148.2 124.2 151.8 124.0C155.1 123.8 155.9 123.7 157.4 123.1C158.3 122.8 159.5 122.3 159.9 122.2C160.3 122.1 162.7 121.9 165.1 121.9C169.6 121.8 169.7 121.8 171.8 121.0C177.6 118.8 183.3 122.0 181.1 126.2C179.9 128.7 171.1 132.7 163.8 134.0C162.4 134.3 160.7 134.7 160.0 135.0C159.3 135.3 157.6 135.7 156.1 136.0C154.6 136.3 152.7 136.7 152.0 137.0C150.4 137.5 148.9 137.8 148.1 137.6ZM118.4 121.8C117.8 121.6 116.5 121.2 115.5 120.9C113.7 120.2 113.5 120.2 105.9 120.0L98.1 119.8L95.9 119.0C94.3 118.5 92.9 118.2 90.9 118.0C88.8 117.8 87.4 117.5 85.2 116.8C83.6 116.2 82.1 115.8 82.0 115.8C81.8 115.8 80.2 115.0 78.3 114.2C76.4 113.3 74.1 112.4 73.2 112.1C68.2 110.8 63.9 107.6 64.4 105.6C64.7 104.1 64.5 104.1 86.0 104.0L105.6 103.9L108.0 103.0L110.4 102.2L118.0 102.0L125.6 101.8L128.0 101.0L130.4 100.2L137.0 100.0L143.6 99.8L146.0 99.0C148.3 98.2 148.5 98.2 154.1 98.0C157.3 97.9 160.6 97.7 161.4 97.6C164.5 97.3 166.2 98.7 168.7 103.4C169.5 105.1 170.9 107.3 171.6 108.5C173.8 111.8 174.0 113.5 172.4 115.0C171.5 115.7 171.0 115.8 167.9 116.1C166.9 116.2 165.4 116.6 164.5 116.9C163.6 117.3 162.5 117.7 162.1 117.8C161.7 117.9 159.3 118.1 156.9 118.1C152.4 118.2 152.4 118.2 150.2 119.0L148.1 119.9L139.2 120.0L130.4 120.1L128.2 121.0C126.0 121.9 120.8 122.3 118.4 121.8ZM92.6 95.7C92.0 95.6 90.7 95.2 89.7 94.9C88.5 94.5 86.8 94.2 85.0 94.0C83.2 93.8 81.5 93.5 80.3 93.1C79.3 92.8 77.3 92.3 75.9 92.0C74.4 91.7 72.7 91.3 72.0 91.0C71.3 90.7 69.6 90.3 68.2 90.0C60.6 88.6 41.4 79.7 36.1 75.1C34.8 73.9 32.8 72.5 31.9 71.9C29.7 70.7 22.2 63.4 20.7 61.1C20.2 60.3 19.0 58.4 18.0 57.0C12.5 48.8 12.9 49.7 10.5 42.4C8.1 35.4 8.2 35.8 7.6 28.4C7.1 22.4 9.7 22.9 17.4 30.3C20.0 32.9 22.7 35.3 23.4 35.6C24.1 36.0 25.7 37.1 27.0 38.0C28.3 38.9 29.7 39.9 30.1 40.1C30.5 40.3 31.8 41.2 33.0 42.0C34.4 43.0 38.2 45.1 44.6 48.3L54.0 53.0L62.7 55.9C67.5 57.5 72.7 59.4 74.2 60.1C76.4 61.1 77.8 61.6 79.8 62.0C81.2 62.2 84.5 63.1 87.0 64.0C89.5 64.9 92.8 65.8 94.2 66.0C95.6 66.3 97.3 66.7 98.0 67.0C98.7 67.3 100.4 67.7 101.8 68.0C103.2 68.2 106.5 69.1 109.0 70.0C111.5 70.8 114.7 71.7 116.0 72.0C121.4 73.0 142.7 80.5 145.5 82.3C146.8 83.2 148.8 84.4 149.8 85.0C154.7 87.8 154.1 89.0 146.5 91.5C146.0 91.7 142.1 91.9 137.0 92.0L128.4 92.2L126.0 93.0L123.6 93.8L115.0 94.0L106.4 94.2L104.0 95.0C101.4 95.9 95.2 96.3 92.6 95.7Z';
  static const String pistonBodyData = 'M253 44L347 44C352.523 44 357 48.477000000000004 357 54L357 112C357 117.523 352.523 122 347 122L253 122C247.477 122 243 117.523 243 112L243 54C243 48.477000000000004 247.477 44 253 44ZM254 118L346 118C344 132 330 136 325 146L325 210C325 224 314 229 300 229C286 229 275 224 275 210L275 146C270 136 256 132 254 118ZM330 171C330 187.6 316.6 201 300 201C283.4 201 270 187.6 270 171C270 154.4 283.4 141 300 141C316.6 141 330 154.4 330 171Z';
  static const String pistonGreyData = 'M271 52L329 52C331.2092 52 333 53.7908 333 56L333 92C333 94.2092 331.2092 96 329 96L271 96C268.7908 96 267 94.2092 267 92L267 56C267 53.7908 268.7908 52 271 52ZM255 122C256 110 264 104 276 104L324 104C336 104 344 110 345 122L337 125C335 117 331 113 323 113L277 113C269 113 265 117 263 125ZM287 127L288 127C289.6569 127 291 128.3431 291 130L291 144C291 145.6569 289.6569 147 288 147L287 147C285.3431 147 284 145.6569 284 144L284 130C284 128.3431 285.3431 127 287 127ZM312 127L313 127C314.6569 127 316 128.3431 316 130L316 144C316 145.6569 314.6569 147 313 147L312 147C310.3431 147 309 145.6569 309 144L309 130C309 128.3431 310.3431 127 312 127Z';
  static const String pistonLimeData = 'M246.5 76L250.5 76C251.32845 76 252 76.67155 252 77.5L252 80.5C252 81.32845 251.32845 82 250.5 82L246.5 82C245.67155 82 245 81.32845 245 80.5L245 77.5C245 76.67155 245.67155 76 246.5 76ZM349.5 76L353.5 76C354.32845 76 355 76.67155 355 77.5L355 80.5C355 81.32845 354.32845 82 353.5 82L349.5 82C348.67155 82 348 81.32845 348 80.5L348 77.5C348 76.67155 348.67155 76 349.5 76ZM326 171C326 185.4 314.4 197 300 197C285.6 197 274 185.4 274 171C274 156.6 285.6 145 300 145C314.4 145 326 156.6 326 171ZM320 171C320 182.0 311.0 191 300 191C289.0 191 280 182.0 280 171C280 160.0 289.0 151 300 151C311.0 151 320 160.0 320 171Z';
  static const String pistonWhiteData = 'M246.5 66L250.5 66C251.32845 66 252 66.67155 252 67.5L252 71.5C252 72.32845 251.32845 73 250.5 73L246.5 73C245.67155 73 245 72.32845 245 71.5L245 67.5C245 66.67155 245.67155 66 246.5 66ZM246.5 85L250.5 85C251.32845 85 252 85.67155 252 86.5L252 89.5C252 90.32845 251.32845 91 250.5 91L246.5 91C245.67155 91 245 90.32845 245 89.5L245 86.5C245 85.67155 245.67155 85 246.5 85ZM246.5 93L250.5 93C251.32845 93 252 93.67155 252 94.5L252 102.5C252 103.32845 251.32845 104 250.5 104L246.5 104C245.67155 104 245 103.32845 245 102.5L245 94.5C245 93.67155 245.67155 93 246.5 93ZM349.5 66L353.5 66C354.32845 66 355 66.67155 355 67.5L355 71.5C355 72.32845 354.32845 73 353.5 73L349.5 73C348.67155 73 348 72.32845 348 71.5L348 67.5C348 66.67155 348.67155 66 349.5 66ZM349.5 85L353.5 85C354.32845 85 355 85.67155 355 86.5L355 89.5C355 90.32845 354.32845 91 353.5 91L349.5 91C348.67155 91 348 90.32845 348 89.5L348 86.5C348 85.67155 348.67155 85 349.5 85ZM349.5 93L353.5 93C354.32845 93 355 93.67155 355 94.5L355 102.5C355 103.32845 354.32845 104 353.5 104L349.5 104C348.67155 104 348 103.32845 348 102.5L348 94.5C348 93.67155 348.67155 93 349.5 93ZM286 198L290 198C291.1046 198 292 198.8954 292 200L292 220C292 221.1046 291.1046 222 290 222L286 222C284.8954 222 284 221.1046 284 220L284 200C284 198.8954 284.8954 198 286 198ZM310 198L314 198C315.1046 198 316 198.8954 316 200L316 220C316 221.1046 315.1046 222 314 222L310 222C308.8954 222 308 221.1046 308 220L308 200C308 198.8954 308.8954 198 310 198Z';

  static final Path wingBody = parse(wingBodyData), wingLime = parse(wingLimeData);
  // The body is several shapes laid over each other (crown, skirt, pin boss), so it is filled as their union.
  static final Path pistonBody = parse(pistonBodyData, evenOdd: false), pistonGrey = parse(pistonGreyData);
  static final Path pistonLime = parse(pistonLimeData), pistonWhite = parse(pistonWhiteData);

  /// Reads the small path language used above: M x y, L x y, C x1 y1 x2 y2 x y and Z, absolute numbers only. Holes are even-odd.
  static Path parse(String data, {bool evenOdd = true}) {
    final path = Path()..fillType = evenOdd ? PathFillType.evenOdd : PathFillType.nonZero;
    final numbers = <double>[];
    var command = '';
    void flush() {
      if (command == 'M') path.moveTo(numbers[0], numbers[1]);
      if (command == 'L') path.lineTo(numbers[0], numbers[1]);
      if (command == 'C') path.cubicTo(numbers[0], numbers[1], numbers[2], numbers[3], numbers[4], numbers[5]);
      if (command == 'Z') path.close();
      numbers.clear();
    }
    for (final token in RegExp(r'[MLCZ]|-?[0-9]+(?:\.[0-9]+)?').allMatches(data)) {
      final text = token.group(0)!;
      if (text == 'M' || text == 'L' || text == 'C' || text == 'Z') {
        flush();
        command = text;
      } else {
        numbers.add(double.parse(text));
      }
    }
    flush();
    return path;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final scale = math.min(size.width / designWidth, size.height / designHeight);
    canvas.translate((size.width - designWidth * scale) / 2, (size.height - designHeight * scale) / 2);
    canvas.scale(scale);
    Paint fill(Color color) => Paint()
      ..color = tone ?? color
      ..style = PaintingStyle.fill
      ..isAntiAlias = true;
    void wings(Path path, Color color) {
      canvas.drawPath(path, fill(color));
      canvas.save();
      canvas.translate(designWidth, 0);
      canvas.scale(-1, 1);
      canvas.drawPath(path, fill(color));
      canvas.restore();
    }
    if (tone == null) {
      wings(wingBody, outline);
      canvas.drawPath(pistonBody, fill(outline));
    }
    wings(wingLime, lime);
    canvas.drawPath(pistonGrey, fill(grey));
    canvas.drawPath(pistonLime, fill(lime));
    canvas.drawPath(pistonWhite, fill(white));
  }

  @override
  bool shouldRepaint(NuqatiSolutionsEmblemPainter old) => old.tone != tone;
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
