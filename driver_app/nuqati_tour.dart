// The app tour: it takes a new driver around the app. Each step opens the page it talks about (Home, the pull-down for the
// vehicle, Driving, Settings) and explains it in a card at the bottom, so the page itself is seen above the card. Shown once per
// driver on this phone after the first sign-in, and again from Settings > App tour. A passenger account has its own short tour of
// the passenger home. English, Arabic (right to left) and Urdu (right to left).
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// The page a step is about. The app opens it when the step is shown (main.dart, tourGoTo).
enum NuqatiTourPage { home, shortcuts, driving, settings }

class NuqatiTourStep {
  const NuqatiTourStep(this.icon, this.page, this.title, this.body);
  final IconData icon;
  final NuqatiTourPage page;
  final List<String> title; // en, ar, ur
  final List<String> body;
}

const List<String> _pageNames0 = ['Home', 'الرئيسية', 'ہوم'];
const List<String> _pageNames1 = ['Home · pull down', 'الرئيسية · اسحب للأسفل', 'ہوم · نیچے کھینچیں'];
const List<String> _pageNames2 = ['Driving', 'القيادة', 'ڈرائیونگ'];
const List<String> _pageNames3 = ['Settings', 'الإعدادات', 'سیٹنگز'];

/// The name of a page, for the small label at the top of the card ("You are here").
List<String> nuqatiTourPageName(NuqatiTourPage page) {
  if (page == NuqatiTourPage.shortcuts) return _pageNames1;
  if (page == NuqatiTourPage.driving) return _pageNames2;
  if (page == NuqatiTourPage.settings) return _pageNames3;
  return _pageNames0;
}

