// The driver's "My awards" page: the awards the driver won (gold, silver and bronze for the three best drivers of a month, teal for the
// most improved, a plain card for the rest of the honour roll), the honour roll of the driver's company month by month, and the switch
// "hide my name from other drivers".
//
// What the page shows is exactly what the server decides to send (backend/app/features/recognition.py, "the driver's side"):
//  * a driver sees the honour roll (the top ten of a published month) and their own awards, never a full ranking;
//  * the name of a driver who hid it is not sent to the others; the driver's own name is always sent back to them;
//  * a revoked award is not sent at all.
// Nothing is stored on the phone, and nothing here interprets HTML or links.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'nuqati_network.dart';

const Color _navy = Color(0xff0d1d2c);
const Color _blue = Color(0xff1b3548);
const Color _lime = Color(0xffc3ec61);
const Color _gold = Color(0xffe3b93c);
const Color _silver = Color(0xffc9d1d9);
const Color _bronze = Color(0xffd08a4e);
const Color _teal = Color(0xff36c2b4);

/// The score model the server calls Flexible RAG counts events per 100 km, so there a LOWER number is better.
const String awardsLowerIsBetterModel = 'flexible_rag';

String awardsText(String language, String en, String ar, [String? ur]) =>
    language == 'ar' ? ar : (language == 'ur' ? (ur ?? ar) : en);

const List<String> _monthsEn = <String>[
  'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December',
];
const List<String> _monthsAr = <String>[
  'يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر',
];
const List<String> _monthsUr = <String>[
  'جنوری', 'فروری', 'مارچ', 'اپریل', 'مئی', 'جون', 'جولائی', 'اگست', 'ستمبر', 'اکتوبر', 'نومبر', 'دسمبر',
];

/// 'YYYY-MM' as a month and a year in the driver's language ('October 2026'); anything else is returned as it is.
String awardsMonthTitle(String language, String month) {
  final match = RegExp(r'^(\d{4})-(\d{2})$').firstMatch(month);
  if (match == null) return month;
  final index = int.parse(match.group(2)!) - 1;
  if (index < 0 || index > 11) return month;
  final names = language == 'ar' ? _monthsAr : (language == 'ur' ? _monthsUr : _monthsEn);
  return '${names[index]} ${match.group(1)}';
}

/// What the award is called. 'rank' awards are the places of the honour roll; 1 to 3 also get a certificate.
String awardTitle(String language, String kind, int? rank) {
  if (kind == 'most_improved') {
    return awardsText(language, 'Most Improved Driver', 'السائق الأكثر تحسناً', 'سب سے زیادہ بہتری والا ڈرائیور');
  }
  switch (rank) {
    case 1:
      return awardsText(language, 'Best Driver', 'أفضل سائق', 'بہترین ڈرائیور');
    case 2:
      return awardsText(language, 'Second Place Driver', 'سائق المركز الثاني', 'دوسری پوزیشن کا ڈرائیور');
    case 3:
      return awardsText(language, 'Third Place Driver', 'سائق المركز الثالث', 'تیسری پوزیشن کا ڈرائیور');
    case null:
      return awardsText(language, 'Honour roll', 'لوحة الشرف', 'اعزازی فہرست');
    default:
      return awardsText(language, 'Honour roll · place $rank', 'لوحة الشرف · المركز $rank', 'اعزازی فہرست · $rank نمبر');
  }
}

/// gold, silver, bronze (places 1 to 3), improved (most improved) or roll (the rest of the honour roll).
String awardTone(String kind, int? rank) {
  if (kind == 'most_improved') return 'improved';
  if (rank == 1) return 'gold';
  if (rank == 2) return 'silver';
  if (rank == 3) return 'bronze';
  return 'roll';
}

Color awardColor(String tone) {
  switch (tone) {
    case 'gold':
      return _gold;
    case 'silver':
      return _silver;
    case 'bronze':
      return _bronze;
    case 'improved':
      return _teal;
    default:
      return Colors.white54;
  }
}

IconData awardIcon(String tone) {
  switch (tone) {
    case 'gold':
    case 'silver':
    case 'bronze':
      return Icons.emoji_events;
    case 'improved':
      return Icons.trending_up;
    default:
      return Icons.military_tech;
  }
}

/// 'lower_is_better' or 'higher_is_better' from the score model of a month.
String awardsDirection(Object? scoreModel) => scoreModel == awardsLowerIsBetterModel ? 'lower_is_better' : 'higher_is_better';

/// A score for display: whole numbers stay whole, others keep up to three decimals; '—' when there is none.
String awardsScoreNumber(double? value) {
  if (value == null || value.isNaN || value.isInfinite) return '—';
  if (value == value.roundToDouble()) return value.toInt().toString();
  return ((value * 1000).round() / 1000).toString();
}

String awardsScoreLine(String language, double? score, String direction) {
  final number = awardsScoreNumber(score);
  if (direction == 'lower_is_better') {
    return awardsText(language, 'Score $number · lower is better', 'النتيجة $number · الأقل أفضل', 'اسکور $number · کم بہتر ہے');
  }
  return awardsText(language, 'Score $number out of 100', 'النتيجة $number من 100', '100 میں سے اسکور $number');
}

/// The name shown for a line of the honour roll: the name the server sent, or a plain "a driver" when it was hidden.
String awardsRollName(String language, Map<String, dynamic> item) {
  final name = item['name'];
  if (name is String && name.trim().isNotEmpty) return name.trim();
  return awardsText(language, 'A driver (name hidden)', 'سائق (الاسم مخفي)', 'ایک ڈرائیور (نام چھپا ہوا)');
}

