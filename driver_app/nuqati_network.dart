// Nuqati Driver HTTPS failover. The backup is opt-in at build time and must
// resolve to the SAME production API/database. Never bypass Android VPN routes.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;
import 'package:http/http.dart' as http;

const String _backupBase = String.fromEnvironment('NUQATI_FALLBACK_API');
DateTime? _preferBackupUntil;

Uri? nuqatiBackupFor(Uri original) {
  if (_backupBase.trim().isEmpty || original.scheme != 'https') return null;
  final backup = Uri.tryParse(_backupBase.trim());
  if (backup == null || backup.scheme != 'https' || backup.host.isEmpty ||
      backup.userInfo.isNotEmpty || backup.hasQuery || backup.hasFragment ||
      (backup.path.isNotEmpty && backup.path != '/') ||
      backup.host == original.host ||
      // Tokens and location data must not be sent to an unrelated hostname.
      !(backup.host == 'al-riadah.sa' || backup.host.endsWith('.al-riadah.sa'))) {
    return null;
  }
  return original.replace(host: backup.host, port: backup.hasPort ? backup.port : 443);
}

bool _networkFailure(Object e) =>
    e is SocketException || e is TimeoutException ||
    e is HandshakeException || e is http.ClientException || e is HttpException;

// Replaying an arbitrary POST after a lost response can duplicate operations.
// Restrict automatic POST failover to established idempotent/receipt-based paths.
bool _canRetryPost(Uri uri) {
  final path = uri.path;
  return path == '/api/v1/mobile/tracking-heartbeat' ||
      path == '/api/v1/auth/driver-refresh' ||
      path == '/api/v1/mobile/trips/start' ||
      (path.startsWith('/api/v1/mobile/trips/') &&
          (path.endsWith('/sample') || path.endsWith('/samples') || path.endsWith('/safety-event') ||
           path.endsWith('/finish'))) ||
      path == '/api/v1/mobile/privacy-evidence' ||
      path == '/api/v1/mobile/notification-evidence' ||
      path == '/api/v1/mobile/lifecycle-event' ||
      path == '/api/v1/mobile/diagnostics';
}

Future<http.Response> _send(
  Uri uri, {required String method, Map<String, String>? headers, Object? body,
  Duration timeout = const Duration(seconds: 10),
}) async {
  Future<http.Response> execute(Uri target) {
    final Future<http.Response> sent = method == 'POST'
        ? http.post(target, headers: headers, body: body)
        : (method == 'PUT'
            ? http.put(target, headers: headers, body: body)
            : http.get(target, headers: headers));
    return sent.timeout(timeout);
  }
  final backup = nuqatiBackupFor(uri);
  // A PUT stores a value, so repeating it after a lost response changes nothing: it may use the backup like a GET.
  final retryAllowed = method != 'POST' || _canRetryPost(uri);
  if (backup == null || !retryAllowed) return execute(uri);
  final preferBackup = _preferBackupUntil?.isAfter(DateTime.now()) ?? false;
  final first = preferBackup ? backup : uri;
  final second = preferBackup ? uri : backup;
  http.Response response;
  try {
    response = await execute(first);
  } catch (error) {
    if (!_networkFailure(error)) rethrow;
    // The primary network path failed. Make only one attempt on the backup.
    final recovered = await execute(second);
    if (recovered.statusCode < 500) {
      _preferBackupUntil = second == backup
          ? DateTime.now().add(const Duration(minutes: 2)) : null;
    }
    return recovered;
  }
  if (response.statusCode != 502 && response.statusCode != 503 &&
      response.statusCode != 504) return response;
  // Do not discard the known HTTP response when the alternative is also down.
  try {
    final recovered = await execute(second);
    if (recovered.statusCode < 500) {
      _preferBackupUntil = second == backup
          ? DateTime.now().add(const Duration(minutes: 2)) : null;
    }
    return recovered;
  } catch (_) {
    return response;
  }
}

Future<http.Response> nuqatiHttpGet(Uri uri, {Map<String, String>? headers,
  Duration timeout = const Duration(seconds: 10)}) =>
    _send(uri, method: 'GET', headers: headers, timeout: timeout);

Future<http.Response> nuqatiHttpPost(Uri uri, {Map<String, String>? headers,
  Object? body, Duration timeout = const Duration(seconds: 10)}) =>
    _send(uri, method: 'POST', headers: headers, body: body, timeout: timeout);