const List<NuqatiTourStep> nuqatiTourSteps = [
  NuqatiTourStep(Icons.waving_hand_outlined, NuqatiTourPage.home,
      ['Welcome to Nuqati', 'مرحباً بك في نقاطي', 'نقاطی میں خوش آمدید'],
      ['A short tour that takes you around the app. Each step opens the page it talks about.', 'جولة قصيرة تأخذك في أرجاء التطبيق. كل خطوة تفتح الصفحة التي تتحدث عنها.', 'ایک مختصر تعارف جو آپ کو ایپ میں گھماتا ہے۔ ہر قدم اپنا صفحہ کھولتا ہے۔']),
  NuqatiTourStep(Icons.shield_outlined, NuqatiTourPage.home,
      ['Your points', 'نقاطك', 'آپ کے پوائنٹس'],
      ['The ring above is your driving score. Safe driving keeps it high; speeding and harsh braking lower it. How points are counted is in Settings, under Usage policy.',
       'الدائرة في الأعلى هي نقاط قيادتك. القيادة الآمنة تبقيها مرتفعة، وتجاوز السرعة والفرملة الحادة يخفضانها. طريقة احتساب النقاط في الإعدادات ضمن سياسة الاستخدام.',
       'اوپر کا دائرہ آپ کا ڈرائیونگ اسکور ہے۔ محفوظ ڈرائیونگ اسے بلند رکھتی ہے؛ تیز رفتاری اور سخت بریک اسے کم کرتے ہیں۔ پوائنٹس کا حساب سیٹنگز میں استعمال کی پالیسی میں ہے۔']),
  NuqatiTourStep(Icons.route_outlined, NuqatiTourPage.home,
      ['Trips record themselves', 'الرحلات تُسجَّل تلقائياً', 'سفر خود ریکارڈ ہوتے ہیں'],
      ['Just drive. A trip starts when the vehicle moves and ends a few minutes after it stops. Keep Location set to "Always".',
       'قُد فقط. تبدأ الرحلة عند تحرك المركبة وتنتهي بعد بضع دقائق من توقفها. اترك الموقع على "دائماً".',
       'بس گاڑی چلائیں۔ گاڑی چلنے پر سفر شروع اور رکنے کے چند منٹ بعد ختم ہوتا ہے۔ لوکیشن "ہمیشہ" پر رکھیں۔']),
  NuqatiTourStep(Icons.touch_app_outlined, NuqatiTourPage.home,
      ['The buttons on Home', 'أزرار الصفحة الرئيسية', 'ہوم کے بٹن'],
      ['Passenger Mode: press it when you ride and someone else drives; it stays on until the trip ends. Request workshop help: call for a mechanic or towing. Vehicle cleaning photos: 1 to 4 photos, once a day.',
       'وضع الراكب: اضغطه عندما تركب ويقود غيرك، ويبقى حتى نهاية الرحلة. طلب مساعدة الورشة: لطلب ميكانيكي أو سطحة. صور تنظيف المركبة: من 1 إلى 4 صور مرة في اليوم.',
       'مسافر موڈ: جب آپ سوار ہوں اور کوئی اور چلائے تو دبائیں؛ سفر ختم ہونے تک رہتا ہے۔ ورکشاپ سے مدد: مکینک یا ٹوئنگ بلائیں۔ گاڑی کی صفائی کی تصاویر: دن میں ایک بار 1 سے 4 تصاویر۔']),
  NuqatiTourStep(Icons.swipe_down_outlined, NuqatiTourPage.shortcuts,
      ['Your vehicle and messages', 'مركبتك ورسائلك', 'آپ کی گاڑی اور پیغامات'],
      ['This panel opens when you pull down on Home: messages from your company, receive or return the vehicle, maintenance and the odometer.',
       'تفتح هذه اللوحة عند السحب للأسفل في الرئيسية: رسائل شركتك، استلام المركبة أو تسليمها، الصيانة والعداد.',
       'ہوم پر نیچے کھینچنے سے یہ پینل کھلتا ہے: کمپنی کے پیغامات، گاڑی وصول یا واپس کرنا، مرمت اور اوڈومیٹر۔']),
  NuqatiTourStep(Icons.speed, NuqatiTourPage.driving,
      ['The Driving page', 'صفحة القيادة', 'ڈرائیونگ پیج'],
      ['During a trip it shows your speed, the limit and warnings. The GPS sign is green when the position is good. The limits are those of the vehicle you are driving.',
       'أثناء الرحلة تعرض سرعتك والحد المسموح والتنبيهات. علامة GPS خضراء عندما يكون الموقع جيداً. الحدود هي حدود المركبة التي تقودها.',
       'سفر کے دوران یہ آپ کی رفتار، حد اور انتباہات دکھاتا ہے۔ اچھی لوکیشن پر جی پی ایس نشان سبز ہوتا ہے۔ حدیں اسی گاڑی کی ہیں جو آپ چلا رہے ہیں۔']),
  NuqatiTourStep(Icons.settings_outlined, NuqatiTourPage.settings,
      ['Settings', 'الإعدادات', 'سیٹنگز'],
      ['Language, notifications, Privacy Mode, Face ID / fingerprint and your password (8 or more, letters and numbers).',
       'اللغة والإشعارات ووضع الخصوصية وبصمة الوجه / الإصبع وكلمة المرور (8 أحرف أو أكثر، حروف وأرقام).',
       'زبان، اطلاعات، پرائیویسی موڈ، فیس آئی ڈی / فنگر پرنٹ اور پاس ورڈ (8 یا زیادہ، حروف اور اعداد)۔']),
  NuqatiTourStep(Icons.badge_outlined, NuqatiTourPage.settings,
      ['My digital documents', 'وثائقي الرقمية', 'میری ڈیجیٹل دستاویزات'],
      ['Also in Settings: scan your licence, your Iqama and your vehicle\'s papers to record their expiry dates. The app reminds you before one expires.',
       'في الإعدادات أيضاً: امسح رخصتك وإقامتك وأوراق مركبتك لتسجيل تواريخ انتهائها. يذكّرك التطبيق قبل انتهاء أي منها.',
       'سیٹنگز میں یہ بھی: اپنا لائسنس، اقامہ اور گاڑی کے کاغذات اسکین کریں تاکہ ان کی میعاد درج ہو۔ ختم ہونے سے پہلے ایپ یاد دلاتی ہے۔']),
  NuqatiTourStep(Icons.check_circle_outline, NuqatiTourPage.home,
      ['That is the tour', 'هذه هي الجولة', 'تعارف مکمل'],
      ['You are back on Home. Replay the tour at any time from Settings > App tour.',
       'عدت إلى الصفحة الرئيسية. يمكنك إعادة الجولة في أي وقت من الإعدادات > جولة في التطبيق.',
       'آپ واپس ہوم پر ہیں۔ یہ تعارف کسی بھی وقت سیٹنگز > ایپ کا تعارف سے دوبارہ دیکھیں۔']),
];

