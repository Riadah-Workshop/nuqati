// Vehicle receiving/returning is intentionally online-only. No offline photo
// queue, SQLite table, secure-storage draft or speculative plate selection.
// The system camera may create its usual OS temporary file; it is deleted
// immediately after reading into volatile memory, and no handover is persisted
// locally. Only a successful, authenticated server response changes the link.
//
// The page is one short flow, in steps: choose the vehicle, take the eight photos, say how the vehicle is, report
// what is missing or damaged (if anything), confirm. The bar at the bottom always says what is left and holds the button.
import 'dart:async';
import 'nuqati_adaptive.dart';
import 'nuqati_network.dart';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:image_picker/image_picker.dart';

/// The eight photos every inspection needs.
const List<String> handoverRequiredPhotos = ['front', 'rear', 'left', 'right', 'cabin_front', 'cabin_rear', 'dashboard', 'odometer'];

/// The equipment a driver can mark as missing (the server's keys).
const List<String> handoverEquipment = ['spare_tire', 'jack', 'tools', 'first_aid', 'fire_extinguisher', 'extra_key'];

const List<String> _engineValues = ['normal', 'warning', 'problem', 'unknown'];
const List<String> _interiorValues = ['normal', 'damaged', 'dirty'];
const List<String> _damageKinds = ['scratch', 'dent', 'accident', 'broken', 'missing', 'other'];

// The server's words, in the driver's language: [English, Arabic, Urdu].
const Map<String, List<String>> _handoverWords = {
  'normal': ['Normal', 'سليم', 'ٹھیک'],
  'warning': ['Warning', 'تحذير', 'وارننگ'],
  'problem': ['Problem', 'عطل', 'خرابی'],
  'unknown': ['Unknown', 'غير معروف', 'نامعلوم'],
  'damaged': ['Damaged', 'متضرر', 'خراب'],
  'dirty': ['Dirty', 'متسخ', 'گندا'],
  'scratch': ['Scratch', 'خدش', 'خراش'],
  'dent': ['Dent', 'انبعاج', 'ڈینٹ'],
  'accident': ['Accident', 'حادث', 'حادثہ'],
  'broken': ['Broken', 'كسر', 'ٹوٹا ہوا'],
  'missing': ['Missing part', 'قطعة مفقودة', 'گمشدہ پرزہ'],
  'other': ['Other', 'أخرى', 'دیگر'],
  'existing': ['Already there', 'موجود سابقًا', 'پہلے سے موجود'],
  'new': ['New', 'جديد', 'نیا'],
  'spare_tire': ['Spare tyre', 'إطار احتياطي', 'اسپیئر ٹائر'],
  'jack': ['Jack', 'رافعة', 'جیک'],
  'tools': ['Tools', 'عدة الأدوات', 'اوزار'],
  'first_aid': ['First-aid kit', 'حقيبة إسعافات', 'ابتدائی طبی امداد'],
  'fire_extinguisher': ['Fire extinguisher', 'طفاية حريق', 'آگ بجھانے کا آلہ'],
  'extra_key': ['Spare key', 'مفتاح إضافي', 'اضافی چابی'],
};

/// A server value ("warning", "spare_tire") in the driver's language.
String handoverWord(String language, String key) {
  final value = _handoverWords[key];
  if (value == null) return key.replaceAll('_', ' ');
  return language == 'ar' ? value[1] : (language == 'ur' ? value[2] : value[0]);
}

/// What is still left to do before the inspection can be sent.
class HandoverTodo {
  const HandoverTodo({
    required this.vehicle,
    required this.mainPhotos,
    required this.enginePhotos,
    required this.issuePhotos,
    required this.odometer,
    required this.confirm,
  });

  /// A plate still has to be chosen.
  final bool vehicle;

  /// How many of the eight photos are missing.
  final int mainPhotos;

  /// 1 when the engine is marked "warning" or "problem" and has no photo.
  final int enginePhotos;

  /// Photos missing for the reported damage, and for the missing equipment.
  final int issuePhotos;

  /// The odometer is empty or not a number.
  final bool odometer;

  /// The statement is not ticked.
  final bool confirm;

  int get photoCount => mainPhotos + enginePhotos + issuePhotos;
  bool get done => !vehicle && photoCount == 0 && !odometer && !confirm;

  /// The step the driver should go to next: 'vehicle', 'photos', 'condition', 'issues' or 'confirm'. Null when everything is done.
  String? get firstStep {
    if (vehicle) return 'vehicle';
    if (mainPhotos > 0) return 'photos';
    if (odometer || enginePhotos > 0) return 'condition';
    if (issuePhotos > 0) return 'issues';
    if (confirm) return 'confirm';
    return null;
  }
}

/// The rules the server expects, as one function: the eight photos; one photo for each damage reported; one for the missing equipment
/// (a damage photo also counts); one for an engine that is not normal; a plate; a number for the odometer; the confirmation.
HandoverTodo handoverTodo({
  required int? vehicleId,
  required Iterable<String> photoKeys,
  required int damageCount,
  required Set<String> missingItems,
  required String engine,
  required String odometerText,
  required bool acknowledged,
}) {
  final keys = photoKeys.toSet();
  var damagePhotosMissing = 0;
  for (var i = 0; i < damageCount; i++) {
    if (!keys.contains('damage_$i')) damagePhotosMissing++;
  }
  final equipmentPhotoMissing = missingItems.isNotEmpty && !keys.contains('equipment') && !keys.any((k) => k.startsWith('damage_'));
  final km = double.tryParse(odometerText.trim());
  return HandoverTodo(
    vehicle: vehicleId == null,
    mainPhotos: handoverRequiredPhotos.where((k) => !keys.contains(k)).length,
    enginePhotos: (engine == 'warning' || engine == 'problem') && !keys.contains('engine') ? 1 : 0,
    issuePhotos: damagePhotosMissing + (equipmentPhotoMissing ? 1 : 0),
    odometer: km == null || km < 0,
    confirm: !acknowledged,
  );
}

String _arabicPhotos(int n) {
  if (n == 1) return 'صورة واحدة';
  if (n == 2) return 'صورتان';
  if (n >= 3 && n <= 10) return '$n صور';
  return '$n صورة';
}

