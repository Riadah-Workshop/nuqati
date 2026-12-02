// The phone's side of notifications from the server (push): telling the server which phone this is, and the words of the test button.
//
// When a manager sends a message, the server asks Apple (iPhone, backend/app/push_logic.py) or Google (Android, backend/app/fcm_logic.py)
// to show a notification on the phones of the drivers addressed, also when the app is closed. For that the server needs the address the
// maker's push service gave this phone. iOS hands it to the Swift part of the app (AppDelegate.swift, a moment after the app starts, whether
// or not the driver has allowed notifications); Android hands it over from MainActivity.kt (Firebase Cloud Messaging; only when the build was
// given the project's google-services.json, ops/android/prepare_firebase.py, otherwise there is no address and nothing is registered).
// Both are asked through the same channel method, 'pushToken'. This file passes the address on to the server.
//
// Nothing here is a screen. The rules are written so they can be tested without a phone: the phone and the server are two functions
// handed in by main.dart, and the test of the button is a function from the server's answer to a sentence.

String pushText(String language, String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);

/// Gives the server this phone's address, and again when it changed, when the language changed, or after half a day (the server
/// forgets a phone that has not said so for 180 days). It does nothing while the phone has no address yet, and tries again at the
/// next call when the server did not answer. Cheap to call as often as the inbox is checked.
class NuqatiPushRegistrar {
  NuqatiPushRegistrar({required this.readToken, required this.send, DateTime Function()? clock, this.renewEvery = const Duration(hours: 12)})
      : _clock = clock ?? DateTime.now;

  /// The address the phone's push service gave this phone (iOS: hexadecimal; Android: Firebase's registration token, whose letters are
  /// case-sensitive), or null when it has none yet.
  final Future<String?> Function() readToken;

  /// Tells the server; true when it accepted it.
  final Future<bool> Function(String token, String language) send;
  final Duration renewEvery;
  final DateTime Function() _clock;

  String? _token;
  String? _language;
  DateTime? _at;
  bool _busy = false;

  /// The address the server was last given, or null (not yet, or forgotten after signing out).
  String? get registeredToken => _token;

  /// True when the server has this phone's address after the call. [force] gives it again even if it was given recently.
  Future<bool> ensure(String language, {bool force = false}) async {
    if (_busy) return _token != null;
    _busy = true;
    try {
      final token = ((await readToken()) ?? '').trim(); // never changed: an Android token is case-sensitive (the server lower-cases iPhone ones)
      if (token.isEmpty) return false;
      final upToDate = _token == token && _language == language && _at != null && _clock().difference(_at!) < renewEvery;
      if (upToDate && !force) return true;
      if (await send(token, language)) {
        _token = token;
        _language = language;
        _at = _clock();
        return true;
      }
      return false;
    } catch (_) {
      return false; // no address yet, no network, an old system, no Google services: the next call tries again
    } finally {
      _busy = false;
    }
  }

  /// After signing out: the next [ensure] gives the address again (for whoever signs in next).
  void forget() {
    _token = null;
    _language = null;
    _at = null;
  }
}

/// Google's reasons are upper-case words joined by underscores (UNREGISTERED, SENDER_ID_MISMATCH), Apple's are one word (BadDeviceToken).
/// Anything that is not such a word is not shown.
final RegExp _reasonWord = RegExp(r'^[A-Za-z_]{1,40}$');
List<String> _pushReasons(Map<String, dynamic>? answer) =>
    (answer?['reasons'] is List) ? (answer!['reasons'] as List).map((r) => '$r').where(_reasonWord.hasMatch).toList() : <String>[];

/// The answers whose words differ on Android; null for the others (the server is not set up, no answer), which read the same everywhere.
String? _androidAnswer(String language, Map<String, dynamic>? answer) {
  switch (answer?['state']) {
    case 'sent':
      return pushText(
          language,
          'A test notification was sent. It should appear in a few seconds. If it does not, check that Do Not Disturb is off and that the battery saver is not blocking Nuqati.',
          'تم إرسال إشعار تجريبي. يجب أن يظهر خلال ثوانٍ. إن لم يظهر فتأكد من إيقاف وضع عدم الإزعاج وأن موفر البطارية لا يمنع نقاطي.',
          'ٹیسٹ اطلاع بھیج دی گئی ہے۔ یہ چند سیکنڈ میں ظاہر ہونی چاہیے۔ ظاہر نہ ہو تو دیکھیں کہ ڈو ناٹ ڈسٹرب بند ہے اور بیٹری سیور نقاطی کو نہیں روک رہا۔');
    case 'no_device':
      return pushText(
          language,
          'This phone has not registered for notifications yet. Keep the internet on for a minute, then try again. If it keeps happening, close Nuqati, open it again, and check that the phone has Google Play services.',
          'لم يسجل هذا الهاتف للإشعارات بعد. أبقِ الإنترنت مفعلاً دقيقة ثم حاول مرة أخرى. إن تكرر ذلك فأغلق نقاطي وافتحه من جديد وتأكد أن الهاتف يحتوي على خدمات Google Play.',
          'یہ فون ابھی اطلاعات کے لیے رجسٹر نہیں ہوا۔ ایک منٹ انٹرنیٹ چالو رکھیں اور دوبارہ کوشش کریں۔ بار بار ہو تو نقاطی بند کر کے دوبارہ کھولیں اور دیکھیں کہ فون میں Google Play services موجود ہیں۔');
    case 'failed':
      final reasons = _pushReasons(answer);
      final detail = reasons.isEmpty ? '' : ' (${reasons.join(', ')})';
      return pushText(
          language,
          'Google did not accept the notification$detail. Messages still arrive inside the app. Ask your administrator to check the notification settings.',
          'لم تقبل Google الإشعار$detail. ما زالت الرسائل تصل داخل التطبيق. اطلب من المسؤول مراجعة إعدادات الإشعارات.',
          'Google نے اطلاع قبول نہیں کی$detail۔ پیغامات ایپ کے اندر پھر بھی ملتے ہیں۔ اپنے منتظم سے اطلاعات کی سیٹنگز دیکھنے کو کہیں۔');
  }
  return null;
}