/// A passenger account has one page, so its tour stays on it and explains what is on it.
const List<NuqatiTourStep> nuqatiPassengerTourSteps = [
  NuqatiTourStep(Icons.waving_hand_outlined, NuqatiTourPage.home,
      ['Welcome to Nuqati', 'مرحباً بك في نقاطي', 'نقاطی میں خوش آمدید'],
      ['A short tour of your passenger page.', 'جولة قصيرة في صفحة الراكب.', 'آپ کے مسافر صفحے کا مختصر تعارف۔']),
  NuqatiTourStep(Icons.sos_outlined, NuqatiTourPage.home,
      ['The SOS circle', 'دائرة الاستغاثة', 'ایس او ایس دائرہ'],
      ['In an emergency, hold the big circle. Your company is alerted at once, with your place if you allow it.',
       'في حالة الطوارئ اضغط مطولاً على الدائرة الكبيرة. تُبلَّغ شركتك فوراً، مع موقعك إن سمحت بذلك.',
       'ہنگامی حالت میں بڑے دائرے کو دبائے رکھیں۔ آپ کی کمپنی کو فوراً اطلاع ملتی ہے، اجازت ہو تو آپ کی جگہ کے ساتھ۔']),
  NuqatiTourStep(Icons.qr_code_scanner, NuqatiTourPage.home,
      ['Check in on the bus', 'تسجيل الصعود إلى الحافلة', 'بس میں چیک اِن'],
      ['Scan the sticker inside the bus, or type its code, when you get on. Check out when you get off, then "I arrived safely".',
       'امسح الملصق داخل الحافلة أو اكتب رمزه عند الصعود. سجّل النزول عند المغادرة ثم «وصلت بسلام».',
       'سوار ہوتے وقت بس کے اندر اسٹیکر اسکین کریں یا کوڈ لکھیں۔ اترتے وقت چیک آؤٹ کریں، پھر «میں خیریت سے پہنچ گیا»۔']),
  NuqatiTourStep(Icons.directions_bus_outlined, NuqatiTourPage.home,
      ['My bus and my attendance', 'حافلتي وحضوري', 'میری بس اور حاضری'],
      ['My bus shows the bus you are on and its driver. My attendance lists your rides by day.',
       'حافلتي تعرض الحافلة التي تركبها وسائقها. حضوري يسرد رحلاتك حسب اليوم.',
       'میری بس وہ بس اور اس کا ڈرائیور دکھاتی ہے جس میں آپ ہیں۔ میری حاضری آپ کے سفر دن کے حساب سے دکھاتی ہے۔']),
];

String _pick(List<String> words, String language) => words[language == 'ar' ? 1 : (language == 'ur' ? 2 : 0)];

// "2": the tour of December 2026 (it moves around the app and covers what was added), shown once also to those who saw the first.
String nuqatiTourSeenKey(int driverId) => 'nuqati_tour2_seen_$driverId';

/// Opens the tour once per driver on this phone.
Future<void> nuqatiShowTourOnce(BuildContext context, FlutterSecureStorage store, int driverId, String language,
    {void Function(NuqatiTourPage page)? onPage, bool passenger = false}) async {
  if (await store.read(key: nuqatiTourSeenKey(driverId)) == '1') return;
  if (!context.mounted) return;
  await nuqatiShowTour(context, language, onPage: onPage, passenger: passenger);
  await store.write(key: nuqatiTourSeenKey(driverId), value: '1');
}

