// The driver's message inbox: what the fleet manager sends from the dashboard (announcements, advertising, meetings, recognition).
//
// Two parts:
//  * the page (DriverInboxPage): the messages, newest first, which are new, read one / read all;
//  * the check (checkDriverInbox): asks the server for messages newer than the last one this phone showed and raises a phone
//    notification for each. It is the same function whether the app is open (a timer in the screen) or the tracking service runs in
//    the background (a timer in the service), so a message is announced once however it was found.
//
// Messages are plain text: nothing here interprets HTML or links, and nothing is stored on the phone except the number of the newest
// message already announced (kept by main.dart per driver). An iPhone is also told by the server through Apple's push service
// (driver_push.dart), so it hears of a message with the app closed. Without a push service (Android, which has no Firebase here) a phone that is
// switched off, offline, or whose app was closed by the system cannot be reached; the dashboard shows each manager which phones fetched and
// opened each message.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'nuqati_network.dart';

const Color _navy = Color(0xff0d1d2c);
const Color _blue = Color(0xff1b3548);
const Color _lime = Color(0xffc3ec61);

String inboxText(String language, String en, String ar, [String? ur]) =>
    language == 'ar' ? ar : (language == 'ur' ? (ur ?? ar) : en);

String inboxCategoryName(String language, String category) {
  switch (category) {
    case 'announcement':
      return inboxText(language, 'Announcement', 'تعميم', 'اعلان');
    case 'advertising':
      return inboxText(language, 'Offer / advertisement', 'عرض / إعلان', 'پیشکش / اشتہار');
    case 'meeting':
      return inboxText(language, 'Meeting', 'اجتماع', 'میٹنگ');
    case 'recognition':
      return inboxText(language, 'Recognition', 'تقدير', 'اعتراف');
    default:
      return inboxText(language, 'Message', 'رسالة', 'پیغام');
  }
}

/// The server's times are UTC; one without a zone is read as UTC too. null when it is not a time.
DateTime? parseServerTime(Object? value) {
  if (value is! String || value.trim().isEmpty) return null;
  final text = value.trim();
  final hasZone = RegExp(r'(Z|[+-]\d{2}:?\d{2})$').hasMatch(text);
  return DateTime.tryParse(hasZone ? text : '${text}Z');
}

/// 'YYYY-MM-DD HH:MM' in the phone's own time zone; '' when there is no time.
String formatServerTime(Object? value) {
  final parsed = parseServerTime(value);
  if (parsed == null) return '';
  final local = parsed.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${local.year.toString().padLeft(4, '0')}-${two(local.month)}-${two(local.day)} ${two(local.hour)}:${two(local.minute)}';
}

/// The first part of a message for a notification: one line, at most [max] characters.
String inboxSnippet(String body, {int max = 140}) {
  final flat = body.split(RegExp(r'\s+')).where((part) => part.isNotEmpty).join(' ');
  final runes = flat.runes.toList();
  if (runes.length <= max) return flat;
  return '${String.fromCharCodes(runes.take(max - 1))}…';
}

List<Map<String, dynamic>> _maps(Object? value) =>
    value is List ? [for (final item in value) if (item is Map) Map<String, dynamic>.from(item)] : <Map<String, dynamic>>[];

int _id(Object? value) => value is num ? value.toInt() : 0;

/// What one check decided: the messages to announce one by one, or (when there are too many for that) only how many, and the number
/// of the newest message now accounted for.
class InboxNoticePlan {
  const InboxNoticePlan({required this.show, required this.summaryCount, required this.cursor});
  final List<Map<String, dynamic>> show;
  final int summaryCount;
  final int cursor;
}

/// Decides which of [items] (what the server returned) to announce.
///  * only messages newer than [lastNotifiedId] and not read yet;
///  * the first time on a phone ([lastNotifiedId] is 0) only those from the last 24 hours, so a driver who installs the app is not
///    flooded with old messages;
///  * more than [maxIndividual] at once become one "N new messages" notice.
InboxNoticePlan planInboxNotices(
  List<Map<String, dynamic>> items, {
  required int lastNotifiedId,
  required DateTime now,
  int maxIndividual = 3,
}) {
  var cursor = lastNotifiedId;
  final fresh = <Map<String, dynamic>>[];
  for (final item in items) {
    final id = _id(item['id']);
    if (id > cursor) cursor = id;
    if (id <= lastNotifiedId || item['read_at'] != null) continue;
    if (lastNotifiedId == 0) {
      final created = parseServerTime(item['created_at']);
      if (created != null && now.difference(created.toUtc()).inHours >= 24) continue;
    }
    fresh.add(item);
  }
  fresh.sort((a, b) => _id(a['id']).compareTo(_id(b['id'])));
  if (fresh.length > maxIndividual) {
    return InboxNoticePlan(show: const <Map<String, dynamic>>[], summaryCount: fresh.length, cursor: cursor);
  }
  return InboxNoticePlan(show: fresh, summaryCount: 0, cursor: cursor);
}