List<Map<String, dynamic>> _maps(Object? value) =>
    value is List ? [for (final item in value) if (item is Map) Map<String, dynamic>.from(item)] : <Map<String, dynamic>>[];

List<String> _strings(Object? value) => value is List ? [for (final item in value) if (item is String) item] : <String>[];

int? _intOrNull(Object? value) => value is num ? value.toInt() : null;

double? _doubleOrNull(Object? value) => value is num ? value.toDouble() : null;

// ---- badges and challenges (December 2026; backend/app/features/recognition_challenges.py, "the driver's side") ----
// The server sends a driver's badges and, for each challenge of the company, the top three, the driver's own place and how many
// take part. It never sends the whole list, so nothing here can show it.

/// What a badge is called. [count] is how many times it was earned; for 'safe_km' it is the level in kilometres and for
/// 'clean_vehicle' the days cleaned of the last 30.
String badgeTitle(String language, String key, int count) {
  String t(String en, String ar, [String? ur]) => awardsText(language, en, ar, ur);
  final times = count > 1 ? ' ×$count' : '';
  if (key == 'gold') return t('Best Driver', 'أفضل سائق', 'بہترین ڈرائیور') + times;
  if (key == 'silver') return t('Second place', 'المركز الثاني', 'دوسری پوزیشن') + times;
  if (key == 'bronze') return t('Third place', 'المركز الثالث', 'تیسری پوزیشن') + times;
  if (key == 'most_improved') return t('Most improved', 'الأكثر تحسناً', 'سب سے زیادہ بہتری') + times;
  if (key == 'challenge_winner') return t('Challenge winner', 'فائز بتحدٍّ', 'چیلنج کا فاتح') + times;
  if (key == 'safe_km') return t('$count km without an event', '$count كم بلا مخالفة', '$count کلومیٹر بغیر واقعہ');
  if (key == 'clean_vehicle') return t('Clean vehicle: $count of 30 days', 'مركبة نظيفة: $count من 30 يوماً', 'صاف گاڑی: 30 میں سے $count دن');
  return key;
}

Color badgeColor(String key) {
  if (key == 'gold') return _gold;
  if (key == 'silver') return _silver;
  if (key == 'bronze') return _bronze;
  if (key == 'most_improved' || key == 'clean_vehicle') return _teal;
  return _lime;
}

IconData badgeIcon(String key) {
  if (key == 'safe_km') return Icons.shield_rounded;
  if (key == 'clean_vehicle') return Icons.cleaning_services_rounded;
  if (key == 'challenge_winner') return Icons.flag_rounded;
  if (key == 'most_improved') return Icons.trending_up_rounded;
  return Icons.emoji_events_rounded;
}

String challengeRuleTitle(String language, String rule) {
  String t(String en, String ar, [String? ur]) => awardsText(language, en, ar, ur);
  if (rule == 'safest_score') return t('Best safety score', 'أفضل نقاط سلامة', 'بہترین سیفٹی اسکور');
  if (rule == 'fewest_speeding') return t('Fewest speeding events', 'أقل تجاوز للسرعة', 'سب سے کم تیز رفتاری');
  if (rule == 'fewest_harsh') return t('Smoothest driving', 'أسلس قيادة', 'سب سے ہموار ڈرائیونگ');
  if (rule == 'cleanest_vehicle') return t('Cleanest vehicle', 'أنظف مركبة', 'سب سے صاف گاڑی');
  return rule;
}

/// The figure a driver is ranked by, with its unit.
String challengeValueText(String language, String rule, double? value) {
  if (value == null) return '—';
  if (rule == 'cleanest_vehicle') {
    final days = value.round();
    return awardsText(language, days == 1 ? '1 day' : '$days days', '$days يوم', '$days دن');
  }
  if (rule == 'safest_score') return awardsScoreNumber(value);
  return awardsText(language, '${value.toStringAsFixed(2)} per 100 km', '${value.toStringAsFixed(2)} لكل 100 كم', '${value.toStringAsFixed(2)} فی 100 کلومیٹر');
}

/// One sentence on where the driver stands: his place, or what is missing to be ranked.
String challengePlaceLine(String language, Map<String, dynamic>? me, int ranked, double minKm) {
  String t(String en, String ar, [String? ur]) => awardsText(language, en, ar, ur);
  if (me == null) {
    return t('You have not taken part in this challenge yet.', 'لم تشارك في هذا التحدي بعد.', 'آپ نے ابھی اس چیلنج میں حصہ نہیں لیا۔');
  }
  final rank = _intOrNull(me['rank']);
  if (rank != null) return t('Your place: $rank of $ranked', 'مركزك: $rank من $ranked', 'آپ کی پوزیشن: $ranked میں سے $rank');
  if (me['reason'] == 'distance') {
    final km = minKm.round();
    return t('Drive $km km in the challenge to be ranked.', 'قُد $km كم في التحدي لتدخل الترتيب.', 'درجہ بندی کے لیے چیلنج میں $km کلومیٹر چلائیں۔');
  }
  return t('Nothing to rank yet.', 'لا شيء للترتيب بعد.', 'ابھی درجہ بندی کے لیے کچھ نہیں۔');
}

/// "6 days left", "Last day", "Ended", "Final result".
String challengeTimeLine(String language, String state, int daysLeft) {
  String t(String en, String ar, [String? ur]) => awardsText(language, en, ar, ur);
  if (state == 'closed') return t('Final result', 'النتيجة النهائية', 'حتمی نتیجہ');
  if (state == 'ended') return t('Ended: result coming', 'انتهى: النتيجة قريباً', 'ختم: نتیجہ جلد');
  if (daysLeft <= 1) return t('Last day', 'اليوم الأخير', 'آخری دن');
  return t('$daysLeft days left', 'بقي $daysLeft يوماً', '$daysLeft دن باقی');
}