/// "Left: 3 photos · odometer · confirmation" / "Ready to submit".
String handoverTodoText(String language, HandoverTodo todo) {
  String t(String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);
  if (todo.done) return t('Ready to submit', 'جاهز للإرسال', 'بھیجنے کے لیے تیار');
  final parts = <String>[];
  if (todo.vehicle) parts.add(t('plate', 'اللوحة', 'پلیٹ'));
  final n = todo.photoCount;
  if (n > 0) parts.add(t(n == 1 ? '1 photo' : '$n photos', _arabicPhotos(n), '$n تصاویر'));
  if (todo.odometer) parts.add(t('odometer', 'العداد', 'اوڈومیٹر'));
  if (todo.confirm) parts.add(t('confirmation', 'التأكيد', 'تصدیق'));
  final joined = parts.join(' · ');
  return t('Left: $joined', 'المتبقي: $joined', 'باقی: $joined');
}

class VehicleHandoverPage extends StatefulWidget {
  final String api;
  final String language;
  final Future<String?> Function() accessToken;
  final Future<bool> Function() canSwitchVehicle;
  final Future<void> Function() onAssignmentChanged;

  /// A fake camera for tests. Null = the real camera.
  final Future<Uint8List?> Function()? pickPhoto;
  const VehicleHandoverPage({super.key, required this.api, required this.language,
    required this.accessToken, required this.canSwitchVehicle, required this.onAssignmentChanged, this.pickPhoto});
  @override State<VehicleHandoverPage> createState() => _VehicleHandoverPageState();
}

