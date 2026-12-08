import 'dart:math' as math;

import 'package:flutter/material.dart';

// Pieces of the driver app that are tested on their own (driver_app/test/driver_help_test.dart) instead of inside main.dart:
//   * the "pull down for Messages, My vehicle and My awards" panel of the home screen (iPhone and Android),
//   * the page padding that keeps one readable column on a wide screen (a phone held sideways),
//   * the Low Power Mode banner and prompt (iPhone) and the same banner for Battery Saver (Android),
//   * how a workshop request finds the phone's position without asking the driver.
// Nothing here has a fixed height or width taller or wider than the screen, so every piece follows the phone it runs on.

const Color _lime = Color(0xffa8d941);
const Color _navy = Color(0xff0b1c30);

/// The words in the driver's language: English, Arabic or Urdu (anything else is English).
String nuqatiPick(String language, String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);

TextDirection nuqatiDirection(String language) => language == 'en' ? TextDirection.ltr : TextDirection.rtl;

// ---------------------------------------------------------------------------------------------------------------------------------
// Page padding

/// Left and right padding of a page: 18, and more when the screen is wider than [maxContentWidth], so that the content stays one
/// readable column (a phone held sideways, a small tablet) instead of stretching across the whole screen.
double nuqatiPageSidePadding(double screenWidth, {double maxContentWidth = 600, double minPadding = 18}) {
  final extra = (screenWidth - maxContentWidth) / 2;
  return extra > minPadding ? extra : minPadding;
}

// ---------------------------------------------------------------------------------------------------------------------------------
// Pull down to show, swipe up to hide

/// Decides from the scroll notifications of the home list when the shortcuts open and close.
///
/// Opens when the driver pulls the list down past its top by [openAfter] logical pixels (iPhone: the list bounces and its position
/// goes below zero; a list that does not bounce reports overscroll instead). Closes when the driver scrolls the list up by
/// [closeAfter] logical pixels. Only finger drags count, never a fling that ends at the top, so a quick scroll back to the top does not
/// open the panel by accident.
class NuqatiPullReveal {
  NuqatiPullReveal({this.openAfter = 56, this.closeAfter = 24});

  final double openAfter;
  final double closeAfter;
  double _pulled = 0;
  double _pushed = 0;

  /// `true` = open now, `false` = close now, `null` = nothing changes.
  bool? update(ScrollNotification notification, {required bool open}) {
    if (notification.depth != 0 || notification.metrics.axis != Axis.vertical) return null;
    if (notification is ScrollStartNotification || notification is ScrollEndNotification) {
      _pulled = 0;
      _pushed = 0;
      return null;
    }
    if (notification is OverscrollNotification) {
      if (notification.dragDetails == null) return null;
      if (notification.overscroll < 0) {
        _pulled += -notification.overscroll;
      } else if (notification.overscroll > 0) {
        _pushed += notification.overscroll;
      }
    } else if (notification is ScrollUpdateNotification) {
      if (notification.dragDetails == null) return null;
      final pixels = notification.metrics.pixels;
      final delta = notification.scrollDelta ?? 0;
      if (pixels < 0) {
        // Below the top (the bounce): only the pull counts. Letting go a little must not close what was just opened.
        _pulled = math.max(_pulled, -pixels);
      } else if (delta > 0) {
        _pushed += delta;
      }
    } else {
      return null;
    }
    if (!open && _pulled >= openAfter) {
      _pulled = 0;
      _pushed = 0;
      return true;
    }
    if (open && _pushed >= closeAfter) {
      _pulled = 0;
      _pushed = 0;
      return false;
    }
    return null;
  }
}

/// Listens to the scrolling of [child] (a vertical list) and tells [onChanged] when the shortcuts should open or close.
class NuqatiPullRevealHost extends StatelessWidget {
  const NuqatiPullRevealHost({
    super.key,
    required this.reveal,
    required this.open,
    required this.onChanged,
    required this.child,
    this.enabled = true,
  });

  final NuqatiPullReveal reveal;
  final bool open;
  final ValueChanged<bool> onChanged;
  final bool enabled;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return NotificationListener<ScrollNotification>(
      onNotification: (notification) {
        if (enabled) {
          final next = reveal.update(notification, open: open);
          if (next != null && next != open) onChanged(next);
        }
        return false;
      },
      child: child,
    );
  }
}