class InboxApiError implements Exception {
  const InboxApiError(this.message, {this.status});
  final String message;
  final int? status;
  @override
  String toString() => message;
}

class InboxResult {
  const InboxResult({required this.unread, required this.items});
  final int unread;
  final List<Map<String, dynamic>> items;
}

abstract class DriverInboxApi {
  /// GET /api/v1/mobile/inbox: [afterId] > 0 returns only newer messages. Messages returned count as delivered to the phone.
  Future<InboxResult> fetch({int afterId = 0, int limit = 50});
  Future<void> markRead(int id);
  Future<void> markAllRead();
}

class HttpDriverInboxApi implements DriverInboxApi {
  HttpDriverInboxApi({required this.api, required this.accessToken});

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
      throw InboxApiError(detail is String && detail.isNotEmpty ? detail : 'HTTP ${response.statusCode}', status: response.statusCode);
    }
    return result;
  }

  @override
  Future<InboxResult> fetch({int afterId = 0, int limit = 50}) async {
    final headers = await _headers();
    final response = await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/inbox?after_id=$afterId&limit_rows=$limit'),
        headers: headers, timeout: const Duration(seconds: 20));
    final data = _decode(response);
    return InboxResult(unread: _id(data['unread']), items: _maps(data['items']));
  }

  @override
  Future<void> markRead(int id) async {
    final headers = await _headers();
    _decode(await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/inbox/$id/read'),
        headers: headers, body: '{}', timeout: const Duration(seconds: 15)));
  }

  @override
  Future<void> markAllRead() async {
    final headers = await _headers();
    _decode(await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/inbox/read-all'),
        headers: headers, body: '{}', timeout: const Duration(seconds: 15)));
  }
}

/// One check of the inbox. Returns how many messages are unread, or throws what the server or the network threw.
/// The cursor (the newest message already announced) is moved only after the notices were raised, so a failure is tried again.
Future<int> checkDriverInbox({
  required DriverInboxApi api,
  required Future<int> Function() readCursor,
  required Future<void> Function(int cursor) writeCursor,
  required Future<void> Function(int id, String title, String body) show,
  required Future<void> Function(int count) showSummary,
  required DateTime now,
}) async {
  final cursor = await readCursor();
  final result = await api.fetch(afterId: cursor, limit: 20);
  final plan = planInboxNotices(result.items, lastNotifiedId: cursor, now: now);
  for (final item in plan.show) {
    await show(_id(item['id']), '${item['title'] ?? ''}', inboxSnippet('${item['body'] ?? ''}'));
  }
  if (plan.summaryCount > 0) await showSummary(plan.summaryCount);
  if (plan.cursor > cursor) await writeCursor(plan.cursor);
  return result.unread;
}

String inboxProblemText(String language, Object error) {
  String t(String en, String ar, [String? ur]) => inboxText(language, en, ar, ur);
  if (error is SocketException) {
    return t('No internet connection. Reconnect and try again.', 'لا يوجد اتصال بالإنترنت. أعد الاتصال وحاول مجددًا.',
        'انٹرنیٹ نہیں ہے۔ دوبارہ کنیکٹ کر کے کوشش کریں۔');
  }
  if (error is TimeoutException) {
    return t('The server did not answer in time. Try again.', 'لم يرد الخادم في الوقت المناسب. حاول مجددًا.',
        'سرور نے وقت پر جواب نہیں دیا۔ دوبارہ کوشش کریں۔');
  }
  if (error is InboxApiError) return error.message;
  return error.toString();
}

// ---------------------------------------------------------------------------------------------------------------------
// The page
// ---------------------------------------------------------------------------------------------------------------------

class DriverInboxPage extends StatefulWidget {
  const DriverInboxPage({super.key, required this.language, required this.api});

  final String language;
  final DriverInboxApi api;

  @override
  State<DriverInboxPage> createState() => _DriverInboxPageState();
}

class _DriverInboxPageState extends State<DriverInboxPage> {
  List<Map<String, dynamic>> items = <Map<String, dynamic>>[];
  int unread = 0;
  bool loading = true;
  bool loaded = false;
  bool busy = false;
  String message = '';
  final Set<int> open = <int>{};

