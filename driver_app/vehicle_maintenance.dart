// Periodic maintenance: the history of the vehicle the driver is linked to, its service reminders and warranties, and two buttons for
// the driver: a NEW BATTERY and NEW TYRES, each with the CURRENT odometer, the date, an optional warranty and photos of the invoice and
// the warranty card. A record without an invoice is flagged and the invoice can be added later from the same page.
//
// Like the vehicle handover this is online-only: nothing is saved on the phone (no draft, no photo queue). The camera's temporary file
// is deleted as soon as it has been read, and the photos live in memory until the server has them. The server decides what the driver
// may do (only the vehicle he is linked to, only battery and tyres, only his own files), so a stale screen can never change more.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:image_picker/image_picker.dart';
import 'nuqati_adaptive.dart';
import 'nuqati_network.dart';

const Color _navy = Color(0xff0d1d2c);
const Color _blue = Color(0xff1b3548);
const Color _lime = Color(0xffc3ec61);

/// The server refuses a stored file over 950 000 bytes; the phone says so before it sends.
const int maxServicePhotoBytes = 950000;

// ---------------------------------------------------------------------------------------------------------------------
// Words and small rules. They are plain functions so the tests can check them without drawing anything.
// ---------------------------------------------------------------------------------------------------------------------

String maintenanceText(String language, String en, String ar, [String? ur]) =>
    language == 'ar' ? ar : (language == 'ur' ? (ur ?? ar) : en);

String serviceKindName(String language, String kind) {
  switch (kind) {
    case 'BATTERY':
      return maintenanceText(language, 'Battery', 'البطارية', 'بیٹری');
    case 'TYRES':
      return maintenanceText(language, 'Tyres', 'الإطارات', 'ٹائر');
    case 'ENGINE_OIL':
      return maintenanceText(language, 'Engine oil', 'زيت المحرك', 'انجن آئل');
    case 'SPARK_PLUGS':
      return maintenanceText(language, 'Spark plugs', 'شمعات الاحتراق (البواجي)', 'اسپارک پلگ');
    case 'TRANSMISSION_OIL':
      return maintenanceText(language, 'Gear oil', 'زيت ناقل الحركة (القير)', 'گیئر آئل');
    default:
      return kind;
  }
}

String warrantyStatusName(String language, String status) {
  switch (status) {
    case 'active':
      return maintenanceText(language, 'Active', 'ساري', 'فعال');
    case 'expiring':
      return maintenanceText(language, 'Ends within 30 days', 'ينتهي خلال ٣٠ يومًا', '30 دن میں ختم');
    case 'expired':
      return maintenanceText(language, 'Expired', 'منتهٍ', 'ختم ہو چکی');
    default:
      return maintenanceText(language, 'No warranty', 'بلا ضمان', 'وارنٹی نہیں');
  }
}

String scheduleStatusName(String language, String status) {
  switch (status) {
    case 'OK':
      return maintenanceText(language, 'OK', 'سليم', 'ٹھیک');
    case 'DUE_SOON':
      return maintenanceText(language, 'Due soon', 'قريبة الاستحقاق', 'جلد واجب');
    case 'OVERDUE':
      return maintenanceText(language, 'Overdue', 'متأخرة', 'مقررہ وقت گزر چکا');
    default:
      return maintenanceText(language, 'Enter odometer', 'أدخل العداد', 'اوڈومیٹر درج کریں');
  }
}

/// 84000 -> "84,000"; null -> "—".
String formatKm(num? value) {
  if (value == null) return '—';
  return value.round().toString().replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (match) => ',');
}

/// The colour level of a service reminder's status word.
NuqatiLevel scheduleLevel(String status) {
  switch (status) {
    case 'OK':
      return NuqatiLevel.ok;
    case 'DUE_SOON':
      return NuqatiLevel.soon;
    case 'OVERDUE':
      return NuqatiLevel.overdue;
    default:
      return NuqatiLevel.info;
  }
}

/// The colour level of a warranty's status word.
NuqatiLevel warrantyLevel(String status) {
  switch (status) {
    case 'active':
      return NuqatiLevel.ok;
    case 'expiring':
      return NuqatiLevel.soon;
    case 'expired':
      return NuqatiLevel.overdue;
    default:
      return NuqatiLevel.info;
  }
}

/// How much of a service interval has been driven, 0 to 1 (a bar): null when the reminder has no usable numbers.
double? serviceProgress(Map<String, dynamic> schedule) {
  final interval = _num(schedule['interval_km']);
  final last = _num(schedule['last_service_km']);
  final current = _num(schedule['current_odometer_km']);
  if (interval == null || interval <= 0 || last == null || current == null) return null;
  return ((current - last) / interval).clamp(0.0, 1.0).toDouble();
}

/// "8,027 km left" / "Overdue by 4,000 km": the one number a driver needs from a reminder.
String remainingText(String language, num? remaining) {
  String t(String en, String ar, [String? ur]) => maintenanceText(language, en, ar, ur);
  if (remaining == null) return t('Enter the odometer to see this', 'أدخل العداد لعرض هذا', 'یہ دیکھنے کے لیے اوڈومیٹر درج کریں');
  final km = formatKm(remaining.abs());
  if (remaining <= 0) return t('Overdue by $km km', 'متأخرة بمقدار $km كم', '$km کلومیٹر کی تاخیر');
  return t('$km km left', 'المتبقي $km كم', '$km کلومیٹر باقی');
}

/// Most urgent first: overdue, then due soon, then fine, then unknown; inside a group the one with the least distance left first.
List<Map<String, dynamic>> sortSchedules(List<Map<String, dynamic>> schedules) {
  int rank(Map<String, dynamic> s) {
    switch ('${s['status']}') {
      case 'OVERDUE':
        return 0;
      case 'DUE_SOON':
        return 1;
      case 'OK':
        return 2;
      default:
        return 3;
    }
  }

  final sorted = List<Map<String, dynamic>>.of(schedules);
  sorted.sort((a, b) {
    final byRank = rank(a).compareTo(rank(b));
    if (byRank != 0) return byRank;
    return (_num(a['remaining_km']) ?? double.infinity).compareTo(_num(b['remaining_km']) ?? double.infinity);
  });
  return sorted;
}