/// A slim handle that says what is hidden (with the number of unread messages, so a new message is never hidden completely) and,
/// below it, the hidden buttons. Tapping the handle does the same as pulling down or swiping up, for a driver who prefers a tap.
class NuqatiShortcutsPanel extends StatelessWidget {
  const NuqatiShortcutsPanel({
    super.key,
    required this.open,
    required this.onToggle,
    required this.language,
    required this.unread,
    required this.children,
    this.handleLabel,
  });

  /// What the handle says; the home screen's default is "Messages · My vehicle · My awards", Settings says "My vehicle".
  final String? handleLabel;
  final bool open;
  final VoidCallback onToggle;
  final String language;
  final int unread;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final label = handleLabel ?? nuqatiPick(language, 'Messages · My vehicle · My awards', 'الرسائل · مركبتي · جوائزي', 'پیغامات · میری گاڑی · میرے اعزازات');
    // Said by a screen reader, not written on the screen: the arrow and the three words already tell what the bar does.
    final hint = open
        ? nuqatiPick(language, 'Swipe up to hide', 'اسحب للأعلى للإخفاء', 'چھپانے کے لیے اوپر سوائپ کریں')
        : nuqatiPick(language, 'Pull down to show', 'اسحب للأسفل للإظهار', 'دکھانے کے لیے نیچے کھینچیں');
    final spaced = <Widget>[];
    for (var i = 0; i < children.length; i++) {
      if (i > 0) spaced.add(const SizedBox(height: 8));
      spaced.add(children[i]);
    }
    return Directionality(
      textDirection: nuqatiDirection(language),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            button: true,
            label: '$label. $hint',
            child: InkWell(
              key: const ValueKey('nuqati-shortcuts-handle'),
              onTap: onToggle,
              borderRadius: BorderRadius.circular(14),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 40,
                      height: 4,
                      decoration: BoxDecoration(color: Colors.white24, borderRadius: BorderRadius.circular(2)),
                    ),
                    const SizedBox(height: 6),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(open ? Icons.keyboard_arrow_up : Icons.keyboard_arrow_down, color: _lime, size: 20),
                        const SizedBox(width: 4),
                        Flexible(
                          child: Text(
                            label,
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 13),
                          ),
                        ),
                        if (unread > 0) ...[
                          const SizedBox(width: 8),
                          Container(
                            key: const ValueKey('nuqati-shortcuts-unread'),
                            padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                            decoration: BoxDecoration(color: _lime, borderRadius: BorderRadius.circular(10)),
                            child: Text(
                              unread > 99 ? '99+' : '$unread',
                              style: const TextStyle(color: _navy, fontWeight: FontWeight.bold, fontSize: 12),
                            ),
                          ),
                        ],
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
          AnimatedSize(
            duration: const Duration(milliseconds: 220),
            curve: Curves.easeOut,
            alignment: Alignment.topCenter,
            child: open
                ? Padding(
                    padding: const EdgeInsets.only(top: 6, bottom: 10),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: spaced),
                  )
                : const SizedBox(width: double.infinity),
          ),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------------------------------------------------------------------------
// Low Power Mode (iPhone) and Battery Saver (Android)

/// What the banner and the prompt say. iOS cannot switch Low Power Mode off for the app (there is no such call, and Apple does not allow
/// opening the Battery page of Settings), so the app asks the driver, shows how, and keeps asking while it is on. Android's Battery Saver
/// does the same to background work, so the same banner (same look, same place) says it in Android's words.
class NuqatiPowerSaveWords {
  const NuqatiPowerSaveWords({
    required this.title,
    required this.short,
    required this.message,
    required this.tip,
    required this.openSettings,
    required this.check,
    required this.later,
  });

  final String title;

  /// One short line for the banner (December 2026: the banner was a third of the screen). The whole [message] is in the dialog.
  final String short;
  final String message;
  final String tip;
  final String openSettings;
  final String check;
  final String later;
}