Future<http.Response> nuqatiHttpPut(Uri uri, {Map<String, String>? headers,
  Object? body, Duration timeout = const Duration(seconds: 10)}) =>
    _send(uri, method: 'PUT', headers: headers, body: body, timeout: timeout);


// ---------------------------------------------------------------------------------------------------------------------
// Errors: reported to the server for support, and said politely to the person (December 2026)
// ---------------------------------------------------------------------------------------------------------------------
// When something goes wrong that is not the network, the app sends what went wrong and where in the code to
// POST /api/v1/mobile/app-errors (backend/app/features/app_errors.py) and shows a polite sentence with a short reference that
// support can look up. A report never carries a position, a phone or Iqama number, an e-mail address or a token: they are replaced
// here, and again on the server. Network failures are ordinary and are not reported.

final List<RegExp> _scrubPatterns = <RegExp>[
  RegExp(r'bearer\s+[A-Za-z0-9._\-]+', caseSensitive: false),
  RegExp(r'eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}'),
  RegExp(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}'),
  RegExp(r'-?\d{1,3}\.\d{4,}'),
  RegExp(r'\d{6,}'),
];
const List<String> _scrubWords = <String>['<token>', '<token>', '<email>', '<coordinate>', '<number>'];
final RegExp _addressQuery = RegExp(r'(https?://[^\s?#"]+)[?#][^\s"]*');

/// The text with anything that could name a person or a place replaced (the server does the same again).
String nuqatiScrubErrorText(String text, {int max = 400}) {
  // the page of an address stays, its query (which may hold a token) goes
  var out = text.replaceAllMapped(_addressQuery, (match) => match.group(1) ?? '');
  for (var i = 0; i < _scrubPatterns.length; i++) {
    out = out.replaceAll(_scrubPatterns[i], _scrubWords[i]);
  }
  out = out.trim();
  return out.length > max ? out.substring(0, max) : out;
}

const String _referenceLetters = '23456789ABCDEFGHJKMNPQRSTVWXYZ';

/// A short reference a person can read to support: E- and six characters, none of which can be mistaken for another.
String nuqatiNewErrorReference([math.Random? random]) {
  final rng = random ?? math.Random.secure();
  final buffer = StringBuffer('E-');
  for (var i = 0; i < 6; i++) {
    buffer.write(_referenceLetters[rng.nextInt(_referenceLetters.length)]);
  }
  return buffer.toString();
}

bool nuqatiIsOrdinaryNetworkError(Object error) => _networkFailure(error);

/// Collects errors and sends them when the phone is signed in and online. Nothing is written to the phone's storage.
class NuqatiErrorReporter {
  String app = 'driver';
  String version = '';
  String? api;
  Future<String?> Function()? accessToken;

  /// For tests: replaces the HTTP call. Returns true when the server accepted the batch.
  Future<bool> Function(List<Map<String, dynamic>> reports)? sender;

  final List<Map<String, dynamic>> queue = <Map<String, dynamic>>[];
  final Map<String, String> _recentReference = <String, String>{};
  final Map<String, DateTime> _recentTime = <String, DateTime>{};
  bool _sending = false;

  void configure({required String app, required String api, required Future<String?> Function() accessToken, String version = ''}) {
    this.app = app;
    this.api = api;
    this.accessToken = accessToken;
    this.version = version;
  }

  /// Records an error and returns its reference, or null for an ordinary network failure (nothing is reported then).
  /// The same error within ten minutes is counted on the report already waiting, and gets the same reference.
  String? capture(Object error, StackTrace? stack, {String kind = 'handled', String screen = ''}) {
    if (nuqatiIsOrdinaryNetworkError(error)) return null;
    final message = nuqatiScrubErrorText('${error.runtimeType}: $error');
    final lines = nuqatiScrubErrorText((stack ?? StackTrace.empty).toString(), max: 6000).split('\n');
    final trace = lines.take(40).join('\n');
    final key = '$kind|${error.runtimeType}|${lines.take(3).join('|')}';
    final now = DateTime.now();
    final last = _recentTime[key];
    if (last != null && now.difference(last) < const Duration(minutes: 10)) {
      final reference = _recentReference[key]!;
      for (final waiting in queue) {
        if (waiting['reference'] == reference) waiting['count'] = (waiting['count'] as int) + 1;
      }
      return reference;
    }
    final reference = nuqatiNewErrorReference();
    if (_recentTime.length > 50) {
      _recentTime.clear();
      _recentReference.clear();
    }
    _recentTime[key] = now;
    _recentReference[key] = reference;
    if (queue.length >= 20) queue.removeAt(0);
    queue.add(<String, dynamic>{
      'app': app, 'kind': kind, 'message': message, 'stack': trace, 'screen': screen, 'reference': reference,
      'platform': Platform.isIOS ? 'ios' : (Platform.isAndroid ? 'android' : Platform.operatingSystem),
      'app_version': version, 'os_version': nuqatiScrubErrorText(Platform.operatingSystemVersion, max: 48), 'count': 1,
    });
    // Sent at once, off the caller's path; with no server set (or signed out) this does nothing and the report waits.
    unawaited(Future<void>.microtask(flush));
    return reference;
  }