/// The one answer at the top of the page.
class MaintenanceSummary {
  const MaintenanceSummary(this.level, this.title, this.subtitle);
  final NuqatiLevel level;
  final String title;
  final String? subtitle;
}

/// "All services are up to date" / "Engine oil is overdue" / "2 services are due soon", with the nearest one named. Null when there
/// are no reminders at all.
MaintenanceSummary? maintenanceSummary(String language, List<Map<String, dynamic>> schedules) {
  if (schedules.isEmpty) return null;
  String t(String en, String ar, [String? ur]) => maintenanceText(language, en, ar, ur);
  String name(Map<String, dynamic> s) => serviceKindName(language, '${s['service_type']}');
  final sorted = sortSchedules(schedules);
  final overdue = sorted.where((s) => s['status'] == 'OVERDUE').toList();
  final soon = sorted.where((s) => s['status'] == 'DUE_SOON').toList();
  final known = sorted.where((s) => s['status'] == 'OK').toList();
  if (overdue.isNotEmpty) {
    final names = overdue.take(3).map(name).join(' · ');
    if (overdue.length == 1) {
      return MaintenanceSummary(NuqatiLevel.overdue, t('Overdue: ${name(overdue.first)}', 'متأخرة: ${name(overdue.first)}', 'تاخیر: ${name(overdue.first)}'), remainingText(language, _num(overdue.first['remaining_km'])));
    }
    return MaintenanceSummary(NuqatiLevel.overdue, t('${overdue.length} services are overdue', '${overdue.length} صيانات متأخرة', '${overdue.length} سروسز کا وقت گزر چکا'), names);
  }
  if (soon.isNotEmpty) {
    if (soon.length == 1) {
      return MaintenanceSummary(NuqatiLevel.soon, t('Due soon: ${name(soon.first)}', 'قريبة: ${name(soon.first)}', 'جلد واجب: ${name(soon.first)}'), remainingText(language, _num(soon.first['remaining_km'])));
    }
    return MaintenanceSummary(NuqatiLevel.soon, t('${soon.length} services are due soon', '${soon.length} صيانات قريبة', '${soon.length} سروسز جلد واجب ہیں'), soon.take(3).map(name).join(' · '));
  }
  if (known.isEmpty) {
    return MaintenanceSummary(NuqatiLevel.info, t('Waiting for the odometer reading', 'بانتظار قراءة العداد', 'اوڈومیٹر ریڈنگ کا انتظار'), null);
  }
  final next = known.first;
  final km = formatKm(_num(next['remaining_km']));
  return MaintenanceSummary(
      NuqatiLevel.ok,
      t('All services are up to date', 'جميع الصيانات في موعدها', 'تمام سروسز وقت پر ہیں'),
      t('Next: ${name(next)} in $km km', 'التالي: ${name(next)} بعد $km كم', 'اگلی: ${name(next)} — $km کلومیٹر بعد'));
}

String isoDay(DateTime day) =>
    '${day.year.toString().padLeft(4, '0')}-${day.month.toString().padLeft(2, '0')}-${day.day.toString().padLeft(2, '0')}';

/// 'YYYY-MM-DD' -> that day, or null when it is not a real calendar day.
DateTime? parseIsoDay(String value) {
  final match = RegExp(r'^(\d{4})-(\d{2})-(\d{2})$').firstMatch(value);
  if (match == null) return null;
  final year = int.parse(match.group(1)!);
  final month = int.parse(match.group(2)!);
  final day = int.parse(match.group(3)!);
  final made = DateTime(year, month, day);
  return (made.year == year && made.month == month && made.day == day) ? made : null;
}

/// 'image/png' when the bytes start like a PNG, otherwise 'image/jpeg' (what the camera makes). The server checks the real bytes.
String photoMimeType(Uint8List bytes) =>
    (bytes.length > 4 && bytes[0] == 0x89 && bytes[1] == 0x50 && bytes[2] == 0x4e && bytes[3] == 0x47) ? 'image/png' : 'image/jpeg';

Map<String, String> attachmentFor(String category, Uint8List bytes) =>
    {'category': category, 'mime_type': photoMimeType(bytes), 'data_base64': base64Encode(bytes)};

/// null when the form can be sent, otherwise the first thing the driver must fix (the server repeats these rules).
String? serviceFormProblem({
  required String language,
  required String odometerText,
  required double? currentKm,
  required DateTime date,
  required DateTime today,
  required String monthsText,
  required String detail,
}) {
  String t(String en, String ar, [String? ur]) => maintenanceText(language, en, ar, ur);
  final km = double.tryParse(odometerText.trim());
  if (km == null || km < 0 || km > 3000000) {
    return t('Enter the current odometer reading in km.', 'أدخل قراءة العداد الحالية بالكيلومتر.',
        'موجودہ اوڈومیٹر ریڈنگ کلومیٹر میں درج کریں۔');
  }
  if (currentKm != null && km < currentKm) {
    return t('The odometer cannot be lower than the recorded ${formatKm(currentKm)} km.',
        'لا يمكن أن تكون القراءة أقل من المسجل (${formatKm(currentKm)} كم).',
        'ریڈنگ درج شدہ ${formatKm(currentKm)} کلومیٹر سے کم نہیں ہو سکتی۔');
  }
  final days = DateTime.utc(date.year, date.month, date.day)
      .difference(DateTime.utc(today.year, today.month, today.day))
      .inDays;
  if (days > 1) {
    return t('The service date cannot be in the future.', 'تاريخ التركيب لا يمكن أن يكون في المستقبل.',
        'تاریخ مستقبل میں نہیں ہو سکتی۔');
  }
  if (days < -365 * 15) {
    return t('The service date is more than 15 years ago.', 'تاريخ التركيب أقدم من ١٥ سنة.', 'تاریخ 15 سال سے پرانی ہے۔');
  }
  final months = monthsText.trim();
  if (months.isNotEmpty) {
    final value = int.tryParse(months);
    if (value == null || value < 0 || value > 120) {
      return t('The warranty is between 0 and 120 months.', 'مدة الضمان بين 0 و120 شهرًا.', 'وارنٹی 0 سے 120 ماہ کے درمیان ہو۔');
    }
  }
  if (detail.trim().length > 240) {
    return t('The note is longer than 240 characters.', 'الملاحظة أطول من 240 حرفًا.', 'نوٹ 240 حروف سے لمبا ہے۔');
  }
  return null;
}