class AwardsApiError implements Exception {
  const AwardsApiError(this.message, {this.status});
  final String message;
  final int? status;
  @override
  String toString() => message;
}

/// What GET /api/v1/mobile/recognition returns: the months that have an honour roll (newest first), the latest honour roll, the
/// driver's own awards (newest first) and whether the driver hid their name.
class AwardsSummary {
  const AwardsSummary({required this.months, required this.latest, required this.mine, required this.hideName});
  final List<String> months;
  final Map<String, dynamic>? latest;
  final List<Map<String, dynamic>> mine;
  final bool hideName;
}

abstract class DriverAwardsApi {
  /// GET /api/v1/mobile/recognition
  Future<AwardsSummary> summary();

  /// GET /api/v1/mobile/recognition/{month}: the honour roll of one month ('YYYY-MM').
  Future<Map<String, dynamic>> month(String month);

  /// PUT /api/v1/mobile/recognition/preferences: returns the value the server stored.
  Future<bool> setHideName(bool hide);

  /// GET /api/v1/mobile/recognition-progress: badges, challenges (top three and the driver's own place) and the cleanest vehicle.
  Future<Map<String, dynamic>> progress();
}

class HttpDriverAwardsApi implements DriverAwardsApi {
  HttpDriverAwardsApi({required this.api, required this.accessToken});

  final String api;
  final Future<String?> Function() accessToken;

  Future<Map<String, String>> _headers() async {
    final token = await accessToken();
    if (token == null || token.isEmpty) throw const SocketException('Online authorization required');
    return {'Authorization': 'Bearer $token', 'Content-Type': 'application/json', 'Cache-Control': 'no-store'};
  }

  Map<String, dynamic> _decode(http.Response response) {
    Map<String, dynamic> result = <String, dynamic>{};
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is Map) result = Map<String, dynamic>.from(decoded);
    } catch (_) {}
    if (response.statusCode < 200 || response.statusCode >= 300) {
      final detail = result['detail'];
      throw AwardsApiError(detail is String && detail.isNotEmpty ? detail : 'HTTP ${response.statusCode}', status: response.statusCode);
    }
    return result;
  }

  @override
  Future<AwardsSummary> summary() async {
    final headers = await _headers();
    final response = await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/recognition'), headers: headers, timeout: const Duration(seconds: 20));
    final data = _decode(response);
    final latest = data['latest'];
    return AwardsSummary(
      months: _strings(data['months']),
      latest: latest is Map ? Map<String, dynamic>.from(latest) : null,
      mine: _maps(data['mine']),
      hideName: data['hide_name'] == true,
    );
  }

  @override
  Future<Map<String, dynamic>> month(String month) async {
    final headers = await _headers();
    final response = await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/recognition/${Uri.encodeComponent(month)}'),
        headers: headers, timeout: const Duration(seconds: 20));
    return _decode(response);
  }

  @override
  Future<bool> setHideName(bool hide) async {
    final headers = await _headers();
    final response = await nuqatiHttpPut(Uri.parse('$api/api/v1/mobile/recognition/preferences'),
        headers: headers, body: jsonEncode(<String, dynamic>{'hide_name': hide}), timeout: const Duration(seconds: 15));
    return _decode(response)['hide_name'] == true;
  }

  @override
  Future<Map<String, dynamic>> progress() async {
    final headers = await _headers();
    final response = await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/recognition-progress'), headers: headers, timeout: const Duration(seconds: 20));
    return _decode(response);
  }
}

String awardsProblemText(String language, Object error) {
  String t(String en, String ar, [String? ur]) => awardsText(language, en, ar, ur);
  if (error is SocketException) {
    return t('No internet connection. Reconnect and try again.', 'لا يوجد اتصال بالإنترنت. أعد الاتصال وحاول مجددًا.',
        'انٹرنیٹ نہیں ہے۔ دوبارہ کنیکٹ کر کے کوشش کریں۔');
  }
  if (error is TimeoutException) {
    return t('The server did not answer in time. Try again.', 'لم يرد الخادم في الوقت المناسب. حاول مجددًا.',
        'سرور نے وقت پر جواب نہیں دیا۔ دوبارہ کوشش کریں۔');
  }
  if (error is AwardsApiError) return error.message;
  // anything else is reported to support and said politely, with a reference (nuqati_network.dart)
  return nuqatiUserMessage(language, error);
}

// ---------------------------------------------------------------------------------------------------------------------
// The page
// ---------------------------------------------------------------------------------------------------------------------

class DriverAwardsPage extends StatefulWidget {
  const DriverAwardsPage({super.key, required this.language, required this.api});

  final String language;
  final DriverAwardsApi api;

  @override
  State<DriverAwardsPage> createState() => _DriverAwardsPageState();
}

class _DriverAwardsPageState extends State<DriverAwardsPage> {
  AwardsSummary? summary;
  Map<String, dynamic>? progress;
  Map<String, dynamic>? roll;
  String rollMonth = '';
  bool hideName = false;
  bool loading = true;
  bool rollLoading = false;
  String message = '';

  bool get rtl => widget.language != 'en';
  String t(String en, String ar, [String? ur]) => awardsText(widget.language, en, ar, ur);

  @override
  void initState() {
    super.initState();
    unawaited(refresh());
  }