class _VehicleHandoverPageState extends State<VehicleHandoverPage> {
  static const navy = Color(0xff0d1d2c), blue = Color(0xff1b3548), lime = Color(0xffc3ec61);
  static const requiredPhotos = handoverRequiredPhotos;
  final picker = ImagePicker();
  Timer? pendingReviewTimer;
  final odometer = TextEditingController(), warnings = TextEditingController(), notes = TextEditingController();
  final Map<String, Uint8List> photos = {};
  final Map<int, Uint8List> previousPhotos = {};
  List<dynamic> vehicles = [];
  Map<String, dynamic>? assignment, legacyVehicle, priorInspection;
  int? selectedVehicleId;
  String engine = 'normal', interior = 'normal', message = '';
  NuqatiLevel messageLevel = NuqatiLevel.soon;
  bool online = false, loading = true, submitting = false, acknowledged = false, detailsVisible = false;
  final List<Map<String, String>> damage = [];
  final Set<String> missingItems = {};
  final Map<String, GlobalKey> stepKeys = {
    'vehicle': GlobalKey(), 'photos': GlobalKey(), 'condition': GlobalKey(), 'issues': GlobalKey(), 'confirm': GlobalKey(),
  };
  bool get receiving => assignment == null || (assignment?['status'] == 'rejected');
  bool get pending => ['pending_receipt', 'pending_return'].contains(assignment?['status']);
  bool get rtl => widget.language != 'en';
  String tr(String en, String ar, [String? ur]) => widget.language == 'ar' ? ar : widget.language == 'ur' ? (ur ?? ar) : en;
  String word(String key) => handoverWord(widget.language, key);
  void notice(String text, {NuqatiLevel level = NuqatiLevel.soon}) {
    message = text;
    messageLevel = level;
  }
  String errorText(Object e) {
    final text = e.toString();
    return text.startsWith('Bad state: ') ? text.substring(11) : text;
  }
  String photoLabel(String key) {
    const labels = {
      'front': ['Front', 'الأمام', 'سامنے'], 'rear': ['Rear', 'الخلف', 'پیچھے'],
      'left': ['Left side', 'الجانب الأيسر', 'بائیں جانب'], 'right': ['Right side', 'الجانب الأيمن', 'دائیں جانب'],
      'cabin_front': ['Front cabin', 'المقصورة الأمامية', 'اگلا کیبن'], 'cabin_rear': ['Rear cabin', 'المقصورة الخلفية', 'پچھلا کیبن'],
      'dashboard': ['Dashboard', 'لوحة العدادات', 'ڈیش بورڈ'], 'odometer': ['Odometer', 'عداد الكيلومترات', 'اوڈومیٹر'],
      'damage': ['Damage detail', 'صورة الضرر', 'نقصان کی تصویر'],
      'equipment': ['Missing equipment', 'المعدات الناقصة', 'گمشدہ سامان'],
      'engine': ['Engine compartment', 'حجرة المحرك', 'انجن']};
    final value = labels[key];
    return value == null ? key : widget.language == 'ar' ? value[1] : widget.language == 'ur' ? value[2] : value[0];
  }
  @override void initState() {
    super.initState();
    unawaited(refresh());
    // Online-only polling while this screen is open. Supervisor approvals can
    // change an assignment without the driver manually pressing Refresh.
    pendingReviewTimer = Timer.periodic(const Duration(seconds: 20), (_) {
      if (mounted && pending && !loading && !submitting) unawaited(refresh());
    });
  }
  @override void dispose() {
    pendingReviewTimer?.cancel();
    photos.clear();
    previousPhotos.clear();
    odometer.dispose();
    warnings.dispose();
    notes.dispose();
    super.dispose();
  }
  Future<Map<String, dynamic>> apiCall(String path, {String method = 'GET', Object? body, Duration timeout = const Duration(seconds: 20)}) async {
    final token = await widget.accessToken();
    if (token == null || token.isEmpty) throw const SocketException('Online authorization required');
    final uri = Uri.parse('${widget.api}/api/v1/handover$path');
    final headers = {'Authorization': 'Bearer $token', 'Content-Type': 'application/json', 'Cache-Control': 'no-store'};
    final response = await (method == 'POST'
        ? http.post(uri, headers: headers, body: jsonEncode(body)).timeout(timeout)
        : nuqatiHttpGet(uri, headers: headers, timeout: timeout));
    Map<String, dynamic> result = {};
    try { result = Map<String, dynamic>.from(jsonDecode(response.body) as Map); } catch (_) {}
    if (response.statusCode < 200 || response.statusCode >= 300) throw StateError('${result['detail'] ?? 'HTTP ${response.statusCode}'}');
    return result;
  }
  Future<void> refresh() async {
    if (!mounted) return;
    setState(() { loading = true; message = ''; messageLevel = NuqatiLevel.soon; online = false; });
    try {
      final result = await apiCall('/driver/status');
      if (!mounted) return;
      final previousStatus = assignment?['status'];
      final hadVerifiedVehicle = assignment != null || legacyVehicle != null;
      final current = result['active_assignment'];
      final newStatus = current is Map ? current['status'] : null;
      final legacy = result['legacy_vehicle'];
      final newSelection = (current is Map ? current['vehicle_id'] : legacy is Map ? legacy['id'] : null) as int?;
      setState(() {
        online = result['online_verified'] == true;
        vehicles = (result['vehicles'] as List?) ?? [];
        assignment = current is Map ? Map<String, dynamic>.from(current) : null;
        legacyVehicle = legacy is Map ? Map<String, dynamic>.from(legacy) : null;
        // Do not silently keep the previously returned plate selected.
        selectedVehicleId = newSelection ?? (hadVerifiedVehicle ? null : selectedVehicleId);
        if (!vehicles.any((v) => v['id'] == selectedVehicleId)) selectedVehicleId = null;
        loading = false;
      });
      // Only a server-confirmed transition from a pending inspection can
      // rebind (or clear) the native recording owner on this device.
      if ((previousStatus == 'pending_receipt' || previousStatus == 'pending_return')
          && (newStatus == 'active' || current == null)) {
        try { await widget.onAssignmentChanged(); }
        catch (_) {
          if (mounted) setState(() => notice(tr(
            'Handover approved, but local vehicle identity needs refreshing before driving.',
            'تم اعتماد العهدة، لكن يلزم تحديث ربط المركبة محلياً قبل القيادة.',
            'وصولی منظور ہو گئی، لیکن گاڑی چلانے سے پہلے مقامی گاڑی کی شناخت تازہ کرنا ضروری ہے۔')));
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          online = false;
          loading = false;
          photos.clear();
          notice(tr(
            'Internet connection and backend verification are required. No inspection or plate change is available offline.',
            'يلزم الاتصال بالإنترنت والتحقق من الخادم. لا يوجد استلام أو تسليم أو تغيير لوحة دون اتصال.',
            'انٹرنیٹ اور سرور تصدیق لازم ہے۔ آف لائن وصولی یا واپسی ممکن نہیں۔'));
        });
      }
    }
  }
  Future<void> verifyOnline() async {
    await apiCall('/driver/status', timeout: const Duration(seconds: 12));
  }
  Future<void> takePhoto(String category) async {
    if (!online || submitting) return;
    try {
      await verifyOnline();
      Uint8List? bytes;
      if (widget.pickPhoto != null) {
        bytes = await widget.pickPhoto!();
      } else {
        final file = await picker.pickImage(source: ImageSource.camera, imageQuality: 42, maxWidth: 1100, maxHeight: 850);
        if (file != null) {
          try { bytes = await file.readAsBytes(); } finally {
            // image_picker's temporary camera file is not an offline handover draft.
            try { await File(file.path).delete(); } catch (_) {}
          }
        }
      }
      if (bytes == null) return;
      if (bytes.length > 950000) {
        throw StateError(tr('Photo too large. Retake at lower resolution.', 'الصورة كبيرة. التقط صورة أصغر.', 'تصویر بہت بڑی ہے۔ کم ریزولوشن پر دوبارہ لیں۔'));
      }
      if (!mounted) return;
      final taken = bytes;
      setState(() {
        photos[category] = taken;
        message = '';
      });
    } on SocketException {
      if (mounted) {
        setState(() {
          online = false;
          photos.clear();
          notice(tr('Connection lost. Inspection photos were not saved. Reconnect and start again.', 'فُقد الاتصال. لم تُحفظ الصور. أعد الاتصال وابدأ من جديد.',
              'کنکشن ٹوٹ گیا۔ تصاویر محفوظ نہیں ہوئیں۔ دوبارہ جڑیں اور نئے سرے سے شروع کریں۔'));
        });
      }
    } on TimeoutException {
      if (mounted) {
        setState(() {
          online = false;
          photos.clear();
          notice(tr('Backend is unavailable. Photos were not saved.', 'الخادم غير متاح. لم تُحفظ الصور.', 'سرور دستیاب نہیں۔ تصاویر محفوظ نہیں ہوئیں۔'));
        });
      }
    } catch (e) {
      if (mounted) setState(() => notice(errorText(e)));
    }
  }
  void clearForm() {
    photos.clear();
    previousPhotos.clear();
    damage.clear();
    missingItems.clear();
    odometer.clear();
    warnings.clear();
    notes.clear();
    engine = 'normal';
    interior = 'normal';
    acknowledged = false;
    priorInspection = null;
    detailsVisible = false;
  }
  Future<void> loadPreviousCondition() async {
    if (selectedVehicleId == null) return;
    try {
      await verifyOnline();
      final history = await apiCall('/vehicles/$selectedVehicleId/history');
      final assignments = (history['assignments'] as List?) ?? [];
      int? id;
      for (final a in assignments) {
        final item = Map<String, dynamic>.from(a as Map);
        final candidate = item['return_inspection_id'] ?? item['receipt_inspection_id'];
        if (candidate is int) { id = candidate; break; }
      }
      if (id == null) {
        if (mounted) setState(() => notice(tr('No previous inspection recorded.', 'لا توجد معاينة سابقة لهذه المركبة.', 'پچھلا معائنہ درج نہیں۔'), level: NuqatiLevel.info));
        return;
      }
      final result = await apiCall('/inspections/$id');
      final token = await widget.accessToken();
      final fetched = <int, Uint8List>{};
      if (token != null) {
        final images = (result['photos'] as List?) ?? [];
        // Previous photos are loaded from the server only, into RAM for viewing.
        await Future.wait(images.where((p) => requiredPhotos.contains(p['category'])).take(8).map((p) async {
          final response = await nuqatiHttpGet(Uri.parse('${widget.api}${p['url']}'), headers: {'Authorization': 'Bearer $token'}, timeout: const Duration(seconds: 20));
          if (response.statusCode == 200) fetched[p['id'] as int] = response.bodyBytes;
        }));
      }
      if (mounted) setState(() { priorInspection = result; previousPhotos..clear()..addAll(fetched); detailsVisible = true; });
    } catch (e) {
      if (mounted) setState(() => notice(tr('Could not load the previous report. Check connection.', 'تعذر جلب التقرير السابق. تحقق من الاتصال.', 'پچھلی رپورٹ لوڈ نہیں ہو سکی۔ کنکشن چیک کریں۔')));
    }
  }
  Future<void> addDamage() async {
    final added = await showDialog<Map<String, String>>(
      context: context,
      builder: (ctx) => Directionality(
        textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
        child: _DamageDialog(language: widget.language, initialState: receiving ? 'existing' : 'new'),
      ),
    );
    if (added == null || !mounted || damage.length >= 10) return;
    setState(() => damage.add(added));
  }
  /// Remove a reported damage and keep the photos of the others with the right ones (the photo of the second damage becomes the first).
  void removeDamage(int index) {
    setState(() {
      damage.removeAt(index);
      final moved = <String, Uint8List>{};
      photos.forEach((k, v) {
        if (!k.startsWith('damage_')) return;
        final i = int.parse(k.substring(7));
        if (i < index) moved[k] = v;
        if (i > index) moved['damage_${i - 1}'] = v;
      });
      photos.removeWhere((k, v) => k.startsWith('damage_'));
      photos.addAll(moved);
    });
  }
  HandoverTodo todo() => handoverTodo(
      vehicleId: selectedVehicleId, photoKeys: photos.keys, damageCount: damage.length, missingItems: missingItems,
      engine: engine, odometerText: odometer.text, acknowledged: acknowledged);
  void scrollToStep(String id) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = stepKeys[id]?.currentContext;
      if (target != null) Scrollable.ensureVisible(target, duration: const Duration(milliseconds: 350), curve: Curves.easeOut, alignment: 0.02);
    });
  }
  Future<void> submit() async {
    if (submitting || !online) return;
    final left = todo();
    if (left.vehicle) { setState(() => notice(tr('Select a plate.', 'اختر لوحة المركبة.', 'گاڑی کی پلیٹ منتخب کریں۔'))); scrollToStep('vehicle'); return; }
    if (left.photoCount > 0) {
      setState(() => notice(tr('Complete all eight required photos plus each damage, missing item or engine warning photo.',
          'أكمل الصور الثماني وصور الأضرار والمعدات الناقصة أو مشاكل المحرك.',
          'آٹھوں لازمی تصاویر اور ہر نقصان، گمشدہ سامان یا انجن وارننگ کی تصویر مکمل کریں۔')));
      scrollToStep(left.firstStep ?? 'photos');
      return;
    }
    final km = double.tryParse(odometer.text.trim());
    if (km == null || km < 0) { setState(() => notice(tr('Enter a valid odometer reading.', 'أدخل قراءة عداد صحيحة.', 'درست اوڈومیٹر ریڈنگ درج کریں۔'))); scrollToStep('condition'); return; }
    if (!acknowledged) { setState(() => notice(tr('Confirm the condition report before submitting.', 'أكد صحة بيانات الفحص قبل الإرسال.', 'بھیجنے سے پہلے معائنہ رپورٹ کی تصدیق کریں۔'))); scrollToStep('confirm'); return; }
    setState(() { submitting = true; message = ''; messageLevel = NuqatiLevel.soon; });
    try {
      await verifyOnline();
      if (!await widget.canSwitchVehicle()) {
        throw StateError(tr(
          'End your current trip before changing your vehicle. Finished trips keep uploading on their own.',
          'أنهِ رحلتك الحالية قبل تغيير العهدة. الرحلات المنتهية يستمر رفعها تلقائيًا.',
          'گاڑی بدلنے سے پہلے موجودہ سفر ختم کریں۔ مکمل سفر خود بخود اپ لوڈ ہوتے رہیں گے۔'));
      }
      final encoded = photos.entries.map((e) => {
        'category': e.key.startsWith('damage_') ? 'damage' : e.key,
        'note': e.key.startsWith('damage_') ? damage[int.parse(e.key.substring(7))]['area'] : '',
        'data_base64': base64Encode(e.value), 'mime_type': 'image/jpeg'}).toList();
      final response = await apiCall(receiving ? '/driver/receive' : '/driver/return', method: 'POST', timeout: const Duration(seconds: 110), body: {
        'vehicle_id': selectedVehicleId, 'odometer_km': km, 'engine_status': engine,
        'interior_status': interior, 'dashboard_warnings': warnings.text.trim(),
        'missing_items': missingItems.toList(), 'damage_items': damage, 'notes': notes.text.trim(),
        'photos': encoded, 'acknowledged': true,
      });
      clearForm();
      var identityRefreshFailed = false;
      if (response['vehicle_linked'] == true || response['vehicle_released'] == true) {
        try { await widget.onAssignmentChanged(); } catch (_) { identityRefreshFailed = true; }
      }
      if (!mounted) return;
      await refresh();
      if (!mounted) return;
      setState(() {
        if (identityRefreshFailed) {
          notice(tr('The server accepted the handover, but local vehicle identity needs refreshing. Reopen My Vehicle before driving.',
              'أكد الخادم التسليم أو الاستلام، لكن يلزم تحديث هوية المركبة محلياً. أعد فتح مركبتي قبل القيادة.',
              'سرور نے ہینڈ اوور قبول کر لیا، لیکن مقامی گاڑی کی شناخت تازہ کرنا ضروری ہے۔ چلانے سے پہلے «میری گاڑی» دوبارہ کھولیں۔'));
        } else if (response['requires_supervisor'] == true) {
          notice(tr('Submitted online. Waiting for supervisor approval.', 'تم إرسال الفحص. بانتظار موافقة المشرف.', 'آن لائن بھیج دیا گیا۔ سپروائزر کی منظوری کا انتظار ہے۔'), level: NuqatiLevel.info);
        } else {
          notice(tr('Handover confirmed by the backend.', 'تم تأكيد الاستلام/التسليم من الخادم.', 'سرور نے وصولی/واپسی کی تصدیق کر دی۔'), level: NuqatiLevel.ok);
        }
      });
    } on SocketException {
      if (mounted) {
        setState(() {
          online = false;
          photos.clear();
          notice(tr('No internet. Nothing was saved locally. Refresh and retry.', 'لا يوجد إنترنت. لم يتم حفظ أي صور محلياً. أعد الاتصال.',
              'انٹرنیٹ نہیں۔ مقامی طور پر کچھ محفوظ نہیں ہوا۔ تازہ کریں اور دوبارہ کوشش کریں۔'));
        });
      }
    } on TimeoutException {
      if (mounted) {
        setState(() {
          online = false;
          photos.clear();
          notice(tr('Server timeout. Nothing was saved locally. Refresh server status before retrying.', 'انتهت مهلة الخادم. لم تُحفظ الصور محلياً. تحقق من الحالة قبل الإعادة.',
              'سرور کی مہلت ختم۔ مقامی طور پر کچھ محفوظ نہیں ہوا۔ دوبارہ کوشش سے پہلے حالت چیک کریں۔'));
        });
      }
    } catch (e) {
      if (mounted) setState(() => notice(errorText(e)));
    } finally {
      if (mounted) setState(() => submitting = false);
    }
  }
  // ---- layout -------------------------------------------------------------------------------------------------------------

  Widget label(String text) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: Text(text, style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w700)),
  );
  Widget hint(String text) => Padding(
    padding: const EdgeInsets.only(top: 8),
    child: Text(text, style: const TextStyle(color: Colors.white60, fontSize: 13)),
  );
  InputDecoration decoration(String hintText, {String? suffix}) => InputDecoration(
    hintText: hintText, hintStyle: const TextStyle(color: Colors.white54), suffixText: suffix,
    suffixStyle: const TextStyle(color: Colors.white70, fontSize: 16, fontWeight: FontWeight.w700),
    counterText: '', filled: true, fillColor: navy, border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
  );
  Widget panel(Widget child, {Key? key}) => Container(
    key: key, margin: const EdgeInsets.only(bottom: 12), padding: const EdgeInsets.all(15),
    decoration: BoxDecoration(color: blue, borderRadius: BorderRadius.circular(16), border: Border.all(color: Colors.white12)),
    child: child,
  );
  Widget step(String id, int number, String title, {required bool done, String? trailing, required List<Widget> children}) => panel(
    Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      NuqatiStepHeader(number: number, title: title, done: done, trailing: trailing),
      const SizedBox(height: 14),
      ...children,
    ]),
    key: stepKeys[id],
  );

  /// The vehicle the driver holds (or a short invitation to choose one).
  Widget vehicleHeader(Object? currentPlate) {
    if (currentPlate == null) {
      return Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: NuqatiStatusBanner(
          level: NuqatiLevel.info,
          icon: Icons.directions_car_filled_outlined,
          title: tr('No vehicle yet', 'لا توجد مركبة بعد', 'ابھی کوئی گاڑی نہیں'),
          subtitle: tr('Choose your plate, take the photos and send the inspection to receive it.',
              'اختر لوحتك والتقط الصور وأرسل الفحص لاستلامها.', 'پلیٹ منتخب کریں، تصاویر لیں اور معائنہ بھیج کر گاڑی وصول کریں۔'),
        ),
      );
    }
    final status = '${assignment?['status'] ?? ''}';
    String? badge;
    var level = NuqatiLevel.info;
    if (pending) { badge = tr('Waiting for approval', 'بانتظار الموافقة', 'منظوری کا انتظار'); level = NuqatiLevel.soon; }
    else if (status == 'active') { badge = tr('With you', 'بحوزتك', 'آپ کے پاس'); level = NuqatiLevel.ok; }
    else if (status == 'rejected') { badge = tr('Rejected', 'مرفوض', 'مسترد'); level = NuqatiLevel.overdue; }
    final model = '${assignment?['make_model'] ?? legacyVehicle?['make_model'] ?? ''}';
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: NuqatiVehicleCard(
        key: const Key('handover-vehicle'),
        caption: tr('Assigned vehicle', 'المركبة الحالية', 'موجودہ گاڑی'),
        plate: '$currentPlate',
        model: model,
        badge: badge,
        badgeLevel: level,
        footer: Text(
          legacyVehicle != null && assignment == null
              ? tr('Existing assignment: do the first inspection.', 'ربط سابق: يجب إجراء فحص الاستلام الأولي.', 'پہلے سے دی گئی گاڑی: پہلا معائنہ کریں۔')
              : pending
                  ? tr('The inspection was sent.', 'تم إرسال الفحص.', 'معائنہ بھیجا جا چکا ہے۔')
                  : receiving
                      ? tr('Next: receive the vehicle (first inspection).', 'التالي: استلام المركبة (فحص أولي).', 'اگلا: گاڑی وصول کریں (پہلا معائنہ)۔')
                      : tr('Next: return the vehicle (return inspection).', 'التالي: تسليم المركبة (فحص التسليم).', 'اگلا: گاڑی واپس کریں (واپسی کا معائنہ)۔'),
          style: const TextStyle(color: Colors.white70, fontSize: 14),
        ),
      ),
    );
  }

  Widget vehicleStep(int number) => step('vehicle', number, tr('Choose your vehicle', 'اختر مركبتك', 'اپنی گاڑی منتخب کریں'), done: selectedVehicleId != null, children: [
    DropdownButtonFormField<int>(
      key: ValueKey(selectedVehicleId), value: selectedVehicleId,
      isExpanded: true, dropdownColor: blue, style: const TextStyle(color: Colors.white, fontSize: 16),
      decoration: decoration(tr('Select company plate', 'اختر لوحة الشركة', 'کمپنی کی پلیٹ منتخب کریں')),
      items: vehicles.where((e) => e['available'] == true || e['id'] == selectedVehicleId)
          .map<DropdownMenuItem<int>>((v) => DropdownMenuItem<int>(value: v['id'] as int,
              child: Text('${v['plate_number']}  ·  ${v['make_model'] ?? ''}', textDirection: TextDirection.ltr, overflow: TextOverflow.ellipsis))).toList(),
      onChanged: (value) { setState(() { selectedVehicleId = value; priorInspection = null; detailsVisible = false; photos.clear(); }); },
    ),
  ]);

  /// "Previous condition report": a quiet link, and what it shows.
  Widget previousReport() {
    if (selectedVehicleId == null) return const SizedBox.shrink();
    final prior = priorInspection;
    final damaged = (prior?['damage_items'] as List?)?.length ?? 0;
    final missing = ((prior?['missing_items'] as List?) ?? const []).map((e) => word('$e')).join(' · ');
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Align(
        alignment: AlignmentDirectional.centerStart,
        child: TextButton.icon(
          key: const Key('previous-report'),
          onPressed: loadPreviousCondition,
          icon: const Icon(Icons.history, color: lime),
          label: Text(tr('Previous condition report', 'آخر تقرير حالة للمركبة', 'پچھلی حالت کی رپورٹ'), style: const TextStyle(color: lime, fontSize: 15, fontWeight: FontWeight.w800)),
        ),
      ),
      if (detailsVisible && prior != null) panel(Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(tr('Previous inspection', 'الفحص السابق', 'پچھلا معائنہ'), style: const TextStyle(color: lime, fontSize: 15.5, fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        Text('${tr('Odometer', 'العداد', 'اوڈومیٹر')}: ${prior['odometer_km']} ${tr('km', 'كم', 'کلومیٹر')}  ·  ${tr('Engine', 'المحرك', 'انجن')}: ${word('${prior['engine_status']}')}',
            style: const TextStyle(color: Colors.white)),
        Text('${tr('Damage', 'الأضرار', 'نقصانات')}: $damaged  ·  ${tr('Missing', 'المفقود', 'گمشدہ')}: ${missing.isEmpty ? '-' : missing}', style: const TextStyle(color: Colors.white70)),
        const SizedBox(height: 8),
        Wrap(spacing: 8, runSpacing: 8, children: previousPhotos.entries.map((e) => ClipRRect(borderRadius: BorderRadius.circular(9), child: Image.memory(e.value, width: 125, height: 95, fit: BoxFit.cover))).toList()),
      ])),
    ]);
  }

  Widget photosStep(int number) {
    final taken = requiredPhotos.where(photos.containsKey).length;
    return step('photos', number, tr('Photograph the vehicle', 'صوّر المركبة', 'گاڑی کی تصاویر لیں'),
        done: taken == requiredPhotos.length, trailing: '$taken / ${requiredPhotos.length}', children: [
      Text(tr('Take all 8 photos. Photos are never stored as offline drafts.', 'التقط الصور الثماني. لا تُحفظ الصور في مسودات دون اتصال.', 'آٹھوں تصاویر لیں۔ تصاویر آف لائن ڈرافٹ کے طور پر محفوظ نہیں ہوتیں۔'),
          style: const TextStyle(color: Colors.white70, fontSize: 13.5)),
      const SizedBox(height: 12),
      NuqatiPhotoGrid(children: [
        for (final key in requiredPhotos) NuqatiPhotoTile(key: Key('photo-$key'), label: photoLabel(key), bytes: photos[key], onTap: submitting ? null : () => takePhoto(key)),
      ]),
    ]);
  }

  Widget conditionStep(int number, HandoverTodo left) => step('condition', number, tr('Vehicle condition', 'حالة المركبة', 'گاڑی کی حالت'),
      done: !left.odometer && left.enginePhotos == 0, children: [
    label(tr('Odometer reading', 'قراءة العداد بالكيلومتر', 'اوڈومیٹر کی ریڈنگ')),
    TextField(
      key: const Key('odometer-field'), controller: odometer, textDirection: TextDirection.ltr,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      onChanged: (_) => setState(() {}),
      style: const TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w800),
      decoration: decoration('0', suffix: tr('km', 'كم', 'کلومیٹر')),
    ),
    const SizedBox(height: 18),
    label(tr('Engine', 'حالة المحرك', 'انجن کی حالت')),
    NuqatiSegmented(
      key: const Key('engine-seg'),
      labels: [for (final v in _engineValues) word(v)], selected: _engineValues.indexOf(engine),
      onSelected: (i) => setState(() => engine = _engineValues[i]),
    ),
    if (engine == 'warning' || engine == 'problem') ...[
      hint(tr('A photo of the engine or its warning light is required.', 'مطلوب صورة للمحرك أو لمبة التحذير.', 'انجن یا اس کی وارننگ لائٹ کی تصویر لازمی ہے۔')),
      const SizedBox(height: 10),
      NuqatiPhotoGrid(children: [
        NuqatiPhotoTile(key: const Key('photo-engine'), label: photoLabel('engine'), bytes: photos['engine'], highlight: !photos.containsKey('engine'), onTap: submitting ? null : () => takePhoto('engine')),
      ]),
    ],
    const SizedBox(height: 18),
    label(tr('Inside the cabin', 'حالة المقصورة', 'کیبن کی حالت')),
    NuqatiSegmented(
      key: const Key('interior-seg'),
      labels: [for (final v in _interiorValues) word(v)], selected: _interiorValues.indexOf(interior),
      onSelected: (i) => setState(() => interior = _interiorValues[i]),
    ),
    const SizedBox(height: 18),
    label(tr('Warning lights on the dashboard', 'رسائل تحذير الطبلون', 'ڈیش بورڈ کی وارننگ لائٹس')),
    TextField(
      key: const Key('warnings-field'), controller: warnings, maxLength: 500,
      style: const TextStyle(color: Colors.white),
      decoration: decoration(tr('Leave empty if there are none', 'اتركه فارغاً عند عدم وجود تحذير', 'اگر کوئی نہیں تو خالی چھوڑیں')),
    ),
  ]);

  Widget damageCard(int index) {
    final item = damage[index];
    final fresh = item['status'] == 'new';
    final description = item['description'] ?? '';
    return Container(
      margin: const EdgeInsets.only(top: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: const Color(0x330b1c30), borderRadius: BorderRadius.circular(14), border: Border.all(color: Colors.white12)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('${item['area']} · ${word(item['kind'] ?? 'other')}', style: const TextStyle(color: Colors.white, fontSize: 15.5, fontWeight: FontWeight.w800)),
            const SizedBox(height: 6),
            NuqatiChip(text: word(item['status'] ?? 'existing'), color: nuqatiLevelColor(fresh ? NuqatiLevel.soon : NuqatiLevel.info)),
            if (description.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 6), child: Text(description, style: const TextStyle(color: Colors.white70, fontSize: 13.5))),
          ])),
          SizedBox(
            width: 48, height: 48,
            child: IconButton(
              key: Key('remove-damage-$index'),
              tooltip: tr('Remove', 'حذف', 'ہٹائیں'),
              icon: const Icon(Icons.close, color: Colors.orangeAccent),
              onPressed: submitting ? null : () => removeDamage(index),
            ),
          ),
        ]),
        const SizedBox(height: 10),
        NuqatiPhotoGrid(children: [
          NuqatiPhotoTile(key: Key('photo-damage_$index'), label: photoLabel('damage'), bytes: photos['damage_$index'], highlight: !photos.containsKey('damage_$index'), onTap: submitting ? null : () => takePhoto('damage_$index')),
        ]),
      ]),
    );
  }

  Widget issuesStep(int number, HandoverTodo left) {
    final reported = missingItems.isNotEmpty || damage.isNotEmpty;
    final needsEquipmentPhoto = missingItems.isNotEmpty && !photos.containsKey('equipment') && !photos.keys.any((k) => k.startsWith('damage_'));
    return step('issues', number, tr('Missing items or damage', 'نواقص أو أضرار', 'گمشدہ سامان یا نقصان'),
        done: reported && left.issuePhotos == 0,
        trailing: reported ? null : tr('Optional', 'اختياري', 'اختیاری'), children: [
      label(tr('Is any equipment missing? Tap it.', 'هل ينقص شيء من المعدات؟ اضغط عليه.', 'کوئی سامان کم ہے؟ اس پر ٹیپ کریں۔')),
      Wrap(spacing: 8, runSpacing: 8, children: [
        for (final item in handoverEquipment)
          NuqatiToggleChip(
            key: Key('equipment-$item'), label: word(item), selected: missingItems.contains(item),
            onTap: submitting ? null : () => setState(() { if (missingItems.contains(item)) { missingItems.remove(item); } else { missingItems.add(item); } }),
          ),
      ]),
      if (missingItems.isNotEmpty) ...[
        hint(tr('Add a photo of the place where it should be.', 'أضف صورة للمكان الذي يجب أن يكون فيه.', 'اس جگہ کی تصویر شامل کریں جہاں یہ ہونا چاہیے۔')),
        const SizedBox(height: 10),
        NuqatiPhotoGrid(children: [
          NuqatiPhotoTile(key: const Key('photo-equipment'), label: photoLabel('equipment'), bytes: photos['equipment'], highlight: needsEquipmentPhoto, onTap: submitting ? null : () => takePhoto('equipment')),
        ]),
      ],
      const SizedBox(height: 18),
      label(tr('Any scratch or damage?', 'هل يوجد خدش أو ضرر؟', 'کوئی خراش یا نقصان؟')),
      OutlinedButton.icon(
        key: const Key('add-damage'),
        style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(50), foregroundColor: Colors.white, side: const BorderSide(color: Colors.white38)),
        onPressed: submitting || damage.length >= 10 ? null : addDamage,
        icon: const Icon(Icons.add_photo_alternate_outlined),
        label: Text(tr('Report scratch or damage', 'أضف خدشاً أو ضرراً', 'خراش یا نقصان درج کریں')),
      ),
      for (var i = 0; i < damage.length; i++) damageCard(i),
      const SizedBox(height: 18),
      label(tr('Other notes', 'ملاحظات أخرى', 'دیگر نوٹس')),
      TextField(key: const Key('notes-field'), controller: notes, maxLines: 3, maxLength: 2000, style: const TextStyle(color: Colors.white), decoration: decoration(tr('Optional', 'اختياري', 'اختیاری'))),
    ]);
  }

  Widget confirmStep(int number) => step('confirm', number, tr('Confirm', 'التأكيد', 'تصدیق'), done: acknowledged, children: [
    // A ListTile paints its tap ripple on the nearest Material; the coloured panel would hide it, so it gets a clear one of its own.
    Material(
      type: MaterialType.transparency,
      child: CheckboxListTile(
        key: const Key('confirm-box'), contentPadding: EdgeInsets.zero, activeColor: lime, checkColor: navy,
        controlAffinity: ListTileControlAffinity.leading,
        title: Text(tr('I confirm the condition and photographs are accurate.', 'أقر بصحة بيانات الفحص والصور المرفقة.', 'میں تصدیق کرتا ہوں کہ حالت اور تصاویر درست ہیں۔'), style: const TextStyle(color: Colors.white, fontSize: 15.5)),
        value: acknowledged, onChanged: submitting ? null : (v) => setState(() => acknowledged = v ?? false),
      ),
    ),
    hint(tr('A clean inspection is approved automatically; discrepancies require supervisor review.',
        'يتم اعتماد الفحص السليم تلقائياً؛ والأضرار أو الفروقات تتطلب مراجعة المشرف.',
        'صاف معائنہ خودکار طور پر منظور ہوتا ہے؛ نقصان یا فرق ہو تو سپروائزر جائزہ لیتا ہے۔')),
  ]);

  /// The bar at the bottom: a message (or what is left to do) and the button.
  Widget bottomBar(HandoverTodo left) {
    final readyLevel = left.done ? NuqatiLevel.ok : NuqatiLevel.info;
    final color = nuqatiLevelColor(message.isNotEmpty ? messageLevel : readyLevel);
    final line = message.isNotEmpty
        ? Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Padding(padding: const EdgeInsets.only(top: 1), child: Icon(nuqatiLevelIcon(messageLevel), size: 20, color: color)),
            const SizedBox(width: 8),
            Expanded(child: Text(message, key: const Key('handover-message'), maxLines: 4, overflow: TextOverflow.ellipsis, style: TextStyle(color: color, fontSize: 14.5, fontWeight: FontWeight.w700))),
            InkWell(
              key: const Key('dismiss-message'), onTap: () => setState(() => message = ''),
              child: const SizedBox(width: 40, height: 28, child: Icon(Icons.close, size: 18, color: Colors.white54)),
            ),
          ])
        : InkWell(
            key: const Key('todo'),
            onTap: left.firstStep == null ? null : () => scrollToStep(left.firstStep!),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Row(children: [
                Icon(left.done ? Icons.check_circle_rounded : Icons.checklist_rounded, size: 20, color: color),
                const SizedBox(width: 8),
                Expanded(child: Text(handoverTodoText(widget.language, left), style: TextStyle(color: color, fontSize: 14.5, fontWeight: FontWeight.w800))),
              ]),
            ),
          );
    return Directionality(
      textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
      child: NuqatiBottomBar(
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Material(type: MaterialType.transparency, child: line),
          const SizedBox(height: 8),
          ElevatedButton.icon(
            key: const Key('submit'),
            style: ElevatedButton.styleFrom(backgroundColor: lime, foregroundColor: navy, minimumSize: const Size.fromHeight(54), padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12)),
            onPressed: submitting ? null : submit,
            icon: submitting ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2, color: navy)) : const Icon(Icons.verified_user),
            label: Text(
              submitting
                  ? tr('Sending...', 'جارٍ الإرسال', 'بھیجا جا رہا ہے')
                  : receiving ? tr('Receive vehicle', 'استلام المركبة', 'گاڑی وصول کریں') : tr('Return vehicle', 'تسليم المركبة', 'گاڑی واپس کریں'),
              textAlign: TextAlign.center, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w900),
            ),
          ),
        ]),
      ),
    );
  }

  Widget offlinePanel() => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
    NuqatiStatusBanner(
      level: NuqatiLevel.overdue, icon: Icons.wifi_off_rounded,
      title: tr('No connection', 'لا يوجد اتصال', 'کنکشن نہیں'),
      subtitle: message.isEmpty
          ? tr('Internet connection and backend verification are required. No inspection or plate change is available offline.',
              'يلزم الاتصال بالإنترنت والتحقق من الخادم. لا يوجد استلام أو تسليم أو تغيير لوحة دون اتصال.',
              'انٹرنیٹ اور سرور تصدیق لازم ہے۔ آف لائن وصولی یا واپسی ممکن نہیں۔')
          : message,
    ),
    const SizedBox(height: 12),
    ElevatedButton.icon(
      key: const Key('handover-retry'),
      style: ElevatedButton.styleFrom(backgroundColor: lime, foregroundColor: navy, minimumSize: const Size.fromHeight(50)),
      onPressed: refresh, icon: const Icon(Icons.refresh),
      label: Text(tr('Try again', 'إعادة المحاولة', 'دوبارہ کوشش کریں'), style: const TextStyle(fontWeight: FontWeight.w800)),
    ),
  ]);

  @override Widget build(BuildContext context) {
    final held = assignment != null;
    final canInspect = online && !pending;
    final selectionLocked = held || legacyVehicle != null;
    final currentPlate = assignment?['plate_number'] ?? legacyVehicle?['plate_number'];
    final left = todo();
    final keyboardOpen = MediaQuery.viewInsetsOf(context).bottom > 0;
    var number = 0;
    return Scaffold(
      backgroundColor: navy,
      appBar: AppBar(
        backgroundColor: navy, foregroundColor: Colors.white,
        title: Text(tr('Vehicle handover', 'استلام وتسليم المركبة', 'گاڑی وصولی / واپسی')),
        actions: [IconButton(icon: const Icon(Icons.refresh), tooltip: tr('Refresh', 'تحديث', 'تازہ کریں'), onPressed: submitting ? null : refresh)],
      ),
      bottomNavigationBar: canInspect && !keyboardOpen ? bottomBar(left) : null,
      body: Directionality(
        textDirection: rtl ? TextDirection.rtl : TextDirection.ltr,
        child: SingleChildScrollView(
          keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (loading) const Padding(padding: EdgeInsets.symmetric(vertical: 40), child: Center(child: CircularProgressIndicator(color: lime))),
            if (!online && !loading) offlinePanel(),
            if (online) ...[
              vehicleHeader(currentPlate),
              if (pending) Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: NuqatiStatusBanner(
                  key: const Key('pending-banner'),
                  level: NuqatiLevel.soon,
                  title: tr('Waiting for supervisor approval', 'بانتظار موافقة المشرف', 'سپروائزر کی منظوری کا انتظار'),
                  subtitle: tr('You cannot change plates or submit another inspection until it is approved.',
                      'لا يمكن تغيير اللوحة أو تقديم فحص آخر قبل الموافقة.', 'منظوری تک پلیٹ بدلنا یا دوسرا معائنہ بھیجنا ممکن نہیں۔'),
                ),
              ),
              if (!canInspect && message.isNotEmpty) Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: NuqatiStatusBanner(key: const Key('handover-message'), level: messageLevel, title: message),
              ),
              if (canInspect) ...[
                if (!selectionLocked) vehicleStep(++number),
                previousReport(),
                photosStep(++number),
                conditionStep(++number, left),
                issuesStep(++number, left),
                confirmStep(++number),
              ],
              const SizedBox(height: 4),
              Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                const Icon(Icons.cloud_done_outlined, size: 16, color: Colors.white38),
                const SizedBox(width: 6),
                Flexible(child: Text(tr('Online only · verified with Nuqati', 'يتطلب الإنترنت · تحقق مباشر من الخادم', 'صرف انٹرنیٹ پر'),
                    textAlign: TextAlign.center, style: const TextStyle(color: Colors.white38, fontSize: 12.5))),
              ]),
            ],
          ]),
        ),
      ),
    );
  }
}