/// A sentence for the driver for whatever went wrong. The server's own message is kept (it already says what to fix).
String maintenanceProblemText(String language, Object error) {
  String t(String en, String ar, [String? ur]) => maintenanceText(language, en, ar, ur);
  if (error is SocketException) {
    return t('No internet connection. Nothing was saved on the phone. Reconnect and try again.',
        'لا يوجد اتصال بالإنترنت. لم يُحفظ شيء على الهاتف. أعد الاتصال وحاول مجددًا.',
        'انٹرنیٹ نہیں ہے۔ فون پر کچھ محفوظ نہیں ہوا۔ دوبارہ کنیکٹ کر کے کوشش کریں۔');
  }
  if (error is TimeoutException) {
    return t('The server did not answer in time. Open the history to see whether it was saved before you try again.',
        'لم يرد الخادم في الوقت المناسب. افتح السجل لترى هل تم الحفظ قبل أن تحاول مجددًا.',
        'سرور نے وقت پر جواب نہیں دیا۔ دوبارہ کوشش سے پہلے ہسٹری میں دیکھیں کہ محفوظ ہوا یا نہیں۔');
  }
  if (error is ServiceApiError) return error.message;
  // anything else is reported to support and said politely, with a reference (nuqati_network.dart)
  return nuqatiUserMessage(language, error);
}

// ---------------------------------------------------------------------------------------------------------------------
// The server and the camera. The real ones are below; the tests give fakes.
// ---------------------------------------------------------------------------------------------------------------------

class ServiceApiError implements Exception {
  const ServiceApiError(this.message, {this.status});
  final String message;
  final int? status;
  @override
  String toString() => message;
}

/// What the page needs from the server.
abstract class VehicleServiceApi {
  /// The linked vehicle, its schedules, the history and the warranties (GET /api/v1/mobile/service-history).
  Future<Map<String, dynamic>> history();

  /// A new battery or new tyres (POST /api/v1/mobile/service-records).
  Future<Map<String, dynamic>> addRecord(Map<String, dynamic> body);

  /// An invoice or warranty card for a record the driver made himself.
  Future<Map<String, dynamic>> addFiles(int recordId, List<Map<String, String>> attachments);

  Future<List<Map<String, dynamic>>> files(int recordId);

  Future<Uint8List> fileBytes(int recordId, int fileId);
}

class HttpVehicleServiceApi implements VehicleServiceApi {
  HttpVehicleServiceApi({required this.api, required this.accessToken});

  final String api;
  final Future<String?> Function() accessToken;

  Future<Map<String, String>> _headers() async {
    final token = await accessToken();
    if (token == null || token.isEmpty) throw const SocketException('Online authorization required');
    return {'Authorization': 'Bearer $token', 'Content-Type': 'application/json', 'Cache-Control': 'no-store'};
  }

  String _detail(Object? detail, int status) {
    if (detail is String && detail.isNotEmpty) return detail;
    if (detail is List && detail.isNotEmpty) {
      final first = detail.first;
      if (first is Map && first['msg'] is String) return first['msg'] as String;
    }
    return 'HTTP $status';
  }

  Map<String, dynamic> _decode(http.Response response) {
    Map<String, dynamic> result = <String, dynamic>{};
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is Map) result = Map<String, dynamic>.from(decoded);
    } catch (_) {}
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw ServiceApiError(_detail(result['detail'], response.statusCode), status: response.statusCode);
    }
    return result;
  }

  Future<Map<String, dynamic>> _get(String path) async {
    final headers = await _headers();
    final response = await nuqatiHttpGet(Uri.parse('$api$path'), headers: headers, timeout: const Duration(seconds: 20));
    return _decode(response);
  }

  Future<Map<String, dynamic>> _post(String path, Object body) async {
    final headers = await _headers();
    final response = await nuqatiHttpPost(Uri.parse('$api$path'),
        headers: headers, body: jsonEncode(body), timeout: const Duration(seconds: 90));
    return _decode(response);
  }

  @override
  Future<Map<String, dynamic>> history() => _get('/api/v1/mobile/service-history');

  @override
  Future<Map<String, dynamic>> addRecord(Map<String, dynamic> body) => _post('/api/v1/mobile/service-records', body);

  @override
  Future<Map<String, dynamic>> addFiles(int recordId, List<Map<String, String>> attachments) =>
      _post('/api/v1/mobile/service-records/$recordId/attachments', {'attachments': attachments});

  @override
  Future<List<Map<String, dynamic>>> files(int recordId) async {
    final result = await _get('/api/v1/mobile/service-records/$recordId/attachments');
    return _maps(result['items']);
  }

  @override
  Future<Uint8List> fileBytes(int recordId, int fileId) async {
    final headers = await _headers();
    final response = await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/service-records/$recordId/attachments/$fileId'),
        headers: headers, timeout: const Duration(seconds: 25));
    if (response.statusCode != 200) throw ServiceApiError('HTTP ${response.statusCode}', status: response.statusCode);
    return response.bodyBytes;
  }
}

/// One photo from the camera, never stored: the temporary file is deleted as soon as it has been read.
Future<Uint8List?> pickInvoicePhotoFromCamera(String language) async {
  final picker = ImagePicker();
  // Quality 55 at 1500 px keeps an invoice readable at about 100-250 KB; the server makes it smaller still if needed.
  final file = await picker.pickImage(source: ImageSource.camera, imageQuality: 55, maxWidth: 1500, maxHeight: 1500);
  if (file == null) return null;
  Uint8List bytes;
  try {
    bytes = await file.readAsBytes();
  } finally {
    try {
      await File(file.path).delete();
    } catch (_) {}
  }
  if (bytes.length > maxServicePhotoBytes) {
    throw ServiceApiError(maintenanceText(language, 'The photo is too large. Retake it from a little further away.',
        'الصورة كبيرة. التقطها من مسافة أبعد قليلًا.', 'تصویر بہت بڑی ہے۔ تھوڑا دور سے دوبارہ لیں۔'));
  }
  return bytes;
}

Map<String, dynamic> _map(Object? value) => value is Map ? Map<String, dynamic>.from(value) : <String, dynamic>{};

List<Map<String, dynamic>> _maps(Object? value) =>
    value is List ? [for (final item in value) if (item is Map) Map<String, dynamic>.from(item)] : <Map<String, dynamic>>[];