  /// Sends what is waiting (at most ten at a time). What cannot be sent stays for the next try.
  Future<void> flush() async {
    if (_sending || queue.isEmpty) return;
    _sending = true;
    try {
      final batch = queue.take(10).map((r) => Map<String, dynamic>.from(r)).toList();
      var accepted = false;
      final custom = sender;
      if (custom != null) {
        accepted = await custom(batch);
      } else {
        final base = api;
        final token = accessToken == null ? null : await accessToken!();
        if (base == null || token == null || token.isEmpty) return;
        final response = await nuqatiHttpPost(Uri.parse('$base/api/v1/mobile/app-errors'),
            headers: <String, String>{'Authorization': 'Bearer $token', 'Content-Type': 'application/json'},
            body: jsonEncode(<String, dynamic>{'reports': batch}), timeout: const Duration(seconds: 15));
        // 422 means the server will never take this batch: drop it rather than send it for ever.
        accepted = (response.statusCode >= 200 && response.statusCode < 300) || response.statusCode == 422;
      }
      if (accepted) {
        final sent = batch.map((r) => r['reference']).toSet();
        queue.removeWhere((r) => sent.contains(r['reference']));
      }
    } catch (_) {
      // Offline or the server is away: the reports wait in memory for the next error or the next call.
    } finally {
      _sending = false;
    }
  }
}

final NuqatiErrorReporter nuqatiErrors = NuqatiErrorReporter();

String _pick(String language, String en, String ar, String ur) => language == 'ar' ? ar : (language == 'ur' ? ur : en);

/// The polite sentence for an error that is not explained elsewhere, with the reference when the error was reported.
String nuqatiPoliteErrorText(String language, String? reference) {
  final tail = reference == null ? '' : _pick(language, ' Reference: $reference', ' المرجع: $reference', ' حوالہ: $reference');
  return _pick(language, 'Sorry, something went wrong. We have told our support team and they will look into it. Please try again.',
          'عذراً، حدث خطأ. أبلغنا فريق الدعم وسيعملون على حله. حاول مرة أخرى من فضلك.',
          'معذرت، کچھ غلط ہو گیا۔ ہم نے سپورٹ ٹیم کو بتا دیا ہے اور وہ اسے دیکھیں گے۔ براہ کرم دوبارہ کوشش کریں۔') +
      tail;
}

/// What to say to the person for [error]: the network sentences for a network failure, the app's own words for an error the
/// app raised on purpose (a StateError carries a sentence written for the person), and otherwise the polite sentence, with the
/// error reported to support.
String nuqatiUserMessage(String language, Object error, [StackTrace? stack]) {
  if (error is TimeoutException) {
    return _pick(language, 'The server is taking too long to answer. Please try again in a moment.', 'الخادم يستغرق وقتاً طويلاً للرد. حاول بعد لحظات من فضلك.',
        'سرور جواب دینے میں بہت وقت لے رہا ہے۔ براہ کرم تھوڑی دیر بعد کوشش کریں۔');
  }
  if (nuqatiIsOrdinaryNetworkError(error)) {
    return _pick(language, 'No internet connection. Please check it and try again.', 'لا يوجد اتصال بالإنترنت. تحقق منه وحاول مرة أخرى من فضلك.',
        'انٹرنیٹ کنکشن نہیں ہے۔ براہ کرم چیک کر کے دوبارہ کوشش کریں۔');
  }
  if (error is StateError) return error.message;
  return nuqatiPoliteErrorText(language, nuqatiErrors.capture(error, stack));
}
