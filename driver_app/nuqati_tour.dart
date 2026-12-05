// The app tour: a few cards that show a new driver how Nuqati works. Shown once per driver on this phone after the first
// sign-in, and again from Settings > App tour. English, Arabic (right to left) and Urdu (right to left).
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class NuqatiTourStep {
  const NuqatiTourStep(this.icon, this.title, this.body);
  final IconData icon;
  final List<String> title; // en, ar, ur
  final List<String> body;
}

const List<NuqatiTourStep> nuqatiTourSteps = [
  NuqatiTourStep(Icons.waving_hand_outlined,
      ['Welcome to Nuqati', 'مرحباً بك في نقاطي', 'نقاطی میں خوش آمدید'],
      ['A short tour of the app. It takes less than a minute.', 'جولة قصيرة في التطبيق، تستغرق أقل من دقيقة.', 'ایپ کا مختصر تعارف، ایک منٹ سے کم وقت۔']),
  NuqatiTourStep(Icons.shield_outlined,
      ['Your points', 'نقاطك', 'آپ کے پوائنٹس'],
      ['The ring on the home page is your driving score. Safe driving keeps it high; speeding and harsh braking lower it.',
       'الدائرة في الصفحة الرئيسية هي نقاط قيادتك. القيادة الآمنة تبقيها مرتفعة، والسرعة والفرملة القوية تخفضها.',
       'ہوم پیج پر دائرہ آپ کا ڈرائیونگ اسکور ہے۔ محفوظ ڈرائیونگ اسے بلند رکھتی ہے؛ تیز رفتاری اور سخت بریک اسے کم کرتے ہیں۔']),
  NuqatiTourStep(Icons.route_outlined,
      ['Trips record themselves', 'الرحلات تُسجَّل تلقائياً', 'سفر خود ریکارڈ ہوتے ہیں'],
      ['Just drive. A trip starts when the vehicle moves and ends a few minutes after it stops. Keep Location set to "Always".',
       'قُد فقط. تبدأ الرحلة عند تحرك المركبة وتنتهي بعد بضع دقائق من توقفها. اترك الموقع على "دائماً".',
       'بس گاڑی چلائیں۔ گاڑی چلنے پر سفر شروع اور رکنے کے چند منٹ بعد ختم ہوتا ہے۔ لوکیشن "ہمیشہ" پر رکھیں۔']),
  NuqatiTourStep(Icons.speed,
      ['The Driving page', 'صفحة القيادة', 'ڈرائیونگ پیج'],
      ['During a trip it shows your speed, the limit and warnings. The GPS sign is green when the position is good.',
       'أثناء الرحلة تعرض سرعتك والحد المسموح والتنبيهات. علامة GPS خضراء عندما يكون الموقع جيداً.',
       'سفر کے دوران یہ آپ کی رفتار، حد اور انتباہات دکھاتا ہے۔ اچھی لوکیشن پر جی پی ایس نشان سبز ہوتا ہے۔']),
  NuqatiTourStep(Icons.swipe_down_outlined,
      ['Your vehicle', 'مركبتك', 'آپ کی گاڑی'],
      ['Pull down on the home page for the vehicle: receive or return it, maintenance, odometer and workshop help.',
       'اسحب للأسفل في الصفحة الرئيسية لخيارات المركبة: الاستلام أو التسليم والصيانة والعداد ومساعدة الورشة.',
       'گاڑی کے لیے ہوم پیج پر نیچے کھینچیں: وصول یا واپس کرنا، مرمت، اوڈومیٹر اور ورکشاپ مدد۔']),
  NuqatiTourStep(Icons.settings_outlined,
      ['Settings', 'الإعدادات', 'سیٹنگز'],
      ['Language, notifications, Privacy Mode, Face ID / fingerprint and your password. You can replay this tour from Settings.',
       'اللغة والإشعارات ووضع الخصوصية وبصمة الوجه / الإصبع وكلمة المرور. يمكنك إعادة هذه الجولة من الإعدادات.',
       'زبان، اطلاعات، پرائیویسی موڈ، فیس آئی ڈی / فنگر پرنٹ اور پاس ورڈ۔ یہ تعارف سیٹنگز سے دوبارہ دیکھ سکتے ہیں۔']),
];