double? _num(Object? value) => value is num ? value.toDouble() : null;

Widget _panel(Widget child) => NuqatiCard(child: child);

Widget _heading(String text, {IconData? icon, String? trailing}) => NuqatiSectionTitle(text: text, icon: icon, trailing: trailing);

/// A wide button whose label wraps instead of overflowing, on a small phone and at a large font size.
Widget _bigButton({required IconData icon, required String label, required VoidCallback? onPressed, bool primary = true, Key? key}) {
  return ElevatedButton(
    key: key,
    onPressed: onPressed,
    style: ElevatedButton.styleFrom(
      backgroundColor: primary ? _lime : _navy,
      foregroundColor: primary ? _navy : Colors.white,
      padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 12),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
    child: Row(
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(icon),
        const SizedBox(width: 8),
        Flexible(child: Text(label, textAlign: TextAlign.center, style: const TextStyle(fontWeight: FontWeight.bold))),
      ],
    ),
  );
}

/// A small outlined button for a card; the label wraps instead of overflowing.
Widget _rowButton({required Key key, required IconData icon, required String label, required VoidCallback? onPressed}) {
  return OutlinedButton(
    key: key,
    onPressed: onPressed,
    style: OutlinedButton.styleFrom(
      foregroundColor: _lime,
      backgroundColor: _lime.withOpacity(0.06),
      side: BorderSide(color: _lime.withOpacity(0.35)),
      padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 12),
      minimumSize: const Size(0, 44),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      mainAxisAlignment: MainAxisAlignment.center,
      children: [
        Icon(icon, size: 18),
        const SizedBox(width: 6),
        Flexible(child: Text(label, textAlign: TextAlign.center, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700))),
      ],
    ),
  );
}

