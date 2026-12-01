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
  return error.toString();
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
  Map<String, dynamic>? roll;
  String rollMonth = '';
  bool hideName = false;
  bool loading = true;
  bool rollLoading = false;
  bool savingName = false;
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
      if (!mounted) return;
      final latest = result.latest;
      setState(() {
        summary = result;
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

  Future<void> changeHideName(bool value) async {
    if (savingName) return;
    final before = hideName;
    setState(() {
      hideName = value;
      savingName = true;
      message = '';
    });
    try {
      final stored = await widget.api.setHideName(value);
      if (!mounted) return;
      setState(() {
        hideName = stored;
        savingName = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        hideName = before;
        savingName = false;
        message = awardsProblemText(widget.language, error);
      });
    }
  }

  Widget panel({required Widget child, Color? border, Key? key}) => Container(
        key: key,
        margin: const EdgeInsets.only(bottom: 12),
        padding: const EdgeInsets.all(15),
        decoration: BoxDecoration(color: _blue, borderRadius: BorderRadius.circular(15), border: Border.all(color: border ?? Colors.white12)),
        child: child,
      );

  Widget heading(String text) => Padding(
        padding: const EdgeInsets.only(top: 6, bottom: 10),
        child: Text(text, style: const TextStyle(color: _lime, fontSize: 15, fontWeight: FontWeight.bold)),
      );

  Widget chip(String text, Color color) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
        decoration: BoxDecoration(border: Border.all(color: color), borderRadius: BorderRadius.circular(20)),
        child: Text(text, style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w600)),
      );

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
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          CircleAvatar(radius: 22, backgroundColor: color, child: Icon(awardIcon(tone), color: _navy, size: 24)),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(awardTitle(widget.language, kind, rank), style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.bold)),
                const SizedBox(height: 3),
                Text(awardsMonthTitle(widget.language, month), style: TextStyle(color: color, fontWeight: FontWeight.w600)),
                const SizedBox(height: 6),
                Text(awardsScoreLine(widget.language, _doubleOrNull(award['score']), awardsDirection(award['score_model'])),
                    style: const TextStyle(color: Colors.white70)),
                if (company.isNotEmpty) Text(company, style: const TextStyle(color: Colors.white54, fontSize: 12)),
                if (number.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text(t('Certificate number', 'رقم الشهادة', 'سرٹیفکیٹ نمبر'), style: const TextStyle(color: Colors.white54, fontSize: 12)),
                  Text(number,
                      key: Key('award-number-$month-$kind'),
                      textDirection: TextDirection.ltr,
                      style: const TextStyle(color: Colors.white, fontFamily: 'monospace', letterSpacing: 1, fontWeight: FontWeight.w600)),
                ],
              ],
            ),
          ),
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
    return Container(
      key: Key('roll-$index'),
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: _blue, borderRadius: BorderRadius.circular(13), border: Border.all(color: mine ? _lime : Colors.white12)),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          CircleAvatar(
            radius: 18,
            backgroundColor: color,
            child: rank != null && kind != 'most_improved'
                ? Text('$rank', style: const TextStyle(color: _navy, fontWeight: FontWeight.bold))
                : Icon(awardIcon(tone), color: _navy, size: 20),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(awardsRollName(widget.language, item),
                    style: TextStyle(color: nameHidden && !mine ? Colors.white54 : Colors.white, fontSize: 16, fontWeight: FontWeight.bold)),
                if (kind == 'most_improved')
                  Text(awardTitle(widget.language, kind, rank), style: TextStyle(color: color, fontWeight: FontWeight.w600)),
                Text(awardsScoreLine(widget.language, _doubleOrNull(item['score']), direction), style: const TextStyle(color: Colors.white70, fontSize: 13)),
                if (mine)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Wrap(spacing: 8, runSpacing: 6, children: [
                      chip(t('You', 'أنت', 'آپ'), _lime),
                      if (hideName) chip(t('Your name is hidden from other drivers', 'اسمك مخفي عن السائقين الآخرين', 'آپ کا نام دوسرے ڈرائیورز سے چھپا ہوا ہے'), Colors.white70),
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
        heading(current == null
            ? t('Honour roll', 'لوحة الشرف', 'اعزازی فہرست')
            : '${t('Honour roll', 'لوحة الشرف', 'اعزازی فہرست')} · ${awardsMonthTitle(widget.language, rollMonth)}'),
        if (data.months.length > 1)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Wrap(spacing: 8, runSpacing: 8, children: [
              for (final month in data.months)
                InkWell(
                  key: Key('month-$month'),
                  borderRadius: BorderRadius.circular(20),
                  onTap: rollLoading ? null : () => chooseMonth(month),
                  child: chip(awardsMonthTitle(widget.language, month), month == rollMonth ? _lime : Colors.white54),
                ),
            ]),
          ),
        if (rollLoading) const Padding(padding: EdgeInsets.only(bottom: 10), child: LinearProgressIndicator(color: _lime)),
        if (current == null)
          panel(
            child: Text(
                t('No honour roll has been published yet. When your fleet manager publishes a month, the safest drivers appear here.',
                    'لم يتم نشر لوحة شرف بعد. عندما ينشر مدير الأسطول شهرًا، يظهر هنا أكثر السائقين أمانًا.',
                    'ابھی کوئی اعزازی فہرست شائع نہیں ہوئی۔ جب فلیٹ مینیجر کوئی مہینہ شائع کرے گا تو سب سے محفوظ ڈرائیورز یہاں نظر آئیں گے۔'),
                style: const TextStyle(color: Colors.white70)),
          )
        else if (items.isEmpty)
          panel(child: Text(t('Nobody is on the honour roll of this month.', 'لا أحد في لوحة الشرف لهذا الشهر.', 'اس مہینے کی اعزازی فہرست میں کوئی نہیں۔'), style: const TextStyle(color: Colors.white70)))
        else
          for (var i = 0; i < items.length; i++) rollRow(i, items[i], direction),
      ],
    );
  }

  // A switch row paints its touch feedback on the nearest Material, so this card is a Material itself (a coloured box around it would
  // hide the feedback, and Flutter refuses that in debug builds).
  Widget privacyPanel() => Container(
        margin: const EdgeInsets.only(bottom: 12),
        decoration: BoxDecoration(borderRadius: BorderRadius.circular(15), border: Border.all(color: Colors.white12)),
        child: Material(
          color: _blue,
          borderRadius: BorderRadius.circular(15),
          clipBehavior: Clip.antiAlias,
          child: Padding(
            padding: const EdgeInsets.all(15),
            child: SwitchListTile.adaptive(
              key: const Key('awards-hide-name'),
              contentPadding: EdgeInsets.zero,
              activeColor: _lime,
              title: Text(t('Hide my name from other drivers', 'إخفاء اسمي عن السائقين الآخرين', 'میرا نام دوسرے ڈرائیورز سے چھپائیں'),
                  style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
              subtitle: Text(
                  t('On the honour roll other drivers will see "A driver" instead of your name. Your fleet manager still sees your name.',
                      'في لوحة الشرف سيرى السائقون الآخرون «سائق» بدل اسمك. يبقى اسمك ظاهرًا لمدير الأسطول.',
                      'اعزازی فہرست میں دوسرے ڈرائیورز کو آپ کے نام کی جگہ "ایک ڈرائیور" نظر آئے گا۔ فلیٹ مینیجر کو آپ کا نام پھر بھی نظر آئے گا۔'),
                  style: const TextStyle(color: Colors.white70, fontSize: 13)),
              value: hideName,
              onChanged: savingName ? null : changeHideName,
            ),
          ),
        ),
      );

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
          padding: const EdgeInsets.all(16),
          children: [
            if (loading && data == null) const Center(child: CircularProgressIndicator(color: _lime)),
            if (loading && data != null) const Padding(padding: EdgeInsets.only(bottom: 10), child: LinearProgressIndicator(color: _lime)),
            if (message.isNotEmpty)
              panel(child: Text(message, style: const TextStyle(color: Colors.orangeAccent))),
            if (data != null) ...[
              heading(t('My awards', 'جوائزي', 'میرے اعزازات')),
              if (data.mine.isEmpty)
                panel(
                  child: Text(
                      t('No awards yet. Each month your company recognises its safest drivers here. Keep driving safely.',
                          'لا توجد جوائز بعد. تكرّم شركتك كل شهر أكثر سائقيها أمانًا هنا. واصل القيادة بأمان.',
                          'ابھی کوئی اعزاز نہیں۔ ہر ماہ آپ کی کمپنی اپنے سب سے محفوظ ڈرائیورز کو یہاں اعزاز دیتی ہے۔ محفوظ ڈرائیونگ جاری رکھیں۔'),
                      style: const TextStyle(color: Colors.white70)),
                )
              else
                for (final award in data.mine) awardCard(award),
              rollSection(data),
              privacyPanel(),
            ],
          ],
        ),
      ),
    );
  }
}