NuqatiPowerSaveWords nuqatiPowerSaveWords(String language, {bool android = false}) {
  if (android) {
    return NuqatiPowerSaveWords(
      title: nuqatiPick(language, 'Battery Saver is on', 'وضع توفير الطاقة مفعّل', 'بیٹری سیور آن ہے'),
      short: nuqatiPick(language, 'Nuqati can miss trips. Please turn it off.', 'قد تفوت نقاطي رحلات. أوقفه من فضلك.', 'نقاطی سفر سے محروم ہو سکتی ہے۔ براہ کرم اسے بند کریں۔'),
      message: nuqatiPick(
        language,
        'Battery Saver makes the phone pause background work, so Nuqati can miss trips and messages. Turn it off: Settings > Battery > Battery Saver, or from the quick settings.',
        'يجعل وضع توفير الطاقة الهاتف يوقف العمل في الخلفية، فقد تفوت نقاطي رحلات ورسائل. أوقفه من الإعدادات > البطارية > توفير الطاقة، أو من الإعدادات السريعة.',
        'بیٹری سیور فون کو پس منظر کا کام روکنے پر لگا دیتا ہے، اس لیے نقاطی سفر اور پیغامات سے محروم ہو سکتی ہے۔ اسے سیٹنگز > بیٹری > بیٹری سیور یا کوئیک سیٹنگز سے بند کریں۔',
      ),
      tip: nuqatiPick(
        language,
        'The name and place of this setting differ a little between phone makes.',
        'يختلف اسم هذا الإعداد ومكانه قليلاً بين الهواتف.',
        'اس سیٹنگ کا نام اور جگہ فون کے برانڈ کے مطابق تھوڑی مختلف ہو سکتی ہے۔',
      ),
      openSettings: nuqatiPick(language, 'Open Settings', 'فتح الإعدادات', 'سیٹنگز کھولیں'),
      check: nuqatiPick(language, 'I turned it off', 'أوقفته', 'میں نے بند کر دیا'),
      later: nuqatiPick(language, 'Later', 'لاحقاً', 'بعد میں'),
    );
  }
  return NuqatiPowerSaveWords(
    title: nuqatiPick(language, 'Low Power Mode is on', 'وضع الطاقة المنخفضة مفعّل', 'لو پاور موڈ آن ہے'),
    short: nuqatiPick(language, 'Nuqati can miss trips. Please turn it off.', 'قد تفوت نقاطي رحلات. أوقفه من فضلك.', 'نقاطی سفر سے محروم ہو سکتی ہے۔ براہ کرم اسے بند کریں۔'),
    message: nuqatiPick(
      language,
      'Low Power Mode makes iPhone pause background work, so Nuqati can miss trips and messages. Turn it off: Settings > Battery > Low Power Mode, or from Control Centre.',
      'يجعل وضع الطاقة المنخفضة الآيفون يوقف العمل في الخلفية، فقد تفوت نقاطي رحلات ورسائل. أوقفه من الإعدادات > البطارية > وضع الطاقة المنخفضة، أو من مركز التحكم.',
      'لو پاور موڈ میں آئی فون پس منظر کا کام روک دیتا ہے، اس لیے نقاطی سفر اور پیغامات سے محروم ہو سکتی ہے۔ اسے سیٹنگز > بیٹری > لو پاور موڈ سے بند کریں، یا کنٹرول سینٹر سے۔',
    ),
    tip: nuqatiPick(
      language,
      'iPhone turns it on again by itself at 20% battery. Tip: in the Shortcuts app, an Automation "When Nuqati opens" can run "Set Low Power Mode: Off" for you.',
      'يعيد الآيفون تفعيله تلقائياً عند 20% من البطارية. نصيحة: في تطبيق الاختصارات أنشئ أتمتة «عند فتح نقاطي» تنفذ «ضبط وضع الطاقة المنخفضة: إيقاف».',
      'آئی فون 20٪ بیٹری پر اسے خود دوبارہ آن کر دیتا ہے۔ ٹپ: شارٹ کٹس ایپ میں آٹومیشن «جب نقاطی کھلے» بنائیں جو «لو پاور موڈ: آف» چلائے۔',
    ),
    openSettings: nuqatiPick(language, 'Open Settings', 'فتح الإعدادات', 'سیٹنگز کھولیں'),
    check: nuqatiPick(language, 'I turned it off', 'أوقفته', 'میں نے بند کر دیا'),
    later: nuqatiPick(language, 'Later', 'لاحقاً', 'بعد میں'),
  );
}

/// Shown at the top of every screen while Low Power Mode (iPhone) or Battery Saver ([android]) is on. It cannot be dismissed: it goes
/// away when the mode is turned off.
class NuqatiPowerSaveBanner extends StatelessWidget {
  const NuqatiPowerSaveBanner({
    super.key,
    required this.language,
    required this.onOpenSettings,
    required this.onCheck,
    this.android = false,
  });