String _pick(List<String> words, String language) => words[language == 'ar' ? 1 : (language == 'ur' ? 2 : 0)];

String nuqatiTourSeenKey(int driverId) => 'nuqati_tour_seen_$driverId';

/// Opens the tour once per driver on this phone.
Future<void> nuqatiShowTourOnce(BuildContext context, FlutterSecureStorage store, int driverId, String language) async {
  if (await store.read(key: nuqatiTourSeenKey(driverId)) == '1') return;
  if (!context.mounted) return;
  await nuqatiShowTour(context, language);
  await store.write(key: nuqatiTourSeenKey(driverId), value: '1');
}

Future<void> nuqatiShowTour(BuildContext context, String language) => showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (_) => Directionality(
        textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl,
        child: NuqatiTour(language: language),
      ),
    );

class NuqatiTour extends StatefulWidget {
  const NuqatiTour({super.key, required this.language});
  final String language;
  @override
  State<NuqatiTour> createState() => _NuqatiTourState();
}

class _NuqatiTourState extends State<NuqatiTour> {
  int index = 0;
  static const lime = Color(0xFFB5D86C);
  static const navy = Color(0xFF0B1C30);

  @override
  Widget build(BuildContext context) {
    final step = nuqatiTourSteps[index];
    final last = index == nuqatiTourSteps.length - 1;
    final lang = widget.language;
    return Dialog(
      backgroundColor: const Color(0xFF13304D),
      insetPadding: const EdgeInsets.symmetric(horizontal: 22, vertical: 40),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 440),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 18, 22, 16),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: TextButton(
                onPressed: () => Navigator.of(context).pop(),
                child: Text(_pick(const ['Skip', 'تخطي', 'چھوڑیں'], lang), style: const TextStyle(color: Colors.white70)),
              ),
            ),
            AnimatedSwitcher(
              duration: const Duration(milliseconds: 220),
              child: Column(key: ValueKey(index), mainAxisSize: MainAxisSize.min, children: [
                Container(
                  padding: const EdgeInsets.all(18),
                  decoration: BoxDecoration(color: lime.withOpacity(.15), shape: BoxShape.circle),
                  child: Icon(step.icon, size: 46, color: lime),
                ),
                const SizedBox(height: 18),
                Text(_pick(step.title, lang), textAlign: TextAlign.center,
                    style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w700)),
                const SizedBox(height: 10),
                Text(_pick(step.body, lang), textAlign: TextAlign.center,
                    style: const TextStyle(color: Colors.white70, fontSize: 15, height: 1.4)),
              ]),
            ),
            const SizedBox(height: 20),
            Row(mainAxisAlignment: MainAxisAlignment.center, children: [
              for (var i = 0; i < nuqatiTourSteps.length; i++)
                AnimatedContainer(
                  duration: const Duration(milliseconds: 200),
                  margin: const EdgeInsets.symmetric(horizontal: 3),
                  width: i == index ? 20 : 8,
                  height: 8,
                  decoration: BoxDecoration(color: i == index ? lime : Colors.white24, borderRadius: BorderRadius.circular(4)),
                ),
            ]),
            const SizedBox(height: 18),
            Row(children: [
              if (index > 0)
                TextButton(
                  onPressed: () => setState(() => index--),
                  child: Text(_pick(const ['Back', 'رجوع', 'واپس'], lang), style: const TextStyle(color: Colors.white70)),
                ),
              const Spacer(),
              FilledButton(
                style: FilledButton.styleFrom(backgroundColor: lime, foregroundColor: navy,
                    padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 12),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
                onPressed: () => last ? Navigator.of(context).pop() : setState(() => index++),
                child: Text(last ? _pick(const ['Start driving', 'ابدأ القيادة', 'ڈرائیونگ شروع کریں'], lang)
                    : _pick(const ['Next', 'التالي', 'اگلا'], lang), style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
            ]),
          ]),
        ),
      ),
    );
  }
}
