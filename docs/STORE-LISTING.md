# Store listings: Nuqati Driver and Nuqati Manager — DRAFT

Everything the App Store and Google Play ask for when a build is submitted, written from what the apps do as of 16 December 2026
(commit `213d094`). The privacy answers (sections 4 and 5) follow what the code collects and sends; check them again whenever an app
starts sending something new. Facts only the owner knows are **[TO FILL]**.

Related: who the apps are for and the private distribution options are in `docs/OPERATIONS.md` section 20 and `docs/IOS.md` section 6
(this file does not repeat them); TestFlight and Play uploads are in `docs/IOS.md` sections 1 to 4 and `docs/OPERATIONS.md` section 15.

**Nuqati Driver on the App Store (22 December 2026).** The owner chose a **public listing** (not Unlisted, not a Custom App). The
App Store texts that are sent to Apple are the files in `ops/ios/store_listing/driver/` (English and Arabic; they differ from
section 2.1 in not naming Google Wallet or Android, which App Review refuses in App Store texts). The workflow **App Store listing
(check, fill in)** sends them through the App Store Connect API; section 8 has the order of the steps.

## 1. The two apps

| | Nuqati Driver | Nuqati Manager |
|---|---|---|
| Bundle id / package | `sa.alriadah.nuqati.driver` (iOS); Android: the repository variable `DRIVER_APPLICATION_ID` | `sa.alriadah.nuqati.manager` (iOS and Android) |
| Who uses it | Drivers of client companies, and passengers on company buses (passenger accounts) | Company admins and fleet managers of client companies |
| Released so far | TestFlight and Google Play testing tracks | **Never released**: needs every item below, on both stores |
| Builds | `release-ios.yml` (app: driver), `build-driver-release.yml` | `release-ios.yml` (app: manager), `build-manager-release-fixed-version.yml` |
| Sign-up in the app | None. The company creates the account; the driver signs in with Iqama / ID number (or phone) and password | None. Accounts are made by a Super Admin or the company admin; sign-in with e-mail and password, two-step code if required |
| Account deletion in the app | None (owner's decision, 14 Dec 2026; `docs/IOS.md` section 6, "Account deletion") | Same |
| Languages | Arabic, English, Urdu | Arabic, English |
| Category | Business (secondary: Navigation, or Play: Auto & Vehicles) | Business |
| Price | Free | Free |
| Privacy policy URL | https://nuqati.al-riadah.sa/privacy-policy/ | same |
| Terms of use URL (optional) | https://nuqati.al-riadah.sa/terms/ (completed 22 December 2026; not yet set in `listing.json`) | same |
| Support URL (Apple requires one) | https://nuqati.al-riadah.sa/support/ (English `/support/en/`, Arabic `/support/ar/`; the contact on it is the privacy address until a support address is given) | same |
| Support e-mail and phone | [TO FILL] | same |
| Copyright line | 2026 [TO FILL: company legal name] | same |

## 2. Texts

Limits: App Store name and subtitle 30 characters, promotional text 170, keywords 100, description 4000; Google Play title 30, short
description 80, full description 4000. The short texts below fit.

### 2.1 Nuqati Driver

- **Name:** Nuqati Driver (if taken on the App Store: *Nuqati Fleet Driver*) / نقاطي للسائق
- **Subtitle (App Store):** Safe driving for fleet drivers / قيادة آمنة لسائقي الأساطيل
- **Short description (Play):** Your company's trips, driving-safety score and vehicle tasks in one app.
  / رحلاتك ونقاط سلامة قيادتك ومهام مركبتك لدى شركتك في تطبيق واحد.
- **Keywords (App Store, English):** fleet,driver,safety,trip,score,vehicle,handover,speed,workshop,Nuqati
- **Keywords (App Store, Arabic):** أسطول,سائق,سلامة,رحلة,نقاط,مركبة,استلام,سرعة,ورشة,نقاطي

**Description (English)**

Nuqati Driver is for drivers of companies that use Nuqati to look after their fleet. Your company creates your account; sign in with
your ID number and the password it gives you.

- Trips record themselves: start driving and Nuqati records the trip, also with the screen locked, and ends it when you park.
- Your safety score: every trip starts at 100 and loses points for speeding, harsh braking, harsh acceleration, sharp turns and phone
  use while driving. See your day, your week and how to improve.
- Road speed alerts: a sound and a notice when you go over the road's limit or your company's limit; the roads of your area are kept
  on the phone so alerts work without internet.
- Vehicle handover: receive and return a vehicle with photos and a checklist, so its condition is on record.
- Your vehicle: odometer, service and maintenance reminders, documents with expiry reminders, cleaning photos.
- Messages, awards and challenges from your company.
- Help when you need it: request workshop assistance, or send an SOS to your managers.
- Privacy Mode: ask your company to pause tracking outside working time.
- Your score on the iPhone Home Screen and Lock Screen, and a driver card in Apple Wallet or Google Wallet where your company offers it.
- Arabic, English and Urdu.

Nuqati is not a public app: you need an account from your company. Location is used to record trips, including in the background;
your company's managers see your trips, scores and events. Do not handle the phone while driving.

**الوصف (العربية)**

تطبيق نقاطي للسائق مخصص لسائقي الشركات التي تستخدم نقاطي لإدارة أساطيلها. تنشئ شركتك حسابك، وتسجّل الدخول برقم هويتك وكلمة المرور التي
تسلّمها لك.

- تسجيل الرحلات تلقائياً: ابدأ القيادة ويسجّل نقاطي الرحلة حتى مع قفل الشاشة، وينهيها عند التوقف.
- نقاط السلامة: تبدأ كل رحلة بـ 100 نقطة وتُخصم نقاط عند تجاوز السرعة والفرملة القوية والتسارع القوي والانعطاف الحاد واستخدام الهاتف
  أثناء القيادة. تابع يومك وأسبوعك وكيف تتحسن.
- تنبيهات السرعة: صوت وإشعار عند تجاوز حد الطريق أو حد شركتك، مع حفظ طرق منطقتك على الهاتف لتعمل التنبيهات دون إنترنت.
- استلام المركبة وتسليمها بالصور وقائمة الفحص لتوثيق حالتها.
- مركبتك: العداد وتذكيرات الصيانة والخدمة، والمستندات وتذكيرات انتهائها، وصور النظافة.
- رسائل وجوائز وتحديات من شركتك.
- المساعدة عند الحاجة: اطلب مساعدة الورشة أو أرسل استغاثة إلى مديريك.
- وضع الخصوصية: اطلب من شركتك إيقاف التتبع خارج أوقات العمل.
- النقاط على الشاشة الرئيسية وشاشة القفل في آيفون، وبطاقة السائق في Apple Wallet أو Google Wallet إذا وفّرتها شركتك.
- العربية والإنجليزية والأردية.

نقاطي ليس تطبيقاً عاماً: تحتاج إلى حساب من شركتك. يُستخدم الموقع لتسجيل الرحلات بما في ذلك في الخلفية، ويطّلع مديرو شركتك على رحلاتك
ونقاطك وأحداث القيادة. لا تمسك الهاتف أثناء القيادة.

### 2.2 Nuqati Manager

- **Name:** Nuqati Manager (if taken: *Nuqati Fleet Manager*) / نقاطي للمدير
- **Subtitle (App Store):** Fleet safety for managers / سلامة الأسطول للمديرين
- **Short description (Play):** Your fleet's vehicles, drivers, trips and safety at a glance.
  / مركبات أسطولك وسائقيه ورحلاته وسلامته في لمحة واحدة.
- **Keywords (App Store, English):** fleet,manager,drivers,vehicles,trips,safety,maintenance,reports,Nuqati
- **Keywords (App Store, Arabic):** أسطول,مدير,سائقين,مركبات,رحلات,سلامة,صيانة,تقارير,نقاطي

**Description (English)**

Nuqati Manager is for administrators and fleet managers of companies that use Nuqati. Your account is created by your company or by
Nuqati; sign in with your e-mail and password.

- Overview of the fleet: vehicles, drivers, active trips and what needs attention.
- Trips: search by driver, vehicle or date and see the route on the map; end a trip that was left running.
- Safety: driving events and scores of your drivers.
- Vehicles and maintenance: schedules and what is due.
- Reports for your company.
- Your account: change password, sign out of every device, two-step sign-in.
- Arabic and English.

Nuqati is not a public app: you need an account from your company.

**الوصف (العربية)**

تطبيق نقاطي للمدير مخصص لمسؤولي ومديري الأساطيل في الشركات التي تستخدم نقاطي. تنشئ شركتك أو نقاطي حسابك، وتسجّل الدخول ببريدك
الإلكتروني وكلمة المرور.

- نظرة عامة على الأسطول: المركبات والسائقون والرحلات الجارية وما يحتاج إلى متابعة.
- الرحلات: ابحث حسب السائق أو المركبة أو التاريخ واعرض المسار على الخريطة، وأنهِ رحلة بقيت مفتوحة.
- السلامة: أحداث القيادة ونقاط سائقيك.
- المركبات والصيانة: الجداول وما هو مستحق.
- تقارير شركتك.
- حسابك: تغيير كلمة المرور، وتسجيل الخروج من كل الأجهزة، والتحقق بخطوتين.
- العربية والإنجليزية.

نقاطي ليس تطبيقاً عاماً: تحتاج إلى حساب من شركتك.

## 3. Notes for the reviewers (both stores)

Paste into *App Review Information > Notes* (Apple) and *App access* (Google Play), adjusted:

> Nuqati is used only by employees of our client companies (fleet drivers, passengers on company buses, and their managers). There is
> no sign-up: each company's administrator creates the accounts, so the app opens on a sign-in screen. Please use the demo accounts
> below; they belong to a demo company with sample vehicles and trips.
>
> Nuqati Driver: Iqama / ID number **[TO FILL]**, password **[TO FILL]**.
> Nuqati Manager: e-mail **[TO FILL]**, password **[TO FILL]**.
>
> Nuqati Driver records each driving trip automatically, including with the screen locked, to calculate driving-safety points and
> show the fleet manager the trip route. Location is used only while the driver is signed in, for the company they work for. The
> driver can ask for Privacy Mode, which pauses tracking when the company approves it. To see a trip recorded, drive (or ride) at 20
> km/h or more for a few minutes; the demo account also has earlier trips.

Before submitting:

- Create the demo company and accounts on the production server **[TO FILL: demo company name]**, with a few vehicles and trips.
- Give the demo driver and the demo manager a password **they do not have to change**. A password set by an administrator is marked
  to be replaced (`must_change_password`, migration 0030): the driver app then asks for a new one, and the manager app cannot sign in
  at all until it is replaced, because it has no screen for that step yet. So sign in once yourself (the driver in the driver app, the
  manager on the web dashboard, or through the invitation link) and choose the final password before you give it to the reviewer.
- Do not require two-step sign-in for the demo manager (leave its role out of `NUQATI_MFA_REQUIRED_ROLES`, or do not enrol it), or
  the reviewer cannot get in.
- Keep the demo accounts valid for as long as the apps are on the stores; every update is reviewed again.

## 4. App Store: App Privacy ("nutrition label")

App Store Connect > the app > *App Privacy*. "Collected" means sent off the phone. Nothing is used to track people across other
companies' apps or websites, and nothing is used for advertising.

### 4.1 Nuqati Driver

| Data type (Apple's name) | Collected | Linked to the user | Tracking | Purpose | What it is in Nuqati |
|---|---|---|---|---|---|
| Location > Precise Location | Yes | Yes | No | App Functionality | Trip GPS points, the place of driving events, a position when a manager asks for one, with an assistance request or an SOS, a passenger's check-in and check-out |
| Contact Info > Name | Yes | Yes | No | App Functionality | Shown from the company's record; the driver can not change it, but it is part of the account |
| Contact Info > Phone Number | Yes | Yes | No | App Functionality | Sign-in by phone, where the company uses it |
| Identifiers > User ID | Yes | Yes | No | App Functionality | The account and the Iqama / ID number typed to sign in |
| Identifiers > Device ID | Yes | Yes | No | App Functionality | The app's installation id (one phone per driver) and the notification address Apple gives the phone |
| User Content > Photos or Videos | Yes | Yes | No | App Functionality | Vehicle handover photos, cleaning photos, photos of documents (licence, Iqama, vehicle papers), service invoices and warranty cards; profile photo |
| User Content > Other User Content | Yes | Yes | No | App Functionality | Odometer readings, handover notes, assistance and Privacy Mode requests |
| Usage Data > Product Interaction | Yes | Yes | No | App Functionality | When the app was opened and signed in, which notifications arrived |
| Diagnostics > Crash Data, Other Diagnostic Data | Yes | Yes | No | App Functionality | Error reports sent to support, GPS and permission diagnostics, the tracking heartbeat (no position in it) |
| Other Data > Other Data Types | Yes | Yes | No | App Functionality | Driving events and the safety score computed from the phone's motion sensors; "phone call / phone text while driving" events (whether a call was active, and on Android only the *kind* of app in front, never its name) |

Not collected: financial info, health and fitness, contacts, e-mails or messages, audio, browsing or search history, purchases,
sensitive info (as Apple defines it), and biometric data (Face ID / fingerprint are checked on the phone; nothing leaves it).

### 4.2 Nuqati Manager

| Data type | Collected | Linked | Tracking | Purpose | What it is |
|---|---|---|---|---|---|
| Contact Info > Email Address | Yes | Yes | No | App Functionality | Sign-in and password reset |
| Contact Info > Name | Yes | Yes | No | App Functionality | The account holder's name (My account) |
| Identifiers > User ID | Yes | Yes | No | App Functionality | The account |
| Diagnostics > Crash Data, Other Diagnostic Data | Yes | Yes | No | App Functionality | Error reports sent to support |

The manager app does not use the phone's location. It shows drivers' trips and routes from the server: that is data about other
people that the company already holds, not data collected from the manager. Map tiles are loaded from MapTiler, which sees the
phone's IP address and the map area viewed. [TO FILL: confirm with counsel that showing drivers' data needs no entry for the manager app]

## 5. Google Play: Data safety

Play Console > the app > *App content* > *Data safety*. General answers for both apps:

- Does the app collect or share any of the required user data types? **Yes** (driver), **Yes** (manager).
- Is all user data encrypted in transit? **Yes** (HTTPS only).
- Do you provide a way for users to request that their data is deleted? Accounts are created and managed by the company, not in the
  app; answer as the console allows for accounts created outside the app, and give the privacy contact named in the privacy policy
  or the company administrator as the way to ask (`docs/compliance/DATA_SUBJECT_REQUESTS.md` section 5). [TO FILL: confirm the answer the console offers on submission]
- Shared with third parties: **No**. The server host, the e-mail service, Apple and Google for notifications, and MapTiler act on our
  behalf (service providers), which Play does not count as sharing.
- Collection is **required** (not optional) for the types below unless marked; processing is **not ephemeral**.

### 5.1 Nuqati Driver

| Play category > type | Collected | Purpose | Note |
|---|---|---|---|
| Location > Precise location | Yes | App functionality | Also in the background (see 6.2) |
| Personal info > Name | Yes | App functionality, Account management | |
| Personal info > Phone number | Yes | App functionality, Account management | Where the company uses phone sign-in |
| Personal info > User IDs | Yes | App functionality, Account management | Account and Iqama / ID number |
| Photos and videos > Photos | Yes | App functionality | Optional for the driver except where the company's handover requires them |
| Files and docs | Yes | App functionality | Invoices and warranty cards (as pictures) |
| App activity > App interactions | Yes | App functionality | App opened, signed in, notifications received |
| App activity > Other actions | Yes | App functionality | Phone-use-while-driving events (no app names) |
| App activity > Other user-generated content | Yes | App functionality | Odometer readings, notes, requests |
| App info and performance > Crash logs, Diagnostics | Yes | App functionality | Error reports, GPS diagnostics |
| Device or other IDs | Yes | App functionality | Installation id; Firebase registration token for notifications (`docs/OPERATIONS.md` section 16) |

### 5.2 Nuqati Manager

| Play category > type | Collected | Purpose |
|---|---|---|
| Personal info > Email address | Yes | App functionality, Account management |
| Personal info > Name | Yes | Account management |
| Personal info > User IDs | Yes | Account management |
| App info and performance > Crash logs, Diagnostics | Yes | App functionality |

## 6. Other declarations

### 6.1 App Store

- **Age rating:** answer *None* / *No* to every content question **except Shared Location: Yes** (Apple's descriptor since 16
  November 2026, "sharing of real-world location with another person or group": the driver's position is shown to the company's
  managers, and a manager can send a live-location link). Apple then sets the rating; it may be higher than 4+ in some countries.
  "Messaging and chat" and "user-generated content": the app shows notices from the company to the driver and sends the driver's
  photos and notes to the company; nothing is shown to other users or the public. Read the wording of each question on the page
  before answering *No*. The workflow does not answer the age rating: it is done by hand.
- **Encryption:** already answered in the build (`ITSAppUsesNonExemptEncryption = false`).
- **Sign in with Apple:** not required (no third-party sign-in).
- **Location "Always" reason:** the review note in section 3; the purpose strings are in the build (`ops/ios/prepare_ios_project.py`).
- **Time Sensitive notifications:** the driver app asks for them (driving alerts through a Focus, since PR #226); the capability is in
  the entitlements and signing is automatic. If App Review asks, they are driving-safety alerts that the company switches on.

### 6.2 Google Play

- **Content rating (IARC):** category Utility / Productivity; answer *No* to violence, sexuality, language, gambling and the like. To
  "Does the app share the user's current location with other users?" answer **Yes** for the driver app (the company's managers
  see it) and **No** for the manager app.
- **Target audience:** 18 and over; not designed for children.
- **Background location (driver app):** the *Sensitive permissions* declaration needs: the feature (automatic trip recording and
  driving-safety events for the driver's employer), why foreground-only is not enough (trips start by themselves and are recorded
  with the screen off), and a short video showing the in-app notice shown before the permission prompt, the prompt, and a trip being
  recorded with the screen off. The in-app notice today is the "Set up location once" dialog (`driver_app/main.dart`,
  `requestTrackingConsentIfNeeded`); check that it says that location is collected when the app is closed and what it is used for,
  as Play's prominent-disclosure rule asks, before recording the video.
- **Foreground service (driver app):** type *location*; the use is the same trip recording.
- **Usage access** (`PACKAGE_USAGE_STATS`, driver app): used only to know whether a map app, Nuqati, the home screen, the dialer or
  another app is in front while driving. If Play asks, describe it as the phone-use-while-driving safety event.
- **Ads:** No. **Government app:** No. **Financial features:** none. **Health:** none.
- **News app, COVID-19, data deletion for children:** not applicable.

## 7. Store graphics

| | App Store | Google Play |
|---|---|---|
| Icon | from the build (1024 x 1024) | 512 x 512 PNG [TO FILL: export from `driver_app/assets/nuqati_icon_ios.png`] |
| Screenshots | iPhone 6.9" (1320 x 2868) or 6.5", at least 1, up to 10, Arabic and English | Phone, at least 2, up to 8 |
| Feature graphic | — | 1024 x 500 [TO FILL] |
| Screens to show | Driver: home with score, a trip on the map, the safety coach, vehicle handover, road speed alert. Manager: overview, trip route, safety list | same |

Use the demo company for screenshots, never real drivers' names, plates or places.

## 8. What the owner does, in order

**App Store Connect, Nuqati Driver, with the workflow** (decided 22 December 2026: public listing):

1. Demo account: sign in once in the driver app as the demo driver and choose the final password (section 3, "Before submitting").
2. GitHub > Settings > Secrets and variables > Actions > New repository secret, three secrets: `APP_REVIEW_CONTACT` (one line:
   `First Last, +9665XXXXXXXX, name@example.com`), `APP_REVIEW_DEMO_USER` (the demo driver's Iqama / ID number),
   `APP_REVIEW_DEMO_PASSWORD`. Optional variable `APP_STORE_COPYRIGHT` (`2026` and the company's legal name) when the line in
   `ops/ios/store_listing/driver/listing.json` is not the legal name.
3. Deploy the web container so https://nuqati.al-riadah.sa/support/ answers.
4. Actions > **App Store listing (check, fill in)** > Run workflow with `check`: it prints what is on the listing and what would
   change, and changes nothing. Then run it with `apply`. It fills in the category, subtitle, privacy and support addresses,
   description, keywords, promotional text, copyright, the App Review contact, demo account and notes, sets "release by hand after
   approval", and chooses the newest processed TestFlight build. Run it again whenever a text in the folder changes.
5. By hand in App Store Connect (no API, or the owner's decision): *App Privacy* (section 4.1, then Publish), *Age rating*
   (section 6.1), *Pricing and Availability* (Free; the countries), the screenshots (section 7).
6. Press *Add for Review*, then *Submit to App Review*. After approval press *Release this version* (or change
   `release_type` in `listing.json` to `AFTER_APPROVAL` before step 4 to have it released by itself).

Not verified against Apple: the workflow's calls follow Apple's documentation and are tested against a stand-in
(`backend/test_app_store_listing.py`); its first run is its first real test, which is why `check` comes first. App Review may
answer a public listing of a staff-only app with guideline 3.2 (business apps for specific companies) and ask for Unlisted or
Custom App distribution; the review notes say who the app is for, and Unlisted can still be requested afterwards.

**App Store Connect by hand** (the manager app, or the driver app without the workflow; the manager app's record may not exist yet):

1. Confirm the Apple Developer account is an *Organization* (`docs/IOS.md` section 1, step 1).
2. Create the app record for Nuqati Manager if missing (`docs/IOS.md` section 1, step 2), then run *Release Nuqati iOS to TestFlight*
   with app = manager and test it on TestFlight.
3. *App Information:* name, subtitle, category, privacy policy URL, and the distribution choice (Unlisted or Custom App: decide before
   the first submission, a Custom App cannot become public).
4. *App Privacy:* answer as in section 4.
5. *Version page:* description, keywords, promotional text, screenshots, support URL, copyright (section 2 and 7).
6. *App Review Information:* contact name, phone and e-mail [TO FILL], the demo accounts and the notes (section 3).
7. *Age rating* (section 6.1), *Pricing and Availability* (free; Saudi Arabia and any other countries [TO FILL]).
8. Choose the TestFlight build and *Submit for Review*; for Unlisted distribution, request it from Apple for the app.

**Google Play Console** (Nuqati Manager is a new app; the driver app has a record):

1. *Create app* for Nuqati Manager (package `sa.alriadah.nuqati.manager`, free, app), then upload a bundle with
   `build-manager-release-fixed-version.yml` to internal or closed testing.
2. *App content:* privacy policy URL, app access (demo accounts, section 3), ads (No), content rating (6.2), target audience (18+),
   data safety (section 5), government app (No), and for the driver app the background location and foreground service
   declarations (6.2).
3. *Main store listing:* name, short and full description in Arabic and English, icon, feature graphic, screenshots (sections 2 and 7).
4. *Store settings:* category Business, contact e-mail [TO FILL], website [TO FILL].
5. Distribution: a private app for each client's Managed Google Play (`docs/OPERATIONS.md` section 20), or a closed testing track.
6. Send the release for review from the track (the "Google Play tracks" workflow moves a tested build to production without
   rebuilding).