  bool get rtl => widget.language != 'en';
  String t(String en, String ar, [String? ur]) => inboxText(widget.language, en, ar, ur);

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
      final result = await widget.api.fetch(limit: 50);
      if (!mounted) return;
      setState(() {
        items = result.items;
        unread = result.unread;
        loading = false;
        loaded = true;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        message = inboxProblemText(widget.language, error);
      });
    }
  }

  Future<void> openMessage(Map<String, dynamic> item) async {
    final id = _id(item['id']);
    final wasOpen = open.contains(id);
    setState(() {
      if (wasOpen) {
        open.remove(id);
      } else {
        open.add(id);
      }
    });
    if (wasOpen || item['read_at'] != null) return;
    try {
      await widget.api.markRead(id);
      if (!mounted) return;
      setState(() {
        item['read_at'] = DateTime.now().toUtc().toIso8601String();
        if (unread > 0) unread -= 1;
      });
    } catch (error) {
      if (mounted) setState(() => message = inboxProblemText(widget.language, error));
    }
  }

  Future<void> readAll() async {
    if (busy || unread == 0) return;
    setState(() {
      busy = true;
      message = '';
    });
    try {
      await widget.api.markAllRead();
      if (!mounted) return;
      final stamp = DateTime.now().toUtc().toIso8601String();
      setState(() {
        for (final item in items) {
          item['read_at'] ??= stamp;
        }
        unread = 0;
      });
    } catch (error) {
      if (mounted) setState(() => message = inboxProblemText(widget.language, error));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Widget chip(String text, Color color) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
        decoration: BoxDecoration(border: Border.all(color: color), borderRadius: BorderRadius.circular(20)),
        child: Text(text, style: TextStyle(color: color, fontSize: 12, fontWeight: FontWeight.w600)),
      );

  Widget card(Map<String, dynamic> item) {
    final id = _id(item['id']);
    final isNew = item['read_at'] == null;
    final isOpen = open.contains(id);
    final sender = '${item['sender'] ?? ''}'.trim();
    final meeting = formatServerTime(item['meeting_at']);
    final when = formatServerTime(item['created_at']);
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      decoration: BoxDecoration(
        color: _blue,
        borderRadius: BorderRadius.circular(15),
        border: Border.all(color: isNew ? _lime : Colors.white12),
      ),
      child: InkWell(
        key: Key('message-$id'),
        borderRadius: BorderRadius.circular(15),
        onTap: () => openMessage(item),
        child: Padding(
          padding: const EdgeInsets.all(15),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(spacing: 8, runSpacing: 6, children: [
                chip(inboxCategoryName(widget.language, '${item['category']}'), Colors.white70),
                if (isNew) chip(t('New', 'جديدة', 'نیا'), _lime),
              ]),
              const SizedBox(height: 8),
              Text('${item['title'] ?? ''}', style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.bold)),
              if (meeting.isNotEmpty) ...[
                const SizedBox(height: 4),
                Text('${t('Meeting', 'الاجتماع', 'میٹنگ')}: $meeting', style: const TextStyle(color: _lime, fontWeight: FontWeight.w600)),
              ],
              const SizedBox(height: 6),
              Text('${item['body'] ?? ''}',
                  maxLines: isOpen ? null : 3,
                  overflow: isOpen ? TextOverflow.visible : TextOverflow.ellipsis,
                  style: const TextStyle(color: Colors.white70, height: 1.35)),
              const SizedBox(height: 8),
              Text(
                  [if (sender.isNotEmpty) sender, if (when.isNotEmpty) when].join(' · '),
                  style: const TextStyle(color: Colors.white38, fontSize: 12)),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _navy,
      appBar: AppBar(
        backgroundColor: _navy,
        foregroundColor: Colors.white,
        title: Text(t('Messages', 'الرسائل', 'پیغامات')),
        actions: [
          IconButton(
            key: const Key('inbox-read-all'),
            icon: const Icon(Icons.done_all),
            tooltip: t('Mark all as read', 'تحديد الكل كمقروء', 'سب کو پڑھا ہوا کریں'),
            onPressed: (busy || unread == 0) ? null : readAll,
          ),
          IconButton(
            key: const Key('inbox-refresh'),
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
            if (loading && !loaded) const Center(child: CircularProgressIndicator(color: _lime)),
            if (loading && loaded) const Padding(padding: EdgeInsets.only(bottom: 10), child: LinearProgressIndicator(color: _lime)),
            if (message.isNotEmpty)
              Container(
                margin: const EdgeInsets.only(bottom: 12),
                padding: const EdgeInsets.all(15),
                decoration: BoxDecoration(color: _blue, borderRadius: BorderRadius.circular(15), border: Border.all(color: Colors.white12)),
                child: Text(message, style: const TextStyle(color: Colors.orangeAccent)),
              ),
            if (loaded && items.isEmpty && message.isEmpty)
              Container(
                padding: const EdgeInsets.all(15),
                decoration: BoxDecoration(color: _blue, borderRadius: BorderRadius.circular(15), border: Border.all(color: Colors.white12)),
                child: Text(
                    t('No messages yet. Announcements and meetings from your fleet manager appear here.',
                        'لا توجد رسائل بعد. تظهر هنا إعلانات واجتماعات مدير الأسطول.',
                        'ابھی کوئی پیغام نہیں۔ فلیٹ مینیجر کے اعلانات اور میٹنگز یہاں نظر آئیں گی۔'),
                    style: const TextStyle(color: Colors.white70)),
              ),
            if (unread > 0)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Text(t('$unread unread', '$unread غير مقروءة', '$unread نہ پڑھے ہوئے'),
                    style: const TextStyle(color: _lime, fontWeight: FontWeight.bold)),
              ),
            for (final item in items) card(item),
          ],
        ),
      ),
    );
  }
}