IconData _kindIcon(String kind) {
  switch (kind) {
    case 'BATTERY':
      return Icons.battery_charging_full;
    case 'TYRES':
      return Icons.album;
    default:
      return Icons.build;
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// The page
// ---------------------------------------------------------------------------------------------------------------------

class VehicleMaintenancePage extends StatefulWidget {
  const VehicleMaintenancePage({super.key, required this.language, required this.service, this.pickPhoto, this.today});

  final String language;
  final VehicleServiceApi service;

  /// The camera; the tests give a fake that returns a picture.
  final Future<Uint8List?> Function()? pickPhoto;

  /// Today's date; the tests fix it.
  final DateTime? today;

  @override
  State<VehicleMaintenancePage> createState() => _VehicleMaintenancePageState();
}

class _VehicleMaintenancePageState extends State<VehicleMaintenancePage> {
  Map<String, dynamic>? data;
  bool loading = true;
  bool busy = false;
  String message = '';
  int? errorStatus;

  bool get rtl => widget.language != 'en';
  String t(String en, String ar, [String? ur]) => maintenanceText(widget.language, en, ar, ur);

  @override
  void initState() {
    super.initState();
    unawaited(refresh());
  }

  Future<Uint8List?> takePhoto() {
    final custom = widget.pickPhoto;
    if (custom != null) return custom();
    return pickInvoicePhotoFromCamera(widget.language);
  }

  Future<void> refresh() async {
    if (!mounted) return;
    setState(() {
      loading = true;
      message = '';
      errorStatus = null;
    });
    try {
      final result = await widget.service.history();
      if (!mounted) return;
      setState(() {
        data = result;
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        errorStatus = error is ServiceApiError ? error.status : null;
        message = maintenanceProblemText(widget.language, error);
      });
    }
  }

  Future<void> openForm(String kind) async {
    final vehicle = _map(data?['vehicle']);
    final saved = await Navigator.of(context).push<bool>(MaterialPageRoute<bool>(
      builder: (_) => ServiceRecordForm(
        language: widget.language,
        kind: kind,
        service: widget.service,
        currentKm: _num(vehicle['odometer_km']),
        pickPhoto: widget.pickPhoto,
        today: widget.today,
      ),
    ));
    if (saved == true && mounted) {
      await refresh();
      if (mounted) {
        setState(() => message = t('Saved. It is now in the vehicle history.', 'تم الحفظ. أصبح في سجل المركبة.',
            'محفوظ ہو گیا۔ اب یہ گاڑی کی ہسٹری میں ہے۔'));
      }
    }
  }

  Future<void> addInvoiceLater(Map<String, dynamic> record) async {
    if (busy) return;
    final id = (record['id'] as num?)?.toInt();
    if (id == null) return;
    setState(() {
      busy = true;
      message = '';
    });
    try {
      final bytes = await takePhoto();
      if (bytes == null) return;
      await widget.service.addFiles(id, [attachmentFor('invoice', bytes)]);
      if (!mounted) return;
      await refresh();
      if (mounted) {
        setState(() => message = t('The invoice was added.', 'تمت إضافة الفاتورة.', 'انوائس شامل ہو گئی۔'));
      }
    } catch (error) {
      if (mounted) setState(() => message = maintenanceProblemText(widget.language, error));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> viewFiles(Map<String, dynamic> record) async {
    if (busy) return;
    final id = (record['id'] as num?)?.toInt();
    if (id == null) return;
    setState(() {
      busy = true;
      message = '';
    });
    try {
      final list = await widget.service.files(id);
      final images = <Uint8List>[];
      var others = 0;
      for (final item in list) {
        final fileId = (item['id'] as num?)?.toInt();
        if (fileId == null) continue;
        if ('${item['mime_type']}'.startsWith('image/')) {
          images.add(await widget.service.fileBytes(id, fileId));
        } else {
          others += 1;
        }
      }
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: _blue,
          title: Text(t('Invoice and warranty files', 'ملفات الفاتورة والضمان', 'انوائس اور وارنٹی فائلیں'),
              style: const TextStyle(color: Colors.white)),
          content: SizedBox(
            width: double.maxFinite,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (images.isEmpty && others == 0)
                    Text(t('No files.', 'لا توجد ملفات.', 'کوئی فائل نہیں۔'), style: const TextStyle(color: Colors.white70)),
                  for (final bytes in images)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Image.memory(bytes,
                          fit: BoxFit.contain,
                          errorBuilder: (c, e, s) => const Icon(Icons.broken_image, color: Colors.white54)),
                    ),
                  if (others > 0)
                    Text(
                        t('$others PDF file(s) cannot be shown in the app. Your fleet manager can open them in the dashboard.',
                            'لا يمكن عرض $others ملف PDF داخل التطبيق. يمكن لمدير الأسطول فتحها من لوحة التحكم.',
                            '$others PDF فائل ایپ میں نہیں دکھائی جا سکتی۔ فلیٹ مینیجر اسے ڈیش بورڈ میں کھول سکتا ہے۔'),
                        style: const TextStyle(color: Colors.white70)),
                ],
              ),
            ),
          ),
          actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: Text(t('Close', 'إغلاق', 'بند کریں')))],
        ),
      );
    } catch (error) {
      if (mounted) setState(() => message = maintenanceProblemText(widget.language, error));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget vehiclePanel() {
    final vehicle = _map(data?['vehicle']);
    return NuqatiVehicleCard(
      caption: t('Your vehicle', 'مركبتك', 'آپ کی گاڑی'),
      plate: '${vehicle['plate_number'] ?? ''}',
      model: '${vehicle['make_model'] ?? ''}',
      odometerLabel: t('Odometer', 'العداد', 'اوڈومیٹر'),
      odometer: '${formatKm(_num(vehicle['odometer_km']))} ${t('km', 'كم', 'کلومیٹر')}',
    );
  }

  Widget summaryBanner() {
    final summary = maintenanceSummary(widget.language, _maps(data?['schedules']));
    if (summary == null) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: NuqatiStatusBanner(key: const Key('summary'), level: summary.level, title: summary.title, subtitle: summary.subtitle),
    );
  }

  /// "I changed the battery / the tyres": two tiles side by side. Rarely needed, so it comes after the reminders, and small.
  Widget addButtons() {
    final kinds = (data?['can_add'] is List) ? List<String>.from((data!['can_add'] as List).map((e) => '$e')) : <String>['BATTERY', 'TYRES'];
    final tiles = <Widget>[
      if (kinds.contains('BATTERY')) _changeTile(key: const Key('add-battery'), kind: 'BATTERY', onTap: busy ? null : () => openForm('BATTERY')),
      if (kinds.contains('TYRES')) _changeTile(key: const Key('add-tyres'), kind: 'TYRES', onTap: busy ? null : () => openForm('TYRES')),
    ];
    if (tiles.isEmpty) return const SizedBox.shrink();
    return _panel(Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _heading(t('Changed the battery or the tyres?', 'غيّرت البطارية أو الإطارات؟', 'بیٹری یا ٹائر بدلے؟'), icon: Icons.add_task_rounded),
        Text(
            t('Add the invoice and the warranty with the current odometer reading.',
                'أضف الفاتورة والضمان مع قراءة العداد الحالية.', 'انوائس اور وارنٹی موجودہ اوڈومیٹر ریڈنگ کے ساتھ شامل کریں۔'),
            style: const TextStyle(color: Colors.white60, fontSize: 12.5)),
        const SizedBox(height: 10),
        IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (var i = 0; i < tiles.length; i++) ...[
                if (i > 0) const SizedBox(width: 10),
                Expanded(child: tiles[i]),
              ],
            ],
          ),
        ),
      ],
    ));
  }

  Widget _changeTile({required Key key, required String kind, required VoidCallback? onTap}) {
    // A bright lime tile with a soft light in one corner: the one action of the page that is in colour.
    return Material(
      color: Colors.transparent,
      borderRadius: BorderRadius.circular(16),
      clipBehavior: Clip.antiAlias,
      child: Ink(
        decoration: const BoxDecoration(
          gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [Color(0xffdaf79a), _lime, Color(0xffa9d743)]),
        ),
        child: InkWell(
          key: key,
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 10),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(shape: BoxShape.circle, color: _navy.withOpacity(0.10), border: Border.all(color: _navy.withOpacity(0.25))),
                  child: Icon(_kindIcon(kind), color: _navy, size: 22),
                ),
                const SizedBox(height: 6),
                Text(
                    kind == 'BATTERY'
                        ? t('New battery', 'بطارية جديدة', 'نئی بیٹری')
                        : t('New tyres', 'إطارات جديدة', 'نئے ٹائر'),
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: _navy, fontSize: 14.5, fontWeight: FontWeight.w900)),
                const SizedBox(height: 1),
                Text(t('invoice · warranty', 'فاتورة · ضمان', 'انوائس · وارنٹی'),
                    textAlign: TextAlign.center, style: const TextStyle(color: Color(0xff3a5a18), fontSize: 11.5, fontWeight: FontWeight.w700)),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget warrantyPanel() {
    final warranties = _maps(data?['warranties']);
    if (warranties.isEmpty) return const SizedBox.shrink();
    return _panel(Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _heading(t('Warranties', 'الضمانات', 'وارنٹیاں'), icon: Icons.verified_user_outlined),
        for (var i = 0; i < warranties.length; i++) ...[
          if (i > 0) const Divider(color: Colors.white10, height: 16),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              NuqatiIconBadge(icon: _kindIcon('${warranties[i]['kind']}'), color: nuqatiLevelColor(warrantyLevel('${warranties[i]['status']}')), size: 34),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(serviceKindName(widget.language, '${warranties[i]['kind']}'),
                        style: const TextStyle(color: Colors.white, fontSize: 14.5, fontWeight: FontWeight.w800)),
                    const SizedBox(height: 3),
                    Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
                      Text('${t('until', 'حتى', 'تک')} ${warranties[i]['warranty_until']}', style: const TextStyle(color: Colors.white60, fontSize: 12.5)),
                      NuqatiChip(text: warrantyStatusName(widget.language, '${warranties[i]['status']}'), color: nuqatiLevelColor(warrantyLevel('${warranties[i]['status']}'))),
                    ]),
                  ],
                ),
              ),
            ],
          ),
        ],
      ],
    ));
  }

  Widget schedulesPanel() {
    final schedules = sortSchedules(_maps(data?['schedules']));
    if (schedules.isEmpty) return const SizedBox.shrink();
    return _panel(Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _heading(t('Service reminders', 'تذكيرات الصيانة', 'سروس کی یاد دہانیاں'), icon: Icons.event_repeat_rounded, trailing: '${schedules.length}'),
        for (var i = 0; i < schedules.length; i++) ...[
          if (i > 0) const Divider(color: Colors.white10, height: 18),
          NuqatiReminderRow(
            icon: _kindIcon('${schedules[i]['service_type']}'),
            name: serviceKindName(widget.language, '${schedules[i]['service_type']}'),
            status: scheduleStatusName(widget.language, '${schedules[i]['status']}'),
            level: scheduleLevel('${schedules[i]['status']}'),
            remaining: remainingText(widget.language, _num(schedules[i]['remaining_km'])),
            detail: '${t('Due at', 'موعده عند', 'واجب ہونے پر')} ${formatKm(_num(schedules[i]['next_due_km']))} ${t('km', 'كم', 'کلومیٹر')}',
            progress: serviceProgress(schedules[i]),
          ),
        ],
      ],
    ));
  }

  Widget recordCard(Map<String, dynamic> record) {
    final kind = '${record['kind']}';
    final mine = record['mine'] == true;
    final needsInvoice = record['needs_invoice'] == true;
    final invoices = (record['invoices'] as num?)?.toInt() ?? 0;
    final files = (record['files'] as num?)?.toInt() ?? 0;
    final until = record['warranty_until'];
    final status = '${record['warranty_status']}';
    final note = '${record['detail'] ?? ''}';
    final attention = needsInvoice && mine;
    return NuqatiCard(
      accent: attention ? nuqatiLevelColor(NuqatiLevel.soon) : null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            NuqatiIconBadge(icon: _kindIcon(kind), color: _lime, size: 36),
            const SizedBox(width: 10),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(serviceKindName(widget.language, kind), style: const TextStyle(color: Colors.white, fontSize: 14.5, fontWeight: FontWeight.w800)),
                const SizedBox(height: 2),
                Text('${record['serviced_on']} · ${formatKm(_num(record['odometer_km']))} ${t('km', 'كم', 'کلومیٹر')}',
                    style: const TextStyle(color: Colors.white60, fontSize: 12.5)),
              ]),
            ),
          ]),
          if (until != null) ...[
            const SizedBox(height: 8),
            Wrap(spacing: 8, runSpacing: 4, crossAxisAlignment: WrapCrossAlignment.center, children: [
              Text('${t('Warranty until', 'الضمان حتى', 'وارنٹی تک')} $until', style: const TextStyle(color: Colors.white70, fontSize: 12.5)),
              NuqatiChip(text: warrantyStatusName(widget.language, status), color: nuqatiLevelColor(warrantyLevel(status))),
            ]),
          ],
          if (note.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 6), child: Text(note, style: const TextStyle(color: Colors.white70, fontSize: 13))),
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 6, children: [
            if (needsInvoice)
              NuqatiChip(text: t('Needs invoice', 'بلا فاتورة', 'انوائس چاہیے'), color: nuqatiLevelColor(NuqatiLevel.soon), icon: Icons.receipt_long_outlined)
            else if (invoices > 0)
              NuqatiChip(text: t('Invoice attached', 'الفاتورة مرفقة', 'انوائس لگی ہے'), color: _lime, icon: Icons.check_rounded),
            if (record['recorded_by_role'] != 'driver')
              NuqatiChip(text: t('Recorded by the company', 'سجّلتها الشركة', 'کمپنی نے درج کیا'), color: Colors.white70),
          ]),
          if (mine && files < 6) ...[
            const SizedBox(height: 8),
            _rowButton(
              key: Key('add-invoice-${record['id']}'),
              icon: Icons.camera_alt,
              label: t('Add invoice / warranty photo', 'إضافة صورة فاتورة / ضمان', 'انوائس / وارنٹی کی تصویر شامل کریں'),
              onPressed: busy ? null : () => addInvoiceLater(record),
            ),
          ],
          // The papers belong to the vehicle: the driver who has it now opens the invoices and warranty cards of every record,
          // whoever made it. Only his own records can get new files (the server enforces both).
          if (files > 0) ...[
            const SizedBox(height: 6),
            _rowButton(
              key: Key('view-files-${record['id']}'),
              icon: Icons.photo_library_outlined,
              label: t('View invoice and warranty files', 'عرض ملفات الفاتورة والضمان', 'انوائس اور وارنٹی فائلیں دیکھیں'),
              onPressed: busy ? null : () => viewFiles(record),
            ),
          ],
        ],
      ),
    );
  }

  /// The newest three records; the rest behind "Show all".
  static const int shortHistory = 3;
  bool showAllHistory = false;

  Widget historyPanel() {
    final records = _maps(data?['records']);
    final shown = showAllHistory ? records : records.take(shortHistory).toList();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _heading(t('Service history', 'سجل الصيانة', 'سروس کی ہسٹری'), icon: Icons.history_rounded, trailing: records.isEmpty ? null : '${records.length}'),
        if (records.isEmpty)
          _panel(Text(
              t('Nothing is recorded yet. When the battery or the tyres are changed, add them above.',
                  'لا يوجد شيء مسجل بعد. عند تغيير البطارية أو الإطارات أضفها من الأعلى.',
                  'ابھی کچھ درج نہیں۔ بیٹری یا ٹائر بدلنے پر اوپر سے شامل کریں۔'),
              style: const TextStyle(color: Colors.white70))),
        for (final record in shown) recordCard(record),
        if (records.length > shortHistory)
          TextButton(
            key: const Key('toggle-history'),
            onPressed: () => setState(() => showAllHistory = !showAllHistory),
            child: Text(
                showAllHistory
                    ? t('Show fewer', 'عرض أقل', 'کم دکھائیں')
                    : t('Show all (${records.length})', 'عرض الكل (${records.length})', 'سب دکھائیں (${records.length})'),
                style: const TextStyle(color: _lime, fontSize: 14, fontWeight: FontWeight.w800)),
          ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final failed = data == null && !loading;
    return Scaffold(
      backgroundColor: _navy,
      appBar: AppBar(
        backgroundColor: _navy,
        foregroundColor: Colors.white,
        title: Text(t('Periodic maintenance', 'الصيانة الدورية', 'دوری دیکھ بھال')),
        actions: [
          IconButton(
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
              _panel(Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                      errorStatus == 404
                          ? t('No vehicle is linked to you. Open "My Vehicle" and receive your vehicle first.',
                              'لا توجد مركبة مرتبطة بك. افتح «مركبتي» واستلم مركبتك أولًا.',
                              'آپ سے کوئی گاڑی منسلک نہیں۔ پہلے «میری گاڑی» کھول کر گاڑی وصول کریں۔')
                          : message,
                      style: const TextStyle(color: Colors.orangeAccent)),
                  if (failed) ...[
                    const SizedBox(height: 10),
                    ElevatedButton(
                      key: const Key('retry'),
                      onPressed: refresh,
                      child: Text(t('Try again', 'إعادة المحاولة', 'دوبارہ کوشش کریں')),
                    ),
                  ],
                ],
              )),
            if (data != null) ...[
              vehiclePanel(),
              const SizedBox(height: 10),
              summaryBanner(),
              schedulesPanel(),
              addButtons(),
              warrantyPanel(),
              historyPanel(),
              const SizedBox(height: 4),
              Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                const Icon(Icons.cloud_done_outlined, size: 16, color: Colors.white38),
                const SizedBox(width: 6),
                Flexible(
                  child: Text(t('Online only · verified with Nuqati', 'يتطلب الإنترنت · تحقق مباشر من الخادم', 'صرف انٹرنیٹ پر'),
                      textAlign: TextAlign.center, style: const TextStyle(color: Colors.white38, fontSize: 12.5)),
                ),
              ]),
              const SizedBox(height: 8),
            ],
          ],
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// The form for a new battery or new tyres
// ---------------------------------------------------------------------------------------------------------------------