  final String language;
  final VoidCallback onOpenSettings;
  final VoidCallback onCheck;
  final bool android;

  @override
  Widget build(BuildContext context) {
    final words = nuqatiPowerSaveWords(language, android: android);
    return Directionality(
      textDirection: nuqatiDirection(language),
      child: Container(
        key: const ValueKey('nuqati-power-save-banner'),
        width: double.infinity,
        // December 2026: a small strip (it was a third of the screen and pushed the page down): one bold line, one short line,
        // two small buttons. The whole explanation is in the dialog that opens once when the mode is found on.
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.fromLTRB(10, 8, 10, 6),
        decoration: BoxDecoration(
          color: const Color(0x33ff9800),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: Colors.orangeAccent),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.battery_alert, color: Colors.orangeAccent, size: 18),
                const SizedBox(width: 8),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(words.title, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 13)),
                      const SizedBox(height: 1),
                      Text(words.short, key: const ValueKey('nuqati-power-save-short'), style: const TextStyle(color: Colors.white70, fontSize: 11.5)),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Wrap(
              spacing: 6,
              runSpacing: 2,
              children: [
                ElevatedButton(
                  key: const ValueKey('nuqati-power-save-open-settings'),
                  onPressed: onOpenSettings,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: _lime,
                    foregroundColor: _navy,
                    visualDensity: VisualDensity.compact,
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    minimumSize: const Size(0, 30),
                    padding: const EdgeInsets.symmetric(horizontal: 12),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                  ),
                  child: Text(words.openSettings, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                ),
                TextButton(
                  key: const ValueKey('nuqati-power-save-check'),
                  onPressed: onCheck,
                  style: TextButton.styleFrom(
                    visualDensity: VisualDensity.compact,
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    minimumSize: const Size(0, 30),
                    padding: const EdgeInsets.symmetric(horizontal: 10),
                  ),
                  child: Text(words.check, style: const TextStyle(color: Colors.white, fontSize: 12)),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// The prompt shown when the app opens (or Low Power Mode is turned on) while the driver is not on a trip. It can be closed with
/// "Later"; the banner stays and the prompt returns after a while (main.dart) until the mode is off.
Future<void> showNuqatiPowerSavePrompt(
  BuildContext context, {
  required String language,
  required VoidCallback onOpenSettings,
  bool android = false,
}) {
  final words = nuqatiPowerSaveWords(language, android: android);
  return showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (dialogContext) => Directionality(
      textDirection: nuqatiDirection(language),
      child: AlertDialog(
        key: const ValueKey('nuqati-power-save-dialog'),
        title: Text(words.title),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(words.message),
              const SizedBox(height: 10),
              Text(words.tip, style: const TextStyle(fontSize: 12)),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext), child: Text(words.later)),
          TextButton(
            onPressed: () {
              Navigator.pop(dialogContext);
              onOpenSettings();
            },
            child: Text(words.openSettings),
          ),
        ],
      ),
    ),
  );
}

// ---------------------------------------------------------------------------------------------------------------------------------
// The position sent with a workshop request

/// A position, as the phone reports it.
class NuqatiPlace {
  const NuqatiPlace(this.latitude, this.longitude, this.accuracyM, [this.at]);

  final double latitude;
  final double longitude;
  final double accuracyM;
  final DateTime? at;
}

/// The position for a workshop request, found without asking the driver anything: a fresh fix (waiting at most [wait]); if the phone
/// cannot give one in time (a basement, no signal, location off), the last position it knows when that is not older than [maxAge];
/// otherwise nothing, and the request is sent without a position (it is never held back). Never throws.
Future<NuqatiPlace?> nuqatiAssistancePlace({
  required Future<NuqatiPlace?> Function(Duration wait) fresh,
  required Future<NuqatiPlace?> Function() lastKnown,
  required DateTime Function() now,
  Duration wait = const Duration(seconds: 10),
  Duration maxAge = const Duration(minutes: 10),
}) async {
  try {
    final current = await fresh(wait);
    if (current != null) return current;
  } catch (_) {}
  try {
    final known = await lastKnown();
    final at = known?.at;
    if (known != null && at != null && !at.isAfter(now().add(const Duration(minutes: 1))) && now().difference(at) <= maxAge) return known;
  } catch (_) {}
  return null;
}