/// "Report damage": where, what, a short description, and whether it is new. It owns its text controllers, so they are released only
/// when the dialog has finished closing (disposing them right after the route is popped, while it is still fading out, throws).
class _DamageDialog extends StatefulWidget {
  const _DamageDialog({required this.language, required this.initialState});

  final String language;
  final String initialState;

  @override
  State<_DamageDialog> createState() => _DamageDialogState();
}

class _DamageDialogState extends State<_DamageDialog> {
  static const blue = Color(0xff1b3548);
  final area = TextEditingController(), description = TextEditingController();
  String type = 'scratch';
  late String state = widget.initialState;
  String? problem;

  String tr(String en, String ar, String ur) => widget.language == 'ar' ? ar : (widget.language == 'ur' ? ur : en);

  @override
  void dispose() {
    area.dispose();
    description.dispose();
    super.dispose();
  }

  List<DropdownMenuItem<String>> options(List<String> values) =>
      values.map((value) => DropdownMenuItem<String>(value: value, child: Text(handoverWord(widget.language, value)))).toList();

  void add() {
    if (area.text.trim().length < 2 || description.text.trim().length < 3) {
      setState(() => problem = tr('Write where it is and a short description.', 'اكتب الموقع ووصفًا قصيرًا.', 'جگہ اور مختصر تفصیل لکھیں۔'));
      return;
    }
    Navigator.pop(context, <String, String>{'area': area.text.trim(), 'description': description.text.trim(), 'kind': type, 'status': state});
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      backgroundColor: blue,
      title: Text(tr('Report damage', 'توثيق الضرر', 'نقصان درج کریں'), style: const TextStyle(color: Colors.white)),
      content: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(
            key: const Key('damage-area'), controller: area, style: const TextStyle(color: Colors.white),
            decoration: InputDecoration(labelText: tr('Where? (door, bumper...)', 'الموقع (باب، صدام...)', 'کہاں؟ (دروازہ، بمپر...)')),
          ),
          const SizedBox(height: 8),
          DropdownButtonFormField<String>(
            value: type, isExpanded: true, dropdownColor: blue, style: const TextStyle(color: Colors.white),
            decoration: InputDecoration(labelText: tr('What happened?', 'نوع الضرر', 'کیا ہوا؟')),
            items: options(_damageKinds), onChanged: (v) => setState(() => type = v ?? type),
          ),
          const SizedBox(height: 8),
          TextField(
            key: const Key('damage-description'), controller: description, maxLines: 3, style: const TextStyle(color: Colors.white),
            decoration: InputDecoration(labelText: tr('Short description', 'الوصف', 'مختصر تفصیل')),
          ),
          const SizedBox(height: 8),
          DropdownButtonFormField<String>(
            value: state, isExpanded: true, dropdownColor: blue, style: const TextStyle(color: Colors.white),
            decoration: InputDecoration(labelText: tr('Is it new?', 'حالة الضرر', 'کیا یہ نیا ہے؟')),
            items: options(const ['existing', 'new']), onChanged: (v) => setState(() => state = v ?? state),
          ),
          if (problem != null) Padding(padding: const EdgeInsets.only(top: 10), child: Text(problem!, style: const TextStyle(color: Colors.orangeAccent))),
        ]),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: Text(tr('Cancel', 'إلغاء', 'منسوخ'))),
        TextButton(key: const Key('damage-add'), onPressed: add, child: Text(tr('Add', 'إضافة', 'شامل کریں'))),
      ],
    );
  }
}