/// What the test button tells the driver. [answer] is the server's reply to POST /api/v1/mobile/push/test (null: it could not be asked),
/// [allowed] whether the system lets Nuqati show notifications, [android] which phone this is (the words differ: Google instead of Apple,
/// Android's settings path, Do Not Disturb and the battery saver).
String nuqatiPushTestMessage(String language, Map<String, dynamic>? answer, {required bool allowed, bool android = false}) {
  if (!allowed && android) {
    return pushText(
        language,
        'Notifications are switched off for Nuqati on this phone. Open Settings > Apps > Nuqati > Notifications and allow them, then try again.',
        'الإشعارات متوقفة لتطبيق نقاطي على هذا الهاتف. افتح الإعدادات > التطبيقات > نقاطي > الإشعارات وفعّلها ثم حاول مرة أخرى.',
        'اس فون پر نقاطی کی اطلاعات بند ہیں۔ سیٹنگز > ایپس > نقاطی > اطلاعات کھولیں، انہیں اجازت دیں اور دوبارہ کوشش کریں۔');
  }
  if (!allowed) {
    return pushText(
        language,
        'Notifications are switched off for Nuqati on this iPhone. Open Settings > Nuqati > Notifications and allow them, then try again.',
        'الإشعارات متوقفة لتطبيق نقاطي على هذا الآيفون. افتح الإعدادات > نقاطي > الإشعارات وفعّلها ثم حاول مرة أخرى.',
        'اس آئی فون پر نقاطی کی اطلاعات بند ہیں۔ سیٹنگز > نقاطی > اطلاعات کھولیں، انہیں اجازت دیں اور دوبارہ کوشش کریں۔');
  }
  if (android) {
    final text = _androidAnswer(language, answer);
    if (text != null) return text;
  }
  switch (answer?['state']) {
    case 'sent':
      return pushText(
          language,
          'A test notification was sent. It should appear in a few seconds. If it does not, check that Focus or Do Not Disturb is off.',
          'تم إرسال إشعار تجريبي. يجب أن يظهر خلال ثوانٍ. إن لم يظهر فتأكد من إيقاف وضع التركيز أو عدم الإزعاج.',
          'ٹیسٹ اطلاع بھیج دی گئی ہے۔ یہ چند سیکنڈ میں ظاہر ہونی چاہیے۔ ظاہر نہ ہو تو دیکھیں کہ فوکس یا ڈو ناٹ ڈسٹرب بند ہے۔');
    case 'no_device':
      return pushText(
          language,
          'This phone has not registered for notifications yet. Keep the internet on for a minute, then try again. If it keeps happening, close Nuqati and open it again.',
          'لم يسجل هذا الهاتف للإشعارات بعد. أبقِ الإنترنت مفعلاً دقيقة ثم حاول مرة أخرى. إن تكرر ذلك فأغلق نقاطي وافتحه من جديد.',
          'یہ فون ابھی اطلاعات کے لیے رجسٹر نہیں ہوا۔ ایک منٹ انٹرنیٹ چالو رکھیں اور دوبارہ کوشش کریں۔ بار بار ہو تو نقاطی بند کر کے دوبارہ کھولیں۔');
    case 'not_configured':
    case 'misconfigured':
      return pushText(
          language,
          'Notifications are not set up on the server yet. Messages still arrive inside the app. Ask your administrator.',
          'الإشعارات غير مفعلة على الخادم بعد. ما زالت الرسائل تصل داخل التطبيق. اسأل المسؤول.',
          'سرور پر اطلاعات ابھی سیٹ اپ نہیں ہوئیں۔ پیغامات ایپ کے اندر پھر بھی ملتے ہیں۔ اپنے منتظم سے پوچھیں۔');
    case 'failed':
      final reasons = _pushReasons(answer);
      final detail = reasons.isEmpty ? '' : ' (${reasons.join(', ')})';
      return pushText(
          language,
          'Apple did not accept the notification$detail. Messages still arrive inside the app. Ask your administrator to check the notification settings.',
          'لم تقبل Apple الإشعار$detail. ما زالت الرسائل تصل داخل التطبيق. اطلب من المسؤول مراجعة إعدادات الإشعارات.',
          'Apple نے اطلاع قبول نہیں کی$detail۔ پیغامات ایپ کے اندر پھر بھی ملتے ہیں۔ اپنے منتظم سے اطلاعات کی سیٹنگز دیکھنے کو کہیں۔');
    default:
      return pushText(
          language,
          'The test could not be sent. Check the internet connection and try again in a minute.',
          'تعذر إرسال الاختبار. تحقق من اتصال الإنترنت وحاول مرة أخرى بعد دقيقة.',
          'ٹیسٹ نہیں بھیجا جا سکا۔ انٹرنیٹ چیک کریں اور ایک منٹ بعد دوبارہ کوشش کریں۔');
  }
}