class _Photo {
  _Photo(this.category, this.bytes);
  final String category;
  final Uint8List bytes;
}

class ServiceRecordForm extends StatefulWidget {
  const ServiceRecordForm({
    super.key,
    required this.language,
    required this.kind,
    required this.service,
    required this.currentKm,
    this.pickPhoto,
    this.today,
  });

  final String language;

  /// 'BATTERY' or 'TYRES'.
  final String kind;
  final VehicleServiceApi service;

  /// The odometer the server has for the vehicle: the driver's reading can never be lower.
  final double? currentKm;
  final Future<Uint8List?> Function()? pickPhoto;
  final DateTime? today;

  @override
  State<ServiceRecordForm> createState() => _ServiceRecordFormState();
}

class _ServiceRecordFormState extends State<ServiceRecordForm> {
  final TextEditingController odometer = TextEditingController();
  final TextEditingController months = TextEditingController();
  final TextEditingController detail = TextEditingController();
  final List<_Photo> photos = <_Photo>[];
  late DateTime date;
  bool saving = false;
  String message = '';

  bool get rtl => widget.language != 'en';
  String t(String en, String ar, [String? ur]) => maintenanceText(widget.language, en, ar, ur);
  DateTime get today {
    final now = widget.today ?? DateTime.now();
    return DateTime(now.year, now.month, now.day);
  }