  Future<void> refresh() async {
    if (!mounted) return;
    setState(() {
      loading = true;
      message = '';
    });
    try {
      final result = await widget.api.summary();
      // Badges and challenges are an addition: a server that does not have them yet, or a failure here, leaves the rest of the page as it was.
      Map<String, dynamic>? extra;
      try {
        extra = await widget.api.progress();
      } catch (_) {
        extra = null;
      }
      if (!mounted) return;
      final latest = result.latest;
      setState(() {
        summary = result;
        progress = extra;
        roll = latest;
        rollMonth = latest == null ? '' : '${latest['month'] ?? ''}';
        hideName = result.hideName;
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        message = awardsProblemText(widget.language, error);
      });
    }
  }

  Future<void> chooseMonth(String month) async {
    if (rollLoading || month == rollMonth) return;
    setState(() {
      rollLoading = true;
      message = '';
    });
    try {
      final result = await widget.api.month(month);
      if (!mounted) return;
      setState(() {
        roll = result;
        rollMonth = month;
        rollLoading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        rollLoading = false;
        message = awardsProblemText(widget.language, error);
      });
    }
  }


  Widget panel({required Widget child, Color? border, Key? key, Color? tint}) => Container(
        key: key,
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.all(13),
        decoration: _cardDecoration(border: border, tint: tint),
        child: child,
      );

  Widget heading(String text, {IconData? icon}) => Padding(
        padding: const EdgeInsets.only(top: 6, bottom: 8),
        child: Row(children: [
          if (icon != null) ...[Icon(icon, size: 17, color: _lime), const SizedBox(width: 6)],
          Expanded(child: Text(text, style: const TextStyle(color: _lime, fontSize: 14.5, fontWeight: FontWeight.w800, letterSpacing: 0.2))),
        ]),
      );

