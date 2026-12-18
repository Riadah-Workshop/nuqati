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
      short: nuqatiPick(language, 'Nuqati can miss trips. Please turn it off.', 'قد يفوّت نقاطي رحلات. أوقفه من فضلك.', 'نقاطی سفر سے محروم ہو سکتا ہے۔ براہ کرم اسے بند کریں۔'),
      message: nuqatiPick(
        language,
        'Battery Saver makes the phone pause background work, so Nuqati can miss trips and messages. Turn it off: Settings > Battery > Battery Saver, or from the quick settings.',
        'يجعل وضع توفير الطاقة الهاتف يوقف العمل في الخلفية، فقد يفوّت نقاطي رحلات ورسائل. أوقفه من الإعدادات > البطارية > توفير الطاقة، أو من الإعدادات السريعة.',
        'بیٹری سیور فون کو پس منظر کا کام روکنے پر لگا دیتا ہے، اس لیے نقاطی سفر اور پیغامات سے محروم ہو سکتا ہے۔ اسے سیٹنگز > بیٹری > بیٹری سیور یا کوئیک سیٹنگز سے بند کریں۔',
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
    short: nuqatiPick(language, 'Nuqati can miss trips. Please turn it off.', 'قد يفوّت نقاطي رحلات. أوقفه من فضلك.', 'نقاطی سفر سے محروم ہو سکتا ہے۔ براہ کرم اسے بند کریں۔'),
    message: nuqatiPick(
      language,
      'Low Power Mode makes iPhone pause background work, so Nuqati can miss trips and messages. Turn it off: Settings > Battery > Low Power Mode, or from Control Centre.',
      'يجعل وضع الطاقة المنخفضة الآيفون يوقف العمل في الخلفية، فقد يفوّت نقاطي رحلات ورسائل. أوقفه من الإعدادات > البطارية > وضع الطاقة المنخفضة، أو من مركز التحكم.',
      'لو پاور موڈ میں آئی فون پس منظر کا کام روک دیتا ہے، اس لیے نقاطی سفر اور پیغامات سے محروم ہو سکتا ہے۔ اسے سیٹنگز > بیٹری > لو پاور موڈ سے بند کریں، یا کنٹرول سینٹر سے۔',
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

// ---------------------------------------------------------------------------------------------------------------------
// Phone use while driving (December 2026): two events, a phone call and phone text
// ---------------------------------------------------------------------------------------------------------------------
// The native side answers "phoneUseState" (MainActivity.kt, NuqatiIOSNativeTracking.swift). What it means is decided here, so it
// is tested (test/driver_help_test.dart).

const String nuqatiPhoneCallEvent = 'phone_call_driving';
const String nuqatiPhoneTextEvent = 'phone_text_driving';

/// A call is in progress (the phone's own, or an app's such as WhatsApp).
bool nuqatiPhoneCall(Map<dynamic, dynamic> state) => state['call'] == true;

/// The phone is in use for something that is not a call or a map.
/// Android: the screen is unlocked and an app other than a map, Nuqati, the home screen or the dialer is in front (known only
/// after the driver allowed Usage access). iPhone: the screen is unlocked and the phone is being held and moved; iOS tells an app
/// nothing about other apps or the keyboard, and a phone in a holder showing a map is not "handled".
bool nuqatiPhoneText(Map<dynamic, dynamic> state, {required bool ios}) {
  if (state['unlocked'] != true) return false;
  if (ios) return state['handled'] == true;
  return state['usage_access'] == true && state['app'] == 'other';
}

/// Turns what is seen every couple of seconds into events: something must last [holdSeconds] before it counts, and the same kind
/// counts again only after [quietMinutes]. A call and phone text are judged separately; while a call lasts, phone text is not
/// counted too (the call screen itself is "the phone in use").
class NuqatiPhoneUseWatch {
  NuqatiPhoneUseWatch({this.holdSeconds = 5, this.quietMinutes = 5});

  final int holdSeconds;
  final int quietMinutes;
  final Map<String, DateTime> _since = <String, DateTime>{};
  final Map<String, DateTime> _counted = <String, DateTime>{};

  /// The kinds that have just become events (usually none).
  List<String> observe({required bool call, required bool text, required DateTime now}) {
    final seen = <String, bool>{nuqatiPhoneCallEvent: call, nuqatiPhoneTextEvent: text && !call};
    final out = <String>[];
    seen.forEach((kind, on) {
      if (!on) {
        _since.remove(kind);
        return;
      }
      final since = _since.putIfAbsent(kind, () => now);
      if (now.difference(since).inSeconds < holdSeconds) return;
      final last = _counted[kind];
      if (last != null && now.difference(last).inMinutes < quietMinutes) return;
      _counted[kind] = now;
      out.add(kind);
    });
    return out;
  }

  /// The trip is under the speed, or there is no trip: what was being timed starts again. What was counted stays counted.
  void reset() => _since.clear();
}

/// What the driver is told, as a notification title and a sentence.
// ---- iPhone score widget (December 2026) -------------------------------------------------------------------------------------
// What the app hands to the Home Screen / Lock Screen widget (driver_app/ios_score_widget/NuqatiScoreWidget.swift reads these same
// names) from GET /api/v1/mobile/score-summary. Numbers only: nothing that names the driver, the vehicle or a place.
// The Home Screen widgets (December 2026, the owner: "the score of the day ... refreshed every day at 5 AM"): yesterday's score,
// a day being 05:00 to 05:00 in Riyadh with all its trips scored together (server: daily_score_logic.py), yesterday's trips and
// kilometres and the last 7 days as bars. `pass` and `api` let the widgets read the next day's numbers by themselves at 5 AM
// (/api/v1/mobile/score-widget); the pass reads nothing else. A server without "yesterday" still gives the 7-day score.
Map<String, dynamic> nuqatiScoreWidgetData(dynamic summary, String language, DateTime now, {String? pass, String? api}) {
  final map = summary is Map ? summary : const <String, dynamic>{};
  double? number(dynamic value) => value is num && value.isFinite ? value.toDouble() : null;
  String? colour(dynamic rag) => rag == 'green' || rag == 'amber' || rag == 'red' ? rag as String : null;
  final last = map['last_trip'];
  final day = map['yesterday'];
  final daily = map['daily'];
  final next = map['next_refresh_at'] is String ? DateTime.tryParse(map['next_refresh_at'] as String) : null;
  final out = <String, dynamic>{
    'score': number(day is Map ? day['score'] : map['score']),
    'period': day is Map ? 'daily' : (map['period'] == 'monthly' ? 'monthly' : 'weekly'),
    'rag': colour(day is Map ? day['rag'] : map['rag']),
    'higherIsBetter': map['score_direction'] != 'lower_is_better',
    'trips': (day is Map ? day['trips'] : map['trips']) is num ? ((day is Map ? day['trips'] : map['trips']) as num).toInt() : null,
    'distanceKm': number(day is Map ? day['distance_km'] : map['distance_km']),
    'lastTrip': last is Map ? number(last['score']) : null,
    'language': language == 'ar' || language == 'ur' ? language : 'en',
    'updatedAt': now.millisecondsSinceEpoch / 1000,
  };
  if (day is Map) {
    out['day'] = day['date'] is String ? day['date'] : null;
    out['dayReason'] = day['reason'] is String ? day['reason'] : null;
    out['minKm'] = number(map['minimum_distance_km']);
    out['bars'] = daily is List ? [for (final d in daily) if (d is Map) {'s': number(d['score']), 'r': colour(d['rag'])}] : <Map<String, dynamic>>[];
    out['nextRefresh'] = next == null ? null : next.millisecondsSinceEpoch / 1000;
  }
  if (pass != null && pass.isNotEmpty && api != null && api.startsWith('https://')) {
    out['pass'] = pass;
    out['api'] = api;
  }
  return out;
}

// ---- Vehicle status (December 2026) -----------------------------------------------------------------------------------------
// The company can set a vehicle Parked, In workshop, Accident or Inactive; only an Active vehicle has a driver, so the driver is taken
// off it. /api/v1/mobile/me says which vehicle and why (vehicle_notice, for 7 days); the home screen says it in one line.

const Map<String, List<String>> _nuqatiVehicleStatusWords = {
  'active': ['Active', 'نشطة', 'فعال'],
  'parked': ['Parked', 'متوقفة', 'کھڑی ہے'],
  'in_workshop': ['In workshop', 'في الورشة', 'ورکشاپ میں'],
  'accident': ['Accident', 'حادث', 'حادثہ'],
  'inactive': ['Inactive', 'خارج الخدمة', 'سروس سے باہر'],
};

String nuqatiVehicleStatusName(String status, String language) {
  final words = _nuqatiVehicleStatusWords[status] ?? _nuqatiVehicleStatusWords['active']!;
  return language == 'ar' ? words[1] : language == 'ur' ? words[2] : words[0];
}

/// The home screen's line, or '' when there is nothing to say: the vehicle the company took off the driver, or (rarely) the
/// vehicle he holds that is not Active.
String nuqatiVehicleNotice(dynamic me, String language) {
  if (me is! Map) return '';
  String say(String plate, String status, {required bool removed}) {
    final name = nuqatiVehicleStatusName(status, language);
    if (removed) {
      return language == 'ar' ? 'المركبة $plate الآن $name. أزالتك شركتك منها؛ اسأل مديرك عن مركبة أخرى.'
          : language == 'ur' ? 'گاڑی $plate اب $name ہے۔ آپ کی کمپنی نے آپ کو اس سے ہٹا دیا؛ دوسری گاڑی کے لیے اپنے مینیجر سے پوچھیں۔'
          : 'Vehicle $plate is now $name. Your company took you off it; ask your manager for another vehicle.';
    }
    return language == 'ar' ? 'مركبتك $plate حالتها $name. اسأل مديرك قبل القيادة.'
        : language == 'ur' ? 'آپ کی گاڑی $plate کی حالت $name ہے۔ چلانے سے پہلے اپنے مینیجر سے پوچھیں۔'
        : 'Your vehicle $plate is $name. Ask your manager before driving.';
  }
  final vehicle = me['vehicle'];
  if (vehicle is Map) {
    final status = '${vehicle['status'] ?? 'active'}';
    return status == 'active' || !_nuqatiVehicleStatusWords.containsKey(status) ? '' : say('${vehicle['plate_number'] ?? ''}', status, removed: false);
  }
  final notice = me['vehicle_notice'];
  if (notice is Map && notice['plate_number'] != null && _nuqatiVehicleStatusWords.containsKey('${notice['status']}') && notice['status'] != 'active') {
    return say('${notice['plate_number']}', '${notice['status']}', removed: true);
  }
  return '';
}

// ---- Odometer on Home (18 December 2026) ------------------------------------------------------------------------------------
// After a trip the app shows its own estimate (the server's reading plus the trip's km) until the server's reading catches up. When
// the company sets the odometer (vehicle page or a correction) after that estimate, the company's reading wins, even when lower.

bool nuqatiKeepOdometerEstimate({required double? estimate, required DateTime? estimateAt, required double? serverKm, required String? companySetAt}) {
  if (estimate == null) return false;
  if (serverKm != null && serverKm >= estimate - 0.05) return false;
  final set = companySetAt == null ? null : DateTime.tryParse(companySetAt);
  if (set != null && (estimateAt == null || set.isAfter(estimateAt))) return false;
  return true;
}

// ---- MVPI sticker (18 December 2026) -----------------------------------------------------------------------------------------
// The periodic inspection sticker has a QR code: https://pti.saso.gov.sa/app/#/inspection_status?sn=2601108573. The page it opens
// (Vehicle Safety, SASO) says whether the inspection is valid and when it ends ("تاريخ انتهاء صلاحية الفحص 20/5/2027"). The app opens
// that page out of sight, reads the day and saves it: the driver only scans.

/// The sticker's serial number when the code is a SASO inspection link, else null.
String? nuqatiMvpiSerialFrom(String raw) {
  final uri = Uri.tryParse(raw.trim());
  if (uri == null || uri.scheme != 'https' || uri.host != 'pti.saso.gov.sa') return null;
  final match = RegExp(r'[?&]sn=(\d{6,20})(?:&|$)').firstMatch(uri.fragment.isNotEmpty ? uri.fragment : uri.query.isEmpty ? '' : '?${uri.query}');
  return match?.group(1);
}

const String nuqatiMvpiHost = 'pti.saso.gov.sa';

/// What the inspection page says: {'expires_on': 'yyyy-mm-dd' or null, 'state': 'valid' | 'expired' | ''}.
Map<String, String?> nuqatiMvpiReadPage(String pageText) {
  const arabic = '٠١٢٣٤٥٦٧٨٩';
  var text = pageText;
  for (var i = 0; i < 10; i++) {
    text = text.replaceAll(arabic[i], '$i');
  }
  final state = text.contains('منتهي') || RegExp(r'\bexpired\b', caseSensitive: false).hasMatch(text)
      ? 'expired'
      : text.contains('صالح') || RegExp(r'\bvalid\b', caseSensitive: false).hasMatch(text) ? 'valid' : '';
  final from = text.contains('انتهاء') ? text.indexOf('انتهاء') : 0;
  final match = RegExp(r'(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(20\d\d)').firstMatch(text.substring(from)) ??
      RegExp(r'(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(20\d\d)').firstMatch(text);
  String? day;
  if (match != null) {
    final d = int.parse(match.group(1)!), m = int.parse(match.group(2)!), y = int.parse(match.group(3)!);
    final date = DateTime.utc(y, m, d);
    if (m >= 1 && m <= 12 && d >= 1 && date.month == m && date.day == d) {
      day = '$y-${m.toString().padLeft(2, '0')}-${d.toString().padLeft(2, '0')}';
    }
  }
  return {'expires_on': day, 'state': state};
}

// ---- Shared location (17 December 2026) -----------------------------------------------------------------------------------
// A manager can share the vehicle's live location with a link; the driver is told on Home until when (/mobile/me location_shared_until).

String nuqatiLocationShareNotice(dynamic me, String language, {DateTime? now}) {
  if (me is! Map || me['location_shared_until'] == null) return '';
  final until = DateTime.tryParse('${me['location_shared_until']}');
  if (until == null || !until.isAfter(now ?? DateTime.now())) return '';
  final riyadh = until.toUtc().add(const Duration(hours: 3));
  final at = '${riyadh.hour.toString().padLeft(2, '0')}:${riyadh.minute.toString().padLeft(2, '0')}';
  return language == 'ar' ? 'شركتك تشارك موقع مركبتك برابط حتى الساعة $at.'
      : language == 'ur' ? 'آپ کی کمپنی $at بجے تک ایک لنک کے ذریعے آپ کی گاڑی کا مقام شیئر کر رہی ہے۔'
      : 'Your company is sharing your vehicle\'s location with a link until $at.';
}

// ---- Company features (December 2026) ---------------------------------------------------------------------------------------
// The Super Admin chooses on the dashboard which parts of the app a company's drivers have. The server sends the switches in
// /mobile/me ('features'); the names are the server's (backend/app/company_features_logic.py). Everything is on until the server
// says a real `false`, so a feature this app version does not know, or a server that sends nothing, hides nothing.
const List<String> nuqatiFeatureKeys = ['passenger_mode', 'workshop_help', 'vehicle_cleaning', 'vehicle_handover', 'maintenance', 'documents', 'messages', 'awards', 'driving_coach'];

Map<String, bool> nuqatiAppFeatures(dynamic value) => {for (final key in nuqatiFeatureKeys) key: !(value is Map && value[key] == false)};

bool nuqatiSameFeatures(Map<String, bool> a, Map<String, bool> b) => nuqatiFeatureKeys.every((key) => (a[key] != false) == (b[key] != false));

List<String> nuqatiFeaturesOff(Map<String, bool> features) => [for (final key in nuqatiFeatureKeys) if (features[key] == false) key];

bool nuqatiAnyFeatureOn(Map<String, bool> features, List<String> keys) => keys.any((key) => features[key] != false);

// ---- Cleaning photos taken with no internet (December 2026) ----------------------------------------------------------------
// The photos are saved on the phone and sent when the internet is back (main.dart: sendWaitingCleaningPhotos). The server keeps a
// cleaning photo for 72 hours from when it was taken, so the phone does not keep one longer.
const Duration nuqatiCleaningKeepFor = Duration(hours: 72);

/// The driver's day is the day in Riyadh (UTC+3), as on the server: "once a day".
String nuqatiRiyadhDay(DateTime moment) {
  final local = moment.toUtc().add(const Duration(hours: 3));
  return '${local.year.toString().padLeft(4, '0')}-${local.month.toString().padLeft(2, '0')}-${local.day.toString().padLeft(2, '0')}';
}

bool nuqatiCleaningIsToday(DateTime takenAt, DateTime now) => nuqatiRiyadhDay(takenAt) == nuqatiRiyadhDay(now);

/// After a failed send: keep the photo for the next try, or give it up? Kept when the phone could not reach the server, when the
/// server was busy or broken (5xx, 408, 429), or when the session has to be renewed (401). Given up when the server understood and
/// refused (the day already has four photos, no vehicle is linked, the picture is not accepted): sending it again changes nothing.
bool nuqatiCleaningKeepAfterFailure({required bool network, int? status}) {
  if (network || status == null) return true;
  return status >= 500 || status == 408 || status == 429 || status == 401;
}

List<String> nuqatiPhoneUseWarning(String language, String kind) {
  if (kind == nuqatiPhoneCallEvent) {
    return <String>[
      nuqatiPick(language, 'Phone call while driving', 'مكالمة أثناء القيادة', 'ڈرائیونگ کے دوران کال'),
      nuqatiPick(language, 'Please do not use calls while driving. It is dangerous.', 'من فضلك لا تستخدم المكالمات أثناء القيادة، فهي خطيرة.',
          'براہ کرم گاڑی چلاتے ہوئے کال نہ کریں۔ یہ خطرناک ہے۔'),
    ];
  }
  return <String>[
    nuqatiPick(language, 'Phone use while driving', 'استخدام الهاتف أثناء القيادة', 'ڈرائیونگ کے دوران فون کا استعمال'),
    nuqatiPick(language, 'Please do not type or use apps while driving. Stop safely first.', 'من فضلك لا تكتب ولا تستخدم التطبيقات أثناء القيادة. توقف بأمان أولاً.',
        'براہ کرم گاڑی چلاتے ہوئے ٹائپ نہ کریں اور ایپس استعمال نہ کریں۔ پہلے محفوظ جگہ رکیں۔'),
  ];
}

/// Android only, on Home, until the driver allows "Usage access" (or taps Later for this session): a small strip that says why
/// and opens the right page of Settings. Without it the app cannot tell a map from another app, so phone text is not recorded.
class NuqatiUsageAccessStrip extends StatelessWidget {
  const NuqatiUsageAccessStrip({super.key, required this.language, required this.onOpenSettings, required this.onLater});

  final String language;
  final VoidCallback onOpenSettings;
  final VoidCallback onLater;

  @override
  Widget build(BuildContext context) {
    return Directionality(
      textDirection: nuqatiDirection(language),
      child: Container(
        key: const ValueKey('nuqati-usage-access-strip'),
        width: double.infinity,
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.fromLTRB(10, 8, 10, 6),
        decoration: BoxDecoration(
          color: const Color(0x332563eb),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: const Color(0xff4da3ff)),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.phonelink_lock_outlined, color: Color(0xff4da3ff), size: 18),
                const SizedBox(width: 8),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(nuqatiPick(language, 'Allow "Usage access" for Nuqati', 'اسمح لنقاطي بـ«الوصول إلى الاستخدام»', 'نقاطی کو «استعمال تک رسائی» کی اجازت دیں'),
                          style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 13)),
                      const SizedBox(height: 1),
                      Text(
                          nuqatiPick(
                              language,
                              'So that maps are not counted as phone use while driving. Nuqati sees only which kind of app is open, never what is in it.',
                              'حتى لا تُحتسب الخرائط استخداماً للهاتف أثناء القيادة. يرى نقاطي نوع التطبيق المفتوح فقط، لا محتواه.',
                              'تاکہ ڈرائیونگ کے دوران نقشے فون کے استعمال میں شمار نہ ہوں۔ نقاطی صرف یہ دیکھتا ہے کہ کس قسم کی ایپ کھلی ہے، اس کا مواد نہیں۔'),
                          style: const TextStyle(color: Colors.white70, fontSize: 11.5)),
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
                  key: const ValueKey('nuqati-usage-access-open'),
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
                  child: Text(nuqatiPick(language, 'Open Settings', 'فتح الإعدادات', 'سیٹنگز کھولیں'), style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                ),
                TextButton(
                  key: const ValueKey('nuqati-usage-access-later'),
                  onPressed: onLater,
                  style: TextButton.styleFrom(
                    visualDensity: VisualDensity.compact,
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    minimumSize: const Size(0, 30),
                    padding: const EdgeInsets.symmetric(horizontal: 10),
                  ),
                  child: Text(nuqatiPick(language, 'Later', 'لاحقاً', 'بعد میں'), style: const TextStyle(color: Colors.white, fontSize: 12)),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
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