  @override
  void initState() {
    super.initState();
    date = today;
  }

  @override
  void dispose() {
    photos.clear();
    odometer.dispose();
    months.dispose();
    detail.dispose();
    super.dispose();
  }

  InputDecoration decoration(String label, {String? hint}) => InputDecoration(
        labelText: label,
        hintText: hint,
        labelStyle: const TextStyle(color: Colors.white70),
        hintStyle: const TextStyle(color: Colors.white38),
        filled: true,
        fillColor: _navy,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
      );

  String categoryName(String category) => category == 'warranty'
      ? t('Warranty card', 'بطاقة الضمان', 'وارنٹی کارڈ')
      : t('Invoice', 'فاتورة', 'انوائس');

  Future<void> pickDate() async {
    final first = DateTime(today.year - 15, today.month, today.day);
    final picked = await showDatePicker(context: context, initialDate: date, firstDate: first, lastDate: today);
    if (picked != null && mounted) setState(() => date = picked);
  }

  Future<void> addPhoto(String category) async {
    if (saving) return;
    if (photos.length >= 3) {
      setState(() => message = t('Up to 3 photos.', 'حتى ٣ صور.', 'زیادہ سے زیادہ 3 تصاویر۔'));
      return;
    }
    try {
      final custom = widget.pickPhoto;
      final bytes = custom != null ? await custom() : await pickInvoicePhotoFromCamera(widget.language);
      if (bytes == null || !mounted) return;
      setState(() {
        photos.add(_Photo(category, bytes));
        message = '';
      });
    } catch (error) {
      if (mounted) setState(() => message = maintenanceProblemText(widget.language, error));
    }
  }