  Widget chip(String text, Color color, {bool filled = false, IconData? icon}) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
        decoration: BoxDecoration(
          color: filled ? color : color.withOpacity(0.12),
          border: Border.all(color: color.withOpacity(filled ? 1 : 0.45)),
          borderRadius: BorderRadius.circular(20),
        ),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          if (icon != null) ...[Icon(icon, size: 12, color: filled ? _navy : color), const SizedBox(width: 4)],
          Flexible(child: Text(text, style: TextStyle(color: filled ? _navy : color, fontSize: 11.5, fontWeight: FontWeight.w800))),
        ]),
      );

  /// The top of the page: a drawn trophy and how many awards the driver has, with one small medal per gold, silver and bronze.
  Widget trophyHeader(AwardsSummary data) {
    final count = data.mine.length;
    if (count == 0) return const SizedBox.shrink();
    final tones = [for (final award in data.mine) awardTone('${award['kind']}', _intOrNull(award['rank']))];
    return Container(
      key: const Key('awards-trophy'),
      margin: const EdgeInsets.only(bottom: 12),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        gradient: const LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xff2c4a63), Color(0xff15283a)]),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: _gold.withOpacity(0.35)),
        boxShadow: const [BoxShadow(color: Color(0x40000000), blurRadius: 18, offset: Offset(0, 8))],
      ),
      child: Stack(children: [
        PositionedDirectional(
          top: -50,
          start: -30,
          child: IgnorePointer(
            child: Container(
              width: 170,
              height: 170,
              decoration: BoxDecoration(shape: BoxShape.circle, gradient: RadialGradient(colors: [_gold.withOpacity(0.28), _gold.withOpacity(0)])),
            ),
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(14),
          child: Row(children: [
            const SizedBox(width: 72, height: 72, child: CustomPaint(painter: AwardsTrophyPainter())),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(t('$count awards won', 'عدد جوائزك: $count', 'آپ کے اعزازات: $count'),
                    style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w900)),
                const SizedBox(height: 3),
                Text(t('Thank you for driving safely.', 'شكرًا لقيادتك الآمنة.', 'محفوظ ڈرائیونگ کا شکریہ۔'),
                    style: const TextStyle(color: Colors.white70, fontSize: 12.5)),
                const SizedBox(height: 8),
                Wrap(spacing: 4, runSpacing: 4, children: [
                  for (final tone in tones.take(12))
                    Container(
                      width: 16,
                      height: 16,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        gradient: _metal(awardColor(tone)),
                        border: Border.all(color: Colors.black26),
                      ),
                    ),
                ]),
              ]),
            ),
          ]),
        ),
      ]),
    );
  }

  Widget awardCard(Map<String, dynamic> award) {
    final kind = '${award['kind']}';
    final rank = _intOrNull(award['rank']);
    final month = '${award['month']}';
    final tone = awardTone(kind, rank);
    final color = awardColor(tone);
    final number = '${award['certificate_no'] ?? ''}'.trim();
    final company = '${award['company_name'] ?? ''}'.trim();
    return panel(
      key: Key('award-$month-$kind'),
      border: color,
      tint: color,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AwardsMedal(tone: tone, size: 46),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(awardTitle(widget.language, kind, rank), style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w900)),
                    const SizedBox(height: 4),
                    Row(mainAxisSize: MainAxisSize.min, children: [
                      Icon(Icons.calendar_month_rounded, size: 14, color: color),
                      const SizedBox(width: 4),
                      Flexible(child: Text(awardsMonthTitle(widget.language, month), style: TextStyle(color: color, fontSize: 12.5, fontWeight: FontWeight.w800))),
                    ]),
                    const SizedBox(height: 4),
                    Text(awardsScoreLine(widget.language, _doubleOrNull(award['score']), awardsDirection(award['score_model'])),
                        style: const TextStyle(color: Colors.white70, fontSize: 12.5)),
                    if (company.isNotEmpty) Text(company, style: const TextStyle(color: Colors.white54, fontSize: 11.5)),
                  ],
                ),
              ),
            ],
          ),
          if (number.isNotEmpty) ...[
            const SizedBox(height: 10),
            // The certificate as a small ticket: an icon, the words and the number, always left to right.
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
              decoration: BoxDecoration(color: Colors.black.withOpacity(0.22), borderRadius: BorderRadius.circular(10), border: Border.all(color: color.withOpacity(0.30))),
              child: Row(children: [
                Icon(Icons.workspace_premium_rounded, size: 18, color: color),
                const SizedBox(width: 8),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(t('Certificate number', 'رقم الشهادة', 'سرٹیفکیٹ نمبر'), style: const TextStyle(color: Colors.white54, fontSize: 11)),
                    Text(number,
                        key: Key('award-number-$month-$kind'),
                        textDirection: TextDirection.ltr,
                        style: const TextStyle(color: Colors.white, fontFamily: 'monospace', fontSize: 13, letterSpacing: 1, fontWeight: FontWeight.w700)),
                  ]),
                ),
              ]),
            ),
          ],
        ],
      ),
    );
  }

  Widget rollRow(int index, Map<String, dynamic> item, String direction) {
    final kind = '${item['kind']}';
    final rank = _intOrNull(item['rank']);
    final tone = awardTone(kind, rank);
    final color = awardColor(tone);
    final mine = item['is_me'] == true;
    final nameHidden = mine ? hideName : item['name'] == null;
    final podium = tone != 'roll';
    return Container(
      key: Key('roll-$index'),
      margin: const EdgeInsets.only(bottom: 7),
      padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 9),
      decoration: _cardDecoration(border: mine ? _lime : null, tint: mine ? _lime : null, radius: 14),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Container(
            width: 34,
            height: 34,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              gradient: podium ? _metal(color) : null,
              color: podium ? null : Colors.white.withOpacity(0.08),
              border: Border.all(color: podium ? Colors.black26 : Colors.white24),
            ),
            child: rank != null && kind != 'most_improved'
                ? Text('$rank', style: TextStyle(color: podium ? _navy : Colors.white, fontSize: 14, fontWeight: FontWeight.w900))
                : Icon(awardIcon(tone), color: _navy, size: 18),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(awardsRollName(widget.language, item),
                    style: TextStyle(color: nameHidden && !mine ? Colors.white54 : Colors.white, fontSize: 14.5, fontWeight: FontWeight.w800)),
                if (kind == 'most_improved')
                  Text(awardTitle(widget.language, kind, rank), style: TextStyle(color: color, fontSize: 12.5, fontWeight: FontWeight.w700)),
                Text(awardsScoreLine(widget.language, _doubleOrNull(item['score']), direction), style: const TextStyle(color: Colors.white60, fontSize: 12)),
                if (mine)
                  Padding(
                    padding: const EdgeInsets.only(top: 5),
                    child: Wrap(spacing: 6, runSpacing: 5, children: [
                      chip(t('You', 'أنت', 'آپ'), _lime, filled: true),
                      if (hideName) chip(t('Your name is hidden from other drivers', 'اسمك مخفي عن السائقين الآخرين', 'آپ کا نام دوسرے ڈرائیورز سے چھپا ہوا ہے'), Colors.white70, icon: Icons.visibility_off_rounded),
                    ]),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget rollSection(AwardsSummary data) {
    final current = roll;
    final items = current == null ? <Map<String, dynamic>>[] : _maps(current['items']);
    final direction = current == null ? 'higher_is_better' : '${current['score_direction'] ?? 'higher_is_better'}';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        heading(
            current == null
                ? t('Honour roll', 'لوحة الشرف', 'اعزازی فہرست')
                : '${t('Honour roll', 'لوحة الشرف', 'اعزازی فہرست')} · ${awardsMonthTitle(widget.language, rollMonth)}',
            icon: Icons.leaderboard_rounded),
        if (data.months.length > 1)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Wrap(spacing: 6, runSpacing: 6, children: [
              for (final month in data.months)
                InkWell(
                  key: Key('month-$month'),
                  borderRadius: BorderRadius.circular(20),
                  onTap: rollLoading ? null : () => chooseMonth(month),
                  child: chip(awardsMonthTitle(widget.language, month), month == rollMonth ? _lime : Colors.white60, filled: month == rollMonth),
                ),
            ]),
          ),
        if (rollLoading) const Padding(padding: EdgeInsets.only(bottom: 10), child: LinearProgressIndicator(color: _lime)),
        if (current == null)
          panel(
            child: emptyState(
                Icons.leaderboard_outlined,
                t('No honour roll has been published yet. When your fleet manager publishes a month, the safest drivers appear here.',
                    'لم يتم نشر لوحة شرف بعد. عندما ينشر مدير الأسطول شهرًا، يظهر هنا أكثر السائقين أمانًا.',
                    'ابھی کوئی اعزازی فہرست شائع نہیں ہوئی۔ جب فلیٹ مینیجر کوئی مہینہ شائع کرے گا تو سب سے محفوظ ڈرائیورز یہاں نظر آئیں گے۔')),
          )
        else if (items.isEmpty)
          panel(child: emptyState(Icons.leaderboard_outlined, t('Nobody is on the honour roll of this month.', 'لا أحد في لوحة الشرف لهذا الشهر.', 'اس مہینے کی اعزازی فہرست میں کوئی نہیں۔')))
        else
          for (var i = 0; i < items.length; i++) rollRow(i, items[i], direction),
      ],
    );
  }

  /// The driver's badges as chips, and how far the next "kilometres without an event" level is. Nothing when there is nothing to show.
  Widget badgesSection(Map<String, dynamic> data) {
    final badges = _maps(data['badges']);
    final next = _intOrNull(data['safe_km_next']);
    final safeKm = _doubleOrNull(data['safe_km']) ?? 0;
    if (badges.isEmpty && next == null) return const SizedBox.shrink();
    return Column(key: const Key('awards-badges'), crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      heading(t('My badges', 'شاراتي', 'میرے بیجز'), icon: Icons.verified_rounded),
      panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (badges.isNotEmpty)
            Wrap(spacing: 7, runSpacing: 7, children: [
              for (final badge in badges)
                KeyedSubtree(
                  key: Key('badge-${badge['key']}'),
                  child: chip(badgeTitle(widget.language, '${badge['key']}', _intOrNull(badge['count']) ?? 1), badgeColor('${badge['key']}'), icon: badgeIcon('${badge['key']}')),
                ),
            ])
          else
            Text(t('No badges yet. Drive safely and they will appear here.', 'لا شارات بعد. قُد بأمان وستظهر هنا.', 'ابھی کوئی بیج نہیں۔ محفوظ ڈرائیونگ کریں، وہ یہاں نظر آئیں گے۔'),
                style: const TextStyle(color: Colors.white70, fontSize: 13)),
          if (next != null) ...[
            const SizedBox(height: 10),
            Text(
                t('${safeKm.round()} km since your last driving event. Next badge at $next km.', '${safeKm.round()} كم منذ آخر مخالفة قيادة. الشارة التالية عند $next كم.',
                    'آخری ڈرائیونگ واقعے کے بعد ${safeKm.round()} کلومیٹر۔ اگلا بیج $next کلومیٹر پر۔'),
                key: const Key('badge-next'),
                style: const TextStyle(color: Colors.white70, fontSize: 12.5)),
            const SizedBox(height: 6),
            ClipRRect(
              borderRadius: BorderRadius.circular(6),
              child: LinearProgressIndicator(value: (safeKm / next).clamp(0.0, 1.0).toDouble(), minHeight: 6, color: _lime, backgroundColor: Colors.white12),
            ),
          ],
        ]),
      ),
    ]);
  }

  /// One challenge: its name and rule, the time left, the reward, the top three, and the driver's own place.
  Widget challengeCard(Map<String, dynamic> challenge) {
    final rule = '${challenge['rule'] ?? ''}';
    final state = '${challenge['state'] ?? ''}';
    final top = _maps(challenge['top']);
    final mine = challenge['me'];
    final me = mine is Map ? Map<String, dynamic>.from(mine) : null;
    final reward = '${challenge['reward'] ?? ''}';
    final myRank = me == null ? null : _intOrNull(me['rank']);
    return panel(
      key: Key('challenge-${challenge['id']}'),
      border: state == 'active' ? _lime : null,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('${challenge['name'] ?? ''}', style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        Wrap(spacing: 6, runSpacing: 6, children: [
          chip(challengeRuleTitle(widget.language, rule), _lime),
          chip(challengeTimeLine(widget.language, state, _intOrNull(challenge['days_left']) ?? 0), state == 'active' ? _gold : _silver, icon: Icons.schedule_rounded),
        ]),
        if (reward.isNotEmpty) ...[
          const SizedBox(height: 8),
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Icon(Icons.card_giftcard_rounded, color: _gold, size: 16),
            const SizedBox(width: 6),
            Expanded(child: Text(reward, style: const TextStyle(color: Colors.white70, fontSize: 13))),
          ]),
        ],
        const SizedBox(height: 10),
        for (var i = 0; i < top.length; i++)
          Padding(
            key: Key('challenge-${challenge['id']}-top-$i'),
            padding: const EdgeInsets.only(bottom: 6),
            child: Row(children: [
              SizedBox(width: 26, child: Text('${top[i]['rank'] ?? ''}', style: TextStyle(color: top[i]['is_me'] == true ? _lime : Colors.white70, fontSize: 14, fontWeight: FontWeight.w800))),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(
                      top[i]['is_me'] == true
                          ? t('You', 'أنت', 'آپ')
                          : (top[i]['name'] is String ? '${top[i]['name']}' : t('A driver (name hidden)', 'سائق (الاسم مخفي)', 'ایک ڈرائیور (نام پوشیدہ)')),
                      style: TextStyle(color: top[i]['is_me'] == true ? _lime : Colors.white, fontSize: 13.5, fontWeight: top[i]['is_me'] == true ? FontWeight.w800 : FontWeight.w500)),
                  Text(challengeValueText(widget.language, rule, _doubleOrNull(top[i]['value'])), style: const TextStyle(color: Colors.white70, fontSize: 12.5)),
                ]),
              ),
            ]),
          ),
        if (top.isEmpty)
          Text(t('Nobody is ranked yet.', 'لا أحد في الترتيب بعد.', 'ابھی کوئی درجہ بندی میں نہیں۔'), style: const TextStyle(color: Colors.white70, fontSize: 13)),
        const SizedBox(height: 4),
        Container(
          key: Key('challenge-${challenge['id']}-me'),
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          decoration: BoxDecoration(color: Colors.white.withOpacity(0.06), borderRadius: BorderRadius.circular(10)),
          child: Text(
              challengePlaceLine(widget.language, me, _intOrNull(challenge['ranked']) ?? 0, _doubleOrNull(challenge['least_km']) ?? 0) +
                  (myRank != null && me != null ? ' · ${challengeValueText(widget.language, rule, _doubleOrNull(me['value']))}' : ''),
              style: const TextStyle(color: Colors.white, fontSize: 13.5, fontWeight: FontWeight.w700)),
        ),
      ]),
    );
  }

  /// The company's challenges and last month's cleanest vehicle. Nothing when the company has none.
  Widget challengesSection(Map<String, dynamic> data) {
    final challenges = _maps(data['challenges']);
    final award = data['clean_award'];
    final winners = award is Map ? _maps(award['winners']) : <Map<String, dynamic>>[];
    final cleanMonth = awardsMonthTitle(widget.language, award is Map ? '${award['month'] ?? ''}' : '');
    if (challenges.isEmpty && winners.isEmpty) return const SizedBox.shrink();
    return Column(key: const Key('awards-challenges'), crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (challenges.isNotEmpty) heading(t('Challenges', 'التحديات', 'چیلنجز'), icon: Icons.flag_rounded),
      for (final challenge in challenges) challengeCard(challenge),
      if (winners.isNotEmpty) ...[
        heading(
            t('Cleanest vehicle of $cleanMonth', 'أنظف مركبة في $cleanMonth', '$cleanMonth کی سب سے صاف گاڑی'),
            icon: Icons.cleaning_services_rounded),
        panel(
          key: const Key('awards-clean'),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            for (final winner in winners)
              Padding(
                padding: const EdgeInsets.only(bottom: 5),
                child: Row(children: [
                  SizedBox(width: 26, child: Text('${winner['rank'] ?? ''}', style: const TextStyle(color: Colors.white70, fontSize: 14, fontWeight: FontWeight.w800))),
                  Expanded(
                    child: Text(
                        '${winner['is_me'] == true ? t('You', 'أنت', 'آپ') : (winner['name'] is String ? '${winner['name']}' : t('A driver (name hidden)', 'سائق (الاسم مخفي)', 'ایک ڈرائیور (نام پوشیدہ)'))}'
                        ' · ${challengeValueText(widget.language, 'cleanest_vehicle', _doubleOrNull(winner['days']))}',
                        style: TextStyle(color: winner['is_me'] == true ? _lime : Colors.white, fontSize: 13.5, fontWeight: FontWeight.w600)),
                  ),
                ]),
              ),
          ]),
        ),
      ],
    ]);
  }

  /// A quiet picture and one sentence, for a list that is still empty.
  Widget emptyState(IconData icon, String text) => Row(children: [
        Container(
          width: 40,
          height: 40,
          decoration: BoxDecoration(shape: BoxShape.circle, color: Colors.white.withOpacity(0.06), border: Border.all(color: Colors.white12)),
          child: Icon(icon, color: Colors.white54, size: 21),
        ),
        const SizedBox(width: 12),
        Expanded(child: Text(text, style: const TextStyle(color: Colors.white70, fontSize: 13))),
      ]);

  @override
  Widget build(BuildContext context) {
    final data = summary;
    return Scaffold(
      backgroundColor: _navy,
      appBar: AppBar(
        backgroundColor: _navy,
        foregroundColor: Colors.white,
        title: Text(t('My awards', 'جوائزي', 'میرے اعزازات')),
        actions: [
          IconButton(
            key: const Key('awards-refresh'),
            icon: const Icon(Icons.refresh),
            tooltip: t('Refresh', 'تحديث', 'تازہ کریں'),
            onPressed: loading ? null : refresh,
          ),
        ],
      ),
      body: Directionality(
        textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(14, 8, 14, 16),
          children: [
            if (loading && data == null) const Center(child: CircularProgressIndicator(color: _lime)),
            if (loading && data != null) const Padding(padding: EdgeInsets.only(bottom: 10), child: LinearProgressIndicator(color: _lime)),
            if (message.isNotEmpty)
              panel(
                border: Colors.orangeAccent,
                child: Row(children: [
                  const Icon(Icons.wifi_off_rounded, color: Colors.orangeAccent, size: 20),
                  const SizedBox(width: 10),
                  Expanded(child: Text(message, style: const TextStyle(color: Colors.orangeAccent, fontSize: 13.5, fontWeight: FontWeight.w600))),
                ]),
              ),
            if (data != null) ...[
              trophyHeader(data),
              if (progress != null) badgesSection(progress!),
              if (progress != null) challengesSection(progress!),
              heading(t('My awards', 'جوائزي', 'میرے اعزازات'), icon: Icons.emoji_events_rounded),
              if (data.mine.isEmpty)
                panel(
                  child: emptyState(
                      Icons.emoji_events_outlined,
                      t('No awards yet. Each month your company recognises its safest drivers here. Keep driving safely.',
                          'لا توجد جوائز بعد. تكرّم شركتك كل شهر أكثر سائقيها أمانًا هنا. واصل القيادة بأمان.',
                          'ابھی کوئی اعزاز نہیں۔ ہر ماہ آپ کی کمپنی اپنے سب سے محفوظ ڈرائیورز کو یہاں اعزاز دیتی ہے۔ محفوظ ڈرائیونگ جاری رکھیں۔')),
                )
              else
                for (final award in data.mine) awardCard(award),
              rollSection(data),
            ],
          ],
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// The pictures (drawn, no image files)
// ---------------------------------------------------------------------------------------------------------------------

BoxDecoration _cardDecoration({Color? border, Color? tint, double radius = 18}) => BoxDecoration(
      gradient: LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: tint == null
            ? const [Color(0xff1f3c53), Color(0xff162d40)]
            : [Color.alphaBlend(tint.withOpacity(0.14), const Color(0xff1f3c53)), const Color(0xff162d40)],
      ),
      borderRadius: BorderRadius.circular(radius),
      border: Border.all(color: border == null ? Colors.white.withOpacity(0.08) : border.withOpacity(0.55), width: border == null ? 1 : 1.3),
      boxShadow: const [BoxShadow(color: Color(0x33000000), blurRadius: 14, offset: Offset(0, 6))],
    );

/// A metal shine in [color]: light at the top left, deeper at the bottom right.
Gradient _metal(Color color) => LinearGradient(
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
      colors: [Color.lerp(color, Colors.white, 0.55)!, color, Color.lerp(color, Colors.black, 0.30)!],
      stops: const [0.0, 0.5, 1.0],
    );

/// A medal on two ribbon tails, in the colour of the award (gold, silver, bronze, teal for most improved).
class AwardsMedal extends StatelessWidget {
  const AwardsMedal({super.key, required this.tone, this.size = 46});

  final String tone;
  final double size;

  @override
  Widget build(BuildContext context) {
    final color = awardColor(tone);
    return SizedBox(
      width: size,
      height: size * 1.22,
      child: Stack(alignment: Alignment.topCenter, children: [
        Positioned.fill(child: CustomPaint(painter: _RibbonPainter(color))),
        Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            gradient: _metal(color),
            border: Border.all(color: Color.lerp(color, Colors.white, 0.6)!, width: 2),
            boxShadow: [BoxShadow(color: color.withOpacity(0.45), blurRadius: 12)],
          ),
          child: Icon(awardIcon(tone), color: _navy, size: size * 0.5),
        ),
      ]),
    );
  }
}

