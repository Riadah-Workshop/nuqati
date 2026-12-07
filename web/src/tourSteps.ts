// Steps of the first-login tour. Every text exists in English and Arabic; backend/test_web_tour_contract.py checks that
// (and that every `target` is a real data-tour="..." element in App.tsx, and every role is a real role).
//
// `target` names an element carrying data-tour="<target>". A step without a target, or whose target is not on screen
// (a narrow layout, a hidden menu), is shown as a centred card instead of a spotlight.
// `roles` limits a step to those roles; no `roles` means everyone.

export type TourText = { en: string; ar: string };
// `page` is a page of the side menu (its id): the dashboard opens it while the step is shown, so the tour takes the person
// around instead of only pointing at the menu. A page the person's role does not have is simply not opened.
export type TourStep = { id: string; target?: string; page?: string; roles?: string[]; title: TourText; body: TourText };

const ADMINS = ["super_admin", "company_admin"];
const MANAGERS = ["super_admin", "company_admin", "fleet_manager"];

export const TOUR_STEPS: TourStep[] = [
  {
    id: "welcome",
    title: { en: "Welcome to Nuqati", ar: "مرحباً بك في نقاطي" },
    body: {
      en: "A tour that takes you around: each step opens the page it talks about. You can skip it now and replay it at any time from your account menu at the top.",
      ar: "جولة تأخذك في أرجاء اللوحة: كل خطوة تفتح الصفحة التي تتحدث عنها. يمكنك تخطيها الآن وإعادتها في أي وقت من قائمة حسابك في الأعلى.",
    },
  },
  {
    id: "sidebar",
    target: "sidebar",
    title: { en: "The side menu", ar: "القائمة الجانبية" },
    body: {
      en: "Everything is in the side menu, in six groups: Home, Fleet, Safety, Maintenance, Reports and Administration. Click a group to open it; the arrows at the bottom fold the menu to icons.",
      ar: "كل الأقسام في القائمة الجانبية ضمن ست مجموعات: الرئيسية والأسطول والسلامة والصيانة والتقارير والإدارة. اضغط على المجموعة لفتحها، والسهمان في الأسفل يطويان القائمة إلى أيقونات.",
    },
  },
  {
    id: "company",
    target: "company",
    roles: ["super_admin"],
    title: { en: "Choose a company first", ar: "اختر الشركة أولاً" },
    body: {
      en: "As a super admin you work inside one company at a time. Pick it here once, and Vehicles, Drivers, Reports and the other pages show that company.",
      ar: "بصفتك مشرفاً عاماً تعمل ضمن شركة واحدة في كل مرة. اخترها من هنا مرة واحدة لتعرض صفحات السيارات والسائقين والتقارير بيانات تلك الشركة.",
    },
  },
  {
    id: "language",
    target: "account",
    title: { en: "English or Arabic", ar: "العربية أو الإنجليزية" },
    body: {
      en: "Open your account menu to switch the language at any time. Arabic flips the whole screen to right-to-left.",
      ar: "افتح قائمة حسابك لتبديل اللغة في أي وقت. عند اختيار العربية تنقلب الشاشة بالكامل إلى اتجاه اليمين لليسار.",
    },
  },
  {
    id: "home",
    target: "nav-home",
    page: "overview",
    title: { en: "Overview", ar: "نظرة عامة" },
    body: {
      en: "Your starting page: a summary of the fleet and its recent activity, with a date range you can change.",
      ar: "صفحة البداية: ملخص للأسطول ونشاطه الأخير، مع نطاق تاريخ يمكنك تغييره.",
    },
  },
  {
    id: "vehicles",
    target: "nav-fleet",
    page: "vehicles",
    title: { en: "Vehicles", ar: "المركبات" },
    body: {
      en: "Your vehicle records. Open one to edit it: its class (light or heavy), its photo, its odometer, and its documents (inspection, insurance, registration) with their expiry dates.",
      ar: "سجلات مركباتك. افتح أي مركبة لتعديلها: فئتها (خفيفة أو ثقيلة) وصورتها وعدادها ومستنداتها (الفحص الدوري والتأمين والاستمارة) مع تواريخ انتهائها.",
    },
  },
  {
    id: "drivers",
    target: "nav-fleet",
    page: "drivers",
    title: { en: "Drivers and Passengers", ar: "السائقون والركاب" },
    body: {
      en: "Drivers and Passengers are two pages over the same kind of record. Open a driver for his vehicle, his licence and Iqama with their expiry dates, and his app sign-in. A passenger has an app account but no vehicle.",
      ar: "السائقون والركاب صفحتان لنوع واحد من السجلات. افتح السائق لمركبته ورخصته وإقامته مع تواريخ الانتهاء ودخوله إلى التطبيق. للراكب حساب في التطبيق دون مركبة.",
    },
  },
  {
    id: "driver-access",
    target: "nav-fleet",
    page: "drivers",
    roles: ADMINS,
    title: { en: "A driver cannot sign in?", ar: "سائق لا يستطيع تسجيل الدخول؟" },
    body: {
      en: "Open the driver and use “Phone sign-in & password”. Sign out the old phone after a lost phone or a reinstall, or set a new password if it was forgotten: 8 or more characters, with letters and numbers.",
      ar: "افتح صفحة السائق واستخدم «دخول الهاتف وكلمة المرور». سجّل خروج الهاتف القديم بعد فقدانه أو إعادة تثبيت التطبيق، أو عيّن كلمة مرور جديدة إن نسيها: 8 أحرف أو أكثر تجمع الحروف والأرقام.",
    },
  },
  {
    id: "tracking",
    target: "nav-fleet",
    page: "live-tracking",
    title: { en: "Live and Historical Tracking", ar: "التتبع المباشر والتاريخي" },
    body: {
      en: "Live Tracking shows where vehicles are now. Historical Tracking replays past trips on a map, with the speed in colours along the route. Passenger Trips lists the trips a driver rode as a passenger.",
      ar: "يعرض التتبع المباشر أماكن المركبات الآن. ويعيد التتبع التاريخي الرحلات السابقة على الخريطة مع ألوان السرعة على المسار. ورحلات الركاب تسرد الرحلات التي ركب فيها السائق راكباً.",
    },
  },
  {
    id: "handover",
    target: "nav-fleet",
    page: "handover",
    title: { en: "Vehicle Handover and cleaning", ar: "استلام وتسليم المركبات والتنظيف" },
    body: {
      en: "Records of handing a vehicle to a driver and back, with its condition. The second view, Vehicle cleaning, shows the daily cleaning photos drivers send from the app; they are deleted after 72 hours.",
      ar: "سجلات تسليم المركبة للسائق واستلامها منه مع حالتها. والعرض الثاني «تنظيف المركبات» يعرض صور التنظيف اليومية التي يرسلها السائقون من التطبيق، وتُحذف بعد 72 ساعة.",
    },
  },
  {
    id: "messages",
    target: "nav-fleet",
    page: "messages",
    title: { en: "Messages", ar: "الرسائل" },
    body: {
      en: "Send a message to all drivers, a site or chosen drivers; they get it in the app with a notification. The system also uses messages: document reminders and workshop ticket updates reach the driver this way.",
      ar: "أرسل رسالة لكل السائقين أو لموقع أو لسائقين محددين، وتصلهم في التطبيق مع إشعار. ويستخدم النظام الرسائل أيضاً: تذكيرات المستندات وتحديثات تذاكر الورشة تصل للسائق بهذه الطريقة.",
    },
  },
  {
    id: "safety",
    target: "nav-safety",
    page: "safety",
    title: { en: "Geofences, SOS and attendance", ar: "المناطق الجغرافية والاستغاثة والحضور" },
    body: {
      en: "Geofence Location draws zones that can carry their own speed limits; a zone can be edited after it is made. SOS Alerts shows emergencies from passengers, and the Attendance Sheet lists who boarded which bus.",
      ar: "مواقع المناطق الجغرافية ترسم مناطق يمكن أن يكون لها حد سرعة خاص، ويمكن تعديل المنطقة بعد إنشائها. تنبيهات الاستغاثة تعرض حالات الطوارئ من الركاب، وكشف الحضور يسرد من صعد إلى أي حافلة.",
    },
  },
  {
    id: "event-rules",
    target: "nav-safety",
    page: "configuration",
    roles: ADMINS,
    title: { en: "Event rules follow the vehicle", ar: "قواعد الأحداث تتبع المركبة" },
    body: {
      en: "Configuration > Event rules sets the speed and harsh-driving limits at three levels: the company, a group of vehicles, one vehicle. A driver is judged by the vehicle he is driving on that trip.",
      ar: "الإعدادات > قواعد الأحداث تحدد حدود السرعة والقيادة العنيفة على ثلاثة مستويات: الشركة، مجموعة مركبات، مركبة واحدة. يُحكم السائق بقاعدة المركبة التي يقودها في تلك الرحلة.",
    },
  },
  {
    id: "maintenance",
    target: "nav-maintenance",
    page: "maintenance",
    title: { en: "Maintenance Alerts", ar: "تنبيهات الصيانة" },
    body: {
      en: "Reminders lists every service that is due or overdue, by km or by months, with a Done button. Service programs put a set of services on a whole group of vehicles. The odometer pages are tabs inside it, because readings drive the reminders.",
      ar: "التذكيرات تسرد كل خدمة حان موعدها أو تأخرت، بالكيلومتر أو بالأشهر، مع زر «تمت». وبرامج الصيانة تضع مجموعة خدمات على مجموعة مركبات كاملة. وصفحات العداد تبويبات داخلها لأن القراءات هي التي تحرّك التذكيرات.",
    },
  },
  {
    id: "service-reminders",
    target: "nav-maintenance",
    page: "maintenance",
    roles: MANAGERS,
    title: { en: "Add a service reminder", ar: "أضف تذكير صيانة" },
    body: {
      en: "Press “Add reminder”, choose the vehicle and the service (engine oil, gear oil, filters, brakes, battery and more), and set every how many km or months. A due reminder can be sent to the workshop with “Ticket”.",
      ar: "اضغط «إضافة تذكير» واختر المركبة والخدمة (زيت المحرك، زيت القير، الفلاتر، الفرامل، البطارية وغيرها) وحدد كل كم كيلومتر أو شهر. والتذكير المستحق يُرسل إلى الورشة عبر «تذكرة».",
    },
  },
  {
    id: "workshop",
    target: "nav-maintenance",
    page: "assistance",
    title: { en: "Workshop Requests", ar: "طلبات الورشة" },
    body: {
      en: "Every request is a ticket with a priority, someone it is assigned to and a due day. Open a ticket to see its timeline. Drivers send requests from the app and are told when the state changes. App Diagnostics, next to it, shows problems the driver app reported.",
      ar: "كل طلب تذكرة لها أولوية ومسند إليه ويوم استحقاق. افتح التذكرة لترى سجلها. يرسل السائقون الطلبات من التطبيق ويُبلَّغون عند تغيّر الحالة. وتشخيص التطبيق بجانبها يعرض المشكلات التي أبلغ عنها تطبيق السائق.",
    },
  },
  {
    id: "reports",
    target: "nav-reports",
    page: "reports",
    title: { en: "Reports", ar: "التقارير" },
    body: {
      en: "Fleet Reports summarise trips, distance, drivers and safety. Export them to Excel or PDF, or schedule a report to be sent by e-mail.",
      ar: "تقارير الأسطول تلخّص الرحلات والمسافات والسائقين والسلامة. صدّرها إلى Excel أو PDF، أو جدولها لتُرسل بالبريد الإلكتروني.",
    },
  },
  {
    id: "roles",
    target: "nav-admin",
    page: "roles",
    roles: ADMINS,
    title: { en: "Roles & Access", ar: "الأدوار والصلاحيات" },
    body: {
      en: "Make a role and choose, page by page, None, View or Manage. Then give it to a user. A role only reduces what the account type allows, and the server enforces it.",
      ar: "أنشئ دوراً واختر لكل صفحة: لا شيء أو عرض أو إدارة، ثم أعطه لمستخدم. الدور يقلّل فقط مما يتيحه نوع الحساب، والخادم يفرضه.",
    },
  },
  {
    id: "administration",
    target: "nav-admin",
    roles: ["super_admin"],
    title: { en: "Companies, users and branding", ar: "الشركات والمستخدمون والهوية" },
    body: {
      en: "Companies, Users & Access and Branding & Language are here. A new user receives an invitation e-mail and sets their own password. From Users you can sign in as a user to see what he sees.",
      ar: "الشركات والمستخدمون والصلاحيات والهوية واللغة هنا. يصل المستخدم الجديد بريد دعوة ويختار كلمة مروره بنفسه. ومن المستخدمين يمكنك الدخول باسم مستخدم لترى ما يراه.",
    },
  },
  {
    id: "account",
    target: "account",
    title: { en: "Your account", ar: "حسابك" },
    body: {
      en: "Your name at the top opens your account menu. In My Account you can change your password and e-mail. Where two-step sign-in is switched on, you can also add an authenticator app to protect your account.",
      ar: "اسمك في الأعلى يفتح قائمة حسابك. في «حسابي» يمكنك تغيير كلمة المرور والبريد الإلكتروني. وحيث يكون الدخول بخطوتين مفعّلاً يمكنك إضافة تطبيق مصادقة لحماية حسابك.",
    },
  },
  {
    id: "replay",
    target: "account",
    title: { en: "That is the tour", ar: "هذه هي الجولة" },
    body: {
      en: "You are back on the page you started from. Open your account menu and choose “Tour” to see it again whenever you like.",
      ar: "عدت إلى الصفحة التي بدأت منها. افتح قائمة حسابك واختر «جولة» لمشاهدتها مرة أخرى متى شئت.",
    },
  },
];

/** The steps one role sees, in order. */
export function tourStepsFor(role: string): TourStep[] {
  return TOUR_STEPS.filter((step) => !step.roles || step.roles.includes(role));
}