  Future<void> save() async {
    if (saving) return;
    final problem = serviceFormProblem(
      language: widget.language,
      odometerText: odometer.text,
      currentKm: widget.currentKm,
      date: date,
      today: today,
      monthsText: months.text,
      detail: detail.text,
    );
    if (problem != null) {
      setState(() => message = problem);
      return;
    }
    if (photos.isEmpty) {
      final goOn = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: _blue,
          title: Text(t('No invoice photo', 'لا توجد صورة فاتورة', 'انوائس کی تصویر نہیں'), style: const TextStyle(color: Colors.white)),
          content: Text(
              t('You can save now and add the invoice later from this page. The record will show "Needs invoice" until you do.',
                  'يمكنك الحفظ الآن وإضافة الفاتورة لاحقًا من هذه الصفحة. سيظهر السجل «بلا فاتورة» حتى تضيفها.',
                  'آپ ابھی محفوظ کر کے انوائس بعد میں اسی صفحے سے شامل کر سکتے ہیں۔ تب تک ریکارڈ پر «انوائس چاہیے» لکھا رہے گا۔'),
              style: const TextStyle(color: Colors.white70)),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(t('Back', 'رجوع', 'واپس'))),
            TextButton(
                key: const Key('save-without-invoice'),
                onPressed: () => Navigator.pop(ctx, true),
                child: Text(t('Save without invoice', 'حفظ بدون فاتورة', 'انوائس کے بغیر محفوظ کریں'))),
          ],
        ),
      );
      if (goOn != true || !mounted) return;
    }
    setState(() {
      saving = true;
      message = '';
    });
    try {
      final body = <String, dynamic>{
        'kind': widget.kind,
        'odometer_km': double.parse(odometer.text.trim()),
        'serviced_on': isoDay(date),
        'detail': detail.text.trim(),
        'attachments': [for (final photo in photos) attachmentFor(photo.category, photo.bytes)],
      };
      final warrantyMonths = months.text.trim();
      if (warrantyMonths.isNotEmpty) body['warranty_months'] = int.parse(warrantyMonths);
      await widget.service.addRecord(body);
      if (!mounted) return;
      Navigator.pop(context, true);
    } catch (error) {
      if (mounted) {
        setState(() {
          saving = false;
          message = maintenanceProblemText(widget.language, error);
        });
      }
    }
  }

  Widget thumb(int index) {
    final photo = photos[index];
    return Stack(
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(9),
          child: Image.memory(photo.bytes,
              width: 96,
              height: 76,
              fit: BoxFit.cover,
              errorBuilder: (c, e, s) => Container(width: 96, height: 76, color: _navy, child: const Icon(Icons.image, color: Colors.white54))),
        ),
        Positioned(
          top: 0,
          right: 0,
          child: InkWell(
            key: Key('remove-photo-$index'),
            onTap: saving ? null : () => setState(() => photos.removeAt(index)),
            child: Container(
              decoration: const BoxDecoration(color: Colors.black54, shape: BoxShape.circle),
              padding: const EdgeInsets.all(5),
              child: const Icon(Icons.close, size: 16, color: Colors.white),
            ),
          ),
        ),
        Positioned(
          left: 0,
          bottom: 0,
          child: Container(
            color: Colors.black54,
            padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
            child: Text(categoryName(photo.category), style: const TextStyle(color: Colors.white, fontSize: 10)),
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final title = widget.kind == 'BATTERY' ? t('New battery', 'بطارية جديدة', 'نئی بیٹری') : t('New tyres', 'إطارات جديدة', 'نئے ٹائر');
    final recorded = widget.currentKm;
    return Scaffold(
      backgroundColor: _navy,
      appBar: AppBar(backgroundColor: _navy, foregroundColor: Colors.white, title: Text(title)),
      body: Directionality(
        textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            _panel(Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _heading(t('1. Odometer and date', '١. العداد والتاريخ', '1. اوڈومیٹر اور تاریخ')),
                TextField(
                  key: const Key('odometer'),
                  controller: odometer,
                  keyboardType: const TextInputType.numberWithOptions(decimal: false),
                  style: const TextStyle(color: Colors.white),
                  decoration: decoration(t('Current odometer (km)', 'قراءة العداد الحالية (كم)', 'موجودہ اوڈومیٹر (کلومیٹر)'),
                      hint: recorded == null ? null : '${t('Recorded', 'المسجل', 'درج شدہ')}: ${formatKm(recorded)}'),
                ),
                const SizedBox(height: 12),
                OutlinedButton(
                  key: const Key('date'),
                  style: OutlinedButton.styleFrom(foregroundColor: Colors.white, side: const BorderSide(color: Colors.white38), padding: const EdgeInsets.all(14)),
                  onPressed: saving ? null : pickDate,
                  child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                    const Icon(Icons.event),
                    const SizedBox(width: 8),
                    Flexible(child: Text('${t('Date changed', 'تاريخ التركيب', 'تبدیلی کی تاریخ')}: ${isoDay(date)}')),
                  ]),
                ),
              ],
            )),
            _panel(Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _heading(t('2. Warranty (optional)', '٢. الضمان (اختياري)', '2. وارنٹی (اختیاری)')),
                TextField(
                  key: const Key('months'),
                  controller: months,
                  keyboardType: TextInputType.number,
                  inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                  style: const TextStyle(color: Colors.white),
                  decoration: decoration(t('Warranty in months', 'مدة الضمان بالأشهر', 'وارنٹی ماہ میں'), hint: '12'),
                ),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('detail'),
                  controller: detail,
                  maxLength: 240,
                  style: const TextStyle(color: Colors.white),
                  decoration: decoration(t('Note (brand, size...)', 'ملاحظة (الماركة، المقاس...)', 'نوٹ (برانڈ، سائز...)')),
                ),
              ],
            )),
            _panel(Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _heading(t('3. Photos', '٣. الصور', '3. تصاویر')),
                Text(
                    t('Photograph the whole invoice flat, in good light. Up to 3 photos.',
                        'صوّر الفاتورة كاملة وهي مسطحة وفي إضاءة جيدة. حتى ٣ صور.',
                        'پوری انوائس سیدھی اور اچھی روشنی میں لیں۔ زیادہ سے زیادہ 3 تصاویر۔'),
                    style: const TextStyle(color: Colors.white70, fontSize: 13)),
                const SizedBox(height: 10),
                _bigButton(
                  key: const Key('photo-invoice'),
                  icon: Icons.camera_alt,
                  label: t('Photo of the invoice', 'صورة الفاتورة', 'انوائس کی تصویر'),
                  onPressed: saving ? null : () => addPhoto('invoice'),
                  primary: false,
                ),
                const SizedBox(height: 8),
                _bigButton(
                  key: const Key('photo-warranty'),
                  icon: Icons.camera_alt,
                  label: t('Photo of the warranty card', 'صورة بطاقة الضمان', 'وارنٹی کارڈ کی تصویر'),
                  onPressed: saving ? null : () => addPhoto('warranty'),
                  primary: false,
                ),
                if (photos.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  Wrap(spacing: 8, runSpacing: 8, children: [for (var i = 0; i < photos.length; i++) thumb(i)]),
                ],
              ],
            )),
            if (message.isNotEmpty) _panel(Text(message, style: const TextStyle(color: Colors.orangeAccent))),
            ElevatedButton(
              key: const Key('save'),
              onPressed: saving ? null : save,
              style: ElevatedButton.styleFrom(
                backgroundColor: _lime,
                foregroundColor: _navy,
                padding: const EdgeInsets.all(16),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
              child: saving
                  ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : Text(t('Save', 'حفظ', 'محفوظ کریں'), style: const TextStyle(fontWeight: FontWeight.bold)),
            ),
            const SizedBox(height: 8),
            Text(
                t('The server checks the odometer and the files. Nothing is kept on this phone.',
                    'يتحقق الخادم من العداد والملفات. لا يُحفظ شيء على هذا الهاتف.',
                    'سرور اوڈومیٹر اور فائلیں چیک کرتا ہے۔ اس فون پر کچھ محفوظ نہیں ہوتا۔'),
                style: const TextStyle(color: Colors.white54, fontSize: 12)),
          ],
        ),
      ),
    );
  }
}