class _RibbonPainter extends CustomPainter {
  const _RibbonPainter(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width, h = size.height;
    final dark = Color.lerp(color, Colors.black, 0.35)!;
    final light = Color.lerp(color, Colors.black, 0.15)!;
    Path tail(bool left) {
      double x(double v) => left ? v * w : (1 - v) * w;
      return Path()
        ..moveTo(x(0.30), h * 0.55)
        ..lineTo(x(0.50), h * 0.62)
        ..lineTo(x(0.40), h * 1.00)
        ..lineTo(x(0.29), h * 0.90)
        ..lineTo(x(0.17), h * 0.97)
        ..close();
    }

    canvas.drawPath(tail(true), Paint()..color = dark);
    canvas.drawPath(tail(false), Paint()..color = light);
  }

  @override
  bool shouldRepaint(_RibbonPainter old) => old.color != color;
}

/// A gold trophy with a shine and four small sparkles, drawn on a 100 x 100 grid.
class AwardsTrophyPainter extends CustomPainter {
  const AwardsTrophyPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final scale = size.shortestSide / 100;
    canvas.translate((size.width - 100 * scale) / 2, (size.height - 100 * scale) / 2);
    canvas.scale(scale);
    const gold = LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xfffff1a8), _gold, Color(0xffa8760f)]);
    final fill = Paint()..shader = gold.createShader(const Rect.fromLTWH(10, 10, 80, 80));
    final handles = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5
      ..strokeCap = StrokeCap.round
      ..color = const Color(0xffd3a52a);
    canvas.drawPath(Path()..moveTo(30, 22)..cubicTo(12, 20, 13, 44, 33, 43), handles);
    canvas.drawPath(Path()..moveTo(70, 22)..cubicTo(88, 20, 87, 44, 67, 43), handles);
    canvas.drawPath(
        Path()
          ..moveTo(28, 14)
          ..lineTo(72, 14)
          ..quadraticBezierTo(72, 52, 50, 58)
          ..quadraticBezierTo(28, 52, 28, 14)
          ..close(),
        fill);
    canvas.drawRect(const Rect.fromLTWH(45, 56, 10, 14), fill);
    canvas.drawRRect(RRect.fromRectAndRadius(const Rect.fromLTWH(33, 69, 34, 8), const Radius.circular(3)), fill);
    canvas.drawRRect(RRect.fromRectAndRadius(const Rect.fromLTWH(27, 77, 46, 11), const Radius.circular(3)), Paint()..color = const Color(0xff4a3410));
    canvas.drawRRect(RRect.fromRectAndRadius(const Rect.fromLTWH(38, 80, 24, 5), const Radius.circular(2)), Paint()..color = _gold.withOpacity(0.8));
    canvas.drawPath(
        Path()
          ..moveTo(37, 20)
          ..quadraticBezierTo(37, 40, 45, 50),
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 3
          ..strokeCap = StrokeCap.round
          ..color = Colors.white.withOpacity(0.55));
    void sparkle(double cx, double cy, double r, Color color) {
      canvas.drawPath(
          Path()
            ..moveTo(cx, cy - r)
            ..quadraticBezierTo(cx, cy, cx + r, cy)
            ..quadraticBezierTo(cx, cy, cx, cy + r)
            ..quadraticBezierTo(cx, cy, cx - r, cy)
            ..quadraticBezierTo(cx, cy, cx, cy - r)
            ..close(),
          Paint()..color = color);
    }

    sparkle(12, 12, 6, Colors.white.withOpacity(0.9));
    sparkle(88, 9, 4.5, _lime);
    sparkle(91, 58, 5, Colors.white.withOpacity(0.7));
    sparkle(9, 62, 3.5, _lime);
  }

  @override
  bool shouldRepaint(AwardsTrophyPainter old) => false;
}