/// Shows the tour. `onPage` is told which page each step is about, so the app can open it behind the card; when the tour ends
/// (finished or skipped) it is told `home`, so the driver is left where he started.
Future<void> nuqatiShowTour(BuildContext context, String language, {void Function(NuqatiTourPage page)? onPage, bool passenger = false}) async {
  final steps = passenger ? nuqatiPassengerTourSteps : nuqatiTourSteps;
  onPage?.call(steps.first.page);
  await showDialog<void>(
    context: context,
    barrierDismissible: false,
    barrierColor: Colors.black38, // light: the page the step talks about is seen behind the card
    builder: (_) => Directionality(
      textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl,
      child: NuqatiTour(language: language, steps: steps, onPage: onPage),
    ),
  );
  onPage?.call(NuqatiTourPage.home);
}

class NuqatiTour extends StatefulWidget {
  const NuqatiTour({super.key, required this.language, this.steps = nuqatiTourSteps, this.onPage});
  final String language;
  final List<NuqatiTourStep> steps;
  final void Function(NuqatiTourPage page)? onPage;
  @override
  State<NuqatiTour> createState() => _NuqatiTourState();
}

class _NuqatiTourState extends State<NuqatiTour> {
  int index = 0;
  static const lime = Color(0xFFB5D86C);
  static const navy = Color(0xFF0B1C30);

  void go(int next) {
    setState(() => index = next);
    widget.onPage?.call(widget.steps[next].page);
  }

  @override
  Widget build(BuildContext context) {
    final steps = widget.steps;
    final step = steps[index];
    final last = index == steps.length - 1;
    final lang = widget.language;
    return Dialog(
      backgroundColor: const Color(0xFF13304D),
      alignment: Alignment.bottomCenter, // at the bottom, above the tab bar: the page is seen above the card
      insetPadding: const EdgeInsets.fromLTRB(12, 12, 12, 92),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22), side: const BorderSide(color: lime, width: 1.2)),
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: 460, maxHeight: MediaQuery.of(context).size.height * .46),
        // Only the text scrolls when it is long (a small phone, a large font): where you are, Skip, Back and Next stay in view.
        child: Padding(
          padding: const EdgeInsets.fromLTRB(18, 10, 18, 12),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Icon(Icons.place_outlined, size: 15, color: lime),
              const SizedBox(width: 4),
              Expanded(
                child: Text('${_pick(nuqatiTourPageName(step.page), lang)} · ${index + 1}/${steps.length}',
                    key: const Key('tour-where'), maxLines: 1, overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: lime, fontSize: 12.5, fontWeight: FontWeight.w700)),
              ),
              TextButton(
                onPressed: () => Navigator.of(context).pop(),
                child: Text(_pick(const ['Skip', 'تخطي', 'چھوڑیں'], lang), style: const TextStyle(color: Colors.white70)),
              ),
            ]),
            Flexible(
              child: SingleChildScrollView(
                key: const Key('tour-text'),
                child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 220),
              child: Row(key: ValueKey(index), crossAxisAlignment: CrossAxisAlignment.start, children: [
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(color: lime.withOpacity(.15), shape: BoxShape.circle),
                  child: Icon(step.icon, size: 26, color: lime),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                    Text(_pick(step.title, lang), style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w700)),
                    const SizedBox(height: 6),
                    Text(_pick(step.body, lang), style: const TextStyle(color: Colors.white70, fontSize: 14, height: 1.4)),
                  ]),
                ),
              ]),
            ),
              ),
            ),
            const SizedBox(height: 12),
            Row(children: [
              if (index > 0)
                TextButton(
                  onPressed: () => go(index - 1),
                  child: Text(_pick(const ['Back', 'السابق', 'واپس'], lang), style: const TextStyle(color: Colors.white70)),
                ),
              const Spacer(),
              FilledButton(
                style: FilledButton.styleFrom(backgroundColor: lime, foregroundColor: navy,
                    padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 10),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
                onPressed: () => last ? Navigator.of(context).pop() : go(index + 1),
                child: Text(last ? _pick(const ['Done', 'تم', 'مکمل'], lang)
                    : _pick(const ['Next', 'التالي', 'اگلا'], lang), style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
            ]),
          ]),
        ),
      ),
    );
  }
}
